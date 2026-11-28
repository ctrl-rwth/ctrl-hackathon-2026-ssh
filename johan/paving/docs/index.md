---
layout: default
---

![The OmniCore controller with our cable in the MGMT service port](img/controller-mgmt-port.jpg)

This page documents how our team at the **CTRL Construction Robotics Hackathon 2026** (challenge
*Paving the Way*, partner Schlun Bau) took control of an **ABB GoFa CRB 15000** on an **OmniCore C30**
controller (RobotWare 7.21) from Python, on the first evening, without ROS and without changing the robot's
configuration. The robot is shared with other teams, so everything here can be loaded and removed again.

The goal of the challenge is a cobot on a mobile rover that lays paving stones from a digital plan. This page
covers the foundation: **sending a target from a laptop and having the arm move there, safely and
measurably.** All code is in this repository: [paving/](https://github.com/wookkim1031/paving-the-way/tree/main/paving),
[rapid/](https://github.com/wookkim1031/paving-the-way/tree/main/rapid),
[scripts/](https://github.com/wookkim1031/paving-the-way/tree/main/scripts).
In the hackathon team repo (`ctrl-team-ssh`) the same code lives under `johan/paving/`.

---

## The words

| Term | What it is |
|---|---|
| **OmniCore** | ABB's current robot controller generation, the grey box the arm is cabled to |
| **RobotWare** | The controller's operating software (here 7.21.6) |
| **RAPID** | ABB's own programming language. Programs run *on the controller*, in a **task** (here `T_ROB1`) |
| **FlexPendant** | The handheld tablet with the red emergency stop. Switches modes, starts programs, confirms requests |
| **RobotStudio** | ABB's Windows PC software, to look into the controller, load programs, simulate |
| **RWS (Robot Web Services)** | A web API on the controller. Any program that can send HTTPS requests can read and write through it. OmniCore uses version **2.0** |
| **Mastership (edit rights)** | Only one client may change programs at a time. In manual mode the FlexPendant holds it; in automatic mode a PC can take it |
| **Program pointer (PP)** | Where RAPID execution starts when you press Play |

## How a command flows

![Laptop writes a target over RWS, the RAPID program on the controller checks it and moves the arm](img/command-flow.svg)

1. Python writes the target pose and speed into variables of our RAPID module over RWS, then increments a
   command counter `cmd_id`.
2. Our RAPID program `PavingServer.mod` sees the new `cmd_id`, checks the target against a **workspace box**,
   caps the speed, moves, and copies `cmd_id` to `done_id`.
3. Python waits for `done_id`, reads `status`, and reports success or the reason for a refusal.

The PC never drives the motors itself. It can only ask, and the robot program decides.

---

## What we did, at a glance

| Step | Result |
|---|---|
| [1. Network](#1-network) | Laptop on the controller's MGMT port, controller at `192.168.125.1` |
| [2. Looking inside with RobotStudio](#2-looking-inside-with-robotstudio) | Empty Wizard program, Force Control installed, I/O access levels understood |
| [3. Login for our software](#3-login-for-our-software) | Python reads state and position over RWS |
| [4. Edit rights](#4-edit-rights-mastership) | Manual mode: FlexPendant must grant. Automatic mode: the API gets them directly |
| [5. The RAPID command server](#5-the-rapid-command-server) | Our module loaded next to the existing program |
| [6. Running it](#6-running-it) | Motors on, program waiting for commands |
| [7. First moves](#7-first-moves) | 20 mm, then a 100 mm square, within 0.2 mm |
| [8. Sharing the robot](#8-sharing-the-robot) | One command to load our setup, one to leave the robot as we found it |

---

## Hardware

| Part | Details |
|---|---|
| Robot | ABB GoFa CRB 15000-10/1.52 (10 kg payload, 1.52 m reach), torque sensors in every joint |
| Controller | OmniCore C30, RobotWare 7.21.6, options incl. Force Control and EGM (EGM not configured) |
| Mobile base | Clearpath Husky A200 (not driven yet: while it stands still, positions in the robot base frame stay valid) |
| Gripper | Vacuum gripper: Heschen 4V210-08 valve, two Festo VN-14 ejectors, bellows cups. Valve on output `ABB_Scalable_IO_0_DO1`, **inverted** (0 = suction on) |
| Cameras | ifm O3R222 on the wrist via the OVP810 box (`192.168.0.69`); RealSense D435i as an overview camera |
| PC | Windows 11 laptop with RobotStudio 2026.3.1 and WSL Ubuntu 22.04 (Python, ROS 2 Humble) |
| Network | Two USB Ethernet adapters: one to the controller's **MGMT** port, one to the camera box ([details](#1-network)) |

---

## 1. Network

The OmniCore C30 has three Ethernet ports at the bottom right:

| Port | Purpose |
|---|---|
| WAN | Factory / office network, fixed IP set by the owner |
| LAN | The robot's internal network. A laptop gets **no address** here |
| **MGMT** | **Service port for a PC.** Hands out `192.168.125.x` by DHCP; the controller is `192.168.125.1` |

**Our setup now** (once the camera box was added):

| Adapter | Goes to | Laptop address |
|---|---|---|
| "Ethernet 8" (silver USB-C hub) | robot controller, MGMT port | fixed `192.168.125.200` (controller `192.168.125.1`) |
| "Ethernet 4" (black ASIX dongle) | ifm OVP810 camera box, its ETH0 port | fixed `192.168.0.100` (box `192.168.0.69`) |

WSL runs in **mirrored networking** (`%UserProfile%\.wslconfig`), so Linux sees both adapters; the camera data
stream needs it. Our RWS client binds the robot-subnet source address itself. One adapter for both did not
work: the robot and the camera box each need their own.

**Gotcha:** the first attempt was in **LAN**: link lights on, but the laptop only got a `169.254.x.x` address.
**Gotcha:** the USB Ethernet adapter once hung (link up, but no answer, ARP "incomplete"). Unplugging and
replugging it fixed it.

## 2. Looking inside with RobotStudio

*Steuerung → Steuerung hinzufügen → Direktverbindung* connects to the service port, logged in as the
controller's **default user** (the CTRL team asked us to use it).

What we found:

* **T_ROB1 runs a program called "Wizard"** whose `main()` only contains `<SMT>`, an empty placeholder.
* System modules **FORCECONTROL, FCASSEMBLY, FCMACHINING**: the **Force Control** option is installed,
  useful later for pressing stones into the sand with a set force.
* The I/O signals are the 16 inputs and 16 outputs of the *ABB Scalable I/O* module (DSQC1030) plus system and
  safety signals. The vacuum valve was later wired to `ABB_Scalable_IO_0_DO1`. It works **inverted**: DO1 = 0 is
  suction on (seen when the gripper sucked while going down and let go at the stone).
* **I/O access levels:** signals on the `Default` level are **read only for remote clients** in both modes.
  So the PC cannot switch outputs directly; our RAPID program does it. That is also the safer design.

## 3. Login for our software

RWS 2.0 needs Basic authentication plus a session cookie, and the header `Accept: application/hal+json;v=2.0`.
The controller uses a self-signed certificate.

The login is kept in `.env` (never committed). `set_login.sh` asks for it interactively, so nobody pastes a
password into a chat or a script:

```bash
./set_login.sh                       # asks for user and password, writes .env (chmod 600)
python3 -s scripts/status.py         # read-only: state, mode, position
```

```text
controller : guardstop
mode       : MANR
RAPID      : stopped
tool point : x=589.5  y=54.3  z=697.1 mm
```

**Gotcha:** in WSL a `pip install --user` had put NumPy 2 into `~/.local`, which breaks Ubuntu's OpenCV and
SciPy. `python3 -s` ignores `~/.local`, so the system packages (NumPy 1.x) are used without changing anything.

## 4. Edit rights (mastership)

Requesting edit rights over RWS in manual mode returned **403 "Requested resource is held by someone else"**:
the FlexPendant holds them. Two ways:

* **Manual mode:** RobotStudio *Schreibzugriff anfordern*, then **Gewähren** on the FlexPendant.
* **Automatic mode:** nobody holds them (`nomaster`), and our software requests and releases them per command.

## 5. The RAPID command server

[`rapid/PavingServer.mod`](https://github.com/wookkim1031/paving-the-way/blob/main/rapid/PavingServer.mod)
is a small loop:

```text
WaitUntil cmd_id <> done_id
cmd_type 1/2: MoveJ / MoveL to cmd_target, if inside the workspace box, using the requested TCP speed
cmd_type 3/4: set / clear the output in vacuum_signal (ABB_Scalable_IO_0_DO1); Python's vacuum(True) sends 4,
              because the valve is inverted
done_id := cmd_id, status := 0 ok / -1 refused / -2 error
```

**Gotcha:** the existing Wizard module already has a `PROC main()`. Two routines named `main` in one task
would not load, so our entry point is **`PavingMain`**, and the program pointer is set to that routine
(*right-click in the code → Programmzeiger auf Cursor setzen*), not "PP to main".

![RobotStudio with PavingServer loaded into T_ROB1 next to the Wizard program](img/robotstudio-module-loaded.jpg)

## 6. Running it

![FlexPendant Control Panel: mode, motors, run speed, play](img/flexpendant-control-panel.jpg)

On the FlexPendant, tap the status bar at the top to open the **Control Panel**:

1. **Run Speed** low (we used about 25 %). It scales every speed, on top of our own cap.
2. Release the emergency stop, **Mode → Auto**, **Motors on**, **Play**.

After Play nothing moves: the program waits for commands. `status.py` then shows `ready to move: yes`.

## 7. First moves

| Test | Commanded | Measured |
|---|---|---|
| Single move | +20 mm in x at 20 mm/s | +19.9 mm, status "moved" |
| Out and back | +100 mm in y at 50 mm/s, then back | 99.9 mm out, back within 0.2 mm; 8.1 s per leg (Run Speed ≈ 25 %) |
| Square | 100 mm square, confirmed move by move | back at the start |

```bash
python3 -s scripts/demo_square.py                         # fake robot
python3 -s scripts/demo_square.py --real --size 100       # GoFa, asks before every move
```

**Gotcha:** watch the robot, not the screen. At quarter speed a 20 mm move takes almost 4 s and is easy to miss.

## 8. Sharing the robot

Other teams use the same robot. `scripts/robot_setup.py` (AUTO mode) puts our setup back without RobotStudio,
and leaves the robot as we found it:

```bash
python3 -s scripts/robot_setup.py install   # stop, upload + load PavingServer.mod, PP to PavingMain
python3 -s scripts/robot_setup.py start     # start the program
python3 -s scripts/robot_setup.py leave     # stop, unload our module, PP back to main
```

*Status: written on the first evening, not yet run against the robot.*

---

## Gotchas in one place

* LAN ≠ MGMT: only MGMT gives the laptop an address.
* A hanging USB network adapter looks like a dead controller. Replug it first.
* In manual mode the FlexPendant holds the edit rights; the API gets 403 until it grants them.
* FlexPendant apps (Jog and others) grab the edit rights **even in AUTO**: close them, or the API gets 403.
* After hand-jogging, set the program pointer back to `PavingMain` **before** Play, or the robot "regains"
  toward its old position (it swung sideways once until Stop).
* After every module reload, PavingServer's workspace box is back at the file's defaults: set it again with `set_limits`.
* The vacuum output is inverted: DO1 = 0 is suction on. Never switch suction off in the air.
* Don't name your RAPID entry `main` when another program is loaded in the task.
* Remote clients can't switch `Default`-level I/O; switch it from RAPID.
* `python3 -s` avoids a broken `~/.local` NumPy in WSL.

## Next

* ~~Vacuum gripper: get the output name from the CTRL team.~~ Done: `ABB_Scalable_IO_0_DO1`, inverted. Picking works.
* Place by contact (Force Control or a slow descent), measure joints, re-place if needed. *Not solved yet.*
* Measure the gripper's tool data (cup offset, mass) and the stone weight for `GripLoad`.
* Wrist camera: fix the mount first (it turns with joint 6), then hand-eye calibration.

## Prior work

Everything on this page was built during the hackathon. Planned reuse from the team's earlier work: an AprilTag
marker tool from a Unitree G1 project.
