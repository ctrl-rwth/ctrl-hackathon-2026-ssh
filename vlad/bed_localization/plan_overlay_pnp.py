#!/usr/bin/env python3
"""Draw the paving plan on every wrist-camera picture, with the camera pose found per picture by PnP on the bed.

The lens of the wrist camera is calibrated (johan/paving/calibration/handeye.json), and the bed is known: a 2435 x
2435 mm purple frame (inner edge at the paver tops, z = 0) and the manhole at (1095, 1488). So for each picture the
camera pose relative to the bed can be solved on its own, without trusting the camera-to-flange transform:

  start   the pose predicted by the recorded arm pose + handeye.json + a bed_in_base estimate
  PnL     the inner-edge pixels of the purple band against the frame's four inner edges (each pixel to the image line
          of the side it lies next to), robust loss
  point   the manhole box centre (Grounding DINO) against the manhole, sigma 8 px
  bounds  +-300 mm, +-10 deg around the start

Output per picture: overlay_<name>.jpg (frame red, plan stones green / laid grey, manhole magenta, edge pixels used
yellow), and in report.json the residuals and how far the solved camera is from the one predicted by the arm pose and
handeye.json - which measures a shifted camera mount. sheet.jpg puts all overlays together.

Usage (from the repo root):
    vlad/.venv/bin/python vlad/bed_localization/plan_overlay_pnp.py SHOTS.json BED_IN_BASE.json --out DIR
"""

import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bed_from_arm as A          # noqa: E402
import bed_from_video as bv       # noqa: E402

SIDE = bv.SIDE
MANHOLE = bv.MANHOLE
SIDES = {"x=0": ((0.0, 0.0), (0.0, 1.0)), "x=2435": ((SIDE, 0.0), (0.0, 1.0)),
         "y=0": ((0.0, 0.0), (1.0, 0.0)), "y=2435": ((0.0, SIDE), (1.0, 0.0))}


def camera_in_bed(shot, bed):
    """Predicted camera pose in the bed frame: R (rows = camera axes in bed coords), c (bed mm, z up from paver top)."""
    Rbc, tbc, K, D = A.camera_in_base(shot["tool"], shot["q"])
    a = math.radians(bed["yaw_deg"])
    Rz = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])   # bed -> base turn
    o = np.array([bed["x0"], bed["y0"], bed["paver_top_z"]])
    c_bed = Rz.T @ (tbc - o)
    R_cam_from_bed = (Rz.T @ Rbc).T            # camera axes expressed in bed coords, as rows
    return R_cam_from_bed, c_bed, K, D


def project(P, R, c, K, D):
    return bv.project(P, R, c, K, D)


def assign_sides(pts, R, c, K, D, reach=250.0):
    """Back-project edge pixels onto the bed plane z = 0 and label each with the nearest inner side (or none)."""
    u = bv.undistort(pts, K, D)
    d = np.c_[u, np.ones(len(u))] @ R          # ray directions in bed coords
    s = -c[2] / d[:, 2]
    P = c[None, :2] + s[:, None] * d[:, :2]
    dist = np.stack([np.abs(P[:, 0]), np.abs(P[:, 0] - SIDE), np.abs(P[:, 1]), np.abs(P[:, 1] - SIDE)], 1)
    along = np.stack([P[:, 1], P[:, 1], P[:, 0], P[:, 0]], 1)
    dist = np.where((along > -150) & (along < SIDE + 150), dist, 1e9)
    k = dist.argmin(1)
    lab = np.array(list(SIDES))[k].astype(object)
    lab[(dist.min(1) > reach) | (s <= 0)] = None
    return lab


def solve(shot, bed, manhole):
    img = shot["img"]
    R0, c0, K, D = camera_in_bed(shot, bed)
    pts, _ = bv.inner_boundary(img, bv.purple_mask(img), 0.0)
    if len(pts) > 4000:
        pts = pts[np.random.default_rng(0).choice(len(pts), 4000, replace=False)]
    x0 = np.r_[Rotation.from_matrix(R0).as_rotvec(), c0]
    step = np.r_[[math.radians(10)] * 3, [300.0] * 3]
    x = x0.copy()
    lab = assign_sides(pts, R0, c0, K, D)

    def unpack(x):
        return Rotation.from_rotvec(x[:3]).as_matrix(), x[3:6]

    for it in range(3):
        use = np.array([l is not None for l in lab])
        P, L = pts[use], lab[use]
        if len(P) < 50:
            break

        def res(x):
            R, c = unpack(x)
            q = bv.undistort(P, K, D)
            t = -R @ c
            out = np.empty(len(q))
            for nm, (p0, d) in SIDES.items():
                m = L == nm
                if not m.any():
                    continue
                a_ = R @ np.array([p0[0], p0[1], 0.0]) + t
                b_ = R @ np.array([p0[0] + SIDE * d[0], p0[1] + SIDE * d[1], 0.0]) + t
                ln = np.cross(a_, b_)
                ln /= np.hypot(ln[0], ln[1])
                out[m] = (np.c_[q[m], np.ones(m.sum())] @ ln) * K[0, 0]
            parts = [out / 1.5 * math.sqrt(min(1.0, 600.0 / len(out)))]
            if manhole is not None:
                um, ok = project(MANHOLE[None], R, c, K, D)
                parts.append((um[0] - manhole["centre"]) / 8.0 if ok[0] else np.array([50.0, 50.0]))
            return np.concatenate(parts)

        x = least_squares(res, x, loss="soft_l1", f_scale=1.0, x_scale="jac", bounds=(x0 - step, x0 + step)).x
        R, c = unpack(x)
        lab = assign_sides(pts, R, c, K, D, reach=120.0 if it else 200.0)

    R, c = unpack(x)
    # report
    use = np.array([l is not None for l in lab])
    per = {}
    q = bv.undistort(pts, K, D)
    t = -R @ c
    for nm, (p0, d) in SIDES.items():
        m = use & (lab == nm)
        if m.sum() < 30:
            continue
        a_ = R @ np.array([p0[0], p0[1], 0.0]) + t
        b_ = R @ np.array([p0[0] + SIDE * d[0], p0[1] + SIDE * d[1], 0.0]) + t
        ln = np.cross(a_, b_)
        ln /= np.hypot(ln[0], ln[1])
        r = np.abs(np.c_[q[m], np.ones(m.sum())] @ ln) * K[0, 0]
        per[nm] = dict(pixels=int(m.sum()), median_px=round(float(np.median(r)), 2))
    mh_px = None
    if manhole is not None:
        um, ok = project(MANHOLE[None], R, c, K, D)
        mh_px = round(float(np.hypot(*(um[0] - manhole["centre"]))), 1) if ok[0] else None
    shift = dict(camera_moved_mm=round(float(np.linalg.norm(c - c0)), 1),
                 camera_turned_deg=round(math.degrees(np.linalg.norm(Rotation.from_matrix(R @ R0.T).as_rotvec())), 2))
    return R, c, K, D, pts[use], dict(frame_edges=per, manhole_px=mh_px, vs_arm_pose_and_handeye=shift,
                                      camera_in_bed_mm=c.round(1).tolist())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("shots", type=Path)
    ap.add_argument("bed", type=Path, help="bed_in_base.json from bed_from_arm.py (start guess)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--plan", type=Path, default=bv.PLAN)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    bed = json.loads(a.bed.read_text())
    shots = A.load_shots(a.shots)
    report, tiles = {}, []
    for s in shots:
        s["img"] = cv2.imread(s["image"])
        mh = bv.find_manhole(s["img"])
        R, c, K, D, used, info = solve(s, bed, mh)
        # manhole box must be on the bed: drop a wrong detection (e.g. the bucket next to the pile) and solve again
        if mh is not None and (info["manhole_px"] is None or info["manhole_px"] > 60):
            R2, c2, K2, D2, used2, info2 = solve(s, bed, None)
            info2["manhole_note"] = f"manhole box not used (it was {info['manhole_px']} px off: another object?)"
            R, c, K, D, used, info, mh = R2, c2, K2, D2, used2, info2, None
        report[s["name"]] = info
        out = bv.draw_overlay(s["img"], R, c, K, D, 1.0, a.plan, mh)
        for u, v in used.astype(int):
            cv2.circle(out, (u, v), 1, (0, 255, 255), -1)
        e = info["frame_edges"]
        label = (f"{s['name']}  edges " + ", ".join(f"{k} {v['median_px']}px" for k, v in e.items())
                 + (f"  manhole {info['manhole_px']}px" if info.get("manhole_px") is not None else "")
                 + f"  cam vs arm+handeye {info['vs_arm_pose_and_handeye']['camera_moved_mm']} mm "
                 f"{info['vs_arm_pose_and_handeye']['camera_turned_deg']} deg")
        cv2.rectangle(out, (0, 0), (out.shape[1], 26), (0, 0, 0), -1)
        cv2.putText(out, label, (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.imwrite(str(a.out / f"overlay_{s['name']}.jpg"), out)
        tiles.append(cv2.resize(out, (640, 400)))
        print(label, flush=True)
    (a.out / "report.json").write_text(json.dumps(report, indent=1))
    while len(tiles) % 3:
        tiles.append(np.full_like(tiles[0], 255))
    cv2.imwrite(str(a.out / "sheet.jpg"), np.vstack([np.hstack(tiles[i:i + 3]) for i in range(0, len(tiles), 3)]),
                [cv2.IMWRITE_JPEG_QUALITY, 85])
    print("saved", a.out)


if __name__ == "__main__":
    main()
