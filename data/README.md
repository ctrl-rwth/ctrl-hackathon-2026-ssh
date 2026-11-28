# Local paving data

Files under `data/` stay on the machine that uses or records them. Git tracks this README. Site settings belong with the current robot and bed setup.

| Path | Contents |
|---|---|
| `site/positions.json` | Named, taught pickup and placement poses. Seeded on the shared Mac from the last shared pose file. Teach or verify poses for the actual setup before using them on hardware. |
| `site/bed_in_base.json` | Transform from plan coordinates into the robot base frame. Written by `python3 scripts/paving.py plan calibrate` with the site’s reference poses. |
| `site/paving_plan.json` | Optional default plan input. You can also pass a specific plan file with `plan --plan <path>`. |
| `runs/lay_row/`, `runs/lay_plan/` | JSON results produced by the shared paving command. |
| `sim/state.json`, `sim/targets.json` | Current offline simulation state and demo targets. |
| `paving_geometry.json` | Source measurements of the lab’s pavers, test area and oval obstacle, in millimetres. |

## Existing lab data

| Path | Contents |
|---|---|
| `johan-video/` | Husky recordings and stills used for the demo |
| `vlad-blocks-dataset/` | Active stone detection dataset, model weights and comparison results |
| `johan-handeye/`, `johan-realsense-2026-11-28/`, `bed_topview/` | Raw calibration and bed captures, derived views, and one-off test scripts |
| `3dmodel/` and root geometry JSON files | Mount prototypes, measurements and exported fit checks |
| `camera-live-*`, `dongyoon-preview.*`, `johan-first-frames/`, `nick-vision/`, `vlad-plan-review/` | Saved previews and test captures, some linked from team notes |

Keep recordings, source images and calibration inputs with their original runs. Put new shared inputs under `site/` and let the shared command write to `runs/` and `sim/`. The current plan and bed calibration still need to be supplied to a plan-based run. Keep ad hoc code with its run until the team has extracted any logic it wants to keep. Controller logins live in the ignored `scripts/.env` file. [Example config](../scripts/.env.example).
