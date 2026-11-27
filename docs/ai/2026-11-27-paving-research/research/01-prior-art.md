# 01 — Prior art: robotic paving and robotic construction assembly

Research agent, 2026-11-27. Every number has a source URL. "Vendor claim" means manufacturer or
dealer marketing that has not been independently measured. Where no number could be found, we say so.

## 1. Commercial paving machines

**Tiger-Stone (Vanku BV, NL).** A wide gantry that rolls backwards. Workers on a platform take stones
from a hopper and place them by hand on an inclined sliding board in the chosen pattern. Gravity then
"push[es] the stones in the road with precision and pressure", and a kerb feeler steers the machine.
The Tigerstone 6000 is 6 m wide and rated "normal: 300 m²; up to: 500 m²" per day. No accuracy figure
is given. It automates transport and settling, not the pick or the pattern: humans still arrange
every stone. Source: https://www.bygma.dk/globalassets/proff/inspirationssider/brolaeggermaskine_tigerstone_vanku/tigerstone-brochure-en.pdf

**Optimas PaveJet S24 2.0 (DE), a clamp-based laying machine.** This class of machine is standard in the
DACH region; that Schlun Bau's crews know it is our assumption. A hydraulic 6-arm clamp ("Multi6 M")
picks a whole factory-made layer (0.6–1.5 m², about 130–550 kg) and sets it down in one go. It can shift
stones into running bond and lay herringbone. Optimas claims "more than 1000 m² … per day" in 20 s
cycles under optimum site organisation. An operator positions each layer from the cab with
semi-automatic clamp functions; the page mentions no GPS or vision guidance.
Source: https://optimas.de/en/paver-laying-machine-pavejet-s24-2.0/126721

**Vacuum laying devices (Optimas, Probst).** The Optimas vacu-mobil e lifts up to 12 stones at once
(https://optimas.de/en/products/paving/vacuum-laying-technology/vacu-mobil-e). A dealer claims the
Vacu-Mobil Allrounder lays about 220–370 m²/day (2,400–4,000 ft²)
(https://www.pavetool.com/collections/optimas/products/vacu-mobile-allrounder-1). The Probst
VM-X-PAVERMAX carries up to 700 kg and has optional "automatic programs"; Probst gives no speed or
accuracy figure (https://directindustry.com/prod/probst-gmbh/product-62557-1263923.html). All of
these are operator-driven, with the operator closing the loop by eye.

**Robostreet Streetwise 1200 (NL, about 2006).** The closest predecessor to our task: a tracked
carrier whose robot arm picks each stone from pallets loaded at the rear and lays it individually. The
operator enters stone size, pattern and width. Positioning uses "GPS and a camera-based Vision-System".
The trade article, quoting the maker, reports about 1,200 units/h ("up to 210 m²/h depending on unit
size") and mm-level accuracy. Edges are laid by hand. We found no evidence that it reached the market.
Source: https://www.pavingexpert.com/news100

**Startups 2020–2026.** We found **no** funded startup doing autonomous laying of paving stones. Penta
Automazioni (IT) reportedly showed robotic "precision laying of paving blocks" at bauma, but we could
not open the article (HTTP 403), so it is unverified
(https://www.globalhighways.com/news/penta-automazioni-industriali-showcases-robotic-technology-block-panels-0).
Pave Robotics (YC W25) seals cracks in asphalt (https://ycombinator.com/companies/pave-robotics).
Neighbouring fields are active: bricks (FBR, Monumental, Construction Robotics) and blocks (Buildroid,
https://www.therobotreport.com/buildroid-ai-expands-simulation-first-robotics-platform-u-s-sites/).

**Research: "Paving 4.0" (HTWG Konstanz + OTH Regensburg, Interreg, until 07/2028).** An assistance
system for human pavers, not a robot. A webcam watches a sand bed framed by 4 QR codes; each stone in
the digital plan has a number, position and orientation; an AI detects the laid stones and compares
them with the plan, with feedback on a tablet or AR glasses. In the lab it gave "reliable positional
feedback for most stones" with "tolerances in the centimetre range". Failures: rotated stones gave
inconclusive results, occluded stones were lost, height could not be measured, and irregular granite
edges confused the model. Planned fixes: more cameras, LiDAR for height, raised markers, checking the
whole pattern. Strabag and Max Bögl ran pilots. Its "plan vs. as-laid" check is our "check of joints"
deliverable. Source: https://www.oth-regensburg.de/en/discover/the-ai-knew-nothing-of-paving-stones

## 2. Research and commercial robots for assembly and laying

**ETH In situ Fabricator (IF).** A tracked mobile manipulator that built an undulated brick wall
(6.5 m × 2 m, 1,600 bricks) from 15 base positions. An end-effector laser range finder sweeps point
clouds, and every new scan is matched to *one fixed initial reference scan*, so drift does not
accumulate over the 14 relocations. That reference is aligned to the CAD model via pillars and floor,
and the design is adapted to the measured pillars *before* building. Result: "maximal assembly error
of 7 mm" over the wall, against a 1–5 mm end-effector design target. Limits: scan matching assumes a
mostly static scene, tracked motion on uneven ground is hard to model, and bricks were fed by hand.
Sources: https://ar5iv.labs.arxiv.org/html/1701.03573 ;
https://www.technologyreview.com/s/603429/robotic-fabricator-could-change-the-way-buildings-are-constructed/

**Technion "Sense-and-Act" tile setter (Kahane & Rosenfeld, ISARC 2003)** is the most transferable
idea we found. Its diagnosis: small errors in base pose, mapping and arm motion add up to "several
millimeters"; block laying and tiling need 2–3 mm, which global site mapping (3–5 cm in cited work)
cannot deliver. So each element must be sensed and corrected in real time. Method: park the base
roughly (about ±10 cm), calibrate locally, make a fast gross arm move, then iterate close-range cycles.
A CCD camera and 5 laser-line projectors on the suction gripper measure where the laser lines break
across the joints with the *already-laid neighbouring tiles*, giving x, y and angle offsets. Each tile
is placed relative to its neighbours, not to global coordinates. Lab result: 0.2 mm linear error
(acceptable) and 0.3° angular (judged unacceptable; 0.1° expected with an extra camera and laser). A
human had to set the first row and column. Source: https://www.iaarc.org/publications/fulltext/isarc2003-18.pdf

**Bricklaying with Boston Dynamics Spot (arXiv 2610.27472, 2026).** Brick poses come from CAD;
AprilTags localise the robot. Over 10 runs of a 14-brick curved wall, per-run mean errors were below
10 mm and 1.5°, but the RMSE over all runs was **27.72 mm and 2.06°**. The paper notes that other mobile
manipulators report grasp accuracies of only ±30–50 mm. Source: https://arxiv.org/abs/2610.27472

**FBR Hadrian X (AU).** A truck-mounted boom laying blocks, with "Dynamic Stabilisation Technology"
(laser tracking) to compensate for boom motion. Its factory acceptance test reached an effective
330 blocks/h on a 751-block structure (requirement 285/h); 360/h peak and 500/h rated are reported
(https://www.fbr.com.au/view/news-articles/20240227105941 ;
https://electronics360.globalspec.com/article/22916/bricklaying-robot-stacks-360-blocks-an-hour-to-speed-up-homebuilding).
We found **no public mm accuracy figure**. FBR patents describe measuring the brick's 6-DoF pose *in the
gripper* by camera ("preferably sub-mm" goal) and scanning laid bricks to adjust later courses
(https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12002240). These are targets, not results.

**Construction Robotics SAM100 / MULE (US).** SAM, a semi-automated mason, is reported at
800–1,200 bricks/day (2015) and later 2,000–3,000/day; a company-linked cycle is about 200 bricks/h. The
sources disagree, so treat these as ranges. Humans still load bricks and mortar and clean the joints.
MULE only assists lifting (up to 135 lb).
Sources: https://www.technologyreview.com/2015/09/02/10587/robots-lay-three-times-as-many-bricks-as-construction-workers/ ;
https://www.therobotreport.com/robotic-bricklayers-gear-up-for-construction-demand/

**Monumental (NL, bricks).** Crane-like laying robots fed by separate supply robots for bricks and
mortar. No accuracy figures are published; its lessons are in §3.
Source: https://www.therobotreport.com/what-bricklaying-has-taught-monumental-about-robots-construction/

**Floor-tile robots.** A 1996 CMU platform used omnidirectional drive, stereo cameras, a light-striper
and a *compliant* placer, with a benchmark of 24 s per tile to match a human
(https://ri.cmu.edu/?p=14122). A patent claims tile gaps down to 0.2–0.3 mm with a suction-cup mobile
arm, a claim rather than a measurement (https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11739542).

**Paving-specific academic work is thin.** Lee et al. (ISARC 2009) describe a mobile manipulator for
brick paving that generates laying patterns with a "Fast Algorithm" based on Steudel's algorithm; the
abstract gives no numbers (https://www.iaarc.org/publications/proceedings_of_the_26th_isarc/optimal_manipulation_trajectory_and_laying_pattern_generation_algorithm_for_handling_robot.html).
Bryson et al., "Fully autonomous robot for paving operations", was title-only in what we could find
(https://scholars.uky.edu/en/publications/fully-autonomous-robot-for-paving-operations/fingerprints/).

## Summary table

| System | Type | Speed | Accuracy | Method | Source |
|---|---|---|---|---|---|
| Tiger-Stone 6000 | Gantry; humans arrange, gravity sets | 300 (up to 500) m²/day (vendor) | n/a | Manual pattern on slide board; kerb steering | [brochure](https://www.bygma.dk/globalassets/proff/inspirationssider/brolaeggermaskine_tigerstone_vanku/tigerstone-brochure-en.pdf) |
| Optimas PaveJet S24 2.0 | Clamp machine, whole layers | >1000 m²/day, 20 s cycles (vendor) | n/a | Operator plus 6-arm clamp; semi-automatic | [optimas.de](https://optimas.de/en/paver-laying-machine-pavejet-s24-2.0/126721) |
| Optimas Vacu-Mobil Allrounder | Vacuum lifter | ~220–370 m²/day (dealer) | n/a | Operator plus vacuum head | [pavetool](https://www.pavetool.com/collections/optimas/products/vacu-mobile-allrounder-1) |
| Robostreet Streetwise 1200 (~2006) | Tracked carrier plus arm, stone by stone | ~1,200 stones/h, up to 210 m²/h (claim) | "mm-level" (claim) | GPS plus camera; operator enters pattern | [pavingexpert](https://www.pavingexpert.com/news100) |
| Paving 4.0 (HTWG/OTH) | Camera check of human laying | n/a | "cm range" | Webcam, 4 QR codes, AI detection vs. plan | [OTH](https://www.oth-regensburg.de/en/discover/the-ai-knew-nothing-of-paving-stones) |
| ETH In situ Fabricator | Tracked mobile manipulator | n/a | max 7 mm over a 6.5 m wall | Laser scans matched to one reference; CAD alignment | [arXiv 1701.03573](https://ar5iv.labs.arxiv.org/html/1701.03573) |
| Technion Sense-and-Act | Arm with tile end-tool | n/a | 0.2 mm, 0.3° (lab) | CCD plus 5 laser lines on neighbour joints; iterative | [ISARC 2003](https://www.iaarc.org/publications/fulltext/isarc2003-18.pdf) |
| Spot bricklaying | Legged mobile manipulator | n/a | RMSE 27.7 mm / 2.06° | AprilTags; CAD poses | [arXiv 2610.27472](https://arxiv.org/abs/2610.27472) |
| FBR Hadrian X | Truck boom, blocks | 330 blocks/h (FAT), 500/h rated | not public | Laser tracker plus dynamic stabilisation | [FBR](https://www.fbr.com.au/view/news-articles/20240227105941) |
| SAM100 | Semi-automated mason | ~200 bricks/h; 800–3,000/day | n/a | Rail-guided arm; humans load and clean | [MIT TR](https://www.technologyreview.com/2015/09/02/10587/robots-lay-three-times-as-many-bricks-as-construction-workers/) |
| CMU tile robot (1996) | Mobile manipulator | target 24 s/tile | n/a | Stereo plus light-striper; compliant placer | [CMU](https://ri.cmu.edu/?p=14122) |

## 3. Lessons and failure modes relevant to a 48 h build

1. **Global localisation alone is not enough for joints.** Laying needs 2–3 mm, global site mapping
   gives 3–5 cm (Technion), and Spot with AprilTags reached about 28 mm RMSE. Everyone at mm level
   closes the loop *locally*: IF against one reference scan, Technion against neighbouring tiles, FBR
   by measuring the brick in the gripper and the laid course.
2. **Drift across base relocations** is the main killer for a mobile base. IF always matches to the
   *same* reference and never chains scan to scan.
3. **The grasp pose is unknown.** Stones shift in vacuum and clamp grippers; FBR measures the brick
   in the gripper, and the Spot paper cites ±30–50 mm grasp errors.
4. **Yaw is the hard part.** Technion's angular error was the one that failed its target, and Paving 4.0
   failed on rotated stones. Over a row, yaw error turns into crooked joints.
5. **The first row and column are the reference.** Technion had a human set them; a wrong first stone
   propagates through the whole field.
6. **Perception breaks on unseen appearance and light.** Monumental's model missed black bricks,
   Paving 4.0 struggled with granite edges, HoloLens failed in sunlight, and FBR adds its own lighting
   and filters at the end effector.
7. **Occlusion and height.** A single top-down 2D camera loses occluded stones and cannot see a stone
   sitting proud of its neighbours (Paving 4.0).
8. **Material supply dominates throughput and autonomy.** SAM and IF needed humans to feed material,
   and Monumental built separate supply robots. Machines are fast because they move whole layers.
9. **Compliance helps.** CMU used a compliant placer; pressing a stone against its neighbour, as pros
   "tap in", tolerates small pose errors.

## 4. Schlun Bau

SCHLUN Baugruppe is a third-generation family construction group headquartered in Gangelt-Niederbusch
(NRW, near Aachen). It works in environmental work, civil engineering (Tiefbau), building construction
(Hochbau), renovation and project development; recent projects include housing in the
Aachen–Düsseldorf–Essen area and a road access at Aachen University Hospital (https://www.schlun.de).
Registry data for Lambert Schlun GmbH & Co. KG gives 200–499 employees
(https://www.heinze.de/expertenprofil/lambert-schlun/12838728/). We found **no robotics or
digitalisation activity** on its site. Our unverified inference: its paving is Tiefbau work (roads,
access ways, site surfaces) with standard concrete pavers, so a pitch should stress skilled-labour
shortage, ergonomics and a measurable quality check rather than novelty.

## Implications for our team

1. **Use a "sense-and-act" architecture, not open-loop placement.** Park the Husky roughly (cm is
   enough), localise the *arm* against local references, and correct every stone with the camera.
2. **Anchor to one fixed reference and to the neighbouring stones.** Use fiducials (AprilTag or ArUco)
   or the first laid stone as the field origin. After each base move, re-register to *that* reference,
   never to the last pose (IF lesson). Then check each placement against neighbouring joints (the
   Technion idea), so joints stay straight even if the global pose drifts.
3. **Measure the stone in the gripper before placing it**, with the wrist camera or a fixed inspection
   camera, to correct the grasp offset and above all the **yaw**.
4. **Place with compliance.** Approach a few mm off, then slide or press towards the neighbour using
   the GoFa's force/torque sensing, if the SDK exposes it (confirm once the base repo is out).
5. **Treat the first stone as a careful setup step**, possibly with a human confirming it, and say so
   honestly. Everything after it should be autonomous.
6. **Make the joint check a feature, as Paving 4.0 does.** After each row or at the end, take a top-down
   image and compare as-laid with as-planned: per-stone x, y and yaw error, joint width and
   straightness. This also feeds our open dataset. Take images with the arm retracted, and add a
   depth camera for height if one is available.
7. **Keep patterns as data.** Represent the plan as a list of stone poses plus a laying order, as
   Spot, IF and Streetwise do, so running bond or herringbone is just a different file. Choose the
   order so that each new stone has neighbours to reference against.
8. **Be honest about area per time.** Commercial machines do hundreds of m² per day; Hadrian runs at
   about 11 s per block and CMU's target was 24 s per tile. Our *unsourced estimate* for a hackathon is
   15–40 s per stone. Gain speed by laying everything in reach before each base move and by
   pipelining perception, not by moving the arm faster.
9. **Pitch angle.** We found no commercial robot that lays pavers stone by stone (Streetwise, about
   2006, apparently never reached market). Clamp and vacuum machines need a skilled operator and
   factory-preset layer patterns. Our pitch: flexible patterns from a digital plan, plus automatic
   documentation of joint quality.
10. **Test vision on the real stones early,** in their colours and under hall lighting; Monumental and
    Paving 4.0 both failed on appearance they had not seen.
