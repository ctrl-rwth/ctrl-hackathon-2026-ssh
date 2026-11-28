from __future__ import annotations

from .base import Pose, Robot, RobotError, RobotState
from .fake import FakeRobot


def connect(fake: bool = False, sim: bool | None = None):
    """The real GoFa (login from .env), the simulated GoFa (sim=True or ROBOT_SIM=1), or the old fake robot."""
    import os
    if fake:
        return FakeRobot()
    from ..config import load_env
    env = load_env()
    if sim or (sim is None and (os.environ.get("ROBOT_SIM") or env.get("ROBOT_SIM")) in ("1", "true", "yes")):
        from .sim import SimRobot
        return SimRobot(time_scale=float(os.environ.get("ROBOT_SIM_SPEED", "1.0")))
    from .rws import ABBRobot
    missing = [k for k in ("ROBOT_HOST", "ROBOT_USER", "ROBOT_PASSWORD") if not env.get(k)]
    if missing:
        raise SystemExit(f"missing in .env: {', '.join(missing)} (run ./set_login.sh)")
    return ABBRobot(env["ROBOT_HOST"], env["ROBOT_USER"], env["ROBOT_PASSWORD"],
                    source_ip=env.get("ROBOT_SOURCE_IP") or None)
