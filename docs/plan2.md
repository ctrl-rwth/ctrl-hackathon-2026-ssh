# Plan 2 — camera-guided paving

**Proposed demo, 28 November 2026.** Park the Husky within view and reach of the bed and pile. Use cameras to find one exposed paver and one empty slot in Vlad’s layout, then pick, place and inspect that stone. The demonstration succeeds when the team can move the pile, repark the Husky and repeat without teaching new pickup or placement coordinates. See the [field runbook](run2.md) for the test sequence.

### What stays known and what we measure again

| Reference | How we obtain it | When it changes |
|---|---|---|
| Digital layout and marker location on the bed | Use Vlad’s plan. On the existing partly paved bed, fix the marker flat at paver-top height, align its X axis with plan X, and record the active pattern’s bottom-left corner in plan millimetres. Check that the printed active pattern is 100 mm across. | Update if the board moves relative to the bed or the layout changes. |
| Cameras and suction cups on the robot | Use the wrist-camera calibration and verify the cups’ center, orientation and contact height. Measure the wide camera’s pose relative to the arm base if it will direct the wrist. | Check after remounting a camera or changing the gripper. |
| Bed and pile relative to the arm | Observe the marker and pile after parking. Use the camera pose at exposure to express each observation in the arm-base frame. | Refresh both after the Husky moves. Refresh the pile after a pick and the local bed view after placement. |

### Camera roles

The **Husky overview camera** finds the marker and the pile and directs the wrist toward them. First check its actual field of view from a parked position. A pixel gives a viewing direction. A depth measurement or an intersection with a known surface is also needed to turn that direction into a 3D target.

The **wrist RGB and depth camera** measures individual stone edges, angle and top height at close range. It also inspects the destination. If the wide camera lacks coverage, use one or more reachable wrist overview poses to search the scene. Such a pose defines where to *look* and can stay the same even when the pile moves. If neither camera finds the marker or pile, report which is missing and request another view.

### One stone from scan to inspection

Before choosing a slot or pickup, run the discovery phase below once per parking position. Later close inspections can reuse its view-selection logic.

1. **Locate the bed.** Detect the printed board, recover its pose and use the known board-to-plan offset to express plan slots in the arm-base frame. Project the layout back onto the image. Check alignment against visible pavers near the intended slot and farther across the bed. A close fit on the paper alone gives little evidence about a distant slot.
2. **Choose the destination.** Select an observed empty, reachable rectangular slot beside a laid stone. Observe the local bedding height and neighboring edges. Compare the opening with the stone body and required joints. If the opening is too small, skip the slot. Use a close view to resolve uncertain occupancy.
3. **Choose the pickup.** Use an overview to find the current pile. From a closer wrist view, measure an exposed stone’s center, long-axis angle and top height. Check that the entire cup and camera housing can approach. Convert that measurement to a tool pose using the verified cup geometry and contact offset.
4. **Execute one cycle.** Check both poses, carry height and the observed path before pickup. Use the existing runner’s grip confirmation, carry and straight-down release. Derive the release height from local bedding and held-stone geometry. Compare predicted pickup and seating heights with independent references before using them on hardware.
5. **Inspect the result.** After release, return to the wrist pose recorded before placement. Reuse the slot-selection capture if it resolves the whole slot and nearby reference features. Align the images, compare the new stone outline with the precomputed target, and record the apparent joint at both ends and the top-height difference from the same post-placement capture. For the first demo, report a poor or uncertain result for operator review. A failed grip or uncertain seating ends that attempt.

### Step 2 after parking — active camera discovery

The Husky stays parked and its wide camera stays fixed. The program controls the empty wrist to gather the missing observations. Its first output is a bed pose and a pile region in arm-base coordinates, with images showing how each was found. Pickup and placement remain separate phases.

1. **Observe before moving.** Start with the wide image, or the current wrist view if it already covers the scene. Use an RGB/depth still for geometry. Use a short stationary burst or clip when a passing obstruction or inconsistent detection makes a single frame inconclusive. Associate frames used for geometry with the camera calibration and arm pose at exposure.
2. **Choose the next useful view.** If the marker is readable and the layout matches visible bed features, keep that estimate and spend the next view on the pile. If the marker is too small, select a closer, more front-facing wrist view. If the pile is partly hidden, select a lateral overview that reveals its exposed tops. If nothing is visible, visit an unobserved search sector. Prefer the view that can resolve the missing evidence with the least travel.
3. **Move, settle, capture, reassess.** For the first build, choose among observation poses and connecting paths checked for reach, joint limits and clearance of the full arm, tool and housing in the current scene. Unknown or occupied swept space rules out that path. The existing target-box check alone cannot establish path clearance. If a person or object enters the path, suspend the scan. Record the reason for the move, view taken and resulting detections.
4. **Finish or hand back.** Finish as soon as the bed alignment passes the agreed independent-reference checks and a pile region has enough depth or known-surface support to aim the next wrist view. A pile region need not resolve an individual grip yet. If no eligible view remains, or the configured time or view limit is reached, return the missing observation and its last image for operator review. Invalidate base-relative estimates after reparking.

### After the overview recording — 3D bed map and plan projection

The discovery recording above feeds one step that turns the layout into robot targets. It estimates the bed pose in arm-base coordinates: origin `x0, y0`, turn `yaw` and paver-top height `z`. With that pose, every plan stone (`x_mm, y_mm, angle_deg` in [Vlad’s plan](../vlad/paving_plan.json)) becomes a 3D point and heading for the arm. The plan is then drawn back onto every image for checking. The marker estimate in step 1 and this marker-free estimate should agree, so each can check the other. Commands are in the [runbook](run2.md#vlads-stages-bed-map-and-pickup-by-detection).

| Route | Input | What it does | Status |
|---|---|---|---|
| **Arm camera — use this one for robot targets.** [`bed_from_arm.py`](../vlad/bed_localization/bed_from_arm.py) | 3–5 still wrist (O3R222) shots taken from high poses over the bed. Each shot is saved by the capture tool with the arm pose at exposure (`meta.json`). | Both the lens and the camera-to-flange transform are calibrated (`handeye.json`), so each pixel is projected straight onto the bed plane in base coordinates. The shots are merged into one top view. In that view it finds the purple frame band, the laid stones (Grounding DINO + SAM 2) and the manhole. It then slides the plan template over all turns, shifts and heights. Finally it refines the pose on the frame's inner edges and the manhole. | The code runs. The only archived wrist shot with a known pose (12:50, before the first set-down) shows a single frame side, which is not enough. A sweep recording is needed in the next slot. |
| **Husky overview video (visual check only).** [`bed_from_video.py`](../vlad/bed_localization/bed_from_video.py) | The fixed Husky (O3R225) clip, for example `data/johan-video/husky_cam_124821.mp4`. | It takes a median frame and fits the three visible inner frame edges as straight lines. A closed-form pose comes from the side edges' vanishing point and the two far corners. Pose and lens are then fitted together using the frame and the manhole. Outputs are a plan overlay and a top view. | Plan lines match the laid stones on the 28 Nov clip, repeatable to ±8 mm and ±0.6° across three time windows. The lens is fitted from the scene, not measured. The camera pose relative to the arm is unknown, so the result stays camera-relative until `T_base_cam` is measured (`--cam-in-base`). |

Output: `bed_in_base.json` (`x0`, `y0`, `yaw_deg`, `paver_top_z`, `T_base_bed`), plus overlays of the plan on each shot and on the top view. `x0, y0, yaw_deg` are in the form [`src/paving/plan.py`](../src/paving/plan.py) uses. The seated height and tool orientation still come from the gripper geometry or `plan calibrate`.

### Pickup by detection — prepared stages

| Stage | File | What it does | Verified | Open |
|---|---|---|---|---|
| Pickup pipeline | [`pick_pipeline.py`](../vlad/block_detection/pick_pipeline.py) | 1. A far wrist scan is re-projected straight down at 1 mm/px. 2. Grounding DINO boxes are cut by SAM 2 into rotated rectangles (centre, long-axis angle, size). 3. Each stone gets a layer from its known size (195 × 95 × 78 mm). 4. Checks: complete in view; right size; top tilt ≤ 4°; wrist turn ≤ 30°; nothing higher within 60 mm; the camera spot beside the cups is free (lens-contact finding of 28 Nov). 5. A close scan over the chosen stone gives its top height from depth. 6. The grasp pose comes from the measured gripper: two Ø55 cups 135 mm apart, lips 71.5 mm below the flange, cup row 30 mm across from the flange axis. 7. Straight approach: over → +150 → +20 (15 mm/s) → touch (5 mm/s) → press 4 mm (3 mm/s) → suction → lift 40 → carry 150. | On Johan's 28 Nov scans, the chosen stone is within 1–2 mm and 0.6° of the stone he checked by hand. The simulator pick works. The live flow runs with the fake robot and replayed scans through the real capture code. Not run on the robot. | The depth correction is −22.5 mm. Two records give −14 to −23, so check it with one slow touch on a stone top. The cups have only about 2.5 mm margin along the stone. The far view must keep the cups out of the camera: the 15:45 scan from 390 mm had unusable depth. |
| Layer heights | `data/johan-manual-grabs/ep01_stones.json` (Johan's hand-set grabs, 28 Nov) | Reference grid: pressed tool z on the top layer is −113…−120 (about −116), and layers are 77–87 mm apart. | Hand-set. | Use it as the layer zero (`--pressed-z`, `--layer-z`) until a touch measurement replaces it. The stack top rises 10–18 mm towards one end of the row. |
| Turned-stone check | [`check_rotated_grasp.py`](../vlad/block_detection/check_rotated_grasp.py) | The same detector and cup placement as the pickup pipeline, run on plain photos. It shows whether both cups land on a turned stone. | Stones turned 5–22° are detected and the wrist turn follows. Leaning stones are not rejected from 2D alone. | Tilt is checked only by depth during the live run. |
| Layout | [`paving_plan.py`](../vlad/paving_plan.py) → `vlad/paving_plan.json` | 2435 mm bed, mirrored herringbone, measured manhole exclusion. Laying order: stones already laid first, then a rule that every new stone keeps at least one free side. | — | The plan uses 0 mm joints; regenerate with `--g` for real joints (see the placement policy below). |

### Implementation order

| Stage | Starting point in the checkout | Deliverable |
|---|---|---|
| Bed localization | The [marker prototype](../nick/README.txt) aligns a plan to a photo. The [planner](../src/paving/plan.py) already selects an adjacent empty slot from a saved observation and limits that path to offline use. | A fresh marker-derived bed pose in robot coordinates and an overlay identifying the selected slot. |
| Pile discovery and pickup | The [stack reader](../src/paving/stack.py) and [pickup prototype](../vlad/block_detection/pick_pipeline.py) use far and close scans. The existing approach starts above a taught pile location and uses a taught height reference. | Replace the fixed stack view with a target from the overview. Output one predicted tool pose from measured geometry, or a reason to skip. |
| Integration and verification | The [shared runner](../src/paving/run.py) accepts a pickup provider and records execution. A prior trial found a roughly 19 mm end joint and later attempted corrections with an empty gripper. [Trial findings](ai/2026-11-28-paving-final-day-improvements.md) | First replay, then preview two physical setups, then demonstrate one supervised cycle and compare the post-placement image with physical measurements. |

The first build is a parked, one-stone demonstration. Base navigation between work areas and automatic correction of a misplaced stone are later extensions. The implementation can reuse the existing motion runner once the perception outputs have been verified.

### Placement policy for multiple stones

Advance from the verified laying front through a connected patch. Before committing to a slot, check whether filling it would close the only usable approach to a neighboring slot. If a narrow slot can be fitted while one side is still open, bring it forward. Otherwise defer the affected slot with a reason and continue along an open front. Use Vlad’s layout for the pattern and obstacle exclusions, and use measured stone edges for the final fit. The current plan grid uses 0 mm nominal joints, so measure the intended patch and use the agreed joint limits when determining whether it fits. [Vlad’s plan](../vlad/paving_plan.json#L5)

| Feature to add | Required behavior |
|---|---|
| Fit check before placement | Compare the measured opening with the held stone’s projected footprint, target joints and measurement uncertainty. Check approach and withdrawal clearance for the tool and camera housing. Preview the neighboring slots that may close after this placement. Defer a slot if no feasible placement remains. |
| Matched-view inspection | Keep the pre-placement wrist image and planned outline for each stone. Return to that wrist pose after release and compare the observed outline with the planned one. Request another capture or operator review when the images cannot be aligned or the outline is ambiguous. Confirm both sides before attempting a narrow closure. |
| As-built state for replanning | Store the observed footprint and confidence separately from inspection status. An out-of-tolerance stone still occupies space. Record why a slot was deferred and when new evidence warrants revisiting it. Update the next placement against the observed front. |
| One supervised replacement | Enable after the offline inspection checks and the one-stone cycle pass. For a confirmed error, remeasure the stone to pick and the corrected opening, check safe access, confirm the grip after lifting, then set it down vertically and inspect again. If the result stays out of tolerance or evidence is uncertain, mark it for operator review and continue only through unaffected slots with a clear path. |

The [placement-policy rehearsal](run2.md#placement-policy-checks-before-hardware) compares staged placement and easy-slot-first placement at the same injected errors. Validate the matched-view inspection on a small herringbone patch against physical measurements and time the return and capture.
