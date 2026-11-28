"""Replay Plan 2 camera decisions or acquire live views for one supervised stone."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import tempfile
import time
from dataclasses import asdict
from pathlib import Path

import cv2
import numpy as np

from . import placement_verify, plan, plan2, run, stack
from .config import POSITIONS, REPO, RUNS
from .robot import Pose, RobotError, connect


def view_spec(value):
    role, sep, source = value.partition('=')
    if role not in ('overview', 'pile', 'bed', 'close') or not sep or not source:
        raise argparse.ArgumentTypeError('expected overview|bed|pile|close=SOURCE')
    return role, source


def ask(message):
    return input(message + ' [y/N] ').strip().lower() == 'y'


def stable_capture(robot, settings, handeye, name, directory):
    before = robot.pose()
    scan = stack.grab_scan(robot, settings, handeye, name, directory)
    after = robot.pose()
    for pose in (before, after):
        drift = math.dist((pose.x, pose.y, pose.z), scan.tool)
        rotation = abs(float(np.dot(pose.q, scan.q))) / (np.linalg.norm(pose.q) * np.linalg.norm(scan.q))
        if drift > 1 or rotation < math.cos(math.radians(0.5)):
            raise ValueError('wrist moved during capture; discard observation')
    (directory / f'{name}.camera.json').write_text(json.dumps(
        {'camera': 'wrist', 'calibration': handeye, 'captured_at': time.time()}))
    return scan


def load_recording(path, handeye, wrist_only=False):
    if path.is_dir():
        meta = json.loads((path/'meta.json').read_text())
        moved = meta.get('moved_during_shot_mm')
        if meta.get('camera_error') or moved is None or not 0 <= moved <= 1:
            raise ValueError(f'failed or moving capture: {path}')
        calibration = Path(handeye).read_bytes()
        recorded = (meta.get('handeye') or {}).get('sha1')
        if recorded and hashlib.sha1(calibration).hexdigest()[:12] != recorded:
            raise ValueError(f'capture needs the original hand-eye calibration: {path}')
        pose = meta['robot_before']['pose']
        after = meta['robot_after']['pose']
        qa, qb = np.asarray(pose['q'], dtype=float), np.asarray(after['q'], dtype=float)
        if any(q.shape != (4,) or not np.isfinite(q).all() or np.linalg.norm(q) < 1e-8 for q in (qa, qb)):
            raise ValueError(f'invalid wrist orientation: {path}')
        if abs(qa @ qb) / (np.linalg.norm(qa)*np.linalg.norm(qb)) < math.cos(math.radians(0.5)):
            raise ValueError(f'wrist rotated during capture: {path}')
        image = cv2.imread(str(path/'port0_O3R222_rgb.jpg'))
        points = stack.colour_points(np.load(path/'port2_O3R222_xyz.npy'), np.load(path/'port2_O3R222_distance.npy'))
        return stack.make_scan(image, points, [pose[k] for k in ('x','y','z')], pose['q'],
                               json.loads(calibration), path.name)
    sidecar = path.with_suffix('.camera.json')
    if not sidecar.exists():
        return stack.load_scan(path, handeye)
    record = json.loads(sidecar.read_text())
    if wrist_only and record['camera'] != 'wrist':
        raise ValueError('close pickup and inspection require wrist recordings')
    image = cv2.imread(str(path.with_suffix('.png')))
    if image is None:
        raise ValueError(f'missing image for {path}')
    with np.load(path) as saved:
        return stack.make_scan(image, saved['P'], saved['tool'], saved['q'], record['calibration'], path.stem)


def wide_capture(config_path, name, directory):
    """Fixed camera extrinsics in the arm base; T_base_cam.t_m is in metres."""
    cfg = json.loads(config_path.read_text())
    he = {'lens_fisheye': cfg['lens_fisheye'], 'T_tool0_cam': cfg['T_base_cam']}
    identity = Pose(0, 0, 0, (1, 0, 0, 0))
    scan = stack.grab_scan(None, cfg, he, name, directory, fixed_pose=identity,
                           lens_info=config_path.parent / cfg['rgb_lens_info'])
    (directory / f'{name}.camera.json').write_text(json.dumps(
        {'camera': 'wide', 'calibration': he, 'captured_at': time.time()}))
    return scan


def reviewed_move(robot, target, box, purpose):
    here = robot.pose()
    for p in (here, target):
        if not np.isfinite(p.q).all() or abs(np.linalg.norm(p.q) - 1) > .001:
            raise ValueError(f'{purpose}: invalid tool orientation')
        for key in ('x', 'y', 'z'):
            lo, hi = box[key]
            if not lo <= getattr(p, key) <= hi:
                raise ValueError(f'{purpose}: {key} outside live workspace')
    if not robot.state().ready_to_move:
        raise RobotError('controller is not ready')
    print(f'{purpose}: tool from {here} to {target}')
    if not ask('Operator confirms empty gripper, clear full arm/tool sweep and reachable wrist path?'):
        raise RuntimeError('observation path declined')
    robot.move(target, speed=30, linear=True)


def aimed_wrist_pose(camera, focus, reference, handeye):
    """Place the calibrated optical centre at camera, aiming its +Z axis at focus."""
    extrinsic = handeye['T_tool0_cam']
    rc = np.asarray(extrinsic['R'])
    forward = focus - camera
    forward = forward / np.linalg.norm(forward)
    # Keep the wrist roll close to the taught observation orientation.
    right = (stack.quat_to_R(reference.q) @ rc)[:, 0]
    right = right - forward * (right @ forward)
    if np.linalg.norm(right) < .01:
        raise ValueError('degenerate wrist orientation for observation')
    right /= np.linalg.norm(right)
    camera_rotation = np.column_stack([right, np.cross(forward, right), forward])
    tool_rotation = camera_rotation @ rc.T
    rv = cv2.Rodrigues(tool_rotation)[0].ravel()
    angle = np.linalg.norm(rv)
    q = (1., 0., 0., 0.) if angle < 1e-8 else (math.cos(angle/2), *(rv * (math.sin(angle/2)/angle)))
    tool = camera - tool_rotation @ (1000 * np.asarray(extrinsic['t_m']))
    return Pose(*map(float, tool), tuple(q), reference.conf)


def bed_survey_poses(planner, handeye, here):
    """Two overlapping, oblique wrist views of the laying front at this parking position."""
    frame = planner.frame
    if frame is None:
        raise ValueError('a bed marker observation is required before the bed survey')
    stones = planner.layout['stones']
    # Use the edge of the existing paving as a survey target. No occupancy is
    # inferred from the drawing. Only camera observations qualify a slot.
    frontier = [s for s in stones if not s.get('already_laid') and s.get('ellipse_status') == 'lay']
    frontier.sort(key=lambda s: s['laying_order'])
    for stone in frontier:
        focus = frame.to_base([stone['x_mm'], stone['y_mm'], 0.])
        poses = []
        directions = []
        for sign_x, sign_y in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            camera = focus + frame.axes @ np.array([sign_x*300, sign_y*300, 650])
            target = aimed_wrist_pose(camera, focus, here, handeye)
            if all(planner.box[k][0] <= getattr(target, k) <= planner.box[k][1] for k in ('x', 'y', 'z')):
                poses.append(target)
                directions.append(camera-focus)
        if len(poses) >= 2:
            a, b = min(((i, j) for i in range(len(poses)) for j in range(i)),
                       key=lambda ij: directions[ij[0]] @ directions[ij[1]])
            return poses[a], poses[b]
    raise ValueError('no pair of bed survey viewpoints within the current workspace')


def acquire_live(view, planner, context, directory, index):
    role, source = view
    robot, poses, handeye, wide = context
    name = f'{index:02d}_{role}'
    if source == 'wide':
        return wide_capture(wide, name, directory)
    if source != 'current':
        if source in ('survey-a', 'survey-b'):
            if not planner.survey_poses:
                planner.survey_poses = bed_survey_poses(planner, handeye, robot.pose())
            target = planner.survey_poses[0 if source == 'survey-a' else 1]
        elif source == 'candidate':
            if not planner.candidates:
                raise ValueError('close view requested before finding a pile candidate')
            if planner.detector is not None:
                candidate = next(c for c in planner.candidates if c['id'] not in planner.attempted_close)
                planner.attempted_close.add(candidate['id'])
                focus = np.array([candidate['x'], candidate['y'], candidate['search_z']])
                camera = focus + [0, 0, planner.settings['close_tool_z_above_top']]
                target = aimed_wrist_pose(camera, focus, planner.reference, handeye)
            else:
                candidate = planner.candidates[0]
                he_offset = np.asarray(handeye['T_tool0_cam']['t_m']) * 1000
                target = stack.close_look_pose(candidate, planner.reference, planner.settings, he_offset)
                target.z = candidate['search_z'] + planner.settings['close_tool_z_above_top']
        else:
            if source not in poses:
                raise ValueError(f'unknown observation pose: {source}')
            target = run.load_pose(poses, source)
        reviewed_move(robot, target, planner.box, f'{role} observation')
    scan = stable_capture(robot, planner.settings, handeye, name, directory)
    if source != 'current':
        xyz = [target.x, target.y, target.z]
        alignment = abs(np.dot(target.q, scan.q)) / (np.linalg.norm(target.q) * np.linalg.norm(scan.q))
        if math.dist(scan.tool, xyz) > 2 or alignment < math.cos(math.radians(.5)):
            raise ValueError(f'{role} view did not reach its requested pose')
    return scan


def joint_profile(scan, frame, center, normal, tangent, z):
    """Sample a local RGB profile across a joint on the paver-top plane, in mm."""
    distances = np.arange(-12., 12.25, .25)
    xy = (center + distances[None, :, None] * normal
          + np.arange(-2., 3.)[:, None, None] * tangent)
    local = np.column_stack((xy.reshape(-1, 2), np.full(xy.shape[0] * xy.shape[1], z)))
    pc = (local @ frame.axes.T + frame.origin - scan.tbc) @ scan.Rbc
    if np.any(pc[:, 2] <= 0):
        return None
    uv = cv2.fisheye.projectPoints(pc[:, None, :], np.zeros(3), np.zeros(3), scan.K, scan.D)[0]
    uv = uv.reshape(*xy.shape).astype(np.float32)
    h, w = scan.img.shape[:2]
    if np.any(uv < 1) or np.any(uv >= [w-1, h-1]):
        return None
    samples = cv2.remap(scan.img, uv[..., 0], uv[..., 1], cv2.INTER_LINEAR)
    profile = np.median(cv2.cvtColor(samples, cv2.COLOR_BGR2GRAY), axis=0).astype(float)
    # Require two lighter stone surfaces and one distinct, resolved dark band.
    floor = float(profile.min())
    shoulder = min(np.median(profile[:8]), np.median(profile[-8:]))
    if shoulder - floor < 20:
        return None
    dark = np.flatnonzero(profile < (shoulder + floor) / 2)
    if not len(dark) or dark[0] == 0 or dark[-1] == len(profile)-1 or np.any(np.diff(dark) != 1):
        return None
    row = uv[len(uv)//2]
    if np.linalg.norm(row[dark[-1]] - row[dark[0]]) < 2:
        return None
    return round(float((len(dark)) * .25), 2)


def visible_joint(scan, frame, stone, neighbor, z):
    """Two cross-sections near opposite ends of the common grid edge."""
    a, b = plan.grid_bounds(stone), plan.grid_bounds(neighbor)
    axis = 0 if a[2] == b[0] or b[2] == a[0] else 1
    normal = np.eye(2)[axis]
    tangent = np.eye(2)[1-axis]
    def extent(s):
        angle = math.radians(s['angle_deg'])
        c, sn = abs(math.cos(angle)), abs(math.sin(angle))
        return np.array([c*s['length_mm'] + sn*s['width_mm'],
                         sn*s['length_mm'] + c*s['width_mm']]) / 2
    pa = np.array([stone['x_mm'], stone['y_mm']])
    pb = np.array([neighbor['x_mm'], neighbor['y_mm']])
    ea, eb = extent(stone), extent(neighbor)
    direction = np.sign((pb - pa) @ normal)
    seam = ((pa + direction*ea) @ normal + (pb - direction*eb) @ normal) / 2
    lo = max((pa - ea) @ tangent, (pb - eb) @ tangent)
    hi = min((pa + ea) @ tangent, (pb + eb) @ tangent)
    if hi - lo < 15:
        return [None, None]
    return [joint_profile(scan, frame, normal*seam + tangent*(lo + (hi-lo)*f),
                          normal, tangent, z) for f in (.15, .85)]


def inspection(planner, scan):
    order = planner.target['stone']
    stone = planner.layout['by_order'][order]
    points = planner.frame.local_points(scan)
    height = plan2.surface(points, stone, -8)
    result = {'order': order, 'observed_top_relative_to_marker_mm': height,
              'status': 'inconclusive', 'neighbor_steps_mm': {}, 'visible_joint_ends_mm': {}}
    if height is None:
        return result
    for neighbor in planner.layout['stones']:
        if plan.share_edge(plan.grid_bounds(stone), plan.grid_bounds(neighbor)):
            other = plan2.surface(points, neighbor, -8)
            if other is not None and abs(other) <= 10:
                key = str(neighbor['laying_order'])
                result['neighbor_steps_mm'][key] = round(height - other, 2)
                result['visible_joint_ends_mm'][key] = visible_joint(scan, planner.frame, stone, neighbor,
                                                                      (height + other) / 2)
    if abs(height) > 10:
        result['status'] = 'unexpected surface height'
    elif result['neighbor_steps_mm']:
        resolved = all(all(x is not None for x in pair) for pair in result['visible_joint_ends_mm'].values())
        result['status'] = 'visible joints measured; compare with gauge' if resolved else 'joint edges inconclusive'
    return result


def inspection_reference(planner, scan):
    order = planner.target['stone']
    stone, ground = next((stone, ground) for stone, ground in planner.slots if stone['laying_order'] == order)
    observed_ground = plan2.surface(planner.frame.local_points(scan), stone, -8)
    if observed_ground is None or abs(observed_ground - ground) > 12:
        raise ValueError('inspection reference does not confirm the planned slot is still empty')
    return placement_verify.prepare(scan, planner.frame, stone, ground + stone['height_mm'])


def choose_inspection_reference(planner, observations, source):
    for view, scan, pose in reversed(observations):
        if source != 'auto' and view[1] != source:
            continue
        try:
            reference = inspection_reference(planner, scan)
        except ValueError:
            continue
        return reference, pose
    return None


def inspect_pair(planner, scan, reference, directory, position_mm, yaw_deg):
    result = inspection(planner, scan)
    verdict, image = placement_verify.compare(reference, scan, position_mm, yaw_deg)
    if image is not None:
        path = directory / 'placement_comparison.png'
        if not cv2.imwrite(str(path), image):
            raise OSError(f'could not write {path}')
        verdict['comparison_image'] = path.name
    result['outline_verification'] = verdict
    return result


def overlay(scan, planner, directory, index):
    image = scan.img.copy()
    def mark(xyz, label, color):
        pc = (np.asarray(xyz) - scan.tbc) @ scan.Rbc
        if pc[2] <= 0:
            return
        uv = cv2.fisheye.projectPoints(pc.reshape(1, 1, 3), np.zeros(3), np.zeros(3), scan.K, scan.D)[0].ravel()
        if np.all(np.isfinite(uv)) and np.all(uv >= 0) and np.all(uv < [image.shape[1], image.shape[0]]):
            pixel = tuple(uv.astype(int))
            cv2.circle(image, pixel, 6, color, 2)
            cv2.putText(image, label, pixel, cv2.FONT_HERSHEY_SIMPLEX, .6, color, 2)
    if planner.frame:
        for stone, ground in planner.slots:
            center = planner.frame.to_base([stone['x_mm'], stone['y_mm'], ground])
            mark(center, str(stone['laying_order']), (0, 200, 255))
    for c in planner.candidates:
        mark([c['x'], c['y'], c['search_z']], 'pile', (255, 200, 0))
    path = directory / f'{index:02d}_overlay.jpg'
    if not cv2.imwrite(str(path), image):
        raise OSError(f'could not write {path}')
    return path.name


def discover(planner, views, acquire, directory, limit, report, save, stationary_retry=False):
    remaining = list(views)
    retry = None
    for index in range(limit):
        repeated = retry is not None
        pending_survey = next((v for v in remaining if v[1] in ('survey-a', 'survey-b')), None)
        if pending_survey and planner.frame is None:
            # Do not leave the bed to hunt piles if we failed to locate the marker.
            choices = [v for v in remaining if v[0] in ('bed', 'overview') and v[1] not in ('survey-a', 'survey-b')]
        else:
            choices = remaining
        view = retry or (pending_survey if planner.frame is not None and pending_survey else planner.next_view(choices))
        retry = None
        if view is None:
            break
        if not repeated:
            remaining.remove(view)
        before = planner.missing()
        scan = acquire(view, index)
        if scan.img is None or not len(scan.B) or not np.isfinite(scan.B).all():
            raise ValueError('invalid RGB or depth scan')
        planner.observe(scan, view[0])
        frame = planner.frame
        event = {'view': list(view), 'needed_before': before, 'missing': planner.missing(),
                 'processed_at': time.time(), 'tool_xyz': scan.tool.tolist(), 'q': list(scan.q),
                 'bed_origin_mm': frame.origin.tolist() if frame else None,
                 'bed_axes': frame.axes.tolist() if frame else None,
                 'marker_fit_px': frame.reprojection_px if frame else None,
                 'bed_board_type': frame.board_type if frame else None,
                 'empty_orders': [s['laying_order'] for s, _ in planner.slots],
                 'close_candidates_visited': sorted(planner.attempted_close),
                 'bed_slots_observed': {str(k): state for k, (state, _) in planner.bed_evidence.items()},
                 'pile_models': planner.modeled if view[0] == 'close' else [],
                 'pile_candidates': len(planner.candidates), 'rejections': list(planner.reasons),
                 'overlay': overlay(scan, planner, directory, index)}
        if view[0] == 'close' and planner.pickup is not None:
            stone = planner.pickup
            event['pile_stone_in_base'] = {
                'center_xy_mm': [float(stone.x), float(stone.y)],
                'top_z_mm': float(stone.top_z),
                'long_axis_deg_from_x_mod_180': float((stone.angle + (90 if stone.long_y else 0)) % 180),
            }
        if view[0] in ('overview', 'bed') and planner.bed_depth_views:
            report['bed_model'] = planner.save_bed_model(directory)
        report['views'].append(event)
        save()
        if planner.target and not any(v[1] in ('survey-a', 'survey-b') for v in remaining):
            break
        # One extra stationary frame for a transient obstruction. It consumes a view.
        anchor_found = view[0] == 'bed' and planner.frame is not None and pending_survey is not None
        if (stationary_retry and not repeated and not anchor_found
                and view[1] not in ('survey-a', 'survey-b', 'candidate') and planner.missing() == before):
            retry = (view[0], 'wide' if view[1] == 'wide' else 'current')
    report['missing'] = planner.missing()
    if planner.target:
        t = planner.target
        report['target'] = {**t, 'pick': asdict(t['pick']), 'place': asdict(t['place'])}
        report['result'] = 'target preview'
    else:
        report['result'] = 'insufficient evidence'
    save()


def command(argv=None, planning_only=False):
    parser = argparse.ArgumentParser(prog='plan2' if planning_only else 'run2', description=__doc__)
    parser.add_argument('--view', type=view_spec, action='append',
                        help='repeat ROLE=scan.npz for replay; live sources: current, wide, a taught look pose, or close=candidate')
    parser.add_argument('--marker-xy', type=float, nargs=2, required=True, metavar=('X', 'Y'),
                        help='plan X Y in mm of the bottom-left of the A3 checkerboard or four-tag pattern')
    parser.add_argument('--pile-model', choices=('paired', 'geometry'),
                        help='two-view learned wrist model or legacy geometry (automatic flow uses paired; explicit views default to geometry)')
    parser.add_argument('--slot-policy', choices=('easy', 'open'),
                        help='easy requires two adjacent observed free sides and prefers three')
    parser.add_argument('--pile-view', default='stack_view_high',
                        help='rough taught pile overview for automatic live discovery at this parking')
    parser.add_argument('--joint-mm', type=float, required=True, help='required free margin around the stone')
    parser.add_argument('--plan', type=Path, default=REPO / 'vlad' / 'paving_plan.json')
    parser.add_argument('--positions', type=Path, default=POSITIONS)
    parser.add_argument('--handeye', type=Path)
    parser.add_argument('--wide-calibration', type=Path,
                        help='fixed camera JSON: T_base_cam (R, t_m), lens_fisheye, rgb_lens_info, camera_ip, port_2d, port_3d')
    parser.add_argument('--max-views', type=int, default=8)
    parser.add_argument('--output', type=Path, default=RUNS / 'plan2', help='parent for a new unique run directory')
    if not planning_only:
        parser.add_argument('--live', action='store_true', help='acquire stationary camera captures; operator reviews each wrist move')
        parser.add_argument('--execute', action='store_true', help='one supervised cycle using only live observations')
        parser.add_argument('--inspection-view', help='pre/post wrist view: auto reuses discovery, or select a taught pose or current')
        parser.add_argument('--inspection-scan', type=Path, help='post-placement recorded scan to inspect in replay')
        parser.add_argument('--before-inspection-scan', type=Path, help='matching pre-placement wrist recording for replay')
        parser.add_argument('--position-tolerance-mm', type=float, default=2.0, help='planar center error limit')
        parser.add_argument('--yaw-tolerance-deg', type=float, default=1.0, help='planar angle error limit')
    a = parser.parse_args(argv)
    live, execute = getattr(a, 'live', False), getattr(a, 'execute', False)
    automatic = not a.view
    if automatic:
        if not live:
            parser.error('replay requires --view ROLE=SCAN')
        if a.max_views < 5:
            parser.error('automatic discovery needs at least five available views')
        a.view = [('bed', 'current'), ('bed', 'survey-a'), ('bed', 'survey-b'),
                  ('pile', a.pile_view)] + [('close', 'candidate')] * (a.max_views - 4)
    method = a.pile_model or ('paired' if automatic else 'geometry')
    policy = a.slot_policy or ('easy' if automatic else 'open')
    if method == 'paired' and any(source == 'wide' for _, source in a.view):
        parser.error('paired discovery uses wrist views only')
    if not all(map(math.isfinite, [*a.marker_xy, a.joint_mm])) or a.joint_mm < 0 or a.max_views < 1:
        parser.error('supply finite marker coordinates, a nonnegative joint and a positive view limit')
    if execute and (not live or not a.inspection_view):
        parser.error('--execute requires --live and --inspection-view')
    if live and (a.inspection_scan or a.before_inspection_scan):
        parser.error('live inspection requires a fresh capture')
    if not planning_only:
        if a.before_inspection_scan and not a.inspection_scan:
            parser.error('--before-inspection-scan requires --inspection-scan')
        if any(not math.isfinite(v) or v <= 0 for v in (a.position_tolerance_mm, a.yaw_tolerance_deg)):
            parser.error('inspection tolerances must be positive and finite')
    if live and any(source == 'wide' for _, source in a.view) and not a.wide_calibration:
        parser.error('wide view requires --wide-calibration')
    if live and any(source == 'wide' and role != 'overview' for role, source in a.view):
        parser.error('the fixed wide camera supplies overview observations')
    if execute and a.inspection_view in ('wide', 'candidate'):
        parser.error('inspection requires a wrist pose or current')
    if live and any(source == 'candidate' and role != 'close' for role, source in a.view):
        parser.error('candidate source is for close views')
    a.output.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix='live-' if live else 'replay-', dir=a.output))
    print(f'Run directory: {directory}')
    report = {'mode': 'live' if live else 'replay', 'result': 'starting', 'pile_model': method, 'automatic_views': automatic, 'slot_policy': policy, 'views': []}
    def save():
        tmp = directory / 'report.tmp'
        tmp.write_text(json.dumps(report, indent=2, allow_nan=False))
        tmp.replace(directory / 'report.json')
    robot = None
    try:
        settings = stack.site()
        poses = json.loads(a.positions.read_text())
        handeye_path = a.handeye or stack.first_file(stack.HANDEYE_CANDIDATES)
        he = json.loads(handeye_path.read_text())
        if settings['ref_pose'] not in poses:
            raise ValueError(f"missing reference tool orientation {settings['ref_pose']} in {a.positions}")
        detector = None
        if method == 'paired' and any(role in ('pile', 'close', 'overview') for role, _ in a.view):
            # Fail before moving the arm if the analysis runtime is unavailable.
            from .pile_runtime import open_detector
            detector = open_detector(directory)
        if automatic and a.pile_view not in poses:
            raise ValueError(f'rough pile observation pose {a.pile_view!r} missing for this parking')
        box = run.LAST_REAL_BOX
        if live:
            robot = connect(sim=False)
            box = run.workspace_box(robot)
            if not box:
                raise ValueError('live workspace unavailable')
        planner = plan2.Planner(plan.load_plan(a.plan), a.marker_xy, run.load_pose(poses, settings['ref_pose']),
                                settings, a.joint_mm, box, detector=detector, stationary_bed=automatic, slot_policy=policy)
        observations = []

        def acquire(view, index):
            if live:
                scan = acquire_live(view, planner, (robot, poses, he, a.wide_calibration), directory, index)
                if execute and view[0] in ('overview', 'bed') and view[1] != 'wide':
                    observations.append((view, scan, Pose(*scan.tool, scan.q, robot.pose().conf)))
                return scan
            return load_recording(Path(view[1]), handeye_path, wrist_only=method == 'paired' or view[0] == 'close')
        discover(planner, a.view, acquire, directory, a.max_views, report, save, stationary_retry=live)
        if not planner.target:
            print(f"Insufficient evidence: {', '.join(report['missing'])}.")
            return 2
        print(json.dumps(report['target'], indent=1))
        if execute:
            t = planner.target
            if not robot.state().ready_to_move or not ask(
                    'Reviewed overlay against independent bed references, measured grip/seat heights, slot fit and full carry path?'):
                raise RuntimeError('physical cycle declined or controller unavailable')
            source = a.inspection_view
            selected = choose_inspection_reference(planner, observations, source) if source != 'current' else None
            if selected is None:
                if source == 'auto':
                    raise ValueError('no wrist discovery view can verify the empty slot; supply --inspection-view NAME')
                before = acquire_live(('before_place', source), planner, (robot, poses, he, None),
                                      directory, len(report['views']))
                selected = inspection_reference(planner, before), Pose(*before.tool, before.q, robot.pose().conf)
            reference, view_pose = selected
            report['inspection_reference'] = {'scan': f'{reference.scan.name}.npz', 'tool_pose': asdict(view_pose),
                                              'expected_corners_bed_mm': reference.bed_xy(reference.expected).tolist()}
            save()
            log = run.run(robot, [t], held_check=run.held_ask, confirm=lambda message: input(message).strip().lower() == 'y',
                          log_path=directory / 'motion.json')
            report['motion_result'] = log['result']
            if log['result'] != 'done':
                report['result'] = 'motion incomplete'
                return 2
            report['result'] = 'placed; awaiting inspection'
            save()
            reviewed_move(robot, view_pose, planner.box, 'return to pre-placement observation')
            name = f"{len(report['views']):02d}_inspect"
            scan = stable_capture(robot, settings, he, name, directory)
            report['inspection'] = inspect_pair(planner, scan, reference, directory,
                                                a.position_tolerance_mm, a.yaw_tolerance_deg)
            report['inspection']['scan'] = f'{name}.npz'
            report['result'] = 'placed; outline ' + report['inspection']['outline_verification']['status']
        elif getattr(a, 'inspection_scan', None):
            after = load_recording(a.inspection_scan, handeye_path, wrist_only=True)
            if a.before_inspection_scan:
                before = load_recording(a.before_inspection_scan, handeye_path, wrist_only=True)
                reference = inspection_reference(planner, before)
                report['inspection_reference'] = {'scan': str(a.before_inspection_scan),
                                                  'expected_corners_bed_mm': reference.bed_xy(reference.expected).tolist()}
                report['inspection'] = inspect_pair(planner, after, reference, directory,
                                                    a.position_tolerance_mm, a.yaw_tolerance_deg)
                report['result'] = 'outline replay; ' + report['inspection']['outline_verification']['status']
            else:
                report['inspection'] = inspection(planner, after)
        if 'inspection' in report:
            print(json.dumps(report['inspection'], indent=1))
            outline = report['inspection'].get('outline_verification')
            if outline is not None and outline['status'] != 'verified':
                return 2
            if report['inspection']['status'] != 'visible joints measured; compare with gauge':
                return 2
        return 0
    except SystemExit as exc:
        report.update(result='stopped', error=str(exc))
        print(f'Stopped: {exc}')
        return 2
    except KeyboardInterrupt:
        report['result'] = 'interrupted'
        return 130
    except (ImportError, OSError, ValueError, KeyError, RuntimeError, EOFError, cv2.error) as exc:
        report.update(result='stopped', error=str(exc))
        print(f'Stopped: {exc}')
        return 2
    finally:
        save()
        if robot is not None:
            robot.close()


def main(argv=None):
    return command(argv)


if __name__ == '__main__':
    raise SystemExit(main())
