#!/usr/bin/env python3
"""Where is the paving bed? From the video a fixed camera records at the start of a run, find the camera's pose in
the bed frame by plain geometry (PnP on the frame's edge lines), so that any plan point (x, y, z in bed mm) maps to
a pixel, and - once the camera's pose on the robot is known - to robot base coordinates.

Bed frame (same as vlad/paving_plan.json and Johan's bed_model.json): origin at the inner corner of the purple frame
that was paved first, x and y along the inner frame edges, z up, z = 0 on the paver tops (frame top is flush).
Inner size 2435 x 2435.

How:
  1. median of the frames in [--start, --end] s: people walking past disappear; checks the camera did not move.
  2. purple frame mask; its inner boundary = purple pixels next to grey (sand or stone, not the orange floor).
     It is the frame's top inner edge, z = 0 (checked on the 28 Nov video; --sand-edge-z to change).
  3. undistort those pixels (fisheye -> pinhole), so straight edges are straight; RANSAC finds the three visible
     inner edges: far, left, right.
  4. closed-form pose: left and right edges are parallel in the bed, so their image lines meet in the vanishing
     point of the bed direction that runs away from the camera; the far edge gives the other direction; the two
     far corners (line intersections, also where stones hide them) and the known 2435 mm give the distance.
  5. least squares (PnL): every boundary pixel to its projected model edge, at its own height.
  6. which way round the bed is (the 4 turns of the square look alike): the one that puts the manhole
     (Grounding DINO) nearest its known place.
  6b. pose and lens together (focal, principal point, k1, k2) on the frame edges and the manhole: the frame edges
     alone leave "a bit to the side" / "a bit turned" / "lens centre off" alike, and the lens values in --lens are
     another camera's; without this the plan grid misses the stones near the camera (--frame-only skips it,
     --fixed-lens keeps the lens). The fitted lens is saved as lens_fitted.json, usable as --lens next time.
     Check: overlap of the plan's already-laid stones with the stones the detector finds.
  7. output: bed_pose.json (camera in the bed frame, per-edge residuals, mm per pixel), overlay.jpg (plan drawn on
     the frame), top_view.jpg (the frame re-projected onto the bed plane, plan on top); with --cam-in-base also
     bed_in_base (bed origin and turn in robot base coordinates, for src/paving/plan.py).

Usage (from the repo root):
    vlad/.venv/bin/python vlad/bed_localization/bed_from_video.py data/johan-video/husky_cam_124821.mp4 \
        --start 0 --end 60 --out data/vlad-bed-localization/husky_124821

Lens: default is the ifm O3R 2D factory fisheye model in johan/paving/calibration/handeye.json (O3R222). The Husky
O3R225 has the same 2D module but its own unit values; --fit-focal lets the fit scale the focal length.
"""

import argparse
import json
import math
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

REPO = Path(__file__).resolve().parents[2]
HANDEYE = REPO / "johan/paving/calibration/handeye.json"
PLAN = REPO / "vlad/paving_plan.json"
SIDE = 2435.0
SAND_Z = -78.0                                      # sand surface below the paver tops (bed_model.json)
MANHOLE = np.array([1095.0, 1488.0, -15.0])         # cover top centre, bed mm (bed_model.json, +-35 mm stated)
MANHOLE_AXES = (182.5, 135.5)
STONE_V = 150                                       # HSV value above which the grey next to the frame is a stone top


# ---------------------------------------------------------------- camera model

def load_lens(path=HANDEYE):
    L = json.loads(Path(path).read_text())["lens_fisheye"]
    return np.array(L["K"], float), np.array(L["D"], float).reshape(-1)[:4]


def scaled(K, fs):
    K = K.copy()
    K[0, 0] *= fs
    K[1, 1] *= fs
    return K


def project(P, R, c, K, D, fs=1.0):
    """Bed points (N x 3, mm) -> pixels (N x 2), valid flag. R rows = camera axes in bed coords, c = camera centre."""
    X = (np.asarray(P, float) - c) @ R.T
    ok = X[:, 2] > 1.0
    uv, _ = cv2.fisheye.projectPoints(X.reshape(-1, 1, 3), np.zeros(3), np.zeros(3), scaled(K, fs), D.reshape(4, 1))
    return uv.reshape(-1, 2), ok


def undistort(px, K, D, fs=1.0):
    return cv2.fisheye.undistortPoints(np.asarray(px, float).reshape(-1, 1, 2), scaled(K, fs), D.reshape(4, 1)).reshape(-1, 2)


# ---------------------------------------------------------------- image

def median_frame(video, start, end, n=40):
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 5.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    i0 = int(start * fps)
    i1 = min(total - 1, int(end * fps)) if end else total - 1
    frames = []
    for i in np.linspace(i0, i1, min(n, i1 - i0 + 1)).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, f = cap.read()
        if ok:
            frames.append(f)
    if not frames:
        raise SystemExit(f"no frames read from {video}")
    med = np.median(np.stack(frames), 0).astype(np.uint8)
    e_med = cv2.Canny(cv2.cvtColor(med, cv2.COLOR_BGR2GRAY), 60, 150) > 0
    dt = cv2.distanceTransform((~e_med).astype(np.uint8), cv2.DIST_L2, 3)
    shifts = []
    for f in frames:
        e = cv2.Canny(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), 60, 150) > 0
        shifts.append(float(np.median(dt[e])) if e.any() else 0.0)
    return med, dict(frames=len(frames), fps=fps, from_s=round(i0 / fps, 1), to_s=round(i1 / fps, 1),
                     edge_shift_px_median=round(float(np.median(shifts)), 2), edge_shift_px_max=round(max(shifts), 2))


def purple_mask(img):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    m = cv2.inRange(hsv, (120, 60, 40), (165, 255, 255))
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    keep = np.zeros_like(m)
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] > 400:
            keep[lab == i] = 255
    return keep


def inner_boundary(img, purple, sand_z=SAND_Z):
    """Pixels just inside the frame (grey sand or stone next to purple) and their height: stone top 0, sand -78."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    P = purple > 0
    ring = (cv2.dilate(P.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=2) > 0) & ~P
    H = hsv[..., 0]
    S = cv2.blur(hsv[..., 1], (5, 5))
    V = cv2.blur(hsv[..., 2], (7, 7))
    # sand and stones are bluish grey (hue 70-125) or colourless; the hall floor is red-orange (hue < 25 or > 150)
    grey = (((H > 70) & (H < 125)) | (S < 12)) & (S < 70) & (V > 40)
    floor = ((H < 25) | (H > 150)) & (S > 25) & ~P
    # the pixel right next to purple has a mixed colour: decide by the colour 3-5 px further out on the same side
    # (the other side of the band is at least band width + 3 px away, out of the 9 x 9 window)
    dtp = cv2.distanceTransform((~P).astype(np.uint8), cv2.DIST_L2, 3)
    zone = (dtp >= 3) & (dtp <= 5)
    k = np.ones((9, 9), np.uint8)
    near_grey = cv2.dilate((zone & grey).astype(np.uint8), k) > 0
    near_floor = cv2.dilate((zone & floor).astype(np.uint8), k) > 0
    ring = (cv2.dilate(P.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & ~P
    ys, xs = np.nonzero(ring & near_grey & ~near_floor)
    z = np.where(V[ys, xs] > STONE_V, 0.0, sand_z)
    return np.stack([xs, ys], 1).astype(float), z


def find_manhole(img):
    try:
        import torch
        from PIL import Image
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor
    except ImportError:
        return None
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    name = "IDEA-Research/grounding-dino-tiny"
    proc = AutoProcessor.from_pretrained(name)
    model = AutoModelForZeroShotObjectDetection.from_pretrained(name).to(dev).eval()
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    inp = proc(images=pil, text="manhole cover. round metal lid.", return_tensors="pt").to(dev)
    with torch.no_grad():
        out = model(**inp)
    res = proc.post_process_grounded_object_detection(out, inp.input_ids, threshold=0.25, text_threshold=0.2,
                                                      target_sizes=[pil.size[::-1]])[0]
    best = None
    for b, s in zip(res["boxes"].cpu().numpy(), res["scores"].cpu().numpy()):
        x0, y0, x1, y1 = map(float, b)
        if (x1 - x0) * (y1 - y0) > 0.15 * img.shape[0] * img.shape[1]:
            continue
        if best is None or s > best[1]:
            best = ((x0, y0, x1, y1), float(s))
    if best is None:
        return None
    (x0, y0, x1, y1), s = best
    return dict(box=[x0, y0, x1, y1], centre=[(x0 + x1) / 2, (y0 + y1) / 2], score=round(s, 3))


# ---------------------------------------------------------------- lines

def fit_line(p):
    """Total least squares line through points (N x 2) -> (a, b, c) with a^2 + b^2 = 1."""
    m = p.mean(0)
    _, _, vt = np.linalg.svd(p - m)
    n = vt[1]
    return np.array([n[0], n[1], -n @ m])


def ransac_lines(q, tol, n_lines=7, min_pts=60, iters=800, seed=0):
    rng = np.random.default_rng(seed)
    left = np.arange(len(q))
    lines = []
    for _ in range(n_lines):
        if len(left) < min_pts:
            break
        best = None
        for _ in range(iters):
            i, j = rng.choice(left, 2, replace=False)
            d = q[j] - q[i]
            if np.hypot(*d) < 20 * tol:
                continue
            n = np.array([-d[1], d[0]]) / np.hypot(*d)
            dist = np.abs((q[left] - q[i]) @ n)
            inl = left[dist < tol]
            if best is None or len(inl) > len(best):
                best = inl
        if best is None or len(best) < min_pts:
            break
        ln = fit_line(q[best])
        inl = left[np.abs(q[left] @ ln[:2] + ln[2]) < 1.5 * tol]
        ln = fit_line(q[inl])
        lines.append((ln, inl))
        left = np.setdiff1d(left, inl)
    return lines


def meet(l1, l2):
    p = np.cross(l1, l2)
    return p / p[2] if abs(p[2]) > 1e-12 else p


def pick_far_left_right(lines, q):
    """far = the most horizontal line with points highest in the image; left / right = the two biggest others."""
    info = []
    for ln, inl in lines:
        ang = abs(math.degrees(math.atan2(-ln[0], ln[1])))        # direction angle of the line
        ang = min(ang, 180 - ang)                                 # 0 = horizontal
        info.append(dict(line=ln, idx=inl, horiz=ang, v=float(q[inl, 1].mean()), u=float(q[inl, 0].mean()), n=len(inl)))
    flat = [i for i in info if i["horiz"] < 30] or info
    far = min(flat, key=lambda i: i["v"])
    # one edge may come out as two RANSAC lines: take the biggest line on each side of the far edge's middle
    mid = far["u"]
    lefts = [i for i in info if i is not far and i["u"] < mid]
    rights = [i for i in info if i is not far and i["u"] > mid]
    if not lefts or not rights:
        raise SystemExit("could not find both side edges of the frame")
    return far, max(lefts, key=lambda i: i["n"]), max(rights, key=lambda i: i["n"])


# ---------------------------------------------------------------- pose

def closed_form(lf, ll, lr, z_far, z_right):
    """Pose of the canonical square (far edge y = SIDE, left x = 0, right x = SIDE, z up; camera looks along +y)
    from three image lines in normalized coordinates; far and left edges at height z_far, right edge at z_right.
    Returns Rc (canonical -> camera), t: X_cam = Rc X + t."""
    vp = np.cross(ll, lr)                                  # left and right edges are parallel: vanishing point
    dy = vp / np.linalg.norm(vp)
    if dy[2] < 0:
        dy = -dy
    nf = lf / np.linalg.norm(lf)                           # the far edge lies in the plane through the camera
    rx = np.cross(nf, dy)                                  # with this normal, and is perpendicular to dy
    rx /= np.linalg.norm(rx)
    if rx[0] < 0:
        rx = -rx
    ry = dy - (dy @ rx) * rx
    ry /= np.linalg.norm(ry)
    Rc = np.stack([rx, ry, np.cross(rx, ry)], 1)
    # distance: the two far corners (line intersections; a corner hidden under stones is still found) are on
    # their viewing rays and 2435 mm apart along rx: lam2 p2 - lam1 p1 = Rc (X2 - X1), least squares in lam1, lam2.
    # The far edge is at z_far; the far-right corner is taken at that height too (the right edge may be a stone
    # top, z_right; the difference is left to the refinement).
    p1, p2 = meet(lf, ll), meet(lf, lr)
    X1 = np.array([0.0, SIDE, z_far])
    X2 = np.array([SIDE, SIDE, z_far])
    lam = np.linalg.lstsq(np.stack([p2, -p1], 1), Rc @ (X2 - X1), rcond=None)[0]
    t = lam[1] * p1 - Rc @ X1
    return Rc, t


SIDES_CANON = {   # canonical model edges: a point on the edge and its direction
    "far": (np.array([0.0, SIDE]), np.array([1.0, 0.0])),
    "left": (np.array([0.0, 0.0]), np.array([0.0, 1.0])),
    "right": (np.array([SIDE, 0.0]), np.array([0.0, 1.0])),
}


def pnl_refine(Rc, t, q_px, side, z, K, D, fit_focal):
    """Least squares on rotation, translation (and focal scale): each boundary pixel to its model edge's image line."""
    x0 = np.concatenate([Rotation.from_matrix(Rc).as_rotvec(), t, [1.0] if fit_focal else []])
    names = list(SIDES_CANON)
    sid = np.array([names.index(s) for s in side])

    def res(x):
        R = Rotation.from_rotvec(x[:3]).as_matrix()
        tt = x[3:6]
        fs = x[6] if fit_focal else 1.0
        q = undistort(q_px, K, D, fs)
        out = np.empty(len(q))
        for k, nm in enumerate(names):
            m = sid == k
            if not m.any():
                continue
            p0, d = SIDES_CANON[nm]
            for zz in np.unique(z[m]):
                mm = m & (z == zz)
                A = R @ np.array([*p0, zz]) + tt
                B = R @ np.array([*(p0 + SIDE * d), zz]) + tt
                ln = np.cross(A, B)
                ln /= np.hypot(ln[0], ln[1])
                qq = np.concatenate([q[mm], np.ones((mm.sum(), 1))], 1)
                out[mm] = (qq @ ln) * K[0, 0] * fs        # distance to the edge's image line, ~ pixels
        return out

    # stay near the closed form (+-0.1 rad, +-300 mm): far from it the infinite edge lines allow false solutions
    step = np.array([0.1] * 3 + [300.0] * 3)
    lo = list(x0[:6] - step) + ([0.9] if fit_focal else [])
    hi = list(x0[:6] + step) + ([1.1] if fit_focal else [])
    r = least_squares(res, x0, loss="soft_l1", f_scale=2.0, bounds=(lo, hi), x_scale="jac")
    R = Rotation.from_rotvec(r.x[:3]).as_matrix()
    return R, r.x[3:6], (float(r.x[6]) if fit_focal else 1.0), res(r.x)


def canon_to_bed(k):
    """Turn of the square: bed = Rk (canon - ctr) + ctr, k quarter turns."""
    a = math.radians(90 * k)
    Rk = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    return Rk, np.array([SIDE / 2, SIDE / 2, 0.0])


def to_bed_pose(Rc, t, k):
    """Camera pose in the bed frame (R rows = camera axes in bed coords, c = camera centre) for quarter turn k."""
    Rk, ctr = canon_to_bed(k)
    R_cam_from_bed = Rc @ Rk.T
    t_bed = t + Rc @ (ctr - Rk.T @ ctr)
    c = -R_cam_from_bed.T @ t_bed
    return R_cam_from_bed, c


def laid_edge_points(plan_path, step=8.0):
    """Points along the outlines of the stones the plan marks as already laid (z = 0, bed mm)."""
    P = []
    for corners, laid in plan_polys(plan_path):
        if not laid:
            continue
        for i in range(4):
            a, b = corners[i], corners[(i + 1) % 4]
            n = max(2, int(np.hypot(*(b - a)) / step))
            for t in np.linspace(0, 1, n, endpoint=False):
                P.append([*(a + t * (b - a)), 0.0])
    return np.array(P)


def lens_with(K, x):
    """K with focal scale x[0] and principal point shift x[1], x[2] (px)."""
    K2 = K.copy()
    K2[0, 0] *= x[0]
    K2[1, 1] *= x[0]
    K2[0, 2] += x[1]
    K2[1, 2] += x[2]
    return K2


def detect_stone_mask(img):
    """Union of the stones Grounding DINO + SAM 2 find (same models as the pick pipeline)."""
    import sys
    sys.path.insert(0, str(REPO / "vlad/block_detection"))
    from pick_pipeline import Detector
    det = Detector()
    h, w = img.shape[:2]
    boxes = [(bx, s) for bx, s in det.boxes(img, 0.15) if (bx[2] - bx[0]) * (bx[3] - bx[1]) < 0.05 * w * h]
    out = []
    if boxes:
        res = det.sam.predict(img, bboxes=[bx for bx, _ in boxes], device=det.device, verbose=False)[0]
        for m in (res.masks.data.cpu().numpy() if res.masks is not None else []):
            m = cv2.resize(m.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
            if 300 < m.sum() < 0.03 * w * h:
                out.append(m)
    return out


def laid_blocks(plan_path):
    """8 corners (bed mm) of every stone the plan marks as already laid: top at z = 0, bottom at -78."""
    B = []
    for corners, laid in plan_polys(plan_path):
        if laid:
            B.append(np.vstack([np.c_[corners, np.zeros(4)], np.c_[corners, np.full(4, SAND_Z)]]))
    return np.array(B)


def render_blocks(blocks, R, c, K, D, shape, scale):
    """Silhouette of the laid stones as seen by the camera (convex hull of each block's 8 corners)."""
    h, w = shape
    m = np.zeros((int(h * scale), int(w * scale)), np.uint8)
    uv, ok = project(blocks.reshape(-1, 3), R, c, K, D)
    uv = (uv * scale).reshape(len(blocks), 8, 2)
    ok = ok.reshape(len(blocks), 8).all(1)
    for b_, o in zip(uv, ok):
        if o and np.abs(b_).max() < 4 * w:
            cv2.fillConvexPoly(m, cv2.convexHull(b_.astype(np.int32)), 1)
    return m


def stone_refine(R, c, k, img, pts, side, z, K, D, plan_path, manhole=None, fit_lens=True, scale=0.5):
    """Second stage: pose together with the lens (focal, principal point, k1, k2).
    The three frame edges alone leave "camera a bit to the side", "a bit turned" and "lens centre a bit off" nearly
    alike, which shows as a plan grid that misses the stones near the camera. The lens values in --lens are the
    wrist camera's (O3R222); this camera's own differ (28 Nov Husky O3R225: focal +17 %, centre (+60, -23) px).
    Cues: each frame edge (one group each, as if 30 points, sigma 1.5 px) and the manhole (sigma 6 px; its place
    is known to +-35 mm). Check: overlap (IoU) of the plan's already-laid stones, drawn as 78 mm blocks, with the
    stones Grounding DINO + SAM 2 find - reported, not fitted (fitting it did not move the pose)."""
    masks = detect_stone_mask(img)
    if not masks:
        return R, c, K, D, None
    blocks = laid_blocks(plan_path)
    # keep the detections that fall inside the bed (not the stack outside the frame): back-project centroids
    def inside_bed(masks, R, c, K, D):
        out = []
        for m in masks:
            ys, xs = np.nonzero(m)
            u = undistort([[xs.mean(), ys.mean()]], K, D)[0]
            dr = R.T @ np.array([u[0], u[1], 1.0])
            p = c + (0.0 - c[2]) / dr[2] * dr if dr[2] < 0 else np.array([1e9, 1e9, 0])
            if -60 < p[0] < SIDE + 60 and -60 < p[1] < SIDE + 60:
                out.append(m)
        return out

    keep = []
    for m in masks:
        ys, xs = np.nonzero(m)
        u = undistort([[xs.mean(), ys.mean()]], K, D)[0]
        dr = R.T @ np.array([u[0], u[1], 1.0])
        p = c + (0.0 - c[2]) / dr[2] * dr if dr[2] < 0 else np.array([1e9, 1e9, 0])
        if -150 < p[0] < SIDE + 150 and -150 < p[1] < SIDE + 150:
            keep.append(m)
    det = (np.max(keep, 0) if keep else np.zeros(img.shape[:2], np.uint8))
    det = cv2.resize(det, (int(img.shape[1] * scale), int(img.shape[0] * scale)), interpolation=cv2.INTER_NEAREST)
    Rk, ctr = canon_to_bed(k)
    lines = {nm: (Rk @ (np.array([*p0, 0.0]) - ctr) + ctr, Rk @ (np.array([*(p0 + SIDE * d), 0.0]) - ctr) + ctr)
             for nm, (p0, d) in SIDES_CANON.items()}

    def frame_px(Rx, cx, Kx, Dx):
        q = undistort(pts, Kx, Dx)
        out = np.empty(len(q))
        t = -Rx @ cx
        for nm, (A, B) in lines.items():
            msk = side == nm
            for zz in np.unique(z[msk]):
                mm = msk & (z == zz)
                ln = np.cross(Rx @ (A + [0, 0, zz]) + t, Rx @ (B + [0, 0, zz]) + t)
                ln /= np.hypot(ln[0], ln[1])
                out[mm] = (np.concatenate([q[mm], np.ones((mm.sum(), 1))], 1) @ ln) * Kx[0, 0]
        return np.abs(out)

    def parts(Rx, cx, Kx, Dx):
        sil = render_blocks(blocks, Rx, cx, Kx, Dx, img.shape[:2], scale)
        inter, union = float((sil & det).sum()), float((sil | det).sum())
        iou = inter / union if union else 0.0
        fp = frame_px(Rx, cx, Kx, Dx)
        per_edge = {nm: float(np.median(fp[side == nm])) for nm in lines if (side == nm).any()}
        mh = 0.0
        if manhole is not None:
            um, okm = project(MANHOLE[None], Rx, cx, Kx, Dx)
            mh = float(np.hypot(*(um[0] - manhole["centre"]))) if okm[0] else 300.0
        return iou, per_edge, mh

    def score(Rx, cx, Kx, Dx):
        iou, per_edge, mh = parts(Rx, cx, Kx, Dx)
        return 10 * (1 - iou) + sum(per_edge.values()) / 1.5 + mh / 8.0

    nl = 5 if fit_lens else 0
    lens_lo, lens_hi = np.array([0.8, -120, -120, -0.4, -0.4]), np.array([1.3, 120, 120, 0.4, 0.4])

    def unpack(x):
        Kx, Dx = K, D
        if fit_lens:
            Kx = lens_with(K, x[6:9])
            Dx = D.copy()
            Dx[:2] = x[9:11]
        return Rotation.from_rotvec(x[:3]).as_matrix(), x[3:6], Kx, Dx

    # (a) pose + lens from the frame edges (each edge one group, as if 30 points) and the manhole (sigma 6 px)
    def res_a(x):
        Rx, cx, Kx, Dx = unpack(x)
        fp = frame_px(Rx, cx, Kx, Dx)
        out = [fp[side == nm] / 1.5 * math.sqrt(30.0 / max(1, (side == nm).sum())) for nm in lines]
        if manhole is not None:
            um, okm = project(MANHOLE[None], Rx, cx, Kx, Dx)
            out.append((um[0] - manhole["centre"]) / 6.0 if okm[0] else np.array([50.0, 50.0]))
        return np.concatenate(out)

    x0 = np.concatenate([Rotation.from_matrix(R).as_rotvec(), c, [1.0, 0.0, 0.0, D[0], D[1]][:nl]])
    lo = np.r_[[-np.inf] * 6, lens_lo[:nl]]
    hi = np.r_[[np.inf] * 6, lens_hi[:nl]]
    xa = least_squares(res_a, x0, loss="soft_l1", f_scale=1.0, x_scale="jac", bounds=(lo, hi)).x
    # with the fitted pose, drop detections outside the bed again (the stack stands just outside the frame)
    Ra, ca, Ka, Da = unpack(xa)
    keep = inside_bed(masks, Ra, ca, Ka, Da) or keep
    det = (np.max(keep, 0) if keep else np.zeros(img.shape[:2], np.uint8))
    det = cv2.resize(det, (int(img.shape[1] * scale), int(img.shape[0] * scale)), interpolation=cv2.INTER_NEAREST)
    x = xa
    Rx, cx, Kx, Dx = unpack(x)
    iou, pe, mh = parts(Rx, cx, Kx, Dx)
    iou0, pe0, mh0 = parts(R, c, K, D)
    rd = lambda d: {k_: round(v, 2) for k_, v in d.items()}
    stats = dict(check_detected_stones=len(keep), check_iou_laid_vs_detected=round(iou, 3), frame_median_px_per_edge=rd(pe), manhole_px=round(mh, 1),
                 frame_only=dict(check_iou=round(iou0, 3), frame=rd(pe0), manhole_px=round(mh0, 1)),
                 moved_from_frame_only_mm=round(float(np.linalg.norm(cx - c)), 1))
    if fit_lens:
        stats["lens"] = dict(focal_scale=round(float(x[6]), 4), principal_point_shift_px=[round(float(x[7]), 1),
                             round(float(x[8]), 1)], k1=round(float(x[9]), 4), k2=round(float(x[10]), 4))
    return Rx, cx, Kx, Dx, stats


# ---------------------------------------------------------------- outputs

def plan_polys(plan_path):
    plan = json.loads(Path(plan_path).read_text())
    out = []
    for s in plan["stones"]:
        L, W = s["length_mm"], s["width_mm"]
        a = math.radians(s["angle_deg"])
        u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
        c = np.array([s["x_mm"], s["y_mm"]])
        out.append((np.array([c + sx * L / 2 * u + sy * W / 2 * v for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]),
                    s.get("already_laid", False)))
    return out


def densify(poly2d, z=0.0, n=12):
    pts = []
    for i in range(len(poly2d)):
        a, b = poly2d[i], poly2d[(i + 1) % len(poly2d)]
        for t in np.linspace(0, 1, n, endpoint=False):
            pts.append([*(a + (b - a) * t), z])
    return np.array(pts)


def draw_polyline(out, P, R, c, K, D, fs, col, w):
    uv, ok = project(P, R, c, K, D, fs)
    h, wd = out.shape[:2]
    for i in range(len(uv) - 1):
        if ok[i] and ok[i + 1] and all(-wd < v < 2 * wd for v in (*uv[i], *uv[i + 1])):
            cv2.line(out, tuple(uv[i].astype(int)), tuple(uv[i + 1].astype(int)), col, w, cv2.LINE_AA)


def draw_overlay(img, R, c, K, D, fs, plan_path, manhole, pts=None, side=None):
    out = img.copy()
    if pts is not None:
        cols = {"far": (0, 255, 255), "left": (255, 255, 0), "right": (0, 165, 255)}
        for (u, v), s in zip(pts.astype(int), side):
            if s in cols:
                out[v, u] = cols[s]
    for corners, laid in plan_polys(plan_path):
        P = densify(corners)
        draw_polyline(out, np.vstack([P, P[:1]]), R, c, K, D, fs, (150, 150, 150) if laid else (0, 200, 0), 1)
    for z, col in ((0.0, (0, 0, 255)), (SAND_Z, (0, 0, 140))):
        sq = densify(np.array([[0, 0], [SIDE, 0], [SIDE, SIDE], [0, SIDE]]), z, 120)
        draw_polyline(out, np.vstack([sq, sq[:1]]), R, c, K, D, fs, col, 2 if z == 0 else 1)
    tt = np.linspace(0, 2 * np.pi, 80)
    ell = np.stack([MANHOLE[0] + MANHOLE_AXES[0] * np.cos(tt), MANHOLE[1] + MANHOLE_AXES[1] * np.sin(tt),
                    np.full_like(tt, MANHOLE[2])], 1)
    draw_polyline(out, ell, R, c, K, D, fs, (255, 0, 255), 2)
    if manhole is not None:
        x0, y0, x1, y1 = map(int, manhole["box"])
        cv2.rectangle(out, (x0, y0), (x1, y1), (255, 120, 0), 1)
    for p, txt in (((0, 0, 0), "(0,0)"), ((SIDE, 0, 0), "x"), ((0, SIDE, 0), "y")):
        uv, ok = project(np.array([p], float), R, c, K, D, fs)
        if ok[0] and 0 <= uv[0, 0] < img.shape[1] and 0 <= uv[0, 1] < img.shape[0]:
            cv2.putText(out, txt, tuple(uv[0].astype(int)), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
    return out


def top_view(img, R, c, K, D, fs, plan_path, mm=5.0, margin=300.0):
    """The image re-projected onto the plane z = 0 in bed coordinates (x right, y up), with the plan on top."""
    xs = np.arange(-margin, SIDE + margin, mm)
    ys = np.arange(SIDE + margin, -margin, -mm)
    X, Y = np.meshgrid(xs, ys)
    uv, ok = project(np.stack([X.ravel(), Y.ravel(), np.zeros(X.size)], 1), R, c, K, D, fs)
    mx = np.where(ok, uv[:, 0], -1).reshape(X.shape).astype(np.float32)
    my = np.where(ok, uv[:, 1], -1).reshape(X.shape).astype(np.float32)
    out = cv2.remap(img, mx, my, cv2.INTER_LINEAR, borderValue=(255, 255, 255))

    def px(p):
        return (int(round((p[0] + margin) / mm)), int(round((SIDE + margin - p[1]) / mm)))

    for corners, laid in plan_polys(plan_path):
        cv2.polylines(out, [np.array([px(p) for p in corners], np.int32)], True,
                      (150, 150, 150) if laid else (0, 200, 0), 1, cv2.LINE_AA)
    cv2.rectangle(out, px((0, SIDE)), px((SIDE, 0)), (0, 0, 255), 2)
    cv2.ellipse(out, px(MANHOLE[:2]), (int(MANHOLE_AXES[0] / mm), int(MANHOLE_AXES[1] / mm)), 0, 0, 360, (255, 0, 255), 2)
    cv2.putText(out, "(0,0)", px((10, 40)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    return out


def bed_in_base(R_cam_from_bed, c_bed, T_base_cam):
    """T_base_cam: 4x4 camera -> robot base (mm). Bed origin and turn in base coords, as src/paving/plan.py uses."""
    T = np.eye(4)
    T[:3, :3] = R_cam_from_bed
    T[:3, 3] = -R_cam_from_bed @ c_bed
    T = np.asarray(T_base_cam, float) @ T
    return dict(x0=round(T[0, 3], 1), y0=round(T[1, 3], 1), z0_paver_top=round(T[2, 3], 1),
                yaw_deg=round(math.degrees(math.atan2(T[1, 0], T[0, 0])), 2), handed=1,
                bed_tilt_deg=round(math.degrees(math.acos(np.clip(T[2, 2], -1, 1))), 2), T_base_bed=T.round(4).tolist())


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path, help="video file, or a single image")
    ap.add_argument("--start", type=float, default=0.0, help="seconds")
    ap.add_argument("--end", type=float, default=60.0, help="seconds (0 = to the end)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--lens", type=Path, default=HANDEYE, help="json with lens_fisheye K, D")
    ap.add_argument("--fit-focal", action="store_true", help="let the fit scale the focal length (+-10 %%)")
    ap.add_argument("--plan", type=Path, default=PLAN)
    ap.add_argument("--turn", type=int, choices=[0, 1, 2, 3],
                    help="quarter turns of the bed (skip the manhole vote): 0 = the far edge is y = 2435")
    ap.add_argument("--sand-edge-z", type=float, default=0.0,
                    help="height of the purple/sand boundary: 0 = the frame's top inner edge (fits the 28 Nov video "
                         "to ~1 px; -78, the foot of an inner face at sand level, leaves 12 px on one edge)")
    ap.add_argument("--fixed-lens", action="store_true",
                    help="second stage: keep the lens values from --lens (default: fit focal and principal point)")
    ap.add_argument("--frame-only", action="store_true",
                    help="skip the second stage that also fits the joints of stones already laid (plan already_laid)")
    ap.add_argument("--cam-in-base", type=Path, help="json with T_base_cam (4x4, mm): the camera's pose on the robot")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    K, D = load_lens(a.lens)

    if a.video.suffix.lower() in (".jpg", ".png", ".jpeg"):
        img, info = cv2.imread(str(a.video)), {"frames": 1}
    else:
        img, info = median_frame(a.video, a.start, a.end)
    print(f"frames: {info}")
    if info.get("edge_shift_px_max", 0) > 3:
        print("   WARNING: the image moves between frames (camera not still?): choose a still part with --start/--end")
    cv2.imwrite(str(a.out / "median.jpg"), img)

    # 2-3: inner boundary of the frame -> straight lines
    purple = purple_mask(img)
    pts, z = inner_boundary(img, purple, a.sand_edge_z)
    q = undistort(pts, K, D)
    tol = 2.5 / K[0, 0]                                     # 2.5 px
    lines = ransac_lines(q, tol)
    far, left, right = pick_far_left_right(lines, q)
    side = np.array(["none"] * len(q), dtype=object)
    for nm, L in (("far", far), ("left", left), ("right", right)):
        side[L["idx"]] = nm
    used = side != "none"
    print(f"boundary pixels: {len(q)}, on the three edges: far {len(far['idx'])}, left {len(left['idx'])}, "
          f"right {len(right['idx'])}; next to stone tops: {int((z[used] == 0).sum())}")

    # 4: closed form
    z_far = float(np.median(z[far["idx"]]))
    z_right = float(np.median(z[right["idx"]]))
    Rc, t = closed_form(far["line"], left["line"], right["line"], z_far, z_right)
    R0, c0 = to_bed_pose(Rc, t, 0)
    print(f"closed form (far edge at z {z_far:g}, right edge at z {z_right:g}): camera {c0.round(0).tolist()}")
    # 5: PnL refine with each pixel at its own height
    Rc, t, fs, r = pnl_refine(Rc, t, pts[used], side[used], z[used], K, D, a.fit_focal)
    resid = {nm: dict(pixels=int((side[used] == nm).sum()),
                      median_abs_px=round(float(np.median(np.abs(r[side[used] == nm]))), 2),
                      p90_abs_px=round(float(np.percentile(np.abs(r[side[used] == nm]), 90)), 2))
             for nm in ("far", "left", "right")}

    # 6: which way round
    manhole = find_manhole(img)
    votes = []
    for k in range(4):
        R, c = to_bed_pose(Rc, t, k)
        um, okm = project(MANHOLE[None], R, c, K, D, fs)
        d = float(np.hypot(*(um[0] - manhole["centre"]))) if (manhole and okm[0]) else float("inf")
        votes.append(d)
    k = a.turn if a.turn is not None else int(np.argmin(votes))
    R, c = to_bed_pose(Rc, t, k)
    frame_only = dict(position_mm=c.round(1).tolist(), heading_deg=round(math.degrees(math.atan2(R[2, 1], R[2, 0])), 2))
    # 7: stones already laid near the camera
    stones = None
    if not a.frame_only:
        R, c, K, D, stones = stone_refine(R, c, k, img, pts[used], side[used], z[used], scaled(K, fs), D, a.plan,
                                          manhole, fit_lens=not a.fixed_lens)
        fs = 1.0
        if stones is not None:
            stones["frame_only_pose"] = frame_only
            print(f"laid stones: {stones}")
    if manhole:
        und = undistort([manhole["centre"]], K, D, fs)[0]
        dr = R.T @ np.array([und[0], und[1], 1.0])
        manhole["seen_at_bed_mm_if_top_at_z_-15"] = (c + (MANHOLE[2] - c[2]) / dr[2] * dr).round(0).tolist()
        manhole["px_from_bed_model_position_per_turn"] = [round(v, 1) for v in votes]

    f = R[2]
    rng = {nm: float(np.linalg.norm(np.array(p) - c)) for nm, p in
           (("far_left_corner", [0, SIDE, 0]), ("far_right_corner", [SIDE, SIDE, 0]), ("origin", [0, 0, 0]))}
    result = dict(
        video=str(a.video), frames=info, lens=str(a.lens), focal_scale=round(fs, 4), turn=k,
        lens_used=dict(K=K.round(3).tolist(), D=D.tolist()),
        camera_in_bed=dict(position_mm=c.round(1).tolist(),
                           heading_deg=round(math.degrees(math.atan2(f[1], f[0])), 2),
                           tilt_down_deg=round(math.degrees(-math.asin(np.clip(f[2], -1, 1))), 2),
                           R_bed_to_cam=R.round(6).tolist()),
        residuals_px=(dict(frame_only_fit=resid) if stones is None else
                      dict(final_frame_median_per_edge=stones["frame_median_px_per_edge"],
                           final_manhole=stones["manhole_px"], frame_only_fit=resid)),
        laid_stone_fit=stones,
        mm_per_px=[{nm: round(v / (K[0, 0] * fs), 1) for nm, v in rng.items()}],
        manhole=manhole,
        how_to_use=("pixel = cv2.fisheye.projectPoints of R_bed_to_cam @ (P_bed - position_mm) with lens_used K, D "
                    "(times focal_scale); "
                    "see project() in vlad/bed_localization/bed_from_video.py"),
    )
    if a.cam_in_base:
        result["bed_in_base"] = bed_in_base(R, c, json.loads(a.cam_in_base.read_text())["T_base_cam"])
    (a.out / "bed_pose.json").write_text(json.dumps(result, indent=1))
    if stones is not None and "lens" in stones:
        (a.out / "lens_fitted.json").write_text(json.dumps(dict(
            what="fisheye lens of the camera that took this video, fitted on the bed (bed_from_video.py)",
            video=str(a.video), lens_fisheye=dict(K=K.tolist(), D=D.tolist(), image_size=[img.shape[1], img.shape[0]])),
            indent=1))
    cv2.imwrite(str(a.out / "overlay.jpg"), draw_overlay(img, R, c, K, D, fs, a.plan, manhole, pts, side))
    cv2.imwrite(str(a.out / "top_view.jpg"), top_view(img, R, c, K, D, fs, a.plan))
    print(json.dumps({kk: result[kk] for kk in ("focal_scale", "turn", "camera_in_bed", "residuals_px", "mm_per_px")}, indent=1))
    if manhole:
        print("manhole:", manhole)
    print("saved", a.out)


if __name__ == "__main__":
    main()
