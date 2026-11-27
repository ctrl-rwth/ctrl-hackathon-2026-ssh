#!/usr/bin/env bash
# Reverse SSH tunnel: HOST laptop -> AWS jump host, so teammates can reach this laptop's SSH.
# Runs as a launchd agent that restarts automatically (WiFi drops, sleep, reboot).
#
#   infra/host/tunnel.sh keygen     # once: create the dedicated tunnel key
#   infra/host/tunnel.sh install    # start now + on every login
#   infra/host/tunnel.sh status     # is it up?
#   infra/host/tunnel.sh logs
#   infra/host/tunnel.sh uninstall
#   infra/host/tunnel.sh run        # foreground (debugging)
set -euo pipefail
cd "$(dirname "$0")/../.."
source infra/team.env

KEY="$HOME/.ssh/ctrlteam_tunnel"
LABEL="com.ctrlteam.tunnel"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/ctrlteam-tunnel.log"

ssh_args=(-N -T -i "$KEY" -o IdentitiesOnly=yes
  -o ServerAliveInterval=15 -o ServerAliveCountMax=3
  -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=accept-new
  -R "localhost:${TUNNEL_PORT}:localhost:22" "tunnel@${JUMP_HOST_IP}")

case "${1:-}" in
  keygen)
    [[ -f "$KEY" ]] && { echo "Key exists: $KEY"; exit 0; }
    ssh-keygen -t ed25519 -N "" -C "ctrlteam-tunnel@$(hostname -s)" -f "$KEY"
    echo "Created $KEY. Next: infra/aws/setup-jump-host.sh" ;;
  run)
    exec /usr/bin/ssh "${ssh_args[@]}" ;;
  install)
    [[ -f "$KEY" ]] || { echo "Run: $0 keygen" >&2; exit 1; }
    mkdir -p "$(dirname "$PLIST")" "$(dirname "$LOG")"
    {
      echo '<?xml version="1.0" encoding="UTF-8"?>'
      echo '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">'
      echo '<plist version="1.0"><dict>'
      echo "  <key>Label</key><string>$LABEL</string>"
      echo '  <key>ProgramArguments</key><array><string>/usr/bin/ssh</string>'
      for a in "${ssh_args[@]}"; do printf '    <string>%s</string>\n' "$a"; done
      echo '  </array>'
      echo '  <key>RunAtLoad</key><true/>'
      echo '  <key>KeepAlive</key><true/>'
      echo '  <key>ThrottleInterval</key><integer>10</integer>'
      echo "  <key>StandardOutPath</key><string>$LOG</string>"
      echo "  <key>StandardErrorPath</key><string>$LOG</string>"
      echo '</dict></plist>'
    } > "$PLIST"
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
    launchctl bootstrap "gui/$(id -u)" "$PLIST"
    echo "Tunnel installed. Check with: $0 status" ;;
  uninstall)
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"; echo "Tunnel removed." ;;
  status)
    if launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null | grep -q "state = running"; then
      echo "launchd: running"
    else
      echo "launchd: NOT running"
    fi
    tail -n 3 "$LOG" 2>/dev/null || true ;;
  logs)
    tail -n 50 "$LOG" ;;
  *)
    sed -n '2,12p' "$0"; exit 1 ;;
esac
