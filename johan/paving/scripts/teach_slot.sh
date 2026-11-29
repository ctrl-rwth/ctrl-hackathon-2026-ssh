#!/bin/bash
# Stone seated by hand in its slot, controller still in MANUAL: save that pose as the slot. Usage: teach_slot.sh plan_137
cd ~/ctrl-team-ssh && export ROBOT_ENV_FILE=$HOME/paving/.env
PYTHONPATH=src $HOME/paving/.venv/bin/python -s -m paving.place_teach teach $1 2>&1 | grep -v Warn
