# 05 — Win strategy, dataset, pitch (research notes, 2026-11-27)

Scope: how to win the "Robotic paving" challenge (Schlun Bau), how to turn the jury criteria into live
numbers, how to publish the dataset, how to pitch, and a 48 h plan for a beginner team.
Every claim has a URL. **[unverified]** = could not confirm from a primary source.

## 1. What we know about the organiser and partner

| Topic | Finding | Confidence |
|---|---|---|
| "CTRL.evOP" | No web page found for the exact name. "CTRL" most likely = **Construction Technology and Robotics Laboratory** with the ICoM chair (Construction Management, Digital Engineering and Robotics in Construction), Süsterfeldstraße 200, Aachen. It hosts "CTRL Open Doors" events with live construction-robotics demos. [luma.com/um5tbdfu](https://luma.com/um5tbdfu) | Medium (name match + location, not confirmed) |
| Past hackathons | No past "CTRL.evOP" hackathon results, judging write-ups or winners found. Aachen has had a LeRobot/Hugging Face AI+Robotics hackathon ([asta.rwth-aachen.de](https://www.asta.rwth-aachen.de/?p=57835)) — possibly same community, **[unverified]** link to our organiser. | Low |
| Schlun Bau | Likely **SCHLUN Baugruppe (Lambert SCHLUN GmbH & Co. KG)**, Gangelt-Niederbusch (~30 km from Aachen), 3rd-generation family firm; units Umwelt, Tiefbau, Hochbau, Bauen im Bestand, Projektentwicklung; projects in Aachen, Neuss, Düsseldorf, Essen, Hürth. No robotics/digitalisation statements on the site. [schlun.de](https://www.schlun.de) | Medium (regional fit; paving not explicitly listed) |
| Judging style | Unknown. Only the four criteria from the brief. Assume an academic lab (cares about method, data, autonomy) + a contractor (cares about quality vs. standard, speed, cost, crew safety). | — |

**Action:** at Friday's challenge presentation ask: (a) how each criterion is weighted and measured,
(b) whether the live demo is in sim, on the real robot, or both, (c) whether a fallback video is allowed,
(d) the laying-plan format and stone dimensions, (e) who from Schlun Bau sits on the jury.

## 2. What wins robotics hackathons (evidence)

- **Clarity beats complexity:** judge write-ups say a simpler project the judges understand beats a strong
  project with a confusing demo, and better presentations often beat stronger tech
  ([JetBrains judging notes](https://blog.jetbrains.com/ai/2026/06/how-to-win-a-hackathon-notes-from-the-judging-table/) — page blocked our fetch, claim via search summary; [AngelHack demo tips](https://angelhack.com/blog/10-tips-to-help-you-rock-your-next-hackathon-demo/)).
- **Always have a recorded fallback** — check that the rules allow it; some events require a live demo
  ([AngelHack winners](https://angelhack.com/blog/hackathon-tips-for-winners/), [Microsoft tips](https://learn.microsoft.com/en-us/archive/blogs/matt-harrington/tips-for-winning-hackathons)).
  Plan the switch sentence in advance ("here is the run from 20 min ago while we reset").
- **Hardware breaks for unclear reasons; be scrappy and split roles** (PM / hardware-debug / software)
  ([UMich robotics hackathon Q&A](https://robotics.umich.edu/news/2025/hackathon-qa-brouze)).
  Spare parts, a second power source or a video would have saved a failed hardware demo (search summary of a robotics write-up, **[unverified]** exact source).
- **Prepare before the event and pace the hours** (venue close times, sleep) — same UMich source.
- Inference for us: with up to 3 teams on identical hardware, the differentiator is **reliability +
  numbers on screen + a clear story**, not a fancier algorithm.

## 3. Jury criteria → live KPIs

Reference for "pro" quality: joint width for unbound paving with stones ≤100 mm thick is **4 mm ± 2 mm**
per ATV DIN 18318 (as cited by manufacturer guidance, [Godelmann tech info](https://godelmann.de/de/content/download/9718/file/Technische-Informationen-Flachensysteme.pdf));
>100 mm: 6 ± 3 mm. Flatness is checked with a 4 m straightedge + wedges, but the allowed value is
inconsistent across sources — **do not quote a flatness number** ([Tegula spec](https://www.braun-steine.de/WORD-dateien/Ausschreibungsempfehlungen/TEGULA/Ausschreibungsempfehlung_TEGULA_7cm.docx)).

| Criterion | KPI (shown live) | How we measure | Target to state |
|---|---|---|---|
| Laying accuracy | Per-stone position error (mm) and yaw error (°) vs. plan; joint width mean/min/max (mm); % joints within 4 ± 2 mm | Overhead/wrist camera after each placement → detect stone corners (ArUco/AprilTag board for scale) → compare to plan; colour each stone green/amber/red on a dashboard | "x % of joints inside DIN 18318 band" |
| Degree of autonomy | % steps without human touch; # interventions per m²; plan → finished pattern with one command | Log every operator action (e-stop, teleop, manual reset) as an event topic | "1 command, 0 interventions for N stones" |
| Area per time | s/stone, stones/h, m²/h (stone area × count / wall time), split: pick / correct / place / drive | Timestamps per state-machine phase | Honest: cobot ≪ machine; show trend between runs |
| Flexibility of patterns | # patterns laid from the same code; plan file → robot without code change | Plan as data (JSON/CSV/DXF); demo running bond + herringbone (+ stack bond) | "Any plan in format X, 3 patterns shown" |

Context for speed: an industrial paver-laying machine (Optimas PaveJet S24) claims 20 s cycles and
>1,000 m²/day "with optimum site organisation" — manufacturer claim, laying whole layers per cycle
([GaLaBau listing](https://galabau-messe.com/en/exhibitors-products/o/optimas-maschinenfabrik-gmbh/optimas-paver-laying-machine-pavejet-s24)).
Don't compete on m²/h; position the cobot for **patterns, edges, cuts and small areas** where machines
don't fit (our inference, check with Schlun Bau).

Dashboard: one browser page (e.g. Foxglove or a simple web UI) with the plan overlay, per-stone error
heat-map, counters (stones, interventions, s/stone, m²/h). Also a cheap win: print the final
measurement table into the README and one-pager.

## 4. Open dataset plan (LeRobot v3 on Hugging Face)

Format facts ([LeRobot v3 docs](https://huggingface.co/docs/lerobot/lerobot-dataset-v3)):
- `lerobot >= 0.4.0`. Layout: `meta/info.json` (schema, fps, path templates), `meta/stats.json`,
  `meta/tasks.parquet`, `meta/episodes/chunk-*/file-*.parquet`, `data/chunk-*/file-*.parquet`,
  `videos/<camera>/chunk-*/file-*.mp4` (many episodes per file) ([porting guide](https://huggingface.co/docs/lerobot/porting_datasets_v3)).
- Python API: `LeRobotDataset.create(...)` → `add_frame(frame)` per timestep → `save_episode()` →
  **`finalize()` (mandatory, else corrupt parquet)** → `push_to_hub()` (supports tags, license, private, push_videos)
  ([docs](https://huggingface.co/docs/lerobot/lerobot-dataset-v3), [API mirror](https://www.mintlify.com/huggingface/lerobot/api/dataset)).
- Viewer: [LeRobot Dataset Visualizer space](https://huggingface.co/spaces/lerobot/visualize_dataset); `lerobot-dataset-viz` (Rerun/Foxglove).

ROS 2 bag → LeRobot converters (all community tools, test on one small bag first):
- **rosetta** — ROS 2 package; `EpisodeRecorderServer` records episodes to rosbag2 with task prompt;
  `bag_to_lerobot.py` → LeRobot v3; YAML "contract" maps topics → observation/action
  ([announcement](https://discourse.openrobotics.org/t/announcing-rosetta-a-ros-2-lerobot-bridge/50657), [repo](https://github.com/iblnkn/rosetta)). Young project, known bugs.
- **OpenTau** — config maps ROS topics to features, one bag = one episode, resamples to e.g. 30 fps ([docs](https://opentau.readthedocs.io/en/stable/tutorials/ros_conversion.html)).
- **NVIDIA MCAP → LeRobot** — no ROS install needed; fails if output dir exists ([docs](https://docs.nvidia.com/learning/physical-ai/gr00t-e2e-workflow/latest/real-robot-workflow/real-data-export.html)).
- **Forge** — `forge convert --format lerobot-v3`, many formats ([repo](https://github.com/arpitg1304/forge)).
- **Fallback (most robust for us):** write our own ~100-line script: read bag with `rosbags`/`rosbag2_py`,
  resample to 10–30 Hz, call `LeRobotDataset.create/add_frame`. We control every column.

What to record (one episode = one stone, task string = "place stone k of pattern P"):
- `observation.state`: GoFa joint positions (6) + gripper state; Husky odom pose (x, y, yaw).
- `action`: commanded joint targets or TCP pose; gripper command.
- `observation.images.*`: wrist cam, overview cam (MP4).
- Extra columns: `plan.stone_pose` (target), `measured.stone_pose`, `error.pos_mm`, `error.yaw_deg`,
  `joint_width_mm`, `phase` (pick/correct/place), `intervention` flag, `is_sim` flag.
- Also upload raw MCAP bags + laying plans + final orthophoto of the laid area (separate folder or repo).

Dataset card (README.md on the Hub; [HF dataset card guide](https://huggingface.co/docs/hub/datasets-cards)):
motivation; robot + sensors + calibration; sim vs. real split; episode/feature table; how errors were
measured; known issues; license (e.g. CC-BY-4.0 or Apache-2.0 — check organiser rules); citation; link to repo
and demo video. Tags: `LeRobot`, `robotics`, `construction`, `paving`.
Inference: probably the first public paving-stone manipulation dataset — we found no paver-laying robot
paper or dataset in searches ([search result context: STRABAG asphalt trial](https://www.constructionbriefing.com/news/strabag-trials-fully-autonomous-asphalt-paving/8039541.article), [ETH dry-stone](https://api.crossref.org/works/10.1126%2FSCIROBOTICS.ABP9758)). **[unverified claim of novelty — say "we found none"]**.

## 5. Pitch outline (5 min, partner = construction contractor)

Sourced pain points (Germany):
- Pavers/Steinsetzer named by DGUV among occupations for **BK 2112 knee osteoarthritis** (≥13,000 h kneeling
  over a working life; e.g. ~15 years × ~4 h/day) ([DGUV BK 2112](https://dguv.de/bk-info/icd-10-kapitel/kapitel_13/bk2112/index.jsp)).
- BG BAU health report for road builders (Straßenbauer): musculoskeletal disease 24 %, 2nd after
  cardiovascular 25 %; knee function limits frequent ([BG BAU Gesundheitsbericht Straßenbauer](https://www.bgbau.de/fileadmin/Themen/Arbeitsschutz/Arbeitsmedizin_Vorsorge/Gesundheitsbericht-Stra%C3%9Fenbauer.pdf) — figures via search snippet, PDF not machine-readable; verify before slide).
- BG BAU: regular lifting >2 h/day → max ~12–13 kg per load ([BG BAU Lastgewichte](https://www.bgbau.de/fileadmin/Themen/Arbeitsschutz/Ergonomisches_Arbeiten/Beurteilung_von_Lastgewichten.pdf)).
- Skilled-worker shortage: BA counted 163 bottleneck occupations (2024) and 157 (2025)
  ([BA press 2025](https://www.arbeitsagentur.de/en/press/2025-25-qualified-skilled-workers-urgently-required-shortages-in-163-occupations), [BA press 2026](https://www.arbeitsagentur.de/presse/2026-32-fachkraefte-bleiben-knapp-zuwanderung-gewinnt-weiter-an-bedeutung)).
  **We did not confirm that paving/Straßenbau itself is on the list** — check the
  [interactive Engpassanalyse](https://statistik.arbeitsagentur.de/DE/Navigation/Statistiken/Interaktive-Angebote/Fachkraeftebedarf/Engpassanalyse-Nav.html) before claiming it.
- Don't use "m²/day per paver" numbers — no reliable source found.

Slide/time plan:
1. **0:00–0:30 Hook** — photo of a paver kneeling + BK 2112 fact. "Every stone lifted by hand."
2. **0:30–1:00 Problem** — knees/backs, shortage, exact joints demanded (4 ± 2 mm).
3. **1:00–3:00 Live demo** — plan file on screen → one command → robot lays stones; dashboard shows
   per-stone mm error, joint widths, interventions = 0, s/stone. Switch pattern live (plan swap).
4. **3:00–3:45 Results** — KPI table across all runs (honest: incl. failures), dataset link (QR).
5. **3:45–4:30 Business path for Schlun Bau** — not replacing machines on big areas; cobot assistant
   for patterns, edges, small/inner-city areas, renovation (Bauen im Bestand fits Schlun's portfolio);
   step 1 pilot on a Schlun site with plan-to-QA report, step 2 automatic as-built documentation, step 3 fleet.
6. **4:30–5:00 Ask** — "Pilot with Schlun Bau: one test area, one month." Team + repo + dataset.

What Schlun Bau will likely care about (inference, ask them): quality vs. DIN 18318, crew health and
insurance cost, throughput vs. a crew, setup time on site, weather/dirt robustness, safety around
workers (GoFa is a collaborative robot), price/payback, documentation for the client (as-built QA report).

## 6. 48 h execution plan for beginners

Principles: **walking skeleton first** (plan → 1 stone placed → measured, end-to-end in sim, crude);
then iterate on the weakest stage. Freeze features at T-6 h. Log data from the first run (dataset is a
deliverable — free if logging is always on). Rehearse the demo ≥3 times.

| Time (Sat 28 Nov → Sun) | Goal | Owner |
|---|---|---|
| Fri eve (presentation) | Clarify questions §1; read starter repo; assign roles | all |
| H0–H3 | Starter repo runs in sim for everyone; agree plan format; bag recording on | integrator + all |
| H3–H8 | Walking skeleton: read plan → pick 1 stone → place at pose → camera measures error | arm, perception |
| H8–H12 | Multi-stone loop, 1 pattern; dashboard v0 (counters + error list) | arm, UI |
| H12–H16 | Real robot (if available): calibration camera↔arm↔ground; first real stone | hardware |
| H16–H20 | Sleep in shifts; one person runs long sim runs to record dataset | rotate |
| H20–H28 | Accuracy loop (camera correction), 2nd/3rd pattern from plan, Husky reposition if time | arm, perception |
| H28–H34 | **Record demo video** of best run; dataset convert + push; README | data, docs |
| H34–H40 | Feature freeze. Pitch + one-pager; rehearse x3 with timer; KPIs final | pitch lead |
| H40–H48 | Buffer, bug fixes only, final rehearsal on the real setup | all |

Roles for 3–5 people: (1) integrator/state machine, (2) arm motion & gripper, (3) perception & measurement,
(4) data/dataset/dashboard, (5) pitch/video/one-pager (also time-keeper and risk owner).

Risk register:

| Risk | Likelihood | Mitigation |
|---|---|---|
| Starter repo/sim doesn't run on our machines | High | Day 0 setup; one shared working environment on host laptop |
| Real robot time is scarce/shared with 2 teams | High | Everything works in sim first; book slots; scripts ready before slot |
| Camera calibration off → mm errors meaningless | Med | Fiducial board, check against a ruler; report method in card |
| Husky driving destroys accuracy | Med | Lay from a fixed base first; driving is a bonus |
| Live demo fails | Med | Pre-recorded video of a full run + screenshot of KPI table |
| Dataset upload/format issues at the end | Med | Push a tiny test dataset on day 1 |
| Scope creep (learning policies, fancy patterns) | High | Scripted pick-and-place is enough; plan-as-data gives pattern flexibility |

## 7. Implications for our team

1. Win on **measured honesty**: per-stone mm error vs. DIN 18318 joint band, intervention counter, s/stone — live on a dashboard. Few teams will show numbers.
2. **Patterns are cheap points**: make the laying plan pure data; generating herringbone/running bond is a few lines of Python. Show a plan swap live.
3. **Autonomy = one command, zero touches** on a small area beats a big area with interventions.
4. **Log from minute one** (rosbag/MCAP); convert with our own small script to LeRobot v3 (rosetta/OpenTau as options); push a test dataset on day 1; always `finalize()`.
5. Don't fight industrial machines on speed; pitch cobot for patterns/edges/renovation + automatic QA documentation — fits Schlun's Tiefbau/Bauen-im-Bestand profile (to confirm).
6. Ask the organisers on Friday about weighting, live-demo rules, fallback video and plan format; check whether CTRL = RWTH/ICoM lab (affects tone: method + data matter).
7. Verify the BG BAU 24 % and the BA shortage status of Straßenbau before they go on a slide.
