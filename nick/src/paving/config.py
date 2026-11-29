"""Local controller login and paving data paths."""
import os
from pathlib import Path

EXPERIMENT = Path(__file__).resolve().parents[1]
CONFIG_DIR = EXPERIMENT / "paving" / "run2_config"
SHARED_DATA = EXPERIMENT.parents[1] / "data"
DATA = Path(os.environ.get("NICK_RUN2_DATA_DIR", SHARED_DATA / "nick-run2")).resolve()
RUNS = DATA / "runs"
POSITIONS = CONFIG_DIR / "positions.json"
PLAN = CONFIG_DIR / "paving_plan.json"
BED = CONFIG_DIR / "bed_in_base.json"
SAM_WEIGHTS = Path(os.environ.get("NICK_RUN2_SAM_WEIGHTS", SHARED_DATA / "vlad-blocks-dataset/weights/sam2.1_b.pt")).resolve()
ENV_FILE = Path(os.environ.get("ROBOT_ENV_FILE", EXPERIMENT / "scripts" / ".env"))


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
