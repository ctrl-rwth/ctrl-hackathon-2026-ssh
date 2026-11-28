"""Measure the paving bed from its purple border in one RealSense shot (rgb.jpg, depth_m.npy, intrinsics.json).

    .venv/bin/python scripts/bed_corners.py <shot folder> <sides.json> --out data/bed_topview/11

How: find the inner edge of the purple band for each side in the image and fit a line. Opposite sides are parallel,
so their vanishing points give the tilt of the bed plane without using depth. Depth only sets the scale (camera
distance to the border top). Put the lines on that plane and intersect neighbouring lines. Corners hidden in the photo are found this way too, as long as both sides are partly visible.

Accuracy warning (28 Nov): on the hand-held 640x480 shots the result moved between 2190 and 2890 mm for a
2435 mm bed, depending on the shot. Short or far edges give a poor vanishing point. Use it for layout, not for
dimensions, until there is a shot from straight above or a known length in the picture.

sides.json: a list of sides in order around the bed, each
    {"name": "top", "a": [u, v], "b": [u, v], "edge": "max_v" | "min_v" | "max_u" | "min_u", "t": [0.05, 0.95], "drop_mm": 0}
a, b: rough image ends of the side. edge: which purple pixel per column (v) or row (u) is the inner edge.
t: part of a-b to use (skip hidden stretches). drop_mm: how far below the border top that edge lies
(0 where stones or the top edge are seen, the sand depth where the base of the inner face is seen).
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("shot", type=Path)
    ap.add_argument("sides", type=Path)
    ap.add_argument("--out", type=Path, default=Path("data/bed_topview/corners"))
    ap.add_argument("--nominal", type=float, default=2435.0)
    ap.add_argument("--camera-mm", type=float, help="camera distance to the border-top plane; default: measured from depth")
    a = ap.parse_args()
    img = cv2.imread(str(a.shot / "rgb.jpg"))
    depth = np.load(a.shot / "depth_m.npy").astype(float)
    k = json.loads((a.shot / "intrinsics.json").read_text())
    sides = json.loads(a.sides.read_text())
    h, w = depth.shape
    uu, vv = np.meshgrid(np.arange(w), np.arange(h))
    purple = cv2.inRange(cv2.cvtColor(img, cv2.COLOR_BGR2HSV), (110, 25, 40), (170, 255, 255)) > 0

    # purple pixels that belong to one of the sides (keeps purple things elsewhere in the hall out)
    band = np.zeros_like(purple)
    for s in sides:
        p0, p1 = np.array(s["a"], float), np.array(s["b"], float)
        dv = (p1 - p0) / np.linalg.norm(p1 - p0)
        rel = np.dstack([uu - p0[0], vv - p0[1]])
        t = rel @ dv / np.linalg.norm(p1 - p0)
        dist = np.abs(rel @ np.array([-dv[1], dv[0]]))
        s["_sel"] = purple & (dist < s.get("width_px", 22)) & (t > s["t"][0]) & (t < s["t"][1])
        band |= s["_sel"]

    vis = img.copy()
    for s in sides:
        U, V = uu[s["_sel"]], vv[s["_sel"]]
        edge = []
        if s["edge"] in ("max_v", "min_v"):
            for x in np.unique(U):
                ys = V[U == x]
                edge.append((x, ys.max() if s["edge"] == "max_v" else ys.min()))
        else:
            for y in np.unique(V):
                xs = U[V == y]
                edge.append((xs.max() if s["edge"] == "max_u" else xs.min(), y))
        e = np.array(edge, np.float32)
        ln = cv2.fitLine(e, cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
        res = np.abs((e - ln[2:]) @ np.array([-ln[1], ln[0]]))
        e = e[res < max(2.0, 3 * np.median(res))]          # drop outliers (stones, shadows), fit again
        ln = cv2.fitLine(e, cv2.DIST_L2, 0, 0.01, 0.01).ravel()
        res = np.abs((e - ln[2:]) @ np.array([-ln[1], ln[0]]))
        for x, y in e.astype(int):
            vis[y, x] = (0, 0, 255)
        cv2.line(vis, tuple((ln[2:] - ln[:2] * 900).astype(int)), tuple((ln[2:] + ln[:2] * 900).astype(int)), (0, 255, 255), 1)
        s["_ln"] = ln
        print(f"side {s['name']:8s} {len(e):4d} edge px, residual {np.median(res):.2f} px, drop {s.get('drop_mm', 0):g} mm")

    # Plane orientation from the picture alone: opposite sides of the bed are parallel, so their image lines meet
    # in a vanishing point, which gives that side's direction in 3D. Two directions give the plane normal.
    # (Depth is too noisy at 3-5 m to fix the tilt; it is only used for the camera's distance to the plane.)
    if len(sides) != 4:
        raise SystemExit("needs the four sides in order around the bed")
    Kinv = np.linalg.inv(np.array([[k["fx"], 0, k["ppx"]], [0, k["fy"], k["ppy"]], [0, 0, 1.0]]))

    def hom(s):
        ln = s["_ln"]
        return np.cross([ln[2], ln[3], 1.0], [ln[2] + ln[0], ln[3] + ln[1], 1.0])

    d1 = Kinv @ np.cross(hom(sides[0]), hom(sides[2]))
    d2 = Kinv @ np.cross(hom(sides[1]), hom(sides[3]))
    d1, d2 = d1 / np.linalg.norm(d1), d2 / np.linalg.norm(d2)
    n = np.cross(d1, d2)
    n /= np.linalg.norm(n)
    if n[2] > 0:
        n = -n                      # normal towards the camera
    p3 = np.dstack([(uu - k["ppx"]) * depth / k["fx"], (vv - k["ppy"]) * depth / k["fy"], depth])
    dist = -(p3[band & (depth > 0)] @ n) * 1000           # camera distance to each purple point along the normal
    hist, bins = np.histogram(dist, bins=np.arange(dist.min(), dist.max() + 10, 10))
    hist = np.convolve(hist, [1, 2, 3, 2, 1], "same")
    cam = a.camera_mm if a.camera_mm is not None else float(bins[hist.argmax()] + 5)   # border top = most common level
    d = cam / 1000
    ex = d1 - n * (n @ d1)
    ex /= np.linalg.norm(ex)
    ey = np.cross(n, ex)
    origin = -d * n
    border = 0.0
    side_angle = float(np.degrees(np.arccos(abs(d1 @ d2))))
    print(f"plane from vanishing points: the two side directions are {side_angle:.1f} deg apart (a rectangle gives 90), "
          f"camera {cam:.0f} mm above the border top")

    def to_plane(u, v, drop_mm):
        r = np.array([(u - k["ppx"]) / k["fx"], (v - k["ppy"]) / k["fy"], 1.0])
        t = ((border - drop_mm) / 1000 - d) / (n @ r)
        q = r * t - origin
        return np.array([q @ ex, q @ ey]) * 1000

    lines = []
    for s in sides:
        ln = s["_ln"]
        q1 = to_plane(*(ln[2:] - ln[:2] * 100), s.get("drop_mm", 0))
        q2 = to_plane(*(ln[2:] + ln[:2] * 100), s.get("drop_mm", 0))
        lines.append((q1, (q2 - q1) / np.linalg.norm(q2 - q1)))

    def cross(l1, l2):
        (a1, d1), (a2, d2) = l1, l2
        return a1 + np.linalg.solve(np.column_stack([d1, -d2]), a2 - a1)[0] * d1

    m = len(sides)
    corners = [cross(lines[i - 1], lines[i]) for i in range(m)]     # corner i = start of side i
    result = {"shot": str(a.shot), "nominal_mm": a.nominal, "camera_above_border_mm": round(cam), "side_directions_deg": round(side_angle, 1), "sides": [], "corners_mm": [c.round(1).tolist() for c in corners]}
    for i, s in enumerate(sides):
        c, nxt, prev = corners[i], corners[(i + 1) % m], corners[i - 1]
        length = float(np.linalg.norm(nxt - c))
        v1, v2 = prev - c, nxt - c
        ang = float(np.degrees(np.arccos(v1 @ v2 / np.linalg.norm(v1) / np.linalg.norm(v2))))
        result["sides"].append({"name": s["name"], "length_mm": round(length), "angle_at_start_deg": round(ang, 1)})
        print(f"  {s['name']:8s} {length:6.0f} mm ({length - a.nominal:+.0f})   corner angle at its start {ang:.1f} deg")
    if m == 4:
        result["diagonals_mm"] = [round(float(np.linalg.norm(corners[2] - corners[0]))), round(float(np.linalg.norm(corners[3] - corners[1])))]
        print(f"  diagonals {result['diagonals_mm'][0]} and {result['diagonals_mm'][1]} mm (square: {a.nominal * 2 ** 0.5:.0f})")
    a.out.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(a.out / "edges.png"), vis)
    (a.out / "corners.json").write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
