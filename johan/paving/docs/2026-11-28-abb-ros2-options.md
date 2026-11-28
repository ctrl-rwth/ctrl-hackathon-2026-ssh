# ABB GoFa on ROS 2: what exists and what fits us (28 Nov 2026)

Our robot: ABB GoFa **CRB 15000-10/1.52**, OmniCore C30, RobotWare 7.21.6. Checked on the controller over RWS (read-only).

## Facts read from our controller

| Item | Value | Meaning |
|---|---|---|
| Option `3124-1 Externally Guided Motion (EGM)` | installed | Real-time streaming from a PC is possible |
| Options `UDPUC Driver`, `3114-1 Multitasking`, `3415-1 Force Control` | installed | EGM transport and background tasks available |
| `SIO/UDPUC_HOST` | one entry `UCdevice` → `127.0.0.1:6510` (factory default) | Nobody has pointed EGM at a PC on this controller yet |
| Controller firewall | `UDPUC` and `RobotWebServices` enabled on the private network only | Works on the MGMT port (192.168.125.x), not on WAN |
| RAPID in `T_ROB1` | `Wizard` (empty) + our `PavingServer` | No EGM program loaded |

## Existing software

| Project | What it is | Fit |
|---|---|---|
| [PickNikRobotics/abb_ros2](https://github.com/PickNikRobotics/abb_ros2) (branches `humble`, `rolling`) | ros2_control driver: motion over EGM, setup over RWS 1.0 | OmniCore works only with `configure_via_rws=false` ([PR #56](https://github.com/PickNikRobotics/abb_ros2/pull/56)); ships only an IRB 1200 model; source build |
| [TW-Robotics/ABB_Gofa_ROS2_TW](https://github.com/TW-Robotics/ABB_Gofa_ROS2_TW) | Complete GoFa workspace (abb_ros2 + libegm/librws + `abb_crb15000_support` + MoveIt config), tested on **Jazzy** with `rws_port:=443` | Closest to "GoFa on ROS 2 with MoveIt"; models are 5/0.95 and 12/1.27, not ours; no licence file |
| [roboticslab-uc3m/abb_egm_driver](https://github.com/roboticslab-uc3m/abb_egm_driver) | Pure-Python ROS 2 EGM driver for RobotWare 7 / OmniCore, with RAPID templates; topics `/state/joint`, `/state/pose`, `/command/pose`, trajectory actions | Lightest EGM route (`pip install ABBRobotEGM`); LGPL-2.1; updated 26 Nov 2026 |
| [augmentedfabricationlab/crb15000_fabrication_control](https://github.com/augmentedfabricationlab/crb15000_fabrication_control) | URDF, SRDF and meshes for **CRB 15000-10/1.52** (MIT) | The robot model we need for tf / RViz / MoveIt |
| Ours: `paving/robot/rws.py` + `rapid/PavingServer.mod` | RWS 2.0 client + RAPID command server | Works today, 0.2 mm repeat accuracy, workspace box and speed cap on the robot |

## What EGM needs on our setup (routes B and C)

1. Controller config: set `UDPUC_HOST` remote address to the ROS PC (e.g. `192.168.125.200`, port 6511), then **restart the controller**. This changes the shared robot: CTRL team must agree.
2. A RAPID EGM program in `T_ROB1` (`EGMSetupUC` / `EGMActJoint` / `EGMRunJoint`), running in AUTO.
3. UDP from the controller into the ROS PC. On our laptop that is WSL behind the Windows firewall (mirrored networking): an inbound rule is needed; untested.
4. Laptop ROS 2 Humble currently lacks `colcon`, `xacro`, `ros2_control`, MoveIt and any `ros-humble-abb-*` packages.
5. With EGM the PC streams joint positions itself: our workspace box and speed cap in `PavingServer` do not apply. Safety then rests on SafeMove and on the ROS side.

## Routes

| Route | Work | Controller change | Gives |
|---|---|---|---|
| **A. ROS 2 bridge over RWS** (wrap what works) | 1–2 h | none | `/joint_states`, tf with the 10/1.52 model, RViz, services/actions `move_to`, `vacuum`; motion stays RAPID `MoveL` with our limits |
| **B. EGM with the UC3M Python driver** | 2–3 h + CTRL team | UDPUC host + restart + RAPID module | Real-time streaming, trajectory actions |
| **C. Full abb_ros2 + MoveIt (TW fork)** | 4 h or more | same as B | ros2_control, MoveIt planning; needs our robot model merged in and a source build |

## Recommendation

Route **A** now. Paving needs slow, accurate, repeatable point-to-point moves; RAPID does those better than a streamed trajectory, and A keeps the safety limits on the robot. A still makes the arm a ROS 2 citizen next to the Husky and the cameras (tf, RViz, actions). Consider **B** only if smooth camera-guided motion is needed, and ask the other team first which route and which controller settings they used.
