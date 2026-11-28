# Shared code integration plan

[`rapid/PavingServer.mod`](rapid/PavingServer.mod) is the ABB RAPID module that runs on the GoFa controller. It was copied from Johan's committed module. The current [hackathon project](../johan/paving/README.md) still runs from `johan/paving/`, and its installer still loads the copy at `johan/paving/rapid/PavingServer.mod`. Keep the copies in step until the installer is migrated.

## First milestone

With the Husky parked, demonstrate a repeatable pickup, placement and release of one real paver at taught poses. Johan has already demonstrated pickup on two blocks. Verify a repeatable placement on the actual bed before adding camera-derived targets or rover repositioning. [Physical test record](../johan/paving/calibration/grasp.json)

## Proposed interface

Keep the planner independent of the controller. A runner accepts pickup and placement poses in the robot base frame, in millimetres and with a documented orientation convention. It requests one pick-and-place and reports completion, fault or timeout. The adapter uses the existing Python-to-RAPID interface for the GoFa.

Exercise the sequence offline in the [Python simulator](../johan/paving/docs/2026-11-28-offline-sim.md). The [controller setup](../johan/paving/README.md) covers the physical GoFa. For the initial verification target, record three consecutive cycles with a reset between runs and check the placement and completion result each time.
