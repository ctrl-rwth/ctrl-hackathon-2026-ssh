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

Earlier recordings, calibration captures and simulation runs keep their existing paths. Keep the source and date with new recordings so the team can find the relevant run. Controller logins live in a local ignored `.env` file outside this data layout.
