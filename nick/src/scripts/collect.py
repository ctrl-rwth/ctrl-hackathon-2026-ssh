"""Collect manual grab data on the stone stack (see src/paving/collect.py). Run it on the robot laptop:

    python3 scripts/collect.py            interactive; type `help`
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paving.collect import main

if __name__ == "__main__":
    raise SystemExit(main())
