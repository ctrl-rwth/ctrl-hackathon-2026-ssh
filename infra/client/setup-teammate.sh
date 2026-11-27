#!/usr/bin/env bash
# Run on YOUR OWN laptop (macOS or Linux; on Windows use Git Bash or WSL).
#
#   infra/client/setup-teammate.sh <username>
#
# - creates an SSH key for the team (~/.ssh/ctrlteam) if you don't have one
# - adds "ctrl-jump" and "ctrl" entries to ~/.ssh/config
# - prints your public key: send it to the host (it goes in TEAM_KEYS in infra/team.env)
# Afterwards (once the host has added you):  ssh ctrl
set -euo pipefail
cd "$(dirname "$0")/../.."
source infra/team.env

U="${1:-}"
[[ "$U" =~ ^[a-z][a-z0-9_-]{1,30}$ ]] || { echo "Usage: $0 <username>  (lowercase, e.g. alice)" >&2; exit 1; }

KEY="$HOME/.ssh/ctrlteam"
mkdir -p "$HOME/.ssh"; chmod 700 "$HOME/.ssh"
[[ -f "$KEY" ]] || ssh-keygen -t ed25519 -N "" -C "$U@ctrlteam" -f "$KEY"

CFG="$HOME/.ssh/config"; touch "$CFG"; chmod 600 "$CFG"
if ! grep -q "^Host ctrl-jump$" "$CFG"; then
  cat >> "$CFG" <<EOF

# >>> ctrlteam >>>
Host ctrl-jump
    HostName $JUMP_HOST_IP
    User jump
    IdentityFile $KEY
    IdentitiesOnly yes

Host ctrl
    HostName localhost
    Port $TUNNEL_PORT
    User $U
    ProxyJump ctrl-jump
    IdentityFile $KEY
    IdentitiesOnly yes
    ForwardAgent yes
    ServerAliveInterval 30
    # same-room fast path / big files: see docs/setup.md
# <<< ctrlteam <<<
EOF
  echo "Added 'ctrl' and 'ctrl-jump' to $CFG"
else
  echo "$CFG already has ctrlteam entries (left unchanged)"
fi

echo
echo "Send this line to the host (it goes in TEAM_KEYS in infra/team.env):"
echo
echo "$U $(cat "$KEY.pub")"
echo
echo "When the host confirms, connect with:  ssh ctrl"
