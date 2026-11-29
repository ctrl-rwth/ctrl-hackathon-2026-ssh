"""Run 3 pickup and supervised live placement regressions."""
from types import SimpleNamespace

import numpy as np
import pytest

from src.paving import depth_first3, plan2, run3, stack
from src.paving.robot import Pose, RobotError, RobotState, fake


def test_run3_parses_and_defaults_to_depth_first_live():
    src = open(run3.__file__).read()
    assert "from .depth_first3 import DepthFirstDetector" in src
    assert "'depth-first' if live else 'geometry'" in src


def test_frozen_top_level_ignores_scattered_noise():
    rng = np.random.default_rng(0)
    xy = rng.uniform(0, 600, size=(20000, 2))
    z = np.zeros(len(xy))
    noise = rng.random(len(xy)) < 0.08          # scattered readings 65 mm too high, no connected patch
    z[noise] = 65.0
    P = np.c_[xy, z]
    top, _ = depth_first3.HeightMap(P, np.array([0.0, 0.0, 1.0])).top_level()
    assert abs(top) < 10


@pytest.mark.parametrize('failure', ['short move', 'controller error', 'controller unavailable',
                                     'blocked slot', 'unchanged', 'operator measurement', 'vacuum error',
                                     'seating declined', 'live entry point'])
def test_blocked_descent_realigns_without_regripping(tmp_path, monkeypatch, failure):
    original = Pose(-500., -200., -230., (1., 0., 0., 0.))
    nominal = np.array([-470., -200.])
    offset = np.array([6., -4.])
    yaw = 8.
    stone = dict(laying_order=143, x_mm=nominal[0], y_mm=nominal[1], height_mm=78.,
                 length_mm=195., width_mm=95., angle_deg=0.)
    target = dict(stone=143, pick=Pose(-800., 50., -150.), place=original, carry_z=100., column=0,
                  layer=0, guarded_descent_mm=108.)
    planner = SimpleNamespace(target=target, settings={}, box=run3.run.LAST_REAL_BOX, joint=2.,
                              frame=plan2.BedFrame(np.zeros(3), np.eye(3), 0.))
    retry_cases = {'short move', 'controller error', 'operator measurement', 'seating declined', 'live entry point'}
    reference = SimpleNamespace(stone=stone, ground=-368., measure=lambda *_: {'status': 'verified'},
                                scan=SimpleNamespace(name='before'), standoff_mm=lambda: 400.)

    class JammedRobot(fake.FakeRobot):
        blocked = False

        def state(self):
            if self.blocked and failure == 'controller unavailable':
                return RobotState('motoroff', 'AUTO', False)
            return super().state()

        def move(self, pose, **kwargs):
            first_lower = (self._vacuum and pose.x == original.x and pose.z == original.z + 30.)
            if first_lower and not self.blocked and failure not in ('vacuum error', 'seating declined'):
                self.blocked = True
                super().move(original.moved(dz=78.), **kwargs)
                if failure == 'controller error':
                    raise RobotError('program stopped during descent')
                return
            super().move(pose, **kwargs)

        def vacuum(self, on):
            if not on and self._vacuum and failure == 'vacuum error':
                raise RobotError('vacuum command failed')
            super().vacuum(on)

    view = original.moved(dz=400.)
    robot = JammedRobot(start=view, time_scale=0., verbose=False)
    inspections = []

    def capture(_robot, _settings, _handeye, name, _directory):
        pose = robot.pose()
        if not name.startswith('held_alignment'):
            inspections.append(name)
            return object()
        center = nominal if failure == 'unchanged' else nominal + offset
        angle = 0. if failure == 'unchanged' else yaw
        local = np.array(np.meshgrid(np.linspace(-195/2, 195/2, 79),
                                    np.linspace(-95/2, 95/2, 39))).reshape(2, -1).T
        xy = center + local @ plan2.stone_axes(angle).T
        points = np.column_stack((xy, np.full(len(xy), -290. + pose.z - original.z)))
        if failure == 'operator measurement':
            points[:, 2] = -368.
        if failure == 'blocked slot':
            points = np.vstack((points, [*nominal, -290.]))
        return SimpleNamespace(B=points, tool=(pose.x, pose.y, pose.z), q=pose.q)

    answers = iter(['y', '6 -4 8'] if failure == 'operator measurement' else ['y'])
    monkeypatch.setattr('builtins.input', lambda _: next(answers))
    monkeypatch.setattr(fake, 'LIMITS', planner.box)
    monkeypatch.setattr(run3.run.time, 'sleep', lambda _: None)
    monkeypatch.setattr(run3, 'stable_capture', capture)
    monkeypatch.setattr(run3, 'ask', lambda question: not (failure == 'seating declined'
                                                          and question.startswith('Initial placement')
                                                          and 'Release suction?' in question))
    report = {'views': []}

    if failure == 'live entry point':
        import json
        from src.paving.__main__ import main

        positions = tmp_path / 'positions.json'
        positions.write_text('{"row_pick":{"x":0,"y":0,"z":0,"q":[1,0,0,0],"conf":[0,0,0,0]}}')
        handeye = tmp_path / 'handeye.json'
        handeye.write_text('{}')
        monkeypatch.setattr(run3, 'connect', lambda **_: robot)
        monkeypatch.setattr(run3.plan, 'load_plan', lambda _: {})
        monkeypatch.setattr(run3, 'choose_inspection_reference', lambda *_: (reference, view))

        def discover(live_planner, _views, _acquire, _directory, _limit, live_report, _save, **_kwargs):
            live_planner.target, live_planner.frame = target, planner.frame
            live_report['target'] = {'stone': 143}

        monkeypatch.setattr(run3, 'discover', discover)
        code = main(['run3', '--live', '--execute', '--view', 'bed=bed_view', '--inspection-view', 'bed_view',
                     '--pile-model', 'geometry', '--marker-xy', '0', '0', '--joint-mm', '2',
                     '--positions', str(positions), '--handeye', str(handeye), '--output', str(tmp_path)])
        report = json.loads(next(tmp_path.glob('live-*/report.json')).read_text())
    else:
        code = run3.execute_placement(robot, planner, reference, view, {}, (2., 1., 5.), tmp_path, report, lambda: None)

    suction = [entry[1] for entry in robot.log if entry[0] == 'vacuum']
    event, = report['placement_attempts']
    if failure in retry_cases:
        assert code == 0 and len(inspections) == 1
        assert suction == [False, True, False]
        recovered, = event['descent_retries']
        assert recovered['alignment_source'] == ('operator' if failure == 'operator measurement' else 'depth')
        assert recovered['released'] and not event['suction_left_on']
        adjusted = recovered['place']
        expected = nominal - stack.rz(-yaw, nominal + offset - [original.x, original.y])
        assert [adjusted['x'], adjusted['y']] == pytest.approx(expected, abs=.02)
        assert adjusted['q'] == pytest.approx(stack.turn_z(original.q, -yaw), abs=.001)
        moves = [op[1] for op in robot.log if op[0] == 'move']
        block = moves.index(original if failure == 'seating declined' else original.moved(dz=78.))
        assert moves[block + 1] == original.moved(dz=target['carry_z'] - original.z)
        assert moves[block + 2].z == target['carry_z'] and moves[block + 2].x == pytest.approx(expected[0], abs=.02)
    else:
        assert code == 2 and not inspections and suction == [False, True]
        if failure == 'vacuum error':
            assert 'descent_retries' not in event
        elif failure == 'blocked slot':
            assert 'obstruction' in report['error']
        elif failure == 'unchanged':
            assert 'no meaningful' in report['error']
        else:
            assert robot.pose() == original.moved(dz=78.)
