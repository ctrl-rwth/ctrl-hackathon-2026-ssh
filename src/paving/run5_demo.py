"""Demo a wrist-camera pickup and a taught placement at plan_158 or plan_157."""
from __future__ import annotations

import argparse
import json
import math
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np

from . import pick3, plan2, run, run3, stack
from .config import POSITIONS, RUNS, WRIST_PORT_2D, WRIST_PORT_3D
from .robot import Pose, RobotError, connect, fake

# Base-frame open sides at the current plan front, x and y respectively.
SLOTS = {158: (1, 0), 157: (-1, -1)}
STAGE_MM = 25.
ABOVE_BEDDING_MM = 40.
LOW_SPEED = 5.
# Offline workspace for the recorded parking, which reached past x = -1100.
REPLAY_BOX = {'x': (-1500., 1050.), 'y': (-800., 800.), 'z': (-320., 900.)}


def stage_offset(seat, signs):
    """Snap the selected open sides to the axes of the taught stone."""
    rotation = stack.quat_to_R(seat.q)
    if rotation[2, 1] < math.cos(math.radians(8)):
        raise ValueError('taught demo seat must be level with the cups in their placement orientation')
    long_axis = rotation[:2, 0] / np.linalg.norm(rotation[:2, 0])
    cross_axis = np.array([-long_axis[1], long_axis[0]])
    x_axis = long_axis if abs(long_axis[0]) >= abs(cross_axis[0]) else cross_axis
    x_axis = x_axis * np.sign(x_axis[0])
    y_axis = np.array([-x_axis[1], x_axis[0]])
    return tuple(float(v) for v in STAGE_MM * (signs[0] * x_axis + signs[1] * y_axis))


def waypoints(seat, slide, carry_z):
    dx, dy, lift = slide
    above = seat.moved(dz=lift)
    stage = above.moved(dx, dy)
    if carry_z < stage.z + stack.H + 10.:
        raise ValueError('carry height must clear the whole paver before the lateral staging move')
    return (stage.moved(dz=carry_z - stage.z), stage.moved(dz=30.), stage, above, seat)


def demo_plan(store, orders, settings, box):
    pick = run.load_pose(store, settings['ref_pose'])
    targets = []
    for order in orders:
        seat = run.load_pose(store, f'plan_{order}')
        slide = (*stage_offset(seat, SLOTS[order]), ABOVE_BEDDING_MM)
        carry = max(seat.z + ABOVE_BEDDING_MM + stack.H + 10., pick.z + run.FIRST_TOUCH_ABOVE_PRESSED + 150.)
        target = dict(stone=order, pick=pick, place=seat, carry_z=carry, column=0, layer=0,
                      guarded_descent_mm=ABOVE_BEDDING_MM, slide=slide)
        errors = run.check_plan([target], box, run.Recipe())
        if errors or any(not box[axis][0] <= getattr(pose, axis) <= box[axis][1]
                         for pose in waypoints(seat, slide, carry) for axis in 'xyz'):
            raise ValueError(f'plan_{order}: ' + (', '.join(errors) or 'staged path leaves the workspace'))
        targets.append(target)
    return targets


def patch_height(scan, stone):
    """Median of nine interior patches; stray depth points alone cannot vote for a layer."""
    points = plan2.raw_depth(scan)
    points = points[np.isfinite(points).all(axis=1)]
    axes = np.array([stack.rz(stone.yaw, (0, 1)), stack.rz(stone.yaw, (1, 0))]).T
    half = np.array([80., 35.])
    uv = (points[:, :2] - [stone.x, stone.y]) @ axes
    inside = np.all(np.abs(uv) < half, axis=1)
    bins = ((uv[inside] + half) * (1.5 / half)).astype(int)
    keys = bins[:, 0] * 3 + bins[:, 1]
    heights = points[inside, 2]
    patches = [float(np.median(heights[keys == i])) for i in range(9) if np.count_nonzero(keys == i) >= 6]
    if len(patches) < 6 or np.ptp(np.percentile(patches, [10, 90])) > 15.:
        raise ValueError(f'{scan.name}: wrist depth has too little or inconsistent support on this paver')
    return float(np.median(patches))


def verify_pick(stone, first, second, settings, allowed_layer):
    if stone.layer != allowed_layer:
        raise ValueError(f'camera candidate is on layer {stone.layer}; this demo uses taught layer {allowed_layer}')
    expected = settings['layer_top_z'] + allowed_layer * settings['layer_pitch']
    heights = [patch_height(scan, stone) for scan in (first, second)]
    if (abs(heights[0] - heights[1]) > 12. or abs(heights[0] - stone.top_z) > 12.
            or any(abs(z - expected) > 18. for z in heights)):
        raise ValueError(f'wrist depth {heights[0]:.1f}/{heights[1]:.1f} disagrees with the candidate or taught layer')
    return heights


def set_down(robot, x, y, touch_z, q, conf, *, slide, slow_descent_mm, before_descent, before_release,
             confirm, capture=None):
    seat = Pose(x, y, touch_z + run.FIRST_TOUCH_ABOVE_PRESSED, q, conf)
    here = robot.pose()
    aligned_high = seat.moved(dz=here.z - seat.z)
    run3.require_recovery_pose(here, aligned_high, 'at carry height before demo slide', position_mm=.75)
    try:
        high, approach, stage, above, seat = waypoints(seat, slide, here.z)
    except ValueError as exc:
        raise RobotError(str(exc)) from exc

    def move(target, speed, purpose):
        print(f'{purpose} to ({target.x:.1f}, {target.y:.1f}, {target.z:.1f}) at {speed:g} mm/s')
        robot.move(target, speed=speed, linear=True)
        run3.require_recovery_pose(robot.pose(), target, purpose, position_mm=.75, rotation_deg=.5)

    move(high, 20., 'stage sideways while high')
    if capture is not None:
        capture()
    before_descent()
    run3.require_recovery_pose(robot.pose(), high, 'confirm clear staging path before descent', position_mm=.75)
    move(approach, 30., 'lower above open entry')
    move(stage, LOW_SPEED, 'lower to 40 mm above bedding')
    if not confirm('Confirm the held paver and cups have clearance along the horizontal path. Slide?'):
        raise run.Stopped('horizontal slide declined')
    run3.require_recovery_pose(robot.pose(), stage, 'confirm horizontal slide', position_mm=.75)
    move(above, LOW_SPEED, 'slide horizontally above the taught seat')
    if not confirm('Check paver alignment and clear joints. Lower vertically the final 40 mm?'):
        raise run.Stopped('final vertical descent declined')
    run3.require_recovery_pose(robot.pose(), above, 'confirm final vertical descent', position_mm=.75)
    move(seat, LOW_SPEED, 'lower vertically to the taught seat')
    before_release()
    run3.require_recovery_pose(robot.pose(), seat, 'verify seated pose before release', position_mm=.75, rotation_deg=.5)
    robot.vacuum(False)
    time.sleep(1.)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='run5 demo', description=__doc__)
    targets = parser.add_mutually_exclusive_group()
    targets.add_argument('--slot', type=int, choices=SLOTS, help='place one paver (default: 158)')
    targets.add_argument('--two', action='store_true', help='place at 158 and then 157')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--execute', action='store_true', help='use the real robot with operator confirmations')
    mode.add_argument('--replay', action='append', type=Path, nargs=2, metavar=('FAR', 'CLOSE'),
                      help='rehearse from a saved wrist pair, once per slot')
    parser.add_argument('--recorded-stone', action='append', type=float, nargs=4, metavar=('X', 'Y', 'TOP_Z', 'YAW'),
                        help='detection stored with each replay wrist pair')
    parser.add_argument('--positions', type=Path, default=POSITIONS)
    parser.add_argument('--handeye', type=Path, default=stack.HANDEYE_CANDIDATES[0])
    parser.add_argument('--stack', type=Path, default=stack.SITE_FILE, help='settings for the taught pile layer')
    parser.add_argument('--pile-view', default='pile_view')
    parser.add_argument('--pick-layer', type=int, default=0, help='layer relative to the taught pick height')
    parser.add_argument('--output', type=Path, default=RUNS / 'run5' / 'demo')
    a = parser.parse_args(argv)
    if bool(a.replay) != bool(a.recorded_stone):
        parser.error('--replay FAR CLOSE and --recorded-stone X Y TOP_Z YAW are used together')
    if a.replay and not np.isfinite(a.recorded_stone).all():
        parser.error('supply finite recorded detection coordinates')
    orders = list(SLOTS) if a.two else [a.slot or 158]
    if a.replay and (len(a.replay) != len(orders) or len(a.recorded_stone) != len(orders)):
        parser.error('provide one wrist pair and its detection per slot')
    robot = None
    try:
        store = json.loads(a.positions.read_text())
        settings = {**stack.site(a.stack), 'port_2d': WRIST_PORT_2D, 'port_3d': WRIST_PORT_3D}
        taught = demo_plan(store, orders, settings, REPLAY_BOX)
        for target in taught:
            print(f"plan_{target['stone']}: taught seat {target['place']} | stage delta {target['slide']}")
        if not (a.execute or a.replay):
            return 0

        a.output.mkdir(parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix='live-' if a.execute else 'replay-', dir=a.output))
        print(f'Run directory: {directory}')
        evidence = []
        calibration = json.loads(a.handeye.read_text())

        def confirm(question):
            if not a.execute:
                return True
            try:
                return run3.ask(question.removesuffix(' [y/N] '))
            except EOFError:
                return False

        if a.execute:
            if a.pile_view not in store:
                raise ValueError(f'teach {a.pile_view} before using the wrist camera for pickup')
            if not confirm('Are the taught seats empty, open on the specified sides and still valid for this parking?'):
                return 2
            detector = pick3.detector()
            robot = connect(sim=False)
            box = run.workspace_box(robot)
            if not box or not robot.state().ready_to_move:
                raise RobotError('live workspace or motion state unavailable')
            taught = demo_plan(store, orders, settings, box)

            def find_pick(rb, target):
                folder = directory / f"plan_{target['stone']}"
                folder.mkdir()

                def grab(name):
                    return run3.stable_capture(rb, settings, calibration, name, folder)

                def accept(stone, close):
                    try:
                        heights = verify_pick(stone, close, grab(close.name + '_check'), settings, a.pick_layer)
                    except ValueError as exc:
                        print(f'Pick skipped: {exc}')
                        return False
                    evidence.append({'order': target['stone'], 'depth_patch_heights_mm': heights})
                    return True

                return pick3.camera_pick(rb, store, folder, s=settings, det=detector, grab=grab,
                                         scan_pose=a.pile_view, box=box, accept=accept)[0]
        else:
            picks = {}
            for order, paths, detection in zip(orders, a.replay, a.recorded_stone):
                far, close = [run3.load_recording(path, a.handeye, wrist_only=True) for path in paths]
                x, y, height, yaw = detection
                layer = round((height - settings['layer_top_z']) / settings['layer_pitch'])
                stone = stack.Stone(x, y, yaw, True, height, layer, height, 0., yaw=yaw)
                heights = verify_pick(stone, close, far, settings, a.pick_layer)
                evidence.append({'order': order, 'wrist_pair': [str(p) for p in paths], 'depth_patch_heights_mm': heights})
                picks[order] = stack.pick_pose(stone, pick3.reference(store, settings), settings)
            box = REPLAY_BOX
            robot = fake.FakeRobot(start=Pose(-800., 0., 300.), time_scale=0., verbose=False, limits=box)

            def find_pick(_robot, target):
                return picks[target['stone']]

        def place(rb, *args, **kwargs):
            def capture():
                try:
                    name = f'entry_{len(evidence)}'
                    run3.stable_capture(rb, settings, calibration, name, directory)
                    print(f'Wrist entry photo: {directory / (name + ".png")}')
                except (ValueError, OSError, RuntimeError, cv2.error) as exc:
                    raise run.Stopped(f'wrist entry capture failed: {exc}') from exc

            set_down(rb, *args, **kwargs, confirm=confirm, capture=capture if a.execute else None)

        def held(rb, info):
            try:
                return (run.held_ask if a.execute else run.held_auto)(rb, info)
            except EOFError as exc:
                raise run.Stopped('held check input closed') from exc

        log = run.run(robot, taught, held_check=held, confirm=confirm, log_path=directory / 'motion.json',
                      meta={'mode': 'live' if a.execute else 'replay', 'wrist_evidence': evidence},
                      pick_provider=find_pick, box=box, place_held=place, sleep=None if a.execute else lambda _: None)
        if a.replay:
            (directory / 'commands.json').write_text(json.dumps(robot.log, default=vars, indent=2))
        print(f"{log['placed']} of {len(taught)} pavers placed, {log['result']}")
        return 0 if log['result'] == 'done' else 2
    except (ValueError, OSError, RuntimeError, ImportError, EOFError, cv2.error) as exc:
        print(f'Demo stopped: {exc}')
        return 2
    finally:
        if robot is not None:
            robot.close()
