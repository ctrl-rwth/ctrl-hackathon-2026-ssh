# How to win the robotic paving challenge — research synthesis

2026-11-27 · Claude web research run (multi-agent workflow) · for the team, internal.
Use the [current challenge brief](challenge.md) for confirmed hardware, scoring and deliverables.
This synthesis reflects the information available before kickoff. Its **[R1]–[R5]** references point to the detailed research files in the shared checkout's local-only `docs/ai/` folder.

- [R1] [prior art](ai/2026-11-27-paving-research/research/01-prior-art.md)
- [R2] [hardware & ROS 2](ai/2026-11-27-paving-research/research/02-hardware-ros2.md)
- [R3] [localisation, perception & QA](ai/2026-11-27-paving-research/research/03-perception-localisation.md)
- [R4] [paving domain rules](ai/2026-11-27-paving-research/research/04-paving-domain.md)
- [R5] [win strategy, dataset, pitch](ai/2026-11-27-paving-research/research/05-win-strategy.md)

The companion [ERC Deep Research report](deep-research2.md) is available for comparison.

---

## 0. Bottom line

**Build a "stop, sense, lay" robot that places every stone relative to the stones already laid,
measures every joint with a camera, and shows those numbers live.** Speed is not where we can win;
measured accuracy, zero-touch autonomy and "any pattern from a file" are.

1. **Accuracy comes from the wrist camera, not from the rover.** Park the Husky roughly (cm), re-anchor to
   fixed markers at every stop, then place each stone against its laid neighbours. This is how every
   system that reached mm-level did it [R1§3, R3§2].
2. **Measure and show everything.** Joint width vs. the German trade target (4 mm), joint straightness,
   per-stone error, interventions, seconds per stone — on a dashboard, in the README and in the dataset [R3§7, R5§3].
3. **Patterns are cheap points.** The laying plan is a JSON list of stone poses made by one generator;
   swapping running bond for herringbone is a file change, shown live [R4§2, R4§6].
4. **Control the GoFa the simple way unless the starter repo hands us better:** Python over ABB's REST
   interface (RWS 2) triggering a small RAPID pick/place program [R2§2].
5. **Log from minute one.** The rosbag recordings become the Hugging Face dataset with a small script of our own [R5§4].

**Biggest unknowns (ask Friday):** GoFa variant and where its controller sits, the arm driver in the base
repo, gripper type, stone size/weight/spacer nibs, camera(s), laying-plan format, how criteria are weighted,
and whether a backup video is allowed. See §11.

---

## 1. Paving basics for software people

**Terms used in this section**
- *Paver*: a concrete paving stone, typically 20×10×8 cm.
- *Joint*: the gap between two stones, later filled with sand.
- *Grid size (Rastermaß)*: stone size + joint; plans are drawn on this grid, not on stone size.
- *Bond / pattern (Verband)*: how stones are arranged.
- *Spacer nibs*: small lugs on the stone sides that keep a minimum gap.
- *Zero joint (Pressfuge)*: stones pressed together with no gap — a defect.

Numbers a professional would recognise (from the 2024 German concrete-paving association guidelines,
which quote the paywalled standards DIN 18318 and ZTV Pflaster-StB) [R4§3]:

| What | Target | Note |
|---|---|---|
| Joint width, pavers < 12 cm thick | **4 mm target**, never < 3 mm. Tolerance: **± 1 mm** is the handbook's *recommendation* based on ZTV Pflaster-StB; it notes DIN 18318 regulates it differently. A manufacturer guide quotes DIN 18318 as **4 ± 2 mm**; another source gives a 3–5 mm band [R4§3, R5§3, R3§1] | We report both bands: 4 ± 1 (strict) and 4 ± 2 (DIN as quoted) |
| Spacer nibs | real joints end up ~0.5–1 mm wider than the nib gap | so nibs alone don't give exactly 4 mm [R4§1] |
| Straightness of joint lines | about **± 5 mm over 4 m** if nothing is agreed | DIN gives no number; over our small area that means ≈ ± 1–2 mm |
| Height step between neighbours | **≤ 2 mm** | needs a depth camera to measure |
| Stone size tolerance | ± 2 mm length/width | already half the joint budget |
| 20×10×8 paver weight | **3.4–3.6 kg**, 50 per m² | 20×20 ≈ 7 kg (derived) — likely too heavy for a GoFa 5 with gripper |

How pros lay [R4§5]: set a right angle at a fixed start corner, stretch string lines, lay forward
**over the stones already laid**, row by row, align each stone immediately, never push stones together
into a zero joint. (Moving a stone *toward* its neighbour until the 4 mm target or a spacer is reached, as in
§4, is fine; closing the gap completely is the defect.)
Bedding, cutting, joint filling and compaction are out of scope for our demo — name them as next steps.
Running bond needs **half stones at the row ends**; use a plan that avoids them or ask for half stones [R4§2].

Note: "20×10" pavers are really 19.6×9.6 cm so that grid = 20×10 with a 4 mm joint, and so that
herringbone closes up (long side = 2 × short side + joint) [R4§1].

**So what:** our accuracy target is "4 ± 1 mm joints, straight lines, no steps > 2 mm" — numbers we can
measure with a camera and put on a slide.

---

## 2. Prior art: who already lays pavers with machines

**Terms used:** *clamp machine* — lifts a whole pre-arranged layer of ~0.6–1.5 m² at once;
*stone-by-stone* — one stone per pick.

| System | What it is | Speed | Accuracy |
|---|---|---|---|
| Optimas PaveJet S24 | clamp machine, operator-driven | > 1,000 m²/day (vendor) | none published |
| Tiger-Stone | gantry; humans arrange, gravity sets | 300–500 m²/day (vendor) | none published |
| Vacuum lifters (Optimas, Probst) | operator places stone groups | ~220–370 m²/day (Optimas, dealer claim; no Probst figure) | none published |
| Robostreet Streetwise 1200 (~2006) | tracked arm, stone by stone | ~1,200 stones/h (claim) | "mm-level" (claim); no sign it reached market |
| ETH In situ Fabricator | mobile bricklaying robot | — | **7 mm max** over a 6.5 m wall |
| Technion tile setter (2003) | arm + camera + laser lines | — | **0.2 mm, 0.3°** (lab) |
| Spot bricklaying (2026) | legged robot + AprilTags only | — | RMSE **27.7 mm / 2.06°** |
| Paving 4.0 (HTWG/OTH, ongoing) | camera checks human laying vs. plan | — | "cm range"; fails on rotated stones |

Sources and more systems in [R1§1–2].

**Lessons that apply directly** [R1§3]:
- Global localisation alone gives cm; every mm-level system corrects **locally** — against one fixed
  reference (ETH) or against neighbouring stones (Technion).
- **Yaw (rotation) is the hardest error**; it failed Technion's target and breaks Paving 4.0.
- **Where the stone sits in the gripper is unknown** — measure it before placing.
- The **first row/column is the reference**; a wrong first stone ruins the field.
- Vision fails on unseen colours and light — test on the real stones under hall lighting early.

**So what:** we found no product *on the market today* that lays pavers stone by stone (Streetwise did
around 2006 but apparently never sold; a Penta Automazioni demo is unverified). Our pitch is not speed
(clamp machines do > 1,000 m²/day) but **any pattern from a file, per-stone correction, and an automatic quality report** — the things
clamp machines are bad at [R1 Impl. 9, R4§7].

---

## 3. Hardware and ROS 2 architecture

**Terms used:** *OmniCore C30* — the GoFa's controller box (24 kg, needs mains AC);
*RWS* — ABB's REST web interface to the controller; *EGM* — ABB's real-time motion-streaming interface
(paid option); *RAPID* — ABB's robot programming language; *namespace* — topic prefix such as `/a200_0000/`.

### Specs that constrain us [R2§1, R2§3]

| | GoFa 5 | GoFa 10 | GoFa 12 | Husky A200 |
|---|---|---|---|---|
| Payload | 5 kg | 10 kg | 12 kg | 75 kg flat / 20 kg all-terrain |
| Reach (flange) | 1050 mm | 1620 mm | 1370 mm | top speed 1.0 m/s |
| Weight | 28 kg | 51 kg | 48 kg | base 50 kg; no IMU by default |
| Repeatability | 0.02 mm | 0.02 mm | 0.02 mm | skid-steer odometry ~1–2 % drift [R3§2] |

- **Mass budget:** GoFa 5 + controller = 52 kg (fits); GoFa 10 + controller = 75 kg = the Husky's whole
  payload. So probably GoFa 5 on board, or a bigger GoFa with the controller tethered off-board (guess).
- **Gripper budget:** on a GoFa 5, a 3.5 kg stone leaves ~1.5 kg for the gripper — tight.
- **Tipping:** heavy arm high on a 550 mm track; park before moving the arm, lay to the front/rear,
  never drive with the arm out [R2§6].
- **Power:** the controller needs 100–230 V AC; the Husky is 24 V → inverter or tether. Ask.

### Arm driver — the main software risk [R2§2]
- The mainstream ROS 2 driver (PickNik `abb_ros2`) **does not support RobotWare 7 / OmniCore, i.e. not the GoFa**.
- Only tiny community forks exist (TW-Robotics ABB_Gofa_ROS2_TW — "tested on Jazzy", unverified).
- EGM streaming needs a paid RobotWare option.
- **Robust fallback:** a Python RWS 2 client (the `Mesh-ch/abb_robot_client` fork claims RobotWare 7 support;
  the upstream rpiRobotics version says RobotWare 7 is *not* supported — test before relying on it) that
  writes targets and runs a RAPID routine (`MoveL` + `SetDO` for the gripper). No license, no real-time
  networking; enough for straight-line pick and place.
- Use MoveIt 2 / EGM **only if the base repo gives it to us working**.

### Husky in ROS 2 [R2§3]
Everything comes from `robot.yaml` (clearpath_config). Topics are namespaced: `cmd_vel`
(`TwistStamped` on Jazzy), `platform/odom`, `platform/odom/filtered`. Nav2 demos and a Gazebo sim
(`clearpath_gz`) exist. Clearpath's manipulator config supports Franka, Kinova and UR only — the GoFa
must be added separately unless the organisers did it.

### Proposed node layout (adapt to the base repo)
```
laying plan (JSON/DXF) ─► plan_loader ─► stone queue (poses in "site" frame)
                                           │
task_manager (state machine: DRIVE → RELOCALISE → PICK → CHECK GRASP → PLACE → MEASURE → CORRECT)
   │ cmd_vel / Nav2          │ PlaceStone(pose) action          │
   ▼                         ▼                                  ▼
 Husky driver            arm_bridge ─RWS2─► GoFa (RAPID)     vision: tag_localiser, stone_detector, joint_checker
                                                              │
                                     qa_report + dashboard ◄──┘     ros2 bag ─► LeRobot dataset
```
One TF tree `map → odom → base_link → gofa_base → tool0 → camera / gripper_tcp`, plus a `site` frame
anchored to fiducials. Hide the arm behind one `PlaceStone(pose)` interface so sim/real and RWS/EGM swap [R2§5].

**So what:** the arm is precise; the rover, the driver and the mass budget are the risks. Settle the
driver question on Friday evening.

---

## 4. Localisation and placement accuracy — options compared

**Terms used:** *fiducial / AprilTag / ArUco* — printed square markers a camera can locate in 3D;
*eye-in-hand* — camera mounted on the arm; *hand-eye calibration* — finding the exact camera-to-gripper offset;
*look-then-move* — measure, move, measure again (not continuous servoing).

| Method | Expected accuracy | Effort | Verdict |
|---|---|---|---|
| Wheel odometry (+ IMU) | 1–2 % of distance; worse in turns | none | coarse driving only |
| Lidar SLAM | cm (no primary figure) | medium | skip — flat bedding area has no features |
| Total station | system ±3 cm avg (ISARC 2019) | high | skip |
| AprilTags seen from the base, far | ~1 cm, much worse at oblique angles | low–med | not enough alone |
| AprilTags seen **close and square** by the wrist camera | mm possible (unverified for us) | low | **use at every stop** |
| **Place relative to laid neighbours** (wrist camera on their edges) | ~1 mm (estimate) | medium | **core method** |
| Push against neighbour / spacer | joint = spacer size | low if stones have nibs | bonus; no true force control on GoFa |

Source: [R3§2]. Force control on the GoFa: it has joint torque sensing, but ABB's force-control option
expects a separate sensor and users report it failing — plan for slow approach + contact stop at most [R3§2].

**Recommended pipeline** (ranked by accuracy per effort) [R3§6, R1 Impl.]:
1. Physical reference edge + 3–4 AprilTags on rigid plates beside the field = the plan's origin.
2. Drive on odometry to a few pre-planned stops; never trust odometry for placement.
3. At each stop, the wrist camera looks close and square at 2+ tags → rover pose in the site frame.
   Always re-anchor to the **same** tags, never to the previous stop.
4. After picking, one top-down image of the stone → correct grasp offset and **yaw**.
5. Place relative to the edges of laid neighbours; plan only says which neighbour and the 4 mm joint.
6. Measure; if outside tolerance, correct — at most 1–2 times per stone. Re-anchor to tags every row.
7. The first stone is a careful, possibly human-confirmed setup step; say so honestly.

**Day-1 must-do:** camera intrinsics with a ChArUco board, then hand-eye calibration
(`cv2.calibrateHandEye` or easy_handeye2). Measure printed tag size with calipers. Everything depends on this [R3§3].

**So what:** we don't need a precise rover; we need a well-calibrated wrist camera and a laying order
where every new stone has neighbours to look at.

---

## 5. Gripper choice

| Option | Pros | Cons |
|---|---|---|
| Electric vacuum (e.g. OnRobot VGP20) | no compressor; picks from the top, no clearance needed | porous/dusty concrete leaks; weight vs. 5 kg payload unchecked |
| Pneumatic vacuum (Schmalz type) | strong | needs compressed air — the rover has none |
| Parallel clamp on the long sides | works on any texture; centres the stone in one axis | jaws need clearance next to laid stones → place with offset, then push |

Wiring: GoFa tool-flange M8 port (24 V, 2–3 A — sources conflict, up to 4 digital signals), switched
from RAPID (`SetDO`) or RWS. A 20×10×8 stone is ~8 cm high and 10 cm wide, matching a hand's grip width [R2§4, R4§4].

**So what:** we likely get whatever the organisers mount. If we have a choice: vacuum with foam cups if
it holds the real stones, otherwise a thin-jaw clamp. Test on real stones in the first hours.

---

## 6. Joint and alignment QA metrics (deliverable: "check of joints")

From top-down wrist images rectified to millimetres (camera pose + ground plane), fit stone edges with
OpenCV line fitting and compare with the plan [R3§4, R3§7]:

| Metric | Definition |
|---|---|
| Joint width mean / std / min / max (mm) | perpendicular distance between facing edges, sampled along each joint |
| % of joint samples within 3–5 mm (and 4 ± 1 mm) | vs. the trade target |
| Joint-line straightness | RMS and max deviation of each continuous joint from a fitted line (mm, mm/m) |
| Stone yaw error (°) and position error (mm) | per stone vs. plan; drift along each row |
| Height step (mm) | optional, needs a depth camera |
| Corrections per stone, human interventions | autonomy |
| s/stone, m²/h | from timestamps |

Present it as a **plan-vs-as-laid overlay** with joints coloured green/amber/red, a histogram of joint
widths and a one-line pass/fail summary; export HTML/PDF + CSV. **Check 3–5 joints with a feeler gauge
and show "camera vs. gauge"** — that table makes the claim credible. Develop it first against the sim's
ground-truth poses.

**So what:** the QA report is cheap (OpenCV + a homography), hits a deliverable and the top jury
criterion, and is the same data as the dataset.

---

## 7. Jury criteria → live KPIs

| Criterion | KPI on the dashboard | Target statement |
|---|---|---|
| Laying accuracy | per-stone mm/° error; joint width stats; % joints in tolerance | "x % of joints within 4 ± 1 mm (y % within DIN's 4 ± 2 mm)" |
| Degree of autonomy | interventions (logged as events); one command from plan to field | "1 command, 0 touches for N stones" |
| Area per time | s/stone split into drive / pick / correct / place; m²/h | honest; show improvement between runs |
| Flexibility of patterns | number of patterns laid from the same code; plan swap live | "running bond, herringbone 90°, basket weave — same code" |

Source: [R5§3]. Gain speed by laying everything within reach before each base move and by measuring
while the arm moves, not by moving faster [R1 Impl. 8]. Our own unsourced estimate: 15–40 s per stone.

**So what:** with up to three teams on identical hardware, reliability and honest numbers on screen are
the differentiator [R5§2].

---

## 8. Open dataset plan (Hugging Face / LeRobot)

**Terms used:** *LeRobot v3* — Hugging Face's dataset format for robot recordings (Parquet tables + MP4
videos); *episode* — one recorded task, here one stone; *rosbag / MCAP* — ROS 2 recording files.

- Record everything with `ros2 bag` from the first run [R2 Impl. 6, R5§4].
- Convert with **our own ~100-line script** (read bag with `rosbags`/`rosbag2_py`, resample to 10–30 Hz,
  `LeRobotDataset.create → add_frame → save_episode → finalize → push_to_hub`). `finalize()` is mandatory.
  Community converters (rosetta, OpenTau, NVIDIA MCAP converter, Forge) are backups.
- Per episode (= one stone): arm joints + gripper state, Husky pose, commanded targets, wrist + overview
  video, plus our own columns: planned pose, measured pose, mm/° error, joint widths, phase, intervention flag, sim/real flag.
- Also upload raw bags, laying plans and the final top-down mosaic. Dataset card: robot, sensors,
  calibration, how errors were measured, known issues, licence (check organiser rules).
- **Push a tiny test dataset on day 1** so the format is proven early.
- We found no public paver-laying dataset — say "we found none", not "first ever" [R5§4].

---

## 9. Pitch angles for Schlun Bau

**Who they are (likely):** SCHLUN Baugruppe, Gangelt near Aachen — third-generation family firm,
civil works, building, renovation, project development, 200–499 employees, no visible robotics activity
[R1§4, R5§1]. "CTRL" is likely RWTH's Construction Technology and Robotics Laboratory (unconfirmed) —
an academic jury values method and data.

**Sourced pain points** [R5§5]:
- Knee osteoarthritis is a recognised occupational disease for pavers (DGUV BK 2112: ≥ 13,000 hours kneeling).
- BG BAU lifting guidance: regular lifting > 2 h/day → about 12–13 kg max per load.
- **Verify before using:** BG BAU's "24 % musculoskeletal" figure for road builders (from a search
  snippet) and whether paving is on Germany's shortage-occupation list (only the totals 163 / 157 are confirmed).

**5-minute structure:** hook (kneeling paver + BK 2112) → problem → **live demo, plan file → one command
→ robot lays, dashboard counts** → honest KPI table + dataset QR → business path → ask.

**Business path:** not replacing clamp machines on big areas; a cobot for patterns, edges, small inner-city
and renovation areas, plus automatic as-built quality documentation for the client. Ask: "one pilot area on
a Schlun site". Likely concerns to pre-empt: quality vs. standard, crew health, setup time, dirt/weather,
safety near workers, payback [R5§5].

---

## 10. 48-hour execution plan and risk register

**Principle:** get a crude end-to-end chain working first (plan → one stone picked → placed →
measured, in sim), then improve the weakest stage. Recording always on. Feature freeze at H34 (see table).
Rehearse the demo ≥ 3 times [R5§6]. Before the event: read the community GoFa driver fork and the RWS 2
Python client in a personal folder, and practise `robot.yaml` / `clearpath_gz` basics — no installs on
the shared checkout without asking [R2 Impl. 5].

| When | Goal |
|---|---|
| Fri evening | Ask the §11 questions; read the starter repo; assign roles |
| H0–H3 | Starter repo + sim run for everyone; agree plan format; bag recording on |
| H3–H8 | Crude end-to-end chain in sim: plan → pick 1 stone → place → measure |
| H8–H12 | Multi-stone loop, running bond; dashboard v0 |
| H12–H16 | Real robot: camera + hand-eye calibration; first real stone |
| H16–H20 | Sleep in shifts; long sim runs feed the dataset |
| H20–H28 | Correction loop, 2nd/3rd pattern, rover repositioning if time |
| H28–H34 | **Record demo video** of the best run; push dataset; README |
| H34–H40 | Feature freeze; pitch, one-pager, rehearse ×3 |
| H40–H48 | Bug fixes only; final rehearsal on the real setup |

Roles (3–5 people): integrator/state machine · arm & gripper · perception & QA · data/dataset/dashboard ·
pitch/video (also time-keeper and risk owner).

| Risk | Mitigation |
|---|---|
| Starter repo / sim doesn't run on our machines (likely) | set up on day 0; one shared working environment on the host laptop |
| Safety: heavy mobile robot near people | use the SafeMove collaborative config; keep Husky and controller e-stops reachable [R2§6] |
| No working GoFa ROS 2 driver | Python RWS 2 + RAPID fallback; `PlaceStone` interface hides it |
| Payload / tipping | confirm variant; stones on a separate pallet; park before arm moves |
| Camera calibration off → mm numbers meaningless | ChArUco + hand-eye on day 1; feeler-gauge check |
| Rover driving ruins accuracy | lay from one stop first; re-anchor to the same tags; driving is a bonus |
| Real-robot time shared with 2 teams | everything works in sim first; scripts ready before each slot |
| Vision fails on real stones / lighting | test real stones early; diffuse light |
| Live demo fails | recorded run + KPI screenshot (if rules allow) |
| Dataset format trouble at the end | push a test dataset on day 1 |
| Scope creep (learned policies, fancy patterns) | scripted pick-and-place; patterns as data |

---

## 11. Questions for Friday's presentation

1. GoFa variant; controller on board or tethered; power; RobotWare version; EGM licensed?
2. Arm driver in the base repo (ROS 2 distro, MoveIt or RWS); is the sim `clearpath_gz`?
3. Gripper type and mass; camera(s) and mounting.
4. Stone size, weight, spacer nibs; is there a fixed reference edge; bedding provided?
5. Laying-plan format; joint width in the plan.
6. How each criterion is weighted and measured; live demo in sim, real or both; is a backup video allowed?
7. Who from Schlun Bau is on the jury; dataset licence rules.

---

## Glossary

| Term | Meaning |
|---|---|
| AprilTag / ArUco / ChArUco | printed markers a camera can locate; ChArUco = chessboard + markers, for calibration |
| Basket weave (Parkettverband) | pairs of stones alternating 0°/90° |
| Bedding (Bettung) | 3–4 cm sand/grit layer the stones sit on |
| EGM | ABB Externally Guided Motion — real-time streaming of robot targets (paid option) |
| Hand-eye calibration | finding the exact transform between camera and gripper |
| Herringbone (Fischgrät / Ellenbogen) | stones alternating 0°/90° in a zig-zag; 45° variant is hardest |
| Homography | mapping from image pixels to a flat surface in mm |
| LeRobot | Hugging Face library and dataset format for robot data |
| OmniCore C30 | GoFa's controller (24 kg, mains power) |
| RAPID | ABB's robot programming language (`MoveL`, `SetDO`) |
| Running bond (Läuferverband) | rows offset by half a stone; the default pattern |
| RWS | ABB Robot Web Services — REST/HTTPS interface to the controller |
| Stack bond (Kreuzfuge) | plain grid, joints continuous both ways |
| TF | ROS's tree of coordinate frames |
| Yaw | rotation of a stone about the vertical axis |
