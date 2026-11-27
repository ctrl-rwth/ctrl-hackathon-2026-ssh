#!/usr/bin/env bash
# Configure the AWS VM as a locked-down SSH jump host.
#
# Run on the HOST laptop (the one with admin SSH access to the VM):
#   infra/aws/setup-jump-host.sh            # apply
#   infra/aws/setup-jump-host.sh --dry-run  # show what would be sent
#
# It creates two restricted users on the VM:
#   tunnel  - only the host laptop's tunnel key; may ONLY listen on localhost:$TUNNEL_PORT
#   jump    - teammates' keys; may ONLY connect to localhost:$TUNNEL_PORT (no shell)
# Safe to re-run: authorized_keys are rebuilt from TEAM_KEYS (infra/team.env) each time.
set -euo pipefail
cd "$(dirname "$0")/../.."
source infra/team.env

DRY_RUN=0; [[ "${1:-}" == "--dry-run" ]] && DRY_RUN=1

TUNNEL_PUB="${TUNNEL_PUB:-$HOME/.ssh/ctrlteam_tunnel.pub}"
if [[ ! -f "$TUNNEL_PUB" ]]; then
  echo "Missing $TUNNEL_PUB. Create the host tunnel key first:  infra/host/tunnel.sh keygen" >&2
  exit 1
fi

load_team_keys || exit 1

# permitopen="none" is not valid in authorized_keys (only in sshd_config), so the
# "tunnel may not open forwards / jump may not listen" rules live in the Match blocks below.
tunnel_auth="restrict,port-forwarding,permitlisten=\"localhost:${TUNNEL_PORT}\" $(cat "$TUNNEL_PUB")"
jump_auth=""
for key in "${TEAM_PUBKEYS[@]}"; do
  jump_auth+="restrict,port-forwarding,permitopen=\"localhost:${TUNNEL_PORT}\" ${key}"$'\n'
done

remote_script=$(cat <<'REMOTE'
set -euo pipefail
for u in tunnel jump; do
  id "$u" >/dev/null 2>&1 || useradd --create-home --shell /usr/sbin/nologin "$u"
  install -d -m 700 -o "$u" -g "$u" "/home/$u/.ssh"
done
printf '%s\n' "$TUNNEL_AUTH" > /home/tunnel/.ssh/authorized_keys
printf '%s' "$JUMP_AUTH" > /home/jump/.ssh/authorized_keys
for u in tunnel jump; do
  chown "$u:$u" "/home/$u/.ssh/authorized_keys"; chmod 600 "/home/$u/.ssh/authorized_keys"
done
cat > /etc/ssh/sshd_config.d/60-ctrlteam.conf <<CONF
# Managed by ctrl-team-ssh infra/aws/setup-jump-host.sh
ClientAliveInterval 30
ClientAliveCountMax 3
Match User tunnel,jump
    AllowTcpForwarding yes
    GatewayPorts no
    PermitTTY no
    X11Forwarding no
    AllowAgentForwarding no
    ForceCommand /bin/false
Match User tunnel
    PermitOpen none
    PermitListen localhost:$TUNNEL_PORT
Match User jump
    PermitOpen localhost:$TUNNEL_PORT
    PermitListen none
CONF
sshd -t
systemctl reload ssh 2>/dev/null || systemctl reload sshd
echo "jump host ready: $(grep -c . /home/jump/.ssh/authorized_keys) teammate key(s), tunnel port localhost:$TUNNEL_PORT"
REMOTE
)

if (( DRY_RUN )); then
  echo "== would configure $JUMP_HOST_ADMIN_SSH with:"
  echo "-- tunnel authorized_keys:"; echo "$tunnel_auth"
  echo "-- jump authorized_keys:"; printf '%s' "$jump_auth"
  exit 0
fi

ssh "$JUMP_HOST_ADMIN_SSH" \
  "sudo TUNNEL_AUTH=$(printf '%q' "$tunnel_auth") JUMP_AUTH=$(printf '%q' "$jump_auth") TUNNEL_PORT=$TUNNEL_PORT bash -s" \
  <<< "$remote_script"
