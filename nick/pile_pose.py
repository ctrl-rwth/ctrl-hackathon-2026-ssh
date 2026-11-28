"""Model individual pile bricks from paired wrist RGB-D captures. Outputs brick poses in ABB base mm."""
import argparse
import json
import math
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vlad/block_detection"))
import pick_pipeline as picker


def on_plane(camera, points, z):
    """Intersect camera-to-point rays with a horizontal plane, preserving indices."""
    d = points - camera
    scale = np.divide(z - camera[2], d[:, 2], out=np.full(len(d), np.nan),
                      where=np.abs(d[:, 2]) > 1e-6)
    scale[scale <= 0] = np.nan
    return camera[:2] + d[:, :2] * scale[:, None]


def in_quad(xy, corners):
    # Corners are the ordered vertices of a rotated rectangle.
    u, v = corners[1] - corners[0], corners[3] - corners[0]
    delta = xy - corners.mean(axis=0)
    return ((np.abs(delta @ u) < (u @ u) / 2) &
            (np.abs(delta @ v) < (v @ v) / 2))


def height_samples(scan, samples, corners, plane_z):
    rays = on_plane(scan["tbc"], samples, plane_z)
    core = corners.mean(axis=0) + 0.60 * (corners - corners.mean(axis=0))
    return samples[in_quad(rays, core)]


def surface(points):
    if len(points) < 30:
        raise ValueError("insufficient close depth")
    low, z, high = np.percentile(points[:, 2], [10, 50, 90])
    if high - low > 12:
        raise ValueError(f"mixed or uneven close depth ({high-low:.1f} mm spread)")
    return float(z), float(high - low)


def transfer_outline(far_view, near_view, pixel):
    """Match texture on this particular brick between two rectified colour images."""
    mask = np.zeros(far_view["valid"].shape, np.uint8)
    cv2.fillConvexPoly(mask, np.rint(pixel).astype(np.int32), 255)
    sift = cv2.SIFT_create(contrastThreshold=0.012)
    def features(view, region):
        return sift.detectAndCompute(cv2.cvtColor(view["img"], cv2.COLOR_BGR2GRAY), region)
    ka, da = features(far_view, mask)
    kb, db = features(near_view, near_view["valid"].astype(np.uint8))
    if da is None or db is None or len(db) < 2:
        raise ValueError("insufficient shared texture")
    matches = cv2.BFMatcher().knnMatch(da, db, k=2)
    # SIFT may describe the same physical point at several orientations.
    src, dst, used = [], [], set()
    for a, b in sorted(matches, key=lambda pair: pair[0].distance):
        xy = tuple(round(v) for v in ka[a.queryIdx].pt)
        uv = tuple(round(v) for v in kb[a.trainIdx].pt)
        if a.distance < 0.78 * b.distance and xy not in src and uv not in used:
            src.append(xy)
            dst.append(uv)
            used.add(uv)
    if len(src) < 4:
        raise ValueError("insufficient distinct texture matches")
    src = np.float32(src)
    transform, inliers = cv2.estimateAffinePartial2D(src, np.float32(dst), ransacReprojThreshold=4)
    if transform is None:
        raise ValueError("no consistent texture motion")
    support = src[inliers.ravel().astype(bool)]
    if len(support) < 4 or len(support) < 0.6 * len(src):
        raise ValueError("ambiguous texture motion")
    if cv2.contourArea(cv2.convexHull(support)) < 0.045 * cv2.contourArea(pixel.astype(np.float32)):
        raise ValueError("texture matches confined to one small area")
    mapped = cv2.transform(pixel[None], transform)[0]
    scale = np.linalg.norm(transform[:, 0])
    yaw = math.degrees(math.atan2(transform[1, 0], transform[0, 0]))
    shift = np.linalg.norm(mapped.mean(axis=0) - pixel.mean(axis=0)) * near_view["mm"]
    if not 0.9 <= scale <= 1.1 or abs(yaw) > 10 or shift > 40:
        raise ValueError("texture motion inconsistent with wrist poses")
    return mapped, len(support), float(shift)


def depth_masks(close, view, z):
    """Connected top surfaces at the seed height, without clipping to the predicted outline."""
    mm = view["mm"]
    pts = close["B"]
    pts = pts[np.abs(pts[:, 2] - z) <= 12]
    pix = np.rint((pts[:, :2] - [view["x0"], view["y0"]]) / mm).astype(int)
    h, w = view["valid"].shape
    pix = pix[((pix >= 0) & (pix < [w, h])).all(axis=1)]
    mask = np.zeros((h, w), np.uint8)
    mask[pix[:, 1], pix[:, 0]] = 1
    # Bridge the sampling gaps in the depth grid on the 0.5 mm top view.
    mask = cv2.dilate(mask, np.ones((3, 3), np.uint8))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    for i in range(1, count):
        if stats[i, cv2.CC_STAT_AREA] * mm**2 > 0.5 * picker.L * picker.W:
            yield np.uint8(labels == i)


def consistent_face(mask, view, expected, yaw):
    observed = picker.mask_to_rect(mask, view, 1)
    if not observed or not observed["complete"] or observed["fill"] < 0.85:
        return None
    fitted = np.array(observed["poly_mm"], np.float32)
    area, _ = cv2.intersectConvexConvex(expected, fitted)
    union = cv2.contourArea(expected) + cv2.contourArea(fitted) - area
    overlap = area / union
    turn = abs((observed["yaw_deg"] - yaw + 90) % 180 - 90)
    if (overlap < 0.65 or turn > 10 or math.dist(observed["centre"], expected.mean(axis=0)) > 20
            or abs(observed["length_mm"] - picker.L) > 22 or abs(observed["width_mm"] - picker.W) > 15):
        return None
    return observed, overlap, turn


def close_match(detector, far, close, block, plane_z):
    if not block["complete"]:
        raise ValueError("incomplete overview outline")
    outline = np.array(block["poly_mm"], float)
    samples = close["B"]
    # Project CLOSE depth through the OVERVIEW outline. This gets a seed height
    # for this particular brick without rounding it to a stack layer.
    seed = height_samples(far, samples, outline, plane_z)
    if len(seed) < 30:
        raise ValueError("insufficient close depth under overview outline")
    z = float(np.median(seed[:, 2]))
    if np.mean(np.abs(seed[:, 2] - z) <= 12) < 0.60:
        raise ValueError("ambiguous initial top surface")
    predicted = on_plane(far["tbc"], np.column_stack([outline, np.full(4, plane_z)]), z)
    if not np.isfinite(predicted).all():
        raise ValueError("overview rays do not intersect measured surface")
    cx, cy = predicted.mean(axis=0)
    bounds = (cx-155, cx+155, cy-155, cy+155, 0.5)
    view = picker.top_view(close, z, *bounds)
    origin = np.array([view["x0"], view["y0"]])
    mm = view["mm"]
    mapped, matches, shift = transfer_outline(picker.top_view(far, z, *bounds), view, (predicted-origin)/mm)
    expected = np.float32(origin + mapped * mm)
    faces = []
    method = "connected close depth"
    for mask in depth_masks(close, view, z):
        found = consistent_face(mask, view, expected, block["yaw_deg"])
        if found:
            faces.append(found)
    if not faces:
        # Touching bricks can share a height. Use the transferred outline as a
        # SAM prompt in that case and apply exactly the same identity checks.
        method = "close SAM mask"
        box = [*mapped.min(axis=0), *mapped.max(axis=0)]
        result = detector.sam.predict(view["img"], bboxes=[box], device=detector.device, verbose=False)[0]
        if result.masks is not None:
            h, w = view["valid"].shape
            for raw in result.masks.data.cpu().numpy():
                mask = cv2.resize(raw.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
                found = consistent_face(mask, view, expected, block["yaw_deg"])
                if found:
                    faces.append(found)
    if len(faces) != 1:
        raise ValueError("no unique close outline consistent with the tracked brick")
    observed, overlap, turn = faces[0]
    corners = np.array(observed["poly_mm"], float)
    # Re-measure with ALL raw close points in the interior, including outliers.
    pts = height_samples(close, samples, corners, z)
    top_z, spread = surface(pts)
    if abs(top_z - z) > 12:
        raise ValueError("identified surface disagrees with seed height")
    rel = pts[:, :2] - observed["centre"]
    across, along = (rel @ picker.Rz(observed["yaw_deg"])[:2, :2]).T
    if min(np.bincount((across > 0).astype(int) + 2 * (along > 0), minlength=4)) < 5:
        raise ValueError("incomplete top depth coverage")
    # Depth components already live in base XY. Only colour fits need to be
    # projected again when the refined height differs from the rendering plane.
    if method == "close SAM mask":
        corners = on_plane(close["tbc"], np.column_stack([corners, np.full(4, z)]), top_z)
    sides = np.linalg.norm(np.roll(corners, -1, axis=0) - corners, axis=1)
    return dict(centre_xy_mm=corners.mean(axis=0).tolist(), top_z_mm=top_z,
                yaw_from_base_y_deg=observed["yaw_deg"], size_mm=[float(max(sides)), float(min(sides))],
                depth_points=len(pts), depth_spread_mm=spread, outline_iou=overlap, outline_source=method,
                texture_inliers=matches, texture_shift_mm=shift, heading_difference_deg=turn,
                poly_mm=corners.tolist())


def draw_pose(img, scan, corners, z, label):
    xyz = np.column_stack([corners, np.full(4, z)])
    cam = (xyz-scan["tbc"]) @ scan["Rbc"]
    uv = cv2.fisheye.projectPoints(cam.reshape(-1, 1, 3), np.zeros(3), np.zeros(3),
                                   scan["K"], scan["D"])[0].reshape(-1, 2)
    uv = np.rint(uv).astype(np.int32)
    cv2.polylines(img, [uv], True, (60, 235, 55), 3, cv2.LINE_AA)
    cv2.putText(img, str(label), tuple(uv.mean(axis=0).astype(int)), 0, .8, (30, 250, 235), 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--far", type=Path, required=True)
    parser.add_argument("--close", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--candidate", type=int, help="score only this overview detection")
    parser.add_argument("--view-z", type=float, default=-164, help="overview rendering plane in base mm")
    args = parser.parse_args()
    if args.far.resolve() == args.close.resolve():
        parser.error("supply two different wrist observations")
    def load(path):
        return picker.load_scan(path.with_suffix("") if path.suffix == ".npz" else path)
    far, close = load(args.far), load(args.close)
    detector = picker.Detector()
    view = picker.top_view(far, args.view_z, *picker.view_bounds(far), 1.0)
    blocks = detector(view)
    if args.candidate is not None and not 0 <= args.candidate < len(blocks):
        parser.error("candidate outside overview detections")
    rows = []
    images = [far["img"].copy(), close["img"].copy()]
    for idx, block in enumerate(blocks):
        if args.candidate is not None and idx != args.candidate:
            continue
        row = dict(id=idx, overview_yaw_deg=block["yaw_deg"])
        try:
            pose = close_match(detector, far, close, block, args.view_z)
            row["pose"] = pose
            draw_pose(images[0], far, block["poly_mm"], args.view_z, idx)
            draw_pose(images[1], close, pose["poly_mm"], pose["top_z_mm"], idx)
        except ValueError as exc:
            row["rejection"] = str(exc)
        rows.append(row)
    args.out.mkdir(parents=True, exist_ok=True)
    report = dict(far=str(args.far), close=str(args.close), overview_count=len(blocks), bricks=rows)
    (args.out/"poses.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    for name, img in zip(["overview", "close"], images):
        cv2.imwrite(str(args.out/f"{name}.jpg"), img)
    return 0 if any("pose" in r for r in rows) else 2


if __name__ == "__main__":
    sys.exit(main())
