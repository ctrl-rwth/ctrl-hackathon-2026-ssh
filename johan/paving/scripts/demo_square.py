"""Moves the tool point around a small square above the current position and back.

Runs on the fake robot by default. On the real GoFa (--real) it asks before every move.

    python3 -s scripts/demo_square.py
    python3 -s scripts/demo_square.py --real --size 50 --speed 30
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from paving.robot import RobotError, connect  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", action="store_true", help="use the real GoFa (default: fake robot)")
    ap.add_argument("--size", type=float, default=50.0, help="side length in mm")
    ap.add_argument("--speed", type=float, default=30.0, help="mm/s")
    a = ap.parse_args()

    robot = connect(fake=not a.real)
    try:
        start = robot.pose()
        s = a.size
        path = [start.moved(dx=s), start.moved(dx=s, dy=s), start.moved(dy=s), start]
        for i, target in enumerate(path, 1):
            if a.real and input(f"move {i}/{len(path)} to ({target.x:.1f}, {target.y:.1f}, {target.z:.1f})? [y/N] ") != "y":
                print("stopped")
                return
            robot.move(target, speed=a.speed)
        print("done, back at start")
    except RobotError as e:
        print(f"robot refused: {e}")
    finally:
        robot.close()


if __name__ == "__main__":
    main()
