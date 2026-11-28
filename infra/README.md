# Team setup — shared laptop

Everyone works **on one laptop (the host)** over SSH. The AWS VM is only a doorway, because
uni WiFi (eduroam) won't let laptops connect to each other directly.

```
teammate laptop ──ssh──▶ AWS VM (16.171.22.108, "jump") ──reverse tunnel──▶ host laptop
                                                                         ├─ /Users/Shared/ctrlteam/ctrl-team-ssh  (one shared checkout)
                                                                         └─ each person: own macOS user, own Claude/Codex login
```

- **Code:** one checkout, everyone edits it live — no syncing.
- **Agents:** each person runs Claude / Codex normally, in the shared folder, with their own account.
- **Seeing each other's work:** after every finished agent turn, hooks update `.ai/now.md` (who is
  doing what), `.ai/log.md` (short summary) and `.ai/sessions/` (the full conversation, readable `.md`).
  Agents read these too (see `AGENTS.md`). Say "catchup" to get a briefing.
- **Big files:** never through the VM (slow, and AWS charges for traffic). Pre-download, USB stick, or Ethernet cable — see the end of this file.

---

## 1. Teammate (on your own laptop) — 2 min

Nothing to clone or install on your laptop. You only need an SSH key and two config entries.

1. **Send your public key to the host** (one line, e.g. `cat ~/.ssh/id_ed25519.pub`; no key yet?
   `ssh-keygen -t ed25519`). The host adds it to `TEAM_KEYS` in `infra/team.env` with your username.
2. **Add this to `~/.ssh/config`** (Windows: `C:\Users\<you>\.ssh\config`), with your username:
   ```
   Host ctrl-jump
       HostName 16.171.22.108
       User jump

   Host ctrl
       HostName localhost
       Port 2222
       User <your-username>
       ProxyJump ctrl-jump
   ```
   If the key you sent isn't your default one, add `IdentityFile ~/.ssh/<that-key>` to **both** blocks.
3. **Test:** `ssh ctrl` → you're on the host as your own user. (One-off without config:
   `ssh -J jump@16.171.22.108 -p 2222 <your-username>@localhost`.)

## 2. Working on the host

The project lives at **`/Users/Shared/ctrlteam/ctrl-team-ssh`** (one shared checkout). Pick any:

- **Claude desktop app** (Code tab) → new session → SSH → host `ctrl` → folder above.
  Claude Code is installed on the host automatically for your user on first connect.
- **Codex desktop app** → Settings → Connections → add `ctrl` → folder above.
  `codex` is installed on the host; log in once there: `ssh ctrl`, then `codex login`.
  First time in the project: **trust it** and run `/hooks` to approve the project hook (Codex
  skips new hooks until reviewed).
- **VS Code / Cursor**: *Remote-SSH: Connect to Host…* → `ctrl` → open the folder above.
  Dev servers / Jupyter on the host are forwarded to your browser automatically.
- **Terminal**: `ssh ctrl`, `cd /Users/Shared/ctrlteam/ctrl-team-ssh`, then `claude` / `codex`.
  If `claude` keeps asking to log in over SSH (macOS Keychain is locked in SSH sessions): on your
  own laptop run `claude setup-token`, then on the host add `export CLAUDE_CODE_OAUTH_TOKEN=...` to
  your `~/.zshrc` (your account only — never the shared folder).

**Tools on the host** (Homebrew, `/opt/homebrew/bin`, on everyone's PATH): `claude`, `codex`,
`python3` (**3.12**, set by `PYTHON_FORMULA` in `infra/team.env`; `.python-version` pins it for `uv`),
`uv`, `git`. Global `pip install` is blocked, so use a virtualenv:
`uv venv && source .venv/bin/activate && uv pip install …`. No Node for teammates; ask the host to `brew install node` if needed.
Installing system-wide tools affects everyone: ask the host first.

Git works out of the box: `git pull` / `git push` in the shared checkout use a team deploy key
on the host, so you need no GitHub access of your own. Your commits are signed
`<username> <<username>@ctrlteam.local>` — change it with `git config --global user.name/user.email`.

Your own working space is the folder named after you at the repo root (`/<your-username>/`).
For the hackathon, run the paving demo from [`johan/paving/`](../johan/paving/README.md).
See [the integration plan](../src/README.md) and [the team rules](../AGENTS.md).

## 3. Host — one-time setup (already done; for re-runs)

Prerequisite: AWS VM reachable as `ssh aws-robot-vpn`.

1. Paste every teammate's line into `TEAM_KEYS` in `infra/team.env` (one `<username> <public key>` per line).
2. Accounts, team group, shared folder, git names, deploy key, key-only SSH:
   ```bash
   sudo infra/host/setup-host-mac.sh --dry-run   # look first
   sudo infra/host/setup-host-mac.sh
   ```
3. **System Settings → General → Sharing → Remote Login: ON.**
4. Shared checkout (as yourself), then re-run step 2 once so it uses the deploy key:
   ```bash
   git clone git@github.com:nicolaslee2000/ctrl-team-ssh.git /Users/Shared/ctrlteam/ctrl-team-ssh
   gh repo deploy-key add /etc/ctrlteam/github-deploy-key.pub --allow-write --title "ctrlteam host"
   ```
5. Tunnel to the AWS VM:
   ```bash
   infra/host/tunnel.sh keygen
   infra/aws/setup-jump-host.sh --dry-run && infra/aws/setup-jump-host.sh
   infra/host/tunnel.sh install
   infra/host/tunnel.sh status
   ```
6. New teammate later? Add their line to `TEAM_KEYS`, re-run step 2 and `infra/aws/setup-jump-host.sh`,
   and add their personal folder.

During the event: keep the host **plugged in, lid open**, and run `caffeinate -dimsu` in a terminal.

## 4. Daily use

Connect (`ssh ctrl` or VS Code Remote-SSH), open `/Users/Shared/ctrlteam/ctrl-team-ssh`, run `claude` or `codex` as usual.

| Want to know | Open |
|---|---|
| Who is doing what right now | `.ai/now.md` (VS Code Markdown preview refreshes when it changes) |
| What has been done, decisions, open issues | `.ai/log.md` — or tell your agent **"catchup"** |
| Exactly what happened in someone's conversation | `.ai/sessions/<tool>-<name>-<id>.md` |

Updates appear when an agent **finishes** a turn, not while it is still working.

## 5. Agent log (`.ai/`)

| File | What | In git |
|---|---|---|
| `.ai/log.md` | One entry per finished agent turn: who, tool, prompt, files, commands, reply/Handoff, session link. Newest first, latest 50 entries. | no |
| `.ai/archive/` | Older log entries by month, newest first | no |
| `.ai/now.md` | Who is working / idle right now | no |
| `.ai/sessions/` | Full conversations, one per person+session: `.md` readable for people, `.jsonl` raw for agents (secrets redacted) | no |
| `.ai/hooks/agent_log.py` | The hook (Claude: `.claude/settings.json`, Codex: `.codex/hooks.json`) | yes |

The live log stays on the shared Mac. Hooks create it on the first finished agent turn if the file is absent.
Use catch-up from the shared checkout to read it.

Hook problems never interrupt the agent; they're written to `.ai/.hook-errors.log`.
Redaction catches common key/token formats, not everything — don't paste secrets into prompts.

## 6. Troubleshooting

- **`ssh ctrl` hangs / refused:** host tunnel down → on host `infra/host/tunnel.sh status` / `logs`.
- **Eduroam blocks port 22 outbound:** test `ssh ctrl-jump` from campus. If blocked, run SSH on
  443 on the VM as well (open 443 in the AWS security group) and set `Port 443` for `ctrl-jump`.
- **Git "dubious ownership":** the setup script adds `safe.directory`; re-run it for new users.
- **`git push` denied:** the deploy key isn't registered → host runs the `gh repo deploy-key add` line above.
- **Permission denied on files someone else created:** check `umask` is `0002` (`ssh ctrl` again after setup), or ask the host to run `sudo chmod -R +a "group:ctrlteam allow read,write,append,delete,file_inherit,directory_inherit" /Users/Shared/ctrlteam`.

## 7. Big files (datasets, weights)

The VM path is for SSH/code only. For data:
1. **Pre-download** to the host before the event (`data/`, or a shared HF cache:
   `export HF_HOME=/Users/Shared/ctrlteam/.hf-cache`).
2. **USB stick** (`CTRLSSH`, exFAT) for one-off copies.
3. **Ethernet cable / small switch** between laptops for repeated transfers (not connected to the
   uni network — RWTH rules forbid own routers/APs on their network).

## 8. Run ABB simulation on Windows from the Mac

The shared Mac is the development host. The Windows PC hosts RobotStudio and WSL. RobotStudio starts the
ABB Virtual Controller, and the Python client in WSL talks to it on a Windows loopback port. SSH starts
the Python process. Use Remote Desktop if you need the RobotStudio window.

1. **Windows access.** Use a Windows account with OpenSSH public-key access. Both computers need a network
   route to each other, such as an accepted Tailscale device share. Confirm the SSH host key with the
   Windows owner, then try `ssh <windows-user>@<windows-host> wsl --list --verbose` from the Mac.
   The helper below uses the default WSL distribution.
2. **Code and credentials.** Use a Git clone in WSL and sync the selected commit through Git. The current
   Python entry points are in `johan/paving/`. An existing standalone copy of the paving project also
   works if it has the same entry points. Keep the virtual controller login in the WSL project's local
   `.env`. Use [Johan’s PavingServer.mod](../johan/paving/rapid/PavingServer.mod) in the virtual station.
3. **Start the GoFa station.** Open RobotStudio in the Windows desktop, start the GoFa Virtual Controller,
   and identify its HTTPS Robot Web Services port. Follow the
   [virtual controller setup](../johan/paving/docs/2026-11-28-offline-sim.md#level-3-robotstudio-virtual-controller).
   WSL must reach the Windows service on `127.0.0.1`.
4. **Run from the Mac.** Replace the host, absolute WSL project path and port in the examples.
   Check status before starting the simulation demo.

   ```sh
   infra/windows/abb-vc.sh windows-ssh-alias /home/operator/ctrl-team-ssh/johan/paving 4443 status
   infra/windows/abb-vc.sh windows-ssh-alias /home/operator/ctrl-team-ssh/johan/paving 4443 demo
   ```

The helper sets the target to `127.0.0.1` with the supplied port, overriding any controller address in the
project's `.env`. For the physical GoFa, use the approved Ethernet connection and the project's read-only
status check from the connected computer. [Physical controller setup](../johan/paving/README.md#setup-laptop-wsl-ubuntu-2204)
