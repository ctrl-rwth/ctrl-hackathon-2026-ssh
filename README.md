# Paving the Way

CTRL Construction Robotics Hackathon project for Schlun Bau. The team uses an ABB GoFa on a Clearpath Husky to lay paving stones from a digital plan. [Challenge brief and deliverables](docs/challenge.md)

**[Watch the demo video](https://huggingface.co/datasets/ctrl-team-ssh/paving/blob/main/demo.mp4)** of the robot laying stones on 29 Nov.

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

### Camera pick and place on the robot (final pipeline, 29 Nov)

This is what ran on the GoFa on the last morning. The wrist camera chooses each stone from the pile, the arm carries it to a slot of the paving plan and sets it down, and the operator's hand corrections are saved and reused.

```sh
# grab test: the camera picks, the operator corrects the grip by hand if it is off, the offset is learned
python3 scripts/paving.py learn-grip -n 2

# lay plan slots: stones from the camera, corner slots with the run5 slide, the others straight down
python3 scripts/paving.py row row_pick plan_x -n 3 --place-list plan_143,plan_145,plan_147 \
    --placer mixed --open-sides "143:1,-1;145:1,-1;147:1,-1" \
    --pick-from-camera --picker depth-first --real --confirm none --held-check ask
```

- **Pick** ([pick3.py](src/paving/pick3.py)): overview photo with depth, then up to four close looks. Grounding DINO and SAM 2 outline the stones. A stone is refused if the cups do not fit, the top is not flat, or the camera housing or the robot's wrist would land on a higher stone. If every stone in view is blocked, the camera looks again at the higher stones and takes those first.
- **Place** ([place_teach.py](src/paving/place_teach.py)): slots with open sides use the guarded run5 slide ([run5_demo.py](src/paving/run5_demo.py)); the others go straight down and release only within 2 mm of the seat. Slots that were never taught get their seat from a fit of the taught ones ([learn_place.py](src/paving/learn_place.py)).
- **Learning from the operator**: `learn-grip` turns a hand correction of the grip into the gripper offset. When a set-down touches something, the stone stays on the gripper, the operator seats it by hand, and that pose is saved as the slot.
- **Needs**: the model environment (PyTorch, Grounding DINO, SAM 2 weights), the ifm O3R wrist camera with a hand-eye calibration, and taught poses in `data/site/`. The run scripts used at the robot are in [johan/paving/scripts/](johan/paving/scripts/) (`preflight.sh`, `row.sh`, `teach_slot.sh`).
- **Result on 29 Nov**: slots 145 and 147 were laid by the robot without help; 143 after one hand correction. The lying slots between two upright stones (144, 148) still needed the operator.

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

Run the shared tests with `python3 -m pytest tests` in an environment with pytest and Requests. Keep controller credentials, large data and run outputs out of Git. Large files the project needs are shared publicly on Hugging Face at [ctrl-team-ssh/paving](https://huggingface.co/datasets/ctrl-team-ssh/paving). [Download and upload commands](data/README.md#large-files-on-hugging-face) · [Team rules](AGENTS.md)
