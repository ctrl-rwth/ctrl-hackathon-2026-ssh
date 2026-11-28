# Robot testing plan — all five phases

**Fresh-session procedure.** Leave the A3 checkerboard fixed at the already-paved lower-left plan corner throughout the session. Recalibrate the mounted wrist using it, then give Run2 the resulting calibration. The automatic preview locates the bed from that sheet, reuses a compatible session map and chooses angled wrist views from the depth still missing across the bed, then captures the pile overview and candidate close-ups. The operator reviews the paths. Score bed location, brick location and physical grip separately. [Commands and board orientation](run2.md#start-each-fresh-robot-session)


Use this field card during the 30-minute arm slot. Use the ABB wrist camera (O3R222) for survey, pickup and inspection images. Before starting, mark one reference paver corner, one pile stone and one open slot. Agree on tolerances for center position, angle, height and joint width. The runbook contains the setup and recorder commands. [Run2 field runbook](run2.md#timed-arm-slot--30-minute-field-card)

## Goals, procedure and acceptance for all five phases

Use the same parking position and identify the test brick and target slot in the saved images. Set the physical error limits before looking at predictions. Record each result as pass, fail, inconclusive or skipped.

| Phase and goal | Test method and steps, in order | Acceptance criteria |
|---|---|---|
| **1A · Locate the bed and plan** | (1) Capture overlapping wrist RGB-D images around the bed and at inspection height. (2) Build the bed map and project the plan. (3) Localize a held-out view and compare a marked corner with an independent ABB-base measurement. Use the calibrated contact point if measuring by touch. | Rim and laid cells align across views, including the lower inspection view. Corner XYZ error is within the agreed limit. Save the transform, overlays, measured corner and errors. |
| **1B · Locate an identifiable pile brick** | (1) Take a wrist overview and identify one exposed top brick. (2) Move the empty wrist for a close RGB-D view of that same brick, keeping the full top and neighboring edges visible. (3) Compare its camera-derived center X/Y, top Z and long-axis angle with independently measured values for that brick in ABB coordinates. Record the smallest angle difference modulo 180°. | The overview and close image show the same brick. The center, height and angle errors each meet their agreed limits. Save both scans, overlays, brick ID and measurements. Score 1A and 1B separately. An absent close view or independent reference leaves the corresponding check inconclusive. |
| **2 · Plan one feasible pick and placement** | (1) Identify the measured pile brick and a numbered empty slot in Vlad’s layout. (2) Preview both target poses and the approach, carry and withdrawal. (3) Compare the targets with the marked stone, measured local bed height, neighboring edges and available clearance. | The preview identifies the intended brick and slot. Predicted poses meet the agreed position, height and heading limits, and the gripper, housing and stone fit the reviewed path and opening. Save the target report and coordinate source. |
| **3 · Pick the intended brick** | (1) Record the selected brick and source pose. (2) Observe the cups and housing during approach and pickup. (3) Check the same brick after the test lift. | The intended brick stays held through the check lift, its shift is within the agreed grip allowance, and the housing clears the surrounding pile. Save video and grip verdict. |
| **4 · Place and measure the brick** | (1) Save the empty-slot wrist view. (2) Seat, release and withdraw. (3) Return to the inspection view, compare outlines, gauge both ends of the joint and measure the signed height step. | Correct slot and orientation, center and angular errors within tolerance, both joint widths in range, and absolute height step within limit. Save the before/after pair and physical readings before any correction. |
| **5 · Demonstrate repeatability** | (1) After a measured first placement, start a second cycle and record any scene change. (2) Refresh observations after moving the pile or reparking. (3) Repeat the grip and placement measurements on video. | A second uninterrupted cycle meets the same grip and placement criteria. Log coordinate source and any intervention or reteaching. |

**Independent references for Phase 1.** In ABB base coordinates (mm), record one identifiable laid paver’s slot, corner and top-surface XYZ. On the selected pile brick record three adjacent top corners A, B and C, with AB the long edge and BC the short edge. The midpoint of diagonal AC gives the brick center, the mean of the three Z readings gives its reference top height, and the direction of AB gives the long-axis heading modulo 180°. Use a calibrated tip/TCP or an independently surveyed instrument. Record the method and agree separate limits for bed corner XYZ, pile center XY, pile top Z and pile heading. Keep the references out of the fit.

**Phase 1 pile capture.** Use the card’s pile-evidence preview before Phase 2. It can move the empty wrist to the pile and candidate close view. Inspect the selected brick in both images. Save its identity and the close event’s `pile_stone_in_base` from `pile-evidence/live-*/report.json`. With pile-only inputs, Run2 reports insufficient evidence for a combined pick-and-place target. Score pile perception from the saved close event or rejection reason. Phase 2 can replay this pair with a bed recording from the same setup. Live Run2 currently obtains its bed frame from the board. The independently verified survey transform is an offline comparison.

| Elapsed | Test | Pass evidence | If blocked or out of time |
|---|---|---|---|
| 0–6 min | **1. Bed map and plan registration** ([steps below](#phase-1--bed-map-and-plan-registration)). With the calibrated wrist camera, take 5–8 stills from **different x/y positions** around the bed, not only different heights. Build a 3D map of the bed in ABB coordinates from them. Use PnP to match the paving plan onto the bed. Read every plan stone's target in ABB coordinates. | The plan's inner frame lies on the purple inner edge, and laid stones sit in the plan's laid cells in every view, including the held-out one. A paver corner touched by the robot matches its plan position, with the error recorded in mm. `bed_in_base.json` is saved. | Save the usable views and mark the map inconclusive. Record which frame side, corner or angle was missing for the next capture. Run2's marker pose remains the fallback for Phase 2. |
| 6–9 min | **2. Planning.** Preview one numbered slot and its pickup with Run2. Save the report and the matching wrist pile and close scan names for offline comparison. | Point out the marked stone and open slot on the images. Compare predicted position, angle and height with independent measurements. Check fit and review approach, carry and withdrawal with the operator. | Save the refusal or discrepancy. If discovery stops before a close scan, record that missing view. Use a separately verified target for an independent motion test. |
| 9–16 min | **3. Pickup.** Use one supervised motion program. Film both cups landing, housing clearance and the check lift. Record which method supplied the coordinate. | The intended stone stays held. Record any shift or rotation. When measured, log the same stone’s close-scan layer Z and **pressed** flange Z in base mm, plus the ruler-measured cup midpoint offset across and along the stone. First lip contact and pressed flange height are different measurements. | Save the frame and reason for a missed grip. A taught pickup can supply a stone for the separate placement test. Leave unmeasured calibration fields blank. |
| 16–25 min | **4. Placement.** Continue the same cycle with the same held stone. | After release and withdrawal, film the stone and neighbors. Gauge both ends of the joint and the signed height step. Record all three values, the order and any manual correction. | If placement is poor, preserve the before/after pair and gauge readings before intervention. A hand-corrected stone is an assisted result. |
| 25–30 min | **5. Repeat and film.** | A second uninterrupted cycle, with provenance and measured result. Move the pile only after the first cycle passes and time permits. | Prioritize saving the first cycle, inspection images and video over starting a cycle that cannot finish. |

Timeboxes are planning checkpoints, not pauses in the robot sequence. The operator handles the held-check and release in the robot terminal. The recorder logs milestones in parallel. Use camera, operator/taught or mixed as the coordinate source so a fallback success remains distinguishable from an end-to-end camera success. Reparking invalidates previously verified base-relative targets. For a shortened slot, set the actual minutes at preparation; preserve time to measure the first placement before attempting a repeat.

## Phase 1 — bed map and plan registration

**Goal:** find where every stone of the paving plan lies in ABB coordinates, using only the calibrated wrist camera (O3R222: lens and camera-to-flange in `johan/paving/calibration/handeye.json`). The Husky camera is not used, because it is not calibrated. The output of this phase is the bed pose that Phase 2 uses to turn a numbered plan slot into a robot target.

1. **Capture from many viewpoints.** Base parked, gripper empty. Use the card's interactive capture (`capture -i --label bed`, session folder `wrist-bed`). At each settled pose press Enter; every shot saves wrist RGB, depth and the ABB pose together.
   - Take 5–8 shots from **different x/y positions** around the bed, as high as reach allows. On 28 Nov, three shots from one spot at different heights put the plan onto the stone pile.
   - Across the set, cover all four inner frame sides, at least two frame corners, the laid pavers next to exposed sand, and the manhole.
   - Add 1–2 lower views at the placement angle: about 3° from straight down, at the height used for inspection.
   - Keep one shot out of the fit for checking.
2. **Build the 3D map.** Put every shot into ABB coordinates using its recorded pose and the wrist calibration. The depth points give the paver-top plane, the purple frame and the laid stones. The RGB pixels are projected onto that plane to make one top view of the bed in ABB millimetres.
3. **Register the plan with PnP.** Match plan landmarks with their positions in the views:
   - landmarks: the inner frame corners and edges, the corners of the already-laid pavers, the manhole;
   - result: the bed pose `x0, y0, yaw` and the paver-top `z`;
   - this places every plan stone (`x_mm, y_mm, angle_deg` in `vlad/paving_plan.json`) at a 3D point and heading in ABB coordinates;
   - the plan is drawn back onto each view.
4. **Check before Phase 2.**
   - In every view, including the held-out one, the plan's inner frame lies on the purple inner edge and the laid stones sit in the plan's laid cells.
   - Touch one marked paver corner with the robot. Compare the flange position with the corner's plan position mapped through the bed pose, and record the error in mm.
   - Pass when the error is within the agreed tolerance. Then Phase 2 takes its slot targets from this bed pose, and Run2's marker estimate is recorded alongside for comparison.

Tools (offline on the shared Mac once the shots are saved):
- [`vlad/bed_localization/bed_from_arm.py`](../vlad/bed_localization/bed_from_arm.py) does steps 2–3 from the capture folder. It writes `bed_in_base.json` plus the plan drawn on each shot and on the top view. The card already includes this command (`bed_from_arm.py <session>/wrist-bed --out <session>/bed-map`).
- [`nick/bed_pnp_map.py`](../nick/bed_pnp_map.py) builds a landmark map from the same RGB-D shots (`build`) and localizes further wrist images in it with PnP (`locate`). Use it for the held-out and placement-angle views.

## Where Vlad’s work enters the test

- **Phase 1.** Steps 2–3 above: Vlad's wrist mapper estimates the bed pose from the multi-view survey. The wrist RGB-D and PnP tool localizes additional views against the same map. Score both on the same survey, the held-out view and the touched corner. [Vlad’s bed mapper](../vlad/bed_localization/bed_from_arm.py) · [Wrist RGB-D and PnP tool](../nick/bed_pnp_map.py)
- **Phase 2.** Plan2 uses Vlad’s digital layout to identify a numbered slot. Live Run2 currently derives the bed pose from the printed ArUco board and uses geometry for pickup. The survey map is evaluated offline. Record which method supplied each target. [Plan2 design](plan2.md) · [Planner implementation](../src/paving/plan2.py)
- **Phase 3.** Compare Vlad’s learned pickup detector and the geometry method on the same saved pile and close-up wrist scans. Record which candidate was actually tested on hardware. [Comparison procedure](run2.md#vlads-stages-bed-map-and-pickup-by-detection)

## Field test results

On the shared robot laptop, use the [living field test record](ai/2026-11-28-robot-field-test-record.md) for current Phase 1–5 verdicts, evidence, program changes to make, and the next acceptance checks.

### Earlier wrist-survey checkpoint on 28 November 2026

Phase 1 produced a partial map from three wrist views. PnP localized a fourth survey view with 100 inlier matches. Measured depth covered about 31% of the bed’s 10 mm grid cells. The archived placement-angle image had too few matches. Localization at placement height and accuracy against an independently measured ABB corner remain open. The map report covers Phase 1 only. [Local test report on the shared laptop](../data/runs/phase1-retry-201413-kYVK/pnp-bed/report.json)
