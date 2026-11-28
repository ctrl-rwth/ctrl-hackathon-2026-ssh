# Paving the Way

CTRL Construction Robotics Hackathon project for Schlun Bau. The team uses an ABB GoFa on a Clearpath Husky to lay paving stones from a digital plan. [Challenge brief and deliverables](docs/challenge.md)

## Run the project

| What you want to do | Where to start |
|---|---|
| Test a paving sequence offline on the Mac | Run the Python simulator in `johan/paving/`. It needs NumPy. [Offline simulation guide](johan/paving/docs/2026-11-28-offline-sim.md#level-1-simulator-seconds) |
| Check the physical GoFa | From the computer connected to the ABB controller over Ethernet, use the read-only `scripts/status.py` in `johan/paving/`. The team verified the connection from Johan's Windows laptop with WSL. The shared Mac connection still needs a check. [Controller setup](johan/paving/README.md#setup-laptop-wsl-ubuntu-2204) |
| Test ABB's execution of the RAPID module offline | Start an ABB Virtual Controller in RobotStudio on Windows. Use the Python client to test against that controller. [RobotStudio setup](johan/paving/docs/2026-11-28-offline-sim.md#level-3-robotstudio-virtual-controller) |

With NumPy available in your Python environment, run the offline demo from the repository root:

```sh
(cd johan/paving && ROBOT_SIM=1 ROBOT_SIM_SPEED=0 python3 scripts/sim_demo.py)
```

The Python client on the connected computer sends requests over ABB Robot Web Services (RWS). The physical controller runs [`PavingServer.mod`](src/rapid/PavingServer.mod) and reports the result. Johan demonstrated vacuum pickup on two real blocks. Repeatable placement in the bed is still being validated. [Command flow](johan/paving/docs/index.md#how-a-command-flows) · [Physical test record](johan/paving/calibration/grasp.json)

## Find files and collaborate

| Path | Purpose |
|---|---|
| [johan/paving/](johan/paving/README.md) | Runnable hackathon project, with the Python client, RAPID module, simulator and tests |
| [src/](src/README.md) | Shared RAPID module and plan for integrating the team’s code |
| [docs/](docs/challenge.md) | Challenge brief, deliverables and [reference material](docs/links.md) |
| [infra/](infra/README.md) | Shared Mac, SSH and onboarding |
| `docs/ai/`, `data/` | Local working notes and large files on the shared host |
| Teammate folders | Experiments and prototypes |

Work in the shared checkout as your own user. Make focused commits and stage only your own files. Keep controller logins, recordings, datasets and model weights out of Git. [Team rules](AGENTS.md) · [Shared-host setup](infra/README.md)
