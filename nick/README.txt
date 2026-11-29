Nick's Run2 experiment

The editable Run2 project is in src/. See src/README.txt for a saved-scan
replay command and a plain-English guide to every gripper setting.

Phone vision prototype

The first photo shows the paving bed. The second shows the supply stack.
The script projects Vlad's plan onto the bed photo, classifies planned
footprints by surface color, and proposes the first visible empty slot in
Vlad's laying order. It then matches the slot's paver type to an outlined
top face in the stack photo. Earlier unknown slots remain in the result so
the laying order can be reviewed. If any checked paver disagrees with the
plan, the overlay marks the discrepancy in cyan and withholds both picks.

Run the example from the repo root with a Python environment containing
the packages in nick/requirements.txt:

  python nick/phone_vision.py \
    --bed-photo /Users/nicolaslee/Downloads/IMG20261127225530.jpg \
    --stack-photo /Users/nicolaslee/Downloads/IMG20261127225536.jpg

Outputs are data/nick-vision/bed.png, stack.png, and result.json. Use
--output to save a separate run. Use --plan to point to another Vlad plan.
The overlays show candidate footprints for review. The placement is in
Vlad's bed frame and the pickup is in stack image pixels.

For new photos, copy example_scene.json and pass the copy via --scene.
Use the annotation image dimensions you measure points in. For manual
registration, mark widely separated visible seam points in paver_references
or provide corners_px in plan order: bottom-left, bottom-right, top-right,
top-left. Each paver reference pairs a photo pixel with a grid location in
plan millimeters. Mark complete visible pavers as observed_pavers using
[start column, start row, width in cells, height in cells], with the same
bottom-left origin as Vlad's grid. Remove observations you cannot verify.
Mark color samples inside visible bedding and laid paver surfaces. Draw
masks for the arm, base, and other obstacles. Outline exposed stack top
faces with four points in perimeter order and label each by paver type.
The stack outlines are manual inputs for this pass.

For marker-based registration, print reference-board.svg at 100%. Check
that the active marker pattern is 100 mm across. Place the board flat at
paver-top height, with its x direction aligned to the plan, and measure
the bottom-left of its active marker pattern in Vlad's bed frame. Remove
corners_px and paver_references, then set board_bottom_left_mm to that measured point. Make the
markers large enough in the photo and check alignment against visible
pavers near both sides of the bed. Reprojection error describes the fit
at the board. The preview helps assess alignment farther away.

The example uses manually matched seam points. The laid interior pattern
appears mirrored compared with Vlad's plan. Six of nine checked paver
footprints disagree. The recorded bed width is 2435 mm and Vlad's saved
plan spans 2495 mm. The example preserves his coordinates and excludes
slots outside the configured bed. Bring the pattern and the measured bed
dimensions into agreement before choosing a placement. Robot integration
also needs pickup height and the ABB workobject transform.
