#!/usr/bin/env python3
"""Segment the stones in saved wrist pile shots, choose one to pick and draw where the two suction cups would land.

Works in the camera frame only: wrist RGB + the O3R depth points of the same shot, with the calibrated lens. It does
not use the camera-to-flange transform or the arm pose, so a shifted camera mount does not distort it (robot
coordinates of the choice are not produced here).

Per shot:
  1. Grounding DINO boxes -> SAM 2 masks (same models as pick_pipeline.py)
  2. per mask: depth points inside it -> plane fit -> top centre, normal, long axis (from the mask's rotated
     rectangle, its ends put on the plane) and the top's size in mm
  3. "level" = median normal of the stone tops; height of each top along it; the top layer = within 39 mm (half a stone) of
     the highest flat, right-sized top; stones above it lean on others
  4. checks: complete in view, size 195 x 95 (+-22 / +-15 mm), top tilt <= 6 deg from level, rectangular mask
     (fill >= 0.85), enough depth points, top layer
  5. choice: the top-layer stone that passes, nearest the image centre (camera straight above it)
  6. drawing: every mask (green = chosen, yellow = also pickable, red = rejected with a short reason), and for the
     chosen stone the two cup lips (55 mm, 135 mm apart along the long side) projected onto its top

Usage (from the repo root):
    vlad/.venv/bin/python vlad/block_detection/pile_shot_grasp.py SHOT_FOLDER [...] --out DIR
"""

import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pick_pipeline import L, W, WRIST_2D, WRIST_3D, Detector, load_handeye, xyz_to_colour_frame  # noqa: E402

CUP_SPACING, CUP_D = 135.0, 55.0


def depth_points(shot, K, D, shape):
    xyz = np.load(shot / f"{WRIST_3D}_xyz.npy")
    dist = np.load(shot / f"{WRIST_3D}_distance.npy")
    P = xyz_to_colour_frame(xyz, dist) * 1000.0                     # mm, colour camera frame
    P = P[np.isfinite(P).all(1) & (P[:, 2] > 50)]
    uv, _ = cv2.fisheye.projectPoints(P.reshape(-1, 1, 3), np.zeros(3), np.zeros(3), K, D)
    uv = uv.reshape(-1, 2)
    h, w = shape[:2]
    ok = (uv[:, 0] >= 0) & (uv[:, 0] < w) & (uv[:, 1] >= 0) & (uv[:, 1] < h)
    return P[ok], uv[ok]


def ray(px, K, D):
    u = cv2.fisheye.undistortPoints(np.asarray(px, float).reshape(-1, 1, 2), K, D).reshape(-1, 2)
    return np.c_[u, np.ones(len(u))]


def on_plane(px, n, d, K, D):
    r = ray(px, K, D)
    s = d / (r @ n)
    return r * s[:, None]


def project(P, K, D):
    uv, _ = cv2.fisheye.projectPoints(np.asarray(P, float).reshape(-1, 1, 3), np.zeros(3), np.zeros(3), K, D)
    return uv.reshape(-1, 2)


def analyse(mask, P, uv, K, D, shape):
    m8 = mask.astype(np.uint8)
    cs, _ = cv2.findContours(m8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cs:
        return None
    c = max(cs, key=cv2.contourArea)
    (cx, cy), (w, h), a = cv2.minAreaRect(c)
    if min(w, h) < 8:
        return None
    fill = cv2.contourArea(c) / (w * h)
    box = cv2.boxPoints(((cx, cy), (w, h), a))
    H, Wd = shape[:2]
    edge = box[:, 0].min() < 3 or box[:, 1].min() < 3 or box[:, 0].max() > Wd - 4 or box[:, 1].max() > H - 4
    # depth points well inside the mask (shrunk, so edges and neighbours' sides don't count)
    inner = cv2.erode(m8, np.ones((7, 7), np.uint8))
    ui = np.clip(uv.astype(int), 0, [Wd - 1, H - 1])
    sel = inner[ui[:, 1], ui[:, 0]] > 0
    Q = P[sel]
    r = dict(box=box, contour=c, fill=fill, edge=bool(edge), n_depth=int(len(Q)))
    if len(Q) < 30:
        return r
    # robust plane z = a x + b y + c (the camera looks down on the tops, so this cannot fall on its side),
    # trimmed: refit on the points within 6 mm, three times
    keep = np.ones(len(Q), bool)
    for _ in range(3):
        A = np.c_[Q[keep, 0], Q[keep, 1], np.ones(keep.sum())]
        coef, *_ = np.linalg.lstsq(A, Q[keep, 2], rcond=None)
        res = Q[:, 2] - (np.c_[Q[:, 0], Q[:, 1], np.ones(len(Q))] @ coef)
        new = np.abs(res) < max(6.0, np.percentile(np.abs(res), 50))
        if new.sum() < 30:
            break
        keep = new
    Q = Q[keep]
    n = np.array([coef[0], coef[1], -1.0])
    n /= np.linalg.norm(n)               # normal points back towards the camera (negative z)
    cen = np.median(Q, 0)
    cen[2] = coef[0] * cen[0] + coef[1] * cen[1] + coef[2]
    d = cen @ n
    corners = on_plane(box, n, d, K, D)
    e1, e2 = np.linalg.norm(corners[1] - corners[0]), np.linalg.norm(corners[2] - corners[1])
    if e1 >= e2:
        long_dir = (corners[1] - corners[0]) / e1
        length, width = e1, e2
    else:
        long_dir = (corners[2] - corners[1]) / e2
        length, width = e2, e1
    centre = on_plane([[cx, cy]], n, d, K, D)[0]
    r.update(n=n, d=d, centre=centre, long_dir=long_dir, length=length, width=width,
             spread=float(np.percentile(np.abs((Q - cen) @ n), 90)))
    return r


def cup_polys(r, K, D, n_pts=40):
    u = r["long_dir"] - r["n"] * (r["long_dir"] @ r["n"])
    u /= np.linalg.norm(u)
    v = np.cross(r["n"], u)
    t = np.linspace(0, 2 * np.pi, n_pts)
    out = []
    for s in (-1, 1):
        c = r["centre"] + s * CUP_SPACING / 2 * u
        ring = c + CUP_D / 2 * (np.outer(np.cos(t), u) + np.outer(np.sin(t), v))
        out.append((project(c[None], K, D)[0], project(ring, K, D)))
    return out


def run_shot(shot, det, K, D, out_dir):
    img = cv2.imread(str(shot / f"{WRIST_2D}_rgb.jpg"))
    P, uv = depth_points(shot, K, D, img.shape)
    h, w = img.shape[:2]
    boxes = [(b, s) for b, s in det.boxes(img, 0.15) if (b[2] - b[0]) * (b[3] - b[1]) < 0.08 * w * h]
    res = det.sam.predict(img, bboxes=[b for b, _ in boxes], device=det.device, verbose=False)[0] if boxes else None
    masks = res.masks.data.cpu().numpy() if res is not None and res.masks is not None else []
    cand = []
    for m in masks:
        if m.shape != img.shape[:2]:
            m = cv2.resize(m.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
        r = analyse(m > 0.5, P, uv, K, D, img.shape)
        if r is None:
            continue
        r["mask"] = m > 0.5
        cand.append(r)

    # SAM often returns several masks for one stone (the stone alone, the stone glued to a neighbour). Keep, among
    # overlapping masks, the one closest to a 195 x 95 rectangle - otherwise a glued mask can hide a top stone.
    def quality(r):
        if "n" not in r:
            return 1e3 + (1 - r["fill"])
        return abs(r["length"] - L) / 22 + abs(r["width"] - W) / 15 + (1 - r["fill"]) * 5
    stones = []
    for r in sorted(cand, key=quality):
        if any((r["mask"] & o["mask"]).sum() > 0.4 * min(r["mask"].sum(), o["mask"].sum()) for o in stones):
            continue
        stones.append(r)
    with_plane = [s for s in stones if "n" in s]
    level = np.median([s["n"] for s in with_plane], 0) if with_plane else np.array([0, 0, -1.0])
    level /= np.linalg.norm(level)
    for s in with_plane:
        s["height"] = float(s["centre"] @ level)          # larger = closer to the camera = higher
    # the top layer is set by flat, right-sized stones only: a stone leaning on top of the pile must not push every
    # flat stone "one layer down"
    def flat_ok(s):
        tilt = math.degrees(math.acos(min(1.0, abs(float(s["n"] @ level)))))
        return (tilt <= 6 and abs(s["length"] - L) <= 22 and abs(s["width"] - W) <= 15 and s["fill"] >= 0.85
                and not s["edge"])
    flat = [s for s in with_plane if flat_ok(s)]
    top = max((s["height"] for s in (flat or with_plane)), default=0.0)
    for s in stones:
        why = []
        if s["edge"]:
            why.append("cut by view")
        if "n" not in s:
            why.append("no depth")
        else:
            s["tilt"] = math.degrees(math.acos(min(1.0, abs(float(s["n"] @ level)))))
            s["layer_drop"] = top - s["height"]
            if abs(s["length"] - L) > 22 or abs(s["width"] - W) > 15:
                why.append(f"size {s['length']:.0f}x{s['width']:.0f}")
            if s["tilt"] > 6:
                why.append(f"tilt {s['tilt']:.0f}deg")
            if s["layer_drop"] > 39:
                why.append(f"{max(1, round(s['layer_drop'] / 78))} layer down")
            elif s["layer_drop"] < -39:
                why.append("above the top layer (leaning?)")
        if s["fill"] < 0.85:
            why.append(f"fill {s['fill']:.2f}")
        s["why"] = why
    ok = [s for s in stones if not s["why"]]
    chosen = min(ok, key=lambda s: np.hypot(*(cv2.minAreaRect(s["contour"])[0] - np.array([w / 2, h / 2]))),
                 default=None)

    out = img.copy()
    over = img.copy()
    for s in stones:
        col = (0, 220, 0) if s is chosen else ((0, 220, 255) if not s["why"] else (0, 0, 255))
        cv2.drawContours(over, [s["contour"]], -1, col, -1)
    out = cv2.addWeighted(over, 0.22, out, 0.78, 0)
    for i, s in enumerate(stones):
        col = (0, 220, 0) if s is chosen else ((0, 220, 255) if not s["why"] else (0, 0, 255))
        cv2.polylines(out, [s["box"].astype(np.int32)], True, col, 2 if s is chosen else 1, cv2.LINE_AA)
        cx, cy = cv2.minAreaRect(s["contour"])[0]
        txt = f"{i}" + ("" if not s["why"] else ": " + ", ".join(s["why"][:2]))
        cv2.putText(out, txt, (int(cx) - 30, int(cy)), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(out, txt, (int(cx) - 30, int(cy)), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1, cv2.LINE_AA)
    info = dict(shot=shot.name, stones=len(stones), pickable=len(ok))
    if chosen is not None:
        cups = cup_polys(chosen, K, D)
        (a, _), (b, _) = cups
        cv2.line(out, tuple(a.astype(int)), tuple(b.astype(int)), (255, 255, 255), 5, cv2.LINE_AA)
        cv2.line(out, tuple(a.astype(int)), tuple(b.astype(int)), (60, 60, 60), 2, cv2.LINE_AA)
        for cen, ring in cups:
            cv2.polylines(out, [ring.astype(np.int32)], True, (255, 140, 0), 3, cv2.LINE_AA)
            cv2.circle(out, tuple(cen.astype(int)), 3, (255, 140, 0), -1)
        info["chosen"] = dict(index=next(i for i, o in enumerate(stones) if o is chosen), size_mm=[round(chosen["length"]), round(chosen["width"])],
                              tilt_deg=round(chosen["tilt"], 1), distance_from_camera_mm=round(float(np.linalg.norm(chosen["centre"]))),
                              centre_camera_mm=chosen["centre"].round(1).tolist(), box_px=chosen["box"].round(1).tolist())
        lab = (f"{shot.name}: {len(stones)} stones, {len(ok)} pickable; chosen #{info['chosen']['index']} "
               f"{info['chosen']['size_mm'][0]}x{info['chosen']['size_mm'][1]} mm, tilt {info['chosen']['tilt_deg']} deg, "
               f"{info['chosen']['distance_from_camera_mm']} mm from camera; blue = cup lips")
    else:
        lab = f"{shot.name}: {len(stones)} stones, none pickable"
    cv2.rectangle(out, (0, 0), (w, 24), (0, 0, 0), -1)
    cv2.putText(out, lab, (6, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.imwrite(str(out_dir / f"{shot.name}.jpg"), out)
    print(lab, flush=True)
    return info, out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("shots", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    _, _, K, D = load_handeye()
    det = Detector()
    report, tiles = [], []
    for s in a.shots:
        info, img = run_shot(s, det, K, D, a.out)
        report.append(info)
        tiles.append(cv2.resize(img, (640, 400)))
    (a.out / "report.json").write_text(json.dumps(report, indent=1))
    while len(tiles) % 2:
        tiles.append(np.full_like(tiles[0], 255))
    cv2.imwrite(str(a.out / "sheet.jpg"), np.vstack([np.hstack(tiles[i:i + 2]) for i in range(0, len(tiles), 2)]))
    print("saved", a.out)


if __name__ == "__main__":
    main()
