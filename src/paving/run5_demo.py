"""Place an already-held paver at a taught demo seat."""
from __future__ import annotations

import argparse
import json
import math
import tempfile
import time
from dataclasses import asdict
from pathlib import Path

import cv2
import numpy as np

from . import plan2, run, run3, stack
from .config import POSITIONS, RUNS, WRIST_PORT_2D, WRIST_PORT_3D
from .robot import RobotError, connect, fake

# Open sides for each taught seat in the recorded parking orientation.
SLOTS = {158: (1, 0), 157: (-1, -1)}
STAGE_MM = 25.
ABOVE_BEDDING_MM = 40.
LOW_SPEED = 5.
REPLAY_BOX = {'x': (-1500., 1050.), 'y': (-800., 800.), 'z': (-320., 900.)}


def stage_offset(seat, signs):
    """Snap the selected open sides to the axes of the taught stone."""
    rotation = stack.quat_to_R(seat.q)
    if not np.isfinite(rotation).all() or rotation[2, 1] < math.cos(math.radians(8)):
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
        raise ValueError('carry height must clear the whole paver before lateral staging')
    return (stage.moved(dz=carry_z - stage.z), stage.moved(dz=30.), stage, above, seat)


def demo_plan(store, orders):
    targets = []
    for order in orders:
        seat = run.load_pose(store, f'plan_{order}')
        slide = (*stage_offset(seat, SLOTS[order]), ABOVE_BEDDING_MM)
        targets.append({'stone': order, 'place': seat, 'slide': slide, 'carry_z': seat.z + 150.})
    return targets


def wrist_evidence(scan, target, settings):
    """Summarize wrist coverage over the stage and seat for operator review."""
    seat = target['place']
    rotation = stack.quat_to_R(seat.q)
    center = np.array([seat.x, seat.y, seat.z]) + rotation @ [settings['along_mm'], 0., settings['out_mm']]
    long_axis = rotation[:2, 0] / np.linalg.norm(rotation[:2, 0])
    axes = np.column_stack((long_axis, [-long_axis[1], long_axis[0]]))
    half = np.array([stack.L, stack.W]) / 2
    shift = np.array(target['slide'][:2]) @ axes
    low, high = np.minimum(0., shift) - half, np.maximum(0., shift) + half
    points = plan2.raw_depth(scan)
    points = points[np.isfinite(points).all(axis=1) & (points[:, 2] < seat.z)]
    uv = (points[:, :2] - center[:2]) @ axes
    inside = ((uv >= low) & (uv < high)).all(axis=1)
    bins = ((uv[inside] - low) / (high - low) * [6, 3]).astype(int)
    keys = bins[:, 0] * 3 + bins[:, 1]
    heights = points[inside, 2]
    medians = [float(np.median(heights[keys == i])) for i in range(18) if np.count_nonzero(keys == i) >= 6]
    return {'file': scan.name, 'samples_in_region': len(heights), 'supported_regions': len(medians),
            'total_regions': 18, 'status': 'for visual review' if len(medians) >= 12 else 'inconclusive',
            'median_surface_z_mm': float(np.median(medians)) if medians else None}


def execute_held(robot, target, box, confirm, capture=None, save=lambda _: None, sleep=time.sleep):
    """Transfer a held paver, slide at constant Z, then lower and release at the taught seat."""
    seat = target['place']
    report = {'order': target['stone'], 'result': 'awaiting handoff', 'suction_left_on': True,
              'seat': asdict(seat), 'reached': [], 'wrist': []}

    def step(label, action):
        action()
        report['reached'].append({'step': label, 'pose': asdict(robot.pose())})
        save(report)

    def move(target, speed, label):
        def checked_move():
            robot.move(target, speed=speed, linear=True)
            run3.require_recovery_pose(robot.pose(), target, label, position_mm=.75, rotation_deg=.5)
        print(f'{label} to ({target.x:.1f}, {target.y:.1f}, {target.z:.1f}) at {speed:g} mm/s')
        step(label, checked_move)

    def check(question):
        if not confirm(question):
            raise run.Stopped(question)

    try:
        here = robot.pose()
        carry_z = max(here.z, target['carry_z'])
        high, approach, stage, above, seat = waypoints(seat, target['slide'], carry_z)
        aligned_high = seat.moved(dz=carry_z - seat.z)
        poses = (here, aligned_high, high, approach, stage, above, seat)
        if any(not box[k][0] <= getattr(pose, k) <= box[k][1] for pose in poses for k in 'xyz'):
            raise RobotError('held starting pose or placement path is outside the workspace')
        check(f"Confirm the paver is already held flat and centred, plan_{target['stone']} is empty, and the carry is clear. Start placement?")
        report['result'] = 'placing'
        save(report)
        if here.z < carry_z:
            move(here.moved(dz=carry_z - here.z), 20., 'lift the held paver before carry')
        if robot.pose() != aligned_high:
            run.go_above(robot, seat, carry_z, run.Recipe(), True, step)
        run3.require_recovery_pose(robot.pose(), aligned_high, 'above taught demo seat', position_mm=.75)
        move(high, 20., 'stage sideways while high')
        if capture is not None:
            report['wrist'].append(capture('before'))
            save(report)
        check('Confirm there is clear space on the open side. Lower to the slide height?')
        run3.require_recovery_pose(robot.pose(), high, 'confirm clear staging path', position_mm=.75)
        move(approach, 30., 'lower above open entry')
        move(stage, LOW_SPEED, 'lower to 40 mm above bedding')
        check('Confirm the held paver and cups have clearance along the horizontal path. Slide?')
        run3.require_recovery_pose(robot.pose(), stage, 'confirm horizontal slide', position_mm=.75)
        move(above, LOW_SPEED, 'slide horizontally above the taught seat')
        check('Check alignment and clear joints. Lower vertically the final 40 mm?')
        run3.require_recovery_pose(robot.pose(), above, 'confirm final vertical descent', position_mm=.75)
        move(seat, LOW_SPEED, 'lower vertically to the taught seat')
        check('Confirm the paver rests flat on the bedding. Release suction?')
        run3.require_recovery_pose(robot.pose(), seat, 'verify seated pose before release', position_mm=.75, rotation_deg=.5)
        robot.vacuum(False)
        report['suction_left_on'] = False
        report['result'] = 'released'
        save(report)
        sleep(1.)
        move(aligned_high, 20., 'lift vertically after release')
        if capture is not None:
            move(high, 20., 'return to wrist observation pose')
            report['wrist'].append(capture('after'))
        report['result'] = 'done'
    except KeyboardInterrupt:
        report['result'] = 'interrupted'
    except (ValueError, OSError, RuntimeError, cv2.error) as exc:
        report.update(result='stopped', error=str(exc))
    save(report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog='run5', description=__doc__)
    targets = parser.add_mutually_exclusive_group()
    targets.add_argument('--slot', type=int, choices=SLOTS, help='taught seat (default: 158)')
    targets.add_argument('--two', action='store_true', help='preview or simulate both seats, 158 then 157')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--execute', action='store_true', help='place the paver that is already held on the real robot')
    mode.add_argument('--simulate', action='store_true', help='start with a held paver on a simulated robot')
    parser.add_argument('--wrist-recording', type=Path, action='append', help='saved wrist RGB-D view for simulation review, repeat to add views')
    parser.add_argument('--positions', type=Path, default=POSITIONS)
    parser.add_argument('--handeye', type=Path, default=stack.HANDEYE_CANDIDATES[0])
    parser.add_argument('--output', type=Path, default=RUNS / 'run5' / 'demo')
    a = parser.parse_args(argv)
    if a.execute and a.two:
        parser.error('select one live seat per handoff of a held paver')
    if a.wrist_recording and not a.simulate:
        parser.error('--wrist-recording requires --simulate')
    orders = list(SLOTS) if a.two else [a.slot or 158]
    robot = None
    try:
        store = json.loads(a.positions.read_text())
        targets = demo_plan(store, orders)
        for target in targets:
            print(f"plan_{target['stone']}: taught seat {target['place']} | stage delta {target['slide']}")
        if not (a.execute or a.simulate):
            return 0
        a.output.mkdir(parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix='live-' if a.execute else 'sim-', dir=a.output))
        print(f'Run directory: {directory}')
        settings = {**stack.site(), 'port_2d': WRIST_PORT_2D, 'port_3d': WRIST_PORT_3D}
        if a.execute:
            calibration = json.loads(a.handeye.read_text())
            robot = connect(sim=False)
            box = run.workspace_box(robot)
            if not box or not robot.state().ready_to_move:
                raise RobotError('live workspace or motion state unavailable')
        else:
            box = REPLAY_BOX
        recordings = [run3.load_recording(path, a.handeye, wrist_only=True) for path in a.wrist_recording or []]

        def confirm(question):
            if not a.execute:
                return True
            try:
                return run3.ask(question)
            except EOFError:
                return False

        for target in targets:
            folder = directory / f"plan_{target['stone']}"
            folder.mkdir()
            if a.simulate:
                seat = target['place']
                start = seat.moved(dx=20., dz=target['carry_z'] - seat.z + 20.)
                robot = fake.FakeRobot(start=start, time_scale=0., verbose=False, limits=box)
                robot.vacuum(True)
                robot.log.clear()
                evidence = [wrist_evidence(scan, target, settings) for scan in recordings]
                (folder / 'archived-wrist.json').write_text(json.dumps(evidence, indent=2))

            def capture(name):
                try:
                    scan = run3.stable_capture(robot, settings, calibration, name, folder)
                    evidence = wrist_evidence(scan, target, settings)
                    print(f"Wrist {name}: {evidence['status']}. Photo {folder / (name + '.png')}")
                    return evidence
                except (ValueError, OSError, RuntimeError, ImportError, cv2.error) as exc:
                    print(f'Wrist {name} capture: {exc}')
                    return {'file': name, 'status': 'inconclusive', 'error': str(exc)}

            def save(report):
                pending = folder / 'motion.tmp'
                pending.write_text(json.dumps(report, indent=2))
                pending.replace(folder / 'motion.json')

            sleep = time.sleep if a.execute else lambda _: None
            report = execute_held(robot, target, box, confirm, capture if a.execute else None, save, sleep)
            if a.simulate:
                (folder / 'commands.json').write_text(json.dumps(robot.log, default=vars, indent=2))
            print(f"plan_{target['stone']}: {report['result']}")
            if report['result'] != 'done':
                if report.get('error'):
                    print(report['error'])
                if report['suction_left_on']:
                    print('Inspect and support the held paver. Suction has not been released by the program.')
                return 130 if report['result'] == 'interrupted' else 2
        return 0
    except (ValueError, OSError, RuntimeError, ImportError, cv2.error) as exc:
        print(f'Demo stopped: {exc}')
        return 2
    finally:
        if robot is not None:
            robot.close()
