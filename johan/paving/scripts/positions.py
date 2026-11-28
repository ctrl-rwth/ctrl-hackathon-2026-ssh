"""Remember robot positions by name, and go back to them.

    python3 -s scripts/positions.py save <name> ["note"]   store where the tool is now (read-only on the robot)
    python3 -s scripts/positions.py list                    show stored positions
    python3 -s scripts/positions.py goto <name>             move there (asks first; straight line from where it is)

Positions are kept in positions.json (tool0, wobj0, base frame, mm).
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from paving.robot import Pose, RobotError, connect  # noqa: E402

STORE = ROOT / "positions.json"


def load() -> dict:
    return json.loads(STORE.read_text()) if STORE.exists() else {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["save", "list", "goto"])
    ap.add_argument("name", nargs="?")
    ap.add_argument("note", nargs="?", default="")
    ap.add_argument("--speed", type=float, default=50.0)
    a = ap.parse_args()
    store = load()

    if a.action == "list":
        for name, p in store.items():
            print(f"{name:20s} x={p['x']:.1f} y={p['y']:.1f} z={p['z']:.1f}  {p.get('saved', '')}  {p.get('note', '')}")
        return
    if not a.name:
        sys.exit("give a name")

    robot = connect()
    try:
        if a.action == "save":
            p = robot.pose()
            joints = robot.rws.first_state(robot.rws.get("/rw/motionsystem/mechunits/ROB_1/jointtarget"))
            store[a.name] = {"x": p.x, "y": p.y, "z": p.z, "q": list(p.q), "conf": list(p.conf),
                             "joints": [float(joints[f"rax_{i}"]) for i in range(1, 7)],
                             "saved": time.strftime("%Y-%m-%d %H:%M"), "note": a.note}
            STORE.write_text(json.dumps(store, indent=2))
            print(f"saved {a.name}: x={p.x:.1f} y={p.y:.1f} z={p.z:.1f}")
        else:
            s = store[a.name]
            target = Pose(s["x"], s["y"], s["z"], tuple(s["q"]), tuple(s["conf"]))
            here = robot.pose()
            if input(f"move from ({here.x:.0f}, {here.y:.0f}, {here.z:.0f}) to {a.name} "
                     f"({target.x:.0f}, {target.y:.0f}, {target.z:.0f}) at {a.speed:g} mm/s? [y/N] ") != "y":
                print("stopped")
                return
            robot.move(target, speed=a.speed)
            print("arrived")
    except RobotError as e:
        print(f"robot refused: {e}")
    finally:
        robot.close()


if __name__ == "__main__":
    main()
