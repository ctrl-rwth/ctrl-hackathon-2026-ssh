"""Finding the placing pose in an L-corner of the laying front with the wrist depth head (look - move - look).

The L-corner = the side face of a block that sticks out of the laid row (the "tooth") + the front edge of the row.
Everything is measured in the camera's level frame on the sand plane, in mm:
    U = image right, V = image down (toward the Husky), origin = point straight below the lens.
At the laying front (wrist as on 28 Nov): U is about base -x and V about base +y.
"""
import json
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import handeye as h  # noqa: E402
import pick_tools as pt  # noqa: E402

BLOCK_L, BLOCK_W, BLOCK_H = 195.0, 95.0, 78.0


def sand_plane(P):
    """(c, n) of the sand plane in the camera frame, from the far half of the depth image."""
    cand = P[P[:, 1] < 0.0]
    rng, best = np.random.default_rng(0), None
    for _ in range(300):
        s = cand[rng.choice(len(cand), 3, replace=False)]
        n = np.cross(s[1] - s[0], s[2] - s[0])
        if np.linalg.norm(n) < 1e-9:
            continue
        n /= np.linalg.norm(n)
        n = n if n[2] > 0 else -n
        inl = np.abs((cand - s[0]) @ n) < 0.006
        if best is None or inl.sum() > best[0]:
            best = (inl.sum(), inl)
    c = cand[best[1]].mean(0)
    n = np.linalg.svd(cand[best[1]] - c)[2][2]
    return c, (n if n[2] > 0 else -n)


def level_frame(P, plane=None):
    """Depth points (m, colour-camera frame) -> U, V, H (mm) on the sand plane, and the lens height.
    plane = (c, n) from an earlier image at the same pose (after placing, blocks cover the sand)."""
    if plane is not None:
        c, n = np.asarray(plane[0], float), np.asarray(plane[1], float)
        nad = n * (n @ c)
        u = np.array([1.0, 0, 0]) - n * n[0]
        u /= np.linalg.norm(u)
        v = np.cross(n, u)
        return (P - nad) @ u * 1000, (P - nad) @ v * 1000, -((P - c) @ n) * 1000, float(n @ c * 1000)
    cand = P[P[:, 1] < 0.0]
    rng, best = np.random.default_rng(0), None
    for _ in range(300):
        s = cand[rng.choice(len(cand), 3, replace=False)]
        n = np.cross(s[1] - s[0], s[2] - s[0])
        if np.linalg.norm(n) < 1e-9:
            continue
        n /= np.linalg.norm(n)
        n = n if n[2] > 0 else -n
        inl = np.abs((cand - s[0]) @ n) < 0.006
        if best is None or inl.sum() > best[0]:
            best = (inl.sum(), inl)
    c = cand[best[1]].mean(0)
    n = np.linalg.svd(cand[best[1]] - c)[2][2]
    n = n if n[2] > 0 else -n
    nad = n * (n @ c)
    u = np.array([1.0, 0, 0]) - n * n[0]
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    return (P - nad) @ u * 1000, (P - nad) @ v * 1000, -((P - c) @ n) * 1000, float(n @ c * 1000)


def _robust_line(x, y):
    """y = a x + b through the points, dropping outliers twice."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    keep = np.ones(len(x), bool)
    for _ in range(3):
        a, b = np.polyfit(x[keep], y[keep], 1)
        r = y - (a * x + b)
        s = max(1.5, 1.4826 * np.median(np.abs(r[keep] - np.median(r[keep]))))
        keep = np.abs(r) < 2.5 * s
    return a, b, float(np.std(r[keep])), int(keep.sum())


def measure_corner(P, guess=(5.0, 122.0)):
    """Tooth side face and row front near `guess` (U, V of the corner). Returns the corner, the row's angle
    against the U axis (deg, positive = the row turns toward +V with growing U) and fit quality."""
    U, V, H, lens = level_frame(P)
    top = float(np.median(H[H > 45])) if (H > 45).sum() > 300 else BLOCK_H
    hi = H > 0.55 * top
    gu, gv = guess
    # row front: left of the corner, per 6 mm of U the first block-high V
    ru, rv = [], []
    for u0 in np.arange(gu - 150, gu - 8, 6):
        m = hi & (U >= u0) & (U < u0 + 6) & (V > gv - 45) & (V < gv + 70)
        if m.sum() > 5:
            ru.append(u0 + 3)
            rv.append(np.percentile(V[m], 5))
    # tooth's side face: beyond the row front (smaller V), per 6 mm of V the first block-high U
    tv, tu = [], []
    for v0 in np.arange(gv - 105, gv - 8, 6):
        m = hi & (V >= v0) & (V < v0 + 6) & (U > gu - 45) & (U < gu + 60)
        if m.sum() > 5:
            tv.append(v0 + 3)
            tu.append(np.percentile(U[m], 5))
    if len(ru) < 6 or len(tv) < 6:
        return {"ok": False, "reason": f"edges not found (row {len(ru)}, tooth {len(tv)} samples)", "lens": lens}
    a2, b2, s2, n2 = _robust_line(ru, rv)      # V = a2 U + b2
    a1, b1, s1, n1 = _robust_line(tv, tu)      # U = a1 V + b1
    Vc = (a2 * b1 + b2) / (1 - a1 * a2)
    Uc = a1 * Vc + b1
    return {"ok": True, "corner": [float(Uc), float(Vc)], "row_angle_deg": math.degrees(math.atan(a2)),
            "tooth_angle_deg": math.degrees(math.atan(-a1)), "row_rms": s2, "tooth_rms": s1, "n": [n2, n1],
            "lens": lens, "block_top": top}


def wanted_corner(joint=5.0):
    """Where the corner must appear (U, V) when the gripper centre sits on the centre of the block to be laid:
    block lies along U, its end face `joint` mm left of the tooth, its long face `joint` mm beyond the row."""
    return (BLOCK_L / 2 + joint, pt.GRIPPER_BEHIND_NADIR + BLOCK_W / 2 + joint)


def servo_to_corner(robot, guess=(5.0, 122.0), joint=5.0, tol=2.0, max_iter=5, log_dir=None, speed=30.0, want_override=None):
    """Look - move - look: first turn about the vertical until the row is parallel to the gripper, then shift
    until the corner sits at wanted_corner(). Returns the final tool pose record (the placing hover pose)."""
    from paving.robot import Pose
    want = np.array(want_override if want_override is not None else wanted_corner(joint))
    hist = []

    def look(tag):
        time.sleep(1.0)
        P = pt.grab_3d()
        m = measure_corner(P, guess=tuple(look.guess))
        if log_dir is not None:
            np.save(str(Path(log_dir) / f"{tag}.npy"), P.astype(np.float32))
            cv2.imwrite(str(Path(log_dir) / f"{tag}.jpg"), h.grab_2d())
        m["tag"] = tag
        hist.append(m)
        if m["ok"]:
            look.guess = m["corner"]
            print(f"{tag}: corner U {m['corner'][0]:6.1f} V {m['corner'][1]:6.1f}  row angle {m['row_angle_deg']:+5.1f} deg  "
                  f"tooth angle {m['tooth_angle_deg']:+5.1f}  fit rms {m['row_rms']:.1f}/{m['tooth_rms']:.1f} mm  lens {m['lens']:.0f}")
        else:
            print(f"{tag}: {m['reason']}")
        return m
    look.guess = list(guess)

    m = look("s0")
    if not m["ok"]:
        return None, hist
    # 1) yaw: U ~ base -x, V ~ base +y is a mirrored view, so turning the tool by +t about base z turns the
    #    row's angle in the camera frame by +t as well: to bring a row angle `a` to zero, turn by -a.
    #    (28 Nov: turning by +a went the wrong way and ran axis 4 into its -180 deg stop.)
    #    Every turn is first checked against the joint limits with the arm model; no trial-and-error turns.
    from paving.robot.kinematics import GofaKinematics
    kin = GofaKinematics()
    for k in range(2):
        ang = m["row_angle_deg"]
        if abs(ang) < 0.7:
            break
        p, j = robot.pose(), robot.joints()
        Rn = h.rot([0, 0, 1], -ang) @ h.quat_to_R(np.array(p.q))
        qj = h.ik(kin, Rn, np.array([p.x, p.y, p.z]), j)
        if qj is None or any(not lo + 6 <= v <= hi - 6 for v, (lo, hi) in zip(qj, kin.limits_deg)):
            print(f"yaw turn of {-ang:+.1f} deg refused: joints would be {None if qj is None else np.round(qj, 1)}")
            return None, hist
        robot.move(Pose(p.x, p.y, p.z, tuple(h.R_to_quat(Rn)), p.conf), speed=speed, linear=True)
        m2 = look(f"yaw{k + 1}")
        if not m2["ok"]:
            return None, hist
        if abs(m2["row_angle_deg"]) > abs(ang) + 0.5:
            print("yaw got worse, stopping instead of guessing")
            return None, hist
        m = m2
    # 2) shift: camera must move by (corner - want) in its own frame; U ~ base -x, V ~ base +y
    for k in range(max_iter):
        err = np.array(m["corner"]) - want
        if np.linalg.norm(err) < tol:
            break
        step = np.clip(err, -70, 70)
        p = robot.pose()
        robot.move(Pose(p.x - step[0], p.y + step[1], p.z, p.q, p.conf), speed=speed, linear=True)
        look.guess = list(np.array(m["corner"]) - step)
        m = look(f"shift{k + 1}")
        if not m["ok"]:
            return None, hist
    p = robot.pose()
    rec = {"x": p.x, "y": p.y, "z": p.z, "q": list(p.q), "conf": list(p.conf), "joints": robot.joints(),
           "corner": m["corner"], "want": want.tolist(), "error_mm": (np.array(m["corner"]) - want).tolist(),
           "row_angle_deg": m["row_angle_deg"], "lens_above_sand": m["lens"], "block_top_above_sand": m.get("block_top"), "joint": joint}
    if log_dir is not None:
        (Path(log_dir) / "servo.json").write_text(json.dumps({"final": rec, "history": hist}, indent=1))
    return rec, hist


VIEW_CORNER = (30.0, 120.0)   # where the corner should sit in the depth view while measuring (well inside it)


def locate_corner(robot, guess=(5.0, 122.0), joint=5.0, log_dir=None, speed=30.0):
    """Like servo_to_corner, but never chases the corner to the edge of the depth view: align the yaw, bring the
    corner to VIEW_CORNER, measure there, and compute the placing pose by dead reckoning from that view pose
    (U ~ base -x, V ~ base +y). Returns a record with the view pose and place_x / place_y."""
    from paving.robot import Pose
    want = np.array(wanted_corner(joint))
    rec, hist = servo_to_corner(robot, guess=guess, joint=joint, tol=6.0, max_iter=3, log_dir=log_dir, speed=speed,
                                want_override=VIEW_CORNER)
    if rec is None:
        return None, hist
    err = np.array(rec["corner"]) - want                 # camera must still move by err (U, V) to be over the slot
    rec["place_x"], rec["place_y"] = rec["x"] - err[0], rec["y"] + err[1]
    rec["view_to_place_uv"] = err.tolist()
    if log_dir is not None:
        (Path(log_dir) / "look.json").write_text(json.dumps(rec, indent=1))
    print(f"view pose x {rec['x']:.1f} y {rec['y']:.1f}; place pose x {rec['place_x']:.1f} y {rec['place_y']:.1f} "
          f"(offset U {err[0]:+.1f} V {err[1]:+.1f} mm)")
    return rec, hist
