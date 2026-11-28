#!/usr/bin/env python3
"""Check on plain photos (no depth, no robot pose) how the pick pipeline would grip blocks that lie turned or
crooked: same detector (Grounding DINO boxes -> SAM 2 masks -> rotated rectangle), same gripper placement
(two cups along the long side, cups centred on the block, wrist turned to the block's angle).

Scale: each block is measured against its own size ((long + short) / 290 px per mm), so a photo taken at an
angle still works; the check is then "does this outline look like a 195 x 95 top face, and do both cups land
inside the block's own mask".

Usage (from the repo root):
    vlad/.venv/bin/python vlad/block_detection/check_rotated_grasp.py \
        data/vlad-blocks-dataset/iphone_rotated_2026-11-28/*.png --out data/vlad-blocks-dataset/rotated_grasp_check
"""

import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pick_pipeline import L, W, Detector  # noqa: E402

CUP_SPACING, CUP_D = 135.0, 55.0     # measured gripper, mm
MAX_TURN = 30.0                      # pipeline --max-yaw: how far the wrist may turn from the taught pick
MIN_COVER = 0.97                     # share of each cup lip that must sit on the block's own top face


def rect_of(mask):
    cs, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cs:
        return None
    c = max(cs, key=cv2.contourArea)
    (cx, cy), (w, h), a = cv2.minAreaRect(c)
    if min(w, h) < 10:
        return None
    th = a if w >= h else a + 90                      # long-axis angle in the image, deg
    th = (th + 90) % 180 - 90
    return dict(c=(cx, cy), long=max(w, h), short=min(w, h), angle=th, fill=cv2.contourArea(c) / (w * h),
                box=cv2.boxPoints(((cx, cy), (w, h), a)), contour=c)


def disk_cover(mask, centre, r):
    d = np.zeros(mask.shape, np.uint8)
    cv2.circle(d, (int(round(centre[0])), int(round(centre[1]))), int(round(r)), 1, -1)
    area = d.sum()
    return float((d & mask).sum()) / area if area else 0.0


def judge(r, mask, ref_angle):
    px = (r["long"] + r["short"]) / (L + W)           # px per mm from the block's own size
    r["px_per_mm"] = px
    r["long_mm"], r["short_mm"] = r["long"] / px, r["short"] / px
    r["ratio"] = r["long"] / r["short"]
    turn = (r["angle"] - ref_angle + 90) % 180 - 90
    r["turn"] = turn
    t = math.radians(r["angle"])
    v = np.array([math.cos(t), math.sin(t)]) * (CUP_SPACING / 2) * px
    c = np.array(r["c"])
    r["cups"] = [c - v, c + v]
    r["cup_r"] = CUP_D / 2 * px
    r["cover"] = [disk_cover(mask, p, r["cup_r"]) for p in r["cups"]]
    why, warn = [], []
    if not (1.75 <= r["ratio"] <= 2.35):
        why.append(f"shape {r['ratio']:.2f}:1, not a 195x95 top (side face or part hidden)")
    if r["fill"] < 0.88:
        why.append(f"outline not rectangular (fill {r['fill']:.2f})")
    if abs(turn) > MAX_TURN:
        why.append(f"turned {turn:+.0f} deg > {MAX_TURN:g}")
    if min(r["cover"]) < MIN_COVER:
        why.append(f"cup off the block ({min(r['cover']) * 100:.0f}% of a lip on it)")
    if abs(turn) > 5:
        warn.append(f"wrist turns {turn:+.0f} deg")
    r["why"], r["warn"] = why, warn
    r["ok"] = not why
    return r


def same(a, b):
    return math.dist(a["c"], b["c"]) < 0.4 * min(a["short"], b["short"])


def draw(img, rects):
    out = img.copy()
    over = img.copy()
    for i, r in enumerate(rects):
        col = (0, 200, 0) if r["ok"] else (0, 0, 255)
        if r["ok"] and r["warn"]:
            col = (0, 200, 255)
        cv2.drawContours(over, [r["contour"]], -1, col, -1)
    out = cv2.addWeighted(over, 0.18, out, 0.82, 0)
    lw = max(2, img.shape[1] // 400)
    for i, r in enumerate(rects):
        col = (0, 200, 0) if r["ok"] else (0, 0, 255)
        if r["ok"] and r["warn"]:
            col = (0, 200, 255)
        cv2.polylines(out, [r["box"].astype(np.int32)], True, col, lw, cv2.LINE_AA)
        if r["ok"] or min(r["cover"]) > 0.5:
            a, b = (tuple(int(v) for v in p) for p in r["cups"])
            cv2.line(out, a, b, (255, 255, 255), lw + 4, cv2.LINE_AA)   # the cup plate
            cv2.line(out, a, b, (60, 60, 60), lw, cv2.LINE_AA)
            for p, cov in zip(r["cups"], r["cover"]):
                cc = (255, 160, 0) if cov >= MIN_COVER else (0, 0, 255)
                cv2.circle(out, tuple(int(v) for v in p), int(r["cup_r"]), cc, lw + 1, cv2.LINE_AA)
        cx, cy = (int(v) for v in r["c"])
        label = f"{i} {r['turn']:+.0f}deg"
        fs = img.shape[1] / 1400
        cv2.putText(out, label, (cx - 40, cy - 10), cv2.FONT_HERSHEY_SIMPLEX, fs, (0, 0, 0), 5, cv2.LINE_AA)
        cv2.putText(out, label, (cx - 40, cy - 10), cv2.FONT_HERSHEY_SIMPLEX, fs, (255, 255, 255), 2, cv2.LINE_AA)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    det = Detector()
    report = {}
    tiles = []
    for p in a.images:
        img = cv2.imread(str(p))
        h, w = img.shape[:2]
        boxes = [(b, s) for b, s in det.boxes(img, 0.2) if (b[2] - b[0]) * (b[3] - b[1]) < 0.3 * w * h]
        res = det.sam.predict(img, bboxes=[b for b, _ in boxes], device=det.device, verbose=False)[0] if boxes else None
        masks = res.masks.data.cpu().numpy() if res is not None and res.masks is not None else []
        rects = []
        for (box, score), m in sorted(zip(boxes, masks), key=lambda t: -t[0][1]):
            if m.shape != (h, w):
                m = cv2.resize(m.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
            m = (m > 0.5).astype(np.uint8)
            r = rect_of(m)
            if r is None or any(same(r, q) for q in rects):
                continue
            r["mask"], r["score"] = m, score
            edge = r["box"][:, 0].min() < 3 or r["box"][:, 1].min() < 3 or r["box"][:, 0].max() > w - 4 or r["box"][:, 1].max() > h - 4
            r["edge"] = bool(edge)
            rects.append(r)
        # the stack's own direction = the "taught" orientation for this photo: median angle of clean blocks
        clean = [r["angle"] for r in rects if r["fill"] > 0.9 and 1.8 <= r["long"] / r["short"] <= 2.3] or [0.0]
        ref = float(np.median(clean))
        for r in rects:
            judge(r, r["mask"], ref)
            if r["edge"]:
                r["why"].insert(0, "cut by the photo edge")
                r["ok"] = False
        rects.sort(key=lambda r: (r["c"][1], r["c"][0]))
        out = draw(img, rects)
        cv2.imwrite(str(a.out / f"{p.stem}.jpg"), out, [cv2.IMWRITE_JPEG_QUALITY, 88])
        tiles.append(cv2.resize(out, (960, int(960 * h / w))))
        rows = []
        print(f"== {p.name}: {len(rects)} blocks, stack direction {ref:+.0f} deg in the image")
        for i, r in enumerate(rects):
            rows.append(dict(i=i, turn_deg=round(r["turn"], 1), size_mm=[round(r["long_mm"]), round(r["short_mm"])],
                             ratio=round(r["ratio"], 2), fill=round(r["fill"], 2),
                             cup_cover=[round(c, 3) for c in r["cover"]], ok=r["ok"], why=r["why"], warn=r["warn"]))
            st = "GRIP OK" if r["ok"] else "NO     "
            print(f"  [{i:2d}] {st} turn {r['turn']:+6.1f}  ratio {r['ratio']:.2f} fill {r['fill']:.2f} "
                  f"cups on block {r['cover'][0] * 100:4.0f}% {r['cover'][1] * 100:4.0f}%  {'; '.join(r['why'] + r['warn'])}")
        report[p.stem] = dict(stack_direction_deg=round(ref, 1), blocks=rows)
    (a.out / "report.json").write_text(json.dumps(report, indent=1))
    # one sheet: 2 x 2
    hmax = max(t.shape[0] for t in tiles)
    tiles = [cv2.copyMakeBorder(t, 0, hmax - t.shape[0], 0, 0, cv2.BORDER_CONSTANT, value=(255, 255, 255)) for t in tiles]
    while len(tiles) % 2:
        tiles.append(np.full_like(tiles[0], 255))
    sheet = np.vstack([np.hstack(tiles[i:i + 2]) for i in range(0, len(tiles), 2)])
    cv2.imwrite(str(a.out / "sheet.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])
    print("saved", a.out)


if __name__ == "__main__":
    main()
