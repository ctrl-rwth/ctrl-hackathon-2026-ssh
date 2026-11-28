"""Neighbour blocks as the measuring reference (idea from Johan, 28 Nov).

Every block is 195 x 95 x 78 mm, so the blocks next to the one we grip or place are the best reference:
  - their top faces give the height plane (no sand plane, no camera calibration needed),
  - their outlines give the scale and the row direction in the same picture,
  - joints are measured between top edges, at the same height.

    python3 scripts/neighbour_ref.py <folder with rgb.jpg + depth.npy>    (or explicit --rgb / --depth)

Pipeline: depth -> top plane (the plane of block tops, the one nearest the camera) -> colour image re-projected
onto that plane at 1 px = 1 mm ("top view") -> block outlines (depth mask + colour edges) -> joints.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import pick_tools as pt  # noqa: E402  (factory lens K, D of the wrist colour camera)

BLOCK = (195.0, 95.0, 78.0)


# ---------------------------------------------------------------- 1) planes from depth
def _ransac_plane(P, iters=400, tol=0.004, rng=None):
    rng = rng or np.random.default_rng(0)
    best = None
    for _ in range(iters):
        s = P[rng.choice(len(P), 3, replace=False)]
        n = np.cross(s[1] - s[0], s[2] - s[0])
        if np.linalg.norm(n) < 1e-9:
            continue
        n /= np.linalg.norm(n)
        n = n if n[2] > 0 else -n
        inl = np.abs((P - s[0]) @ n) < tol
        if best is None or inl.sum() > best[0]:
            best = (inl.sum(), inl)
    inl = best[1]
    c = P[inl].mean(0)
    n = np.linalg.svd(P[inl] - c)[2][2]
    n = n if n[2] > 0 else -n
    return c, n, inl


def planes(P, min_pts=1500, max_planes=3):
    """Dominant level planes (sand, block tops, ...) as (c, n, distance from the lens along n, inlier count)."""
    rest, out = P.copy(), []
    for _ in range(max_planes):
        if len(rest) < min_pts:
            break
        c, n, inl = _ransac_plane(rest)
        if inl.sum() < min_pts:
            break
        out.append((c, n, float(n @ c), int(inl.sum())))
        rest = rest[~inl]
    return out


def top_plane(P):
    """The plane of the block tops: among level planes (parallel within 8 deg), the one nearest the camera.
    If the other plane sits ~78 mm deeper it is the sand, which confirms the choice."""
    pl = planes(P)
    if not pl:
        return None
    ref = max(pl, key=lambda t: t[3])
    level = [t for t in pl if math.degrees(math.acos(min(1.0, abs(t[1] @ ref[1])))) < 8]
    top = min(level, key=lambda t: t[2])
    deeper = [t for t in level if t is not top]
    info = {"lens_to_top_mm": top[2] * 1000, "points": top[3]}
    if deeper:
        sand = max(deeper, key=lambda t: t[3])
        info["top_above_next_plane_mm"] = (sand[2] - top[2]) * 1000
    return top[0], top[1], info


# ---------------------------------------------------------------- 2) top view on that plane
def top_view(img, c, n, half=320, mm=1.0):
    """Colour image re-projected onto the top plane: square image, 1 px = mm, origin (centre) = point of the
    plane straight below the lens; x = camera x projected (image right), y = image down."""
    nad = n * (n @ c)
    u = np.array([1.0, 0, 0]) - n * n[0]
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    k = int(2 * half / mm)
    g = (np.arange(k) * mm - half) / 1000.0
    X, Y = np.meshgrid(g, g)
    pts = nad + X.reshape(-1, 1) * u + Y.reshape(-1, 1) * v
    pr, _ = cv2.fisheye.projectPoints(pts.reshape(-1, 1, 3), np.zeros(3), np.zeros(3), pt.K, pt.D)
    pr = pr.reshape(k, k, 2).astype(np.float32)
    visible = (pr[..., 0] > 0) & (pr[..., 0] < img.shape[1] - 1) & (pr[..., 1] > 0) & (pr[..., 1] < img.shape[0] - 1)
    tv = cv2.remap(img, pr[..., 0], pr[..., 1], cv2.INTER_LINEAR)
    tv[~visible] = 0
    return tv, (nad, u, v, half, mm), visible


def depth_mask(P, c, n, frame, tol=0.012):
    """Pixels of the top view that the depth head sees as block top (within tol of the top plane)."""
    nad, u, v, half, mm = frame
    on = np.abs((P - c) @ n) < tol
    Q = P[on]
    k = int(2 * half / mm)
    ix = (((Q - nad) @ u) * 1000 + half) / mm
    iy = (((Q - nad) @ v) * 1000 + half) / mm
    ok = (ix >= 0) & (ix < k) & (iy >= 0) & (iy < k)
    m = np.zeros((k, k), np.uint8)
    m[iy[ok].astype(int), ix[ok].astype(int)] = 255
    m = cv2.dilate(m, np.ones((3, 3), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    covered = np.zeros((k, k), np.uint8)                       # where the depth head looks at all
    ixa = (((P - nad) @ u) * 1000 + half) / mm
    iya = (((P - nad) @ v) * 1000 + half) / mm
    oka = (ixa >= 0) & (ixa < k) & (iya >= 0) & (iya < k)
    covered[iya[oka].astype(int), ixa[oka].astype(int)] = 255
    covered = cv2.morphologyEx(covered, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    return m, covered


# ---------------------------------------------------------------- 3) block outlines in the top view
def block_outlines(tv, visible, dmask=None, covered=None, min_area=6000):
    """Block tops are brighter than the joints and the sand. Threshold the top view (Otsu inside the visible
    area), optionally AND with the depth mask, split touching blocks along dark joint lines, fit rectangles."""
    g = cv2.cvtColor(tv, cv2.COLOR_BGR2GRAY)
    g = cv2.GaussianBlur(g, (5, 5), 0)
    vals = g[visible]
    thr, _ = cv2.threshold(vals.reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    bright = ((g > thr) & visible).astype(np.uint8) * 255
    # dark joints: local minima lines -> remove them so neighbours separate
    blackhat = cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15)))
    joints = (blackhat > 18).astype(np.uint8) * 255
    m = cv2.bitwise_and(bright, cv2.bitwise_not(joints))
    hsv = cv2.cvtColor(tv, cv2.COLOR_BGR2HSV)
    blue = cv2.inRange(hsv, (80, 50, 40), (130, 255, 255))            # suction cups / hoses
    m = cv2.bitwise_and(m, cv2.bitwise_not(cv2.dilate(blue, np.ones((9, 9), np.uint8))))
    if dmask is not None:
        # where the depth head looks, keep only points on the top plane (drops side faces and lower layers);
        # outside its narrower view keep the colour result
        allow = dmask if covered is None else cv2.bitwise_or(dmask, cv2.bitwise_not(covered))
        m = cv2.bitwise_and(m, allow)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    out = []
    edge = cv2.dilate((~visible).astype(np.uint8) * 255, np.ones((5, 5), np.uint8))
    for cn in cnts:
        a = cv2.contourArea(cn)
        if a < min_area:
            continue
        (cx, cy), (w, hh), ang = cv2.minAreaRect(cn)
        L, W = max(w, hh), min(w, hh)
        if w < hh:
            ang += 90.0
        ang = ((ang + 90) % 180) - 90                              # angle of the long side, -90..90
        cut = bool(edge[cn[:, 0, 1], cn[:, 0, 0]].any())           # touches the edge of the view -> cut off
        fill = a / max(L * W, 1)
        out.append({"cx": float(cx), "cy": float(cy), "length": float(L), "width": float(W), "angle": float(ang),
                    "area": float(a), "fill": round(fill, 2), "cut_off": cut,
                    "size_ok": bool(abs(L - BLOCK[0]) < 15 and abs(W - BLOCK[1]) < 10)})
    return out, m


def refine_edges(tv, blk, search=12):
    """Sub-pixel top edges of one block in the top view: along each of the 4 sides, the strongest brightness
    step within +-search px of the rectangle side (bright inside -> dark outside). Returns side offsets in mm
    (positive = the true edge lies outward) and the refined length / width."""
    g = cv2.GaussianBlur(cv2.cvtColor(tv, cv2.COLOR_BGR2GRAY), (3, 3), 0).astype(float)
    a = math.radians(blk["angle"])
    ex, ey = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    c0 = np.array([blk["cx"], blk["cy"]])
    sides = {"+L": (ex, blk["length"] / 2, ey, blk["width"]), "-L": (-ex, blk["length"] / 2, ey, blk["width"]),
             "+W": (ey, blk["width"] / 2, ex, blk["length"]), "-W": (-ey, blk["width"] / 2, ex, blk["length"])}
    res = {}
    for name, (nrm, dist, tang, span) in sides.items():
        offs = []
        for t in np.linspace(-0.35, 0.35, 15) * span:
            prof = []
            for s in range(-search, search + 1):
                p = c0 + nrm * (dist + s) + tang * t
                x, y = int(round(p[0])), int(round(p[1]))
                prof.append(g[y, x] if 0 <= y < g.shape[0] and 0 <= x < g.shape[1] else np.nan)
            prof = np.array(prof)
            if np.isnan(prof).any():
                continue
            d = np.diff(prof)                                     # inside -> outside; edge = most negative step
            i = int(np.argmin(d))
            if d[i] < -8:
                offs.append(i - search + 0.5)
        res[name] = float(np.median(offs)) if len(offs) >= 5 else None
    L = blk["length"] + (res["+L"] or 0) + (res["-L"] or 0) if res["+L"] is not None and res["-L"] is not None else None
    W = blk["width"] + (res["+W"] or 0) + (res["-W"] or 0) if res["+W"] is not None and res["-W"] is not None else None
    return res, L, W


def joints(blocks, max_gap=60):
    """Gap between facing long or short sides of neighbouring rectangles (same angle within 6 deg)."""
    out = []
    for i in range(len(blocks)):
        for j in range(i + 1, len(blocks)):
            A, B = blocks[i], blocks[j]
            da = abs(((A["angle"] - B["angle"] + 90) % 180) - 90)
            a = math.radians(A["angle"])
            ex, ey = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
            d = np.array([B["cx"] - A["cx"], B["cy"] - A["cy"]])
            along, across = d @ ex, d @ ey
            if abs(da - 90) < 8:                                   # L-corner: perpendicular neighbours
                # B's extent along A's long axis is B's width, across it B's length
                if abs(across) < (B["length"] + A["width"]) / 2 - 15:          # A's end faces B's long side
                    gap = abs(along) - A["length"] / 2 - B["width"] / 2
                    kind = "end joint (L)"
                elif abs(along) < (A["length"] + B["width"]) / 2 - 15:         # A's long side faces B's end
                    gap = abs(across) - A["width"] / 2 - B["length"] / 2
                    kind = "long joint (L)"
                else:
                    continue
                if -10 < gap < max_gap:
                    out.append({"a": i, "b": j, "kind": kind, "gap_mm": round(float(gap), 1)})
                continue
            if da > 6:
                continue
            if abs(across) < 0.6 * A["width"]:                    # end to end
                gap = abs(along) - (A["length"] + B["length"]) / 2
                kind = "end joint"
            elif abs(along) < 0.6 * A["length"]:                  # side by side
                gap = abs(across) - (A["width"] + B["width"]) / 2
                kind = "long joint"
            else:
                continue
            if -10 < gap < max_gap:
                out.append({"a": i, "b": j, "kind": kind, "gap_mm": round(float(gap), 1)})
    return out


# ---------------------------------------------------------------- run on one image pair
def analyse(img, P, draw=None):
    tp = top_plane(P)
    if tp is None:
        return {"ok": False, "reason": "no plane in the depth image"}
    c, n, info = tp
    tv, frame, visible = top_view(img, c, n)
    dmask, covered = depth_mask(P, c, n, frame)
    blocks, mask = block_outlines(tv, visible, dmask, covered)
    for b in blocks:
        res, L, W = refine_edges(tv, b)
        b["edges"] = res
        b["length_refined"] = None if L is None else round(L, 1)
        b["width_refined"] = None if W is None else round(W, 1)
        b["in_depth_view"] = bool(covered[int(b["cy"]), int(b["cx"])])
    full = [b for b in blocks if not b["cut_off"]]
    scale = None
    sizes = [(b["length_refined"], b["width_refined"]) for b in full if b["length_refined"] and b["width_refined"]]
    if sizes:
        Ls = np.array([s[0] for s in sizes])
        Ws = np.array([s[1] for s in sizes])
        scale = float(np.median(np.r_[Ls / BLOCK[0], Ws / BLOCK[1]]))
    for b in blocks:                                      # refined sizes are closer to the true top edges
        b["length_used"] = b["length_refined"] or b["length"]
        b["width_used"] = b["width_refined"] or b["width"]
        b["size_ok"] = bool(abs(b["length_used"] - BLOCK[0]) < 14 and abs(b["width_used"] - BLOCK[1]) < 10)
    # only blocks that measure like a real block (195 x 95 within 14 / 10 mm) are trusted as a reference
    use = [dict(b, length=b["length_used"], width=b["width_used"]) for b in full if b["size_ok"]]
    full = [b for b in full if b["size_ok"]]
    rep = {"ok": True, "plane": info, "blocks": blocks, "joints": joints(use), "scale_vs_true_size": scale}
    if draw is not None:
        vis = tv.copy()
        for i, b in enumerate(blocks):
            box = cv2.boxPoints(((b["cx"], b["cy"]), (b["length"], b["width"]), b["angle"])).astype(np.int32)
            cv2.polylines(vis, [box], True, (0, 255, 0) if not b["cut_off"] else (0, 165, 255), 2)
            cv2.putText(vis, f"{i}: {b['length_refined'] or b['length']:.0f}x{b['width_refined'] or b['width']:.0f}",
                        (int(b["cx"]) - 50, int(b["cy"])), 0, 0.6, (0, 0, 255), 2)
        for jn in rep["joints"]:
            A, B = blocks[[i for i, b in enumerate(blocks) if b in full][0]] if False else full[jn["a"]], full[jn["b"]]
            mid = (int((A["cx"] + B["cx"]) / 2), int((A["cy"] + B["cy"]) / 2))
            cv2.putText(vis, f"{jn['gap_mm']:.0f} mm", mid, 0, 0.7, (255, 0, 255), 2)
        cv2.drawMarker(vis, (frame[3], frame[3]), (255, 255, 255), cv2.MARKER_CROSS, 25, 2)
        cv2.imwrite(str(draw), vis)
    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", nargs="?")
    ap.add_argument("--rgb")
    ap.add_argument("--depth")
    ap.add_argument("--draw")
    a = ap.parse_args()
    rgb = a.rgb or str(Path(a.folder) / "rgb.jpg")
    dep = a.depth or str(Path(a.folder) / "depth.npy")
    rep = analyse(cv2.imread(rgb), np.load(dep).astype(np.float64), draw=a.draw)
    print(json.dumps(rep, indent=1, default=float))


if __name__ == "__main__":
    main()
