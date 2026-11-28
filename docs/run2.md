# Run 2 — camera-guided paving field runbook

**28 November 2026.** Use this runbook to test the [camera-guided paving plan](plan2.md). The recorded-scan commands below work in the shared checkout today. The shared launcher now exposes `plan2` for recorded views and `run2` for replay, supervised live camera discovery and one optional placement. The physical procedure below still needs commissioning on the robot.

### Timed arm slot — 30-minute field card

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

| Elapsed | Test | Pass evidence | If blocked or out of time |
|---|---|---|---|
| 0–6 min | Perception. With the base parked and gripper empty, take 3–5 high wrist stills from different poses. Use the card’s interactive capture, press Enter at each settled pose and quit with `q`. Cover different purple inner edges, laid stones, the true manhole and the marker across the set. | Check the wrist RGB and pose in the saved shots before leaving the bed. Identify a known paver corner away from the marker and record its independent base coordinates. Keep raw depth for replay. | If time runs short, save the usable views and mark the map inconclusive. A Husky overview clip helps identify the scene visually. |
| 6–9 min | Planning. Preview one numbered slot and its pickup with Run2. Save the report and the matching wrist pile and close scan names for offline comparison. | Point out the marked stone and open slot on the images. Compare predicted position, angle and height with independent measurements. Check fit and review approach, carry and withdrawal with the operator. | Save the refusal or discrepancy. If discovery stops before a close scan, record that missing view. Use a separately verified target for an independent motion test. |
| 9–16 min | Pickup. Use one supervised motion program. Film both cups landing, housing clearance and the check lift. Record which method supplied the coordinate. | The intended stone stays held. Record any shift or rotation. When measured, log the same stone’s close-scan layer Z and **pressed** flange Z in base mm, plus the ruler-measured cup midpoint offset across and along the stone. First lip contact and pressed flange height are different measurements. | Save the frame and reason for a missed grip. A taught pickup can supply a stone for the separate placement test. Leave unmeasured calibration fields blank. |
| 16–25 min | Placement. Continue the same cycle with the same held stone. | After release and withdrawal, film the stone and neighbors. Gauge both ends of the joint and the signed height step. Record all three values, the order and any manual correction. | If placement is poor, preserve the before/after pair and gauge readings before intervention. A hand-corrected stone is an assisted result. |
| 25–30 min | Repeat and film. | A second uninterrupted cycle, with provenance and measured result. Move the pile only after the first cycle passes and time permits. | Prioritize saving the first cycle, inspection images and video over starting a cycle that cannot finish. |

Timeboxes are planning checkpoints, not pauses in the robot sequence. The operator handles the held-check and release in the robot terminal. The recorder logs milestones in parallel. Use camera, operator/taught or mixed as the coordinate source so a fallback success remains distinguishable from an end-to-end camera success. Reparking invalidates previously verified base-relative targets. For a shortened slot, set the actual minutes at preparation; preserve time to measure the first placement before attempting a repeat.

**Before giving the arm back:** run `python3 nick/robot_slot.py status data/runs/arm-slot-01`, note the video filename, and confirm the files open. The session folder contains the stage record, preview/cycle reports, raw scans and overlays for the runs that were executed. To resume an interrupted recorder, repeat `start` on the same folder. Transfer the evidence folder and video from the robot laptop to the shared checkout before leaving.

**Review after the slot.** Keep Run2’s marker-based bed pose and geometry pickup as the live baseline. Vlad’s bed mapper and learned pickup run independently. Both can be scored from the wrist evidence while someone else uses the arm. On the shared Mac, run `export HF_HUB_CACHE=/Users/vlad/.cache/huggingface/hub` in the analysis terminal to use the existing detector weights. The card’s map and comparison commands use the local cache offline.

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

After the two-setup preview passes, `run2 --live --execute --inspection-view auto` reuses a wrist discovery capture that confirms the target is empty and covers the slot and surrounding reference features. Use `--inspection-view NAME` to select a different wrist pose. The program records a pre-placement view there if it has no suitable discovery capture from that pose. After the supervised placement it returns to the recorded wrist pose, captures once, and compares the detected outline with the planned outline in bed coordinates. The operator reviews the return path as for other wrist movements.

The report includes `inspection.outline_verification`, center and angle offsets when measurable, and `placement_comparison.png` when the views can be aligned. Set `--position-tolerance-mm` and `--yaw-tolerance-deg` to the agreed limits. Defaults are 2 mm and 1°. An ambiguous comparison is inconclusive. The same post-placement capture also provides surface heights and apparent dark joint widths near both ends where the edges can be resolved. Compare those estimates with a physical gauge.

Replay the paired inspection by adding `--before-inspection-scan BEFORE.npz --inspection-scan AFTER.npz` to a Run 2 replay that can select the same target. The captures must show the slot before and after placement from the same wrist view. A post-only `--inspection-scan` still reports heights and visible joints for older recordings. With a paired inspection, an inconclusive or out-of-tolerance outline produces exit code 2. The existing visible-joint requirement also applies.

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

1. Print the [marker board](../nick/reference-board.svg) at 100% and measure the active pattern across its outer edges (100 mm). Fix it flat at paver-top height with its axes aligned to the digital layout. Record the bottom-left active corner’s plan coordinates. Leave the board fixed to the bed through both setups.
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
3. Set the stone straight down at the verified seated height, release and withdraw. Return to the recorded pre-placement wrist view and capture the placed stone and its neighbors together. Compare the outline overlay, then measure both ends of the joint and the height step physically and compare them with the camera estimates.
4. Record the plan order, setup, grip result, placement measurements and image paths. Mark the outcome **verified**, **out of tolerance** or **inconclusive**. Keep a completed motion with missing inspection evidence in the last category.

For the repeatability demonstration, repeat the verified cycle from the second parking position with fresh observations. Keep captures and run logs in a new run directory under `data/`. Record operator interventions and any taught coordinates used so the team can tell which steps actually worked without reteaching.

### 5. Verify one supervised replacement

After the offline inspection checks and both one-stone setups pass, use a clearly misaligned stone in an open test slot. Confirm its actual pose and the corrected target against physical measurements. Check pickup, approach and withdrawal clearance with the operator, verify the grip after lifting, and allow one replacement. Compare the before and after images and gauge readings. Pass when the corrected stone meets the agreed limits and the next slot remains reachable. Log a failed grip, uncertain result or remaining fit issue and hand the affected area back for operator review.
