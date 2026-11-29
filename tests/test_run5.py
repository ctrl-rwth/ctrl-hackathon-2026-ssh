"""Run 5 keeps an open entry and releases only at its verified seat."""
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from src.paving import plan, plan2, run5, stack
from src.paving.robot import Pose, fake


def test_demo_front_preserves_the_entry_for_144():
    layout = plan.load_plan(Path(__file__).resolve().parents[1] / 'vlad/paving_plan.json')
    planner = run5.Planner(layout, (0, 0), Pose(0, 0, 0), stack.SITE, 1, {}, slot_policy='easy')
    planner.bed_evidence = {s['laying_order']: ('filled', 0) if s['already_laid'] else ('empty', -78)
                            for s in layout['stones']}
    planner.refresh_slots()
    orders = [s['laying_order'] for s, _ in planner.slots]
    assert orders.index(144) < orders.index(143)
    for order, expected in [(144, [1, 1]), (143, [1, 1]), (145, [-1, 1])]:
        cells = plan2.observed_cells(layout, planner.bed_evidence)
        direction, _ = run5.entry_direction(layout['by_order'][order], cells)
        assert direction.tolist() == expected
        planner.bed_evidence[order] = ('filled', 0)
    planner.bed_evidence[144] = ('empty', -78)
    planner.refresh_slots()
    colors = {s['laying_order']: color for s, _, color in planner.overlay_slots()}
    assert colors[144] == (0, 200, 255)


@pytest.mark.parametrize('fault', ['none', 'corner obstacle', 'missing depth', 'missing anchor'])
def test_depth_checks_the_diagonal_corridor(fault):
    stone = dict(laying_order=144, x_mm=0., y_mm=0., length_mm=195., width_mm=95., angle_deg=0., height_mm=78.)
    frame = plan2.BedFrame(np.zeros(3), np.eye(3), 0.)
    points = np.stack(np.meshgrid(np.arange(-150., 151., 2.5), np.arange(-100., 101., 2.5), [-78.]), axis=-1)
    points = points.reshape(-1, 3)
    x, y, _ = points.T
    if fault != 'missing anchor':
        points[(y < -49.) | (x < -99.), 2] = 0.
    if fault == 'corner obstacle':
        # Outside the seat and away from both walls, but inside the entering paver's path.
        points = np.vstack((points, [110., 62., -42.]))
    if fault == 'missing depth':
        points = points[~((x > 100.) & (y > 50.))]
    seat = Pose(0., 0., -16.)
    target = dict(stone=144, pick=Pose(-800., 50., -115.), place=seat, carry_z=160., guarded_descent_mm=108.,
                  slide=[25., 25., 8.], entry_shift_bed_mm=[25., 25.], laid_edges=[0, 3])
    planner = run5.Planner({}, (0, 0), seat, stack.SITE, 1., run5.run.LAST_REAL_BOX,
                           frame=frame, slots=[(stone, -78.)], target=target)
    scan = SimpleNamespace(B=points, cam_in_tool=np.zeros(3))
    if fault == 'none':
        assert planner.placement_reference(scan).ground == -78.
    else:
        reason = {'corner obstacle': 'obstruction', 'missing depth': 'coverage', 'missing anchor': 'laid edge'}[fault]
        with pytest.raises(ValueError, match=reason):
            planner.placement_reference(scan)


def test_cli_skips_an_unverified_entry_before_pickup(tmp_path, monkeypatch):
    from src.paving.__main__ import main

    box = run5.run.LAST_REAL_BOX
    robot = fake.FakeRobot(start=Pose(-500., -200., 200.), time_scale=0., verbose=False)
    pick = Pose(-800., 50., -115.)
    targets = {order: dict(stone=order, place=Pose(-500., y, -215.), pick=pick, carry_z=100.)
               for order, y in [(144, -200.), (143, -100.)]}
    positions = tmp_path / 'positions.json'
    positions.write_text(json.dumps({name: vars(pick) for name in ('row_pick', 'board_view', 'pile_view')}))
    calibration = tmp_path / 'handeye.json'
    calibration.write_text('{}')

    def discover(planner, views, _acquire, _directory, _limit, report, _save, **_kwargs):
        assert views[:2] == [('bed', 'board_view'), ('pile', 'pile_view')]
        planner.slots = [(dict(laying_order=order), -78.) for order in targets]
        planner.target = targets[144]
        report['target'] = {'stone': 144}

    def reference(planner, _):
        if planner.target['stone'] == 144:
            raise ValueError('obstruction in the swept entry footprint')
        return SimpleNamespace(scan=SimpleNamespace(name='before'), ground=-78., standoff_mm=lambda: 400.)

    def execute(_robot, planner, *_args, **_kwargs):
        assert not robot.log
        assert planner.target == targets[143]
        return 0

    monkeypatch.setattr(run5, 'execute_placement', execute)
    monkeypatch.setattr(run5.Planner, 'placement_reference', reference)
    monkeypatch.setattr(run5.Planner, 'build_target', lambda self: targets[self.slots[0][0]['laying_order']])
    monkeypatch.setattr(run5.stack, 'site', lambda: stack.SITE)
    monkeypatch.setattr(fake, 'LIMITS', box)
    monkeypatch.setattr(run5.run3, 'connect', lambda **_: robot)
    monkeypatch.setattr(run5.run3, 'discover', discover)
    monkeypatch.setattr(run5.run3, 'close_inspection_pose', lambda *_: robot.pose())
    monkeypatch.setattr(run5.run3, 'reviewed_move', lambda *_: None)
    monkeypatch.setattr(run5.run3, 'stable_capture', lambda *_: SimpleNamespace(tool=[-500., -200., 200.], q=pick.q))
    monkeypatch.setattr(run5.run3, 'require_held_camera_view', lambda *_: None)
    monkeypatch.setattr(run5.run3, 'ask', lambda _: True)
    assert main(['run5', 'auto', '--live', '--execute', '--bed-view', 'board_view', '--pile-view', 'pile_view',
                 '--pile-model', 'geometry', '--marker-xy', '0', '0', '--joint-mm', '1',
                 '--handeye', str(calibration), '--positions', str(positions), '--output', str(tmp_path)]) == 0
    report = json.loads(next(tmp_path.glob('live-*/report.json')).read_text())
    assert report['slot_policy'] == 'easy' and report['target']['stone'] == 143
    assert report['slot_rejections'] == [{'order': 144, 'reason': 'obstruction in the swept entry footprint'}]


def test_camera_candidates_use_observed_plan_and_exclude_158(monkeypatch):
    planner = run5.CameraPlanner({}, (0, 0), Pose(0., 0., 0.), {}, 1., {})

    def observed(self):
        self.slots = [(dict(laying_order=order), -78.) for order in (158, 157, 147)]

    monkeypatch.setattr(run5.Planner, 'refresh_slots', observed)
    planner.refresh_slots()
    assert [s['laying_order'] for s, _ in planner.slots] == [147, 157]
    planner.orders = (157,)
    planner.refresh_slots()
    assert [s['laying_order'] for s, _ in planner.slots] == [157]


def test_live_routes_to_run3_camera_discovery(monkeypatch):
    def command(argv, **options):
        assert argv == ['--live', '--execute', '--slot', '147']
        assert options['planner_type'] is run5.CameraPlanner
        assert options['slot_orders'] == (147, 157)
        assert options['wrist_only'] and options['try_next_slot']
        assert options['placement_runner'] is run5.execute_camera_placement
        return 0

    monkeypatch.setattr(run5.run3, 'command', command)
    assert run5.main(['--live', '--execute', '--slot', '147']) == 0


@pytest.mark.parametrize('order', [147, 157])
def test_camera_seat_follows_measured_bed_frame(order):
    layout = plan.load_plan(Path(__file__).resolve().parents[1] / 'vlad/paving_plan.json')
    box = {axis: (-3000., 3000.) for axis in 'xyz'}
    planner = run5.CameraPlanner(layout, (0, 0), Pose(0., 0., 0.), stack.SITE, 1., box,
                                 orders=(order,), slot_policy='easy')
    planner.bed_evidence = {o: ('filled', 0.) if s['already_laid'] or o in (143, 145) else ('empty', -78.)
                            for o, s in layout['by_order'].items()}
    planner.pickup = stack.Stone(-800., 50., 0., True, -160., 0, -160., 1., yaw=0.)
    planner.frame = plan2.BedFrame(np.array([-1000., -1000., -290.]), np.eye(3), 0.)
    planner.refresh_slots()
    first = planner.build_target()
    planner.frame.origin += [12., -9., 4.]
    second = planner.build_target()
    assert first['stone'] == second['stone'] == order
    assert second['place'] == first['place'].moved(12., -9., 4.)
    assert second['slide'][2] == 40.


@pytest.mark.parametrize('fault', ['none', 'slip at entry', 'short slide', 'release declined'])
def test_live_slide_moves_high_then_low_and_holds_on_failure(tmp_path, monkeypatch, fault):
    frame = plan2.BedFrame(np.zeros(3), np.eye(3), 0.)
    stone = dict(x_mm=-500., y_mm=-200., length_mm=195., width_mm=95., angle_deg=0., height_mm=78.)
    seat = Pose(-500., -200., -215.)
    target = dict(stone=144, pick=Pose(-800., 50., -115.), place=seat, carry_z=100., column=0, layer=0,
                  guarded_descent_mm=108., slide=[25., 25., 8.])
    box = run5.run.LAST_REAL_BOX
    high, low, _ = run5.waypoints(seat, target, box)

    class Robot(fake.FakeRobot):
        def move(self, pose, *args, **kwargs):
            if fault == 'short slide' and pose == seat:
                pose = seat.moved(3., 3., 2.)
            super().move(pose, *args, **kwargs)

    view = Pose(-500., -200., 240.)
    robot = Robot(start=view, time_scale=0., verbose=False)
    planner = SimpleNamespace(initial_placement_target=lambda _: target, settings={}, frame=frame, box=box, joint=1.)
    reference = SimpleNamespace(stone=stone, ground=-78., measure=lambda *_: {'status': 'verified'})

    def check_entry(*args):
        assert robot.pose() == high
        return SimpleNamespace(size_mm=np.array([195., 95.])), None, None, {'source': 'simulated'}

    def fit(*_):
        return {'xy_corner_error_mm': 4. if fault == 'slip at entry' else 0., 'height_error_mm': 0.}

    monkeypatch.setattr('builtins.input', lambda _: 'y')
    monkeypatch.setattr(fake, 'LIMITS', box)
    monkeypatch.setattr(run5.time, 'sleep', lambda _: None)
    monkeypatch.setattr(run5.run3, 'ask', lambda prompt: fault != 'release declined' or 'Release suction?' not in prompt)
    monkeypatch.setattr(run5.run3, 'align_held_paver', lambda *_, **__: seat)
    monkeypatch.setattr(run5.run3, 'inspect_held_paver', check_entry)
    monkeypatch.setattr(run5.held_paver, 'alignment', fit)
    monkeypatch.setattr(run5.run3, 'stable_capture', lambda *_: None)
    report = {'views': []}
    code = run5.execute_placement(robot, planner, reference, view, {}, (2., 1., 5.), tmp_path, report, lambda: None)
    move_poses = [entry[1] for entry in robot.log if entry[0] == 'move']
    assert move_poses[move_poses.index(high) - 1] == seat.moved(dz=target['carry_z'] - seat.z)
    assert (low in move_poses) == (fault != 'slip at entry')
    motion = json.loads((tmp_path / 'motion.json').read_text())
    if fault == 'none':
        assert code == 0 and report['inspection']['status'] == 'verified'
        assert move_poses[move_poses.index(high):][:3] == [high, low, seat]
        release = robot.log.index(('vacuum', False), robot.log.index(('vacuum', True)))
        assert robot.log[release - 1] == ('move', seat, 5., True)
    else:
        assert code == 2 and robot._vacuum and motion['suction_left_on']
        assert 'inspection' not in report
