"""Puts our program on the shared GoFa, or takes it off again, without RobotStudio.

    python3 -s scripts/robot_setup.py install   stop the program, load rapid/PavingServer.mod, PP to PavingMain
    python3 -s scripts/robot_setup.py start     PP to PavingMain, then start (motors on, AUTO mode)
    python3 -s scripts/robot_setup.py leave     stop, unload our module, PP back to main: the robot as we found it

Needs AUTO mode (in manual mode the FlexPendant holds the edit rights). Nothing here moves the robot.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from paving.robot import RobotError, connect  # noqa: E402

MODULE_FILE = ROOT / "rapid" / "PavingServer.mod"


def step(text, fn, *args):
    print(f"- {text} ...", end=" ", flush=True)
    try:
        fn(*args)
        print("ok")
        return True
    except RobotError as e:
        print(f"FAILED: {e}")
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["install", "start", "leave"])
    a = ap.parse_args()
    robot = connect()
    try:
        st = robot.state()
        print(f"robot: {st.ctrl_state}, mode {st.op_mode}, RAPID {'running' if st.rapid_running else 'stopped'}")
        if a.action == "install":
            if st.rapid_running:
                step("stop program", robot.stop_program)
            step("load PavingServer.mod", robot.install_module, str(MODULE_FILE)) \
                and step("program pointer to PavingMain", robot.pp_to_routine)
        elif a.action == "start":
            # PP reset first: after a stop or collision, a plain start would resume the interrupted move
            step("program pointer to PavingMain", robot.pp_to_routine) and step("start program", robot.start_program)
        else:
            if st.rapid_running:
                step("stop program", robot.stop_program)
            if robot.module_loaded():
                step("unload PavingServer", robot.uninstall_module)
            step("program pointer back to main", robot.pp_to_main)
        print(f"PavingServer loaded: {'yes' if robot.module_loaded() else 'no'}")
    finally:
        robot.close()


if __name__ == "__main__":
    main()
