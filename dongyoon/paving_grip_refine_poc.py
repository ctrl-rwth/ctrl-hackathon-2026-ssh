"""Replay center refinement on saved wrist photos. Runs without hardware.

Run with vlad/.venv/bin/python dongyoon/paving_grip_refine_poc.py
"""

import argparse
import json
from pathlib import Path
import sys

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'johan/paving/scripts')]
from paving import stack
from neighbour_ref import refine_edges


# Corners marked by eye on 1 mm/pixel views of this stack at the reference top plane.
VIEWS = {
    'close': ('scan2', (-1300, -360), (700, 810), {
        'tested_stone': [(295, 322), (390, 325), (387, 518), (291, 514)],
        'front_left': [(195, 315), (291, 319), (287, 511), (191, 507)],
        'front_right': [(397, 323), (490, 325), (489, 516), (394, 515)],
        'back_left': [(201, 117), (295, 119), (292, 314), (198, 311)],
        'back_center': [(300, 122), (396, 125), (390, 322), (296, 318)],
        'back_outer': [(97, 118), (191, 119), (187, 313), (93, 309)],
    }),
    'wide': ('scan1', (-1400, -440), (760, 870), {
        'tested_stone': [(399, 401), (493, 402), (489, 599), (396, 595)],
        'front_left': [(300, 394), (394, 398), (390, 590), (292, 585)],
        'front_right': [(499, 401), (593, 401), (591, 598), (495, 597)],
    }),
}
TOP_Z = -164.0
REFINE_PITCH = 0.5


def refine_center(scan, baseline, z):
    center = np.array([baseline['x'], baseline['y']])
    crop = center - 133
    image = stack.top_view(scan, z, crop[0], crop[0] + 266, crop[1], crop[1] + 266, REFINE_PITCH)
    view_xy = (center - crop) / REFINE_PITCH
    angle = baseline['angle'] + 90 * baseline['long_y']
    offsets, length, width = refine_edges(image, dict(cx=view_xy[0], cy=view_xy[1], length=stack.L / REFINE_PITCH,
                                                      width=stack.W / REFINE_PITCH, angle=angle), search=14)
    if length is None or width is None:
        return center, 'one or more edges unresolved'
    if np.any(np.abs(np.array([length, width]) * REFINE_PITCH - [stack.L, stack.W]) > 6):
        return center, 'edge dimensions disagree with the paver'
    radians = np.deg2rad(angle)
    along = np.array([np.cos(radians), np.sin(radians)])
    across = np.array([-along[1], along[0]])
    shift = REFINE_PITCH / 2 * (along * (offsets['+L'] - offsets['-L']) + across * (offsets['+W'] - offsets['-W']))
    if np.linalg.norm(shift) > 4:
        return center, 'edge estimate moved too far from the template'
    return center + shift, 'refined'


def evaluate(name, output):
    tag, view_origin, size, labels = VIEWS[name]
    source = ROOT / 'data/johan-handeye'
    scan = stack.load_scan(source / f'{tag}.npz', source / 'handeye.json')
    candidates = stack.far_candidates(scan, TOP_Z)
    origin = np.asarray(view_origin)
    image = stack.top_view(scan, TOP_Z, origin[0], origin[0] + size[0], origin[1], origin[1] + size[1], 1)
    rows = []
    for label, corners in labels.items():
        manual = np.mean(corners, axis=0) + origin
        # Labels associate repeated views with the same stones. They do not set the search center.
        candidate = min(candidates, key=lambda c: np.linalg.norm([c['x'] - manual[0], c['y'] - manual[1]]))
        seed = np.array([candidate['x'], candidate['y']])
        if np.linalg.norm(seed - manual) > 25:
            raise ValueError(f'{name}: the detected candidates did not include {label}')
        baseline = stack.fit_outline(scan, seed, TOP_Z, candidate['long_y'])
        before = np.array([baseline['x'], baseline['y']])
        after, reason = refine_center(scan, baseline, TOP_Z)
        rows.append(dict(stone=label, manual_corners_pixels=corners, manual_center_mm=manual.tolist(),
                         baseline_center_mm=before.round(2).tolist(), refined_center_mm=after.round(2).tolist(),
                         baseline_error_mm=float(np.linalg.norm(before - manual)),
                         refined_error_mm=float(np.linalg.norm(after - manual)), result=reason))
        cv2.polylines(image, [np.asarray(corners)], True, (255, 220, 80), 1, cv2.LINE_AA)
        cv2.drawMarker(image, tuple(np.rint(before - origin).astype(int)), (20, 60, 255), cv2.MARKER_CROSS, 21, 2)
        if reason == 'refined':
            cv2.drawMarker(image, tuple(np.rint(after - origin).astype(int)), (80, 255, 80), cv2.MARKER_TILTED_CROSS, 15, 2)
    image = cv2.copyMakeBorder(image, 28, 0, 0, 0, cv2.BORDER_CONSTANT)
    cv2.putText(image, 'Cyan: hand-marked corners   Red: template center   Green: refined center',
                (8, 18), cv2.FONT_HERSHEY_SIMPLEX, .43, (240, 240, 240), 1, cv2.LINE_AA)
    if not cv2.imwrite(str(output / f'{name}-comparison.jpg'), image):
        raise OSError(f'could not write {name} comparison')
    return {
        'baseline_mean_mm': float(np.mean([row['baseline_error_mm'] for row in rows])),
        'refined_mean_mm': float(np.mean([row['refined_error_mm'] for row in rows])),
        'refinements': sum(row['result'] == 'refined' for row in rows),
        'samples': rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT / 'data/grip-center-refinement')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    results = {name: evaluate(name, args.out) for name in VIEWS}
    (args.out / 'report.json').write_text(json.dumps(results, indent=2) + '\n')
    for name, result in results.items():
        print(f"{name}: {len(result['samples'])} stones, {result['refinements']} refined; "
              f"mean error {result['baseline_mean_mm']:.2f} -> {result['refined_mean_mm']:.2f} mm")


if __name__ == '__main__':
    main()
