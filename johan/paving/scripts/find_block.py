"""Find the separate blocks under the wrist camera (depth image) and return the one nearest the gripper."""
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import place_tools as pl  # noqa: E402

GRIP_V = 55.0


def blocks(P, cell=3.0):
    U, V, H, lens = pl.level_frame(P)
    top = np.median(H[H > 50]) if (H > 50).sum() > 100 else 78.0
    hi = np.abs(H - top) < 12                                  # block-top surfaces only (not side faces)
    u0, v0 = -260.0, -120.0
    W, Hh = int(520 / cell), int(380 / cell)
    grid = np.zeros((Hh, W), np.uint8)
    iu = ((U[hi] - u0) / cell).astype(int)
    iv = ((V[hi] - v0) / cell).astype(int)
    ok = (iu >= 0) & (iu < W) & (iv >= 0) & (iv < Hh)
    grid[iv[ok], iu[ok]] = 255
    grid = cv2.morphologyEx(grid, cv2.MORPH_CLOSE, np.ones((2, 2), np.uint8))
    grid = cv2.erode(grid, np.ones((2, 2), np.uint8))          # split blocks that touch only across a joint
    n, lab, st, cen = cv2.connectedComponentsWithStats(grid)
    out = []
    for i in range(1, n):
        if st[i, 4] * cell * cell < 4000:                       # smaller than half a block top
            continue
        ys, xs = np.nonzero(lab == i)
        pts = np.c_[xs * cell + u0, ys * cell + v0].astype(np.float32)
        (cu, cv), (w, hgt), ang = cv2.minAreaRect(pts)
        out.append({"U": float(cu), "V": float(cv), "w": float(max(w, hgt)), "h": float(min(w, hgt)),
                    "angle": float(ang), "area": float(st[i, 4] * cell * cell),
                    "touches_edge": bool(xs.min() == 0 or xs.max() >= W - 1 or ys.min() == 0 or ys.max() >= Hh - 1)})
    return out, lens, top


def nearest(P):
    bl, lens, top = blocks(P)
    if not bl:
        return None, bl
    return min(bl, key=lambda b: abs(b["U"]) + abs(b["V"] - GRIP_V)), bl
