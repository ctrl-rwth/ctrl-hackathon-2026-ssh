#!/bin/bash
# One paving row from the 29 Nov sequence: corner slots first (run5 diagonal), then the straight-down ones.
# A failed set-down is taught by hand and saved. Usage: row.sh ROW [START] ["X Y" close-look aim]
cd ~/ctrl-team-ssh && export ROBOT_ENV_FILE=$HOME/paving/.env HF_HUB_DISABLE_PROGRESS_BARS=1
case $1 in
  1) L=plan_145,plan_147,plan_144,plan_146,plan_148; S="145:1,-1;147:1,-1";;   # 137 already laid, 143 placed 09:40
  2) L=plan_156,plan_158,plan_160,plan_161,plan_155,plan_157,plan_159; S="156:1,-1;158:1,-1;160:1,-1;161:1,-1";;
  3) L=plan_169,plan_171,plan_168,plan_170,plan_172; S="169:1,-1;171:1,-1";;
  4) L=plan_180,plan_182,plan_179,plan_181; S="180:1,-1;182:1,-1;179:-1,-1";;
  *) echo "row 1-4"; exit 1;;
esac
n=$(echo $L | tr "," "\n" | wc -l); start=${2:-0}
$HOME/paving/.venv/bin/python -s scripts/paving.py setup start 2>&1 | tail -1
$HOME/paving-ml/bin/python -s -u scripts/paving.py row row_pick plan_x -n $n --start $start --place-list $L \
  --placer mixed --open-sides "$S" --pick-from-camera --picker depth-first --real --confirm none --held-check ask \
  ${3:+--look-at $3}
