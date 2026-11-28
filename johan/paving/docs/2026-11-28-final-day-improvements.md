# Paving: improving every open part before hand-in — research session 2026-11-28 (~11:45)

## Question
How do we improve each open part of the paving system (placing, joint measurement, calibration alternatives, bed model, cycle reliability, video and pitch) before Sunday 29 Nov 12:00? Fifth paving session today; it builds on "robotic paving perception", "paving pick-place improvements" and "paving session retro".

## TL;DR
1. **The placing loop never learned.** Only cycle 1 held a block; in cycles 2–4 the gripper was empty (failed re-grip, no held-check). The one real placement was 14 mm short of the end neighbour (19 mm joint); the long joint was already 0–3 mm. The push never made contact.
2. **Direction critic: stop measuring, start teaching.** Lay a straight row against a border from taught positions, shim for the end joint, vision only as a quality record. Film every robot slot. No more research today.
3. **The bed map works at centimetre level** (manhole ±35 mm, laying front cell-exact), but the robot base in the bed is only ±8 cm. Touching two inner frame corners with the gripper gives ~2 mm.
4. **GoFa can search to contact with its own torque sensors** (FCAct / FCRefForce / FCCondForce / FCCondWaitWhile, read in ABB's GoFa Force Control manual). Never run by us; the critic says not this weekend. Missing tool/load data causes false collision stops per ABB's GoFa manual [5].
5. **Pitch:** layer machines lay whole layers (vendors claim up to 1,000 m²/day in ideal logistics); edges, patterns and obstacles stay manual. Pitch single-stone laying from the plan with a per-stone joint record, one uncut take, counts, and an admitted limitation.

## Findings

### 1. Why placing is stuck (own data; confidence high for a–d, medium for the fix)
- Measured from photos and depth: `001/p1_shallow.jpg` shows a held block; `002`–`004` show the same block (rust stain) lying in the slot. `regrip()` has no held-check; `grip_state.json` says `held: false`. I checked the four photos myself.
- True end joint (top view on the block-top plane, ±2–3 mm): 19 mm in cycles 1–3 (block did not move), 29 mm in cycle 4 (yawed ~5°), 35 mm after nudges. `measure_placed` reported 2.2 / 3.3 / 29.8: it reuses the stored sand plane and corner while the camera attitude changed. `neighbour_ref`'s 24.7 mm reads a few mm high.
- Corner localisation and `uv_to_base` signs are correct. In cycle 1 the held block moved ~1 mm relative to the camera over a 17 mm push: no contact.
- The recipe cannot remove an offset even with contact, because the back-off goes to the absolute target, not to the contact pose.
- Unknown: why the re-grip on sand does not seal (probably height / the 4–5° flange tilt), grip-offset spread between picks, whether the pavers have spacer nibs.
- Proposed code fix (if the vision loop is kept): held-check (`_texture_match` > 0.68) after every grip and abort; do not save params when not held; stepped push with contact detection; back off from the contact pose; measure block and tooth edges in the same image.
- Mechanical alternative: over-push 10–15 mm on the bellows' give into both neighbours, lower without back-off, let a 5 mm shim or spacer nibs set the joint. Risk: jamming or shoving laid stones on loose sand.

### 2. Measuring joints and working without calibration (confidence medium; thin on read sources)
- Relative, same-image measurement (held block and neighbours together) makes positioning independent of hand-eye calibration errors (Hager 1997, abstract) [11].
- At 0.3 m the O3R 2D gives ~0.53 mm/px: a 3–5 mm joint is 6–9 px; at 0.5 m only 3.4–5.7 px. Measure at ≤ 0.3 m. Chamfers and shadows, not pixel noise, set the error; calibrate once against a feeler gauge. (own arithmetic)
- Scale from the 195 mm edge is good to ~0.2 % locally; a 9 mm height error gives 3 % scale error, so measure only locally.
- An AprilTag 36h11 on the gripper gives a per-image reference for x, y, yaw (indicative accuracy only [10]).
- DIN 18318 (VOB/C), secondary sources: 4 mm ± 2 mm joints for pavers up to 100 mm thick, max 2 mm height offset between neighbours [1]. Edition not confirmed; we did not read the standard.

### 3. Bed model from the RealSense shots (own data; confidence high for the numbers, from three similar viewpoints only)
- D435i depth at 2–2.8 m reads 2.5–3.5 % long (+52 to +97 mm), per-pixel noise 20–33 mm. Error grows with distance squared [9]. Bed size from raw depth is wrong by −3 % to +7 %.
- Using the RGB image plus the known 2435 mm square instead: paver lattice checks out to 0–2.4 %; repeatability between shots 0–22 mm in the paved quarter, up to 40 mm at the far corner.
- Bed frame (origin at the fully paved inner corner): manhole centre (1095, 1488) ± 35 mm; laying front as a staircase, exact to the 100 mm cell; GoFa base (1870, 520) ± 80 mm; Husky yaw ± 5°.
- Good for a visual twin and for choosing the next cell. Not for placing (off by a factor 10–20) and not reliable for reach checks at the workspace edge.
- Files: scratchpad `bedreg/` and team server `data/johan-realsense-2026-11-28/bed_model/` (`bed_model.json`, `orthophoto_bed_annotated.jpg`, `orthophoto_bed_top_2mm.png`).

### 4. ABB reliability and contact (confidence: mixed, see source check)
- "If the tool data is wrong, false collisions might be triggered" (GoFa product manual) [5]. We have no `tooldata` for the cups and no `GripLoad`. Sketch: `PERS loaddata lPaver:=[3.2,[0,0,cogZ],[1,0,0,0],0,0,0]; GripLoad lPaver;` after vacuum, `GripLoad load0;` after release (syntax from background knowledge, not read in a manual).
- LoadIdentify needs manual mode (service routine) [6b].
- Collision recovery inside RAPID needs system parameter CollisionErrorHandling = Yes, then `ERR_COLL_STOP` in the ERROR handler and `StartMove` (forum, partly quoting the manual) [6]. A system parameter on a shared robot: ask first.
- Force Control for GoFa: I read the manual "Application manual – Force control Standard for GoFa" (3HAC083267-001 rev E): `FCCondForce [\XMin]…[\ZMax] [\Outside] TimeOut`, conditions run by `FCCondWaitWhile`, default supervision box ±500 mm, `FCCalib`/`FCLoadID` "not used for the GoFa robot" [7]. Not verified: that `ContactL` is YuMi-only, and the force accuracy with soft bellows. The option is listed as installed on our controller (seen 27 Nov).
- Vacuum sizing (Schmalz): F = m·(g + a/µ)·S, S ≥ 2 for rough/porous parts, µ 0.5–0.6 generic [8]. For 3.2 kg, a = 5 m/s²: ~127 N. Measure µ and leakage on our paver. Flat cups or rigid stops next to the bellows reduce shifting.
- Cycle time (background knowledge): zones on via points, `fine` only at pick/place; wait on a vacuum switch instead of fixed times.

### 5. Video and pitch (confidence medium; vendor and anecdotal sources)
- Layer-laying machines: Probst VM 204 Robotec "up to 1,000 m²" per day with good site logistics; Optimas >800–1,000 m² (brochures); Tiger-Stone 300–500 m² (maker) [2]. A CREABETON leaflet gives 400–500 m²/day. Do not state a manual baseline as fact.
- Robostreet Streetwise 1200 (announced for market in 2007): robot-arm paver, ~1,200 blocks/h, edge courses still laid by a person [4]. Closest prior art; current status unknown.
- 32.6 % of Bauhauptgewerbe firms report a skilled-worker shortage (ifo, July 2026, via trade press) [3].
- Judging (anecdote: one judge's blog; IEEE Spectrum on an honest robot video): end-to-end beats ambitious slides; admit a limitation; single take, stated speed-up [12].
- Numbers to show: N of M placements untouched (first try vs after retry), joint mean ± spread against 4 ± 2 mm, height offset, cycle time, error before/after any correction.
- Shot list (2 min): 0:00 problem line · 0:10 plan → robot · 0:20–1:15 one continuous take of 3–4 stones with overlay · 1:15 a flagged bad stone and its retry · 1:35 results card · 1:50 honest limitation + repo.

## Source check (from source-critic)
- Held up: GoFa false-collision sentence [5]; ERR_COLL_STOP/StartMove (forum-grade) [6]; Schmalz formula [8]; RealSense error growth [9]; TopoTag table (one sequence, authors promote their own tag) [10]; Hager abstract (narrower: hand-eye calibration errors) [11]; ifo figure via trade press [3]; judging quotes (anecdote) [12].
- Partly: DIN values (secondary only; drop "2019 revision" and "older 3–5 mm"); machine outputs (vendor best case); Robostreet year.
- Could not open: the GoFa datasheet phrase "without additional hardware" and ContactL exclusivity. I covered the Force Control part by reading the GoFa Force Control manual directly; ContactL stays unverified.
- Missing: independent machine-laying field data; why Robostreet/Tiger-Stone stayed niche; SLG Merkblatt "Maschinelle Verlegung"; evidence on vacuum-gripping porous concrete.

## Challenge to your direction (from direction-critic)
- **Stop measuring, start teaching.** Every physical failure was answered with a new instrument built off-robot, and checks were trusted unverified (three empty-gripper "learning" cycles; a photo check that called a jammed block fine; a mount "fixed" but not re-checked). One committer, four people without clear deliverables. The 06:30 advice (six stones by noon) was accepted and not followed. Predicted outcome: Sunday 11:00 with no uncut take.
- **Target:** herringbone forces rotations and three-sided slots. Lay a stretcher row along the border, second row constrained only on the long side (already 0–3 mm). Declare the joints you measure.
- **Method:** taught absolute row first (uses only what is verified: the 0.2 mm chain, the stack pick, `set_down`); re-teaching must be a 3-minute routine. Fallback: over-push with shim. Cut the vision loop and Force Control for this weekend.
- **Next slot (assume 20 min), teammate filming:** (1) load the new module; revert after 10 min if not moving; (2) one stone from the stack to open sand at the border, untouched, on film; (3) second stone nudged until the 5 mm shim fits, save that pose; (4) third stone at taught pose + 200 mm, measure with a ruler.
- **Before the slot:** screed the bed, straight border board, square the stack against a stop, two 5 mm shims, one-page checklist, held-check after every lift, look for spacer nibs.
- **If placing stays ~15 mm:** robot carries and places, a person closes the joint with one mallet tap, joints recorded. Claim N of N untouched cycles in one take; do not claim autonomous joint control.
- **Plan:** one stone on film by 16:00 · three-stone uncut row by 20:00 · feature freeze 22:00 · sleep 01:00–06:00 · final takes Sun 07:00–09:30 · code freeze 09:30 · video 10:30 · submit 11:00 · rehearse to 12:45. Owners: A robot slots + bed/border/stack; B films and edits; C pitch, README, ruler-measured joint table; D second operator with checklist and e-stop + repo clean-up; Johan motion code only.
- **Assumptions to test cheaply:** the held block visibly shifts in the wrist image at contact (push it 5 mm by hand, diff two frames); nibs exist and neighbours hold against a push; the 17 mm press compensates a tilt that may be why re-grip on sand fails.
- Thesis: the 2 Dec feature-freeze gate is four days away; sleep Monday, carry nothing from this weekend forward.

## Open questions & suggested next session
- No further session before hand-in (critic). After the event, if at all: sensorless Force Control with compliant grippers; vacuum gripping of porous concrete.
- On the robot: does the re-grip seal with a corrected tool orientation? Grip-offset spread over 5 picks. Spacer nibs yes/no.

## Sources
- [1] Forum Verlag, DIN 18318 explainer — https://forum-verlag.com/fachwissen/bau-und-gebaeudemanagement/din-18318/ — secondary — 2026-09-08
- [2] Soll Galabau on Probst VM 204 — https://www.soll-galabau.de/aktuelle-news/ansicht-aktuelles/probst-6-millionen-pflastersteine-fuer-das-tor-zur-welt.html — trade press, vendor-sourced — 2009; Optimas Pacer P22 brochure — https://optimas.de/media/7d/d5/73/1752745681/Prospekt Pacer P22.pdf — vendor; Tiger-Stone brochure — https://www.bygma.dk/globalassets/proff/inspirationssider/brolaeggermaskine_tigerstone_vanku/tigerstone-brochure-en.pdf — vendor
- [3] Baulinks on the ifo survey — https://www.baulinks.de/webplugin/2026/1232.php4 — trade press — 2026-08-21
- [4] Pavingexpert, "The block laying robot" — https://www.pavingexpert.com/news100 — trade site — c. 2006
- [5] ABB CRB 15000 product manual 3HAC077389, p. 82 — https://www.manualslib.com/manual/2610804/Abb-Crb-15000.html?page=82 — manual (mirror)
- [6] ABB tech community, GoFa collision error handling — https://tech-community.robotics.abb.com/t/how-to-write-error-handling-with-gofa-collision/10767 — forum — 2022; [6b] OmniCore operating manual — https://www.manualslib.com/manual/2564157/Abb-Omnicore.html?page=185 — manual (mirror)
- [7] ABB Application manual, Force control Standard for GoFa, 3HAC083267-001 rev E — https://library.e.abb.com/public/95c7cddb73364bf691fba292dc878c91/3HAC083267%20AM%20Force%20control%20Standard%20for%20GoFa%20RW%207-en.pdf — manual — 2025-01
- [8] Schmalz vacuum knowledge, holding force — https://www.schmalz.com/en/vacuum-knowledge/the-vacuum-system-and-its-components/system-design-calculation-example/theoretical-holding-force-of-a-suction-cup — vendor guide
- [9] RealSense, tuning depth cameras — https://dev.realsenseai.com/docs/tuning-depth-cameras-for-best-performance — vendor docs
- [10] TopoTag paper — https://ar5iv.labs.arxiv.org/html/1908.01450 — preprint — 2019
- [11] Hager, "A modular system for robust positioning using feedback from stereo vision", IEEE T-RA 13(4), 1997 — abstract only — paper
- [12] Kurbaitaev, "What Judges Actually Score" — https://dev.to/kurbaitaev/what-judges-actually-score-notes-from-a-year-of-hackathon-judging-3p4l — blog — 2026-07-27; IEEE Spectrum on the 1X video — https://spectrum.ieee.org/1x-robotics-video — press — 2024
