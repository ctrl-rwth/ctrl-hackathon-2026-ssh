"""Compare the RealSense overview (fixed camera off to the side) before and after a pick or a placement.

The camera runs on the Mac in loop mode (needs sudo once):
    sudo .venv-rs/bin/python scripts/rs_grab_mac.py --out data/realsense/live --loop 2

    python3 scripts/overview_check.py snap before      copy the latest live frame as "before"
    python3 scripts/overview_check.py snap after       copy it as "after"
    python3 scripts/overview_check.py diff             where did the scene change? (GRAB and PLACE areas)

Areas are from the saved overview (data/realsense/overview_2026-11-28/annotated.jpg), 424x240 image:
GRAB = pallet stack (right), PLACE = sand bed (left). The arm itself also changes the picture, so take
both photos with the arm parked in the same pose.
"""
import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
LIVE = ROOT / "data" / "realsense" / "live"
SNAP = ROOT / "data" / "realsense" / "snaps"
AREAS = {"GRAB": (285, 95, 424, 225), "PLACE": (0, 115, 285, 230)}   # x0, y0, x1, y1


def snap(name):
    SNAP.mkdir(parents=True, exist_ok=True)
    for f in ("color.jpg", "depth.npy"):
        shutil.copy(LIVE / f, SNAP / f"{name}_{f}")
    print("saved", name)


def diff():
    a, b = cv2.imread(str(SNAP / "before_color.jpg")), cv2.imread(str(SNAP / "after_color.jpg"))
    da, db = np.load(SNAP / "before_depth.npy").astype(np.float32), np.load(SNAP / "after_depth.npy").astype(np.float32)
    g = cv2.absdiff(cv2.GaussianBlur(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), (5, 5), 0),
                    cv2.GaussianBlur(cv2.cvtColor(b, cv2.COLOR_BGR2GRAY), (5, 5), 0))
    ok = (da > 0) & (db > 0)
    dd = np.where(ok, db - da, 0)                         # + = farther now (something removed), - = nearer (added)
    changed = (g > 30) | (np.abs(dd) > 40)
    changed = cv2.morphologyEx(changed.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    res = {}
    vis = b.copy()
    for name, (x0, y0, x1, y1) in AREAS.items():
        m = changed[y0:y1, x0:x1]
        frac = float(m.mean())
        d = dd[y0:y1, x0:x1][m]
        res[name] = {"changed_percent": round(100 * frac, 2),
                     "depth_change_mm": round(float(np.median(d)), 0) if d.size else 0.0,
                     "verdict": ("removed" if d.size and np.median(d) > 40 else "added" if d.size and np.median(d) < -40 else
                                 "changed" if frac > 0.004 else "no change")}
        cv2.rectangle(vis, (x0, y0), (x1 - 1, y1 - 1), (0, 255, 0) if name == "GRAB" else (0, 140, 255), 1)
    vis[changed] = (0.4 * vis[changed] + 0.6 * np.array([0, 0, 255])).astype(np.uint8)
    cv2.imwrite(str(SNAP / "diff.jpg"), vis)
    print(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    if sys.argv[1] == "snap":
        snap(sys.argv[2])
    else:
        diff()
