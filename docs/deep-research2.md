<!-- ERC Deep Research run 28fddd47-b4aa-45d4-b936-ee2d69b6bb89 (NotebookLM + Claude), finished 2026-11-27. Final report.md copied verbatim. Compare with docs/deep-research1.md (Claude web research run). -->

# Robotic Paving Challenge (Schlun Bau / CTRL.evOP): Research Report for Our Team

**Date:** 2026-11-27 · **Audience:** our hackathon team (software engineers, robotics and paving beginners) · **Status:** internal only

## How to read this report

The evidence base is thin. Almost nothing about our exact hardware, the jury or the partner could be verified. Every statement carries one of these labels:

- **[Tier A]** A page was fetched and read in full. Most Tier A pages are still secondary (trade, publisher or community pages). No standard text and no manufacturer datasheet was read.
- **[Tier B – lead]** Search snippet, reseller page or unopened source. Use it to decide what to ask or measure, not as a fact.
- **[Assumption]** Our own proposed target or design choice. It is not a finding.
- **[web-gap]** Nothing usable was found.

No claim comes from `[web-fallback]` (NotebookLM was available). No claim is labelled `[web-gapfill]`; all supplementary material is Tier B lead. Several NotebookLM briefings repeated the same few secondary sources (Forum Verlag, Yörük, Klostermann, a Berlin guideline). That repetition is not corroboration.

---

## 1. Executive summary: what to build to win

**Recommended approach.** This follows from the evidence plus our own reasoning. It has not been tested on our hardware.

1. **Drive, stop, then place.** Never move base and arm at the same time [Assumption A7]. The only ROS 2 whole-body planning source says it requires a holonomic base and lists differential-drive support as "Planned" ([MoveIt Pro docs](https://docs.picknik.ai/how_to/mobile_navigation/mobile_base_support/), [Tier A]). That page names the Husky A300, not the A200, so it does not prove anything about our rig.
2. **Place relative to what is already laid, not to a global map.** The one primary mobile-manipulator construction paper we read reports 7.0–32.9 mm mean *absolute* error but 3.3–5.9 mm mean *relative* error ([Gawel et al., arXiv 1912.01870](https://arxiv.org/html/1912.01870), 2019, [Tier A]). This is a design inference from those numbers, not a result for our hardware.
3. **Use an eye-in-hand camera correction loop** for the last few millimetres. Use fiducials (ArUco/AprilTag) only as a coarse reference. Lab residuals for fiducials are about 0.7–3 mm ([Tier B – lead]). **Do not claim sub-millimetre accuracy.** Measure the achieved accuracy with calipers or feeler gauges and report what we measured [Assumption A3].
4. **Make the QA measurement our selling point.** Measure joint width and height step automatically after each stone, and compare against the DIN 18318 values (section 2). A jury trusts a live, honest error readout more than a claimed number.
5. **Test the gripper on the organisers' actual stones early.** Vacuum on porous concrete can leak, so a mechanical fallback must be ready (section 6).
6. **Record the open dataset from the first run.** Use ROS 2 bags, convert them to LeRobot v3 and push to Hugging Face. Test the converter on a small bag in the first hours (section 9).
7. **Scope for reliability.** A small, repeatable pattern that works 10 times in a row beats an ambitious pattern that works once. This is advice. We found no hackathon-winner evidence ([web-gap]).

**Biggest unknowns to resolve in the first hour with the organisers:**

- Which GoFa variant, which driver and ROS 2 image are provided.
- Paver size and weight, and the ground the Husky runs on.
- Jury criteria weights, the tolerance in the brief, and the simulator interface.

---

## 2. Paving basics for software people

### 2.1 What the evidence supports

**DIN 18318** is the German contract standard (ATV in the VOB) for paving and slab surfaces. The only sources read are secondary summaries of the 2019-09 edition. The standard text itself was not read. Treat values as "reported by", and confirm with Schlun Bau or the brief.

| Quantity | Reported value | Source |
|---|---|---|
| Joint width, unbound concrete pavers up to 100 mm thick | **4 mm ±2 mm** | [Forum Verlag](https://www.forum-verlag.com/fachwissen/bau-und-gebaeudemanagement/din-18318/) (date not shown) and [Neue Landschaft](https://neuelandschaft.de/artikel/atv-din-18318-pflasterdecken-und-plattenbelaege-einfassungen-weitreichend-ueberarbeitet-neue-regeln-fuer-den-pflasterbau-7038) (September 2019) [Tier A]. Two independent pages agree. |
| Joint width, thicker pavers | 6 mm ±3 mm | Forum Verlag only [Tier A] |
| Joint width, bound paving | 10 ±5 mm, or 15 ±5 mm for split-face natural stone or plates of 600 mm and above | Neue Landschaft [Tier A] |
| Height step between neighbouring stones | ≤2 mm (5 mm for split or rough stone) | Forum Verlag only [Tier A] |
| Finished height above edge restraints | 7 mm ±3 mm | Forum Verlag only [Tier A] |
| Bedding (sand/grit layer) thickness, unbound | 40 mm ±10 mm | Forum Verlag, Neue Landschaft, and the [Yörük Bau explainer](https://yoeruek-bau.com/ratgeber/din-18318-pflaster) (date not shown) [Tier A] |
| Slope | At least 1.5% (walkable) and at least 2% (trafficked), practical tolerance ±0.4% | Forum Verlag [Tier A]; Yörük partly agrees (1.5% walkways, 2–3% ±0.4% trafficked) |

### 2.2 Disputed or unverified, so do not quote it

- **ZTV Pflaster-StB 20 joint width.** A tender-recommendation snippet says 4±2 mm for pavers up to 100 mm ([braun-steine](https://www.braun-steine.de/WORD-dateien/Ausschreibungsempfehlungen/TEGULA/Ausschreibungsempfehlung_TEGULA_7cm.docx), [Tier B – lead]). Claims of "±1 mm" or "3–5 mm" circulating in briefings are unconfirmed and contradicted. See the disputed register (section 13).
- **Evenness limits, joint alignment over 4 m, kerb overstand variants, Austrian and Swiss (SN 640 480) values.** The sources conflict and no primary text was read. We therefore have **no verified alignment or evenness tolerance** beyond the DIN 18318 values above.
- **Better sources to open if time allows:** [SLG Technisches Handbuch (June 2024)](https://www.kronimus.de/app/uploads/2024/07/SLG_Technisches_Handbuch_Juni2024.pdf) and the [Brandenburg ZTV Pflaster-StB 20 page](https://bravors.brandenburg.de/verwaltungsvorschriften/ztv_pflaster_stb_20). Neither was opened.

### 2.3 Patterns and laying order

- **Patterns.** We found no verified source on pattern geometry (stretcher/running bond, herringbone, etc.). Use the brief's patterns. Treat any pattern flexibility as software: a digital plan of stone positions and orientations, which is our design.
- **Laying order.** Common practice, which trade guidance and the NotebookLM material suggest, is to lay away from the prepared bed and not drive over the screeded bed. The citations behind this (Klostermann, Rinn, Godelmann guides) were not opened. It is a plausible practice to confirm with Schlun Bau [Tier B – lead].
- **Out of scope:** compaction and joint filling (mention only).

### 2.4 Plain-language glossary of the key rules

- **Joint (Fuge):** the gap between stones. We want it near 4 mm, within about 2–6 mm [Assumption A1].
- **Height step (Höhenversatz):** how much one stone sits higher than its neighbour. Target ≤2 mm [Assumption A2].
- **Bedding (Bettung):** the sand/grit layer under the stones, 40±10 mm.

---

## 3. Prior art: machine and robotic paving

All figures here are **manufacturer claims from snippets** [Tier B – lead]. No accuracy data was found for any paving robot.

| System | Reported | Source |
|---|---|---|
| Tiger-Stone | 300 m²/day with 2 operator/feeders, up to 500 m² per brochure | [Civil Engineer](https://thecivilengineer.org/news/a-paving-machine-makes-laying-brick-roads-as-easy-as-it-gets); [brochure](https://www.bygma.dk/globalassets/proff/inspirationssider/brolaeggermaskine_tigerstone_vanku/tigerstone-brochure-en.pdf) (text unreadable) |
| Optimas PaveJet S24 / S19 | more than 1,000 m²/day at a 20 s cycle | [brochure](https://optimas.de/media/ec/79/57/1752745822/Prospekt%20PaveJet%20S24.pdf) |
| Optimas Pacer P22 | more than 800 m²/day at a 30 s cycle | same brochure |
| Probst | Hydraulic placing clamp for excavators or wheel loaders, up to 750 kg depending on model | [Landwirt.com listing](https://www.landwirt.com/en/heavy-equipment-construction-machines/cobblestone-layers/probst) |

- **Reading (inference):** these machines lay whole layers per cycle. A single-stone cobot cannot compete on m²/h. We should pitch **accuracy, pattern flexibility and autonomy**, and report area per time honestly.
- **Research state in DACH:** the [OTH Regensburg "Paving 4.0" page](https://www.oth-regensburg.de/en/discover/the-ai-knew-nothing-of-paving-stones) (date not shown) reports camera-based placement feedback with "tolerances in the centimetre range" in lab tests. It is part of the Interreg WALZ 4.0 project. It is a snippet-level lead, but it suggests that mm-level placement would beat the current research baseline [Tier B – lead].
- **Not verified:** ETH HEAP ([ETH news, Nov 2023](https://ethz.ch/en/news-and-events/eth-news/news/2023/11/autonomous-excavator-constructs-a-six-metre-high-dry-stone-wall.html); [paper](https://ar5iv.labs.arxiv.org/html/2106.05059)) was imported but not opened. It is an excavator stacking dry-stone walls, only loosely analogous. Nothing was verified for Rebartek, SAM, Hadrian X or tiling robots [web-gap].

---

## 4. Hardware and ROS 2 architecture (GoFa + Husky)

### 4.1 What is known about the drivers

| Item | Finding | Source |
|---|---|---|
| `abb_ros2` (PickNik) | Uses EGM (`abb_hardware_interface`, `abb_libegm`) and RWS (`abb_rws_client`). As of March 2022 only the IRB1200-5-0.9 had a robot description and config. The fetched text does not mention GoFa or OmniCore. No Humble or Jazzy branch is named; a `rolling` branch appeared. | [README](https://github.com/PickNikRobotics/abb_ros2) [Tier A] |
| `abb_ros2` issue #25 (OmniCore / RobotWare 7) | June–July 2022: EGM "should function fine" on OmniCore, RWS "may not work". May 2023: the issue author reported working around RWS by hardcoding the robot configuration. January 2024: a pull request to remove the hardcoding was opened and the issue marked completed. December 2024: a community `abb_librws2` was announced; repository access was restricted on 4 Feb 2025. September 2025: a new inquiry about RWS 2.0 support for GoFa on OmniCore. **Conclusion: community evidence only, with OmniCore/GoFa support unresolved.** | [issue #25](https://github.com/PickNikRobotics/abb_ros2/issues/25) [Tier A] |
| `abb_egm_driver` (UC3M) | ROS 2 driver for OmniCore (RobotWare 7.x) with joint, pose and path-correction modes. Ships a CRB 15000-5 configuration. Defaults: `command_period` 4 ms (24 ms in correction mode), `smooth_factor` 0.2, `max_lin_velocity` 250 mm/s, UDP port 6510. | [README](https://github.com/roboticslab-uc3m/abb_egm_driver) [Tier A] |
| JOiiNT-LAB `abb_wrapper` | EGM motion control, tools and RViz for the GoFa (2022-01-28). The ROS version and RWS support are not stated. | [page](https://www.joiintlab.com/abb-gofa-ros-node-open-source-release/) [Tier A] |
| TW Robotics GoFa package | README confirms ROS 2 Jazzy and a CRB15000 package. Says nothing on RobotWare or MoveIt. | [repo](https://github.com/TW-Robotics/ABB_Gofa_ROS2_TW) [Tier A] |
| Known `abb_ros2` bugs | Arm jumping to zero when `ros2_control` starts, and EGM tracking and backlash. GoFa not mentioned. | [Open Robotics Discourse](https://discourse.openrobotics.org/t/further-development-of-the-ros-2-abb-driver/40745) [Tier A] |

**Implication.** The most relevant GoFa-specific candidates are `abb_egm_driver` (UC3M, CRB 15000-5 config) and the TW Robotics Jazzy package. The README-level evidence does not prove any of them works on our controller. The first task is to ask which driver the organisers provide. If none is supplied, expect to spend time on a robot description and driver bring-up. Test that before anything else.

### 4.2 Hardware limits (all planning inputs, to be confirmed by datasheet)

- **GoFa family (ABB Robotics One page, date not shown):** repeatability 0.02 mm, TCP speed up to 2.2 m/s, path accuracy 0.03 mm with the Ultra Accuracy option, reach "up to 1.62 m" for the family. No weights. Per-variant reach in the briefings conflicts with this ([GoFa CRB 15000 Family](https://one.robotics.abb.com/en/robots/p/GoFa-CRB-15000)) [Tier A].
  - **Do not treat arm repeatability as placement accuracy.** The mobile base, calibration and camera dominate the error.
- **GoFa 5 (CRB 15000-5/0.95), snippets and reseller pages:** about 28 kg, 0.95 m reach, 5 kg payload, IP54. An 18 kg figure appears only in one ABB configuration sheet and some distributor listings. Controller weight is reported inconsistently: 22–29 kg in some sources, 12 kg in another. See the [ABB GoFa 10 & 12 datasheet](https://library.e.abb.com/public/aee0753e17a34985b6230dca80b1895a/9370_GoFa%2010&12_Datasheet_digital_v2.pdf) (not opened) [Tier B – lead].
- **Husky A200 ([Clearpath manual](https://docs.clearpathrobotics.com/docs_robots/outdoor_robots/husky/a200/user_manual_husky/), date not shown), snippet-level:** 75 kg maximum payload, 20 kg recommended for all-terrain use, 50 kg weight, 990×670×390 mm, 1 m/s, 24 V lead-acid battery, about 3 h runtime. A [reseller page](https://therobotshq.com/products/clearpath-robotics-husky-a200/) agrees on 75 kg and 1 m/s [Tier B – lead].
  - **Check:** if 20 kg is the right figure for our ground, an arm of about 28 kg plus controller, tool and paver exceeds it. Ask whether the rig is already integrated and on what surface it runs.
  - Clearpath ROS 2 and Nav2 configuration for the A200 were not retrieved [web-gap].

### 4.3 Proposed ROS 2 architecture [Assumption: our design, not from a source]

A deliberately simple, state-machine-driven design:

1. **Plan node:** reads the digital paving plan (stone ID, target pose in a site frame, pattern).
2. **Task state machine** (Python, e.g. BehaviorTree or a plain state machine): pick, move, verify, place, QA.
3. **Base:** drive to a stop pose near the next stones, then hold still. Nav2 can be used if the organiser setup supports it, otherwise simple velocity commands plus camera feedback.
4. **Arm:** MoveIt 2 for collision-aware moves to pre-pose. Streaming or small relative corrections go through the driver's correction mode (see 4.1).
5. **Perception node (OpenCV):** detects reference markers and the previous stone's edges, and computes the correction.
6. **QA node:** measures joint width and height step after placement (section 7) and publishes a live metric topic for the dashboard.
7. **Recorder:** `ros2 bag record` (MCAP), with a metadata file giving the task name per episode (section 9).

**Risks specific to this design:** the driver may not support our controller (4.1); MoveIt 2 whole-body motion is not available for differential drive (section 1); and the simulator interface is unknown [web-gap]. Test the arm and base in the organisers' simulator first.

---

## 5. Localisation and placement accuracy: options compared

Accuracy numbers below are bounds for expectation only.

| Option | What it does | Evidence | Effort | Verdict for 48 h |
|---|---|---|---|---|
| A. Base odometry/Nav2 only | Trust the drifting wheel base | None found | Low | Not enough alone; the base drifts. |
| B. Fiducials (ArUco/AprilTag) on the site | Gives the camera a fixed reference to correct against | Lab hand-eye residual 0.68 mm / 0.27° for a new marker type ([BlobBoards, arXiv 2608.28830](https://arxiv.org/pdf/2608.28830)); 2.54 mm / 0.43° for AprilTag and 2.81 mm / 1.89° for ArUco ([PMC6960891](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6960891/)). Snippet-only lab results [Tier B – lead]. | Low–medium | **Good first step.** Plan for roughly mm-level residuals, to be measured. |
| C. Eye-in-hand camera correction | Look at the target area from the arm, compute the offset, correct | No applicable peer-reviewed number for our setup [web-gap] | Medium | **Core of the approach.** |
| D. Place relative to the previous stone | Align the new stone to the already laid neighbour | Gawel: relative error 3.3–5.9 mm vs absolute 7.0–32.9 mm (LiDAR ICP plus laser distance sensors; no AprilTags) [Tier A] | Medium | **Recommended.** Joints stay consistent even if the global position drifts. |
| E. Contact/force alignment | Push stone against its neighbour and let contact align it | No evidence found; no force figures sourced [Assumption A4: tune empirically] | Medium–high | Optional stretch goal; adds risk. |
| F. LiDAR/ICP plus laser distance sensors | As in Gawel | Same paper | High | Out of reach for beginners in 48 h. |

**Recommended combination (B + C + D):** coarse fiducial localisation, then camera-based relative alignment to the previous stone, then QA measurement. Expect millimetres, not sub-millimetres, and report measured numbers.

---

## 6. Gripper choice

**Evidence is thin.** Schmalz notes that vacuum lifting of porous or exposed-aggregate concrete needs a powerful blower because air leaks through the surface ([Schmalz glossary](https://www.schmalz.com/en/glossary/vacuum-lifter-concrete-slabs), snippet only [Tier B – lead]). This supports testing on the actual stones. It does not settle vacuum versus mechanical for a cobot at a 5 kg-class payload. No datasheet was found [web-gap].

**Practical guidance [Assumption]:**

- Get the stone weight first. The GoFa 5 variant is rated 5 kg payload [Tier B – lead], and the gripper's own weight counts against that.
- Ask if the organisers provide a gripper. If so, use it.
- Test any vacuum cup on a real stone's top face (smooth versus rough) before the build.
- A mechanical side-grip is more robust against surface porosity but needs clearance in the joints. This is a design trade-off, not a sourced finding.

---

## 7. Joint and alignment QA metrics

**No jury-trusted automatic measurement method was found** [web-gap]. What the evidence supports:

- The measurable quantities are defined by DIN 18318 (section 2): joint width, height step between neighbours, finished height above edging, bedding thickness.
- Camera accuracy for joint measurement is unproven (see section 5 leads).

**Proposed QA design [Assumption]:**

1. After each placement, image the new stone and its neighbours from above. Detect edges (OpenCV) and compute **joint width** at several points along the edge. Compare against 4 mm with a 2–6 mm acceptance band (A1).
2. Compute **stone position error** against the digital plan.
3. **Height step** needs depth or contact sensing. If we have no depth sensing, measure it manually with a feeler gauge or straight edge as ground truth and say so. Target ≤2 mm (A2).
4. **Validate the camera against calipers or feeler gauges** on a sample of joints, and show our measurement error openly. This is what makes the metric credible to a jury.
5. Show a live overlay and a running table: per-stone joint width, offset, pass/fail.

---

## 8. Jury criteria mapped to live KPIs

The plan states four criteria: laying accuracy, autonomy, area per time, pattern flexibility. **Weights, scoring method and exact definitions are unknown** [web-gap]. Ask the organisers. These KPIs are proposals [Assumption].

| Jury criterion | Live KPI | How to measure |
|---|---|---|
| Laying accuracy | Position error vs plan (mm); joint width mean, spread and share inside 2–6 mm; height step | QA node plus manual calipers on a sample |
| Autonomy | Number of human interventions per run; share of stones placed without touch | Operator log and state-machine counter |
| Area per time | Stones/min and m²/h, measured over a full run including driving | Timestamped state machine. Set the target after the first measured cycle (A5); do not promise throughput from vendor figures |
| Pattern flexibility | Number of distinct patterns laid from different digital plans without code changes | Plan files; demo two patterns if reliable |

**Hackathon strategy (advice, no evidence found [web-gap]):** keep scope small, rehearse the demo repeatedly, have a recorded backup video, and show the KPIs on screen live. Ask early about hardware access time and simulator rules.

---

## 9. Open dataset plan (Hugging Face / LeRobot)

**Supported by official docs** ([LeRobotDataset v3.0](https://huggingface.co/docs/lerobot/lerobot-dataset-v3), date not shown [Tier A]):

- Tabular data is Parquet in `data/`. Videos are MP4 shards in `videos/`, with many episodes per file.
- Metadata is in `meta/` (`info.json`, `stats.json`, `tasks.parquet`, `episodes/`).
- Version 3.0 ships in `lerobot >= 0.4.0`.
- **Call `dataset.finalize()` before `push_to_hub()`**, otherwise the Parquet footers are missing and files are corrupt.
- `StreamingLeRobotDataset` streams from the Hub. An optional LanceDB backend exists but is read-only, so we do not need it.
- LeRobot's core has no native rosbag2 reader (reported by NotebookLM, consistent with the docs page). A converter is needed.

**Converter leads (not verified; test one early):**

- [OpenTau ROS-to-LeRobot tutorial](https://opentau.readthedocs.io/en/stable/tutorials/ros_conversion.html): config-driven, reads `.mcap` bags with a `metadata.yaml` task name, one episode per bag, video-only image features. Third-party; LeRobot version compatibility not checked [Tier B – lead].
- [rosetta announcement (Oct 2025)](https://discourse.openrobotics.org/t/announcing-rosetta-a-ros-2-lerobot-bridge/50657) and [so101_rosbag2lerobot_dataset](https://github.com/nimiCurtis/so101_rosbag2lerobot_dataset): imported, not opened.
- [Seeed Studio tool](https://wiki.seeedstudio.com/lerobot_dataset_tool/) and [NVIDIA MCAP-to-LeRobot guide](https://docs.nvidia.com/learning/physical-ai/gr00t-e2e-workflow/latest/real-robot-workflow/real-data-export.html): found in search only.

**Plan [Assumption]:**

1. Record bags in MCAP from the first run: camera image topics, joint states, base odometry, commanded targets, QA metrics. Give each run a task name in `metadata.yaml`.
2. Convert one small bag to LeRobot v3 in the first hours, to find format and timing problems before the demo.
3. Write a dataset card: task, hardware, stone type, calibration notes, known limitations. Licence and card choices are open [web-gap]. Check with the organisers which licence the challenge expects.
4. Check that the dataset contains no personal data (faces in camera frames) before publishing.
5. Finalise and push to the Hub before the deadline, then verify it loads in a fresh environment.

Throughput or storage-saving figures from blogs were not retained.

---

## 10. Pitch angles for Schlun Bau

**No information about Schlun Bau was found** [web-gap]. Everything below is a lead, so open the originals before quoting any figure.

- **Labour shortage.** The [BIB Fachkräftesituation im Bauhauptgewerbe](https://www.bauindustrie.de/fileadmin/bauindustrie.de/Zahlen_Fakten/BrancheninfoBau/BiB_-_Fachkraeftesituation_im_Bauhauptgewerbe.pdf) and [Bauarbeitsmarkt 2026](https://www.bauindustrie.de/fileadmin/bauindustrie.de/Media/Veroeffentlichungen/Bauarbeitsmarkt2026Auszug.pdf) snippets report likely shortages at almost all levels, about a third of skilled workers retiring within five years, and 60% of firms citing the shortage as a risk. Publication dates were not shown [Tier B – lead].
- **Ergonomics.** BG BAU guidance reportedly says large-format stones above 25 kg should not be laid by hand ([Lastgewichte](https://www.bgbau.de/fileadmin/Themen/Arbeitsschutz/Ergonomisches_Arbeiten/Beurteilung_von_Lastgewichten.pdf); [heben und tragen](https://www.bgbau.de/fileadmin/Themen/Arbeitsschutz/Arbeitsschutz_organisieren/heben_und_tragen.pdf)) [Tier B – lead]. A paver of a few kilograms is not a heavy-lift case. The stronger angle is repetitive bending and kneeling, which is our inference.
- **Industry signal.** A [GaLaBau 2026 session](https://www.galabau-messe.com/en/events-programme/2026/specialist-forums/zukunftsraum/stein-auf-stein) on paving machines, complex patterns and ROI was reported for 18 September 2026 [Tier B – lead].
- **Our pitch, framed honestly (advice):** a digital plan to precisely laid stones with a live QA record, supporting complex patterns and documentation that crews can verify. Do not state payback periods, productivity multipliers or market sizes. The ones found had no primary source and were excluded (X7).

---

## 11. 48-hour execution plan and risk register

### 11.1 Plan [Assumption: our proposal]

| Phase | Goals |
|---|---|
| Hours 0–4 | Questions to organisers (section 1). Bring up the robot driver and simulator. Start recording bags. |
| Hours 4–16 | Pick and place a stone at a fixed pose. Camera calibration (hand-eye). Fiducial detection. |
| Hours 16–30 | Relative-to-previous-stone correction. QA node and live dashboard. First converted dataset episode. |
| Hours 30–40 | Full small-pattern run, KPI measurement, calibrate camera QA against calipers. |
| Hours 40–46 | Freeze features. Rehearse demo repeatedly. Record a backup video. Finalise dataset and card. |
| Hours 46–48 | Pitch. No new code. |

### 11.2 Risk register

| Risk | Why it matters (source) | Mitigation |
|---|---|---|
| Driver does not support the GoFa/OmniCore setup | Issue #25 leaves OmniCore/GoFa support unresolved; abb_ros2 README mentions only the IRB1200 [Tier A] | Ask which driver is provided on day one. Keep `abb_egm_driver` and the TW package as fallbacks. |
| Payload or tip-over from arm, tool and paver on the Husky | Husky 20 kg all-terrain figure vs ~28 kg arm [Tier B – lead] | Confirm the rig and ground with the organisers. Pick small, light stones. |
| Vacuum gripper leaks on porous stone | Schmalz note [Tier B – lead] | Test on real stones early. Keep a mechanical fallback. |
| Base drift | Gawel absolute error far larger than relative [Tier A] | Stop-then-place. Correct relative to the previous stone. |
| Claimed accuracy gets challenged | Fiducial residuals are lab results [Tier B – lead] | Report measured accuracy with calipers. Never claim sub-millimetre. |
| Tolerance confusion | Sources conflict outside DIN 18318 basics (X2, X3) | Use the brief's tolerance if given. Otherwise use 4±2 mm and say where it comes from. |
| Dataset conversion fails late | No native rosbag2 reader in LeRobot [Tier A] | Convert one small bag in the first hours. Remember `finalize()` before `push_to_hub()`. |
| Demo failure | No hackathon evidence [web-gap] | Small scope, rehearsals, backup video, one-person demo owner. |
| Safety | Organisers' rules apply [Assumption A8]; safety standards claims were excluded (X4) | Follow the organisers' safety briefing. No safety numbers from this report. |

---

## 12. Glossary

- **ArUco / AprilTag:** square printed markers a camera can find and measure the pose of.
- **Eye-in-hand:** a camera mounted on the robot arm.
- **EGM (Externally Guided Motion):** ABB's streaming interface for controlling the arm from outside.
- **RWS (Robot Web Services):** ABB's web API for controller state and files.
- **OmniCore:** ABB's newer robot controller family (RobotWare 7).
- **MoveIt 2:** the ROS 2 motion-planning framework.
- **Nav2:** the ROS 2 navigation stack for mobile robots.
- **Odometry drift:** accumulated error in wheel-based position estimates.
- **ICP:** an algorithm that aligns a point cloud with a model.
- **MCAP / rosbag2:** the ROS 2 recording format and tool.
- **LeRobot:** Hugging Face's robot-learning library and dataset format.
- **Bedding (Bettung):** the sand/grit layer under pavers.
- **Joint (Fuge):** the gap between stones.
- **DIN 18318:** the German standard for paving and slab work in contracts.
- **ZTV Pflaster-StB:** German technical contract terms for paving.
- **SLG:** a German association for paving and kerb stones.

---

## 13. Limitations, exclusions and gaps

### 13.1 Limitations

- All fetched Tier A pages are secondary, vendor or community sources, apart from the Gawel preprint, the abb_ros2 GitHub material and the LeRobot docs. No standard text or manufacturer datasheet was read.
- The ABB product page timed out in one pass, the Clearpath page returned 404 in one pass, and the SLG ZTV and M FP PDFs and the Berlin guideline PDF were unreadable.
- The independent audit re-fetched only some sources (Forum Verlag, Neue Landschaft, Gawel, issue #25). The abb_ros2 README, abb_egm_driver, JOiiNT-LAB, the Discourse thread, TW Robotics, MoveIt Pro, ABB Robotics One and the LeRobot docs were not re-verified in the audit pass.
- Tier B leads are search snippets and were not upgraded to full-text checks.
- No hackathon, jury-criteria or Schlun Bau evidence was found.
- Publication dates were mostly not shown.

### 13.2 Excluded or disputed (do not quote)

- Sub-millimetre or <1.5 mm AprilTag/eye-in-hand placement claims, and the Spot paper (arXiv 2610.27472) figures (never read) (X1).
- Joint width "8±3 mm", "ZTV ±1 mm", "3–5 mm DIN" and the Austrian and Swiss values (X2).
- Evenness, alignment-over-4 m, kerb overstand and Austrian step values (X3).
- Specific EU decisions or regulations (2026/2015, 2026/1744), DGUV Vorschrift 68, ISO 10218/15066 numbers (X4).
- Specific GoFa/Husky mass budgets, 1.27 and 1.52 m reach, C30 weight, 0.1 mm absolute accuracy as placement accuracy (X5).
- "abb_ros2 drives the GoFa", EGM at 250 or 500 Hz, port 6511, RAPID details, `moveit_servo` at 100 Hz (X6).
- Seating forces, descent speeds, cycle and throughput targets, payback and market figures (X7).
- Unrelated sources and out-of-scope content (X8, X9).
- Regulation (EU) 2023/1230 applying from 20 January 2027 is only an unverified lead and out of scope for the paving KPIs.

### 13.3 Evidence gaps (all [web-gap])

1. Primary standard texts (DIN 18318:2019-09, ZTV Pflaster-StB 20, FGSV M FP, ÖNORM B 2214, VSS SN 640 480).
2. Official ABB GoFa datasheet for the hackathon variant (weights, reach, payload, accuracy, EGM requirements).
3. Official Clearpath Husky A200 documentation (payload by terrain, ROS 2 and Nav2 setup, arm mounting, tip-over limits).
4. Which maintained driver supports the GoFa on OmniCore with Humble/Jazzy, and what the organisers provide.
5. Measured placement accuracy for eye-in-hand, fiducial and relative correction on mobile manipulators, and contact/force alignment.
6. Prior art accuracy and speed for paving, tiling and bricklaying robots.
7. Gripper choice for concrete pavers at the 5–12 kg payload class.
8. Automatic joint and alignment measurement methods a jury would trust.
9. CTRL.evOP / Schlun Bau brief: jury criteria and weights, paver size and weight, simulator interface, previous editions, what wins robotics hackathons.
10. Schlun Bau company context, and the primary DACH labour and ergonomics figures.
11. A tested rosbag2 (MCAP) to LeRobot v3 path, plus licence and dataset-card choices.
12. EUR-Lex and standards-body confirmation of Regulation (EU) 2023/1230 timing and ISO 10218:2025, only if the pitch mentions compliance.

---

## 14. Source inventory

| Source | Type | Tier | Used for |
|---|---|---|---|
| [Forum Verlag, DIN 18318](https://www.forum-verlag.com/fachwissen/bau-und-gebaeudemanagement/din-18318/) (date not shown; 2019-09 edition) | Publisher summary | A | Paving tolerances |
| [Neue Landschaft, ATV DIN 18318](https://neuelandschaft.de/artikel/atv-din-18318-pflasterdecken-und-plattenbelaege-einfassungen-weitreichend-ueberarbeitet-neue-regeln-fuer-den-pflasterbau-7038) (September 2019) | Trade article | A | Joint widths, bedding |
| [Yörük Bau, DIN 18318](https://yoeruek-bau.com/ratgeber/din-18318-pflaster) (date not shown) | Contractor guide | A | Bedding, slope |
| [Gawel et al., arXiv 1912.01870](https://arxiv.org/html/1912.01870) (2019) | Preprint, primary | A | Absolute vs relative error |
| [abb_ros2 README](https://github.com/PickNikRobotics/abb_ros2) | GitHub | A | Driver status |
| [abb_ros2 issue #25](https://github.com/PickNikRobotics/abb_ros2/issues/25) | GitHub issue | A | OmniCore status |
| [abb_egm_driver](https://github.com/roboticslab-uc3m/abb_egm_driver) | GitHub | A | OmniCore driver, CRB 15000-5 config |
| [JOiiNT-LAB wrapper](https://www.joiintlab.com/abb-gofa-ros-node-open-source-release/) (2022-01-28) | Lab page | A | GoFa EGM wrapper |
| [Open Robotics Discourse](https://discourse.openrobotics.org/t/further-development-of-the-ros-2-abb-driver/40745) | Forum | A | Known driver bugs |
| [TW Robotics GoFa](https://github.com/TW-Robotics/ABB_Gofa_ROS2_TW) | GitHub | A | Jazzy GoFa package |
| [MoveIt Pro mobile base](https://docs.picknik.ai/how_to/mobile_navigation/mobile_base_support/) | Vendor docs | A | Whole-body limits |
| [ABB Robotics One, GoFa family](https://one.robotics.abb.com/en/robots/p/GoFa-CRB-15000) (date not shown) | Manufacturer page | A | Repeatability, speed, reach |
| [LeRobotDataset v3.0](https://huggingface.co/docs/lerobot/lerobot-dataset-v3) (date not shown) | Official docs | A | Dataset format |
| braun-steine, SLG Handbuch, Brandenburg ZTV (links in section 2) | Trade, association, state page | B | ZTV lead / unopened sources |
| BlobBoards, PMC6960891, OTH Regensburg (links in sections 3 and 5) | Preprint/paper snippets, project page | B | Fiducial and paving research leads |
| Tiger-Stone, Optimas, Probst, ETH HEAP (links in section 3) | Manufacturer/news | B | Prior art |
| ABB GoFa 10 & 12 datasheet, Husky A200 manual, therobotshq (links in section 4) | Datasheet (unopened), manual snippet, reseller | B | Hardware planning inputs |
| Schmalz glossary | Supplier | B | Vacuum on concrete |
| OpenTau, rosetta, so101 converter, Seeed, NVIDIA (links in section 9) | Tools | B | Conversion leads |
| BIB, BG BAU, GaLaBau (links in section 10) | Association, insurer, trade fair | B | Pitch context |
