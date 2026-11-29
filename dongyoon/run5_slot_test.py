"""Rehearse or supervise Run 5 slide-in and vertical recovery with one held paver."""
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

from src.paving import held_paver, run, run3, run5_demo, stack
from src.paving.config import POSITIONS, REPO, RUNS, WRIST_PORT_2D, WRIST_PORT_3D
from src.paving.robot import Pose, RobotError, connect, fake

ARCHIVED_POSITIONS = REPO / 'src' / 'paving' / 'run2_config' / 'positions.json'
CARRY_MM = 150.
GUARD_MM = 90.
LOW_SPEED = 5.
POSITION_MM = .75
ROTATION_DEG = .5
MAX_VERTICAL_ATTEMPTS = 3


def checked_pose(actual, target, label):
    run3.require_recovery_pose(actual, target, label, position_mm=POSITION_MM, rotation_deg=ROTATION_DEG)


def checked_workspace(box, *poses):
    if any(not box[axis][0] <= getattr(pose, axis) <= box[axis][1] for pose in poses for axis in 'xyz'):
        raise RobotError('placement waypoint or arm pose is outside the active workspace')


def require_ready(robot):
    state = robot.state()
    if not state.ready_to_move or state.op_mode.upper() != 'AUTO':
        raise RobotError('controller must be in Auto with motors and RAPID running')


def point_on_segment(actual, start, end):
    """Accept only a stop proven to be partway through the last low-speed motion."""
    a = np.array([start.x, start.y, start.z])
    b = np.array([end.x, end.y, end.z])
    d = b - a
    length = float(np.linalg.norm(d))
    traveled = float((np.array([actual.x, actual.y, actual.z]) - a) @ d) / length
    if not POSITION_MM < traveled < length - POSITION_MM:
        raise RobotError('stop is outside the interior of the commanded segment')
    checked_pose(actual, Pose(*(a + d * (traveled / length)), start.q, start.conf), 'contact location')


def bounded_correction(seat, taught, previous, *, new_path):
    if not np.isfinite([seat.x, seat.y, seat.z, *seat.q]).all():
        raise ValueError('invalid corrected placement geometry')
    if math.hypot(seat.x - taught.x, seat.y - taught.y) > 15. or abs(seat.z - taught.z) > 5.:
        raise ValueError('correction exceeds the 15 mm XY or 5 mm Z limit; recheck the taught seat')
    run3.require_recovery_pose(seat, Pose(seat.x, seat.y, seat.z, taught.q), 'correction rotation exceeds 8°',
                              position_mm=POSITION_MM, rotation_deg=8.)
    if not new_path:
        try:
            checked_pose(seat, previous, 'correction check')
        except RobotError:
            return
        raise ValueError('no meaningful correction for the blocked vertical path')


def depth_correction(scan, view, seat, taught, grip):
    """Fit the held brick and solve for the flange pose that seats its top level."""
    rotation = stack.quat_to_R(taught.q)
    u = rotation[:, 0].copy()
    u[2] = 0.
    u /= np.linalg.norm(u)
    up = np.array([0., 0., 1.])
    axes = np.column_stack((u, np.cross(up, u), up))
    length, depth, across = grip
    centre = np.array([taught.x, taught.y, taught.z]) + rotation @ [length, -depth, across]
    expected = centre + [view.x - seat.x, view.y - seat.y, view.z - seat.z]
    size = np.array([stack.L, stack.W])
    face = held_paver.measure(scan.B, expected, axes, size)
    diagnostic = held_paver.alignment(face, expected, axes, size, stack.H)
    top_at_view = centre + [0., 0., view.z - taught.z]
    adjusted = held_paver.corrected_seat(face, view, top_at_view, axes).moved(dz=taught.z - view.z)
    return adjusted, diagnostic


def manual_correction(_, seat, taught):
    value = input('Enter measured flange correction from the taught seat (dX dY dZ in ABB mm and '
                  'dRoll dPitch dYaw about ABB XYZ in degrees), or enter stop: ').strip()
    if not value or value.lower() == 'stop':
        raise run.Stopped('measured correction unavailable')
    dx, dy, dz, roll, pitch, yaw = map(float, value.split())
    if not np.isfinite([dx, dy, dz, roll, pitch, yaw]).all() or max(abs(roll), abs(pitch), abs(yaw)) > 8.:
        raise ValueError('enter finite corrections with each angle within 8°')
    r, p, y = np.radians([roll, pitch, yaw]) / 2
    qr = np.array([math.cos(r), math.sin(r), 0., 0.])
    qp = np.array([math.cos(p), 0., math.sin(p), 0.])
    qy = np.array([math.cos(y), 0., 0., math.sin(y)])

    def compose(a, b):
        return np.r_[a[0] * b[0] - a[1:] @ b[1:],
                     a[0] * b[1:] + b[0] * a[1:] + np.cross(a[1:], b[1:])]

    q = compose(compose(compose(qy, qp), qr), np.asarray(taught.q))
    return Pose(taught.x + dx, taught.y + dy, taught.z + dz, tuple(q), seat.conf), {
        'source': 'operator measurement', 'delta_mm': [dx, dy, dz], 'base_angles_deg': [roll, pitch, yaw]}


def execute(robot, seat, slide, box, method, confirm, correct, verify_alignment,
            capture=lambda _: None, save=lambda _: None, sleep=time.sleep, check_vacuum=lambda _: None):
    """Keep suction until flat seating. Recover only from a located, confirmed contact."""
    report = {'method': method, 'taught': asdict(seat), 'suction': 'handoff unconfirmed',
              'result': 'preflight', 'events': []}
    taught = seat

    def record(event, **values):
        report['events'].append({'event': event, **values})
        save(report)

    def ask(message):
        before = robot.pose()
        answer = confirm(message)
        checked_pose(robot.pose(), before, 'arm moved during operator review')
        return answer

    def require(message):
        if not ask(message):
            raise run.Stopped(message)

    def move(target, speed, label):
        require_ready(robot)
        checked_workspace(box, target)
        print(f'{label}: ({target.x:.1f}, {target.y:.1f}, {target.z:.1f}), {speed:g} mm/s')
        record('command', step=label, target=asdict(target))
        robot.move(target, speed=speed, linear=True)
        actual = robot.pose()
        checked_pose(actual, target, label)
        record('reached', step=label, pose=asdict(actual))

    def guarded_move(start, end, label):
        checked_pose(robot.pose(), start, label + ' start')
        check_vacuum(True)
        try:
            move(end, LOW_SPEED, label)
        except RobotError as exc:
            actual = robot.pose()
            try:
                point_on_segment(actual, start, end)
            except RobotError as pose_error:
                raise RobotError(f'{label}: {exc}. Recovery withheld: {pose_error}') from exc
            record('short motion', step=label, pose=asdict(actual), error=str(exc))
            return label, actual
        return None

    def lower(start):
        verify_alignment(robot.pose(), seat, 'before_descent')
        require('Confirm paver level, both cups holding, and the remaining vertical sweep and joints clear. Lower?')
        blocked = guarded_move(start, seat, 'vertical seating')
        if blocked:
            return blocked
        if not ask('Paver physically seated flat, supported by the sand at the verified height and clear of neighbours? '
                   'Release suction?'):
            record('seating declined', pose=asdict(robot.pose()))
            return 'flat seating declined', robot.pose()
        checked_pose(robot.pose(), seat, 'before release')
        return None

    def recover(blocked):
        nonlocal seat
        label, here = blocked
        report['result'] = 'contact review'
        record('recovery stop', step=label, pose=asdict(here))
        require('Confirm actual paver contact, both cups still holding and a straight lift clear. If RAPID stopped, '
                'check the pendant event, restore Auto and RAPID while stationary, then approve the lift. Lift vertically?')
        checked_pose(robot.pose(), here, 'contact review changed the retreat start')
        check_vacuum(True)
        apex = here.moved(dz=carry_z - here.z)
        move(apex, LOW_SPEED, 'vertical withdrawal with held paver')
        previous = seat
        seat, evidence = correct(apex, seat, taught)
        checked_pose(robot.pose(), apex, 'arm moved while measuring correction')
        bounded_correction(seat, taught, previous, new_path=label in ('horizontal slide', 'open-side lowering'))
        checked_workspace(box, seat, at_height(seat))
        record('correction', seat=asdict(seat), **evidence)
        require('Review the measured correction, held paver and clearance at carry height. Move above the corrected seat?')

    def at_height(pose):
        return pose.moved(dz=carry_z - pose.z)

    def picture(name):
        evidence = capture(name)
        if evidence is not None:
            record('wrist recording', **evidence)

    try:
        require_ready(robot)
        here = robot.pose()
        carry_z = here.z
        if not CARRY_MM <= here.z - taught.z <= CARRY_MM + 70.:
            raise RobotError('start with the held paver 150–220 mm vertically above the taught seating height')
        high = at_height(taught)
        if math.hypot(here.x - high.x, here.y - high.y) > 60:
            raise RobotError('start with the held paver within 60 mm XY of the taught seat, over the bed')
        checked_pose(here, Pose(here.x, here.y, here.z, taught.q), 'starting tool orientation')
        dx, dy = slide
        observation = high.moved(dx, dy) if method == 'slide' else high
        checked_workspace(box, here, high, taught, observation)
        require('Confirm current parking, taught seat and bed height, empty slot, paver held centred by both cups, '
                'and clear carry-height path. Start the placement test?')
        check_vacuum(True)
        report.update(result='placing', suction='held by operator confirmation')
        record('handoff confirmed', pose=asdict(here))
        move(observation, 15., 'position at carry height')
        picture('before')

        blocked = None
        if method == 'slide':
            stage = taught.moved(dx, dy, run5_demo.ABOVE_BEDDING_MM)
            above_seat = taught.moved(dz=run5_demo.ABOVE_BEDDING_MM)
            start = taught.moved(dx, dy, GUARD_MM)
            verify_alignment(robot.pose(), taught, 'before_slide_entry')
            require('Confirm the whole paver, cups and camera clear the open-side lowering and slide path. Stage?')
            move(start, 15., 'approach above open side')
            blocked = guarded_move(start, stage, 'open-side lowering')
            if blocked is None:
                verify_alignment(robot.pose(), taught, 'before_slide')
                require('Confirm the paver is still level and the horizontal sweep is clear at 40 mm. Slide?')
                blocked = guarded_move(stage, above_seat, 'horizontal slide')
            if blocked is None:
                blocked = lower(above_seat)
            if blocked is not None:
                recover(blocked)

        if method == 'vertical' or blocked is not None:
            for attempt in range(1, MAX_VERTICAL_ATTEMPTS + 1):
                record('vertical attempt', attempt=attempt, seat=asdict(seat))
                move(at_height(seat), 15., 'centre above vertical seat')
                verify_alignment(robot.pose(), seat, f'vertical_{attempt}_at_carry')
                require('Confirm the corrected vertical approach and surrounding pavers are clear. Approach?')
                start = seat.moved(dz=GUARD_MM)
                move(start, 15., 'vertical approach above neighbouring pavers')
                blocked = lower(start)
                if blocked is None:
                    break
                if attempt == MAX_VERTICAL_ATTEMPTS:
                    record('retry limit', step=blocked[0], pose=asdict(blocked[1]))
                    raise RobotError('three vertical attempts exhausted; arrange a supervised withdrawal')
                recover(blocked)

        require_ready(robot)
        report['suction'] = 'release outcome unknown'
        record('release requested')
        robot.vacuum(False)
        sleep(1.)
        check_vacuum(False)
        report['suction'] = 'release acknowledged'
        record('release acknowledged')
        checked_pose(robot.pose(), seat, 'after release')
        move(at_height(seat), LOW_SPEED, 'vertical withdrawal after release')
        if method == 'slide':
            move(observation, 15., 'return to entry camera view')
        picture('after')
        report['result'] = 'released; inspection pending'
        require('Inspect from a safe stationary position. Do the measured joints, alignment and top height meet the agreed limits?')
        report['result'] = 'verified by operator'
    except KeyboardInterrupt:
        report.update(result='interrupted', error='operator interrupted the test')
    except (ValueError, OSError, RuntimeError, EOFError, cv2.error) as exc:
        report.update(result='stopped', error=str(exc))
    save(report)
    return report


class ContactRobot(fake.FakeRobot):
    """Inject a partial slide and/or two partial vertical descents in the motion rehearsal."""

    def __init__(self, seat, fault):
        super().__init__(start=seat.moved(dz=CARRY_MM), time_scale=0., verbose=False, limits=run5_demo.REPLAY_BOX)
        self.seat_z = seat.z
        self.slide_contact = fault in ('slide', 'both')
        self.vertical_contacts = 2 if fault in ('vertical', 'both') else 0

    def move(self, target, speed=50., linear=True, timeout=60.):
        here = self.pose()
        down = speed == LOW_SPEED and target.z < here.z
        slide = speed == LOW_SPEED and abs(target.z - here.z) < .01 and target != here
        if slide and self.slide_contact:
            self.slide_contact = False
        elif down and target.z == self.seat_z and self.vertical_contacts:
            self.vertical_contacts -= 1
        else:
            return super().move(target, speed, linear, timeout)
        return super().move(here.moved((target.x - here.x) / 2, (target.y - here.y) / 2,
                                      (target.z - here.z) / 2), speed, linear, timeout)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--slot', type=int, choices=run5_demo.SLOTS, help='default: 158')
    selection.add_argument('--two', action='store_true', help='preview or simulate 158 then 157')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--simulate', action='store_true')
    mode.add_argument('--execute', action='store_true')
    parser.add_argument('--method', choices=('slide', 'vertical'), default='slide')
    parser.add_argument('--simulate-contact', choices=('slide', 'vertical', 'both'))
    parser.add_argument('--positions', type=Path, help='current taught positions for live; defaults to the archive offline')
    parser.add_argument('--handeye', type=Path, help='wrist calibration for before/after photos and optional held checks')
    parser.add_argument('--wide-calibration', type=Path, help='calibrated fixed depth camera for held checks')
    parser.add_argument('--grip-mm', type=float, nargs=3, metavar=('ALONG', 'DOWN', 'ACROSS'),
                        help='measured flange-to-centred-brick-top offset in local +X, -Y, +Z; enables depth alignment')
    parser.add_argument('--output', type=Path, default=RUNS / 'run5' / 'slot-test')
    args = parser.parse_args(argv)
    if args.execute and args.two:
        parser.error('live testing accepts one held paver per invocation')
    if args.simulate_contact and (not args.simulate or args.method == 'vertical' and args.simulate_contact != 'vertical'):
        parser.error('select a simulated contact that matches the motion method')
    if args.wide_calibration and not args.grip_mm:
        parser.error('--wide-calibration requires measured --grip-mm ALONG DOWN ACROSS')
    if args.grip_mm and (not args.execute or not (args.handeye or args.wide_calibration)
                         or not np.isfinite(args.grip_mm).all() or args.grip_mm[1] <= 0):
        parser.error('depth alignment requires live mode, camera calibration and a finite measured grip with DOWN > 0')
    robot = None
    try:
        path = args.positions or (POSITIONS if args.execute else ARCHIVED_POSITIONS)
        store = json.loads(path.read_text())
        orders = list(run5_demo.SLOTS) if args.two else [args.slot or 158]
        targets = []
        for order in orders:
            name = f'plan_{order}'
            if name not in store:
                raise ValueError(f'{path} lacks {name}. Supply the current robot laptop positions with --positions.')
            seat = run.load_pose(store, name)
            slide = run5_demo.stage_offset(seat, run5_demo.SLOTS[order])
            if not args.execute:
                checked_workspace(run5_demo.REPLAY_BOX, seat)
            targets.append((order, seat, slide))
            print(f'{name}: seat ({seat.x:.1f}, {seat.y:.1f}, {seat.z:.1f}) mm, '
                  f'open-side offset ({slide[0]:.1f}, {slide[1]:.1f}) mm. Source {path}')
        if not (args.execute or args.simulate):
            return 0

        handeye = json.loads(args.handeye.read_text()) if args.handeye else None
        if args.wide_calibration:
            cfg = json.loads(args.wide_calibration.read_text())
            if not all(key in cfg for key in ('lens_fisheye', 'T_base_cam', 'rgb_lens_info')):
                raise ValueError('fixed camera calibration is missing required fields')
        args.output.mkdir(parents=True, exist_ok=True)
        root = Path(tempfile.mkdtemp(prefix='live-' if args.execute else 'sim-', dir=args.output))
        print(f'Run logs: {root}')
        if args.execute:
            robot = connect(sim=False)
            box = run.workspace_box(robot)
            if not box:
                raise RobotError('could not read live workspace limits')
        else:
            box = run5_demo.REPLAY_BOX
        settings = {**stack.site(), 'port_2d': WRIST_PORT_2D, 'port_3d': WRIST_PORT_3D}

        for order, seat, slide in targets:
            folder = root / f'plan_{order}'
            folder.mkdir()
            if args.simulate:
                robot = ContactRobot(seat, args.simulate_contact)
                robot.vacuum(True)
            evidence_number = 0

            def capture(name):
                if not handeye:
                    return None
                try:
                    scan = run3.stable_capture(robot, settings, handeye, name, folder)
                    return {'file': f'{scan.name}.npz', 'status': 'recorded for review'}
                except (ValueError, OSError, RuntimeError, cv2.error) as exc:
                    return {'file': name, 'status': 'inconclusive', 'error': str(exc)}

            def measure(view, current_seat, taught_seat, phase):
                nonlocal evidence_number
                evidence_number += 1
                name = f'held_{evidence_number:02d}_{phase}'
                if args.wide_calibration:
                    scan = run3.wide_capture(args.wide_calibration, name, folder)
                else:
                    scan = run3.stable_capture(robot, settings, handeye, name, folder)
                    checked_pose(Pose(*scan.tool, scan.q), view, 'held depth scan pose')
                checked_pose(robot.pose(), view, 'held depth measurement')
                solved, fit = depth_correction(scan, view, current_seat, taught_seat, args.grip_mm)
                evidence = {'source': 'depth', 'scan': f'{name}.npz', **fit}
                (folder / f'{name}.fit.json').write_text(json.dumps(evidence, indent=2))
                return solved, evidence

            def correct(view, current_seat, taught_seat):
                if args.simulate:
                    return current_seat.moved(dx=2.), {'source': 'simulated measurement'}
                if args.grip_mm:
                    return measure(view, current_seat, taught_seat, 'correction')
                return manual_correction(view, current_seat, taught_seat)

            def verify_alignment(view, current_seat, phase):
                if args.grip_mm:
                    _, fit = measure(view, current_seat, seat, phase)
                    if fit['xy_corner_error_mm'] > .75 or fit['height_error_mm'] > 1.5:
                        raise ValueError(f'{phase}: held paver pose exceeds depth alignment tolerance')

            def save(result):
                temporary = folder / 'motion.tmp'
                temporary.write_text(json.dumps({'order': order, 'positions': str(path),
                                                 'execution': 'live' if args.execute else 'simulation',
                                                 **result}, indent=2))
                temporary.replace(folder / 'motion.json')

            def check_vacuum(on):
                if args.execute:
                    state = robot.rws.first_state(robot.rws.get('/rw/iosystem/signals/ABB_Scalable_IO_0_DO1'))
                    if state.get('lvalue') != ('0' if on else '1'):
                        raise RobotError('suction valve output does not match the expected state; inspect at the pendant')

            confirm = (lambda _: True) if args.simulate else run3.ask
            sleep = (lambda _: None) if args.simulate else time.sleep
            result = execute(robot, seat, slide, box, args.method, confirm, correct, verify_alignment,
                             capture if args.execute else lambda _: None, save, sleep, check_vacuum)
            verdict = 'simulation passed' if args.simulate and result['result'] == 'verified by operator' else result['result']
            print(f"plan_{order}: {verdict}; suction: {result['suction']}")
            if result['result'] != 'verified by operator':
                print(result.get('error', 'inspection incomplete'))
                return 130 if result['result'] == 'interrupted' else 2
        return 0
    except (ValueError, OSError, RuntimeError, ImportError, KeyError, cv2.error) as exc:
        print(f'Run 5 test stopped: {exc}')
        return 2
    finally:
        if robot is not None:
            robot.close()


if __name__ == '__main__':
    raise SystemExit(main())
