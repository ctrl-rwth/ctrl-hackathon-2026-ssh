"""A stand-in for the robot controller's EGM side, for testing without the robot.

Sends EgmRobot packets at 250 Hz to the PC's EGM port and follows the joint references it gets back,
limited to a maximum joint speed like the real controller (\\MaxSpeedDeviation).

    python3 -s scripts/egm_sim.py                    talks to 127.0.0.1:6510
    python3 -s scripts/egm_sim.py --seconds 10
"""
import argparse
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from paving.robot.egm import decode_sensor, encode_robot  # noqa: E402

START = [5.3, -18.1, 52.5, -0.6, 59.1, -80.6]  # the robot's "first_position"


def run(host: str = "127.0.0.1", port: int = 6510, seconds: float = 0.0, max_speed: float = 20.0,
        start: list = START, on_tick=None):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setblocking(False)
    joints, ref = list(start), list(start)
    period, seq, t0 = 0.004, 0, time.monotonic()
    while not seconds or time.monotonic() - t0 < seconds:
        tick = time.monotonic()
        try:
            while True:  # newest reference wins
                data, _ = sock.recvfrom(2048)
                got = decode_sensor(data)[1]
                if len(got) == 6:
                    ref = got
        except BlockingIOError:
            pass
        step = max_speed * period
        joints = [j + max(-step, min(step, r - j)) for j, r in zip(joints, ref)]
        seq += 1
        sock.sendto(encode_robot(seq, joints), (host, port))
        if on_tick:
            on_tick(joints)
        time.sleep(max(0.0, period - (time.monotonic() - tick)))
    return joints


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=6510)
    ap.add_argument("--seconds", type=float, default=0.0, help="0 = until Ctrl-C")
    a = ap.parse_args()
    try:
        print("final joints:", [round(j, 2) for j in run(a.host, a.port, a.seconds)])
    except KeyboardInterrupt:
        pass
