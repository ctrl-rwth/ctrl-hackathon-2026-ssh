"""Prepare and record a timed robot slot. The recorder never opens a robot connection."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import math
import os
from pathlib import Path
import select
import shlex
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
STAGES = (
    ('Perception', 6, 'Bed: capture 5–8 wrist views from different X/Y positions, plus lower inspection views. Pile: save an overview and a close RGB-D view of the same marked top brick. Score the bed corner and pile pose independently.'),
    ('Planning', 3, 'Save Run2 preview and pile/close scan names. Identify the same marked stone and slot, check fit and review the whole path.'),
    ('Pickup', 7, 'Watch both cups and housing on the marked stone. Film the check lift. Record grip shift and any measured calibration values.'),
    ('Placement', 9, 'Film set-down and withdrawal. Gauge joint at both ends and height step; save before/after.'),
    ('Repeat', 5, 'Film a second uninterrupted cycle. Record what moved or was retaught and save the video.'),
)
OUTCOMES = {'p': 'pass', 'f': 'fail', 'i': 'inconclusive', 's': 'skipped'}
SOURCES = {'c': 'Run2 camera', 'v': 'Vlad detector', 'o': 'operator/taught', 'm': 'mixed', 'u': 'unknown'}


def save(folder, state):
    temp = folder / '.session.tmp'
    temp.write_text(json.dumps(state, indent=2, allow_nan=False) + '\n')
    temp.replace(folder / 'session.json')


@contextmanager
def writer(folder):
    with (folder / '.recorder.lock').open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('another recorder is active for this slot') from None
        yield


def numbers(prompt, count, optional=False):
    while True:
        try:
            raw = input(prompt + ' > ').split()
            if optional and not raw:
                return None
            values = list(map(float, raw))
            if len(values) == count and all(map(math.isfinite, values)):
                return values
        except ValueError:
            pass
        print(f'Enter {count} finite number(s), separated by spaces.')


def prepare(a):
    if a.minutes <= 0:
        raise ValueError('slot duration must be positive')
    if a.folder.exists():
        raise ValueError('choose a new session directory, or use start/status for an existing one')
    xy = numbers('Measured marker bottom-left X Y in plan mm', 2)
    gaps = numbers('Agreed joint MIN MAX in mm', 2)
    center, angle, step = numbers('Agreed max center error mm, angle error deg, absolute height step mm', 3)
    if not (0 <= gaps[0] <= gaps[1] and min(center, angle, step) > 0):
        raise ValueError('invalid limits: check the joint range and positive error limits')
    data = Path(os.environ.get('PAVING_DATA_DIR', ROOT / 'data')).resolve()
    state = dict(minutes=a.minutes, started=None, results=[], marker_xy=xy, joint=gaps,
                 center=center, angle=angle, step=step, python=sys.executable,
                 data=str(data), positions=str(Path(os.environ.get('PAVING_POSITIONS', data/'site/positions.json')).resolve()),
                 bed_view=a.bed_view, pile_view=a.pile_view, inspection_view=a.inspection_view)
    a.folder.mkdir(parents=True, exist_ok=False)
    save(a.folder, state)
    commands = command_card(a.folder, state)
    (a.folder / 'commands.txt').write_text(commands)
    print(f'Prepared {a.folder}\nCopy commands individually from {a.folder / "commands.txt"}')
    return check(state)


def command_card(folder, s):
    # Freeze site paths and interpreter selected on the robot-connected laptop.
    base = ['env', 'PAVING_DATA_DIR=' + s['data'], 'PAVING_POSITIONS=' + s['positions'],
            s['python'], str(ROOT / 'scripts/paving.py')]
    options = ['run2', '--live', '--handeye', str(folder/'handeye.json'), '--marker-xy', *map(str, s['marker_xy']), '--joint-mm', str(s['joint'][0]),
               '--position-tolerance-mm', str(s['center']), '--yaw-tolerance-deg', str(s['angle'])]
    pile_views = ['--view', 'pile=' + s['pile_view'], '--view', 'close=candidate']
    preview = options + ['--pile-view', s['pile_view'], '--max-views', '8']
    options += ['--pile-model', 'paired']
    lines = [
        ('Read controller state', ['status']),
        ('Optional extra bed evidence: operator positions the empty wrist, waits for it to settle, then presses Enter. q finishes.',
         ['capture', '-i', '--camera', 'wrist', '--label', 'bed', '--session', str(folder/'wrist-bed')]),
        ('Phase 1 pile evidence: review the overview and close view of the same brick. Observation moves only.',
         options + pile_views + ['--max-views', '3', '--output', str(folder/'pile-evidence')]),
        ('Fresh-session preview: calibrate first, start aimed at the A3 and review each automatic view', preview + ['--output', str(folder/'preview')]),
        ('Supervised full cycle: fresh discovery, pickup, placement and inspection',
         preview + ['--execute', '--inspection-view', s['inspection_view'], '--output', str(folder/'cycles')]),
    ]
    card = [f'# {title}\n{shlex.join(base + args)}' for title, args in lines]
    mac_python = str(ROOT / 'vlad/.venv/bin/python')
    map_cmd = ['env', 'HF_HUB_OFFLINE=1', mac_python, str(ROOT/'vlad/bed_localization/bed_from_arm.py'),
               str(folder/'wrist-bed'), '--out', str(folder/'bed-map')]
    card.append('# Offline on the shared Mac after capture. Inspect projections and edge support.\n' + shlex.join(map_cmd))
    replay = [mac_python, str(ROOT/'nick/robot_slot.py'), 'compare-pick', str(folder)]
    card.append('# Offline on the Mac. Use the matching *_pile.npz and *_close.npz from one pile-evidence or preview run.\n'
                + shlex.join(replay + ['--far', 'PATH/NN_pile.npz', '--close', 'PATH/NN_close.npz']))
    return '\n\n'.join(card) + '\n'


def compare_pick(folder, far, close):
    """Compare grip readers and model two-view brick poses from the same wrist scans."""
    handeye = ROOT / 'johan/paving/calibration/handeye.json'  # fixed in Vlad's reader
    calibration = json.loads(handeye.read_text())
    far, close = far.resolve(), close.resolve()
    if far == close:
        raise ValueError('select separate far and close observations')
    for scan in (far, close):
        if scan.suffix != '.npz' or not scan.is_file() or not scan.with_suffix('.png').is_file():
            raise ValueError(f'expected a saved wrist .npz and matching .png at {scan}')
        sidecar = scan.with_suffix('.camera.json')
        if sidecar.is_file():
            record = json.loads(sidecar.read_text())
            if record.get('camera') != 'wrist' or any(
                record.get('calibration', {}).get(k) != calibration[k] for k in ('T_tool0_cam', 'lens_fisheye')
            ):
                raise ValueError(f'{sidecar} does not match the wrist calibration used by the detector')
    weights = ROOT / 'data/vlad-blocks-dataset/weights/sam2.1_b.pt'
    if not weights.is_file():
        raise ValueError(f'offline detector requires local weights at {weights}')
    out = Path(tempfile.mkdtemp(prefix='pick-comparison-', dir=folder))
    commands = {
        'geometry': [str(ROOT/'scripts/stack.py'), 'find', '--far', str(far), '--close', str(close),
                     '--handeye', str(handeye)],
        'detector': [str(ROOT/'vlad/block_detection/pick_pipeline.py'), '--far', str(far.with_suffix('')),
                     '--close', str(close.with_suffix('')), '--out', str(out/'detector')],
        'pile-model': [str(ROOT/'nick/pile_pose.py'), '--far', str(far), '--close', str(close),
                       '--out', str(out/'pile-model')],
    }
    failures = []
    for name, args in commands.items():
        path = out / f'{name}.txt'
        print(f'{name} replay log: {path}', flush=True)
        with path.open('w') as log:
            cmd = [sys.executable, *args]
            print(shlex.join(cmd), file=log, flush=True)
            result = subprocess.run(cmd, cwd=ROOT, env=dict(os.environ, HF_HUB_OFFLINE='1'),
                                    stdout=log, stderr=subprocess.STDOUT)
            print(f'\nExit code {result.returncode}', file=log)
        print(f'{name} exited {result.returncode}')
        if result.returncode:
            failures.append(name)
    if failures:
        print('Review the logs for a grip rejection or runtime error.')
    return 2 if failures else 0


def check(s):
    problems = []
    data = Path(s['data'])
    poses_path = Path(s['positions'])
    settings_path = data/'site/stack.json'
    settings = json.loads(settings_path.read_text()) if settings_path.is_file() else {}
    poses = json.loads(poses_path.read_text()) if poses_path.is_file() else {}
    for name in {s['pile_view'], settings.get('ref_pose', 'row_pick')}:
        if name != 'current' and name not in poses:
            problems.append(f'missing taught reference/view {name!r} in {poses_path}')
    if s['inspection_view'] not in ('auto', 'current') and s['inspection_view'] not in poses:
        problems.append(f'missing inspection pose {s["inspection_view"]}')
    for filename in ('handeye.json', 'o3r_port0_rgb_info.json'):
        if not any((p/filename).is_file() for p in (data/'site', ROOT/'johan/paving/calibration')):
            problems.append(f'missing camera calibration {filename}')
    if not (ROOT/'vlad/paving_plan.json').is_file():
        problems.append('missing digital layout')
    # Use the exact interpreter on the command card. Check imports without opening devices.
    probe = ('import cv2, numpy, requests; from cv2 import aruco; '
             'from ifm3dpy.device import O3R; from ifm3dpy.framegrabber import FrameGrabber')
    for label, cmd in [('camera runtime', [s['python'], '-c', probe]),
                       ('run2 launcher', [s['python'], str(ROOT/'scripts/paving.py'), 'run2', '--help'])]:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=20)
        if r.returncode:
            detail = (r.stderr or r.stdout).strip().splitlines()
            problems.append(f'{label}: {detail[-1] if detail else r.returncode}')
        elif label == 'run2 launcher' and '--position-tolerance-mm' not in r.stdout:
            problems.append('robot laptop has an older run2 CLI; sync the checkout')
    if problems:
        print('Local preflight needs attention:\n  ' + '\n  '.join(problems))
    else:
        print('Local preflight passed. Check camera feeds and controller state at handover.')
    return 2 if problems else 0


def elapsed(s):
    return max(0, (s.get('finished', time.time()) - s['started']) / 60) if s['started'] is not None else 0


def status(folder, s):
    print(f'{folder} | elapsed {elapsed(s):.1f} / {s["minutes"]} min' if s['started'] else f'{folder} | prepared')
    for r in s['results']:
        print(f'{r["stage"]:<10} {r["outcome"]:<12} {r["source"]:<15} {r["note"]}')
        if 'gauge_mm' in r:
            print('  gauge mm (joint A, joint B, signed step):', *r['gauge_mm'])
        if 'reference_z_mm' in r:
            print('  same-stone Z mm (camera layer top, pressed flange):', *r['reference_z_mm'])
        if 'cup_offset_mm' in r:
            print('  measured cup offset mm (across, along):', *r['cup_offset_mm'])
    for path in sorted(folder.glob('bed-map/bed_in_base.json')) + sorted(folder.glob('pick-comparison-*')):
        print(f'  offline evidence: {path}')
    for kind in ('pile-evidence', 'preview', 'cycles'):
        for path in sorted((folder/kind).glob('*/report.json')):
            report = json.loads(path.read_text())
            print(f'  {kind}: {report.get("result")}, order {(report.get("target") or {}).get("stone")} | {path}')


def stage_outcome(deadline):
    print('Result: [p]ass / [f]ail / [i]nconclusive / [s]kip > ', end='', flush=True)
    if sys.stdin.isatty():
        ready, _, _ = select.select([sys.stdin], [], [], max(0, deadline - time.time()))
        if not ready:
            print('\nTimebox reached. Save the evidence and move to the next available test.\a', flush=True)
    while True:
        key = input().strip().lower()
        if key in OUTCOMES:
            return OUTCOMES[key]
        print('Enter p, f, i or s > ', end='', flush=True)


def record(folder, s):
    if s['started'] is None:
        s['started'] = time.time()
        save(folder, s)
    for i in range(len(s['results']), len(STAGES)):
        title, _, task = STAGES[i]
        end = s['minutes'] * sum(stage[1] for stage in STAGES[:i+1]) / 30
        print(f'\n{title} | checkpoint {end:g} min | elapsed {elapsed(s):.1f} min\n{task}')
        result = stage_outcome(s['started'] + 60*end)
        source = ''
        if result != 'skipped':
            while source not in SOURCES:
                source = input('Target used: [c] Run2 camera / [v] Vlad detector / [o] taught / [m] mixed / [u] unknown > ').strip().lower()
        row = dict(stage=title, outcome=result, source=SOURCES.get(source, 'n/a'))
        if title == 'Perception' and result != 'skipped':
            row['pile_evidence'] = input('Marked brick ID and pile/close scan paths (Enter if missing) > ').strip()
            errors = numbers('Pile pose errors: center XY distance mm, signed top-Z error mm, '
                             'signed long-axis angle error deg modulo 180 (Enter if unmeasured)', 3, optional=True)
            if errors is not None:
                row['pile_errors_xy_mm_z_mm_yaw_deg'] = errors
            if result == 'pass' and (not row['pile_evidence'] or errors is None):
                row['outcome'] = 'inconclusive'
        if title == 'Pickup' and result != 'skipped':
            for key, prompt in (
                ('reference_z_mm', 'Same stone: camera layer-top Z and PRESSED flange Z in base mm'),
                ('cup_offset_mm', 'Measured flange-to-cup-midpoint offset ACROSS and ALONG in mm'),
            ):
                values = numbers(prompt + ' (Enter if unmeasured)', 2, optional=True)
                if values is not None:
                    row[key] = values
        if title == 'Placement' and result != 'skipped':
            while True:
                gauge = input('Gauge mm: joint end A, end B, signed height step (space-separated; Enter if unmeasured) > ')
                if not gauge.strip():
                    if result == 'pass':
                        row['outcome'] = 'inconclusive'
                    break
                try:
                    a, b, step = map(float, gauge.split())
                    if not all(map(math.isfinite, (a, b, step))) or min(a, b) < 0:
                        raise ValueError
                except ValueError:
                    print('Enter two nonnegative joint widths and one signed step, or press Enter.')
                    continue
                row['gauge_mm'] = [a, b, step]
                lo, hi = s['joint']
                if not (lo <= a <= hi and lo <= b <= hi and abs(step) <= s['step']):
                    row['outcome'] = 'fail'
                break
        row['note'] = input('Brief measurement, order, evidence path or reason > ').strip()
        row['elapsed_min'] = round(elapsed(s), 2)
        s['results'].append(row)
        save(folder, s)
    if 'finished' not in s:
        s['finished'] = time.time()
        save(folder, s)
    status(folder, s)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    for action in ('prepare', 'check', 'start', 'status', 'card', 'compare-pick'):
        p = sub.add_parser(action)
        p.add_argument('folder', type=Path)
        if action == 'prepare':
            p.add_argument('--minutes', type=int, default=30)
            p.add_argument('--bed-view', default='board_view')
            p.add_argument('--pile-view', default='stack_view_high')
            p.add_argument('--inspection-view', default='auto')
        if action == 'compare-pick':
            p.add_argument('--far', type=Path, required=True)
            p.add_argument('--close', type=Path, required=True)
    a = parser.parse_args()
    a.folder = a.folder.resolve()
    try:
        if a.action == 'prepare':
            return prepare(a)
        if a.action == 'start':
            with writer(a.folder):
                record(a.folder, json.loads((a.folder/'session.json').read_text()))
            return 0
        s = json.loads((a.folder/'session.json').read_text())
        if a.action == 'card':
            print(command_card(a.folder, s), end='')
            return 0
        if a.action == 'compare-pick':
            return compare_pick(a.folder, a.far, a.close)
        if a.action == 'check':
            return check(s)
        status(a.folder, s)
        return 0
    except (KeyboardInterrupt, EOFError):
        print('\nRecorder closed. Resume an existing session with start; completed stages stay saved.')
        return 130
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        parser.exit(2, f'{e}\n')


if __name__ == '__main__':
    raise SystemExit(main())
