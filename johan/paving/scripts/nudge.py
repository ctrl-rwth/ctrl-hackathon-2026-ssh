"""Fix a placed block where it lies: grip it, lift it a few mm, slide it, set it down, look again.

    python scripts/nudge.py --mm 8            slide 8 mm toward the tooth (+U, base -x at the laying front)
    python scripts/nudge.py --mm 4 --across 2 also 2 mm toward the row (+V, base +y)
"""
import argparse
import json
import sys
import time
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import handeye as h  # noqa: E402
import learn_place as lp  # noqa: E402
import pick_tools as pt  # noqa: E402
from paving.robot import Pose, connect  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mm", type=float, required=True, help="toward the tooth (+U)")
    ap.add_argument("--across", type=float, default=0.0, help="toward the row (+V)")
    ap.add_argument("--lift", type=float, default=3.0)
    a = ap.parse_args()
    assert abs(a.mm) <= 50 and abs(a.across) <= 10, "nudge too large"
    look = json.loads((lp.LEARN / "look" / "look.json").read_text())
    state = lp.LEARN / "last_placed.json"
    last = json.loads(state.read_text()) if state.exists() else json.loads(sorted(lp.LEARN.glob("0*/cycle.json"))[-1].read_text())["placed"]
    q, conf = tuple(look["q"]), tuple(look["conf"])
    tx, ty = last["target"]
    seat = last["seat_z"]
    pressed = seat - pt.FIRST_TOUCH_ABOVE_PRESSED
    dx, dy = lp.uv_to_base(a.mm, a.across)
    r = connect()
    assert r.state().ready_to_move
    r.vacuum(False)
    r.move(Pose(tx, ty, seat + 30, q, conf), speed=30, linear=True)
    r.move(Pose(tx, ty, pressed, q, conf), speed=5, linear=True)
    r.vacuum(True)
    time.sleep(2.5)
    r.move(Pose(tx, ty, pressed + a.lift, q, conf), speed=3, linear=True)
    r.move(Pose(tx + dx, ty + dy, pressed + a.lift, q, conf), speed=3, linear=True)
    r.move(Pose(tx + dx, ty + dy, pressed, q, conf), speed=3, linear=True)
    r.vacuum(False)
    time.sleep(1.0)
    r.move(Pose(tx + dx, ty + dy, seat + 40, q, conf), speed=15, linear=True)
    r.move(Pose(look["x"], look["y"], look["z"], q, conf), speed=30, linear=True)
    time.sleep(1.0)
    n = len(list(lp.LEARN.glob("nudge_*.jpg"))) + 1
    cv2.imwrite(str(lp.LEARN / f"nudge_{n:02d}.jpg"), h.grab_2d())
    state.write_text(json.dumps({"target": [tx + dx, ty + dy], "seat_z": seat}, indent=1))
    with open(lp.LEARN / "log.jsonl", "a") as f:
        f.write(json.dumps({"nudge": n, "mm": a.mm, "across": a.across, "from": [tx, ty], "to": [tx + dx, ty + dy]}) + "\n")
    print(f"nudge {n}: slid {a.mm:+.1f} mm toward the tooth, {a.across:+.1f} mm toward the row; photo nudge_{n:02d}.jpg")
    r.close()


if __name__ == "__main__":
    main()
