# 02 — Hardware & ROS 2 software stack (GoFa CRB 15000 + Husky A200)

Research date: 2026-11-27, before the organizers' base repo and sim were published, so **the organizers' setup (GoFa variant, controller placement, power, driver) is still unknown.**
Numbers come from the linked sources. Estimates are labeled *(est.)*; anything we couldn't verify is labeled *(unverified)*.

## 1. ABB GoFa CRB 15000 — specs

Main source: GoFa CRB 15000 datasheet (ABB-branded PDF hosted by a reseller):
<https://hartfiel.com/wp-content/uploads/2024/10/GoFa-CRB-15000-Datasheet.pdf>. The original ABB PDF
(<https://library.e.abb.com/public/aee0753e17a34985b6230dca80b1895a/9370_GoFa%2010&12_Datasheet_digital_v2.pdf>)
returned 403 to our fetcher.

| Spec | GoFa 5 (CRB 15000-5/0.95) | GoFa 10 (CRB 15000-10/1.52) | GoFa 12 (CRB 15000-12/1.27) |
|---|---|---|---|
| Payload | 5 kg | 10 kg | 12 kg |
| Reach (wrist / flange) | 950 / 1050 mm | 1520 / 1620 mm | 1270 / 1370 mm |
| Pose repeatability | 0.02 mm | 0.02 mm | 0.02 mm |
| Max TCP velocity | 2.2 m/s | 2.0 m/s | 2.0 m/s |
| Max TCP accel (controlled, nominal load) | 36.9 m/s² | 28 m/s² | 27 m/s² |
| Arm weight | 28 kg | 51 kg | 48 kg |
| Base footprint | 165 × 165 mm | 200 × 200 mm | 200 × 200 mm |
| Protection | IP54 | IP67 | IP67 |
| Axis 1 range / speed | ±180° / 125 °/s | ±270° / 120 °/s | ±270° / 120 °/s |
| Axis 4–6 speed | 200 °/s | 200 °/s | 200 °/s |

Common to all variants (same datasheet):
- **Controller: OmniCore C30 only.** It measures 449 × 443 × 170 mm, weighs **24 kg**, and needs **100–230 VAC
  50–60 Hz** mains power. The product spec also says the CRB 15000 "can only be used together with
  OmniCore C30" (<https://www.scribd.com/document/676266379/3HAC077390-PS-CRB-15000-en>).
- Tool flange is **ISO 9409-1-50**. The arm-side tool connectors are an **M8 3-pin 24 V customer power** port
  (3 A in this datasheet; another ABB datasheet says 2 A, so the figure is unconfirmed) and an
  **M8 4-pin / CAT5** port carrying up to 4 digital signals or Ethernet.
- Safety: SafeMove Collaborative, Cat. 3 PL d, and integrated joint torque sensors for power and force limiting.
  **Safe collaborative speed is lower than 2.2 m/s.** ABB says to use the SafeMove configurator and to do a risk
  assessment (datasheet footnote).
- Older third-party sheets give 0.05 mm repeatability for the GoFa 5; current ABB material says 0.02 mm (<https://new.abb.com/products/robotics/robots/collaborative-robots/crb-15000>).
- **Not found:** arm power draw in watts. Check the OmniCore C30 product manual if the organizers don't say.

**Which variant fits on a Husky?** The Husky A200 payload is **75 kg on flat ground** and
**20 kg all-terrain** (see section 3).
- GoFa 5 plus C30 = **52 kg**. That leaves about 23 kg for the gripper, stones, sensors and power. This is the only
  variant with a comfortable margin.
- GoFa 10 plus C30 = **75 kg**, which uses the whole payload before adding a gripper or stones. GoFa 12 plus C30 = 72 kg.
- If the controller stays off the rover on a tether, the GoFa 10 or 12 becomes possible: 48–51 kg of the 75 kg.
- **Our guess *(unverified)*: a GoFa 5 with the C30 on board, or a GoFa 10/12 with the C30 off-board.** Ask on Friday.

## 2. ABB ↔ ROS 2 / Python integration

**Key fact:** OmniCore runs **RobotWare 7.x**, and RobotWare 7 uses **RWS 2.0** (HTTPS/REST, OpenAPI). Most
open-source ABB drivers were written for IRC5 with RobotWare 6 and RWS 1.0.

| Option | What it is | Status / gotchas | Source |
|---|---|---|---|
| **PickNikRobotics/abb_ros2** | ros2_control hardware interface over **EGM** (via abb_libegm), plus an RWS client node, abb_bringup launch files, MoveIt 2 launch, and a `use_fake_hardware` mock | Apache-2.0. Branches for foxy, humble, iron and rolling. Last code fix Jul 2025. **Docs say "only RWS 1.0 is supported — RobotWare 7.0 and higher … not currently supported"**, so it doesn't support OmniCore/GoFa out of the box. Only IRB1200 and IRB4600 descriptions; the MoveIt config is IRB1200 only. | <https://github.com/PickNikRobotics/abb_ros2>, `docs/README.md` |
| **TW-Robotics/ABB_Gofa_ROS2_TW** | Fork of the PickNik stack with vendored libegm, librws and managers, plus an `abb_crb15000_support` package (crb15000_5_95.xacro) | Says "tested with ros2 jazzy". Launches with `rws_port:=443`, which suggests RWS 2 over HTTPS. 0 stars and very little documentation. **The most promising ROS 2 starting point for a GoFa 5 (unverified).** | <https://github.com/TW-Robotics/ABB_Gofa_ROS2_TW> |
| OnfianiDario/gofa_ros2_humble | GoFa URDF, MoveIt 2 config and mock ros2_control setup (Humble), simulation only | Hobby repo, 0 stars | <https://github.com/OnfianiDario/gofa_ros2_humble> |
| MerlinLaboratory/ABB_omnicore_ros_driver | GoFa (CRB 15000-5) ros_control, MoveIt, Gazebo; EGM plus RWS 2.0 | **ROS 1 Noetic only.** Needs RobotWare ≥ 7.2, the **EGM option 3124-1**, and the StateMachine 2.0 add-in. Useful reference for how the RAPID state machine works on OmniCore. | <https://github.com/MerlinLaboratory/ABB_omnicore_ros_driver> |
| **Mesh-ch/abb_robot_client** (fork of rpiRobotics) | **Python** RWS (sync and asyncio), websocket subscriptions, and an **EGM client** | Fork claims "supports … Omnicore controllers running RobotWare 7+". Upstream rpiRobotics says RW 7+ is not supported. Pairs with `abb-motion-program-exec`. | <https://github.com/Mesh-ch/abb_robot_client>, <https://github.com/rpiRobotics/abb_robot_client> |
| SchindlerReGIS/rws2 | Python RWS 2 wrapper, "tested … with an ABB GoFa" | AGPL, inactive since 2022 | <https://github.com/SchindlerReGIS/rws2> |
| ABB RWS 2.0 OpenAPI | Generate our own client with Swagger tooling | Official, but we would have to build it | <https://www.abb.com/global/en/areas/robotics/downloads> |

**EGM or RWS + RAPID:**
- **EGM** (Externally Guided Motion) is a UDP stream of joint or pose targets that the ROS driver uses for
  trajectory streaming. It needs a paid RobotWare option (**3124-1** on RW 7, 689-1 on RW 6) and a RAPID program
  running `EGMRunJoint`/`EGMRunPose` (abb_libegm README: <https://github.com/ros-industrial/abb_libegm>).
  ros2_control and MoveIt sit on top of it.
- **RWS + RAPID** means our Python code writes targets (robtargets or RAPID variables) and starts or stops tasks
  over HTTPS. The controller's own planner then runs `MoveL`/`MoveJ`. This needs no extra license and has fewer
  real-time and networking problems, and pick-and-place with straight-line moves needs no more than that.
- **Recommendation for paving:** use RWS + RAPID for MoveL pick/place cycles, and use EGM only if we need visual
  servoing or MoveIt-planned paths.
- Gotchas:
  - EGM needs a reliable, low-latency wired link to the controller (Wi-Fi is risky); its Remote Address and Port must be set on the controller.
  - RWS 2 uses HTTPS on port 443 with a self-signed certificate and per-session logins.
  - The FlexPendant/controller has to be in AUTO mode with motors on for remote control.

**Gripper I/O:** the tool-flange M8 port carries 24 V and up to 4 digital signals or Ethernet (datasheet). We can
read and write I/O through RWS 2 (`/rw/iosystem/signals/...`), or set it in RAPID with `SetDO`. The PickNik RWS
client node exposes I/O to ROS for RWS 1 only.

## 3. Clearpath Husky A200 — specs and ROS 2

Source: Husky A200 user manual (<https://docs.clearpathrobotics.com/docs_robots/outdoor_robots/husky/a200/user_manual_husky>).

| Spec | Value |
|---|---|
| Mass | 50 kg |
| Payload | **75 kg max** (flat ground, wide turns); **20 kg all-terrain** (high-mounted load on grades, or turning in place on high-friction ground) |
| Max speed | 1.0 m/s. Control loops can hold down to 0.1 m/s |
| L × W × H | 990 × 670 × 390 mm. Track 550 mm (0.555 m effective), wheelbase 512 mm, ground clearance 130 mm |
| Battery | 24 V 20 Ah sealed lead-acid (≈480 Wh *(est.)*). About 3 h typical runtime, 10 h to charge |
| User power (2022+) | 12 V @ 7.5 A, 24 V @ 3 A, VBAT @ 5 A (older units: 5/12 V/VBAT @ 5 A) |
| Odometry | Wheel encoders, 78,000 ticks/m. **No IMU in the base** (IMU is optional) |
| Drive | Skid-steer, 4 wheels. Odometry drifts in yaw, especially when turning in place *(general skid-steer behavior; no figure found)* |
| Climb | 45° climb, 30° traverse (the spec-comparison page says 30°, so the sources conflict) |
| Env. | IP44 base, −10 to 40 °C |

The newer Husky A300 has 2.0 m/s and 100 kg (<https://clearpathrobotics.com/husky-spec-comparison/>).
Don't mix up the two models.

**ROS 2 (Clearpath "clearpath_robot" stack, Humble and Jazzy docs):**
- Everything is generated from **`/etc/clearpath/robot.yaml`**
  (<https://docs.clearpathrobotics.com/docs/ros/config/yaml/overview>). Its sections are `serial_number`
  (e.g. `a200-0000`, which sets the model), `system.ros2.namespace` and `domain_id`,
  `platform` (attachments), `links`, `mounts`, `sensors` (camera, imu, lidar2d/3d, gps) and `manipulators`.
- **The `manipulators` section supports Franka, Kinova Gen3 and Universal Robots only, not ABB.** It can set
  `moveit: enable: true` (<https://docs.clearpathrobotics.com/docs/ros/config/yaml/manipulators>). So the
  GoFa has to be added as a URDF extra and run through a separate driver or launch, unless the organizers' repo
  already does this.
- Topics are namespaced, e.g. `/a200_0000/...` (the docs show `a300_0000`):
  - `cmd_vel` takes **`geometry_msgs/TwistStamped` on Jazzy**.
  - `platform/odom` is wheel odometry; `platform/odom/filtered` is the EKF fusion of wheels and IMU.
  - Also `platform/joint_states`, `platform/motors/cmd`, `diagnostics` and an e-stop status topic.
  - Source: <https://docs.clearpathrobotics.com/docs/ros/api/platform_api>
- **Nav2:** `clearpath_nav2_demos` provides localization, SLAM and Nav2 launch files, with stamped cmd_vel
  enabled for Jazzy (<https://index.ros.org/p/clearpath_nav2_demos/>).
- **Simulation:** `clearpath_gz` runs Gazebo Harmonic (Jazzy) from the same robot.yaml and bridges to the same API
  (<https://docs.clearpathrobotics.com/docs/ros/tutorials/simulator/overview>). The organizers provide the sim,
  so check whether it is built on this.

**Husky + arm precedents:**
- Clearpath sold Husky + UR5 and dual-UR5 mobile manipulators (<https://clearpathrobotics.com/husky-ugv-mobile-manipulation>, ROS 1 demo <https://wiki.ros.org/husky_ur5_moveit_config/Tutorials/Husky%20UR5%20Mobile%20Manipulation%20Demo>). The UR5 weighs 18.4 kg, so our 28–51 kg GoFa is much heavier.
- Common control pattern: **"drive, stop, then manipulate."** The base parks, its pose gets fixed by
  localization or a fiducial, and the arm works within reach.
- Whole-body control (base and arm moving together) is a research topic, e.g. QP-based (<https://seyi-roboticist.github.io/projects/mobile-manipulation-qp>). It isn't worth trying in a hackathon.
- ROS Answers has a report of a Husky + UR5 tilting when the base rotates or accelerates (<https://answers.ros.org/question/334772/husky-with-ur5-arm-gets-tilted-when-the-husky-is-rotated-or-moved-foreward>).

## 4. Gripper for concrete pavers — payload budget

- **Stone mass *(est.)*:** a 200 × 100 × 80 mm concrete paver is 0.0016 m³; at about 2350 kg/m³ that is **about 3.7 kg**, close to a datasheet value of 5.52 kg for a 150 × 200 × 80 mm block (<https://hardscape.co.uk/wp-content/uploads/2026/08/Blocks-150_150x200x80-Hardscape-Datasheet.pdf>).
  6 cm stones come to about 2.5 kg (<https://rona.ca/en/product/expocrete-holland-block-concrete-charcoal-paver-8-in-l-x-4-in-w-x-2-3-8-in-h-10155672-39925030>). **Get the real stone spec on Friday.**
- **Budget:** gripper plus stone must fit within the payload limit, and within the payload diagram at the
  needed reach and offset (center of gravity). On a GoFa 5, about 3.7 kg of stone leaves about 1.3 kg for the
  gripper, which is very tight. Grippers like the VGP20 are probably too heavy *(its weight wasn't checked; see
  the datasheet)*. A GoFa 10/12 has room.
- **Vacuum:**
  - The OnRobot **VGP20** is electric (no compressor), rated "up to 20 kg", with 4 channels and 40 mm cups; listed in ABB's ecosystem (<https://onrobot.com/en/products/vgp20>, <https://one.robotics.abb.com/Accessories-&amp;-Ecosystem/p/VGP20>).
  - Concrete is porous and textured, so we need a foam-ring or bellows cup and high flow.
  - Patents note that small concrete pavers are hard to grip with standard vacuum devices (<https://uspto.report/patent/app/20080197644>).
  - A pneumatic (Schmalz-type) ejector would need compressed air, which the rover doesn't have.
  - We found no Schmalz product specific to pavers.
- **Mechanical clamp:** a parallel 2-jaw gripper on the long sides of the stone. It works on any surface texture
  and centers the stone in one axis, which helps joint accuracy. But the jaws need clearance next to stones
  already laid. That fits a herringbone pattern poorly unless the jaws are thin and the stone is set down with an
  offset and then pushed into place.
- **Wiring:** use the flange M8 port (24 V, 2–3 A *(conflicting)*, up to 4 DO/DI), or an Ethernet gripper over
  the CAT5 line. Control it from RAPID (`SetDO`) or RWS.

## 5. ROS 2 architecture sketch (proposal, to be adapted to the organizers' base repo)

```
                 laying_plan (JSON/DXF) ──► plan_parser ──► /paving/stone_queue (poses in "site" frame)
                                                               │
 Husky (clearpath_robot, ns /a200_0000)                        ▼
  platform/odom ─► robot_localization EKF ─► map→odom   task_manager (state machine: DRIVE → ALIGN → PICK → PLACE → CHECK)
  cmd_vel (TwistStamped) ◄─ Nav2 / simple go-to-pose ◄──────────┤
                                                               │  arm goals
 Camera (wrist/fixed) ─► stone_detector ─► /paving/stone_pose  ├──► arm_bridge ──RWS2/HTTPS──► OmniCore C30 (RAPID: MoveL, SetDO)
                     └─► joint_checker ─► /paving/joint_report │        (or abb_ros2 fork: ros2_control+EGM ─► MoveIt 2)
 Fiducials on pallet/site ─► site_localizer ─► map→site TF ────┘
 recorder: ros2 bag (all topics) ─► dataset export (Hugging Face)
```

- Keep one TF tree: `map → odom → base_link → gofa_base → tool0 → gripper_tcp`, plus a `site` frame for the
  laying-plan origin. Set accuracy from **site-frame fiducials and the camera, not wheel odometry**.
- Behind `arm_bridge`, either RWS (Python) or the MoveIt/EGM path can be used. Write against one internal action
  interface (`PlaceStone(pose)`) so the two can be swapped.

## 6. Risks

| Risk | Why | Mitigation |
|---|---|---|
| **Payload / mass budget** | GoFa 10 + C30 = 75 kg = the Husky's entire flat-ground payload. The all-terrain limit is 20 kg. | Find out the variant and controller placement. Keep stones on a separate pallet, not on the rover. |
| **Tipping** | The arm is heavy (28–51 kg) and mounted high. A long reach (1.6 m) with a 3–4 kg stone to the side moves the CoM outside a 550 mm track. | Park before moving the arm. Lay toward the front or rear, not the side. Limit reach and speed. Don't drive with the arm extended. |
| **Base localization** | Skid-steer odometry drifts and there's no IMU by default. Joint tolerance is a few mm. | Treat the base as coarse positioning only. Use the camera or fiducials to correct each stone (or each base stop). |
| **Driver availability** | Mainstream abb_ros2 doesn't support RW7/RWS2. GoFa ROS 2 forks are tiny. EGM needs a license. | Use the organizers' base repo first. Fall back to Python RWS + RAPID (Mesh-ch client). |
| **Power** | C30 needs 100–230 VAC. Husky battery is about 480 Wh *(est.)* at 24 V, with 24 V @ 3 A user power. | An inverter or tether is likely. Ask how the organizers power it. Plan around about 3 h runtime. |
| **Latency / network** | EGM is UDP real-time. RWS is HTTPS with about 10–100 ms per call *(unverified)*. Wi-Fi to the rover is risky. | Run motion locally on the controller (RAPID). Batch targets. Use wired Ethernet from the on-board PC. |
| **Safety** | Collaborative speed limits from SafeMove, e-stops on the Husky (rear) and the C30. A heavy mobile robot near people. | Use the SafeMove config. Keep the Husky e-stop reachable (don't mount payloads over it, per the manual). |
| **Gripper on concrete** | Porous and dusty surfaces cause vacuum leakage. Clamp jaws collide with neighboring stones. | Test both early in sim or with real stones. Use foam cups, or thin jaws with a "place and push" move. |

## 7. Implications for our team

1. **Friday questions for organizers:**
   - Which GoFa variant, and is the C30 on board or tethered?
   - How is it powered?
   - Is the EGM option licensed? Which RobotWare version?
   - Is the base repo ROS 2 Humble or Jazzy, and does it use clearpath_gz?
   - Which driver: abb_ros2 fork, RWS or RAPID?
   - What gripper, what stone dimensions and mass, and what is the plan format?
2. **Default architecture: "stop and lay."** The base parks; the arm places a batch of stones within reach, using
   visual correction in a fiducial-anchored `site` frame; then the base moves on. No whole-body control.
3. **Arm control fallback:** Python RWS 2 client + a RAPID pick/place routine (MoveL, SetDO). It is robust and
   needs no EGM license. Use MoveIt 2/EGM only if the base repo gives it to us working.
4. **Put the arm behind one interface** (`PlaceStone(pose)` action) so sim and real, or RWS and EGM, can be swapped.
5. **Before the event:** clone TW-Robotics/ABB_Gofa_ROS2_TW and Mesh-ch/abb_robot_client in a personal folder and
   read them, and practice robot.yaml / clearpath_gz basics. Don't install anything on the shared checkout without
   asking.
6. **Record everything with ros2 bag** from day 1 (arm joints, base odometry, camera, stone poses, joint checks)
   for the dataset deliverable.
