"""Keep the experimental EGM module and use the shared GoFa implementation."""
from pathlib import Path

__path__.append(str(Path(__file__).resolve().parents[4] / "src/paving/robot"))

from .base import Pose, Robot, RobotError, RobotState
from .connection import connect
from .fake import FakeRobot
