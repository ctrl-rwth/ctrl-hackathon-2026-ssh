# Paving the Way – robot software

CTRL Construction Robotics Hackathon 2026, challenge "Paving the Way" (Schlun Bau).
ABB GoFa CRB 15000-10/1.52 (OmniCore C30, RobotWare 7.21) on a Clearpath Husky, wrist camera (ifm O3R),
overview camera (RealSense D435i), vacuum gripper. The robot lays paving stones from a digital plan.

Hand-in: Sunday 29 Nov 2026, 12:00. Repo, this README, and a demo video (max 2 min) on the real hardware.

The [shared program](../../src/README.md) now lives in `src/`. The commands below remain available as
compatibility entry points in the full checkout. Use the [root README](../../README.md) for the current workflow.

## Earlier hardware trials (28 Nov 2026)

| Part | State | Detail |
|---|---|---|
| Control chain laptop → controller → arm | **Works** | 20, 100 and 200 mm moves accurate to about 0.2 mm. The RAPID module checks the workspace box on the robot. |
| Vacuum gripper | **Works** | Output is inverted (see Safety). `ABBRobot.vacuum(True)` sends the right value. |
| Picking a stone from the stack | **Works** | Recipe in `calibration/grasp.json`. Worked on two blocks, held on a lift to 27 cm. |
| Carrying | **Works** | By turning joint 1 only (`turn_joint1`). |
| Laying a row from taught positions (`scripts/lay_row.py`) | **New, not run on the robot yet** | Written 28 Nov after the last robot slot. Runs on the fake and the simulated robot. |
| Laying from Vlad's plan (`scripts/lay_plan.py`) | **New, not run on the robot yet** | Turns plan stones into robot targets after a two-pose calibration of the bed. Runs on the fake robot with the real plan file. |
| Placing with a few-mm joint | **Not solved** | Slide-in jammed. L-corner loop: one real placement, 19 mm end joint (target 5). Straight down with depth check is built, not tested on the robot. |
| New `PavingServer.mod` (handshake fix, faster joint-1 turns) | **Not on the robot yet** | Tested offline only (`tests/test_handshake.py`). Load it in the next slot. |
| Hand-eye calibration of the wrist camera | **Blocked** | The camera head turns with joint 6 (0.43° per degree). Fix the mount and cable first. Do not use a `calibration/handeye.json`. |
| Bed measuring from RealSense photos | **Layout only** | Good to centimetres (robot base ±8 cm). Not for placing, not for dimensions. |
| ROS 2 bridge | **Dry run only** | Publishes state of the real robot. Motion through ROS was never run on the real robot. |
| EGM joint streaming | **Simulator only** | Never run on the controller. Needs a controller setting and a restart. |
| Digital twin | **Works, simple** | Simulated GoFa with the real kinematics, ground and three stack blocks. |
| Husky | Not driven | Saved positions stay valid while it stands still. |

The plan for the demo: a straight row from taught positions, no camera in the loop. Vision stays a quality record.

## How it fits together

```
camera → vision → plan / state machine → paving.robot (RWS 2.0) → controller runs rapid/PavingServer.mod
```

The PC never moves the arm directly. It writes a target into RAPID variables over Robot Web Services;
`PavingServer.mod` checks the target against workspace limits, uses the requested TCP speed, and reports back.

| Limit | Value | Where |
|---|---|---|
| TCP travel speed | Set by each move request, with a 1 mm/s minimum | Python caller and `PavingServer.mod` |
| TCP orientation speed | 30 °/s for Cartesian targets, 60 °/s for joint targets | `PavingServer.mod` |
| Workspace box | file defaults x −1500..−300, y −800..800, z 50..900 mm | `PavingServer.mod`; change with `ABBRobot.set_limits` |

`connect()` in `paving/robot/` returns one of three robots with the same interface: the real GoFa (`rws.py`),
the simulated GoFa (`sim.py`, `ROBOT_SIM=1`), or a simple fake (`fake.py`, `--fake`).

## Safety rules

1. **Johan starts every real move.** Nobody else runs a moving script on the GoFa. Several scripts move without asking (table below).
2. **PP to PavingMain before Play.** After any jogging or stop, set the program pointer to `PavingMain` first.
   Otherwise the robot "regains" toward an old position. `robot_setup.py start` does this.
3. **Set the limits again after every module reload.** A reload resets the workspace box to the file defaults.
   With the defaults the stack pick (z below 50) is refused.
4. **Never switch suction off in the air.** Release only with `pick_tools.set_down`: last 30 mm at 5 mm/s,
   stop at the seated height, then suction off.
5. **The vacuum output is inverted.** `ABB_Scalable_IO_0_DO1` = 0 is suction ON, 1 is suction OFF.
   Use `ABBRobot.vacuum(True/False)`; do not set the output by hand.
6. Close FlexPendant apps such as Jog. They hold the edit rights, also in AUTO.
7. The robot only moves when the program runs, the motors are on, and `ready to move` in `status.py` says yes.

## Setup (laptop, WSL Ubuntu 22.04)

1. Cable from the laptop to the controller's **MGMT** port. The controller answers at `192.168.125.1`.
2. Use the authorized controller login in the repo’s ignored `scripts/.env`. The `./set_login.sh` helper prompts for it.
3. Run Python with `python3 -s` so the apt packages (NumPy 1.x, OpenCV) are used, not `~/.local`.
4. Camera scripts need the project's `.venv` (ifm3dpy, pyrealsense2, OpenCV): `.venv/bin/python scripts/...`.

All commands below run from this folder.

## Scripts

"Robot" column: **no** = never talks to the robot · **reads** = reads only · **vacuum** = switches the valve ·
**moves** = moves the arm · "asks" = asks before each move.

### Robot state and setup

| Command | What it does | Robot |
|---|---|---|
| `python3 -s scripts/status.py` | Robot state, tool position, `ready to move`, module loaded. `--fake` for the fake robot. | reads |
| `python3 -s scripts/robot_setup.py install\|start\|leave` | Put our module on the shared robot or take it off. See "Sharing the robot". | changes the program, no motion |
| `python3 -s scripts/positions.py list` | Show positions stored in `positions.json`. | no |
| `python3 -s scripts/positions.py save <name> ["note"]` | Store where the tool is now. | reads |
| `python3 -s scripts/positions.py goto <name> [--speed 30]` | Straight line to a stored position. | moves, asks |
| `python3 -s scripts/demo_square.py [--real] [--size 50] [--speed 30]` | Small square above the current position and back. Fake robot unless `--real`. | moves with `--real`, asks |
| `python3 -s scripts/vacuum_test.py pulse [--seconds 3] [--fake]` | Vacuum on, wait, off. The arm does not move. Run with nothing on the cups. | vacuum, asks |

`vacuum_test.py signals` and `use <SIGNAL>` do not work in this checkout (see Known issues).

### Laying a row

| Command | What it does | Robot |
|---|---|---|
| `python3 -s scripts/lay_row.py <pick> <place> -n 3 --place-dir-xy 0 1 --pick-dir-xy 0 -1 --dry-run` | Prints the plan and checks it against the workspace box last used on the robot. | no |
| `python3 -s scripts/lay_row.py <pick> <place> -n 3 --place-dir <name> --pick-dir-xy 0 -1` | Same row on the fake robot (`--sim`: simulated GoFa). | no |
| `python3 -s scripts/lay_plan.py calibrate <pose_a> <order_a> <pose_b> <order_b>` | Writes `calibration/bed_in_base.json` from two taught poses seated on known plan stones. | no |
| `python3 -s scripts/lay_plan.py list --orders 1-20` | Plan stones and their robot targets. | no |
| `python3 -s scripts/lay_plan.py lay <pick> --orders 13-15 --pick-dir-xy 0 -1` | Lays those plan stones on the fake robot (`--sim`, `--dry-run`; `--real` asks before every stone). | only with `--real` |
| `... --real` | Same row on the GoFa. Prints the plan, then needs a "y" before every stone. | moves, vacuum, asks per stone |

`lay_row.py` lays a straight row from two taught positions in `positions.json` (save them with `positions.py save`):
`<pick>` = tool pose pressed on the first stack stone, `<place>` = tool pose with the stone seated at the first row spot.
Stone i is picked 198 mm further along the stack and set down 200 mm further along the row. No camera.
After every lift there is a held check; with `--real` the operator answers it ("is the stone held? [y/N]").
Not held: the gripper goes back down, suction off there, stop. Suction is never switched off in the air; if something
fails while a stone is held, the script stops and leaves suction on. Log of every run in `data/lay_row/`.
Other options (`--per-layer`, `--start`, `--pick-z-offset`, `--carry-z`, ...): `python3 -s scripts/lay_row.py -h`.

### Picking and placing (building blocks and experiments)

| File | What it does | Robot |
|---|---|---|
| `scripts/pick_tools.py` | Library, no command line. `attempt` (logged pick with photo check), `lift_and_return`, `set_down` (gentle release), `place_slide` (verdict: not good), `place_checked` (set down + depth check, not tested on the robot). | moves, vacuum, wrist camera |
| `scripts/place_tools.py` | Library. Finds the placing pose in an L-corner with the wrist depth head (look, move, look). | moves, wrist camera |
| `scripts/learn_place.py` | Library. Learning loop for placing in an L-corner: look, place, measure, correct, re-grip. Has a held check after every grip. End joint not yet near 5 mm. | moves, vacuum, wrist camera |
| `python scripts/nudge.py --mm 8 [--across 2] [--lift 3]` | Grip the last placed block, lift a few mm, slide it, set it down, take a photo. | moves, vacuum, **does not ask** |
| `python scripts/servo_gap.py [target_mm]` | Grip the placed block, measure the end joint in the wrist image, slide until it fits (default 4 mm). | moves, vacuum, **does not ask** |
| `scripts/find_block.py` | Library. Finds separate blocks in a wrist depth image, returns the one nearest the gripper. | no |
| `python3 scripts/neighbour_ref.py <folder>` | Measures joints in a saved image pair, using the tops of neighbour blocks as reference. Reads a few mm high. | no |
| `python3 scripts/overview_check.py snap before\|after`, `diff` | Compares the RealSense overview before and after a pick or placement. | no |

`nudge.py`, `servo_gap.py` and `learn_place.py` need the data of a learn session in `data/place/learn/` (not committed).

### Calibration

| Command | What it does | Robot |
|---|---|---|
| `python3 scripts/make_charuco.py` | Draws the ChArUco boards (A4, A3) and their spec into `calibration/`. | no |
| `python scripts/handeye.py check` | One wrist image, reports whether the board is found. | reads |
| `python scripts/handeye.py collect [--poses 24] [--speed 30] [--level]` | Moves to about 24 poses, saves image and tool pose each. Starts `PavingMain` itself. | moves, **does not ask** |
| `python scripts/handeye.py solve [--run <name>] [--max-px 2.0]` | Lens model and camera-to-tool0 from the images. Result not usable until the mount is fixed. | no |

### Cameras

| Command | What it does | Robot |
|---|---|---|
| `python scripts/o3r_grab.py [--ip ...] [--out data/o3r]` | One colour and one depth frame from each ifm O3R head. | no |
| `python scripts/rs_grab.py [--out data/realsense] [--fps 15]` | One RealSense frame pair, in WSL (camera attached with `usbipd`). | no |
| `sudo .venv-rs/bin/python scripts/rs_grab_mac.py [--loop 2]` | RealSense on the Mac as overview camera, one shot or a loop. | no |
| `python -s scripts/rs_live.py [--port 8765] [--fps 6]` | Live RealSense view in the browser with a button that saves a shot. | no |

### Bed measuring (from RealSense shots)

| Command | What it does | Robot |
|---|---|---|
| `.venv/bin/python scripts/bed_topview.py <shot> [--mm-per-px 4] [--out ...]` | Straight-down view of the bed in mm, from one shot (ground plane fit). | no |
| `.venv/bin/python scripts/bed_corners.py <shot> <sides.json> [--out ...]` | Bed corners from the purple border. Result moved between 2190 and 2890 mm for a 2435 mm bed: layout only. | no |

### Digital twin and simulation

| Command | What it does | Robot |
|---|---|---|
| `ROBOT_SIM=1 python3 -s scripts/sim_demo.py` | Pick, carry, place on the simulated GoFa. Checks the workspace, joint limits and wrist flips. `ROBOT_SIM_SPEED=0` = instant. | no |
| `python3 -s scripts/sim_demo.py --real` | The same moves on whatever `.env` points at. Fixed poses, no held check. | moves, vacuum, **does not ask** |
| `ros/start.sh sim:=true` | RViz with the simulated GoFa and the scene (`ros/scene_markers.py`). | no |
| `ros/sim_loop.sh` | The twin with the demo looping, for the laptop screen. Paths are fixed to the laptop. | no |

Guide: [docs/2026-11-28-offline-sim.md](docs/2026-11-28-offline-sim.md).

### EGM (real-time joint streaming, never run on the controller)

| Command | What it does | Robot |
|---|---|---|
| `python3 -s scripts/egm_check.py [--device PAVING_PC]` | Shows whether the controller is ready for EGM. | reads |
| `python3 -s scripts/egm_sim.py [--seconds 10]` | Stand-in for the controller's EGM side, for tests. | no |

Code: `paving/robot/egm.py`, `rapid/PavingEgm.mod` (entry `EgmMain`), `ros/gofa_egm_bridge.py`.
Guide: [docs/2026-11-28-egm-setup.md](docs/2026-11-28-egm-setup.md).

### Tests (no robot needed)

| Command | What it checks |
|---|---|
| `(cd ../.. && python3 -m pytest tests/test_handshake.py)` | Command handshake between the client and PavingServer, against a simulated controller. |
| `python3 -s -m pytest tests/` | Experimental EGM tests. Run `python3 -m pytest tests` from the repo root for the shared program. |

## ROS 2 (Humble)

`ros/` makes the arm a ROS 2 participant on top of the RWS client; no build step, no controller change.
State publishing works on the real robot. Motion through ROS is untested on the real robot.

| Command | What it does |
|---|---|
| `ros/start.sh` | Bridge + robot model (tf) + RViz on the real robot, **dry run** (nothing moves) |
| `ros/start.sh fake:=true` | Same with the fake robot |
| `ros/start.sh sim:=true` | Same with the simulated GoFa (digital twin) |
| `ros/start.sh enable_motion:=true speed_mm_s:=30.0` | Goals and vacuum requests are executed |
| `ros/start.sh egm:=true` | EGM bridge instead of the RWS bridge (needs `PavingEgm.mod` running) |
| `python3 -s ros/lift_test.py [--lift 30] [--hold 3] [--speed 20]` | Lift test through the bridge: vacuum on, lift, hold, back down, vacuum off. Arms the bridge itself. Moves, does not ask. |
| `ros/start_scene.sh [--no-rviz]` | RealSense point cloud (`ros/realsense_cloud.py`) + RViz. Not linked to the robot frame. |

| Interface | Type | Meaning |
|---|---|---|
| `/joint_states` | `sensor_msgs/JointState` | `joint_1`..`joint_6` in rad, 10 Hz |
| `/tf` | | `base_link` → `tool0` from the CRB 15000-10/1.52 model |
| `/gofa/tool_pose` | `geometry_msgs/PoseStamped` | tool0 in frame `base`, metres |
| `/gofa/status` | `std_msgs/String` (JSON) | controller state, mode, ready, busy, last result |
| `/gofa/goal_pose` | `geometry_msgs/PoseStamped` | straight-line move of tool0 (frame `base`); checked by PavingServer's workspace box |
| `/gofa/vacuum` | `std_srvs/SetBool` | vacuum on / off |
| `/gofa/stop` | `std_srvs/Trigger` | stop the RAPID program |
| `/gofa/start` | `std_srvs/Trigger` | program pointer to `PavingMain`, then start |
| `/paving/scene` | `visualization_msgs/MarkerArray` | twin scene: ground, pallet, blocks, targets |

Uses `ROS_DOMAIN_ID=77` unless set. The robot model in `ros/description/` comes from
[augmentedfabricationlab/crb15000_fabrication_control](https://github.com/augmentedfabricationlab/crb15000_fabrication_control)
(MIT); its forward kinematics match the real robot's reported tool position to 0.0 mm.
Background and the EGM alternatives: [docs/2026-11-28-abb-ros2-options.md](docs/2026-11-28-abb-ros2-options.md).

## Sharing the robot with other teams

The GoFa is shared. `scripts/robot_setup.py` restores or removes our setup without RobotStudio.
It needs AUTO mode. It does not move the robot.

| Command | What it does |
|---|---|
| `python3 -s scripts/robot_setup.py install` | stop the program, load `rapid/PavingServer.mod`, program pointer to `PavingMain` |
| `python3 -s scripts/robot_setup.py start` | program pointer to `PavingMain`, then start the program (needs motors on, AUTO) |
| `python3 -s scripts/robot_setup.py leave` | stop, unload our module, program pointer back to `main`: the robot as we found it |

After `install`, set the workspace limits again (Safety rule 3).
Checklist for a 20-minute slot: [docs/2026-11-28-robot-slot-checklist.md](docs/2026-11-28-robot-slot-checklist.md).

## Loading the RAPID module by hand (with the CTRL team)

1. RobotStudio: Steuerung → Schreibzugriff anfordern, confirm with "Gewähren" on the FlexPendant.
2. RAPID → T_ROB1 → load module `rapid/PavingServer.mod`. Its entry routine is `PavingMain` (not `main`,
   because the existing Wizard program already has one). Set the program pointer to routine `PavingMain`
   ("PP to routine", not "PP to main", which would start the empty Wizard program).
3. Release write access. On the FlexPendant Control Panel: Run Speed low (25 %), release the emergency stop,
   Mode → Auto, Motors on, Play.

## Known issues

| Issue | Where |
|---|---|
| `vacuum_test.py signals` and `use` call `io_signals` / `set_vacuum_signal`, which `ABBRobot` does not have here. `pulse --input` calls the missing `io_value`. Plain `pulse` works. | `scripts/vacuum_test.py`, `paving/robot/rws.py` |
| No tool data for the cups and no load data for the stone (`GripLoad`). Can cause false collision stops. | `rapid/PavingServer.mod` |
| No reach test yet for the near and far cells with the tool pointing down. | |
| The twin knows the ground and three stack blocks only. The bed position relative to the robot is missing. | `paving/robot/sim.py` |
| `lay_row.py` has not run on the real robot. Its held check on the real robot is a question to the operator, not a sensor. Its carry is a joint move at carry height, not the "joint 1 only" turn. | `scripts/lay_row.py` |

## More

- How we took control of the GoFa, step by step: [docs/index.md](docs/index.md)
- Research report for the last day: [docs/2026-11-28-final-day-improvements.md](docs/2026-11-28-final-day-improvements.md)

## Prior work (disclosed)

None of this code existed before the hackathon. Planned reuse: an AprilTag marker tool from the
team's earlier G1 robot project (`marker_tool.py`).
