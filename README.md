# Paving the Way

CTRL Construction Robotics Hackathon project for Schlun Bau. The team uses an ABB GoFa on a Clearpath Husky to lay paving stones from a digital plan. [Challenge brief and deliverables](docs/challenge.md)

## Run the project

Run these commands from the repository root. The Python simulator needs NumPy. The controller client needs Requests.

```sh
python3 scripts/paving.py --help
ROBOT_SIM_SPEED=0 python3 scripts/paving.py sim-demo
python3 scripts/paving.py status --fake
python3 scripts/paving.py positions list
python3 scripts/paving.py row row_pick row_place --dry-run
```

The row dry run uses locally taught poses in `data/site/positions.json`. The plan command also needs a plan JSON and the bed-to-robot calibration. [Site data and run outputs](data/README.md)

`python3 scripts/paving.py run5` uses the field wrist-camera pickup and locates seat 147 or 157 from the bed marker. It slides toward the laid edge, lowers vertically and can retry a blocked move with the same paver. [Run 5 setup and commands](docs/run2.md#camera-located-seats-147-and-157)

For real status or a supervised test, use the computer connected to ABB MGMT over Ethernet. Set the controller address and authorized login in the ignored `scripts/.env` using [the example config](scripts/.env.example), or point `ROBOT_ENV_FILE` at a separate local configuration. The shared Mac already has its login at `scripts/.env`.

```sh
python3 scripts/paving.py status
```

Python sends requests over ABB Robot Web Services. The physical controller runs [PavingServer.mod](src/rapid/PavingServer.mod) and reports the result. [Program layout and robot setup](src/README.md)

## Find files

| Path | Purpose |
|---|---|
| [src/](src/README.md) | Shared Python runtime, GoFa simulator and the RAPID module |
| [scripts/](scripts/) | Paving command-line entry point and the browser camera preview |
| [tests/](tests/) | Offline tests for the runner, plan and controller handshake |
| [data/](data/README.md) | Local taught poses, bed calibration, run outputs and recorded data |
| [docs/](docs/challenge.md) | Challenge brief, deliverables and [reference material](docs/links.md) |
| [infra/](infra/README.md) | Shared Mac, SSH, Windows and onboarding |
| [johan/paving/](johan/paving/README.md), `vlad/`, other teammate folders | Experiments, source plans and compatibility entry points |

Run the shared tests with `python3 -m pytest tests` in an environment with pytest and Requests. Keep controller credentials, large data and run outputs out of Git. [Team rules](AGENTS.md)
