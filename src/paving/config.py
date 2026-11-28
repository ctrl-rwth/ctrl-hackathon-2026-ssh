"""Local controller login and paving data paths."""
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("PAVING_DATA_DIR", REPO / "data"))
RUNS = Path(os.environ.get("PAVING_RUN_DIR", DATA / "runs"))
POSITIONS = Path(os.environ.get("PAVING_POSITIONS", DATA / "site" / "positions.json"))
PLAN = Path(os.environ.get("PAVING_PLAN", DATA / "site" / "paving_plan.json"))
BED = Path(os.environ.get("PAVING_BED_CONFIG", DATA / "site" / "bed_in_base.json"))
DEFAULT_ENV_FILE = REPO / "scripts" / ".env"
if not DEFAULT_ENV_FILE.is_file() and (REPO / ".env").is_file():
    DEFAULT_ENV_FILE = REPO / ".env"
ENV_FILE = Path(os.environ.get("ROBOT_ENV_FILE", DEFAULT_ENV_FILE))


def load_env(path: Path = ENV_FILE) -> dict:
    """Reads KEY=value lines; values may be quoted. Real environment variables win over the file."""
    values = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            values[key.strip()] = value
    values.update({k: v for k, v in os.environ.items() if k.startswith("ROBOT_") or k == "VACUUM_SIGNAL"})
    return values
