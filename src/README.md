# Shared code integration plan

The runnable [hackathon project](../johan/paving/README.md) lives in `johan/paving/`. Its installer loads [`PavingServer.mod`](../johan/paving/rapid/PavingServer.mod) onto the GoFa controller. This directory documents the plan for integrating the team’s code.

## First milestone

With the Husky parked, demonstrate a repeatable pickup, placement and release of one real paver at taught poses. Johan has already demonstrated pickup on two blocks. Verify a repeatable placement on the actual bed before adding camera-derived targets or rover repositioning. [Physical test record](../johan/paving/calibration/grasp.json)

## Proposed interface

Keep the planner independent of the controller. A runner accepts pickup and placement poses in the robot base frame, in millimetres and with a documented orientation convention. It requests one pick-and-place and reports completion, fault or timeout. The adapter uses the existing Python-to-RAPID interface for the GoFa.

Exercise the sequence offline in the [Python simulator](../johan/paving/docs/2026-11-28-offline-sim.md). The [controller setup](../johan/paving/README.md) covers the physical GoFa. For the initial verification target, record three consecutive cycles with a reset between runs and check the placement and completion result each time.
