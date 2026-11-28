"""Close the end joint by looking: grip the placed block, hold it just above the sand, measure the gap between
its right edge and the tooth in the wrist colour image, slide, measure again, lower when the gap is right.

The block's position on the bellows changes every time it is lifted, so corrections are only trusted when the
camera sees block and tooth together. Tool -x slides the block to the right (toward the tooth) at the laying
front (checked 28 Nov with a 10 mm test move: tool +x -> scene +25 px).
"""
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import handeye as h  # noqa: E402
import learn_place as lp  # noqa: E402
import pick_tools as pt  # noqa: E402
from paving.robot import Pose, connect  # noqa: E402

MM_PER_PX = 0.31          # at block-top level from the view pose (17.5 mm / 57 px)
OUT = lp.LEARN / "servo_gap"


def gap_px(img, y0=400, y1=600, x0=480, x1=760):
    """Per row: block right edge = strongest bright->dark step, tooth left edge = strongest dark->bright step
    to the right of it. Returns the median gap in px and the median edge positions."""
    g = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(float)
    gaps, be, te = [], [], []
    for y in range(y0, y1, 8):
        d = np.diff(g[y, x0:x1])
        b = int(np.argmin(d))                       # bright -> dark (block edge)
        rest = d[b + 3:]
        if rest.size < 5:
            continue
        t = b + 3 + int(np.argmax(rest))            # dark -> bright (tooth edge)
        if d[b] < -6 and d[t] > 6:
            gaps.append(t - b)
            be.append(x0 + b)
            te.append(x0 + t)
    if len(gaps) < 6:
        return None
    return float(np.median(gaps)), float(np.median(be)), float(np.median(te))


def main(target_mm=4.0, max_iter=4):
    OUT.mkdir(parents=True, exist_ok=True)
    look = json.loads((lp.LEARN / "look" / "look.json").read_text())
    last = json.loads((lp.LEARN / "last_placed.json").read_text())
    q, conf = tuple(look["q"]), tuple(look["conf"])
    tx, ty = last["target"]
    seat = last["seat_z"]
    pressed = seat - pt.FIRST_TOUCH_ABOVE_PRESSED
    r = connect()
    assert r.state().ready_to_move
    r.vacuum(False)
    r.move(Pose(tx, ty, seat + 30, q, conf), speed=30, linear=True)
    r.move(Pose(tx, ty, pressed, q, conf), speed=5, linear=True)
    r.vacuum(True)
    time.sleep(2.5)
    hold = pressed + 30                           # block bottom ~10 mm above the sand
    r.move(Pose(tx, ty, hold, q, conf), speed=5, linear=True)
    x, y = tx, ty
    log = []
    for k in range(max_iter):
        time.sleep(0.8)
        img = h.grab_2d()
        cv2.imwrite(str(OUT / f"it{k}.jpg"), img)
        m = gap_px(img)
        if m is None:
            print(f"it {k}: edges not found, stopping here")
            break
        gmm = m[0] * MM_PER_PX
        log.append({"it": k, "x": x, "y": y, "gap_px": m[0], "gap_mm": gmm, "block_edge_px": m[1], "tooth_edge_px": m[2]})
        print(f"it {k}: gap {m[0]:.0f} px = {gmm:.1f} mm (block edge x {m[1]:.0f}, tooth edge x {m[2]:.0f})")
        err = gmm - target_mm
        if abs(err) < 1.5:
            break
        step = float(np.clip(err, -15, 15))
        x -= step                                  # tool -x -> block to the right
        r.move(Pose(x, y, hold, q, conf), speed=3, linear=True)
    r.move(Pose(x, y, pressed, q, conf), speed=3, linear=True)
    r.vacuum(False)
    time.sleep(1.0)
    r.move(Pose(x, y, seat + 40, q, conf), speed=15, linear=True)
    r.move(Pose(look["x"], look["y"], look["z"], q, conf), speed=30, linear=True)
    time.sleep(1.0)
    cv2.imwrite(str(OUT / "final_view.jpg"), h.grab_2d())
    (lp.LEARN / "last_placed.json").write_text(json.dumps({"target": [x, y], "seat_z": seat}, indent=1))
    (OUT / "log.json").write_text(json.dumps(log, indent=1))
    r.close()


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 4.0)
