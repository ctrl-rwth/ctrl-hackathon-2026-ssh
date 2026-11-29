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

## Large files on Hugging Face

Large files that the submission needs are shared through the public dataset [ctrl-team-ssh/paving](https://huggingface.co/datasets/ctrl-team-ssh/paving) instead of Git.

The dataset mirrors the repository's own paths. A recording at `data/johan-video/first_stone_placed_clip.mp4` here is stored at `data/johan-video/first_stone_placed_clip.mp4` in the dataset, and the CLIP weights at `weights/clip/ViT-B-32.pt` keep that path too. A download into the repository root therefore puts every file where the code expects it.

To download, install the Hugging Face client and run this from the repository root. No account is needed because the dataset is public. The `--include` filters keep the dataset card from overwriting the repository README.

```sh
pip install -U huggingface_hub
hf download ctrl-team-ssh/paving --repo-type dataset --local-dir . --include "data/*" "weights/*"
```

To upload, join the `ctrl-team-ssh` organization on Hugging Face and sign in with a token that has write access. Pass the same path twice, once as the local folder and once as the path in the dataset. Use `hf upload-large-folder` for folders of several gigabytes.

```sh
hf auth login
hf upload ctrl-team-ssh/paving data/johan-video data/johan-video --repo-type dataset
```

After an upload, add the folder to the table below so the jury knows what the download contains.

| Dataset path | Contents | Used by |
|---|---|---|
| `demo.mp4` | Demo video of the robot laying stones, 29 Nov | Jury and [README](../README.md) |

Keep recordings, source images and calibration inputs with their original runs. Put new shared inputs under `site/` and let the shared command write to `runs/` and `sim/`. The current plan and bed calibration still need to be supplied to a plan-based run. Keep ad hoc code with its run until the team has extracted any logic it wants to keep. Controller logins live in the ignored `scripts/.env` file. [Example config](../scripts/.env.example).
