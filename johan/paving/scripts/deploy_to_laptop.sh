#!/bin/bash
# Run on the shared Mac, from the repository root: copy the code and run scripts of the demo to the robot laptop
# (it has no git checkout) and check every copy. Moves nothing on the robot.
set -u
cd "$(dirname "$0")/../../.." || exit 1
ssh -o ConnectTimeout=8 kim-laptop "wsl -e true" || { echo "robot laptop not reachable"; exit 1; }
bad=0
copy() {   # copy LOCAL REMOTE
  cat "$1" | ssh kim-laptop "wsl -e tee $2" > /dev/null
  here=$(md5 -q "$1"); there=$(ssh kim-laptop "wsl -e md5sum $2" | cut -d' ' -f1)
  if [ "$here" = "$there" ]; then echo "  ok   $2"; else echo "  FAIL $2"; bad=1; fi
}
for f in src/paving/place_teach.py src/paving/run.py src/paving/pick3.py src/paving/stack.py src/paving/learn_grip.py \
         src/paving/run5_demo.py src/paving/learn_place.py; do
  copy "$f" "/home/johankim/ctrl-team-ssh/$f"
done
for f in row.sh cam_wait.sh preflight.sh teach_slot.sh; do
  copy "johan/paving/scripts/$f" "/home/johankim/paving/$f"
  ssh kim-laptop "wsl -e chmod +x /home/johankim/paving/$f"
done
[ $bad = 0 ] && echo "all copied. Next: ssh -t kim-laptop wsl -e /home/johankim/paving/preflight.sh" || echo "SOME COPIES FAILED: run this again"
exit $bad
