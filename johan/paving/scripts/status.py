"""Shows the robot's state and tool position. Only reads; sends no command.

    python3 -s scripts/status.py          the real GoFa (login from .env)
    python3 -s scripts/status.py --fake   the fake robot
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from paving.robot import RobotError, connect  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fake", action="store_true")
    a = ap.parse_args()
    robot = connect(fake=a.fake)
    try:
        st = robot.state()
        p = robot.pose()
        print(f"controller : {st.ctrl_state}")
        print(f"mode       : {st.op_mode}")
        print(f"RAPID      : {'running' if st.rapid_running else 'stopped'}")
        print(f"tool point : x={p.x:.1f}  y={p.y:.1f}  z={p.z:.1f} mm")
        print(f"orientation: q=({', '.join(f'{v:.3f}' for v in p.q)})  conf={p.conf}")
        print(f"ready to move: {'yes' if st.ready_to_move else 'no'}")
        if not a.fake:
            try:
                print(f"PavingServer loaded: yes (status {robot.read('status')}, {robot.read('status_msg')})")
            except RobotError:
                print("PavingServer loaded: no")
    finally:
        robot.close()


if __name__ == "__main__":
    main()
