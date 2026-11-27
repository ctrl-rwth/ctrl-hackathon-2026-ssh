# Team setup — shared laptop

Everyone works **on one laptop (the host)** over SSH. The AWS VM is only a doorway, because
uni WiFi (eduroam) won't let laptops connect to each other directly.

```
teammate laptop ──ssh──▶ AWS VM (16.171.22.108, "jump") ──reverse tunnel──▶ host laptop
                                                                         ├─ /Users/Shared/ctrlteam/ctrl-team-ssh  (one shared checkout)
                                                                         ├─ each person: own macOS user, own Claude/Codex login
                                                                         └─ tmux sessions everyone can watch
```

- **Code:** one checkout, everyone edits it live — no syncing.
- **Agents:** each person runs Claude / Codex in their own tmux session (`team-session`).
- **Watching:** `team-watch alice` shows Alice's live Claude/Codex (read-only).
- **Context:** hooks write every finished agent turn to `.ai/log.md`; `.ai/now.md` shows who is doing what. Agents read both (see `AGENTS.md`). Say "catchup" to get a briefing.
- **Big files:** never through the VM (slow, and AWS charges for traffic). Pre-download, USB stick, or Ethernet cable — see the end of this file.

---

## 1. Teammate (on your own laptop) — 5 min

```bash
git clone git@github.com:nicolaslee2000/ctrl-team-ssh.git && cd ctrl-team-ssh
infra/client/setup-teammate.sh <username>      # lowercase, e.g. alice
```
Send the printed public key to the host (or commit it as `infra/team/keys/<username>.pub`).
When the host says you're added:
```bash
ssh ctrl
```
VS Code / Cursor: *Remote-SSH: Connect to Host…* → `ctrl`, open `/Users/Shared/ctrlteam/ctrl-team-ssh`.
Dev servers / Jupyter on the host are forwarded to your browser automatically by Remote-SSH.

Windows: use Git Bash or WSL to run the script, or copy the `Host ctrl-jump` / `Host ctrl`
blocks from the script into `C:\Users\<you>\.ssh\config` by hand.

## 2. Host — one-time setup

Prerequisites: `brew install tmux`, AWS VM reachable as `ssh aws-robot-vpn`.

1. Put every teammate's key in `infra/team/keys/<username>.pub`.
2. Create accounts, team group, shared folder, key-only SSH:
   ```bash
   sudo infra/host/setup-host-mac.sh --dry-run   # look first
   sudo infra/host/setup-host-mac.sh
   ```
3. **System Settings → General → Sharing → Remote Login: ON.**
4. Shared checkout (as yourself):
   ```bash
   git clone git@github.com:nicolaslee2000/ctrl-team-ssh.git /Users/Shared/ctrlteam/ctrl-team-ssh
   ```
5. Tunnel to the AWS VM:
   ```bash
   infra/host/tunnel.sh keygen
   infra/aws/setup-jump-host.sh --dry-run && infra/aws/setup-jump-host.sh
   infra/host/tunnel.sh install
   infra/host/tunnel.sh status
   ```
6. New teammate later? Add their `.pub`, re-run steps 2 and `infra/aws/setup-jump-host.sh`.

During the event: keep the host **plugged in, lid open**, and run `caffeinate -dimsu` in a terminal.

## 3. Everyone, first login on the host

```bash
ssh ctrl
claude            # log in with YOUR account
codex             # optional, YOUR account
```
If Claude keeps asking to log in over SSH (macOS Keychain is locked in SSH sessions): on your
**own** laptop run `claude setup-token`, then on the host add
`export CLAUDE_CODE_OAUTH_TOKEN=...` to your `~/.zshrc` (your account only — never the shared folder).

GitHub from the host: `ForwardAgent yes` (set by the setup script) lets `git push` use your own
laptop's GitHub key. Load it first on your laptop: `ssh-add ~/.ssh/<your-github-key>`.

Codex only: open the repo once in Codex, **trust the project**, then run `/hooks` and approve the
project hook (Codex skips new hooks until they're reviewed).

## 4. Daily use

| Do | Command |
|---|---|
| Start/attach your session, run agents inside | `team-session` |
| Who has a session | `team-watch` |
| Watch Alice live (detach: `Ctrl-b d`) | `team-watch alice` |
| Let Bob type in your session / revoke | `team-session --allow-write bob` / `team-session --revoke bob` |
| What's everyone doing | open `.ai/now.md` (VS Code preview refreshes live) |
| Recent agent work | `.ai/log.md` — or tell your agent **"catchup"** |
| Continue someone's conversation (your own branch of it) | read the session in `.ai/sessions/`, or ask your agent about it |

## 5. Agent log (`.ai/`)

| File | What | In git |
|---|---|---|
| `.ai/log.md` | One entry per finished agent turn: who, tool, prompt, files, commands, reply/Handoff, session link. Last 50 entries. | yes |
| `.ai/archive/` | Older log entries by month | yes |
| `.ai/now.md` | Who is working / idle right now | no |
| `.ai/sessions/` | Full session files (secrets redacted), one per person+session | no |
| `.ai/hooks/agent_log.py` | The hook (Claude: `.claude/settings.json`, Codex: `.codex/hooks.json`) | yes |

Hook problems never interrupt the agent; they're written to `.ai/.hook-errors.log`.
Redaction catches common key/token formats, not everything — don't paste secrets into prompts.

## 6. Troubleshooting

- **`ssh ctrl` hangs / refused:** host tunnel down → on host `infra/host/tunnel.sh status` / `logs`.
- **Eduroam blocks port 22 outbound:** test `ssh ctrl-jump` from campus. If blocked, run SSH on
  443 on the VM as well (open 443 in the AWS security group) and set `Port 443` for `ctrl-jump`.
- **`team-watch` says not accessible:** the owner must (re)run `team-session` so it grants the team access.
- **Git "dubious ownership":** the setup script adds `safe.directory`; re-run it for new users.
- **Permission denied on files someone else created:** check `umask` is `0002` (`ssh ctrl` again after setup), or ask the host to run `sudo chmod -R +a "group:ctrlteam allow read,write,append,delete,file_inherit,directory_inherit" /Users/Shared/ctrlteam`.

## 7. Big files (datasets, weights)

The VM path is for SSH/code only. For data:
1. **Pre-download** to the host before the event (`data/`, `models/`, or a shared HF cache:
   `export HF_HOME=/Users/Shared/ctrlteam/.hf-cache`).
2. **USB stick** (`CTRLSSH`, exFAT) for one-off copies.
3. **Ethernet cable / small switch** between laptops for repeated transfers (not connected to the
   uni network — RWTH rules forbid own routers/APs on their network).
