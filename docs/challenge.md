# Paving the Way

Schlun Bau's challenge is to lay a small paved area with a robot using a digital laying plan. The challenge lead is **Tobias Bartlog**. Hand-in is **Sunday, 29 November 2026 at 12:00 Aachen time**.

[Source links](links.md) · [Current setup](#current-setup) · [First build](#first-build) · [Submission and judging](#submission-and-judging) · [Loan hardware](#extra-hardware-available-on-request) · [ABB control and simulation](#abb-gofa-control-and-simulation)

## Current setup

| Item | What we know |
|---|---|
| Mobile base | Clearpath Husky A200. Manual repositioning is allowed. Keep the base stationary for the first pick-and-place. |
| Arm | ABB GoFa **CRB 15000-10/1.52** on the Husky, with an **OmniCore C30** running **RobotWare 7.21.6**. [ABB control details](#abb-gofa-control-and-simulation) |
| End effector | The vacuum tool picked up two real pavers in Johan's tests. Tool load data and repeatable placement on the bed still need verification. [Test record](../johan/paving/calibration/grasp.json) |
| Cameras | Three cameras for the project. The team is bringing **`K381790-110`** and will have one **ifm `O3R222`** and one **ifm `O3R225`** from the organizers. |
| Pavers and lab access | Pavers weigh up to 6 kg and have been measured in the lab. The Friday briefing calls for gloves when handling pavers and supervised robot sessions. Up to three teams of 3–5 people share robot time. |

The setup reflects the team's working decisions, the on-site organizer discussion and the [Friday kickoff slides](links.md#official-kickoff).

### Camera setup

The **O3R222** is the first choice for GoFa wrist close-ups and depth-based pickup from the uneven stack. The **O3R225** is the wider-view option if the intended capture pose needs more coverage. The **K381790-110** is an option for a fixed-height test once its image feed is verified. Its depth capability, acquisition interface, and mounting pattern are still open. An O3R222 was tested on the wrist. The head moved during wrist rotation, so the camera-to-robot calibration needs to be repeated after the mount is secured. [Calibration evidence](../johan/paving/docs/img/handeye_camera_follows_joint6.png)

The ifm heads use an **OVP810** vision processing unit, its power supply, and an **E3R100** dual cable per connected head for RGB and depth. [ifm hardware list](https://ifm3d.com/latest/Technology/Hardware/hardware_specifications.html)

### Measured paving geometry

| Item | Dimensions |
|---|---|
| Rectangular paver | **195 × 95 × 78 mm** (length × width × height) |
| Square paver | **95 × 95 × 81 mm** (length × width × height) |
| Oval obstacle / manhole | **365 × 271 mm** (long × short diameter) |
| Interior paving surface | **2435 × 2435 mm** |

The recorded interior paving surface is made from **12 rectangular pavers and 1 square paver along each side**: `12 × 195 mm + 95 mm = 2435 mm`. This nominal calculation does not include joint gaps or edge tolerances. Both dimensions are the same; confirmation of the exact course arrangement and any joint spacing remains needed.

### Planner and robot interface

The planner should turn the digital laying plan into pickup and placement poses. The proven arm connection uses Python over Robot Web Services (RWS 2.0). Johan's RAPID module runs on the ABB controller and reports whether the commanded operation completed or failed. [Command flow](../johan/paving/docs/index.md#how-a-command-flows)

When vision is added, use the camera to locate the paving-area reference and convert plan coordinates into the arm's coordinate system. Re-establish that reference after each reposition. Use the ifm SDK for O3R capture on a supported host and verify the acquisition interface before using the team's own camera. [ifm SDK platform requirements](https://api.ifm3d.com/html/content/README.html#supported-operating-systems)

## First build

The first milestone is a repeatable pickup, placement and release on the real bed with the Husky parked. Real block pickup is demonstrated. One slide-in placement jammed and needed manual correction. The straight-down placement and depth check still need hardware verification. [Physical test record](../johan/paving/calibration/grasp.json)

Verify a cycle with taught poses and record it during a supervised lab slot. Then test a second target before using camera-derived poses. Confirm the combined tool and paver load, camera mounting and calibration, and the minimum area or stone count expected by the organizers. [Integration plan](../src/README.md#first-milestone)

## Challenge requirements

- Place full pavers on prepared, level bedding in the specified bond and sequence. Check joint spacing, straightness, orientation and seating.
- Protect the bedding. Detect obstacles and their clearance zones, check whether a full paver fits, and leave unsuitable gaps visible for manual cutting and fitting.
- Site preparation, cuts, edges and special details remain manual work.

Schlun Bau also looks for repeatability across the test area, completed area per unit of time, handling of variation and obstacles, and a credible route to a real jobsite. [Schlun Bau's kickoff brief](links.md#official-kickoff)

## Submission and judging

- [ ] Lay a small test area from the digital plan and check joints, alignment and seating.
- [ ] Submit working code with a short README explaining how to run it.
- [ ] Submit a video of the solution running on real hardware, at most **2 minutes** long.
- [ ] Prepare a **5-minute pitch**. The live demo and PDF slides are optional according to the Friday briefing.

The organizers will provide the submission form. Pitches start at **13:00**. The Hugging Face dataset page also lists a one-pager and an open dataset of team-recorded data. Their status needs confirmation against the form. Keep the partner's source data within the team and publish only material the team records or creates. [Kickoff deliverables and dataset terms](links.md#official-kickoff)

| Event-wide scoring criterion | Weight |
|---|---:|
| Works on real hardware | 30% |
| Reliability and adaptation | 25% |
| Technical quality | 20% |
| Creativity | 15% |
| Pitch | 10% |

Each criterion is scored from 1 to 5. The challenge brief also offers a follow-up pitch to Schlun Bau as a special prize.

## Development and simulation

Use Johan's Python simulator to exercise the paving sequence on the Mac. Use RobotStudio on Windows to test RAPID on an ABB Virtual Controller. The organizers' separate SMAROBIX Gazebo kit models the Husky and GoFa together. [Team simulation guide](../johan/paving/docs/2026-11-28-offline-sim.md) · [Starter kit](#huskygofa-starter-simulation)

## Research takeaways

- **Use local references for precision.** Both reports recommend placing with the base stopped and correcting relative to already-laid stones. For the first stone, use a fixed reference. An arm-mounted camera is a research proposal worth evaluating once mounting and calibration are feasible. [Research synthesis](deep-research1.md) · [ERC research report](deep-research2.md)
- **Measure the result.** Check joint width and height step, and validate camera measurements against calipers or feeler gauges. The ERC report cites secondary DIN 18318 summaries reporting **4 ±2 mm** joints for unbound concrete pavers up to 100 mm thick and a **≤2 mm** height step for the applicable finish. Use these as research benchmarks while the organizers' acceptance tolerances remain open. [ERC paving and QA findings](deep-research2.md#2-paving-basics-for-software-people)
- **Keep driver candidates and dataset tooling as research leads.** The current arm workflow uses RWS. ROS bags and LeRobot are proposed options for recording ROS-based components. [ERC research report](deep-research2.md)

## Extra hardware available on request

The Construction Robotics Hackathon handout lists these ifm sensors and accessories as loan equipment in addition to the challenge setup. To borrow an item, ask the organizers and sign it out on the hardware loan list. Quantities below are those printed on the handout.

### 3D vision

| Item | Model | Qty | Specifications from the handout |
|---|---|---:|---|
| O3R vision unit (VPU) | `OVP810` | 2 | Computer for O3R 3D cameras with NVIDIA Jetson TX2 NX, 4 GB RAM, 2 × Ethernet, CAN and USB. The handout lists SDKs for Python, C++, CUDA, ROS and Docker. Runs multiple camera heads in sync. |
| Standard 3D camera head | `O3R222` | 4 | Time-of-flight camera with a 224 × 172 px depth image, a 60° × 45° field of view and a 1280 × 800 px 2D image. Requires a VPU and camera cable. |
| Wide-angle 3D camera head | `O3R225` | 2 | Same specifications as the O3R222 with a wider 105° × 78° 3D field of view. |
| Camera cable | `E3R100` | 6 | Connects a camera head to the VPU, 2 m. |

### Distance and proximity

| Item | Model | Qty | Specifications from the handout |
|---|---|---:|---|
| Compact laser distance sensor | `OGD250` | 2 | Red-light time of flight, 0.05–2 m, millimetre resolution, colour-independent. Reports distance and reflectivity. M18 housing, IO-Link and two switching outputs. |
| Laser distance sensor | `OID200` | 2 | Red-light time of flight, 0.03–2 m, reliable on glossy surfaces. Setting ring, M30 housing and IO-Link. |
| Inductive proximity sensor, 4 mm | `IFS204` | 2 | Contactless metal detection up to 4 mm. M12 metal housing and PNP switching output. |
| Inductive proximity sensor, 7 mm | `IFS205` | 2 | Contactless metal detection up to 7 mm. M12 metal housing and PNP switching output. |

### Pressure, flow and environment

| Item | Model | Qty | Specifications from the handout |
|---|---|---:|---|
| Pneumatic pressure sensor | `PQC812` | 2 | −1 to 10 bar, colour display, switching and analogue output, IO-Link and G 1/8 thread. |
| Pressure transmitter | `PL1304` | 1 | −1 to 10 bar plus medium temperature. Flush ceramic cell, IO-Link and G 1/2 thread. |
| Compressed air meter | `SD5500` | 1 | Flow 0.8–250 L/min. Also measures pressure, temperature and total consumption. Display, IO-Link and G 1/4 thread. |
| Humidity and temperature sensor | `LDH292` | 1 | 0–100% relative humidity (±3%) and −40 to 80 °C (±0.3 K). IO-Link. |

### Connectivity and power

| Item | Model | Qty | Specifications from the handout |
|---|---|---:|---|
| 8-port IO-Link master | `AL1306` | 3 | Reads up to eight IO-Link sensors and sends data over Ethernet (PROFINET, MQTT / JSON). |
| IO-Link USB interface | `AL1060` | 2 | Connects one IO-Link sensor to a laptop via USB for setup and quick tests. |
| USB cable for AL1060 | `E12689` | 3 | USB to M12, 1 m. |
| M12 sensor cable | `EVC043` | 12 | M12 plug to M12 socket, 3-pin, 2 m. |
| M12 to RJ45 Ethernet cable | `EVC926` | 3 | Connects an IO-Link master to a laptop or switch, 2 m. |
| 24 V power supply | `E80120` | 3 | Plug-in power supply, 24 V DC, 1 A, M12 connector. |

## ABB GoFa control and simulation

Vinh confirmed the **ABB GoFa CRB 15000 mounted on the Clearpath Husky A200** in the event chat on 15 November. On 18 November, Vinh confirmed that the organizers would provide a simulation and starter repository. The kickoff repository links to the SMAROBIX kit. [Official kickoff sources](links.md#official-kickoff)

- **Physical arm.** Johan's Windows laptop reached the OmniCore controller over Ethernet and ran the Python client in WSL. The controller runs `PavingServer.mod`. RobotStudio was used during setup and can be closed during Python runs. [Controller setup and command flow](../johan/paving/docs/index.md)
- **Offline simulation.** The Python simulator exercises the paving sequence. ABB's Virtual Controller runs the RAPID module with RobotWare inside the RobotStudio setup on Windows. [Simulation options](../johan/paving/docs/2026-11-28-offline-sim.md)

### Mac connection checklist

1. Confirm the approved Ethernet connection and controller account with the lab or on-site operator. Store the login locally in the project's ignored `.env` file.
2. Run `scripts/status.py` from `johan/paving/` to check whether the Mac can read the controller state and whether the RAPID task is running. This direct Mac connection still needs verification.
3. During a supervised hardware slot, have the on-site operator confirm the loaded module and approve and start any physical motion test. [Controller setup](../johan/paving/README.md)

### Husky–GoFa starter simulation

SMAROBIX models the **Husky A200 and GoFa CRB 15000-12/1.27** in Gazebo with ROS 2 Humble, MoveIt and RViz. The kit's `examples/drive_and_reach.py` drives the virtual base, then moves the arm. Its model, payload estimates and interfaces describe the simulator. [Starter kit and model links](links.md#simulation-and-robot-references)

| Simulated interface | Name |
|---|---|
| Base velocity | `/a200_0000/cmd_vel` |
| Filtered odometry | `/a200_0000/platform/odom/filtered` |
| Arm trajectory action | `/a200_0000/arm_0_joint_trajectory_controller/follow_joint_trajectory` |
| MoveIt action and planning group | `/a200_0000/move_action`, `arm_0` |
| Arm tool frame | `arm_0_tool0` |
