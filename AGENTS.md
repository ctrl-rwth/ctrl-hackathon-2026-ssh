# AGENTS.md — rules for every coding agent (Claude Code, Codex, …)

Project: **ctrl team ssh** — hackathon robotics project. Several people run agents at the
same time in **one shared checkout** on the host laptop (`/Users/Shared/ctrlteam/ctrl-team-ssh`).
Other agents may be editing files right now. Act accordingly.

**The challenge** (what we're building, deliverables, jury criteria): [docs/challenge.md](docs/challenge.md).

## Before you start a task
1. Read `.ai/now.md` (who is working on what right now) and the top ~5 entries of `.ai/log.md` (newest first).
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

## Code — `src/` vs personal folders
- **`src/`** is the main project code (what we run and demo). Change it deliberately, keep it working.
- **Each teammate has a personal folder at the repo root, named after them** (e.g. `/alice/`).
  It's free space for experiments, prototypes and scratch code.
- Work in **your user's** personal folder by default; never edit another person's folder without
  their OK. Your user's macOS username tells you who they are.
- Code in `src/` must never import from a personal folder. When something in a personal folder
  is ready, ask your user before moving it into `src/`.

## Docs — keep `docs/` clean
- **Your docs go in `docs/ai/` by default:** plans, analyses, research notes, reports, summaries,
  explorations, anything written along the way. Name new files `YYYY-MM-DD-<topic>.md`.
- **Update, don't duplicate:** if a file on the same topic exists (in `docs/ai/` or `docs/`), extend it.
- **`docs/` itself is for docs that truly belong to the project:** the challenge brief,
  architecture/design (how the system works), short decision records, and final deliverables
  (pitch, one-pager, dataset description).
- **How the team collaborates is not project work:** SSH, tunnel, shared-host setup and onboarding docs
  live in `infra/` (guide: `infra/README.md`), never in `docs/`.
- **Writing to `docs/` (outside `docs/ai/`) needs your user's OK first.** Ask before creating or
  moving a file there, saying which file and why it belongs in `docs/`. Editing an existing `docs/`
  file for your task is fine.
- Don't create markdown files anywhere else (repo root, next to code) unless your user asks.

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
entries, open a session in `.ai/sessions/` only if you need detail (prefer the readable `.md`;
search it rather than reading it whole), then give a short briefing: who is doing what, recent
decisions, open problems, and anything that touches your user's current task.

## Layout
`src/` main code · `/<name>/` personal folders · `scripts/` helper scripts · `tests/` · `docs/` (start with `docs/challenge.md`; agent-written docs in
`docs/ai/`) · `data/` local-only
big files · `infra/` everything about how the team collaborates (SSH, tunnel, shared-host setup guide in `infra/README.md`) · `.ai/` shared agent log (written by hooks).
Code structure is not decided yet — agree on new top-level folders with the team before creating them.
