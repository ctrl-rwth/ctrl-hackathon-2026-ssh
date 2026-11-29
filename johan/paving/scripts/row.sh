#!/bin/bash
# One paving row from the 29 Nov sequence: corner slots first (run5 diagonal), then the straight-down ones.
# A failed set-down is taught by hand and saved. Usage: row.sh ROW|demo [START] ["X Y" close-look aim]
# Waits first until both camera heads deliver frames (the box dropped out twice on 29 Nov).
cd ~/ctrl-team-ssh && export ROBOT_ENV_FILE=$HOME/paving/.env HF_HUB_DISABLE_PROGRESS_BARS=1
case $1 in
  1) L=plan_145,plan_147,plan_144,plan_146,plan_148; S="145:1,-1;147:1,-1";;   # 137 already laid, 143 placed 09:40
  2) L=plan_156,plan_158,plan_160,plan_161,plan_155,plan_157,plan_159; S="156:1,-1;158:1,-1;160:1,-1;161:1,-1";;
  3) L=plan_169,plan_171,plan_168,plan_170,plan_172; S="169:1,-1;171:1,-1";;
  4) L=plan_180,plan_182,plan_179,plan_181; S="180:1,-1;182:1,-1;179:-1,-1";;
  # demo (Johan 29 Nov 11:10), from a cleared bed: eleven upright stones with Dongyoon's slide first (the type that went
  # in perfectly at 145 and 147), then thirteen lying ones row by row. Sides from the laid neighbours at each stone's
  # turn; they reproduce Dongyoon's tested 147 (1,-1) and 158 (1,0). Lying slots closed in between two upright stones
  # go straight down (by hand if one does not seat). All lying ones go straight down: the spacer ribs on the stone
  # sides stop a stone from sliding along laid neighbours (Johan), so 179, 181, 183, 190, 192 do not slide either.
  demo) L=plan_143,plan_145,plan_147,plan_156,plan_158,plan_160,plan_171,plan_169,plan_178,plan_182,plan_180
        L=$L,plan_144,plan_146,plan_148,plan_157,plan_159,plan_168,plan_170,plan_172,plan_179,plan_181,plan_183,plan_190,plan_192
        S="143:1,-1;145:1,-1;147:1,-1;156:1,0;158:1,0;160:1,0;171:1,0;169:1,0;178:1,0;182:1,0;180:1,0";;
  *) echo "row 1-4 or demo"; exit 1;;
esac
n=$(echo $L | tr "," "\n" | wc -l); start=${2:-0}
bash "$(dirname "$0")/cam_wait.sh" || exit 1
$HOME/paving/.venv/bin/python -s scripts/paving.py setup start 2>&1 | tail -1
$HOME/paving-ml/bin/python -s -u scripts/paving.py row row_pick plan_x -n $n --start $start --place-list $L \
  --placer mixed --open-sides "$S" --pick-from-camera --picker depth-first --real --confirm none --held-check ask \
  ${3:+--look-at $3}
