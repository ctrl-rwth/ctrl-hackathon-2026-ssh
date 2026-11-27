# 03 — Localisation, perception & QA metrics for precise placement

Research agent, 2026-11-27. Scope: how a GoFa CRB 15000 on a Husky A200 can place paving stones with
mm-level joints, and how to prove it to the jury. Numbers carry their source; my own estimates are
marked **(est.)**. Uncertain or weakly sourced claims are marked **(unverified)**.

## 1. What accuracy do we actually need?

- German paving practice (ATV DIN 18318, VOB/C) targets a **joint width of 3–5 mm** for concrete pavers
  up to ~10 cm thick and 5–8 mm from 12 cm upward (Rinn laying handbook:
  https://www.rinn.net/fileadmin//media/rinn/Produkte/Systeme/Stadtwelt/Magnum_10_cm/Rinn-EBHW_Nr_30_und_31.pdf ;
  DIN 18318 table of contents: https://www.din.de/en/wdc-beuth:din21:118589401/toc-1527850/download).
  The tolerance on that width is quoted inconsistently in secondary sources (±2 mm vs ±3 mm)
  **(unverified; norm text not read)**.
- So the **relative** error between neighbouring stones must be about **±1–2 mm**. The absolute
  error of the whole field against the plan can be larger (cm) without the jury seeing it, as long
  as joints stay straight.
- Arm: ABB states GoFa repeatability of **0.02 mm** (current ABB datasheet:
  https://library.e.abb.com/public/aee0753e17a34985b6230dca80b1895a/9370_GoFa%2010&12_Datasheet_digital_v2.pdf);
  older third-party sheets say 0.05 mm (https://robodk.com/robot/ABB/CRB-15000). GoFa 5 = 5 kg payload,
  950 mm reach (same sources). **The arm is not the bottleneck. Knowing where the base and the stone are is.**
  Check stone mass against 5 kg incl. gripper — a 20×10×8 cm concrete paver is roughly 3.5–4 kg **(est.)**.

## 2. Localisation / placement methods compared

| Method | Expected accuracy | Effort (48 h) | Source / notes |
|---|---|---|---|
| Wheel odometry (Husky, skid-steer) | ~1–2 % of path; slip in turns over-reports rotation | none (built in) | Husky study ~1.5 % over 250 m: https://arxiv.org/pdf/1809.06472 ; slip note: https://answers.ros.org/question/65397/husky-a200-robot_pose_ekf . Only good for coarse driving. |
| Odometry + IMU EKF (robot_localization) | better heading, still cm-dm drift over metres | low | Same skid-steer drift problem: https://arxiv.org/pdf/2404.02515 . Coarse only. |
| 2D/3D lidar SLAM | cm-level **(unverified, no primary figure found)** | medium; useless on a flat, featureless bedding area | Gawel et al. note mobile robots usually get only cm relative accuracy from on-board sensing: https://arxiv.org/abs/1912.01870 |
| Robotic total station + prism on end-effector | instrument 2 mm ± 2 ppm; system result avg ±3 cm, peak ±7 cm (drift over time with flexible setup) | high; needs device + integration | Ercan et al., ISARC 2019 (Hilti POS 150): https://www.iaarc.org/publications/fulltext/ISARC_2019_Paper_193.pdf . Overkill/unavailable. |
| AprilTag map seen by base cameras (far, 0.3–0.7 m+) | ~1 cm mean (x), errors grow fast off-axis (up to ~16 cm at oblique yaw before correction); ~0.8 cm after yaw correction | low–medium | Abbas et al. 2019, Sensors: https://pmc.ncbi.nlm.nih.gov/articles/PMC6960891 . At 2 m a 16.4 cm tag gave 1.6–3.4 cm error: https://arxiv.org/pdf/2502.03510 |
| AprilTag/ArUco seen by **wrist camera, close & fronto-parallel**, several tags | sub-mm to mm claimed possible at small distances **(unverified for our setup)** | low | Claim + citations in https://arxiv.org/pdf/2509.17345v3 . Arm lets us choose viewpoint = remove the dominant yaw/oblique error source found by Abbas et al. |
| ETH In situ Fabricator (AprilTags + on-board cameras, registration to a reference scan) | requirement 1–5 mm at end-effector; brick wall, 14 repositionings, **max 7 mm** assembly error; stack "sub-cm" | high (research system) | Giftthaler et al.: https://arxiv.org/pdf/1701.03573 ; Gawel et al. sub-cm EE accuracy with on-board sensing: https://arxiv.org/abs/1912.01870 . Key idea we copy: **localise against the already built structure, not a global frame**. |
| **Relative placement**: eye-in-hand camera measures edges of last laid stones, place new stone relative to them | limited by image resolution + hand-eye calib; ~0.2–0.3 mm/px at 30 cm FOV over 1280 px **(est.)** → 1 mm realistic **(est.)** | medium | Same principle as In situ Fabricator feedback. Errors do not accumulate per station, but **can accumulate along a row** → re-anchor to tags/reference edge every N stones. |
| Contact-based: push stone against neighbour / reference edge (spacer nubs or a 4 mm spacer) | joint = spacer size; mechanically self-correcting **(est.)** | low if stones have spacer nubs; medium otherwise | GoFa has torque sensors in all 6 joints, used for contact stop (https://new.abb.com/products/robotics/robots/collaborative-robots/crb-15000). RobotWare Force Control assumes a force sensor; users report it failing on a sensorless GoFa (https://tech-community.robotics.abb.com/t/gofa-fcloadid-and-fcgetforce/11971 , https://tech-community.robotics.abb.com/t/how-can-i-solve-50345-error-force-control-supervision-error/11863). **Don't plan on true force control; at most slow moves + contact stop, or a passive compliant gripper.** |
| Depth camera (e.g. RealSense D405) for heights / lippage | ±2 % at 50 cm (official); <1 mm object detection at 7 cm | low | https://intelrealsense.com/depth-camera-d405/ . Good for height step and "is the stone seated", too noisy for joint width at range — use RGB edges for joints. |

## 3. Calibration (needed for anything camera-based)

- **Intrinsics:** calibrate with a **ChArUco** board; OpenCV docs say ChArUco corners are much more
  accurate than plain marker corners and tolerate partial views
  (https://docs.opencv.org/4.x/da/d13/tutorial_aruco_calibration.html ,
  https://docs.opencv.org/3.4/df/d4a/tutorial_charuco_detection.html). For ChArUco detection the docs
  recommend turning marker corner refinement off; for single markers `CORNER_REFINE_SUBPIX` exists
  (https://docs.opencv.org/3.4/d9/d6a/group__aruco.html).
- **Hand-eye (eye-in-hand):** `cv2.calibrateHandEye` with methods TSAI (default), PARK, HORAUD, ANDREFF,
  DANIILIDIS; needs ≥2 motions with non-parallel rotation axes, use many more
  (https://docs.rs/opencv/0.26.0/opencv/calib3d/fn.calibrate_hand_eye.html ,
  https://cmu-mfi.github.io/rtc/Vision/Tutorials/calibration.html). Run 2–3 solvers and compare —
  disagreement > ~1 mm means bad data **(est.)**.
- **ROS 2 tooling:** `easy_handeye2` (port of easy_handeye) samples robot + tracker poses via tf,
  computes eye-in-hand/eye-on-base via OpenCV, stores and republishes the result as tf, has an rqt
  evaluator and optional MoveIt auto-sampling (https://github.com/marcoesposito1988/easy_handeye2).
  If the starter repo lacks MoveIt for the GoFa, a 30-line script around `cv2.calibrateHandEye` is faster.
- **Tag size must be exact** — a 1 % size error ≈ 7 mm range error at 70 cm for an 8 cm tag
  (forum estimate, https://community.stereolabs.com/t/accurancy-on-robot-arm/11237?page=2 , **unverified**).
  Measure printed tags with calipers; glue to rigid flat plates.
- **Robot driver:** GoFa runs OmniCore; ROS integration is via EGM/RWS (EGM = RobotWare option 689-1:
  https://github.com/ros-industrial/abb_libegm ; GoFa community driver, ROS 1:
  https://github.com/MerlinLaboratory/ABB_omnicore_ros_driver). Wait for the organisers' starter repo.

## 4. Measuring joints and alignment from images

Pipeline per check image (wrist camera pointing straight down, ~25–35 cm above the stones):
1. Undistort; get the camera pose from tf (base + hand-eye) → compute a **homography to the ground
   plane** so pixels = mm (or rectify using a ground tag in view as metric reference).
2. Segment stones vs joints: joints are dark/shadowed gaps → adaptive threshold or Canny + morphological
   close; alternatively depth discontinuity from a close-range depth camera.
3. Fit each stone edge with `cv2.fitLine` (robust: `DIST_HUBER`) or `minAreaRect` on stone contours.
4. Joint width = perpendicular distance between facing edge lines, sampled at several points along the
   joint (min/mean/max); stone yaw = edge-line angle vs plan axis.
5. Compare with the plan: centroid error (dx, dy), yaw error, joint width per side.
- Sanity: validate pixel-to-mm with a feeler gauge / known 4 mm spacer in the image before the demo.
- In the provided sim, ground truth poses are available → unit-test the metric code there first.

## 5. Place-measure-correct loop (visual servoing light)

Full image-based visual servoing (continuous control) is not worth it in 48 h. Use **look-then-move**:
place → lift camera → measure → if |error| > threshold (e.g. joint outside 3–5 mm or yaw > 0.5°
**(est.)**) re-grip and shift by the measured error → re-measure; cap at 1–2 corrections per stone so
area/time doesn't collapse. Pre-place offset trick: place ~1–2 mm "too far" from the neighbour and
correct toward it, so corrections are always in one direction **(est.)**.

## 6. Recommended pipeline (ranked by accuracy-per-effort)

1. **Reference frame = physical reference edge + 3–4 AprilTags (e.g. tag36h11, ~6–10 cm) on rigid plates
   next to the field**, measured once relative to the edge. Plan coordinates live in this frame. (low effort, big win)
2. **Coarse driving on odometry/IMU only**; stop at a few pre-planned stations; never trust odometry for placement.
3. **Station re-localisation with the wrist camera:** arm moves camera above 2+ tags, close and
   fronto-parallel, average multiple frames → base pose in plan frame. (low effort)
4. **Grasp-offset correction:** one top-down image of the stone on the pallet (or in the gripper)
   before picking → corrects stone yaw/offset in the gripper. (low–medium)
5. **Relative placement:** for each stone, image the already-laid neighbours and place relative to
   their edges, using the plan only for *which* neighbour and nominal joint. Re-anchor to tags every
   row to stop drift along long rows. (medium, the core of accuracy)
6. **Measure-correct** loop from §5 + log every stone's metrics. (medium)
7. **Mechanical help:** slow approach toward the neighbour with contact-stop, or stones with spacer
   nubs / a gripper with a fixed spacer finger. Only if the hardware allows it — check at kickoff.
8. Skip: lidar SLAM for placement, total station, true force control on GoFa.

## 7. Automatic "joint & alignment check" report (deliverable 3)

Generate per run, automatically, from the final orthophoto (stitched top-down wrist images, each
rectified to the plan frame) plus the per-stone logs:

| Metric | Definition | Why the jury cares |
|---|---|---|
| Joint width mean / std / min / max (mm) | all joint samples | headline "laying accuracy" |
| % joint samples within 3–5 mm | vs DIN 18318 target band | ties to real trade standard |
| Joint-line straightness (mm) | RMS and max residual of a line fit through each continuous joint line; also mm per metre | "joints as straight as a pro's" |
| Stone yaw error (deg) | per stone vs plan axis; mean/max | alignment |
| Position error vs plan (mm) | centroid dx, dy per stone; plus drift along each row | plan-to-reality fidelity |
| Height step / lippage (mm) | neighbour height difference from depth camera (optional) | evenness |
| Corrections per stone, interventions | count of re-grips / human touches | autonomy |
| m²/h, s/stone | timestamps | area per time |

Presentation: plan-vs-as-built overlay on the orthophoto, joints coloured green/amber/red by
tolerance, histogram of joint widths, one-line pass/fail summary. Export as HTML/PDF + CSV, and push
images + per-stone metrics + poses to the open dataset (Hugging Face) — doubles as the dataset deliverable.
Validate the measurement once with a ruler/feeler gauge on 3–5 joints and show that comparison:
a measured-vs-gauge table makes the QA claim credible.

## Implications for our team

- **Accuracy comes from the wrist camera, not from the rover.** Invest in one solid camera mount,
  intrinsic + hand-eye calibration on day 1 (morning); everything else depends on it.
- Localise **relative to the laid stones and a reference edge**, like ETH's In situ Fabricator — absolute
  rover pose only needs a few cm.
- The QA report is cheap to build (OpenCV lines + homography) and directly hits a deliverable and the
  accuracy criterion; start it early against sim ground truth.
- Questions for kickoff: camera(s) available and where mounted; stone size/mass/spacer nubs; gripper
  type; joint width in the plan; is there a reference edge; GoFa interface (EGM/RWS) in the starter repo;
  does the GoFa have any force/contact API we can use.
- Biggest risks: hand-eye calibration quality, lighting/shadows in joints (bring a ring light or
  diffuse light), drift along rows, payload limit (5 kg) with heavy stones.

## Sources not fully verified
- RealSense D405 RMS at 7 cm, tag-size sensitivity and sub-mm fiducial claims: forum/secondary.
- Lidar SLAM accuracy for our setting: no primary number found.
- DIN 18318 tolerance on joint width: norm text not read.
