"""Vacuum gripper test. The arm does not move; only the vacuum valve is switched.

    python3 -s scripts/vacuum_test.py signals             list the digital outputs (add --all for every signal). Read only.
    python3 -s scripts/vacuum_test.py use <SIGNAL>        tell PavingServer which output drives the valve
                                                          (stops the program, PP to PavingMain, asks before starting it again)
    python3 -s scripts/vacuum_test.py pulse               vacuum on, wait, vacuum off. Asks first.
    python3 -s scripts/vacuum_test.py pulse --seconds 5 --input <DI>   also show a vacuum-OK input while it is on
    python3 -s scripts/vacuum_test.py pulse --fake        same against the fake robot
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from paving.robot import RobotError, connect  # noqa: E402


def ask(question: str) -> bool:
    return input(f"{question} [y/N] ").strip().lower() in ("y", "yes", "j", "ja")


def list_signals(robot, show_all: bool) -> None:
    signals = robot.io_signals()
    shown = [s for s in signals if show_all or s["type"] == "DO"]
    print(f"{len(shown)} of {len(signals)} signals{'' if show_all else ' (digital outputs only, --all for every signal)'}:")
    for s in sorted(shown, key=lambda s: s["title"] or s["name"]):
        print(f"  {s['type']:<3} {s['value']:>3}  {s['name']:<32} {s['title']}")


def use_signal(robot, name: str) -> None:
    known = {s["name"]: s for s in robot.io_signals()}
    if name not in known:
        raise SystemExit(f"no signal called {name}; see: vacuum_test.py signals")
    if known[name]["type"] != "DO":
        raise SystemExit(f"{name} is a {known[name]['type']}, the valve needs a digital output (DO)")
    robot.set_vacuum_signal(name)
    print(f"vacuum_signal = {name}; program stopped, program pointer at PavingMain")
    if ask("Start the program again? (motors on, AUTO; starting does not move the arm)"):
        robot.start_program()
        time.sleep(1.0)
        print(f"PavingServer: {robot.read('status_msg')}")
    else:
        print("Not started. Start it later with: python3 -s scripts/robot_setup.py start")


def pulse(robot, seconds: float, input_name: str | None, fake: bool) -> None:
    st = robot.state()
    print(f"robot: {st.ctrl_state}, mode {st.op_mode}, RAPID {'running' if st.rapid_running else 'stopped'}")
    if not fake:
        print(f"vacuum_signal on the robot: {robot.read('vacuum_signal')}")
    if not ask(f"Switch the vacuum ON for {seconds:g} s? (air on, hands away from the cups)"):
        return
    robot.vacuum(True)
    t_end = time.monotonic() + seconds
    try:
        while time.monotonic() < t_end:
            extra = f"   {input_name} = {robot.io_value(input_name)}" if input_name and not fake else ""
            print(f"  vacuum ON, {t_end - time.monotonic():4.1f} s left{extra}")
            time.sleep(0.5)
    finally:
        robot.vacuum(False)
        print("vacuum OFF")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["signals", "use", "pulse"])
    ap.add_argument("signal", nargs="?", help="for 'use': the digital output that drives the valve")
    ap.add_argument("--all", action="store_true", help="for 'signals': show inputs and every other type too")
    ap.add_argument("--seconds", type=float, default=3.0)
    ap.add_argument("--input", help="for 'pulse': a vacuum-OK input to show while the vacuum is on")
    ap.add_argument("--fake", action="store_true")
    a = ap.parse_args()
    if a.fake and a.action != "pulse":
        raise SystemExit("--fake only works with pulse")
    robot = connect(fake=a.fake)
    try:
        if a.action == "signals":
            list_signals(robot, a.all)
        elif a.action == "use":
            if not a.signal:
                raise SystemExit("usage: vacuum_test.py use <SIGNAL>")
            use_signal(robot, a.signal)
        else:
            pulse(robot, a.seconds, a.input, a.fake)
    except RobotError as e:
        raise SystemExit(f"robot: {e}")
    finally:
        robot.close()


if __name__ == "__main__":
    main()
