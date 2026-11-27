# ctrl team ssh

Hackathon project — robotics. **Challenge: a mobile robot that lays paving stones from a digital plan** (partner: Schlun Bau). Full brief: [docs/challenge.md](docs/challenge.md).

## Layout

| Folder | What goes here |
|---|---|
| `src/` | Main project code (what we run and demo) |
| `/<name>/` | One personal folder per teammate: free space for experiments |
| `scripts/` | Helper / setup scripts |
| `docs/` | Notes, diagrams — **start with [docs/setup.md](docs/setup.md)** |
| `docs/ai/` | Docs written by agents (plans, notes, reports) — keeps `docs/` clean |
| `tests/` | Tests |
| `infra/` | Team setup: SSH accounts, AWS jump host, tunnel |
| `.ai/` | Shared agent log, written by Claude/Codex hooks |
| `data/` | Datasets, recordings, model weights — **local only, not tracked by git** |

## Working together

Everyone works on the shared host laptop over SSH — see **[docs/setup.md](docs/setup.md)**.
Agent rules for Claude and Codex: [AGENTS.md](AGENTS.md).

## Git rules

- Small commits, straight to `main`, pull often.
- Never commit datasets, weights, or secrets (`.env`). Share big files via USB SSD / HF Hub.
