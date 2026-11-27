# 04 — Paving domain knowledge (what a pro paver knows)

Research agent output, 2026-11-27. Sub-domain: laying patterns, joints and tolerances, stone formats, how pros
lay, laying-plan formats, machine laying. Audience: software people with no civil-engineering background.

**Source quality key:** **[P]** = primary text we read (industry guideline PDF, full text extracted).
**[S]** = secondary (vendor page, magazine, forum). **[N]** = the standard itself is paywalled; the value comes
from an [P] industry guideline that quotes it. No numbers in this file come from memory.

Main sources (both from the German concrete-products association SLG, June 2024, full text read):
- **SLG-HB**: *Technisches Handbuch – Dauerhafte Verkehrsflächen mit Betonpflastersteinen* (2024),
  https://kronimus.de/app/uploads/2024/07/SLG_Technisches_Handbuch_Juni2024.pdf
- **SLG-MV**: *Merkblatt für die maschinelle Verlegung von Pflastersteinen und Platten aus Beton* (2024),
  written with input from Optimas and Probst,
  https://kronimus.de/app/uploads/2024/07/SLG-MB-Maschinelle-Verlegung-Pflastersteine-Platten_final_2024-06.pdf

## 1. Key concepts in one minute

- **Rastermaß (grid / module size)** = stone nominal size + target joint width. Planners design the whole area
  on this grid, not on stone sizes. Example: a "20×10" shop paver often has a nominal size of
  **19.6×9.6 cm**, so with a 4 mm joint the grid is exactly 20×10 cm
  ([S] Hornbach product page, https://www.hornbach.de/p/pflasterstein-rechteckpflaster-grau-20-cm-x-10-cm-x-8-cm/5082576/;
  grid concept [P] SLG-HB §12.7.2, SLG-MV §3.3).
  Note that 19.6 = 2×9.6 + 0.4: the long side equals two short sides plus one joint. **Herringbone and basket
  weave only close up when L = 2·W + joint**; this is why manufacturers size stones that way.
- **Verband (bond / laying pattern)**: how stones are arranged. The default in ATV DIN 18318 and ZTV Pflaster-StB
  is "in der Regel Reihenverband" (row/running bond). Herringbone etc. must be specified in the contract
  ([P] SLG-MV §3.2).
- **Fugenbild / Fugenverlauf (joint pattern / joint line)**: the visual straightness of the joints. Deviations are
  much more visible on continuous joints (the long joints of a running bond) than on regularly interrupted
  joints (herringbone) ([P] SLG-HB §14.4.1). This matters for the jury: **running bond is the easiest pattern
  to lay and the hardest one to make look perfect.**
- **Pressfuge (zero joint, stones pressed together)**: a defect. Pros never drive stones together; the joint
  must stay open so it can be filled ([P] SLG-MV §7.3, §7.5).
- **Angeformte Profile / Abstandhalter (spacer nibs)**: small lugs moulded on the stone sides. They set a minimum
  gap; machine laying needs them. Recommended lug projection is 3 mm for 60–100 mm thick pavers and 5 mm for
  120–160 mm ([P] SLG-MV §4.4, Tab. 1). Real joints end up about **0.5–1 mm wider** than the lug gap ([P] SLG-MV §7.5).

## 2. Laying patterns

Notation: g = grid unit = stone width + joint (e.g. 10 cm); a 2:1 stone covers 2g×g.

| Pattern (DE / EN) | Geometry (how to generate it) | Load / pro notes | Robot difficulty |
|---|---|---|---|
| **Kreuzfuge / Blockverband** — stack bond, "on cross joint" | Plain grid, stone i,j at (i·L_g, j·W_g), all same orientation | Continuous joints both ways; avoid on driven areas ([P] SLG-MV §7.4, SLG-HB §12.7.3) | **Easiest.** One orientation, no offsets. Errors accumulate visibly along both joint lines. |
| **Läuferverband / Reihenverband** — running bond / stretcher bond ("Halbverband" = half offset) | Rows of stones; every 2nd row shifted by L_g/2 (Läufer = half-stone offset). "Reihenverband" is often used for the same thing; some sources allow other offsets ([S] https://www.selbst.de/verlegemuster-pflaster-pflaster-im-verband-verlegen-64225.html) | Default bond per DIN 18318 / ZTV Pflaster-StB ([P] SLG-MV §3.2). Rows across the driving direction | **Easy to place**, needs **half stones at the row ends** (cut or supplied). Long continuous joints show every mm of drift. Best first demo pattern. |
| **Diagonalverband** — diagonal running bond | Running bond rotated 45° to the area edge | Better load spread than Läufer quer ([P] SLG-HB §12.7.3) | Medium: same as running bond but **every edge stone is a cut triangle**. |
| **Ellenbogenverband / Fischgrät 90°** — herringbone 90° | 2:1 stones alternating horizontal/vertical. Verified tiling: H at [0,2g]×[0,g], V at [2g,3g]×[−g,g], repeated by lattice vectors a·(g,g) + b·(2g,−2g) | Highest resistance to deformation ("Fischgrätverband (Ellenbogenverband, diagonal)" ranked first, "Ellenbogenverband, quer" second) ([P] SLG-HB §12.7.3) | **Hard**: two orientations (yaw 0°/90°), needs L = 2W + joint, each stone is placed against two neighbours (L-shaped corner), zig-zag edge needs cut pieces. |
| **Fischgrätverband 45°** — herringbone 45° | The 90° herringbone rotated 45° to the edge; edges filled with "Bischofsmützen" (triangular/pentagonal edge stones) ([S] https://www.selbst.de/verlegemuster-pflaster-pflaster-im-verband-verlegen-64225.html, https://www.bauprofessor.de/fischgraetverband/) | Best for traffic; joints run diagonal to the wheel ([P] SLG-HB §12.7.3) | **Hardest regular pattern**: yaw ±45°, special edge stones, start point must be set out precisely, nothing aligns with the rover's axes. |
| **Parkettverband / Korbgeflecht** — basket weave | Blocks of 2 stones side by side (2g×2g squares), blocks alternate 0°/90° | Continuous joints along the block edges; weaker than herringbone ([P] SLG-HB Bild 44 compares herringbone vs parquet) | Medium: two orientations but a regular 2g grid; good "pattern flexibility" showcase. |
| **Wildverband / Mischverband** — random bond, mixed sizes | Several stone formats, no repeating joint; rules like "no continuous joint longer than n stones", "no cross joints" | Common with multi-format systems | **Hardest for planning**: needs several stone types on the pallet, a constraint solver or a pre-made plan; also hard to judge "straight joints". |

Pattern-generator idea: every pattern is a **unit cell** (list of stone poses x, y, yaw, type) plus **two lattice
vectors** plus a **clip polygon** (the area). Rotate the lattice for diagonal variants. Stones crossing the clip
boundary become "cut" (skip or flag in the demo). Sort the output in laying order (section 4).

## 3. Joints and tolerances

| Item | Value | Source / status |
|---|---|---|
| Target joint width (Sollfugenbreite), concrete pavers < 120 mm thick | **4 mm** (≥120 mm thick: 6 mm) | [N] ATV DIN 18318 and ZTV Pflaster-StB, quoted in SLG-MV Tab. 1 and SLG-HB §12.3.3.1, §13.3.2 |
| Allowed deviation of joint width | **±1 mm** at 4 mm, ±2 mm at 6 mm (recommended, based on ZTV Pflaster-StB; DIN 18318 regulates it differently) | [N] SLG-HB §13.3.2 |
| Joint width lower / upper limit | ≥ **3 mm** so the joint can be filled; upper limit generally 5 mm or 8 mm depending on stone thickness and joint material | [P] SLG-HB §13.3.2 |
| Straightness of joint lines (Fugenflucht / Fugenachse) | DIN 18318 demands an even joint line but gives **no measurable value**. If nothing is agreed, about **±5 mm over a 4 m measuring length** counts as technically and visually uncritical | [P] SLG-HB §12.3.3.1, §14.4.1 |
| Step between neighbouring stones (Höhenversprung) | ≤ **2 mm** | [P] SLG-HB §13.7 |
| Evenness (Ebenheit), concrete pavers, footpath/cycle, slope 2.0–2.5 % | ≤ 6 mm under a 2 m straightedge, ≤ 10 mm under 4 m (range over all rows: 5–8 mm / 8–12 mm) | [N] SLG-HB Tab. 17 "in Anlehnung an ZTV Pflaster-StB"; measured with straightedge + 30 cm wedge (TP Eben) |
| Bedding layer thickness | Planned 3 or 4 cm, ±1 cm; never < 2 cm or > 5 cm | [P] SLG-HB §13.7 |
| Slope deviation | ≤ ±0.4 % absolute | [P] SLG-HB §13.7 |
| Stone size tolerance (DIN EN 1338), thickness < 100 mm | Length ±2 mm, width ±2 mm, thickness ±3 mm | [N] SLG-HB Tab. 2 |
| Natural-stone paving, ZTV Wegebau | 10 mm under 4 m (wedge measurement) | [S] excerpt, https://www.forum-verlag.com/media/pdf/7d/17/4c/LP_3058_Bautechnik-Auszug.pdf |
| Switzerland, SN 640 480 "Pflästerungen" | Exists (VSS, paywalled); **no free numeric values found**. Example of cantonal rule: Liechtenstein requires an even joint pattern, narrow joints for unbound, ≥ 8 mm for bound (mortar) laying | [P] https://www.llv.li/serviceportal2/amtsstellen/amt-fuer-tiefbau-und-geoinformation/besondere-bestimmungen-pflaesterungsarbeiten.pdf |

Caution: forum posts quote conflicting "DIN 18318" values (e.g. 4 mm under 4 m, ±3 mm joint width) —
e.g. https://bau.de/forum/balkon-terrasse/10927.php. We found no primary support for them; do not use them.

**Useful takeaway for our accuracy check:** stone tolerance (±2 mm) is already half the joint tolerance budget.
A pro target for a demo: joint width 4 ± 1 mm, joint lines within ±5 mm over 4 m (≈ ±1–2 mm over our small area),
no steps > 2 mm. These are numbers we can measure with the camera and report.

## 4. Stone sizes and weights (payload)

| Format (cm) | Weight | Stones / m² | Source |
|---|---|---|---|
| 20×10×8 rectangle | 3.44–3.6 kg (172–180 kg/m²) | 50 | [S] Hornbach (above), toom https://toom.de/p/pflasterstein-grau-20-x-10-x-8-cm/4330768, Lusit datasheet https://baustoffshop.de/media/pdf/lusit/PDB_Rechteck_galabeton.pdf |
| 20×20×8 square | ≈ 6.9 kg (derived: 0.04 m² × 172 kg/m²) | 25 | derived from the row above, not a datasheet value |
| Hand-laying guideline | stones for good hand laying should not much exceed ~4.5 kg and 80–100 mm grip width | [P] SLG-HB ch. 5 (concrete paver products) |

Implication: a 20×10×8 stone (~3.5 kg) plus the gripper must fit the arm's payload. **Check the GoFa variant and
gripper mass on Friday** (GoFa CRB 15000 is sold with different payload ratings; our job is to subtract the
gripper weight). 8 cm thick stones with ~10 cm width match the "80–100 mm grip width" a human hand uses, so a
parallel gripper works on the long sides. Spacer nibs make the sides uneven — grip below/around them.

## 5. How pros lay (and what is in scope for a demo)

Order of work for unbound paving ([P] SLG-MV §7, SLG-HB §13):
1. **Check the base layer** (Tragschicht). Out of scope (given by the organisers).
2. **Bedding** (Bettung, 3–4 cm sand/grit, moist, screeded slightly high). Probably given; out of scope.
3. **Set out**: decide laying direction and start point; build a **right angle** at the start (folding metal
   square with ≥2 m legs, or the **3-4-5 rule**); stretch **string lines** (Schnur) in length and cross direction
   "in sufficient numbers" so stones are laid in line and on the grid ([P] SLG-MV §7.3).
   → **In scope, digitally**: the robot's "string line" is the plan frame registered to a fixed edge/marker.
4. **Lay**: start from the fixed corner/edge and work **forward over the already-laid stones**; on slopes lay
   "from bottom to top" ([P] SLG-HB §13.3.1). Stones go down vertically onto the bedding, not slid. Each placed
   unit is **aligned immediately** to the grid, before jointing — later correction is barely possible
   ([P] SLG-MV §7.5). Never hammer into zero joints.
   → **Core of our demo.** Laying order = sorted by distance from the start corner, row by row, so the next stone
   always has 1–2 laid neighbours to reference (camera check against the neighbour's edge = digital string line).
5. **Check**: string line / straightedge for line, joint width, height steps.
   → **In scope**: camera-based measurement of joint widths and joint-line deviation = our "check of joints".
6. **Joint filling** (sweep dry, then wash in), **vibrate** with a plate compactor with a plastic mat
   ([P] SLG-MV §7.5, SLG-HB §13.5). → Out of scope (mention in pitch as next step).
7. Edge cuts (cut stones at boundaries). → Out of scope; use a plan that fits the grid or leave gaps marked.

## 6. Digital laying plan formats

- **What pros use**: laying patterns / laying plans are usually drawn (CAD) by the planner, ideally on the grid
  ([P] SLG-MV §3.2–3.3: "Verlegemuster und/oder Verlegepläne … sollten vorzugsweise planerisch vorgegeben werden").
  We found no industry standard file format for per-stone laying plans.
- **DXF**: 2D CAD exchange; each stone as a closed polyline (or a block INSERT with position + rotation, which is
  directly a pose). Python: `ezdxf`. Good for "import from the planner's CAD".
- **IFC** (BIM): can hold paving as elements, but heavy for a hackathon; mention as future integration only.
- **JSON/CSV of poses (recommended internal format)**: one row per stone:
  `id, type, x_mm, y_mm, yaw_deg, order, row`, plus header with `stone_types` (L, W, H, nominal vs grid),
  `joint_mm`, `origin/frame` (which corner + axes), `pattern` and its parameters. Easy to generate, to render,
  to diff against the "as-laid" measurement, and to publish as the open dataset.
- **Parametric generator**: `pattern(name, area_polygon, stone, joint, angle) -> list[pose]` using the unit cell +
  lattice approach of section 2; export to JSON and DXF; render a PNG for the pitch. Prior art: the Dutch
  Robostreet "Streetwise 1200" took paver size, bond/pattern and pavement width as inputs and placed pavers with a
  vision system ([S] https://www.pavingexpert.com/news100).

## 7. Machine laying practice (Optimas, Probst)

- Industrial machines do **not** lay stone by stone: the factory stacks stones in a **Verlegeeinheit (laying
  unit)**, a whole layer already arranged in the agreed pattern; a clamp (Verlegezange/-klammer) lifts and places
  the whole layer ([P] SLG-MV §2, §4.3). So the pattern must be designed into the factory layer.
- Crossjoint layers can be turned into running bond by a clamp feature that shifts every 2nd row before placing
  ([P] SLG-MV §7.4). Herringbone/elbow layers and half stones at the edges still need **manual rework** to get an
  even joint pattern ([P] SLG-MV §7.5, Bilder 20–22). L-shaped stones need manual swaps to break long joints.
- Machine laying requires spacer nibs and a "laying aid / pressing device" to get even joints ([P] SLG-MV §4.4, §7.5).
- Speed reference: Optimas advertises the Pacer P22 with a 30 s cycle and the PaveJet S24 for > 1,000 m²/day
  ([S] vendor brochures https://optimas.de/media/a1/c3/ca/1704706981/prospekt_pacer_p22.pdf,
  https://optimas.de/media/ec/79/57/1752745822/Prospekt%20PaveJet%20S24.pdf). Hand laying: forum estimates only
  (roughly 15–25 m²/person/day for large concrete pavers, https://bau.de/forum/garten/10590.php) — weak evidence.
- **Our angle**: stone-by-stone robot laying is the opposite of machine laying. Its selling points are exactly what
  machines are bad at: **any pattern from a file, mixed formats, per-stone correction, no manual rework**.

## 8. Glossary German ↔ English

| German | English | Note |
|---|---|---|
| Pflasterstein / Betonpflaster | paver / concrete block paving | |
| Platte | slab | > 400 mm long and ≥ 100 mm thick = Großformat |
| Pflasterdecke | paved surface (paver + joints + bedding) | |
| Verband / Verlegemuster | bond / laying pattern | |
| Läuferverband / Halbverband | running (stretcher) bond, half offset | |
| Reihenverband | row bond (often = running bond) | |
| Kreuzfuge / Blockverband | stack bond / cross joint | avoid on driven areas |
| Fischgrätverband | herringbone (usually 45°) | |
| Ellenbogenverband | herringbone 90° / elbow bond | |
| Parkettverband | basket weave / parquet | |
| Wildverband | random bond | |
| Diagonalverband | diagonal bond | |
| Bischofsmütze | edge stone for 45° patterns | |
| Fuge / Sollfugenbreite | joint / target joint width | |
| Fugenflucht / Fugenverlauf | joint line / joint alignment | |
| Pressfuge | zero joint (defect) | |
| Abstandhalter / angeformte Profile | spacer nibs / moulded lugs | |
| Rastermaß / Nennmaß | grid (module) size / nominal size | |
| Bettung / Tragschicht | bedding layer / base course | |
| Schnur / Schnurgerüst | string line / string-line frame | |
| Richtlatte / Messlatte / Messkeil | straightedge / measuring wedge | |
| Ebenheit / Höhenversprung | evenness / step between stones | |
| Abrütteln / Rüttelplatte | compact / plate compactor | |
| Einfegen / Einschlämmen | sweep in / wash in (joint sand) | |
| Verlegeeinheit / Verlegezange | laying unit (layer) / laying clamp | |
| Randeinfassung / Randstein | edge restraint / kerb | |
| ATV DIN 18318 (VOB/C) | German contract standard for paving works | |
| ZTV Pflaster-StB, ZTV Wegebau, M FP | German road/path paving specs (FGSV, FLL) | |
| Pflästerung (CH) | paving (Swiss term) | SN 640 480 |

## 9. Implications for our team

1. **Start with running bond (Läuferverband), then stack bond, then 90° herringbone, then basket weave.** All four
   come from one generator (unit cell + lattice). 45° herringbone and random bond only if time permits — they
   need cut/edge stones.
2. **Plan on the grid (Rastermaß), not on stone size.** Use measured stone size + 4 mm joint. Ask on Friday for
   the stones' nominal size and whether they have spacer nibs.
3. **Accuracy check = numbers a pro recognises**: joint width 4 ± 1 mm (min 3 mm), joint-line deviation
   (report mm over the area; pro reference ±5 mm over 4 m), height step ≤ 2 mm. Put these in the pitch and dataset.
4. **Lay from a fixed corner, forward, row by row**; use already-laid neighbours as the reference ("digital string
   line"). Correct each stone right after placing; never push stones together (no Pressfuge).
5. **Running bond exposes drift most** (continuous joints) — closed-loop correction against neighbours, not just
   open-loop plan coordinates, is what makes joints "as straight as a pro's".
6. **Payload**: a 20×10×8 paver is ~3.5 kg; verify gripper + stone against the GoFa payload. 20×20 stones (~7 kg)
   may be too heavy depending on the gripper.
7. **Internal plan format: JSON list of poses** (+ DXF import/export for "CAD plan" credibility). Same schema for
   planned vs as-laid → direct input for the accuracy report and the open dataset.
8. Out of scope for the demo: base, bedding, cutting, joint filling, compaction — name them as the next steps.
