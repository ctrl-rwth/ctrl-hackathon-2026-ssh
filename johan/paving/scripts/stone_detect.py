"""Find single stones (195 x 95 mm) in a straight-down view (1 mm/px) of a stone layer (see stone_topview.py).

edge_map() makes the dark joints and brightness edges bright; kernel() is a 195 x 95 outline at an angle;
find() slides it over the view, takes the best peaks and reads each candidate's height from a height map.
It also returns false boxes (half a stone shifted, two half stones): check a candidate by its height, by
re-fitting at its own height (the fit must give 195 x 95) and by eye before pressing a gripper on it.
Used on 28 Nov for the first camera-found grab: far scan to choose, close scan (camera 0.45 m above) to refine.
"""
import numpy as np, cv2
L, W = 195, 95
def edge_map(img):
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.GaussianBlur(g, (0, 0), 1.5)
    bh = cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15)))   # dark thin joints
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)
    e = bh.astype(np.float32) + 0.5 * cv2.magnitude(gx, gy)
    return cv2.GaussianBlur(e, (0, 0), 2.0)
def kernel(angle_deg, long_along_y=True, t=7):
    l, w = (L, W) if long_along_y else (W, L)
    n = int(np.hypot(L, W)) + 21; k = np.zeros((n, n), np.float32); c = (n / 2, n / 2)
    box = cv2.boxPoints((c, (w, l), angle_deg)).astype(np.int32)
    out = np.zeros_like(k); cv2.polylines(out, [box], True, 1.0, t)
    inner = np.zeros_like(k); cv2.fillPoly(inner, [cv2.boxPoints((c, (w - 3 * t, l - 3 * t), angle_deg)).astype(np.int32)], 1.0)
    return out / out.sum() - 0.6 * inner / inner.sum()
def find(img, hm, z_top, z_tol=14, angles=range(-6, 7), min_fill=0.5):
    e = edge_map(img); cands = []
    for long_y in (True, False):
        for a in angles:
            k = kernel(a, long_y); r = cv2.filter2D(e, cv2.CV_32F, k)
            cands.append((r, a, long_y))
    best = np.max([c[0] for c in cands], axis=0); arg = np.argmax([c[0] for c in cands], axis=0)
    peaks = (best == cv2.dilate(best, np.ones((61, 61), np.uint8))) & (best > np.percentile(best, 97))
    out = []
    for r, c in zip(*np.nonzero(peaks)):
        _, a, long_y = cands[arg[r, c]]; l, w = (L, W) if long_y else (W, L)
        mask = np.zeros(hm.shape, np.uint8); cv2.fillPoly(mask, [cv2.boxPoints(((float(c), float(r)), (w - 16, l - 16), a)).astype(np.int32)], 1)
        zs = hm[(mask > 0) & np.isfinite(hm)]
        if len(zs) < 12: continue
        ring = np.zeros(hm.shape, np.uint8); cv2.fillPoly(ring, [cv2.boxPoints(((float(c), float(r)), (w + 60, l + 60), a)).astype(np.int32)], 1); ring[mask > 0] = 0
        zr = hm[(ring > 0) & np.isfinite(hm)]
        out.append(dict(col=int(c), row=int(r), angle=a, long_y=long_y, score=float(best[r, c]), z=float(np.median(zs)), z_std=float(zs.std()), n=int(len(zs)),
                        at_top=bool(abs(np.median(zs) - z_top) < z_tol), higher_near=float((zr > np.median(zs) + 25).mean()) if len(zr) else 0.0))
    return sorted(out, key=lambda d: -d["score"]), e
