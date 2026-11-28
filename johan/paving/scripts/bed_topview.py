"""Straight-down view of the paving bed from one RealSense shot (colour + depth + intrinsics).

    .venv/bin/python scripts/bed_topview.py <shot folder>                e.g. data/johan-realsense-2026-11-28/live/03_stack
    .venv/bin/python scripts/bed_topview.py <shot> --mm-per-px 4 --out data/bed_topview

How: fit the ground plane to the depth points (RANSAC), intersect the camera rays with that plane and warp the
colour image onto it. Things on the plane (sand, border, laid stones up to 78 mm) land at their true place in mm;
things above it (Husky, robot) are smeared away from the camera. Writes topview.png (with a 100 mm grid,
labels every 500 mm), height.png (height above the plane) and plane.json (plane, camera height and tilt).
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def load(shot: Path):
    colour = cv2.imread(str(shot / "rgb.jpg"))
    depth = np.load(shot / "depth_m.npy").astype(np.float64)
    k = json.loads((shot / "intrinsics.json").read_text())
    if depth.shape != colour.shape[:2]:
        raise SystemExit(f"depth {depth.shape} and colour {colour.shape[:2]} differ: needs depth aligned to colour")
    return colour, depth, k


def points(depth, k):
    h, w = depth.shape
    u, v = np.meshgrid(np.arange(w), np.arange(h))
    z = depth
    return np.dstack([(u - k["ppx"]) * z / k["fx"], (v - k["ppy"]) * z / k["fy"], z])  # metres, camera frame


def fit_plane(p, thresh=0.04, iters=400, seed=0):
    """Largest plane by RANSAC, refined by least squares. Returns unit normal n (towards the camera) and d, n.p + d = 0."""
    rng = np.random.default_rng(seed)
    pts = p.reshape(-1, 3)
    pts = pts[pts[:, 2] > 0]
    sample = pts[rng.choice(len(pts), min(60000, len(pts)), replace=False)]
    best, best_n = None, 0
    for _ in range(iters):
        a, b, c = sample[rng.choice(len(sample), 3, replace=False)]
        n = np.cross(b - a, c - a)
        if np.linalg.norm(n) < 1e-9:
            continue
        n /= np.linalg.norm(n)
        inl = np.abs(sample @ n - n @ a) < thresh
        if inl.sum() > best_n:
            best, best_n = inl, inl.sum()
    q = sample[best]
    centre = q.mean(0)
    n = np.linalg.svd(q - centre)[2][-1]
    if n @ (-centre) < 0:          # point the normal towards the camera
        n = -n
    return n, -n @ centre, best_n / len(sample)


def plane_frame(n, d):
    """Plane axes: x = camera x projected onto the plane, y = n x x (so y runs away from the camera), origin under the camera."""
    x = np.array([1.0, 0, 0]) - n * n[0]
    x /= np.linalg.norm(x)
    y = np.cross(n, x)
    origin = -d * n                 # foot of the camera on the plane
    return origin, x, y


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("shot", type=Path)
    ap.add_argument("--mm-per-px", type=float, default=4.0)
    ap.add_argument("--max-range", type=float, default=6.0, help="metres along the plane, cuts off the far floor")
    ap.add_argument("--out", type=Path, default=Path("data/bed_topview"))
    a = ap.parse_args()
    colour, depth, k = load(a.shot)
    p = points(depth, k)
    n, d, share = fit_plane(p)
    origin, ex, ey = plane_frame(n, d)
    cam_height = abs(d)
    tilt = np.degrees(np.arccos(abs(n[2])))   # 0 = looking straight down
    print(f"plane: {100 * share:.0f} % of points within 40 mm, camera {cam_height * 1000:.0f} mm above it, "
          f"view tilted {tilt:.1f} deg from straight down")

    # plane coordinates (mm) of every pixel's ray hitting the plane
    h, w = depth.shape
    u, v = np.meshgrid(np.arange(w), np.arange(h))
    rays = np.dstack([(u - k["ppx"]) / k["fx"], (v - k["ppy"]) / k["fy"], np.ones_like(u, dtype=float)])
    denom = rays @ n
    t = -d / np.where(np.abs(denom) < 1e-9, np.nan, denom)
    hit = rays * t[..., None]
    rel = hit - origin
    px, py = (rel @ ex) * 1000, (rel @ ey) * 1000
    hits = np.isfinite(px) & (t > 0)
    ok = hits & (np.hypot(px, py) < a.max_range * 1000)
    x0, x1 = np.percentile(px[ok], [0.5, 99.5])
    y0, y1 = np.percentile(py[ok], [0.5, 99.5])
    s = a.mm_per_px
    W, H = int((x1 - x0) / s) + 1, int((y1 - y0) / s) + 1

    # homography image -> top view from four well-spread pixels on the plane
    corners = np.float32([[20, h - 20], [w - 20, h - 20], [w - 20, 20], [20, 20]])
    src, dst = [], []
    for cu, cv in corners:
        cu, cv = int(cu), int(cv)
        if hits[cv, cu]:
            src.append([cu, cv])
            dst.append([(px[cv, cu] - x0) / s, (y1 - py[cv, cu]) / s])   # far away = top of the picture
    if len(src) < 4:
        raise SystemExit("an image corner looks above the horizon; the plane fit is probably wrong")
    Hm = cv2.getPerspectiveTransform(np.float32(src), np.float32(dst))
    top = cv2.warpPerspective(colour, Hm, (W, H), flags=cv2.INTER_LINEAR)

    # height above the plane, same warp
    height = (p.reshape(-1, 3) @ n + d).reshape(h, w) * 1000
    hvis = cv2.applyColorMap(np.clip((height + 20) / 200 * 255, 0, 255).astype(np.uint8), cv2.COLORMAP_TURBO)
    hvis[height > 180] = (255, 255, 255)
    htop = cv2.warpPerspective(hvis, Hm, (W, H), flags=cv2.INTER_NEAREST)

    for img in (top, htop):
        for gx in np.arange(np.ceil(x0 / 100) * 100, x1, 100):
            c = int((gx - x0) / s)
            cv2.line(img, (c, 0), (c, H - 1), (255, 255, 255) if gx % 500 == 0 else (90, 90, 90), 1)
            if gx % 500 == 0:
                cv2.putText(img, f"{gx:.0f}", (c + 2, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
        for gy in np.arange(np.ceil(y0 / 100) * 100, y1, 100):
            r = int((y1 - gy) / s)
            cv2.line(img, (0, r), (W - 1, r), (255, 255, 255) if gy % 500 == 0 else (90, 90, 90), 1)
            if gy % 500 == 0:
                cv2.putText(img, f"{gy:.0f}", (2, r - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)

    a.out.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(a.out / "topview.png"), top)
    cv2.imwrite(str(a.out / "height.png"), htop)
    (a.out / "plane.json").write_text(json.dumps({
        "shot": str(a.shot), "normal_cam": n.round(5).tolist(), "d_m": round(float(d), 5),
        "camera_height_mm": round(cam_height * 1000), "tilt_deg": round(float(tilt), 1),
        "mm_per_px": s, "x_range_mm": [round(x0), round(x1)], "y_range_mm": [round(y0), round(y1)],
        "pixel_to_mm": "x_mm = x0 + col * mm_per_px, y_mm = y1 - row * mm_per_px (plane frame, origin under the camera)",
        "homography_image_to_top": Hm.round(8).tolist()}, indent=1))
    print(f"top view {W}x{H} px at {s:g} mm/px, x {x0:.0f}..{x1:.0f} mm, y {y0:.0f}..{y1:.0f} mm -> {a.out}")


if __name__ == "__main__":
    main()
