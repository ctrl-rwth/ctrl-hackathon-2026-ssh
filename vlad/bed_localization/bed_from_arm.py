#!/usr/bin/env python3
"""Where is the paving bed in robot coordinates? From pictures of the calibrated camera on the robot arm (ifm O3R222,
johan/paving/calibration/handeye.json: lens and camera-to-flange) taken at known robot poses.

Because the camera's pose in the robot base frame is known for every picture, each pixel can be put on the bed
plane directly in robot coordinates. Only the bed's place is unknown: origin (x0, y0), turn (yaw) and the height
of the paver tops (z). That is what this finds - the bed_in_base that src/paving/plan.py needs to turn plan
millimetres into robot targets.

Bed frame (vlad/paving_plan.json, Johan's bed_model.json): origin at the inner corner of the purple frame that was
paved first, x / y along the inner frame edges, z up, z = 0 on the paver tops. Inner size 2435 x 2435.

How:
  1. every picture is re-projected onto a horizontal plane at height z in robot coordinates (top view, 10 mm/px);
     the pictures of all shots go into one map.
  2. in that map: the purple frame, the stones Grounding DINO + SAM 2 find, the manhole.
  3. search: for each turn (1 deg steps) and height (10 mm steps) the plan - frame band, stones already laid,
     manhole - is slid over the map (template matching); best overlap wins. No start guess is needed.
  4. refine (least squares, x0 / y0 / yaw / z): the inner edge of the purple band on the frame's inner edges, the
     manhole on its place (+-35 mm).
  5. output: bed_in_base.json (x0, y0, yaw_deg, z of the paver tops, plan -> base transform), a top view in robot
     coordinates with the plan drawn on it, and each picture with the plan drawn on it.

Shots: a capture folder of src/paving/capture.py (meta.json + port0 image), or a JSON list
    [{"image": "path.jpg", "tool": [x, y, z], "q": [w, x, y, z]}, ...]     (tool0 pose in base, mm)

Usage (from the repo root):
    vlad/.venv/bin/python vlad/bed_localization/bed_from_arm.py data/vlad-bed-localization/arm_2026-11-28/shots.json \
        --out data/vlad-bed-localization/arm_2026-11-28
"""

import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "block_detection"))
import bed_from_video as bv                                   # noqa: E402  frame / manhole / plan helpers
from pick_pipeline import load_handeye, quat_to_R            # noqa: E402  the arm camera's calibration

SIDE = bv.SIDE
MANHOLE = bv.MANHOLE
BAND = 45.0              # purple band width drawn in the template, mm (frame top)


# ---------------------------------------------------------------- shots

def load_shots(path):
    path = Path(path)
    shots = []
    if path.is_dir() and (path / "meta.json").exists():
        items = [path]
    elif path.is_dir():
        items = sorted(p for p in path.iterdir() if (p / "meta.json").exists())
    else:
        items = json.loads(path.read_text())
    for it in items:
        if isinstance(it, Path):
            # capture.py: meta.json with robot_before / robot_after = {"pose": {x, y, z, q, ...}, ...}
            meta = json.loads((it / "meta.json").read_text())
            pose = ((meta.get("robot_before") or {}).get("pose") or (meta.get("robot_after") or {}).get("pose"))
            moved = meta.get("moved_during_shot_mm")
            imgs = sorted(it.glob("port0*_rgb.jpg"))
            if pose is None or not imgs or meta.get("camera_error") or (moved is not None and moved > 1.0):
                print(f"skip {it.name}: no pose, no wrist image, camera error or arm moved during the shot")
                continue
            shots.append(dict(image=str(imgs[0]), tool=[pose["x"], pose["y"], pose["z"]], q=pose["q"], name=it.name))
        else:
            ip = Path(it["image"])
            if not ip.is_absolute():
                ip = path.parent / ip
            shots.append(dict(image=str(ip), tool=it["tool"], q=it["q"], name=it.get("name", ip.stem)))
    return shots


def camera_in_base(tool, q):
    """R (camera -> base) and camera centre in base, mm (handeye: camera in tool0)."""
    Rc, tc, K, D = load_handeye()
    Rt = quat_to_R(np.asarray(q, float))
    return Rt @ Rc, Rt @ tc + np.asarray(tool, float), K, D


def project_base(P, Rbc, tbc, K, D):
    """Base points (N x 3, mm) -> pixels, in-front flag."""
    Xc = (np.asarray(P, float) - tbc) @ Rbc
    ok = Xc[:, 2] > 1.0
    uv, _ = cv2.fisheye.projectPoints(Xc.reshape(-1, 1, 3), np.zeros(3), np.zeros(3), K, D.reshape(4, 1))
    return uv.reshape(-1, 2), ok


def pixel_to_plane(px, z, Rbc, tbc, K, D):
    u = cv2.fisheye.undistortPoints(np.asarray(px, float).reshape(-1, 1, 2), K, D.reshape(4, 1)).reshape(-1, 2)
    d = np.c_[u, np.ones(len(u))] @ Rbc.T
    s = (z - tbc[2]) / d[:, 2]
    return tbc[None] + s[:, None] * d, s > 0


# ---------------------------------------------------------------- top view map in base coordinates

class Grid:
    def __init__(self, x0, x1, y0, y1, mm):
        self.x0, self.y1, self.mm = x0, y1, mm
        self.w, self.h = int((x1 - x0) / mm), int((y1 - y0) / mm)

    def xy(self):
        xs = self.x0 + (np.arange(self.w) + 0.5) * self.mm
        ys = self.y1 - (np.arange(self.h) + 0.5) * self.mm
        return np.meshgrid(xs, ys)

    def to_px(self, P):
        P = np.asarray(P, float)
        return np.stack([(P[..., 0] - self.x0) / self.mm, (self.y1 - P[..., 1]) / self.mm], -1)


def shot_footprint(shot, z, reach=3500.0):
    """Base x/y of the image corners and centre on the plane z (clipped to a reach around the camera)."""
    img_w, img_h = 1280, 800
    px = [[u, v] for u in np.linspace(0, img_w, 9) for v in np.linspace(0, img_h, 6)]
    P, ok = pixel_to_plane(px, z, shot["Rbc"], shot["tbc"], shot["K"], shot["D"])
    P = P[ok]
    c = shot["tbc"][:2]
    d = np.linalg.norm(P[:, :2] - c, axis=1)
    P = P[d < reach]
    return P[:, :2]


def warp(shot, layer, grid, z, nearest=False):
    X, Y = grid.xy()
    P = np.stack([X.ravel(), Y.ravel(), np.full(X.size, z)], 1)
    uv, ok = project_base(P, shot["Rbc"], shot["tbc"], shot["K"], shot["D"])
    h, w = layer.shape[:2]
    inside = ok & (uv[:, 0] >= 0) & (uv[:, 0] < w - 1) & (uv[:, 1] >= 0) & (uv[:, 1] < h - 1)
    mx = np.where(inside, uv[:, 0], -1).reshape(X.shape).astype(np.float32)
    my = np.where(inside, uv[:, 1], -1).reshape(X.shape).astype(np.float32)
    out = cv2.remap(layer, mx, my, cv2.INTER_NEAREST if nearest else cv2.INTER_LINEAR, borderValue=0)
    return out, inside.reshape(X.shape)


def features(shot):
    """Per picture: purple frame mask, stone mask, manhole mask (0/1 uint8), at image resolution."""
    img = shot["img"]
    purple = (bv.purple_mask(img) > 0).astype(np.uint8)
    stones = bv.detect_stone_mask(img)
    stone = (np.max(stones, 0) if stones else np.zeros(img.shape[:2], np.uint8)).astype(np.uint8)
    man = np.zeros(img.shape[:2], np.uint8)
    mh = bv.find_manhole(img)
    if mh is not None:
        x0, y0, x1, y1 = map(int, mh["box"])
        cv2.ellipse(man, ((x0 + x1) // 2, (y0 + y1) // 2), ((x1 - x0) // 2, (y1 - y0) // 2), 0, 0, 360, 1, -1)
    return dict(purple=purple, stone=stone & (1 - purple), manhole=man), mh


# ---------------------------------------------------------------- plan template in bed coordinates

def plan_template(plan_path, mm, yaw_deg):
    """Template layers of the plan turned by yaw (bed -> base turn), rendered at mm/px, with the bed origin's pixel."""
    a = math.radians(yaw_deg)
    Rz = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    corners = np.array([[-BAND, -BAND], [SIDE + BAND, -BAND], [SIDE + BAND, SIDE + BAND], [-BAND, SIDE + BAND]]) @ Rz.T
    lo = corners.min(0) - 2 * mm
    hi = corners.max(0) + 2 * mm
    w, h = int((hi[0] - lo[0]) / mm) + 1, int((hi[1] - lo[1]) / mm) + 1

    def px(P):          # bed xy -> template pixel (x right, y up like the grid)
        Q = np.asarray(P, float) @ Rz.T
        return np.stack([(Q[..., 0] - lo[0]) / mm, (hi[1] - Q[..., 1]) / mm], -1)

    band = np.zeros((h, w), np.float32)
    outer = np.array([[-BAND, -BAND], [SIDE + BAND, -BAND], [SIDE + BAND, SIDE + BAND], [-BAND, SIDE + BAND]])
    inner = np.array([[0, 0], [SIDE, 0], [SIDE, SIDE], [0, SIDE]])
    cv2.fillPoly(band, [px(outer).round().astype(np.int32)], 1.0)
    cv2.fillPoly(band, [px(inner).round().astype(np.int32)], 0.0)
    stone = np.zeros((h, w), np.float32)
    for c4, laid in bv.plan_polys(plan_path):
        if laid:
            cv2.fillPoly(stone, [px(c4).round().astype(np.int32)], 1.0)
    man = np.zeros((h, w), np.float32)
    t = np.linspace(0, 2 * np.pi, 60)
    ell = np.stack([MANHOLE[0] + bv.MANHOLE_AXES[0] * np.cos(t), MANHOLE[1] + bv.MANHOLE_AXES[1] * np.sin(t)], 1)
    cv2.fillPoly(man, [px(ell).round().astype(np.int32)], 1.0)
    origin_px = px(np.array([0.0, 0.0]))
    return dict(purple=band, stone=stone, manhole=man), origin_px


WEIGHTS = dict(purple=1.0, stone=0.5, manhole=0.5)


def search(maps, valid, grid, plan_path, yaws):
    """Slide the plan over the map for each yaw; score = weighted overlap, each layer scaled to its own size.
    Template cells outside the camera's view do not count against it (masked by `valid`)."""
    best = None
    for yaw in yaws:
        tpl, o_px = plan_template(plan_path, grid.mm, yaw)
        th, tw = tpl["purple"].shape
        pad = max(th, tw)
        score = None
        for name, wgt in WEIGHTS.items():
            M = cv2.copyMakeBorder(maps[name], pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0)
            V = cv2.copyMakeBorder(valid, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0)
            T = tpl[name]
            # matches minus misses: map is +1 where the feature is, -1 where it is seen and absent
            S = 2 * M - V
            r = cv2.matchTemplate(S, T, cv2.TM_CCORR) / max(1.0, float(T.sum()))
            score = wgt * r if score is None else score + wgt * r
        _, mx, _, loc = cv2.minMaxLoc(score)
        if best is None or mx > best[0]:
            # template top-left in the padded map -> bed origin in base mm
            ox = (loc[0] - pad + o_px[0]) * grid.mm + grid.x0
            oy = grid.y1 - (loc[1] - pad + o_px[1]) * grid.mm
            best = (mx, yaw, ox, oy)
    return best


# ---------------------------------------------------------------- refine

def bed_to_base(x0, y0, yaw, P):
    a = math.radians(yaw)
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    return np.asarray(P)[..., :2] @ R.T + [x0, y0]


def base_to_bed(x0, y0, yaw, P):
    a = math.radians(yaw)
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    return (np.asarray(P)[..., :2] - [x0, y0]) @ R


def refine(shots, start, manholes, fit_z=True):
    """x0, y0, yaw (and z) on the purple inner edge pixels (to the nearest bed side) and the manhole."""
    edge = []
    for s in shots:
        pts, _ = bv.inner_boundary(s["img"], bv.purple_mask(s["img"]), 0.0)
        if len(pts) > 3000:
            pts = pts[np.random.default_rng(0).choice(len(pts), 3000, replace=False)]
        edge.append((s, pts))

    z_fixed = start[3]

    def res(x):
        x0, y0, yaw = x[:3]
        z = x[3] if fit_z else z_fixed
        out = []
        for s, pts in edge:
            P, ok = pixel_to_plane(pts, z, s["Rbc"], s["tbc"], s["K"], s["D"])
            b = base_to_bed(x0, y0, yaw, P)                      # all points, so the length stays fixed
            # distance to the nearest of the four inner edges (only points near the frame count)
            d = np.stack([np.abs(b[:, 0]), np.abs(b[:, 0] - SIDE), np.abs(b[:, 1]), np.abs(b[:, 1] - SIDE)], 1)
            on = (b[:, 0] > -150) & (b[:, 0] < SIDE + 150) & (b[:, 1] > -150) & (b[:, 1] < SIDE + 150)
            dd = d.min(1)
            dd = np.where(ok & on & (dd < 120), dd, 120.0)
            out.append(dd / 5.0 / math.sqrt(max(1, len(dd)) / 300.0))
        for s, mh in manholes:
            if mh is None:
                continue
            P, ok = pixel_to_plane([mh["centre"]], z + MANHOLE[2], s["Rbc"], s["tbc"], s["K"], s["D"])
            out.append((base_to_bed(x0, y0, yaw, P[:1])[0] - MANHOLE[:2]) / 35.0 if ok[0] else np.array([10.0, 10.0]))
        return np.concatenate(out)

    x0 = np.asarray(start if fit_z else start[:3], float)
    r = least_squares(res, x0, loss="soft_l1", f_scale=1.0, x_scale=[20.0, 20.0, 0.5, 10.0][:len(x0)])
    x = r.x if fit_z else np.r_[r.x, z_fixed]
    return x, r


# ---------------------------------------------------------------- drawing

def draw_plan_on_shot(s, x0, y0, yaw, z, plan_path):
    out = s["img"].copy()

    def poly(P2, zz, col, w):
        B = bed_to_base(x0, y0, yaw, P2)
        uv, ok = project_base(np.c_[B, np.full(len(B), zz)], s["Rbc"], s["tbc"], s["K"], s["D"])
        for i in range(len(uv) - 1):
            if ok[i] and ok[i + 1] and np.abs(uv[i]).max() < 5000 and np.abs(uv[i + 1]).max() < 5000:
                cv2.line(out, tuple(uv[i].astype(int)), tuple(uv[i + 1].astype(int)), col, w, cv2.LINE_AA)

    for c4, laid in bv.plan_polys(plan_path):
        P = bv.densify(c4, 0, 10)[:, :2]
        poly(np.vstack([P, P[:1]]), z, (150, 150, 150) if laid else (0, 200, 0), 1)
    sq = bv.densify(np.array([[0, 0], [SIDE, 0], [SIDE, SIDE], [0, SIDE]]), 0, 80)[:, :2]
    poly(np.vstack([sq, sq[:1]]), z, (0, 0, 255), 2)
    t = np.linspace(0, 2 * np.pi, 60)
    ell = np.stack([MANHOLE[0] + bv.MANHOLE_AXES[0] * np.cos(t), MANHOLE[1] + bv.MANHOLE_AXES[1] * np.sin(t)], 1)
    poly(ell, z + MANHOLE[2], (255, 0, 255), 2)
    B = bed_to_base(x0, y0, yaw, np.array([[0.0, 0.0]]))
    uv, ok = project_base(np.c_[B, [z]], s["Rbc"], s["tbc"], s["K"], s["D"])
    if ok[0] and 0 <= uv[0, 0] < out.shape[1] and 0 <= uv[0, 1] < out.shape[0]:
        cv2.putText(out, "(0,0)", tuple(uv[0].astype(int)), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
    return out


def draw_top(ortho, grid, x0, y0, yaw, plan_path):
    out = ortho.copy()

    def poly(P2, col, w, closed=True):
        q = grid.to_px(bed_to_base(x0, y0, yaw, P2)).round().astype(np.int32)
        cv2.polylines(out, [q], closed, col, w, cv2.LINE_AA)

    for c4, laid in bv.plan_polys(plan_path):
        poly(c4, (150, 150, 150) if laid else (0, 200, 0), 1)
    poly(np.array([[0, 0], [SIDE, 0], [SIDE, SIDE], [0, SIDE]]), (0, 0, 255), 2)
    t = np.linspace(0, 2 * np.pi, 60)
    poly(np.stack([MANHOLE[0] + bv.MANHOLE_AXES[0] * np.cos(t), MANHOLE[1] + bv.MANHOLE_AXES[1] * np.sin(t)], 1),
         (255, 0, 255), 2)
    o = grid.to_px(bed_to_base(x0, y0, yaw, np.array([[0.0, 0.0]])))[0].astype(int)
    cv2.putText(out, "bed (0,0)", tuple(o), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
    # robot base
    b = grid.to_px(np.array([[0.0, 0.0]]))[0].astype(int)
    if 0 <= b[0] < out.shape[1] and 0 <= b[1] < out.shape[0]:
        cv2.circle(out, tuple(b), 8, (255, 128, 0), -1)
        cv2.putText(out, "robot base", (b[0] + 10, b[1]), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 128, 0), 2)
    return out


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("shots", type=Path, help="capture folder(s) or a JSON list of {image, tool, q}")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--plan", type=Path, default=bv.PLAN)
    ap.add_argument("--z", type=float, nargs=3, default=[-420.0, -300.0, 10.0], metavar=("LO", "HI", "STEP"),
                    help="paver-top heights to try in the search, base mm")
    ap.add_argument("--mm", type=float, default=10.0, help="map resolution for the search, mm/px")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    shots = load_shots(a.shots)
    mhs = []
    for s in shots:
        s["img"] = cv2.imread(s["image"])
        s["Rbc"], s["tbc"], s["K"], s["D"] = camera_in_base(s["tool"], s["q"])
        s["feat"], mh = features(s)
        mhs.append((s, mh))
        print(f"{s['name']}: camera at {s['tbc'].round(0).tolist()} looking {(s['Rbc'][:, 2]).round(2).tolist()}, "
              f"manhole {'found' if mh else 'not found'}")

    best = None
    for z in np.arange(a.z[0], a.z[1] + 1e-6, a.z[2]):
        foot = np.vstack([shot_footprint(s, z) for s in shots])
        lo, hi = foot.min(0) - 300, foot.max(0) + 300
        grid = Grid(lo[0], hi[0], lo[1], hi[1], a.mm)
        maps = {k: np.zeros((grid.h, grid.w), np.float32) for k in WEIGHTS}
        valid = np.zeros((grid.h, grid.w), np.float32)
        for s in shots:
            for k in WEIGHTS:
                m, inside = warp(s, s["feat"][k] * 255, grid, z, nearest=True)
                maps[k] = np.maximum(maps[k], (m > 127).astype(np.float32))
            valid = np.maximum(valid, inside.astype(np.float32))
        r = search(maps, valid, grid, a.plan, np.arange(0, 360, 2.0))
        print(f"   z {z:.0f}: best yaw {r[1]:.0f}, origin ({r[2]:.0f}, {r[3]:.0f}), score {r[0]:.3f}")
        if best is None or r[0] > best[0]:
            best = (r[0], r[1], r[2], r[3], z, grid, maps, valid)
    sc, yaw, ox, oy, z, grid, maps, valid = best
    # finer yaw at that height
    r = search(maps, valid, grid, a.plan, np.arange(yaw - 2, yaw + 2.01, 0.5))
    _, yaw, ox, oy = r
    print(f"search: yaw {yaw:.1f}, origin ({ox:.0f}, {oy:.0f}), paver tops z {z:.0f}")

    x, rr = refine(shots, [ox, oy, yaw, z], mhs, fit_z=a.z[0] != a.z[1])
    x0, y0, yw, zt = x
    print(f"refined: origin ({x0:.1f}, {y0:.1f}), yaw {yw:.2f}, paver tops z {zt:.1f}")

    # report: inner-edge residual per side, manhole
    rep = {}
    for s in shots:
        pts, _ = bv.inner_boundary(s["img"], bv.purple_mask(s["img"]), 0.0)
        P, ok = pixel_to_plane(pts, zt, s["Rbc"], s["tbc"], s["K"], s["D"])
        b = base_to_bed(x0, y0, yw, P[ok])
        d = np.stack([np.abs(b[:, 0]), np.abs(b[:, 0] - SIDE), np.abs(b[:, 1]), np.abs(b[:, 1] - SIDE)], 1)
        side = d.argmin(1)
        near = d.min(1) < 60
        per = {}
        for i, nm in enumerate(("x=0", "x=2435", "y=0", "y=2435")):
            m = near & (side == i)
            if m.sum() > 30:
                per[nm] = dict(pixels=int(m.sum()), median_mm=round(float(np.median(d[m, i])), 1))
        mh = dict(mhs)[s] if False else next((m_ for s_, m_ in mhs if s_ is s), None)
        man = None
        if mh is not None:
            Pm, okm = pixel_to_plane([mh["centre"]], zt + MANHOLE[2], s["Rbc"], s["tbc"], s["K"], s["D"])
            man = base_to_bed(x0, y0, yw, Pm[:1])[0].round(0).tolist()
        rep[s["name"]] = dict(frame_edges=per, manhole_seen_at_bed_mm=man)
        cv2.imwrite(str(a.out / f"plan_on_{s['name']}.jpg"), draw_plan_on_shot(s, x0, y0, yw, zt, a.plan))

    # top view in base coordinates (5 mm/px) from all shots, plan on top
    foot = np.vstack([shot_footprint(s, zt) for s in shots] +
                     [bed_to_base(x0, y0, yw, np.array([[-200, -200], [SIDE + 200, SIDE + 200], [-200, SIDE + 200],
                                                        [SIDE + 200, -200]]))])
    lo, hi = foot.min(0) - 100, foot.max(0) + 100
    g5 = Grid(lo[0], hi[0], lo[1], hi[1], 5.0)
    ortho = np.full((g5.h, g5.w, 3), 255, np.uint8)
    for s in shots:
        im, inside = warp(s, s["img"], g5, zt)
        ortho[inside] = im[inside]
    cv2.imwrite(str(a.out / "top_view_base.jpg"), draw_top(ortho, g5, x0, y0, yw, a.plan))

    a_ = math.radians(yw)
    T = np.eye(4)
    T[:2, :2] = [[math.cos(a_), -math.sin(a_)], [math.sin(a_), math.cos(a_)]]
    T[:3, 3] = [x0, y0, zt]
    result = dict(
        what="paving bed in robot base coordinates, from the arm camera (bed_from_arm.py)",
        shots=[dict(name=s["name"], image=s["image"], tool=s["tool"], q=s["q"]) for s in shots],
        x0=round(float(x0), 1), y0=round(float(y0), 1), yaw_deg=round(float(yw), 3), handed=1,
        paver_top_z=round(float(zt), 1),
        T_base_bed=T.round(5).tolist(),
        how_to_use="base = (x0, y0) + R(yaw) * (plan x, plan y); z of a paver top = paver_top_z",
        search=dict(yaw=float(yaw), origin=[round(float(ox), 1), round(float(oy), 1)], z=float(z), score=round(float(sc), 3)),
        check=rep,
    )
    (a.out / "bed_in_base.json").write_text(json.dumps(result, indent=1))
    print(json.dumps({k: result[k] for k in ("x0", "y0", "yaw_deg", "paver_top_z", "check")}, indent=1))
    print("saved", a.out)


if __name__ == "__main__":
    main()
