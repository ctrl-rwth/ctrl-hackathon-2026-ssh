Nick's Run2 experiment
======================

This is a separately editable copy of Run2 from team commit a76de5d. Start it
with nick/src/scripts/paving.py. Its package, robot interfaces, RAPID module,
plan, settings, and calibration are here. New runs, captures, and simulator
state go under data/nick-run2 in the checkout. Saved camera frames and
installed model weights can be reused across experiments.

Run a saved pile through the picker
-----------------------------------

From the checkout root on the shared Mac:

  shots=data/runs/live-20261129/live-hh8spw6i
  HF_HUB_OFFLINE=1 HF_HUB_CACHE=/Users/vlad/.cache/huggingface/hub \
    vlad/.venv/bin/python nick/src/scripts/paving.py run2 \
    --pile-model depth-first --marker-xy 0 0 --joint-mm 3 \
    --view pile="$shots/00_pile.npz" --view close="$shots/01_close.npz"

These real images exercise detection and grip checks. They contain pile views
only. Expect a report with the candidate and rejection reason, and exit code 2
for insufficient evidence to place. Check the printed run directory. Each
report names its inputs and includes an inputs/ copy. Run plan2 for planning
from recordings and run2 --help for the live preview and execution options.

Other entry points (using the same Python environments as the team project):

  johan/paving/.venv/bin/python nick/src/scripts/paving.py positions list
  johan/paving/.venv/bin/python nick/src/scripts/paving.py sim-demo
  johan/paving/.venv/bin/python nick/src/scripts/handeye.py --help

scripts/handeye.py solves into this experiment's handeye.json. The setup,
capture, and live calibration commands require the appropriate camera and
controller environment. Use ROBOT_ENV_FILE for an existing authorized login.
NICK_RUN2_DATA_DIR selects a different folder for experimental outputs.
NICK_RUN2_SAM_WEIGHTS selects an existing SAM 2 checkpoint. The Mac worker
uses this same experiment's Python package when PAVING_MAC_PYTHON is set.

Where to edit
-------------

paving/run2.py runs discovery and inspection. paving/plan2.py converts the
measured pile and bed into motions. paving/pile_depth_first.py detects stones;
paving/pile_model.py and paving/stack.py check the cups and camera clearance.
paving/placement_verify.py evaluates the stone after placement. paving/run.py
handles the pick, lift, carry, and release.

paving/run2_config/stack.json contains these settings, in millimetres unless
otherwise indicated. Initial values match the versioned team Run2 profile.

  out_mm = 30            Sideways distance from the arm's end plate (flange)
                         centre to the cup centreline, across the stone.
  along_mm = 0           Offset along the stone's length. Both offsets rotate
                         with the wrist. Zero means centred in that direction.
  cup_diameter_mm = 55   Width of each round suction cup.
  cup_spacing_mm = 135   Distance between cup centres. The two cups together
                         need at least 190 mm of stone length.
  camera_room_mm = 30    The measured surface under the camera must be at least
                         this far below the stone top at pickup.
  grip_z_offset_mm = 45  Pressed flange height above the stone top. A close
                         scan measuring a top at -160 mm gives a flange target
                         of -115 mm. Source and destination share this offset.
                         Run2 reports gaps between distinct visible stone tops
                         in the close model view. One level gives no gap.
                         A gap can span hidden layers. Picks use the measured
                         top directly, even if spacing varies.
  ref_pose = row_pick    Saved pose that supplies the starting grip orientation.
  scan_pose = grab_start Saved overview pose for the stack helper. Automatic
                         Run2 uses its own --pile-view (default stack_view_high).
  close_tool_z_above_top = 554
                         In depth-first Run2, the camera is aimed straight down
                         from this far above the candidate for a closer look.
  camera_ip = 192.168.0.69
                         Network address of the camera processing box.
  port_2d = port4        Socket for the wrist colour image.
  port_3d = port3        Socket for the wrist depth image.

The neighboring files in paving/run2_config/ have separate roles:
  positions.json        Named robot poses, including row_pick and stack_view_high.
  handeye.json          Position and orientation of the wrist camera relative
                        to the flange, plus its lens calibration.
  wrist_rgb.json        Factory camera geometry used to align depth with colour.
  paving_plan.json      Planned stone locations, orientations, and laying order.
  charuco_boards.json   Printed board dimensions for the calibration script.

Changing a file in nick/src changes Nick's copy. The team and robot-laptop
entry points continue to use their own source and settings.
