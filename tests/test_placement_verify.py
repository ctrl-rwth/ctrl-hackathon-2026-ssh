"""Offline tests for Run 2's paired placement inspection."""

import json
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.paving import placement_verify, plan2, run2, stack
from src.paving.robot import Pose


STONE = dict(x_mm=100, y_mm=100, length_mm=195, width_mm=95, angle_deg=0, height_mm=78, laying_order=7)
FRAME = plan2.BedFrame(np.zeros(3), np.eye(3), 0)


def scan(stone, *, offset=(0, 0), yaw=0, present=True, occluded=False, camera_shift=0, name='observation'):
    k = np.array([[620., 0, 400], [0, 620., 300], [0, 0, 1]])
    d = np.zeros(4)
    rotation = np.diag([1., -1., -1.])
    camera = np.array([100. + camera_shift, 100., 400.])
    pixels = np.stack(np.meshgrid(np.arange(800.), np.arange(600.)), -1)
    rays = cv2.fisheye.undistortPoints(pixels.reshape(-1, 1, 2), k, d).reshape(pixels.shape)
    xy = camera[:2] + 400 * rays * [1, -1]
    x, y = xy[..., 0], xy[..., 1]
    gray = 97 + 11 * np.sin(.8 * x) + 10 * np.cos(.8 * y) + 8 * np.sin(.2 * x + .37 * y)
    if present:
        c, s = np.cos(np.deg2rad(stone['angle_deg'] + yaw)), np.sin(np.deg2rad(stone['angle_deg'] + yaw))
        local = (xy - [stone['x_mm'], stone['y_mm']] - offset) @ [[c, -s], [s, c]]
        inside = np.all(np.abs(local) < [stone['length_mm'] / 2, stone['width_mm'] / 2], axis=2)
        if occluded:
            inside &= np.abs(local[..., 0]) > 28
        gray[inside] += 80
    xx, yy = np.meshgrid(np.arange(0, 201, 3), np.arange(0, 201, 3))
    points = np.column_stack((xx.ravel(), yy.ravel(), np.full(xx.size, 0 if present else -78.)))
    return stack.Scan(cv2.cvtColor(np.uint8(gray), cv2.COLOR_GRAY2BGR), points, rotation, camera,
                      k, d, camera, (0., 1., 0., 0.), np.zeros(3), name)


@pytest.mark.parametrize(('angle', 'change', 'expected'), [
    (0, {}, 'verified'),
    (90, {'camera_shift': 3}, 'verified'),
    (0, {'offset': (6, -3)}, 'out of tolerance'),
    (90, {'yaw': 4}, 'out of tolerance'),
    (0, {'offset': (2, 0)}, 'inconclusive'),
    (0, {'occluded': True}, 'inconclusive'),
    (0, {'present': False}, 'inconclusive'),
    (0, {'camera_shift': 10}, 'inconclusive'),
])
def test_compare_rectifies_matched_views(angle, change, expected):
    stone = {**STONE, 'angle_deg': angle}
    before = scan(stone, present=False)
    reference = placement_verify.prepare(before, FRAME, stone, 0)
    result, comparison = placement_verify.compare(reference, scan(stone, **change))
    assert result['status'] == expected
    if expected != 'inconclusive':
        assert comparison is not None
        assert result['offset_xy_mm'] == pytest.approx(change.get('offset', (0, 0)), abs=.9)
        assert result['offset_yaw_deg'] == pytest.approx(change.get('yaw', 0), abs=.5)


def test_run2_replays_same_view_without_robot(tmp_path, monkeypatch):
    positions = tmp_path / 'positions.json'
    positions.write_text('{"row_pick":{"x":0,"y":0,"z":0,"q":[1,0,0,0],"conf":[0,0,0,0]}}')
    calibration = tmp_path / 'calibration.json'
    calibration.write_text('{}')
    before = scan(STONE, present=False, name='before')
    after = scan(STONE, offset=(6, 0), name='after')
    snapshots = {'before.npz': before, 'after.npz': after}
    monkeypatch.setattr(run2, 'load_recording', lambda path, *_args, **_kw: snapshots[path.name])
    monkeypatch.setattr(run2, 'connect', lambda **kw: pytest.fail('replay connected to the robot'))

    def discover(planner, views, acquire, directory, limit, report, save, **kwargs):
        planner.target = {'stone': 7}
        planner.frame = FRAME
        planner.slots = [(STONE, -78)]
        report['target'] = planner.target

    monkeypatch.setattr(run2, 'discover', discover)
    monkeypatch.setattr(run2.plan, 'load_plan', lambda path: {})
    monkeypatch.setattr(run2, 'inspection', lambda planner, scan: {'status': 'visible joints measured; compare with gauge'})
    assert run2.main(['--view', 'bed=before.npz', '--marker-xy', '0', '0', '--joint-mm', '3',
                      '--positions', str(positions), '--handeye', str(calibration), '--output', str(tmp_path),
                      '--before-inspection-scan', 'before.npz', '--inspection-scan', 'after.npz']) == 2
    report_path = next(tmp_path.glob('replay-*/report.json'))
    report = json.loads(report_path.read_text())
    assert report['inspection_reference']['scan'] == 'before.npz'
    outline = report['inspection']['outline_verification']
    assert outline['status'] == 'out of tolerance'
    assert (report_path.parent / outline['comparison_image']).is_file()


def test_run2_selects_empty_wrist_reference():
    before = scan(STONE, present=False)
    occupied = scan(STONE)
    pose = Pose(*before.tool, before.q)
    planner = SimpleNamespace(target={'stone': 7}, frame=FRAME, slots=[(STONE, -78)])
    observations = [(('bed', 'bed_view'), before, pose), (('bed', 'wrong_view'), occupied, pose)]
    reference, repeat = run2.choose_inspection_reference(planner, observations, 'auto')
    assert reference.scan is before
    assert repeat is pose
    assert run2.choose_inspection_reference(planner, observations, 'wrong_view') is None


def test_run2_reuses_live_bed_photo_and_returns_to_recorded_pose(tmp_path, monkeypatch):
    positions = tmp_path / 'positions.json'
    positions.write_text('{"row_pick":{"x":0,"y":0,"z":0,"q":[1,0,0,0],"conf":[0,0,0,0]}}')
    calibration = tmp_path / 'calibration.json'
    calibration.write_text('{}')
    before = scan(STONE, present=False, name='00_bed')
    after = scan(STONE, camera_shift=1, name='01_inspect')
    observed_pose = Pose(*before.tool, before.q, (1, 2, 3, 0))
    events = []

    def acquire(view, *_args):
        assert view == ('bed', 'bed_view')
        events.append('discovery photo')
        return before

    def discover(planner, views, acquire, directory, limit, report, save, **kwargs):
        acquire(views[0], 0)
        planner.frame = FRAME
        planner.slots = [(STONE, -78)]
        planner.target = {'stone': 7}
        report['target'] = planner.target
        report['views'].append({'view': list(views[0])})

    def place(*_args, **_kwargs):
        report = json.loads(next(tmp_path.glob('live-*/report.json')).read_text())
        assert report['inspection_reference']['scan'] == '00_bed.npz'
        events.append('placement')
        return {'result': 'done'}

    def return_to_view(robot, pose, box, purpose):
        assert pose == observed_pose
        events.append('return to reference')

    def capture(*_args):
        events.append('post-placement photo')
        return after

    robot = SimpleNamespace(pose=lambda: observed_pose, state=lambda: SimpleNamespace(ready_to_move=True),
                            close=lambda: None)
    monkeypatch.setattr(run2, 'connect', lambda **kw: robot)
    monkeypatch.setattr(run2, 'ask', lambda _: True)
    monkeypatch.setattr(run2, 'discover', discover)
    monkeypatch.setattr(run2, 'acquire_live', acquire)
    monkeypatch.setattr(run2, 'reviewed_move', return_to_view)
    monkeypatch.setattr(run2, 'stable_capture', capture)
    monkeypatch.setattr(run2.plan, 'load_plan', lambda path: {})
    monkeypatch.setattr(run2.run, 'workspace_box', lambda robot: {'z': [-1000, 1000]})
    monkeypatch.setattr(run2.run, 'run', place)
    monkeypatch.setattr(run2, 'inspection', lambda planner, scan: {'status': 'visible joints measured; compare with gauge'})
    assert run2.main(['--view', 'bed=bed_view', '--marker-xy', '0', '0', '--joint-mm', '3',
                      '--positions', str(positions), '--handeye', str(calibration), '--output', str(tmp_path),
                      '--live', '--execute', '--inspection-view', 'auto']) == 0
    assert events == ['discovery photo', 'placement', 'return to reference', 'post-placement photo']
    report = json.loads(next(tmp_path.glob('live-*/report.json')).read_text())
    assert report['inspection']['outline_verification']['status'] == 'verified'
