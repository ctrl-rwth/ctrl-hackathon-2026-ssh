---
name: catchup
description: Brief the user on what the rest of the team and their agents (Claude and Codex) have been doing in this repo, using the shared .ai/ log. Use when the user says catchup, "what did the others do", "what's everyone working on", or wants context on a teammate's recent work.
---

1. Read `.ai/now.md` — who is working right now and on what.
2. Read the top ~10 entries of `.ai/log.md` (newest first; entries start with `### MM-DD HH:MM · `).
3. Only if a question needs more detail, search the matching session in `.ai/sessions/`
   (prefer the readable `.md`; use `grep`/targeted reads rather than reading it whole).
4. Reply with a short briefing:
   - **Now:** who is doing what
   - **Recently done:** one line per entry that matters
   - **Decisions & dead ends** worth knowing
   - **Touches your work:** anything overlapping the user's current files or task
   Keep it under ~15 lines unless asked for more.
