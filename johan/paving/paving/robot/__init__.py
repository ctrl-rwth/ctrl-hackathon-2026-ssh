from .base import Pose, Robot, RobotError, RobotState
from .fake import FakeRobot


def connect(fake: bool = False):
    """The real GoFa (login from .env) or the fake robot."""
    if fake:
        return FakeRobot()
    from ..config import load_env
    from .rws import ABBRobot
    env = load_env()
    missing = [k for k in ("ROBOT_HOST", "ROBOT_USER", "ROBOT_PASSWORD") if not env.get(k)]
    if missing:
        raise SystemExit(f"missing in .env: {', '.join(missing)} (run ./set_login.sh)")
    return ABBRobot(env["ROBOT_HOST"], env["ROBOT_USER"], env["ROBOT_PASSWORD"],
                    source_ip=env.get("ROBOT_SOURCE_IP") or None)
