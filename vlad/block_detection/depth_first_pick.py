#!/usr/bin/env python3
"""Depth-first stone picking: find the highest part of the pile from depth alone, move over it, then detect stones
there with the model, choose the best one and compute a grip that follows the stone, not the camera.

Stage 1 - overview shot, depth only
  * "up" = normal of the largest plane in the depth points (floor and stone tops are parallel), oriented towards
    the camera. Heights are measured along it, so a turned or tilted camera does not matter.
  * height map on that plane (10 mm cells); top plateau = cells within half a stone (39 mm) of the highest level;
    connected regions at least the size of a stone; the region nearest to the point below the camera wins.
  * move: camera 500 mm above the region centre along "up", looking straight down at it (current camera roll kept),
    turned into a flange pose with the wrist calibration.

Stage 2 - close shot over the region, model
  * Grounding DINO boxes -> SAM 2 masks (pick_pipeline.Detector); per mask a plane through its depth points
    (z = a x + b y + c in camera coordinates), size in mm, tilt from "up", height.
  * keep stones on the top plateau (within 39 mm of the highest flat stone), complete, 195 x 95 (+-22 / +-15 mm),
    tilt <= 6 deg, rectangular mask; among duplicate masks the most stone-like one.
  * grip for each candidate, two wrist options (cup row along the long side, 0 / 180 deg):
      tool frame turned from the taught pick (data/site/positions.json row_pick) so that its "down" is the stone's
      normal and the cup row lies along the stone's long side; cups centred on the stone; lips touch the top;
      approach along the normal.
      camera clearance: where the camera body is at the pressed pose, the highest depth point under it must be
      lower than the camera's lowest part (lens centre - --camera-drop) by --min-clearance.
  * best = passes all checks, best size / flatness / clearance, small wrist turn, near the image centre.

Gripper geometry (measured, at the taught pick orientation, robot base axes, yaw 0 = long side along base +y):
  cup-row centre = flange + (30, 0, -71.5) mm; cups 135 mm apart along y, lips 55 mm;
  camera lens centre = flange + R_taught @ t_camera (handeye.json), about (124, -19, -49) mm.

Robot coordinates use johan/paving/calibration/handeye.json. On 28 Nov the camera mount had moved against that
calibration (tens to hundreds of mm): the picture-level choice and the grip geometry are right, the absolute robot
coordinates are not until the calibration is redone.

Usage (from the repo root; nothing moves):
    vlad/.venv/bin/python vlad/block_detection/depth_first_pick.py --overview SHOT [--close SHOT] --out DIR
SHOT = a capture folder (meta.json, port0_O3R222_rgb.jpg, port2_O3R222_xyz.npy, port2_O3R222_distance.npy).
Without --close, stage 2 runs on the overview shot itself (what the arm would see before moving).
"""

import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from pick_pipeline import (L, W, REPO, WRIST_2D, WRIST_3D, Detector, load_handeye,  # noqa: E402
                           quat_to_R, R_to_quat, xyz_to_colour_frame)

POSITIONS = REPO / "data/site/positions.json"
HALF_STONE = 78.0 / 2
CUP_ROW = np.array([30.0, 0.0, -71.5])        # flange -> cup-row centre, base axes at the taught pick (yaw 0)
CUP_SPACING, CUP_D = 135.0, 55.0


# ---------------------------------------------------------------- shot and geometry

def load_shot(folder):
    folder = Path(folder)
    meta = json.loads((folder / "meta.json").read_text())
    pose = (meta.get("robot_before") or {}).get("pose") or meta["robot_after"]["pose"]
    img = cv2.imread(str(folder / f"{WRIST_2D}_rgb.jpg"))
    Rc, tc, K, D = load_handeye()
    xyz = np.load(folder / f"{WRIST_3D}_xyz.npy")
    dist = np.load(folder / f"{WRIST_3D}_distance.npy")
    P = xyz_to_colour_frame(xyz, dist) * 1000.0
    P = P[np.isfinite(P).all(1) & (P[:, 2] > 80)]
    uv, _ = cv2.fisheye.projectPoints(P.reshape(-1, 1, 3), np.zeros(3), np.zeros(3), K, D)
    uv = uv.reshape(-1, 2)
    h, w = img.shape[:2]
    ok = (uv[:, 0] >= 0) & (uv[:, 0] < w) & (uv[:, 1] >= 0) & (uv[:, 1] < h)
    P, uv = P[ok], uv[ok]
    Rt = quat_to_R(np.asarray(pose["q"], float))
    tool = np.array([pose["x"], pose["y"], pose["z"]], float)
    Rbc, tbc = Rt @ Rc, Rt @ tc + tool               # camera -> base
    return dict(name=folder.name, folder=folder, img=img, P=P, uv=uv, K=K, D=D, Rc=Rc, tc=tc,
                Rt=Rt, tool=tool, Rbc=Rbc, tbc=tbc, B=P @ Rbc.T + tbc)


def up_from_depth(P, iters=300, tol=6.0, seed=0):
    """Normal of the largest plane in the points (camera frame), pointing back towards the camera."""
    rng = np.random.default_rng(seed)
    best, best_n = None, None
    sub = P[rng.choice(len(P), min(len(P), 6000), replace=False)]
    for _ in range(iters):
        a, b, c = sub[rng.choice(len(sub), 3, replace=False)]
        n = np.cross(b - a, c - a)
        if np.linalg.norm(n) < 1e-6:
            continue
        n /= np.linalg.norm(n)
        inl = np.abs((sub - a) @ n) < tol
        if best is None or inl.sum() > best.sum():
            best, best_n = inl, n
    Q = sub[best]
    _, _, vt = np.linalg.svd(Q - Q.mean(0))
    n = vt[2]
    if n @ (-Q.mean(0)) < 0:                       # towards the camera (camera at the origin)
        n = -n
    return n / np.linalg.norm(n)


def plane_axes(u):
    e1 = np.cross(u, [0.0, 1.0, 0.0])
    if np.linalg.norm(e1) < 1e-3:
        e1 = np.cross(u, [1.0, 0.0, 0.0])
    e1 /= np.linalg.norm(e1)
    return e1, np.cross(u, e1)


class HeightMap:
    """Heights along "up" on a 10 mm grid in the plane coordinates (camera frame)."""

    def __init__(self, P, u, cell=10.0):
        self.u, self.cell = u, cell
        self.e1, self.e2 = plane_axes(u)
        self.a, self.b, self.h = P @ self.e1, P @ self.e2, P @ u
        self.a0, self.b0 = self.a.min(), self.b.min()
        ia = ((self.a - self.a0) / cell).astype(int)
        ib = ((self.b - self.b0) / cell).astype(int)
        self.shape = (ib.max() + 1, ia.max() + 1)
        grid = np.full(self.shape, np.nan)
        order = np.lexsort((self.h, ib, ia))
        for (j, i), hs in self._groups(ib[order], ia[order], self.h[order]):
            grid[j, i] = np.median(hs)
        self.grid = grid

    @staticmethod
    def _groups(ib, ia, h):
        key = ib.astype(np.int64) * 100000 + ia
        cut = np.flatnonzero(np.diff(key)) + 1
        for s, e in zip(np.r_[0, cut], np.r_[cut, len(key)]):
            yield (ib[s], ia[s]), h[s:e]

    def to_cam(self, i, j, h):
        a = self.a0 + (i + 0.5) * self.cell
        b = self.b0 + (j + 0.5) * self.cell
        return a * self.e1 + b * self.e2 + h * self.u

    def max_near(self, X, radius):
        """Highest height of the depth points within radius (in the plane) of camera-frame point X."""
        da = self.a - X @ self.e1
        db = self.b - X @ self.e2
        m = da * da + db * db < radius * radius
        return float(np.percentile(self.h[m], 95)) if m.sum() >= 5 else None


# ---------------------------------------------------------------- stage 1

def top_level(hm):
    """Highest height that a stone-sized patch of the height map reaches (holes of sparse depth filled first).
    Leaning stones and noise stick out above the layer but are smaller than a stone, so they don't set it."""
    g = hm.grid
    min_cells = 0.6 * L * W / hm.cell ** 2
    filled = np.where(np.isfinite(g), g, -1e9).astype(np.float32)
    dil = cv2.dilate(filled, np.ones((3, 3), np.uint8))
    gf = np.where(np.isfinite(g), g, np.where(dil > -1e8, dil, np.nan))
    vals = np.sort(gf[np.isfinite(gf)])[::-1]
    top = vals[-1]
    for v in vals[::5]:
        # a flat layer fills a narrow height band; a stone leaning at 30-40 deg spreads over 50+ mm and does not
        if ((gf <= v + 5) & (gf > v - 20.0)).sum() >= min_cells:
            top = v
            break
    return float(top), gf


def stage1(shot, standoff=500.0):
    u = up_from_depth(shot["P"])
    hm = HeightMap(shot["P"], u)
    g = hm.grid
    min_cells = 0.6 * L * W / hm.cell ** 2
    top, gf = top_level(hm)
    plateau = (np.nan_to_num(gf, nan=-1e9) > top - HALF_STONE).astype(np.uint8)
    plateau = cv2.morphologyEx(plateau, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    plateau = cv2.morphologyEx(plateau, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, cen = cv2.connectedComponentsWithStats(plateau, 8)
    # point below the camera, in grid indices
    i0, j0 = (0 - hm.a0) / hm.cell, (0 - hm.b0) / hm.cell
    regions = []
    for k in range(1, n):
        if st[k, cv2.CC_STAT_AREA] < min_cells:
            continue
        cells = lab == k
        hk = float(np.nanmedian(g[cells]))
        ci, cj = cen[k]
        regions.append(dict(label=k, area_cells=int(st[k, cv2.CC_STAT_AREA]), height=hk,
                            centre_ij=(float(ci), float(cj)), dist_cells=float(math.hypot(ci - i0, cj - j0))))
    if not regions:
        return dict(u=u, hm=hm, regions=[], chosen=None, plateau=plateau, lab=lab, top=top)
    chosen = min(regions, key=lambda r: (r["dist_cells"], -r["height"]))
    ci, cj = chosen["centre_ij"]
    X = hm.to_cam(ci, cj, chosen["height"])             # region centre on its top, camera frame
    # camera target: standoff above the region centre along up, looking along -up, roll kept close to now
    z_new = -u
    x_now = np.array([1.0, 0, 0])
    x_new = x_now - z_new * (x_now @ z_new)
    x_new /= np.linalg.norm(x_new)
    R_cam_new_in_cam = np.stack([x_new, np.cross(z_new, x_new), z_new], 1)   # new camera axes, old camera frame
    c_new = X + u * standoff
    # to base, then to the flange: R_base_cam = R_base_tool @ Rc  ->  R_base_tool = R_base_cam @ Rc^T
    Rbc_new = shot["Rbc"] @ R_cam_new_in_cam
    tbc_new = shot["Rbc"] @ c_new + shot["tbc"]
    Rt_new = Rbc_new @ shot["Rc"].T
    tool_new = tbc_new - Rt_new @ shot["tc"]
    chosen.update(centre_cam_mm=X.round(1).tolist(), centre_base_mm=(shot["Rbc"] @ X + shot["tbc"]).round(1).tolist(),
                  move_tool_mm=tool_new.round(1).tolist(), move_q=[round(v, 6) for v in R_to_quat(Rt_new)],
                  lateral_move_mm=round(float(np.linalg.norm((tool_new - shot["tool"])[:2])), 1))
    return dict(u=u, hm=hm, regions=regions, chosen=chosen, plateau=plateau, lab=lab, top=top)


# ---------------------------------------------------------------- stage 2

def stone_plane(mask, shot, u, K, D):
    m8 = mask.astype(np.uint8)
    cs, _ = cv2.findContours(m8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cs:
        return None
    c = max(cs, key=cv2.contourArea)
    (cx, cy), (w, h), a = cv2.minAreaRect(c)
    if min(w, h) < 8:
        return None
    box = cv2.boxPoints(((cx, cy), (w, h), a))
    H, Wd = shot["img"].shape[:2]
    r = dict(contour=c, box=box, fill=cv2.contourArea(c) / (w * h), mask=mask,
             edge=bool(box[:, 0].min() < 3 or box[:, 1].min() < 3 or box[:, 0].max() > Wd - 4 or box[:, 1].max() > H - 4))
    inner = cv2.erode(m8, np.ones((7, 7), np.uint8))
    ui = np.clip(shot["uv"].astype(int), 0, [Wd - 1, H - 1])
    Q = shot["P"][inner[ui[:, 1], ui[:, 0]] > 0]
    if len(Q) < 30:
        return r
    # top face only: a mask seen at an angle also covers the stone's side; side points are lower along "up"
    hq = Q @ u
    Q = Q[hq > np.percentile(hq, 85) - 20.0]
    if len(Q) < 30:
        return r
    keep = np.ones(len(Q), bool)
    for _ in range(3):
        A = np.c_[Q[keep, 0], Q[keep, 1], np.ones(keep.sum())]
        coef, *_ = np.linalg.lstsq(A, Q[keep, 2], rcond=None)
        res = Q[:, 2] - np.c_[Q[:, 0], Q[:, 1], np.ones(len(Q))] @ coef
        new = np.abs(res) < max(6.0, np.percentile(np.abs(res), 50))
        if new.sum() < 30:
            break
        keep = new
    n = np.array([coef[0], coef[1], -1.0])
    n /= np.linalg.norm(n)
    if n @ u < 0:
        n = -n
    cen = np.median(Q[keep], 0)
    cen[2] = coef[0] * cen[0] + coef[1] * cen[1] + coef[2]
    d = cen @ n

    def on_plane(px):
        rr = cv2.fisheye.undistortPoints(np.asarray(px, float).reshape(-1, 1, 2), K, D).reshape(-1, 2)
        rr = np.c_[rr, np.ones(len(rr))]
        return rr * (d / (rr @ n))[:, None]

    corners = on_plane(box)
    e1, e2 = np.linalg.norm(corners[1] - corners[0]), np.linalg.norm(corners[2] - corners[1])
    long_dir = (corners[1] - corners[0]) / e1 if e1 >= e2 else (corners[2] - corners[1]) / e2
    long_dir -= n * (long_dir @ n)
    long_dir /= np.linalg.norm(long_dir)
    r.update(n=n, centre=on_plane([[cx, cy]])[0], long_dir=long_dir, length=max(e1, e2), width=min(e1, e2),
             tilt=math.degrees(math.acos(min(1.0, float(n @ u)))), height=float(on_plane([[cx, cy]])[0] @ u))
    return r


def grip_options(s, shot, hm, a):
    """Two wrist options for one stone. Everything in the camera frame of the shot, then to base."""
    Rcb = shot["Rbc"].T                                  # base -> camera rotation
    # taught gripper geometry, base axes at the taught pick: cup row along +y, "down" = -z
    Rt0 = quat_to_R(np.asarray(json.loads(POSITIONS.read_text())["row_pick"]["q"], float))
    cam0 = Rt0 @ shot["tc"]                              # flange -> camera lens at the taught pick, base axes
    out = []
    for sign in (1.0, -1.0):
        y_dir = sign * s["long_dir"]                     # cup row along the long side
        z_up = s["n"]
        x_dir = np.cross(y_dir, z_up)
        F_cam = np.stack([x_dir, y_dir, z_up], 1)        # stone frame (x, y=row, z=up) in camera coordinates
        F = shot["Rbc"] @ F_cam                          # ... in base coordinates
        R_rot = F                                        # maps taught base axes (x, y, z) to the stone frame
        Rt_new = R_rot @ Rt0                             # new flange orientation in base
        c_base = shot["Rbc"] @ s["centre"] + shot["tbc"]
        n_base = shot["Rbc"] @ z_up
        lip = c_base + n_base * a.depth_bias            # corrected top point where the lips land
        flange_touch = lip - R_rot @ CUP_ROW
        flange_press = flange_touch - n_base * a.press
        approach = flange_touch + n_base * a.approach
        cam_lens = flange_press + R_rot @ cam0           # camera lens centre at the pressed pose, base
        cam_lens_c = Rcb @ (cam_lens - shot["tbc"])      # ... in the shot's camera frame
        cam_low = float(cam_lens_c @ hm.u) - a.camera_drop
        under = hm.max_near(cam_lens_c, a.camera_radius)
        # the neighbours' depth carries the same bias as the stone's top: correct it the same way
        clearance = None if under is None else cam_low - (under + a.depth_bias)
        # wrist turn about the stone normal from the taught orientation (0 = cup row along base +y)
        yb = F[:, 1]
        turn = math.degrees(math.atan2(-yb[0], yb[1]))
        cups_cam = [s["centre"] + k * CUP_SPACING / 2 * y_dir for k in (-1, 1)]
        out.append(dict(sign=sign, R=Rt_new, approach=approach, touch=flange_touch, press=flange_press,
                        cam_lens_cam=cam_lens_c, clearance=clearance, turn=turn, cups_cam=cups_cam))
    return out


def stage2(shot, det, u, a):
    K, D = shot["K"], shot["D"]
    img = shot["img"]
    h, w = img.shape[:2]
    hm = HeightMap(shot["P"], u)
    boxes = [(b, sc) for b, sc in det.boxes(img, 0.15) if (b[2] - b[0]) * (b[3] - b[1]) < 0.08 * w * h]
    res = det.sam.predict(img, bboxes=[b for b, _ in boxes], device=det.device, verbose=False)[0] if boxes else None
    masks = res.masks.data.cpu().numpy() if res is not None and res.masks is not None else []
    cand = []
    for m in masks:
        if m.shape != img.shape[:2]:
            m = cv2.resize(m.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
        r = stone_plane(m > 0.5, shot, u, K, D)
        if r is not None:
            cand.append(r)

    def quality(r):
        if "n" not in r:
            return 1e3 + (1 - r["fill"])
        return abs(r["length"] - L) / 22 + abs(r["width"] - W) / 15 + (1 - r["fill"]) * 5
    stones = []
    for r in sorted(cand, key=quality):
        if any((r["mask"] & o["mask"]).sum() > 0.4 * min(r["mask"].sum(), o["mask"].sum()) for o in stones):
            continue
        stones.append(r)
    normals = [s["n"] for s in stones if "n" in s and s["fill"] >= 0.85]
    level = np.median(normals, 0) if normals else u
    level = level / np.linalg.norm(level)
    for s in stones:
        if "n" in s:
            s["tilt_up"] = s["tilt"]                                        # against "up" (floor), for the grip
            s["tilt"] = math.degrees(math.acos(min(1.0, float(s["n"] @ level))))   # against the other stones
    top, _ = top_level(hm)                      # the top layer from depth, not from how well stones segment
    for s in stones:
        why = []
        if s["edge"]:
            why.append("cut by view")
        if "n" not in s:
            why.append("no depth")
        else:
            if abs(s["length"] - L) > 25 or abs(s["width"] - W) > 15:
                why.append(f"size {s['length']:.0f}x{s['width']:.0f}")
            if s["tilt"] > 10:
                why.append(f"leans {s['tilt']:.0f}")
            if s["tilt_up"] > 20:
                why.append(f"steep {s['tilt_up']:.0f}")
            if top is not None and s["height"] < top - HALF_STONE:
                why.append(f"{max(1, round((top - s['height']) / 78))} layer down")
            if top is not None and s["height"] > top + HALF_STONE:
                why.append("above top layer")
        if s["fill"] < 0.85:
            why.append(f"fill {s['fill']:.2f}")
        s["why"] = why
        s["grip"] = None
        if not why:
            opts = grip_options(s, shot, hm, a)
            ok = [o for o in opts if o["clearance"] is not None and o["clearance"] >= a.min_clearance]
            if ok:
                s["grip"] = min(ok, key=lambda o: abs(o["turn"]))
            else:
                best = max(opts, key=lambda o: -1e9 if o["clearance"] is None else o["clearance"])
                s["grip_rejected"] = best
                cl = best["clearance"]
                s["why"] = ["camera would touch" + ("" if cl is None else f" ({cl:.0f} mm)")]

    def score(s):
        cx, cy = cv2.minAreaRect(s["contour"])[0]
        return (abs(s["length"] - L) / 25 + abs(s["width"] - W) / 15 + s["tilt"] / 10
                + max(0.0, 30 - s["grip"]["clearance"]) / 30 + abs(s["grip"]["turn"]) / 90
                + math.hypot(cx - w / 2, cy - h / 2) / (w / 2))
    ok = [s for s in stones if s["grip"] is not None]
    chosen = min(ok, key=score) if ok else None
    return dict(stones=stones, chosen=chosen, top=top, hm=hm)


# ---------------------------------------------------------------- drawing

def project(X, K, D):
    uv, _ = cv2.fisheye.projectPoints(np.asarray(X, float).reshape(-1, 1, 3), np.zeros(3), np.zeros(3), K, D)
    return uv.reshape(-1, 2)


def ring(c, n, d, radius, k=40):
    e1, e2 = plane_axes(n)
    t = np.linspace(0, 2 * np.pi, k)
    return c + radius * (np.outer(np.cos(t), e1) + np.outer(np.sin(t), e2))


def draw_stage1(shot, s1):
    img = shot["img"].copy()
    K, D = shot["K"], shot["D"]
    hm = s1["hm"]
    h = shot["P"] @ s1["u"]
    lo, hi = np.percentile(h, 2), np.percentile(h, 99.5)
    col = np.clip((h - lo) / (hi - lo + 1e-6), 0, 1)
    over = img.copy()
    for (x, y), c in zip(shot["uv"].astype(int), col):
        cv2.circle(over, (x, y), 2, (int(255 * (1 - c)), int(80 + 100 * c), int(255 * c)), -1)
    img = cv2.addWeighted(over, 0.55, img, 0.45, 0)
    # plateau regions outlined
    for r in s1["regions"]:
        cells = (s1["lab"] == r["label"]).astype(np.uint8)
        cs, _ = cv2.findContours(cells, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        for c in cs:
            pts = np.array([hm.to_cam(p[0][0], p[0][1], r["height"]) for p in c])
            uv = project(pts, K, D).astype(np.int32)
            colr = (0, 255, 0) if s1["chosen"] is r else (0, 200, 255)
            cv2.polylines(img, [uv], True, colr, 3 if s1["chosen"] is r else 1, cv2.LINE_AA)
    ch = s1["chosen"]
    if ch:
        X = np.array(ch["centre_cam_mm"])
        p = project(X[None], K, D)[0].astype(int)
        cv2.drawMarker(img, tuple(p), (0, 255, 0), cv2.MARKER_CROSS, 40, 3)
        lab = (f"stage 1 ({shot['name']}): highest area -> move camera over it, 500 mm above; flange "
               f"{ch['move_tool_mm']} (lateral {ch['lateral_move_mm']} mm)")
    else:
        lab = f"stage 1 ({shot['name']}): no area of stone size on the top level"
    cv2.rectangle(img, (0, 0), (img.shape[1], 24), (0, 0, 0), -1)
    cv2.putText(img, lab, (6, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
    return img


def draw_stage2(shot, s2):
    img = shot["img"].copy()
    K, D = shot["K"], shot["D"]
    over = img.copy()
    for s in s2["stones"]:
        colr = (0, 220, 0) if s is s2["chosen"] else ((0, 220, 255) if s["grip"] is not None else (0, 0, 255))
        cv2.drawContours(over, [s["contour"]], -1, colr, -1)
    img = cv2.addWeighted(over, 0.25, img, 0.75, 0)
    for i, s in enumerate(s2["stones"]):
        chosen = s is s2["chosen"]
        colr = (0, 220, 0) if chosen else ((0, 220, 255) if s["grip"] is not None else (0, 0, 255))
        cv2.polylines(img, [s["box"].astype(np.int32)], True, colr, 2 if chosen else 1, cv2.LINE_AA)
        cx, cy = cv2.minAreaRect(s["contour"])[0]
        if s["why"]:
            cv2.putText(img, s["why"][0], (int(cx) - 40, int(cy)), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255, 255, 255), 1,
                        cv2.LINE_AA)
    for s in s2["stones"]:
        g = s.get("grip_rejected")
        if g is not None and s is not s2["chosen"]:
            cam = g["cam_lens_cam"]
            foot = cam - s["n"] * float((cam - s["centre"]) @ s["n"])
            cv2.polylines(img, [project(ring(foot, s["n"], 0, 40), K, D).astype(np.int32)], True, (0, 0, 255), 2,
                          cv2.LINE_AA)
    ch = s2["chosen"]
    if ch:
        g = ch["grip"]
        a_, b_ = (project(c[None], K, D)[0].astype(int) for c in g["cups_cam"])
        cv2.line(img, tuple(a_), tuple(b_), (255, 255, 255), 5, cv2.LINE_AA)
        for c in g["cups_cam"]:
            cv2.polylines(img, [project(ring(c, ch["n"], 0, CUP_D / 2), K, D).astype(np.int32)], True, (255, 140, 0), 3,
                          cv2.LINE_AA)
        # camera body footprint at the pressed pose (on the stone-top plane), and its centre
        cam = g["cam_lens_cam"]
        foot = cam - ch["n"] * float((cam - ch["centre"]) @ ch["n"])
        cv2.polylines(img, [project(ring(foot, ch["n"], 0, 40), K, D).astype(np.int32)], True, (255, 0, 255), 2,
                      cv2.LINE_AA)
        p = project(foot[None], K, D)[0].astype(int)
        cv2.putText(img, f"camera ({g['clearance']:.0f} mm clear)", (p[0] - 60, p[1] + 5), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, (255, 0, 255), 2, cv2.LINE_AA)
        lab = (f"stage 2 ({shot['name']}): chosen {ch['length']:.0f}x{ch['width']:.0f} mm, tilt {ch['tilt']:.1f} deg, "
               f"wrist turn {g['turn']:+.0f} deg, camera clearance {g['clearance']:.0f} mm; blue = cups, magenta = camera")
    else:
        lab = f"stage 2 ({shot['name']}): no stone passes (see red reasons)"
    cv2.rectangle(img, (0, 0), (img.shape[1], 24), (0, 0, 0), -1)
    cv2.putText(img, lab, (6, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
    return img


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--overview", type=Path, required=True)
    ap.add_argument("--close", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--standoff", type=float, default=500.0, help="camera height over the chosen area, mm")
    ap.add_argument("--depth-bias", type=float, default=-22.5, help="mm added along the normal to the depth top")
    ap.add_argument("--press", type=float, default=4.0)
    ap.add_argument("--approach", type=float, default=150.0, help="start of the straight approach along the normal")
    ap.add_argument("--camera-drop", type=float, default=20.0,
                    help="how far the camera body reaches below the lens centre, mm (not measured yet)")
    ap.add_argument("--camera-radius", type=float, default=40.0, help="camera body footprint radius, mm")
    ap.add_argument("--min-clearance", type=float, default=5.0)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    ov = load_shot(a.overview)
    s1 = stage1(ov, a.standoff)
    cv2.imwrite(str(a.out / "stage1.jpg"), draw_stage1(ov, s1))
    report = dict(overview=str(a.overview), stage1=dict(
        up_camera=s1["u"].round(4).tolist(), regions=s1["regions"], chosen=s1["chosen"]))
    print("stage 1:", json.dumps(s1["chosen"]) if s1["chosen"] else "no area")

    det = Detector()
    sh = load_shot(a.close) if a.close else ov
    u2 = up_from_depth(sh["P"])
    s2 = stage2(sh, det, u2, a)
    cv2.imwrite(str(a.out / "stage2.jpg"), draw_stage2(sh, s2))
    rep2 = dict(shot=str(a.close or a.overview), stones=len(s2["stones"]),
                passing=sum(s["grip"] is not None for s in s2["stones"]),
                reasons={k: sum(k in " ".join(s["why"]) for s in s2["stones"])
                         for k in ("size", "leans", "steep", "layer down", "above top", "fill", "no depth", "cut by", "camera")})
    if s2["chosen"]:
        ch, g = s2["chosen"], s2["chosen"]["grip"]
        rep2["chosen"] = dict(size_mm=[round(ch["length"]), round(ch["width"])], tilt_deg=round(ch["tilt"], 1),
                              wrist_turn_deg=round(g["turn"], 1), camera_clearance_mm=round(g["clearance"], 1),
                              approach_flange_mm=g["approach"].round(1).tolist(), touch_flange_mm=g["touch"].round(1).tolist(),
                              press_flange_mm=g["press"].round(1).tolist(), q=[round(v, 6) for v in R_to_quat(g["R"])],
                              note="robot coordinates via handeye.json - check the calibration first")
        print(f"stage 2: chosen {ch['length']:.0f}x{ch['width']:.0f} mm, tilt {ch['tilt']:.1f}, "
              f"wrist {g['turn']:+.0f} deg, camera clearance {g['clearance']:.0f} mm, press flange {g['press'].round(0)}")
    else:
        print("stage 2: nothing passes;", rep2["reasons"])
    report["stage2"] = rep2
    (a.out / "report.json").write_text(json.dumps(report, indent=1, default=float))


if __name__ == "__main__":
    main()
