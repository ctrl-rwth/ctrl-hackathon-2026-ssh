# Robot slot checklist (20 minutes)

Goal of the slot: three stones from the stack to the border row, no hand on the robot, on film.
Johan runs every command that moves the robot. A second person holds the e-stop and ticks this list. A third films.
Commands run on the laptop in WSL, in `~/paving`. Print this page.

## Before the slot (no robot needed)

- [ ] Bed screeded flat where the row goes.
- [ ] Straight border board fixed along the row.
- [ ] Stack squared against a stop. Look for spacer nibs on the stones; note yes / no.
- [ ] Two 5 mm shims and a ruler at the bed.
- [ ] Wrist camera head and cable fixed (the held check uses the wrist camera).
- [ ] Laptop has the new `rapid/PavingServer.mod` and `paving/robot/rws.py` (handshake fix, faster joint-1 turns).
- [ ] The old pair of these two files is saved in a separate folder, for the revert.
- [ ] `python3 -m pytest tests/test_handshake.py` passes from the repository root.
- [ ] `ROBOT_SIM=1 ROBOT_SIM_SPEED=0 python3 -s scripts/sim_demo.py` runs through with no `STOP` line.
- [ ] `scripts/lay_row.py` is on the laptop: `python3 -s scripts/lay_row.py -h` prints its options.
- [ ] Roles agreed: Johan at the laptop, e-stop + checklist, camera. Phone charged, tripod set.

## Connect and load (minutes 0–5)

- [ ] Silver USB-C hub into the laptop (robot cable on the **MGMT** port).
- [ ] FlexPendant: Jog and other apps closed. Run Speed 25 %. Mode → Auto. Motors on.
- [ ] Read the state. Expect `mode : AUTO`, `controller : motoron`.

  ```bash
  python3 -s scripts/status.py
  ```

- [ ] If `PavingServer loaded: yes`: read the current limits and write them down: ______________________

  ```bash
  python3 -s -c "from paving.robot import connect; r = connect(); print([r.read(n) for n in ('lim_xmin','lim_xmax','lim_ymin','lim_ymax','lim_zmin','lim_zmax')]); r.close()"
  ```

- [ ] Load the new module (stops the program, PP to `PavingMain`; nothing moves).

  ```bash
  python3 -s scripts/robot_setup.py install
  ```

- [ ] Start the program (PP to `PavingMain` first, then start; nothing moves).

  ```bash
  python3 -s scripts/robot_setup.py start
  ```

- [ ] Check: `ready to move: yes` and `PavingServer loaded: yes (status 0, "ready")`.

  ```bash
  python3 -s scripts/status.py
  ```

- [ ] Set the limits again. The reload reset them to x −1500..−300, y −800..800, z 50..900, which refuses the pick.
      Use the values written down above. If none: the simulator's copy of the live box is below
      (the handover note says x −800..850; Johan decides).

  ```bash
  python3 -s -c "from paving.robot import connect; r = connect(); r.set_limits((-1100, 850), (-900, 400), (-300, 900)); r.close()"
  ```

- [ ] Vacuum-off test, no motion. Nothing on the cups. Expect no error and no suction.

  ```bash
  python3 -s -c "from paving.robot import connect; r = connect(); r.vacuum(False); r.close()"
  ```

## First move and teaching (minutes 5–10)

- [ ] First move under the new module: a 20 mm square at the current height. Asks before each of the 4 moves.

  ```bash
  python3 -s scripts/demo_square.py --real --size 20 --speed 20
  ```

- [ ] **Minute 10 check:** the arm moved. If not, go to "When to revert".
- [ ] Teach PICK: cups **pressed** on the first stone of the stack's top layer (about 17 mm past first touch;
      values in `calibration/grasp.json`). Then:

  ```bash
  python3 -s scripts/positions.py save row_pick "pressed on the first stack stone"
  ```

- [ ] Teach PLACE: tool pose with the stone **seated** at the first row spot, against the border board (resting, not pressed).

  ```bash
  python3 -s scripts/positions.py save row_place "stone seated at row spot 1"
  ```

- [ ] If the arm was jogged by hand for teaching: Mode → Auto, Motors on, Jog app closed, then
      `python3 -s scripts/robot_setup.py start`. Never plain Play.
- [ ] Row direction and stack direction in base x/y known: place ____ ____ , pick ____ ____
      (28 Nov: the next stack stone was at y −198 mm, so pick direction `0 -1`).

## Lay three stones (minutes 10–17)

`scripts/lay_row.py` is new and has not run on the real robot. Replace `DX DY` with the row direction.
Camera on before the first command.

- [ ] Dry run. Expect "plan is inside the box"; no `PROBLEMS`.

  ```bash
  python3 -s scripts/lay_row.py row_pick row_place -n 3 --place-dir-xy DX DY --pick-dir-xy 0 -1 --dry-run
  ```

- [ ] **Stone 1** on the robot. Read the printed plan. Type `y` to start the stone.

  ```bash
  python3 -s scripts/lay_row.py row_pick row_place -n 1 --place-dir-xy DX DY --pick-dir-xy 0 -1 --real
  ```

- [ ] At "is the stone held? [y/N]": look at the gripper. Type `y` only if the stone hangs on the cups.
      Anything else: the script sets the gripper down, switches suction off there, and stops.
- [ ] Stone 1 lies on the sand. Nobody touched it. This is the first clip.
- [ ] Check the joint to the border with the 5 mm shim. If it does not fit: correct `row_place`
      (teach again, 3 minutes at most), or accept and note it.
- [ ] **Stones 2 and 3** (`--start 1` skips stone 1). One `y` per stone, one held answer per stone.

  ```bash
  python3 -s scripts/lay_row.py row_pick row_place -n 3 --start 1 --place-dir-xy DX DY --pick-dir-xy 0 -1 --real
  ```

- [ ] Measure both joints with the ruler. Stone 1–2: ______ mm. Stone 2–3: ______ mm.

Rules during laying:

- [ ] Never suction off in the air. If the script stops with "SUCTION IS STILL ON": support the stone or lower it first.
- [ ] After any stop or collision: `python3 -s scripts/robot_setup.py start` (PP to `PavingMain`, then start). Never plain Play.
- [ ] If `lay_row.py` fails on the robot: fall back to single steps from a Python session
      (`pick_tools.attempt`, `ABBRobot.turn_joint1`, `pick_tools.set_down`). One stone on film is enough.

## What to film

- [ ] One continuous take of the whole slot from a tripod. Robot, stack and row in the frame. Do not stop recording.
- [ ] No hand in the frame between pick and release.
- [ ] Close-up of each joint with the ruler or the shim in it.
- [ ] The laptop screen for a few seconds: the printed plan and the held question.
- [ ] A failure and its retry, if one happens. Keep it.
- [ ] Say the time and the stone number aloud at each pick, for the edit.

## When to revert

- [ ] **Minute 10 and the arm has not moved under the new module:** stop. Put the old file pair back, then
      `robot_setup.py install`, `robot_setup.py start`, set limits, and continue with the first move.
- [ ] Stone not held twice in a row: stop picking. Film what there is.
- [ ] Collision stop twice at the same place: stop that step. Do not raise the speed or force.
- [ ] Minute 17: stop laying, whatever the state. Set down any held stone first.

## Leave the robot (minutes 17–20)

- [ ] No stone on the gripper. Suction off. Arm parked clear of the bed and the stack.
- [ ] Take our program off (stops it, unloads the module, PP back to `main`). Expect `PavingServer loaded: no`.

  ```bash
  python3 -s scripts/robot_setup.py leave
  ```

- [ ] Silver hub unplugged from the laptop. Robot cable left on the controller.
- [ ] Tell the next group the robot is free. Leave mode and motors as they ask.
- [ ] Note for the log: stones laid ___ of 3, untouched ___, joints ___ / ___ mm, what failed: ______________
- [ ] Copy the video off the phone now.
