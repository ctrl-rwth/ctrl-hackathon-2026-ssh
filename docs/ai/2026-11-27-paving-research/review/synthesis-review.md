# Review of the synthesis: docs/deep-research1.md (was docs/ai/2026-11-27-paving-win-strategy.md)

Reviewer: Quality Reviewer agent, 2026-11-27. Checked against research files R1-R5 and primary web sources.

## Verdict: PASS WITH FIXES

All load-bearing numbers match their research files and, where reachable, their primary sources. No number is wrong.
There are no BLOCKING findings. The findings are one labelling problem on the joint tolerance, one hidden
contradiction (push vs. never push), a few small overstatements, and omissions.

## Findings

| # | Sev | Synthesis location | Claim | What the source says | Suggested fix |
|---|---|---|---|---|---|
| 1 | MINOR (most important) | §1 table row 1 and §7 KPI "4 ± 1 mm" | Joint width "4 mm ± 1 mm, never < 3 mm" presented as the trade target; ±1 shown without caveat. The note says other sources quote 4 ± 2 and "we use the strictest". | Verified in SLG-HB 13.3.2: the ±1 mm (4 mm joint) and ±2 mm (6 mm joint) are what the handbook says should be set "auf der Grundlage der ZTV Pflaster-StB". 12.3.3.1 states that ATV DIN 18318 and ZTV Pflaster-StB regulate the allowed deviation differently, so it should be stated in the tender text. 3 mm lower limit is "sollte grundsätzlich nicht" below. R5§3 (and the R5 pitch slide) uses 4 ± 2 per DIN 18318 (Godelmann). R4 is explicit that this is a recommendation. | Add: "±1 mm = ZTV Pflaster-StB-based recommendation (SLG 2024); DIN 18318 differs and R5 cites ±2. Our report shows both bands." Don't claim "DIN band" with ±1. Report % in 4 ± 1 and % in 4 ± 2 / 3-5. |
| 2 | MINOR | §1 note: "Other secondary sources quote 3-5 mm or 4 ± 2 mm [R3§1, R5§3]" | Calls the 3-5 mm source secondary. | R3§1 gets 3-5 mm from the Rinn laying handbook and flags a ±2 vs ±3 tolerance as "unverified; norm text not read". R3 also says 5-8 mm from 12 cm, while R4 says 6 mm from 120 mm. These disagree slightly on the thick-stone case (not relevant to 8 cm stones). | Say "R3 (Rinn) and R5 (Godelmann) quote 3-5 / 4 ± 2; R3 says the norm text was not read". |
| 3 | MINOR (hidden contradiction) | §1 "never push stones together" vs. §4 table "Push against neighbour / spacer", §5 "place with offset, then push" | The synthesis recommends both. | R4 §1/§5: Pressfuge (zero joint) is a defect, never drive stones together. R1 Impl.4, R2 §4 and R3 §2 recommend pressing or pushing toward the neighbour (compliance, spacer). Not the same thing, but the synthesis does not reconcile them. | One line: "push only until the spacer nib / 4 mm gap, never to zero joint; measure afterwards". |
| 4 | MINOR | §2 "no product today lays pavers stone by stone"; "machines win by 100×" | Absolute statement and unsourced ratio. | R1 Impl.9 says "we found no commercial robot that lays pavers stone by stone" and Streetwise (~2006) did stone by stone, apparently never marketed. Penta Automazioni could not be opened (403). The "100×" appears in no research file (ratio of ~1000 m²/day vs. 15-40 s/stone is Architect arithmetic; and the 15-40 s is an unsourced estimate). | Change to "we found no ... (Penta unverified)"; drop "100×" or label as own arithmetic. |
| 5 | MINOR | §2 table, "Vacuum lifters (Optimas, Probst) ... ~220-370 m²/day (dealer)" | Figure attributed to both. | R1: the 220-370 figure is a dealer claim for the Optimas Vacu-Mobil Allrounder only; Probst gives no speed. | Attribute to Optimas only. |
| 6 | MINOR | §0 point 1 / §4 "how every system that reached mm-level did it [R1§3, R3§2]" | "every system". | R1: ETH (7 mm, not mm-level by Technion standard) and Technion do; FBR has no public mm figure; Spot with AprilTags only gets 27.7 mm. | "the systems with mm-to-cm results (ETH, Technion) did it" |
| 7 | MINOR | §1 table "20×20 ≈ 7 kg ... likely too heavy for a GoFa 5" | "likely". | R4: ≈6.9 kg is derived (not a datasheet value) and "may be too heavy depending on gripper". Synthesis does say "(derived)". R2: GoFa 5 payload is 5 kg. | Fine in substance; soften to "would exceed 5 kg payload (derived)". Not an error. |
| 8 | MINOR | §3 Gripper budget: "3.5 kg stone leaves ~1.5 kg" | Uses R4 stone mass. | R2 §4 estimates 3.7 kg and 1.3 kg left. Both are estimates. | Say "~1.3-1.5 kg". |
| 9 | MINOR | §3 "Mesh-ch/abb_robot_client claims RobotWare 7 support" | Kept as a claim. | R2 also says upstream rpiRobotics says RW 7+ is NOT supported. The synthesis drops that and calls it the "robust fallback". Also R3 §1.3 gives EGM option 689-1 (RW 6) vs. R2's 3124-1 (RW 7); the synthesis avoids the number but doesn't flag the conflict. | Add "(upstream says RW 7 unsupported; verify on the real controller)". |
| 10 | MINOR | §10 plan: "Feature freeze 6 h before the end" vs. table "H34-H40 Feature freeze" | Internal inconsistency (inherited from R5: "T-6 h" vs. table). | H34 is 14 h before the end. | Pick one (say H36 = 12 h) and make both match. |
| 11 | MINOR | §10 risk register | Likelihood column dropped; the "starter repo/sim doesn't run on our machines: High" risk is missing. | R5 §6 lists it as the highest-likelihood risk, with "one shared working environment on host laptop". | Add the row back. |
| 12 | MINOR | §5 Gripper wiring "(24 V, 2-3 A - sources conflict" | OK, label kept. | Matches R2. | None. |

No unsupported "Architect freelancing" with consequences was found. Items that go beyond the research files, all
visibly labelled or harmless: the state-machine phase names and node layout (R2§5 sketch, adapted; marked "adapt"),
the sentence about the separate ERC Deep Research run (process note), the H8-H12 "running bond" pin and the
"CHECK GRASP / CORRECT" states (R5 has "1 pattern" and "accuracy loop"), the "~±1-2 mm over our small area" gloss
(R4 says the same), and the 100x ratio (finding 4).

## Contradictions between research files

| Topic | R-files | Handled in synthesis? |
|---|---|---|
| Joint tolerance 4 ± 1 (R4) vs. 4 ± 2 (R5) vs. ±2/±3 unverified (R3) | R3, R4, R5 | Partly: mentioned, "strictest" chosen, but the recommendation-only status (finding 1) is dropped. |
| Push stones to the neighbour vs. never create a zero joint | R1/R2/R3 vs. R4 | Hidden (finding 3). |
| EGM option number 689-1 (R3) vs. 3124-1 (R2) | R2, R3 | Silent; number omitted (fine, but flag). |
| Stone mass 3.5 / 3.7 kg; GoFa 5 reach 950 (wrist) vs. 1050 (flange) | R2, R3, R4 | Synthesis uses flange values consistently; OK. |
| Husky climb 45° vs. 30°, R2 | within R2 | Not used. |

## Omissions that matter for winning

| Source | Item | Why it matters |
|---|---|---|
| R4 §2 | Running bond needs half stones at row ends (cut or supplied); herringbone needs edge pieces; difficulty ranking of patterns (stack easiest, 45° hardest) and "start running bond, then stack, herringbone 90°, basket weave". | The first demo pattern is running bond. The synthesis says cutting is out of scope but never tells the team the plan must avoid or supply half stones. Add a line. |
| R4 §1/§4 | Spacer nibs: lug projection 3 mm for 60-100 mm stones; real joints 0.5-1 mm wider than the lug gap; hand-laying stones should not much exceed ~4.5 kg. | Directly affects the joint target the camera must hit and the Friday question "do stones have nibs?". |
| R2 §6 | Safety row (SafeMove collaborative speed, Husky and C30 e-stops, heavy mobile robot near people); network latency risk (RWS ~10-100 ms, unverified); battery ~3 h. | Missing from the §10 risk register; safety is also a pitch concern. |
| R2 §7.5 | Before the event: clone TW-Robotics/ABB_Gofa_ROS2_TW and Mesh-ch/abb_robot_client into a personal folder; practise robot.yaml / clearpath_gz. Do not install on the shared checkout. | Actionable now; absent. |
| R3 §5-6 | Pre-place offset trick (place 1-2 mm off, always correct in one direction); yaw threshold ~0.5° (est.); ring/diffuse light for shadows in joints; depth camera D405 for height. | Small but cheap wins. Diffuse light is mentioned; the rest is not. |
| R1 Impl.6 | Take joint-check images with the arm retracted. | Missing. |
| R5 §4 | `lerobot >= 0.4.0`; viewer (LeRobot Dataset Visualizer space); tags `LeRobot, robotics, construction, paving`. | Cheap polish for the dataset card. |
| R5 §1 | Aachen had a LeRobot / Hugging Face hackathon (low-confidence link to the organiser). | Context for tone; optional. |
| R5 §5 | "Don't use m²/day per paver numbers - no reliable source." | A useful guardrail for the pitch; missing. |

## Verified OK

Checked against the research files (all match, uncertainty labels kept unless noted above):
- GoFa 5/10/12 payload, reach, weight, repeatability, C30 24 kg / 100-230 VAC; mass budget 52 / 75 / 72 kg (R2§1).
- Husky payload 75 / 20 kg, speed 1.0 m/s, mass 50 kg, no IMU by default (R2§3).
- Vendor/dealer/claim labels for Tiger-Stone, PaveJet, Streetwise; Paving 4.0 "cm range" and rotated-stone failure.
- ETH 7 mm; Technion 0.2 mm / 0.3° and the human-set first row; Spot 27.72 mm / 2.06°; ISARC 2019 total station ±3 cm avg.
- Joint table (4 ± 1, ≥ 3, ±5 mm/4 m, ≤ 2 mm step, ±2 mm stone tolerance, 3.4-3.6 kg, 50/m²) matches R4 §3-4, except the labelling in finding 1.
- "unverified" kept for TW-Robotics Jazzy, close-range AprilTag mm accuracy, 1 mm relative placement (estimate), 15-40 s per stone (own estimate), CTRL = RWTH lab, BG BAU 24 %, shortage-list status.
- DGUV BK 2112 13,000 h; BG BAU 12-13 kg; 163 / 157 totals.
- Dataset steps and mandatory `finalize()`; "we found none, not first ever".

Verified against primary web sources:
- **Husky A200** user manual: 75 kg flat, 20 kg all-terrain, 50 kg, 1 m/s, 550 mm track, IMU only optional. OK.
- **abb_ros2** docs/README (raw GitHub): "only RWS 1.0 is supported - RobotWare 7.0 and higher use RWS 2.0 and are not currently supported". OK.
- **SLG handbook 2024** (PDF text extracted locally): 13.3.2 gives 4 mm (< 120 mm) / 6 mm, ±1 mm at 4 mm and ±2 mm at 6 mm based on ZTV Pflaster-StB, lower limit not under 3 mm; 12.3.3.1 says DIN 18318 and ZTV differ. The ±5 mm / 4 m text was found near line 3233 ("Länge von 4 m ... technisch und optisch unkritisch"); 2 mm step in 13.7 not re-read. See finding 1 on caveats.
- **GoFa datasheet** (hartfiel PDF, text extracted): payload 5/12/10 kg, wrist reach 950/1270/1520 mm, weight 28/48/51 kg, repeatability 0.02 mm, C30 449×443×170 mm, 24 kg. Flange reach (1050/1370/1620) not shown in the extracted lines; it equals wrist + 100 mm in R2 and is consistent with ABB's published data but not re-verified here.
- **ETH In situ Fabricator** (ar5iv): 6.5 m × 2 m, 1,600 bricks, 15 base positions, 14 repositionings, "maximal assembly error of 7 mm", always registered against the same initial reference scan. OK.
- **Technion ISARC 2003** (PDF text extracted): linear error 0.2 mm "perfectly acceptable", angular 0.3° "seems to be unacceptable". OK.
- **Spot bricklaying** arXiv 2610.27472: RMSE 27.72 mm and 2.06°, 10 runs, 14 bricks. OK.
- **DGUV BK 2112**: ≥ 13,000 h over a working life; Pflasterer and Steinsetzer named. OK.
- **LeRobot v3 docs**: `finalize()` required before `push_to_hub()`, otherwise parquet is corrupt; `lerobot >= 0.4.0`. OK.

Not reachable or not checked: the arXiv abstract page for 1701.03573 did not show the 7 mm (the ar5iv full text did); the GoFa flange-reach numbers; the SLG 13.7 height-step text; Optimas, Godelmann and BG BAU pages (not fetched, budget).
