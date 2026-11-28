# Run 2 — camera-guided paving field runbook

**28 November 2026.** Use this runbook to test the [camera-guided paving plan](plan2.md). The recorded-scan commands below work in the shared checkout today. The shared launcher now exposes `plan2` for recorded views and `run2` for replay, supervised live camera discovery and one optional placement. The physical procedure below still needs commissioning on the robot.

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
