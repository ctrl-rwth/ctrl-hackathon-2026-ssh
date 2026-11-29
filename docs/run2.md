# Run 2 — camera-guided paving field runbook

**28 November 2026.** Use this runbook to test the [camera-guided paving plan](plan2.md). The recorded-scan commands below work in the shared checkout today. The shared launcher now exposes `plan2` for recorded views and `run2` for replay, supervised live camera discovery and one optional placement. The physical procedure below still needs commissioning on the robot.

### Run2 settings

Run2 and Plan2 read the versioned [Run2 profile](../src/paving/run2_config/stack.json) beside the source. The folder also holds the taught poses, wrist hand-eye calibration and wrist RGB lens geometry. Edit that folder in the shared checkout and deploy it with the code to standalone laptops. A mounted shared profile can be selected explicitly with `--config-dir PATH`. The existing `--positions`, `--handeye` and `--plan` flags select explicit inputs. Use the matching calibration for a remounted camera or an older recording. A recording with a camera sidecar uses its capture-time calibration.

The shared baseline places the cup row 30 mm across and 0 mm along the stone, and requires 30 mm of clearance below the stone top under the camera. Run2 uses the same offset for wrist orientation, grip qualification and the commanded pose. The pick flange height is the detected top plus 45 mm (reference press −119 mm minus reference top −164 mm). This vertical offset is independent of the horizontal offset. Run2 prints the active settings before connecting and stores the effective values, source paths and file hashes in `report.json` with input copies in `inputs/`. The live controller supplies the permitted workspace.

### Start each fresh robot session

1. Park the Husky and leave it parked. Use the **already-paved inside corner** identified as the plan origin. Fix the landscape A3 ChArUco sheet flat on the laid brick tops, with its caption below the pattern. Align its right and up directions with plan X and Y. Place the **bottom-left corner of the printed checkerboard** at the origin for `--marker-xy 0 0`. If the white paper margin prevents that placement, measure the actual X/Y offset and use it instead. Keep this sheet fixed for calibration and the entire survey.
2. **Recalibrate the wrist every session** with that same A3. Start with the empty wrist seeing the entire checkerboard from about 0.45 m. In the camera environment, run the existing hand-eye check, collection and solve commands below. Collection takes the photos and records the arm poses automatically. It moves the robot and attempts to return to the starting view. Check the return-to-pose corner repeatability and the solver output before using this session’s file. The November reference run had 0.2–0.6 px return error, 0.43 px median corner reprojection error and 2.1 mm board-position scatter. The wrist must move between exposures. If the sheet slips, the base moves, or the camera shifts on its mount, restart collection.
3. **Start automatic Run2 preview** from a wrist view of the sheet. The default surveys the bed once for the session. Each capture updates measured depth coverage. Run2 scores positions on four sides of areas with missing data, using camera offsets of 300 mm sideways at 650 mm above the bed or 400 mm sideways at 550 mm above it. It favors new directions that can see missing cells within the workspace, moves the wrist, then captures at rest. The normal goal is 90% measured coverage and at least one eligible empty slot. Even sand and nominal brick thickness supply expected levels; unobserved cells remain unknown. Each automatic bed survey has a hard limit of 20 photos per run, including the marker photo and its retry. A larger `--max-views` cannot raise this cap. The default session budget reserves two additional views for the pile. If the goal is out of reach the report records the shortfall.

   Use the same session output directory on the next cycle. Run2 checks the fresh marker position against the saved map at all four bed corners (maximum 10 mm difference), along with the calibration, layout, joint setting and marker offset. It reuses compatible evidence, applies recorded placement outcomes and surveys remaining gaps if needed. The normal before-placement depth check still verifies the specific empty slot. Start a new output directory after other teams rearrange the bed.
4. Give Run2 one rough **pile viewing pose** appropriate to this parking. It takes the overview, proposes exposed bricks, aims the wrist at a candidate and captures close RGB-D. On an unsuccessful close look it can try a different candidate within the view budget. The program chooses the coordinates and takes the photos. The operator reviews each pile observation path using the move prompt.
5. Read `report.json` and `bed-model.npz` in the run folder. The bed grid stores median height relative to finished paver level and sample count per 10 mm cell (row = Y, column = X). In the report, `pile_models` records a matched brick even when grip checks reject it. A preview target requires a usable grip, an observed empty slot beside laid paving, and workspace checks. For automatic discovery, the easy-slot policy prefers three observed free sides, then two adjacent free sides. Unknown sides do not count as free.

**On the shared Mac with OrbStack**, run these from the checkout root **inside paving-vm**. Select the correct joint margin for the job (3 mm is shown). The VM owns the ABB connection and wrist camera. The two exported variables use the existing Mac model environment for image inference through OrbStack. On a computer with the camera driver and both models installed together, omit those variables.

```sh
export PAVING_MAC_PYTHON="$PWD/vlad/.venv/bin/python"
export PAVING_MAC_HF_CACHE=/Users/vlad/.cache/huggingface/hub
py=/opt/paving/venv/bin/python
session_dir=$(mktemp -d "$PWD/data/runs/fresh-session.XXXXXX")
"$py" johan/paving/scripts/handeye.py check
"$py" johan/paving/scripts/handeye.py collect
```

Pass the **collection directory printed by that command** to the solver. The solver writes Johan’s calibration file. After checking the solve, keep a copy with this session and pass that exact copy to Run2:

```sh
"$py" johan/paving/scripts/handeye.py solve --run PATH_PRINTED_BY_COLLECT
cp johan/paving/calibration/handeye.json "$session_dir/handeye.json"
"$py" scripts/paving.py run2 --live --marker-xy 0 0 --joint-mm 3 \
  --handeye "$session_dir/handeye.json" --pile-view stack_view_high --output "$session_dir"
```

To survey the whole bed without proceeding to the pile, add `--bed-survey-goal map`. This mode returns after mapping and needs no pile view. Its default target is measured depth in 90% of the bed’s 10 mm cells. For example, `--bed-coverage 0.80 --max-views 16` requests 80% coverage with a ceiling of 16 photos including the marker. The ceiling is a limit, not a guaranteed coverage level. The report records measured coverage, view decisions and the stop reason. For a local-only test, use `--bed-survey-goal slot`. Without a reusable map it requires the same empty slot from two directions at least 15° apart, agreeing on bedding height within 12 mm.

This command ends at a preview. Score one bed corner and one pile brick independently before the first physical pickup. For an earlier capture, use its original calibration and pass its wrist capture directories as `--view pile=PATH --view close=PATH --pile-model paired`. Explicit lists of views retain the previous geometry reader unless `--pile-model paired` is selected.

### Timed arm slot — 30-minute field card

When using the generated field card, copy this session’s solved calibration to the card’s prepared folder as `handeye.json` and use the same VM environment variables.

**Goal:** film one identifiable stone going from an observed pile position to a planned slot, then measure the placement. Keep the Husky parked for the first cycle. Put the operator on the robot terminal, a second person on the recorder and gauges, and a third on continuous video if available.

**Before the slot, on the robot-connected laptop:** use the Python environment that will run the camera. Print and measure the marker, identify its actual bed coordinates, charge the video camera, and lay out gauges for joint width and height step. Agree on acceptable center, angle, joint and height errors. Select known, reachable observation poses and identify one valid taught pickup and drop for independent fallback tests in the same parking position. Mark or photograph one reference paver and one open slot. Keep the measurements used to score the predictions separate from the planner inputs.

From the checkout root, prepare once. The helper asks for the measured marker coordinates and agreed limits. Use a new folder for each session; the slot clock starts only with `start`. The same commands work on the shared Mac for rehearsal. Run `prepare` again in a new folder on the robot laptop so its interpreter and paths are correct.

```sh
python3 nick/robot_slot.py prepare data/runs/arm-slot-01 --minutes 30
python3 nick/robot_slot.py check data/runs/arm-slot-01
```

For the OrbStack setup, enter `ssh paving-vm`, change to `/Users/Shared/ctrlteam/ctrl-team-ssh`, and use `/opt/paving/venv/bin/python` for `prepare` and `check`. The VM and Mac see the same session folder. Run the capture, preview and cycle commands in the VM. Run the two offline analyses on the Mac with Vlad’s Python environment and cached model weights. For a previously prepared session, `python3 nick/robot_slot.py card data/runs/arm-slot-01` prints the updated commands and preserves the recorded stages.

**At handover:** recorder terminal runs the first command below. Operator terminal opens the generated card with the second and runs commands individually. The card includes read-only controller status, supervised camera preview and a separately confirmed physical cycle. A preview can move the wrist. The full cycle takes fresh observations, so select the same marked stone and slot or record any change. Review the robot state and path with the on-site operator. Start video before pickup and leave it running through inspection.

```sh
python3 nick/robot_slot.py start data/runs/arm-slot-01
cat data/runs/arm-slot-01/commands.txt
```

Follow the [five-phase testing plan](testing.md) for the timeboxes, measurements and pass evidence. The [slot recorder](../nick/robot_slot.py) uses the same five stages.

**Before giving the arm back:** run `python3 nick/robot_slot.py status data/runs/arm-slot-01`, note the video filename, and confirm the files open. The session folder contains the stage record, preview/cycle reports, raw scans and overlays for the runs that were executed. To resume an interrupted recorder, repeat `start` on the same folder. Transfer the evidence folder and video from the robot laptop to the shared checkout before leaving.

**Review after the slot.** Live Run2 uses the marker-anchored bed survey and, unless `--pile-model` says otherwise, the depth-first pickup (`--pile-model paired` selects the paired wrist model). The geometry-only and standalone learned readers remain available for comparison. Both can be scored from the wrist evidence while someone else uses the arm. On the shared Mac, run `export HF_HUB_CACHE=/Users/vlad/.cache/huggingface/hub` in the analysis terminal to use the existing detector weights. The card’s map and comparison commands use the local cache offline.

1. Run the bed-map command on the card. Inspect each `plan_on_*.jpg` and the top view. Check the projected inner border, laid paver corners across the bed and the actual manhole. Compare a projected reference corner in base mm with the independently measured corner and the Run2 marker estimate. Record the error against the agreed tolerance and the sides supported in `bed_in_base.json`. If only one corner is visible or a wheel is labeled as the manhole, record an inconclusive map. The fitted plane supplies paver-top height. Tool release height and obstacle clearance require separate checks.
2. Run `compare-pick` from the card using two files from **one** preview directory, the numbered `*_pile.npz` and its corresponding `*_close.npz`. Keep each matching PNG alongside it. The helper runs geometry and Vlad’s detector on identical inputs, saves separate logs under `pick-comparison-*/`, and retains available overlays and rejection reasons. Compare the candidate identity, center, angle, cup footprint and refusal reason with the marked stone. If the close image misses one reader’s candidate, mark that comparison inconclusive.
3. Rehearse before the slot on the existing pile pair. Both readers refused it in the offline test. Vlad’s close check reported housing interference and a 7.2° tilt against its 4° limit. Exit code 2 from the helper means at least one replay returned nonzero. Read the logs to distinguish a grip refusal from a missing dependency.

```sh
vlad/.venv/bin/python nick/robot_slot.py compare-pick data/runs/arm-slot-01 \
  --far data/johan-handeye/scan1.npz --close data/johan-handeye/scan2.npz
```

If the team dedicates a separate attempt to Vlad’s physical picker, use its operator-supervised procedure below, record `Vlad detector` as the pickup source, and finish that attempt with the operator before starting another controller client. Its pickup-only result counts toward the pickup test. A placement pass still needs a measured release.

### Run the camera-guided planner

From the repository root, replay the two existing pile scans. Use the verified marker coordinates and joint requirement for a real scene. The example values below exercise the pile-only recording.

```sh
vlad/.venv/bin/python scripts/paving.py plan2 --marker-xy 0 0 --joint-mm 3 \
  --view pile=data/johan-handeye/scan1.npz --view close=data/johan-handeye/scan2.npz
```

Exit code 2 is expected for this pair. It contains no bed view and the close scan fails the grip checks. Add a matching `--view bed=FILE.npz` and appropriate close observations from the **same parking position** to preview a complete target. Each run writes a unique directory under `data/runs/plan2/` containing overlays and `report.json`. New live scans retain their camera calibration beside the recording. Older wrist recordings use the calibration supplied via `--handeye`.

For live discovery, use `run2 --live` with view sources such as `--view overview=current`, `--view bed=board_view`, `--view pile=stack_view_high` and `--view close=candidate`. Supply `--marker-xy X Y` and `--joint-mm MM` as above. Named poses are observation options for the operator to review at this parking position. `candidate` computes the close wrist view from an observed stone. The planner selects among supplied views, allows one stationary retry for a missing observation and stops at `--max-views`. The operator reviews each wrist path. A blocked path ends the attempt. Camera-only live discovery can move the wrist.

To use the fixed head, pass `--view overview=wide --wide-calibration FILE.json`. The file supplies that head’s RGB and depth ports (`port_2d`, `port_3d`), `camera_ip`, fisheye intrinsics (`lens_fisheye.K`, `lens_fisheye.D`), camera-to-base rotation and translation (`T_base_cam.R`, `T_base_cam.t_m` in metres), and `rgb_lens_info`, the path to that head’s RGB extrinsic calibration. The wrist-only route uses the existing wrist calibration.

After the preview passes, add `--execute` to the live command that already uses `--handeye "$session_dir/handeye.json"`. Automatic inspection aims the camera down over the slot from **400 mm above the expected brick top**, measured from the camera optical center. It captures the empty bedding there and returns to that pose after each release. Run2 goes directly from its normal release retreat to the operator-reviewed inspection view. Use `--inspection-height-mm` to test a different automatic height or `--inspection-view NAME` to use a taught view.

At 400 mm, the O3R222's 60° × 45° depth field covers about **462 × 331 mm** on a plane square to the camera. Use 400 mm as the first test height. Check whole-slot coverage and cup occlusion on the current mount. The program fits a rectangular top and a height plane to the points that rose above the empty-slot depth. The default limits are 2 mm for the XY center, 1° for yaw, and 5 mm for the worst top-corner height error. Set `--position-tolerance-mm`, `--yaw-tolerance-deg` and `--height-tolerance-mm` to the agreed limits. Measure joint width with a physical gauge. [ifm depth specifications](https://ifm3d.com/latest/PLC/setup_guide.html#o3r-hardware-requirements)

Run2 logs each measurement and motion under `placement_attempts` in `report.json`. If the measurement is out of tolerance and the correction has clearance, Run2 proposes a grip at the measured brick pose, returns the brick to the slot and reinspects it. The operator confirms each move and grip. There are up to three corrections after the first placement. An inconclusive scan, unsafe correction or failed grip stops the cycle.

For offline inspection, add `--before-inspection-scan BEFORE.npz --inspection-scan AFTER.npz` to `plan2` or a Run2 replay that selects the same target. Use the same wrist view and calibration for both captures. A post-only scan reports the local surface height and an inconclusive placement verdict. The replay returns exit code 2 for an inconclusive or out-of-tolerance placement.

### 1. Replay the stack reader now

From the repository root on the shared Mac, use the existing Python environment and Johan’s saved scans. Both commands run offline.

```sh
vlad/.venv/bin/python scripts/stack.py read \
  --scan data/johan-handeye/scan1.npz \
  --handeye data/johan-handeye/handeye.json --far

vlad/.venv/bin/python scripts/stack.py find \
  --far data/johan-handeye/scan1.npz \
  --close data/johan-handeye/scan2.npz \
  --handeye data/johan-handeye/handeye.json
```

**Observed result on these files:** the first command found 12 outline candidates. The second returned exit code 2 and `no pickable stone found`. The candidates it tried failed housing clearance, depth coverage or flatness checks. This replay uses one saved close image for every candidate. A live close view would have to be taken over the actual candidate. Count this result as a demonstrated rejection.

### Vlad's stages: bed map and pickup by detection

All commands run from the repository root with `vlad/.venv/bin/python`. The offline ones work on the shared Mac today. What each stage does is described in [Plan 2](plan2.md#after-the-overview-recording--3d-bed-map-and-plan-projection).

**Bed map from the start recording.** With the arm camera, take still shots from 3–5 high wrist poses over the bed. Use the capture tool so each shot saves the arm pose at exposure. Then run the map on the session folder:

```sh
python3 scripts/paving.py capture --label bed_view_1        # repeat for each pose; folders under data/captures/<session>/
vlad/.venv/bin/python vlad/bed_localization/bed_from_arm.py data/captures/<session> --out data/runs/bed-map-01
```

Check `plan_on_<shot>.jpg` and `top_view_base.jpg`: the red frame must sit on the purple band's inner edge and the laid stones must sit in the plan's grey cells. In `bed_in_base.json`, the `check` block lists, for each frame side, how many edge pixels were used and their median distance in mm. It also gives where the manhole was seen. A JSON list `[{"image", "tool": [x, y, z], "q": [w, x, y, z]}]` works in place of capture folders.

The Husky clip gives only a camera-relative map (see Plan 2):

```sh
vlad/.venv/bin/python vlad/bed_localization/bed_from_video.py data/johan-video/husky_cam_124821.mp4 \
  --start 0 --end 60 --out data/vlad-bed-localization/husky_124821
```

**Depth-first pickup inside Run2 / Plan2 (`--pile-model depth-first`, the default for live Run2; replays default to geometry).** The overview is analysed from depth only: "up" from the largest plane, a height map, and the highest flat area of at least one stone (a stone leaning on the pile does not count). The planner then puts the camera over that area (`close=candidate`). On the close view the model (Grounding DINO + SAM 2) picks the best complete, flat 195 × 95 stone on the top level. Of the two wrist turns it returns the one with the lower surface under the camera. The existing `pile_model.qualify` / `stack.check_grip` checks still decide whether the grip is allowed. Code: `src/paving/pile_depth_first.py`. Replay on the 28 Nov shots:

```sh
vlad/.venv/bin/python scripts/paving.py plan2 --marker-xy 0 0 --joint-mm 3 --pile-model depth-first \
  --view pile=data/runs/phase1-bed-pile-ryE24a/wrist-captures/204748_pile_one_high \
  --view close=data/runs/phase1-bed-pile-ryE24a/wrist-captures/204835_pile_close
```

Live, use `--view pile=<pile look pose> --view close=candidate`. On 28 Nov the replay found the area and the stone (193 × 99 mm), and `check_grip` then refused it: it saw a 4.8° tilt that depth puts at 1.8°, because `handeye.json` no longer matches the camera mount. Recalibrate before a live pick. A stand-alone version with drawings is `vlad/block_detection/depth_first_pick.py`.

**Pickup by detection.** Run it offline on the saved scans first, then in the simulator, then with a fake robot. Nothing moves in any of these:

```sh
vlad/.venv/bin/python vlad/block_detection/pick_pipeline.py --far data/johan-handeye/scan1 --close data/johan-handeye/scan2
vlad/.venv/bin/python vlad/block_detection/pick_pipeline.py --far data/johan-handeye/scan1 --close data/johan-handeye/scan2 --sim
vlad/.venv/bin/python vlad/block_detection/pick_pipeline.py --live --fake
```

`--far` and `--close` also accept capture folders, for example `data/captures/<session>/<HHMMSS>_stack_far`. Each run writes `far.jpg`, `close.jpg` and `log.json` under `data/vlad-blocks-dataset/pick_runs/<time>/`. These show all candidates with their layer, the reasons each was rejected, the chosen stone, the cup footprint and every planned move.

On the robot, run it only with the operator, on the laptop cabled to the robot and camera. It takes both scans itself and asks before every move:

```sh
vlad/.venv/bin/python vlad/block_detection/pick_pipeline.py --live --real
```

Before the first real grip:
- Touch one stone top slowly and note the flange z. Pass it as `--pressed-z` (pressed height on the layer that the close scan reads as `--layer-z`), or correct `--depth-bias`.
- Confirm the cup offset with a ruler on a held stone (`--cup-offset ACROSS ALONG`, default `30 0`).

Check on turned stones from photos (no robot):

```sh
vlad/.venv/bin/python vlad/block_detection/check_rotated_grasp.py data/vlad-blocks-dataset/iphone_rotated_2026-11-28/*.png \
  --out data/vlad-blocks-dataset/rotated_grasp_check
```

Regenerate the layout after a measured change (bed size, joint width, manhole):

```sh
vlad/.venv/bin/python vlad/paving_plan.py --g 0 --bed-size 2435
```

### Placement-policy checks before hardware

From the repository root, run the geometric comparison. It uses the Python standard library and applies the same seeded position and yaw errors to each strategy.

```sh
python3 dongyoon/paving_sequence_poc.py --rows 5000 --seed 20261128
```

The test places five parallel 195 × 95 mm stones between fixed boundaries. With a 4 mm nominal joint, a 3–5 mm test band and lower error on retry, the baseline results were:

| Strategy | Mean stones placed / 5 | All six joints in band | Mean detailed inspections including retry |
|---|---:|---:|---:|
| Easy slots first, no detailed inspection | 4.82 | 0.2% | 0.00 |
| Easy slots first, selective inspection | 5.00 | 40.5% | 8.52 |
| In sequence, selective inspection | 4.92 | 6.2% | 5.09 |
| In sequence, inspect every stone | 5.00 | 45.5% | 8.64 |

The script also tests higher placement error, retries with unchanged residual error, and a strip with 2.4 mm nominal joints. With higher initial error and unchanged retry error, no sampled strip met every joint across the policies. The 2.4 mm strip has insufficient total width for six joints of at least 3 mm. These figures are outputs of an illustrative geometry model with injected error. Confirm camera accuracy, herringbone fit, grip and bedding behavior in the corresponding physical tests. [POC model and parameters](../dongyoon/paving_sequence_poc.py#L70)

With the arm stationary, hand-lay a small herringbone patch on a separate test surface. Take photos from a repeatable viewpoint before and after each placement, including the new stone and its neighbors. Compare an open-front sequence with easy slots first on the same starting arrangement. Use the layout projection to identify the patch and close RGB to measure the facing edges. Measure both ends of each joint independently with a suitable gauge and record the accepted camera error before scoring the images.

| Scenario | Expected result |
|---|---|
| Open slot with a correctly placed stone | Confirm presence and lack of encroachment. The close image or later batch check agrees with the physical gauge. |
| An easy placement would close access to another slot | Preview flags the loss of access before placement and selects another feasible slot or brings the affected slot forward. |
| Narrow slot, with and without enough measured clearance | Accept the feasible case only when the stone, joints and approach fit within the measured margins. Defer the undersized case before insertion. |
| Offset or rotated stone blocks the next slot | Keep its actual footprint marked as occupied. Propose a corrected target when the measured space permits it. Compare a hand-corrected after image with the original and with the gauge. |
| Edge hidden by the arm, shadow or an overlapping view | Mark the result inconclusive and request a clearer view. Release evidence alone leaves the result unverified. |

Record the plan order, measured gaps at both ends, each inspection decision, any changed order, verified placements, retries and unresolved slots. Compare total time and manual interventions as well as coverage when physical timings are available. Use the [GoFa simulator](../src/paving/robot/sim.py#L1) separately to preview approach, carry and withdrawal for the selected poses.

### 2. Set up the physical scene

1. Reuse the [A3 wrist-calibration sheet](../johan/paving/calibration/charuco_A3.pdf) or print the [four-tag grid](../nick/reference-board.svg) at actual size. Run2 automatically recognizes either. The A3 checkerboard measures 378 × 252 mm with 42 mm squares. The four-tag pattern measures 100 × 100 mm. Fix it flat at paver-top height with its axes aligned to the digital layout. For A3, hold the page in landscape with the printed caption below the checkerboard. Use the bottom-left corner of the checkerboard itself for `--marker-xy X Y`. For the grid, use the bottom-left of the active tag pattern. Include the whole sheet in the initial bed view. Leave the board fixed to the bed through both setups.
2. Confirm the camera mounts and cup geometry match their calibration. Park the Husky with the next bed patch and pile within reach. Capture an overview. If the wide camera sees both targets, use it for discovery. If it misses one, use a wrist overview for that target.
3. Choose an identifiable reference stone and slot for checking predictions. Record their independently measured locations relative to the current arm base, their orientations and the relevant surface heights. Agree on acceptable center, angle, height and joint errors from the actual stone, cup footprint and slot clearances before reviewing predictions.

### 3. Preview two setups before commanding a pick

**Test active discovery first.** Replay a set of labeled overview and wrist captures before enabling wrist observation moves. Include one scene where the first image resolves both targets, one where a changed angle reveals a hidden pile, and one where every view misses the marker. Verify that the program respectively finishes immediately, requests a useful second view, or stops with the missing marker identified. Check that a temporary obstruction can be resolved with a stationary burst before moving the arm.

For the supervised camera-only trial, keep the Husky parked and the gripper empty. Review the available viewing paths for the current scene, set a time or view limit, and run discovery. Log the requested viewpoint, reason, actual pose, timestamp, still or clip and resulting estimate. A blocked path must yield another eligible view or a stop. Run discovery again after reparking for setup B. Pass when it recovers both references within the agreed measurement limits in observable scenes and exits explicitly in the missing-marker case. No stone handling is part of this trial.

These steps require the perception integration described in Plan 2. Preview mode should produce images and target coordinates without issuing a pickup or placement command.

| Setup | Operator action | Evidence to retain |
|---|---|---|
| A | Observe the marker, exposed stone and empty slot. Inspect the plan overlay near the target and on a second visible reference farther away. | Overview, close RGB and depth, camera poses at capture, plan order, predicted pick and place poses, and differences from the independent measurements. |
| B | Move the pile and repark the Husky. Acquire fresh views and independent measurements. Run the same preview without supplying either target from setup A. | The same evidence, including which stone and slot were selected and the measured errors for this parking position. |

Proceed to one cycle when both setups identify the intended targets, fit the measured slot and meet the agreed error limits. If either fails, use the overlay to distinguish a wrong bed alignment from a pile detection or cup-offset error. Reacquire a view when edges or depth are ambiguous.

### 4. Run one supervised cycle after integration

1. With the Husky parked, refresh the slot and pickup observations. Have the on-site operator review both targets, the open approach and the carry path.
2. Pick one stone and confirm it is held after the check lift. On a failed grip, use the runner’s failed-grip handling and end the attempt.
3. Set the stone straight down at the verified seated height, release and withdraw. Return to the close empty-slot wrist view for the after-depth capture. Check the reported center, yaw and top height against independent measurements. Measure both ends of the joint with a gauge.
4. Record the plan order, setup, grip result, placement measurements and image paths. Mark the outcome **verified**, **out of tolerance** or **inconclusive**. Keep a completed motion with missing inspection evidence in the last category.

For the repeatability demonstration, repeat the verified cycle from the second parking position with fresh observations. Keep captures and run logs in a new run directory under `data/`. Record operator interventions and any taught coordinates used so the team can tell which steps actually worked without reteaching.

### 5. Verify one supervised replacement

After the offline inspection checks and both one-stone setups pass, use a clearly misaligned stone in an open test slot. Confirm its actual pose and the corrected target against physical measurements. Check pickup, approach and withdrawal clearance with the operator, verify the grip after lifting, and allow one replacement. Compare the before and after images and gauge readings. Pass when the corrected stone meets the agreed limits and the next slot remains reachable. Log a failed grip, uncertain result or remaining fit issue and hand the affected area back for operator review.

## Run 5 open-front slide-in

### Camera-located seats 147 and 157

`run5` runs one supervised cycle. It registers the bed marker with the wrist camera and calculates the seat from the plan and observed bedding. The candidates are 147 and 157, in that order when both are eligible. A fresh close view checks the empty seat, slide corridor and housing clearance before the pick. A blocked or uncertain candidate is skipped. `--slot 147` or `--slot 157` selects one candidate. A fresh run checks the bed again for the next paver.

```sh
python3 scripts/paving.py run5
```

The defaults assume that the printed marker starts at plan XY `(0, 0)` and the joint margin is 3 mm. Confirm both at the first prompt or pass the measured values with `--marker-xy X Y --joint-mm MM`. The wrist uses `board_view` and `pile_view` from `data/site/positions.json`. Run 5 uses `data/site/handeye.json` or a newer capture solved to `johan/paving/calibration/handeye.json`. It prints the file and capture ID before the arm moves. With only the solver output available, Run 5 uses it when the matching capture is present in `johan/paving/data/handeye/`. Use `--handeye FILE` to select an exact calibration. Use `--preview` to observe and print the targets without gripping or placing a paver. To replay saved wrist views, use `run5 camera --view ROLE=PATH` with the matching calibration and plan settings.

Pickup uses the same `pick3` code and gripper settings as the physical `row --pick-from-camera --picker depth-first` loop. Run 5 reads the gripper offset from `data/site/stack.json` at startup and prints it with the wrist calibration. It checks the grasp with the operator before carrying the paver. Run 5 slides horizontally 40 mm above the bedding, lowers vertically and retries a confirmed blocked move with the same paver up to three times. The post-release depth inspection reports whether the result can be verified.

### Five-minute demo with taught seats

`run5 demo` uses the field Run 3 wrist pickup and the common grip check and carry. The first target is `plan_158`, and `plan_157` is the second target. In the field runs using the Run 3 picker and `row`, these placement poses were hand-taught and saved in `data/site/positions.json`.

| Seat | Saved tool XYZ in ABB base mm | Plan frontier |
|---|---:|---|
| `plan_158` | (166.3, −738.1, −292.5) | Three open sides in the recorded layout |
| `plan_157` | (−95.5, −714.3, −294.0) | Two adjacent open sides after `plan_158` |
| `plan_147` | (469.4, −630.0, −296.9) | Upright seat left of stone 115, with a diagonal entry from the upper left in the plan view |

Check the current occupancy, joint fit and open sides. These coordinates and open-side directions refer to the recorded parking orientation. To update a seat, hand-guide the arm in manual mode with a centred paver flat on the bedding at the intended joint. Save the stationary flange pose with `python3 scripts/paving.py positions save plan_158` or `plan_157`.

```sh
python3 scripts/paving.py run5 demo --two
python3 scripts/paving.py run5 demo --slot 158 --execute
python3 scripts/paving.py run5 demo --slot 157 --execute
python3 scripts/paving.py run5 demo --slot 147 --execute
```

For the two-edge slide at `plan_147`, check that the seat and entry across `plan_148`, `plan_160` and `plan_172` are clear. Stone 115 on the right and stone 114 below define the corner in the plan. The close-up map is in `data/runs/run5/plan-147-candidate.png` on the shared Mac. Use `--slot 147` with the supervised recovery test to rehearse the same seat and vertical fallback.

The taught demo picks and places one paver with `--execute`. Add `--two` to pick and place both in order. `--held-only` isolates placement with a paver already on the cups. The arm carries the paver high, stages 25 mm out per open axis, and lowers until the underside is nominally 40 mm above the bedding. It moves horizontally to the taught XY at 5 mm/s and then lowers vertically at 5 mm/s. The operator checks clear joints and seating before release. A detected short move along the open-side lowering, horizontal slide or final descent retains suction. After the operator confirms contact, a clear vertical retreat, and that the obstruction is cleared and the seat remains valid, the arm retreats vertically and retries the full placement up to three times. At the slide height, adjacent pavers can still be taller than the underside, so check the measured clearance along the slide.

The wrist camera records the entry and finished placement. The tool uses taught XY, orientation and Z through the entire path. Depth reports spatial coverage and median height for review. Incomplete depth is labeled inconclusive, and the operator confirms the physical path and seating. Run logs are under `data/runs/run5/demo/`.

For offline rehearsal, run `python3 scripts/paving.py run5 demo --simulate --two --positions ARCHIVED_POSITIONS`. The simulation uses the taught `row_pick` as a stand-in for the camera detector. Use `--held-only` to start directly with a held paver. Add `--wrist-recording PATH --handeye ORIGINAL_CALIBRATION` to evaluate a saved wrist RGB-D view of the bed. Repeat `--wrist-recording` for multiple views from that calibration. The rehearsals test command order, travel and release independently of the real robot. Verify the actual joint clearance and seating on hardware.

Three saved wrist views of the bed (`205503_inspection_low`, `205440_placement_lower` and `211618_arc_grazing`) exercised the placement coverage report. Some views missed one or both planned areas, and covered views returned different surface heights. The held-paver simulation and GoFa kinematics completed the local slide and vertical seating for both taught seats. Full-cycle tests inject short horizontal and vertical moves and verify a retry with the same paver and a single release after seating.

### Supervised slide and vertical recovery test

The combined candidate map is in `data/runs/run5/plan-158-and-157.png` on the shared Mac. It uses the archived robot-laptop poses and recorded bed layout. Check the current neighbours, including whether `plan_144` is occupied.

Run the [test command](../dongyoon/run5_slot_test.py) from the repository root in the robot laptop's Python environment. Rehearse the normal slide, the switch from a short slide to vertical recovery, and a direct vertical placement with two simulated contacts.

```sh
python3 -m dongyoon.run5_slot_test --two --simulate
python3 -m dongyoon.run5_slot_test --two --simulate --simulate-contact both
python3 -m dongyoon.run5_slot_test --two --simulate --method vertical --simulate-contact vertical
```

Each hardware trial starts with a centred paver held by both cups. Put the flange within 60 mm horizontally of the verified seat, 150–220 mm above it and in its taught orientation. Check the current parking and bed height. Check the full paver, cup and camera sweep at 40 mm above the seat, where a 78 mm paver can still overlap a neighbour vertically. Try `plan_158` for the slide and `plan_157` for the direct vertical test if each seat is clear. Use the simulated contacts to rehearse stops, retries and limits.

```sh
python3 -m dongyoon.run5_slot_test --slot 158 --execute --handeye data/site/handeye.json
python3 -m dongyoon.run5_slot_test --slot 157 --execute --method vertical --handeye data/site/handeye.json
```

If the default `data/site/positions.json` lacks a seat, supply the current robot laptop positions with `--positions`. `--handeye` adds before and after wrist recordings when the camera is available. A located short move or rejected seating check keeps suction on and asks the operator to confirm contact, grip and a clear vertical withdrawal. Following a controller stop, check the pendant event and restore Auto and RAPID while stationary before confirming. The program lifts in place, then requires a measured correction and fresh clearance confirmation. There is one vertical attempt and up to two retries. An off-path stop, unknown grip, unavailable correction or exhausted retries stops the test. The valve output confirms the requested suction state. The operator checks the physical seal at both cups.

For operator-assisted recovery, enter the measured **flange** deltas from the taught seat in ABB base coordinates. The prompt takes XYZ in millimetres and roll, pitch and yaw in degrees. Enter `stop` when the correction cannot be measured. For automatic pose measurement, supply `--grip-mm ALONG DOWN ACROSS` measured from the flange to the centred paver top in local +X, −Y and +Z. The camera must see the full held top at carry and approach heights. The archived wrist calibration and nominal grip project a clipped outline at both seats. Use a calibrated fixed view with `--wide-calibration`, or use operator measurements. When depth alignment is enabled, an inconclusive depth fit stops the trial.

Assess physical support on the bedding and clearance around the paver before releasing it. A reached flange pose alone gives no evidence of support on uneven sand. After withdrawal, check for rocking, measure the joint at both ends and compare the paver top with its neighbours. Confirm the verdict and save the readings with the camera evidence and motion log under `data/runs/run5/slot-test/`. A released paver that fails inspection needs operator review.

### Automatic slot selection experiment

`run5 auto` uses the green and yellow herringbone plan as a placement policy. Green marks an empty rectangular slot with a laid edge and at least two adjacent, observed free sides. Yellow marks an observed slot to leave for manual fitting or a later survey. Selection prefers three free sides when the placement would preserve neighbouring entries. The team's `#144 → #143 → #145` example illustrates why slot 144 goes first when all three are reachable. Run 5 recalculates the order from the observed bed at each invocation. The original team preview is on the shared Mac at `data/paving-placement-preview/paving-placement-in-chat.png`.

### Placement sequence

1. Select a green candidate. Stage toward the free side opposite each laid edge, 25 mm per open axis in bed coordinates. A close depth view checks the empty seat, the full swept footprint, the laid edge and camera housing clearance. The automatic inspection view tries the next eligible slot if a candidate fails those checks.
2. Pick one paver, confirm the grip and align it at carry height. Move sideways at carry height, at least one paver height plus 10 mm above the low entry. Recheck the held paver's position and tilt at the offset before lowering.
3. Lower in the open space until the underside is nominally 8 mm above its bedding plane. Slide toward the laid edge or corner at 5 mm/s, keeping suction on while lowering the last 8 mm along the slide. The endpoint is the measured seat with the configured joint clearance. The tool stops at the programmed seat and uses position control.
4. Confirm flat seating and release. Repeat the close depth view to measure the center, angle and height. A short move, uncertain held alignment or declined release stops the cycle with suction on while the stone is held. If a placement ends with an uncertain depth result, check that stone before starting another cycle.

### Commands

Run from the repository root using the robot laptop's camera and controller environment. Supply the measured marker coordinates and joint clearance, the current wrist calibration and a taught pile view for this parking position. The installed wrist camera can clip the held paver. When it does, use a calibrated fixed depth camera covering both carry-height positions.

```sh
python3 scripts/paving.py run5 auto --help
python3 scripts/paving.py run5 auto --live --bed-survey-goal slot \
  --marker-xy "$MARKER_X_MM" "$MARKER_Y_MM" --joint-mm "$JOINT_MM" \
  --handeye data/site/handeye.json --bed-view board_view --pile-view pile_view
```

The live preview can move the empty wrist for observations. Use `board_view` if it is taught for the current marker and parking position, or substitute the correct taught name. `--bed-view current` starts from the current wrist view. Add `--execute` during a supervised robot slot after reviewing the preview. If the wrist cannot see the held paver, also add `--wide-calibration PATH`. Run 5 picks and inspects one paver per invocation. After a verified placement, repeat the command to extend the front using fresh observations.

Replay without connecting to the robot using `--view bed=BED_CAPTURE --view pile=PILE_CAPTURE --view close=CLOSE_CAPTURE` in place of `--live`. Use captures and calibration from the same parking position. For paired inspection replay add `--before-inspection-scan BEFORE --inspection-scan AFTER`. Run folders under `data/runs/run5/` contain the green and yellow overlays, target and slide direction in `report.json`, slot rejection reasons, and `motion.json` for execution.

### Evidence and validation

The saved overhead frames show the open side of the front and a successful straight set-down. Johan's later `plan_146` attempt caught a neighbour while holding the stone 60 mm above the seat. The earlier half-depth slide also jammed between opposing ends. These observations informed the high lateral transfer and the exclusion of tight slots. The 25 mm and 8 mm values are initial settings for a supervised trial. The shared host has the overhead frames under `data/runs/guarded-placement-offline.IWxoQv/` and the 04:06–04:12 field notes in Johan’s 29 November agent session. [Earlier jam record](../johan/paving/calibration/grasp.json)

Offline tests exercise the example order, an obstacle at the diagonal corner, missing depth, a missing laid edge, a shifted held paver, short slide travel and a declined release. On two archived wrist frames, all 20 diagnostic corridors were rejected because of raised depth returns. These were trial regions on the archived frames, separate from the plan registration. Hardware validation of the slide and camera coverage is pending. [Run 5 tests](../tests/test_run5.py)
