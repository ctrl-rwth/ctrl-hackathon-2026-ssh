"""The fixed demo path and the wrist depth checks used before pickup."""
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from src.paving import plan, plan2, run5, run5_demo, stack
from src.paving.robot import Pose, RobotError, fake


def test_demo_order_keeps_two_open_sides_with_or_without_plan_144():
    layout = plan.load_plan(Path(__file__).resolve().parents[1] / 'vlad/paving_plan.json')
    for filled in ({143, 145}, {143, 144, 145}):
        cells = plan2.observed_cells(layout, {o: ('filled' if s['already_laid'] or o in filled else 'empty', 0.)
                                             for o, s in layout['by_order'].items()})
        for order, sides in [(158, 3), (157, 2)]:
            stone = layout['by_order'][order]
            assert plan2.edge_states(stone, cells).count({'empty'}) == sides
            assert run5.entry_direction(stone, cells) is not None
            x0, y0, x1, y1 = plan.grid_bounds(stone)
            cells.update({(x, y): 'filled' for x in range(x0, x1) for y in range(y0, y1)})


def test_two_wrist_observations_accept_spikes_and_reject_a_layer_jump():
    x, y = np.meshgrid(np.arange(-30., 31., 3.), np.arange(-75., 76., 3.))
    points = np.column_stack((x.ravel(), y.ravel(), np.full(x.size, -164.)))
    points[::7, 2] += 100.
    first = SimpleNamespace(B=points, name='first')
    second = SimpleNamespace(B=points + [0., 0., 4.], name='second')
    stone = stack.Stone(0., 0., 0., True, -164., 0, -164., 1., yaw=0.)
    assert run5_demo.verify_pick(stone, first, second, stack.SITE, 0) == [-164., -160.]
    second.B = points + [0., 0., 78.]
    with pytest.raises(ValueError, match='disagrees'):
        run5_demo.verify_pick(stone, first, second, stack.SITE, 0)
    second.B = points[points[:, 0] > 15.]
    with pytest.raises(ValueError, match='little or inconsistent support'):
        run5_demo.verify_pick(stone, first, second, stack.SITE, 0)


@pytest.mark.parametrize('blocked', [False, True])
def test_slide_is_horizontal_at_40_mm_and_release_follows_vertical_seating(monkeypatch, blocked):
    seat = Pose(166., -738., -293., (.5, .5, -.5, -.5))
    slide = (*run5_demo.stage_offset(seat, run5_demo.SLOTS[158]), 40.)
    carry_z = 48.
    _, _, stage, above, _ = run5_demo.waypoints(seat, slide, carry_z)

    class Robot(fake.FakeRobot):
        def move(self, pose, **kwargs):
            if blocked and pose == above:
                pose = pose.moved(dx=3.)
            return super().move(pose, **kwargs)

    robot = Robot(start=seat.moved(dz=carry_z-seat.z), time_scale=0., verbose=False, limits=run5_demo.REPLAY_BOX)
    robot.vacuum(True)
    monkeypatch.setattr(run5_demo.time, 'sleep', lambda _: None)
    options = dict(slide=slide, slow_descent_mm=40., before_descent=lambda: None, before_release=lambda: None,
                   confirm=lambda _: True)
    args = (robot, seat.x, seat.y, seat.z-run5_demo.run.FIRST_TOUCH_ABOVE_PRESSED, seat.q, seat.conf)
    if blocked:
        with pytest.raises(RobotError, match='slide horizontally'):
            run5_demo.set_down(*args, **options)
        assert ('vacuum', False) not in robot.log
        assert robot.pose() == above.moved(dx=3.)
    else:
        run5_demo.set_down(*args, **options)
        assert robot.log[-4:] == [('move', stage, 5., True), ('move', above, 5., True),
                                  ('move', seat, 5., True), ('vacuum', False)]
        assert stage.z == above.z == seat.z + 40.
        assert (above.x, above.y) == (seat.x, seat.y)
