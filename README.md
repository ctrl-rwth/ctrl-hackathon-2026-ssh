# ctrl team ssh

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
| `docs/` | Notes, diagrams — **start with [docs/setup.md](docs/setup.md)** |
| `tests/` | Tests |
| `infra/` | Team setup: SSH accounts, AWS jump host, tunnel |
| `bin/` | Team tools (`team-session`, `team-watch`) |
| `.ai/` | Shared agent log, written by Claude/Codex hooks |
| `data/` | Datasets — **local only, not tracked by git** |
| `models/` | Checkpoints / weights — **local only, not tracked by git** |

## Working together

Everyone works on the shared host laptop over SSH — see **[docs/setup.md](docs/setup.md)**.
Agent rules for Claude and Codex: [AGENTS.md](AGENTS.md).

## Git rules

- Small commits, straight to `main`, pull often.
- Never commit datasets, weights, or secrets (`.env`). Share big files via USB SSD / HF Hub.
