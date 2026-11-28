# Working without the robot: simulator, RViz twin, RobotStudio

Three levels, from fastest to closest to the real robot. A plan should pass each level before it runs on the GoFa.

| Level | What runs | What it catches | Needs |
|---|---|---|---|
| 1. Simulator | our Python scripts against `SimRobot` | workspace box, speed caps, joint limits, wrist flips on straight lines, unreachable poses, picking empty air, dropping a block | Python only (Mac or laptop) |
| 2. RViz twin | level 1 + ROS bridge + scene in RViz | everything in 1, plus seeing the arm, the stack, the held block and targets move together | ROS 2 in WSL on the laptop |
| 3. RobotStudio | our scripts + PavingServer.mod on a virtual controller | the real RAPID program: commands, error handling, the controller's own motion planning and collision model | RobotStudio on the Windows laptop |

## Level 1: simulator (seconds)

```bash
ROBOT_SIM=1 ROBOT_SIM_SPEED=0 python3 -s scripts/sim_demo.py
```

- `ROBOT_SIM=1` makes every `connect()` return the simulated GoFa (`paving/robot/sim.py`), so `pick_tools`, `learn_place`, `nudge` etc. run unchanged. Camera functions do not run in the simulator.
- `ROBOT_SIM_SPEED=0` = instant, `1` = real time, `0.2` = five times faster.
- State lives in `~/.paving_sim.json` (`PAVING_SIM_STATE` to change). Delete it to reset the scene to the stack of 28 Nov.
- Same limits as the real robot: box x −1100..850, y −900..400, z −300..900; 100 mm/s straight, 300 mm/s joint moves; joint limits with a 1° margin; MoveL refuses a joint jump > 20° between 5 mm steps (= wrist flip).
- Blocks: suction on picks a block whose top is under the gripper (25 mm sideways, up to 25 mm pressed); suction off drops it onto what is below and reports a fall.

Found offline already: turning joint 1 by 60° straight from the stack hover ends at y = −908, outside the box — the real robot would refuse the same move. `sim_demo.py` pulls the arm in first.

## Level 2: RViz twin

On the laptop (WSL, ROS 2 Humble):

```bash
cd ~/paving && ros/start.sh sim:=true rviz:=true
```

In a second terminal run any script with `ROBOT_SIM=1` (e.g. `scripts/sim_demo.py`). RViz shows the GoFa model following the simulator, the ground, the pallet, every block (orange = on the gripper) and the green target spheres from `data/sim/targets.json`.

- `plan:=true` also draws Vlad's laying plan, once `calibration/bed_in_base.json` exists (`{"x0": mm, "y0": mm, "yaw_deg": deg}` = bed corner (0, 0) of the plan in robot coordinates; teach it from two bed corners when the robot is back).
- The scene node is `ros/scene_markers.py`, topic `/paving/scene`; the bridge gets `sim:=true`.
- Use a different `ROS_DOMAIN_ID` when a real-robot bridge runs at the same time.

## Level 3: RobotStudio virtual controller

Best: build the virtual controller from a backup of the real one, so RobotWare 7.21.6, options, I/O names (`ABB_Scalable_IO_0_DO1`) and the safety configuration match.

1. Backup: RobotStudio → Controller → Backup (once, when the robot is reachable again).
2. RobotStudio → File → New → *Station with robot controller* → **From backup** → choose the backup → start.
3. Load `rapid/PavingServer.mod` (RAPID → Load Module) or let `ABBRobot.install_module()` do it; set the program pointer to `PavingMain`; operating mode AUTO; motors on; start.
4. Find the web-services port of the virtual controller: on OmniCore it is served by `Vrchost64.exe`; default HTTPS port 80, which Windows sometimes occupies. `netstat -ano | findstr <PID of Vrchost64>` shows it; it can be changed with `ListenSecure <port>` in the controller's `appweb.conf` [1][2].
5. Point our scripts at it: in `~/paving/.env` set `ROBOT_HOST=localhost:<port>` (WSL in mirrored mode reaches Windows' localhost), user "Default User", and leave `ROBOT_SOURCE_IP` empty. Then the same scripts drive the virtual GoFa: `python3 -s scripts/sim_demo.py --real`.
6. Add the gripper and the stack as simple boxes in the station to use RobotStudio's collision detection on the path.

Users report the OmniCore virtual controller sometimes answering 404 or not at all on localhost [3]; check the port first.

## Daily loop without the robot

1. Change a script.
2. Level 1 with `ROBOT_SIM_SPEED=0` (seconds): no STOP lines.
3. Level 2 with real-time speed and RViz: does the motion look right, does the block end up where intended?
4. Level 3 for anything that changes `PavingServer.mod` or the command handshake.
5. Only then on the GoFa, with Johan's "go".

## Sources

[1] ABB tech community, "How to change the listening port of the Virtual Controller (RobotWare 6.x and 7.x)" — https://tech-community.robotics.abb.com/t/how-to-change-the-listening-port-of-the-virtual-controller-robotware-6-x-and-7-x/9505
[2] ABB tech community, "How to use the Robot Web Service on CRB 15000 GoFa Virtual Controller" — https://tech-community.robotics.abb.com/t/how-to-use-the-robot-web-service-on-crb-15000-gofa-virtual-controller/11602
[3] ABB tech community, "How to set up RWS for simulation purpose with RobotStudio 2025, RobotWare 7.21, OmniCore C30?" — https://tech-community.robotics.abb.com/t/how-to-set-up-rws-for-simulation-purpose-with-robotstudio-2025-robotware-7-21-omnicore-c30/14880
