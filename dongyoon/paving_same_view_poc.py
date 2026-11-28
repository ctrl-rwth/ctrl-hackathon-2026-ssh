"""Verify a placed paver against its projected outline using two synthetic views.

Run with vlad/.venv/bin/python dongyoon/paving_same_view_poc.py.
The scene is a rectified, top-down patch. This does not connect to the robot.
"""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np


IMAGE_SIZE = (512, 400)
PIXELS_PER_MM = 1.5
STONE_MM = (195.0, 95.0)
TARGET = (254, 222)
REFERENCES = ((46, 30), (470, 35), (472, 365), (37, 374))
LIMITS = np.array([2.0, 2.0, 1.0])  # |dx|, |dy| in mm and |yaw| in degrees
GUARD = np.array([0.45, 0.45, 0.20])
CASES = {
    "on_target": "pass",
    "offset": "misplaced",
    "rotated": "misplaced",
    "near_limit": "review",
    "occluded": "review",
    "missing": "review",
    "hidden_references": "review",
}


def outline(offset=(0, 0, 0)):
    dx, dy, yaw = offset
    center = TARGET[0] + dx * PIXELS_PER_MM, TARGET[1] + dy * PIXELS_PER_MM
    return cv2.boxPoints((center, tuple(value * PIXELS_PER_MM for value in STONE_MM), yaw))


def polygon_mask(points, shape):
    mask = np.zeros(shape, dtype=np.uint8)
    cv2.fillConvexPoly(mask, np.rint(points * 16).astype(np.int32), 255, shift=4)
    return mask.astype(bool)


def make_before(rng):
    w, h = IMAGE_SIZE
    sand = cv2.GaussianBlur(rng.normal(0, 17, (h, w)), (5, 5), 0)
    before = np.clip(96 + sand, 0, 255).astype(np.uint8)
    neighbors = [outline((0, -99, 0)), outline((-149, 14, 90))]
    for corners in neighbors:
        mask = polygon_mask(corners, before.shape)
        before[mask] = np.clip(169 + sand[mask], 0, 255)
    for x, y in REFERENCES:
        cv2.rectangle(before, (x - 9, y - 9), (x + 9, y + 9), 28, -1)
        cv2.rectangle(before, (x - 6, y - 6), (x + 6, y + 6), 240, -1)
        cv2.rectangle(before, (x - 6, y), (x + 1, y + 6), 46, -1)
    return before


def make_after(before, rng, case, camera_jitter):
    truth = rng.uniform(-0.7, 0.7, 3)
    truth[2] *= 0.5
    if case == "offset":
        truth[rng.integers(0, 2)] += rng.choice((-1, 1)) * rng.uniform(4.0, 10.0)
    elif case == "rotated":
        truth[2] += rng.choice((-1, 1)) * rng.uniform(2.0, 5.0)
    elif case == "near_limit":
        truth[0] = rng.choice((-1, 1)) * rng.uniform(1.88, 2.12)
    after = before.copy()
    if case != "missing":
        mask = polygon_mask(outline(truth), before.shape)
        after[mask] = np.clip(rng.normal(184, 5, mask.sum()), 0, 255)
    if case == "occluded":
        cv2.rectangle(after, (215, 145), (300, 305), 91, -1)
    if case == "hidden_references":
        for x, y in REFERENCES:
            after[y - 12:y + 13, x - 12:x + 13] = 96
    if rng.random() < 0.5:
        # A soft shadow on one side of the field, including part of the stone.
        shade = np.linspace(rng.uniform(5, 23), 0, after.shape[1])
        after = np.clip(after - shade, 0, 255).astype(np.uint8)
    pose = cv2.getRotationMatrix2D(TARGET, rng.uniform(-1.4, 1.4), rng.uniform(0.992, 1.008))
    pose[:, 2] += rng.uniform(-4.5, 4.5, 2)
    if camera_jitter:
        after = cv2.warpAffine(after, pose, IMAGE_SIZE, borderMode=cv2.BORDER_REFLECT101)
    after = after * rng.uniform(0.93, 1.07) + rng.uniform(-16, 16)
    after += rng.normal(0, 2, after.shape)
    return np.clip(after, 0, 255).astype(np.uint8), truth


def align(before, after):
    matched, originals = [], []
    template_radius, search_radius = 10, 25
    for x, y in REFERENCES:
        template = before[y - template_radius:y + template_radius + 1, x - template_radius:x + template_radius + 1]
        search = after[y - search_radius:y + search_radius + 1, x - search_radius:x + search_radius + 1]
        scores = cv2.matchTemplate(search, template, cv2.TM_CCOEFF_NORMED)
        _, quality, _, (column, row) = cv2.minMaxLoc(scores)
        if quality >= 0.75:
            matched.append((x - search_radius + column + template_radius, y - search_radius + row + template_radius))
            originals.append((x, y))
    if len(matched) < 3:
        return None
    transform, inliers = cv2.estimateAffinePartial2D(
        np.array(matched), np.array(originals), ransacReprojThreshold=1.35,
    )
    if transform is None or int(inliers.sum()) < 3:
        return None
    return cv2.warpAffine(after, transform, IMAGE_SIZE, borderMode=cv2.BORDER_REFLECT101)


def verify(before, after, register):
    comparison = align(before, after) if register else after
    if comparison is None:
        return "review", "reference alignment failed", None, None, after
    mask = np.zeros_like(before)
    corners = outline()
    lo = np.floor(corners.min(axis=0) - 24).astype(int)
    hi = np.ceil(corners.max(axis=0) + 24).astype(int)
    delta = comparison.astype(np.int16) - before
    bias = np.median(delta[120:290, 440:490])
    region = np.s_[lo[1]:hi[1], lo[0]:hi[0]]
    mask[region] = (delta[region] - bias > 36).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return "review", "no new outline", None, None, comparison
    contour = max(contours, key=cv2.contourArea)
    center, size, _ = rectangle = cv2.minAreaRect(contour)
    corners = cv2.boxPoints(rectangle)
    measured_size = np.sort(size)[::-1] / PIXELS_PER_MM
    box_area = max(1, size[0] * size[1])
    if np.any(np.abs(measured_size - STONE_MM) > 4) or cv2.contourArea(contour) / box_area < 0.88:
        return "review", "incomplete or distorted outline", None, corners, comparison
    vectors = np.roll(corners, -1, axis=0) - corners
    dx, dy = vectors[np.argmax(np.linalg.norm(vectors, axis=1))]
    yaw = (np.degrees(np.arctan2(dy, dx)) + 90) % 180 - 90
    estimate = np.r_[(np.asarray(center) - TARGET) / PIXELS_PER_MM, yaw]
    absolute = np.abs(estimate)
    if np.any(absolute - GUARD > LIMITS):
        return "misplaced", "outside tolerance", estimate, corners, comparison
    if np.any(absolute + GUARD > LIMITS):
        return "review", "near tolerance boundary", estimate, corners, comparison
    return "pass", "within tolerance", estimate, corners, comparison


def overlay(before, after, case, result, truth):
    decision, reason, estimate, measured, comparison = result
    expected = np.rint(outline()).astype(np.int32)
    images = [cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR) for frame in (before, after, comparison)]
    for frame in (images[0], images[2]):
        cv2.polylines(frame, [expected], True, (0, 215, 255), 2, cv2.LINE_AA)
    if measured is not None:
        cv2.polylines(images[2], [np.rint(measured).astype(np.int32)], True, (80, 255, 70), 2, cv2.LINE_AA)
    titles = ["Before + target", "After, as captured", f"Aligned / {decision.upper()}"]
    measured_text = "" if estimate is None else f"measured {estimate[0]:+.1f}, {estimate[1]:+.1f} mm / {estimate[2]:+.1f} deg"
    notes = [case.replace("_", " "), f"injected {truth[0]:+.1f}, {truth[1]:+.1f} mm / {truth[2]:+.1f} deg", measured_text or reason]
    for frame, title, note in zip(images, titles, notes):
        cv2.rectangle(frame, (0, 0), (IMAGE_SIZE[0], 50), (26, 25, 23), -1)
        cv2.putText(frame, title, (13, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.60, (250, 250, 250), 1, cv2.LINE_AA)
        cv2.putText(frame, note, (13, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (198, 198, 198), 1, cv2.LINE_AA)
    return np.hstack(images)


def run(trials, seed, out, camera_jitter=True):
    rng = np.random.default_rng(seed)
    counts = defaultdict(Counter)
    errors = defaultdict(list)
    timings = Counter()
    examples = []
    for case in CASES:
        for index in range(trials):
            before = make_before(rng)
            after, truth = make_after(before, rng, case, camera_jitter)
            for method in ("direct", "aligned"):
                started = perf_counter()
                result = verify(before, after, register=method == "aligned")
                timings[method] += perf_counter() - started
                counts[method, case][result[0]] += 1
                if result[2] is not None and case in ("on_target", "offset", "rotated", "near_limit"):
                    errors[method].append(np.abs(result[2] - truth))
            if index == 0:
                examples.append(overlay(before, after, case, result, truth))
    report = {"trials_per_case": trials, "seed": seed, "camera_jitter": camera_jitter, "limits_mm_mm_deg": LIMITS.tolist(),
              "guard_mm_mm_deg": GUARD.tolist(), "cases": CASES, "methods": {}}
    for method in ("direct", "aligned"):
        report["methods"][method] = {
            "verdict_counts": {case: dict(counts[method, case]) for case in CASES},
            "median_error_mm_mm_deg_if_measured": np.median(errors[method], axis=0).round(3).tolist() if errors[method] else None,
            "mean_processing_ms": round(1000 * timings[method] / (trials * len(CASES)), 3),
        }
    if out:
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        cv2.imwrite(str(out / "examples.jpg"), np.vstack(examples))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=200)
    parser.add_argument("--seed", type=int, default=20261128)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--no-camera-jitter", action="store_true", help="use an exactly repeated camera view")
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("--trials must be positive")
    print(json.dumps(run(args.trials, args.seed, args.out, not args.no_camera_jitter), indent=2))


if __name__ == "__main__":
    main()
