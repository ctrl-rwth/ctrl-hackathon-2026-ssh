"""Recovery gates for the held-paver Run 5 field test."""

from types import SimpleNamespace

import numpy as np
import pytest

from dongyoon import run5_slot_test as demo
from src.paving.robot import Pose, RobotError
from src.paving.run5_demo import REPLAY_BOX

SEAT = Pose(166., -738., -293., (.5, .5, -.5, -.5))
SLIDE = (25., 0.)


def exercise(robot, method='slide', confirm=lambda _: True, correction=None, **kwargs):
    if correction is None:
        correction = lambda _, seat, taught: (seat.moved(dx=2.), {})
    robot.vacuum(True)
    return demo.execute(robot, SEAT, SLIDE, REPLAY_BOX, method, confirm, correction, lambda *args: None,
                        sleep=lambda _: None, **kwargs)


@pytest.mark.parametrize('method, fault, expected_attempts', [('slide', None, 0), ('slide', 'both', 3),
                                                            ('vertical', 'vertical', 3)])
def test_release_requires_seating_and_retry_withdrawals_are_vertical(method, fault, expected_attempts):
    robot = demo.ContactRobot(SEAT, fault)
    result = exercise(robot, method)
    assert result['result'] == 'verified by operator'
    assert sum(event['event'] == 'vertical attempt' for event in result['events']) == expected_attempts
    releases = [i for i, action in enumerate(robot.log) if action == ('vacuum', False)]
    assert len(releases) == 1
    assert robot.log[releases[0] - 1][1].z == SEAT.z
    for i, event in enumerate(result['events']):
        if event['event'] == 'short motion':
            command = result['events'][i + 2]
            assert command['step'] == 'vertical withdrawal with held paver'
            assert [command['target'][k] for k in 'xy'] == [event['pose'][k] for k in 'xy']
            assert command['target']['z'] == SEAT.z + demo.CARRY_MM


def test_declined_contact_retains_suction_and_does_not_recover():
    robot = demo.ContactRobot(SEAT, 'slide')
    result = exercise(robot, confirm=lambda prompt: 'actual paver contact' not in prompt)
    assert result['result'] == 'stopped'
    assert robot.pose() == SEAT.moved(dx=12.5, dz=40.)
    assert ('vacuum', False) not in robot.log


def test_off_path_stop_never_triggers_automatic_recovery():
    class OffPathRobot(demo.ContactRobot):
        def move(self, target, speed=50., linear=True, timeout=60.):
            if target == SEAT.moved(dz=40.):
                target = target.moved(dx=12.5, dy=3.)
            return super().move(target, speed, linear, timeout)

    robot = OffPathRobot(SEAT, None)
    result = exercise(robot)
    assert 'Recovery withheld' in result['error']
    assert robot.pose() == SEAT.moved(dx=12.5, dy=3., dz=40.)
    assert ('vacuum', False) not in robot.log


def test_repeated_vertical_attempt_with_same_pose_is_withheld():
    robot = demo.ContactRobot(SEAT, 'vertical')
    result = exercise(robot, 'vertical', correction=lambda _, seat, taught: (seat, {}))
    assert 'no meaningful correction' in result['error']
    assert robot.pose() == SEAT.moved(dz=demo.CARRY_MM)
    assert ('vacuum', False) not in robot.log


def test_seating_decline_can_only_trigger_a_new_confirmed_vertical_attempt():
    robot = demo.ContactRobot(SEAT, None)
    checks = iter([False, True])

    def confirm(prompt):
        return next(checks) if 'physically seated flat' in prompt else True

    result = exercise(robot, 'vertical', confirm=confirm)
    assert result['result'] == 'verified by operator'
    assert any(event['event'] == 'seating declined' for event in result['events'])
    assert sum(event['event'] == 'vertical attempt' for event in result['events']) == 2
    assert robot.log.count(('vacuum', False)) == 1


def test_retry_budget_retains_suction():
    robot = demo.ContactRobot(SEAT, 'vertical')
    robot.vertical_contacts = 3
    result = exercise(robot, 'vertical')
    assert 'three vertical attempts exhausted' in result['error']
    assert sum(event['event'] == 'vertical attempt' for event in result['events']) == 3
    assert ('vacuum', False) not in robot.log


def test_valve_release_without_feedback_does_not_lift():
    robot = demo.ContactRobot(SEAT, None)

    def valve(on):
        if not on:
            raise RobotError('valve output unknown')

    result = exercise(robot, check_vacuum=valve)
    assert result['suction'] == 'release outcome unknown'
    assert result['result'] == 'stopped'
    assert robot.pose() == SEAT


def test_failed_post_release_inspection_never_repicks():
    robot = demo.ContactRobot(SEAT, None)
    result = exercise(robot, confirm=lambda prompt: 'measured joints' not in prompt)
    assert result['result'] == 'stopped'
    assert result['suction'] == 'release acknowledged'
    assert [entry for entry in robot.log if entry[0] == 'vacuum'] == [('vacuum', True), ('vacuum', False)]


def test_depth_correction_uses_held_offset_and_rejects_an_incomplete_face():
    view = SEAT.moved(dz=150.)
    rotation = demo.stack.quat_to_R(SEAT.q)
    grip = (0., 45., 15.)
    top = np.array([view.x, view.y, view.z]) + rotation @ [0., -45., 15.]
    u = rotation[:, 0]
    v = np.cross([0., 0., 1.], u)
    dx, dy = np.meshgrid(np.linspace(-97.5, 97.5, 52), np.linspace(-47.5, 47.5, 26))
    shift = np.array([3., -4., 0.])
    points = top + shift + dx.ravel()[:, None] * u + dy.ravel()[:, None] * v
    solved, fit = demo.depth_correction(SimpleNamespace(B=points), view, SEAT, SEAT, grip)
    assert [solved.x, solved.y, solved.z] == pytest.approx(np.array([SEAT.x, SEAT.y, SEAT.z]) - shift, abs=.01)
    assert fit['xy_corner_error_mm'] == pytest.approx(5., abs=.01)
    with pytest.raises(ValueError, match='depth samples|clipped'):
        demo.depth_correction(SimpleNamespace(B=points[points[:, 0] < top[0]]), view, SEAT, SEAT, grip)
