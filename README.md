# ctrl team sssh

Hackathon project — robotics.

## Layout

| Folder | What goes here |
|---|---|
| `robot/` | Robot control, drivers, hardware interface |
| `perception/` | Cameras, sensors, vision |
| `sim/` | Simulation environments and assets |
| `ml/` | Training and inference code |
| `configs/` | Config files (robot params, experiments) |
| `scripts/` | Helper / setup scripts |
| `docs/` | Notes, diagrams |
| `tests/` | Tests |
| `data/` | Datasets — **local only, not tracked by git** |
| `models/` | Checkpoints / weights — **local only, not tracked by git** |

## Git rules

- Small commits, straight to `main`, pull often.
- Never commit datasets, weights, or secrets (`.env`). Share big files via USB SSD / HF Hub.
