# Paving the Way – robot software

CTRL Construction Robotics Hackathon 2026, challenge "Paving the Way" (Schlun Bau).
ABB GoFa CRB 15000 (OmniCore, RobotWare 7.21) on a Clearpath Husky, RGB-D camera, vacuum gripper.

## How it fits together

```
camera → vision → plan / state machine → paving.robot (RWS 2.0) → controller runs rapid/PavingServer.mod
```

The PC never moves the arm directly. It writes a target into RAPID variables over Robot Web Services;
`PavingServer.mod` checks the target against workspace limits, moves at a capped speed, and reports back.

## Setup (laptop, WSL Ubuntu 22.04)

1. Cable from the laptop to the controller's **MGMT** port. The controller answers at `192.168.125.1`.
2. `./set_login.sh` once: asks for the controller login and stores it in `.env` (never committed).
3. Run Python with `python3 -s` so the apt packages (NumPy 1.x, OpenCV) are used, not `~/.local`.

## Scripts

| Command | What it does |
|---|---|
| `python3 -s scripts/status.py` | Robot state and tool position. Read-only. |
| `python3 -s scripts/status.py --fake` | Same, against the fake robot |
| `python3 -s scripts/demo_square.py` | Moves a 50 mm square on the fake robot |
| `python3 -s scripts/demo_square.py --real` | Same on the GoFa, asks before every move |

## ROS 2 (Humble)

`ros/` makes the arm a ROS 2 participant on top of the RWS client; no build step, no controller change.

| Command | What it does |
|---|---|
| `ros/start.sh` | Bridge + robot model (tf) + RViz on the real robot, **dry run** (nothing moves) |
| `ros/start.sh fake:=true` | Same with the fake robot |
| `ros/start.sh enable_motion:=true speed_mm_s:=30.0` | Goals and vacuum requests are executed |

| Interface | Type | Meaning |
|---|---|---|
| `/joint_states` | `sensor_msgs/JointState` | `joint_1`..`joint_6` in rad, 10 Hz |
| `/tf` | | `base_link` → `tool0` from the CRB 15000-10/1.52 model |
| `/gofa/tool_pose` | `geometry_msgs/PoseStamped` | tool0 in frame `base`, metres |
| `/gofa/status` | `std_msgs/String` (JSON) | controller state, mode, ready, busy, last result |
| `/gofa/goal_pose` | `geometry_msgs/PoseStamped` | straight-line move of tool0 (frame `base`); checked by PavingServer's workspace box |
| `/gofa/vacuum` | `std_srvs/SetBool` | vacuum on / off |
| `/gofa/stop` | `std_srvs/Trigger` | stop the RAPID program |

Uses `ROS_DOMAIN_ID=77` unless set. The robot model in `ros/description/` comes from
[augmentedfabricationlab/crb15000_fabrication_control](https://github.com/augmentedfabricationlab/crb15000_fabrication_control)
(MIT); its forward kinematics match the real robot's reported tool position to 0.0 mm.
Background and the EGM alternatives: [docs/2026-11-28-abb-ros2-options.md](docs/2026-11-28-abb-ros2-options.md).

## Sharing the robot with other teams

The GoFa is shared. `scripts/robot_setup.py` restores or removes our setup without RobotStudio (AUTO mode):

| Command | What it does |
|---|---|
| `python3 -s scripts/robot_setup.py install` | stop the program, load `PavingServer.mod`, program pointer to `PavingMain` |
| `python3 -s scripts/robot_setup.py start` | start the program (motors on, AUTO) |
| `python3 -s scripts/robot_setup.py leave` | stop, unload our module, program pointer back to `main`: the robot as we found it |

## Loading the RAPID module by hand (with the CTRL team)

1. RobotStudio: Steuerung → Schreibzugriff anfordern, confirm with "Gewähren" on the FlexPendant.
2. RAPID → T_ROB1 → load module `rapid/PavingServer.mod`. Its entry routine is `PavingMain` (not `main`,
   because the existing Wizard program already has one). Set the program pointer to routine `PavingMain`
   ("PP to routine", not "PP to main", which would start the empty Wizard program).
3. Release write access. On the FlexPendant Control Panel: Run Speed low (25 %), release the emergency stop,
   Mode → Auto, Motors on, Play.

The robot only moves when the program runs, the motors are on, and `ready to move` in `status.py` says yes.

## Prior work (disclosed)

None of this code existed before the hackathon. Planned reuse: an AprilTag marker tool from the
team's earlier G1 robot project (`marker_tool.py`).
