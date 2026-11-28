# src/

This is the planned layout for the main demo code. Start experiments in your personal folder and bring working code into `src/` once the team agrees. [Project rules](../AGENTS.md)

## First milestone

Use the **ABB GoFa** to pick up and place one real paver with the Husky parked. Start from taught pickup and drop poses. The Python runner sends one request and records whether the controller reports completion or a fault. This milestone uses fixed poses. Live vision, rover repositioning and pattern generation follow once one cycle works reliably. [Current hardware and challenge](../docs/challenge.md#current-setup)

## Planned layout

```text
src/
  run_once.py                 # Load one request, execute it and report the result
  arm.py                      # Shared pick-and-place interface and mock arm
  examples/one_paver.json     # One test request with pickup and drop poses
  abb.py                      # ABB adapter for the lab-approved interface
  robot/                      # RAPID routine or lab-provided controller module
```

Use one arm call, `pick_and_place(pick_pose, place_pose)`. Both poses describe the tool center point in the robot base frame, with positions in millimetres and an explicitly documented orientation convention. Convert these to the target format and workobject expected by the ABB routine in the adapter. The runner reports completion, a fault or a timeout. The mock uses sample poses and the physical run uses poses taught on the lab setup.

## Setup

| Where | What to set up |
|---|---|
| Mac | Use the repo's Python 3.12 for the mock. For the real arm, use RWS over HTTPS if the lab supports it. |
| Simulator | Run the RAPID program in RobotStudio on Windows with an ABB Virtual Controller that matches the lab's RobotWare version. |
| Lab controller | Confirm the RobotWare version, network access and RWS permissions. Get a working RAPID example and confirm who starts the routine. |
| Physical work area | Confirm the tool payload and vacuum on, release and pickup feedback signals. Use one real paver, a repeatable pickup position and a marked drop location. Verify the tool center point and teach the two poses with the lab supervisor. |

[Mac connection checklist](../docs/challenge.md#mac-connection-checklist) · [ABB control and programming references](../docs/links.md#abb-gofa-programming-and-api)

## Build and verify

1. Run one request against the mock on the Mac. Verify the exact poses reach the arm interface and that both success and failure are reported correctly.
2. In parallel, test one fixed pick-and-place using the lab's example and taught poses. Use the matching simulator if available and a supervised physical slot to verify that the tool holds, places and releases the actual paver. Confirm what pickup feedback is available.
3. Connect the Python runner through the lab-supported interface. For an initial internal pass, run **three consecutive cycles** with a reset between cycles. Check that each paver lands at the marked spot and that Python receives completion for each run. A pendant-only run verifies the physical routine while the Python connection is being resolved.
4. Once the first milestone passes, send a different drop pose using the same interface. Then add camera-derived targets.
