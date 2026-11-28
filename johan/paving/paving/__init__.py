"""Retain local paths for Johan's experiments and checkout entry points."""
import os
from pathlib import Path

project = Path(__file__).resolve().parents[1]
repo = project.parents[1]
__path__.append(str(repo / "src/paving"))

legacy_login = project / ".env"
if not (repo / "scripts/.env").is_file() and legacy_login.is_file():
    os.environ.setdefault("ROBOT_ENV_FILE", str(legacy_login))
os.environ.setdefault("PAVING_DATA_DIR", str(project / "data"))
os.environ.setdefault("PAVING_RUN_DIR", str(project / "data"))
os.environ.setdefault("PAVING_POSITIONS", str(project / "positions.json"))
os.environ.setdefault("PAVING_PLAN", str(repo / "vlad/paving_plan.json"))
os.environ.setdefault("PAVING_BED_CONFIG", str(project / "calibration/bed_in_base.json"))
os.environ.setdefault("PAVING_SIM_STATE", str(Path.home() / ".paving_sim.json"))
