# AGENTS.md — rules for every coding agent (Claude Code, Codex, …)

Project: **ctrl team ssh** — hackathon robotics project. Several people run agents at the
same time in **one shared checkout** on the host laptop (`/Users/Shared/ctrlteam/ctrl-team-ssh`).
Other agents may be editing files right now. Act accordingly.

**The challenge** (what we're building, deliverables, jury criteria): [docs/challenge.md](docs/challenge.md).

## Before you start a task
1. Read `.ai/now.md` (who is working on what right now) and the last ~5 entries of `.ai/log.md`.
2. If someone else is clearly working in the same files, tell your user before editing them.

## While working
- Stay inside the folders your task needs. Don't reformat or "clean up" files you weren't asked to touch.
- Never edit someone else's in-progress work without your user's OK.
- Don't run installs, dependency upgrades, migrations, or `git reset/checkout/stash/clean` on the
  shared checkout without asking your user first — they affect everyone.
- Big files (datasets, weights, recordings) live in `data/` and are never committed.
- Never print or commit secrets (`.env`, tokens, keys).

## Git
- Small commits, straight to `main`, with a message that says *why*.
- Commit only your own changes: `git add <your files>`, never `git add -A` (others' work is in the same tree).
- `git pull --rebase` before pushing.

## When you finish a task
End your final reply with a section exactly like this (it is copied into the team log):

```
### Handoff
- Changed: <what, where>
- Decisions: <what you chose and why>
- Dead ends: <what you tried that didn't work>
- Open: <unfinished things, known issues, next steps>
```

Keep it short. Skip bullets that are empty.

## Catch-up
If your user says **"catchup"** (or `/catchup`): read `.ai/now.md` and the recent `.ai/log.md`
entries, open a session file in `.ai/sessions/` only if you need detail (search it, don't read
it whole — they can be several MB), then give a short briefing: who is doing what, recent
decisions, open problems, and anything that touches your user's current task.

## Layout
`scripts/` helper scripts · `tests/` · `docs/` (start with `docs/challenge.md`) · `data/` local-only
big files · `infra/` team setup (SSH, tunnel) · `bin/` team tools · `.ai/` shared agent log (written by hooks).
Code structure is not decided yet — agree on new top-level folders with the team before creating them.
