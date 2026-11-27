#!/usr/bin/env bash
# Prepare the HOST Mac (shared laptop) for the team.
#
#   sudo infra/host/setup-host-mac.sh --dry-run   # show what would happen
#   sudo infra/host/setup-host-mac.sh             # apply
#
# For every '<name> <public key>' line in TEAM_KEYS (infra/team.env) it:
#   - creates a macOS user <name> (random password, login is by SSH key only)
#   - installs the key, adds the user to the team group (+ SSH access group if one exists)
#   - sets up their shell: Homebrew PATH, umask 002, git safe.directory
# And once:
#   - creates the team group and the shared folder (group-writable, inherited ACL)
#   - disables SSH password login (keys only)
# Safe to re-run. It never deletes users or files.
set -euo pipefail
cd "$(dirname "$0")/../.."
REPO_SRC="$(pwd)"
source infra/team.env

DRY=0; [[ "${1:-}" == "--dry-run" ]] && DRY=1
run() { if (( DRY )); then echo "  [dry-run] $*"; else "$@"; fi; }
say() { echo "==> $*"; }

if (( ! DRY )) && [[ $EUID -ne 0 ]]; then echo "Run with sudo." >&2; exit 1; fi
OWNER="${SUDO_USER:-$(whoami)}"
[[ "$OWNER" == "root" ]] && { echo "Run via sudo from your normal account." >&2; exit 1; }

load_team_keys || exit 1

# --- team group --------------------------------------------------------------
say "Team group: $TEAM_GROUP"
dseditgroup -o read "$TEAM_GROUP" >/dev/null 2>&1 || run dseditgroup -o create -r "ctrl team ssh" "$TEAM_GROUP"
run dseditgroup -o edit -a "$OWNER" -t user "$TEAM_GROUP"

ssh_group_exists=0
dseditgroup -o read com.apple.access_ssh >/dev/null 2>&1 && ssh_group_exists=1
(( ssh_group_exists )) && run dseditgroup -o edit -a "$OWNER" -t user com.apple.access_ssh

# --- shared folder -----------------------------------------------------------
ACL="group:$TEAM_GROUP allow read,write,append,execute,delete,list,add_file,search,add_subdirectory,delete_child,readattr,writeattr,readextattr,writeextattr,readsecurity,file_inherit,directory_inherit"
say "Shared folder: $SHARED_DIR"
run mkdir -p "$SHARED_DIR"
run chown -R "$OWNER:$TEAM_GROUP" "$SHARED_DIR"
run chmod 2775 "$SHARED_DIR"
if ! ls -led "$SHARED_DIR" 2>/dev/null | grep -q "group:$TEAM_GROUP"; then
  run chmod -R +a "$ACL" "$SHARED_DIR"
fi

# --- users -------------------------------------------------------------------
setup_shell() {  # $1 = user
  local u="$1" home="/Users/$1"
  local block="# >>> ctrlteam >>>
[ -x /opt/homebrew/bin/brew ] && eval \"\$(/opt/homebrew/bin/brew shellenv)\"
umask 002
# <<< ctrlteam <<<"
  if ! grep -q ">>> ctrlteam >>>" "$home/.zprofile" 2>/dev/null; then
    if (( DRY )); then echo "  [dry-run] append ctrlteam block to $home/.zprofile"
    else printf '\n%s\n' "$block" >> "$home/.zprofile"; chown "$u" "$home/.zprofile"; fi
  fi
  # Run git from the user's home: the new user can't read the owner's cwd (e.g. ~/Desktop),
  # and git aborts when it can't read the current directory.
  if ! (cd "$home" && sudo -u "$u" -H git config --global --get-all safe.directory 2>/dev/null) | grep -qx "$SHARED_DIR/\*"; then
    (cd "$home" && run sudo -u "$u" -H git config --global --add safe.directory "$SHARED_DIR/*")
  fi
}

keyfile="$(mktemp)"; trap 'rm -f "$keyfile"' EXIT
for i in "${!TEAM_USERS[@]}"; do
  u="${TEAM_USERS[$i]}"
  printf '%s\n' "${TEAM_PUBKEYS[$i]}" > "$keyfile"
  say "User: $u"
  if ! id "$u" >/dev/null 2>&1; then
    run sysadminctl -addUser "$u" -fullName "$u (ctrl team)" -password "$(openssl rand -base64 24)" -home "/Users/$u"
    run createhomedir -c -u "$u"
  fi
  run dseditgroup -o edit -a "$u" -t user "$TEAM_GROUP"
  (( ssh_group_exists )) && run dseditgroup -o edit -a "$u" -t user com.apple.access_ssh
  run install -d -m 700 -o "$u" "/Users/$u/.ssh"
  run install -m 600 -o "$u" "$keyfile" "/Users/$u/.ssh/authorized_keys"
  (( DRY )) || setup_shell "$u"
  (( DRY )) && echo "  [dry-run] shell setup for $u (zprofile block, git safe.directory)"
done
say "Owner shell: $OWNER"
(( DRY )) || setup_shell "$OWNER"

# --- sshd: keys only ---------------------------------------------------------
say "SSH: disable password login"
SSHD_CONF="/etc/ssh/sshd_config.d/100-ctrlteam.conf"
if (( DRY )); then echo "  [dry-run] write $SSHD_CONF (PasswordAuthentication no)"
else
  printf '%s\n' "# Managed by ctrl-team-ssh" "PasswordAuthentication no" "KbdInteractiveAuthentication no" > "$SSHD_CONF"
fi

echo
echo "Done. Remaining manual steps:"
echo "  1. System Settings > General > Sharing > Remote Login: ON"
echo "  2. Clone the repo into the shared folder (as $OWNER):"
echo "       git clone git@github.com:nicolaslee2000/ctrl-team-ssh.git $SHARED_DIR/ctrl-team-ssh"
echo "  3. infra/host/tunnel.sh keygen && infra/aws/setup-jump-host.sh && infra/host/tunnel.sh install"
echo "Source checkout used for this run: $REPO_SRC"
