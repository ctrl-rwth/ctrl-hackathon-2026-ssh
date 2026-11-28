---
name: gofa-fit-check
description: Revise GoFa wrist camera bracket fit-check STL files on the shared Mac from physical print feedback. Use for the robot face or camera plate and sightline coupon, including A1/A2, M8 slots, the central U opening, vacuum hose clearance, M3 mounting, or paver occlusion. Use for requests about GoFa 지지대, 시험편, or fit_checks.
argument-hint: "[시험편 번호, 실물 결과, 측정값 또는 사진]"
---

Feedback from the operator:

$ARGUMENTS

1. Read the shared activity log per `AGENTS.md`, `dongyoon/지지대/README.md`, the affected `data/3dmodel/fit_checks/*/spec.json`, and the source measurements linked from the README. Work in this shared checkout on the Mac. Give new measurements priority and use the older drawing as a placement reference.
2. Identify the affected coupon and feature. If the operator reports a successful fit, record the result. If a problem lacks the information to size a correction, ask for the specific missing measurement. When the operator specifies a dimension or supplies enough evidence to size the change, proceed with regeneration in this turn. Record measured quantities and chosen print dimensions distinctly.
3. Edit the source measurement JSON or the CAD/generator linked from the README. Use the existing axes and datum. Check coupled dimensions, including the robot bolt row used to set the camera coupon's datum tab height. Keep both output filenames and directories stable.
4. Run the exporter from the repository root. Use the shared CAD interpreter when available, or an existing Python environment with the documented packages.

   ```sh
   PYTHONDONTWRITEBYTECODE=1 /tmp/ctrl-wrist-l-cad/bin/python dongyoon/camera-mount/export_wrist_fit_checks.py
   ```

   Both temporary STLs pass the exporter checks before changed output files are published. Read the resulting `spec.json` and verify that the changed feature matches the feedback. If export or verification fails, diagnose it and report any remaining blocker. Only report the new STL as ready after verification.
5. Add a dated entry under **시험 결과와 수정 기록** in the design README with the observation, measurement or assumption, change, and next physical check. Update design dimensions in the README as needed. The preview depicts the baseline print unless regenerated. Reply with changed dimensions, the updated STL link, and the next physical check. Repeat when new feedback arrives.
