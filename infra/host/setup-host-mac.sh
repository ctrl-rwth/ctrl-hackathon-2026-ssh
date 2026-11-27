#!/usr/bin/env bash
# Prepare the HOST Mac (shared laptop) for the team.
#
#   sudo infra/host/setup-host-mac.sh --dry-run   # show what would happen
#   sudo infra/host/setup-host-mac.sh             # apply
#
# For every '<name> <public key>' line in TEAM_KEYS (infra/team.env) it:
#   - creates a macOS user <name> (random password, login is by SSH key only)
#   - installs the key, adds the user to the team group (+ SSH access group if one exists)
#   - sets up their shell: Homebrew PATH, team Python ($PYTHON_FORMULA), umask 002, git safe.directory
#   - sets a placeholder git name/email (<name>, <name>@ctrlteam.local) if they have none
# And once:
#   - creates the team group and the shared folder (group-writable, inherited ACL)
#   - creates a GitHub deploy key everyone on the team can use, and makes the shared
#     checkout push/pull with it (so teammates need no GitHub access of their own)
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
# team Python: python3/pip/uv default to $PYTHON_FORMULA, not Homebrew's newest
[ -d /opt/homebrew/opt/$PYTHON_FORMULA/libexec/bin ] && export PATH=\"/opt/homebrew/opt/$PYTHON_FORMULA/libexec/bin:\$PATH\"
umask 002
# <<< ctrlteam <<<"
  # Replace the managed block every run, so changes here reach existing users too.
  if (( DRY )); then echo "  [dry-run] (re)write ctrlteam block in $home/.zprofile"
  else
    touch "$home/.zprofile"
    sed -i '' '/^# >>> ctrlteam >>>$/,/^# <<< ctrlteam <<<$/d' "$home/.zprofile"
    printf '%s\n' "$block" >> "$home/.zprofile"; chown "$u" "$home/.zprofile"
  fi
  # Run git from the user's home: the new user can't read the owner's cwd (e.g. ~/Desktop),
  # and git aborts when it can't read the current directory.
  if ! (cd "$home" && sudo -u "$u" -H git config --global --get-all safe.directory 2>/dev/null) | grep -qx "$SHARED_DIR/\*"; then
    (cd "$home" && run sudo -u "$u" -H git config --global --add safe.directory "$SHARED_DIR/*")
  fi
}

set_git_identity() {  # $1 = user; only if they have no git email yet
  local u="$1"
  if ! (cd "/Users/$u" && sudo -u "$u" -H git config --global --get user.email) >/dev/null 2>&1; then
    (cd "/Users/$u" && sudo -u "$u" -H git config --global user.name "$u" \
      && sudo -u "$u" -H git config --global user.email "$u@ctrlteam.local")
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
  (( DRY )) || { setup_shell "$u"; set_git_identity "$u"; }
  (( DRY )) && echo "  [dry-run] shell setup for $u (zprofile block, git safe.directory, git name/email if unset)"
done
say "Owner shell: $OWNER"
(( DRY )) || setup_shell "$OWNER"

# --- GitHub deploy key ---------------------------------------------------------
# Outside the shared folder so its inherited group-write ACL doesn't apply. Owned by root and
# group-readable: ssh accepts that for every team user (it only refuses group-readable keys
# that the user owns themself).
DEPLOY_DIR="/etc/ctrlteam"; DEPLOY_KEY="$DEPLOY_DIR/github-deploy-key"
CHECKOUT="$SHARED_DIR/ctrl-team-ssh"
say "GitHub deploy key: $DEPLOY_KEY"
run install -d -m 755 "$DEPLOY_DIR"
[[ -f "$DEPLOY_KEY" ]] || run ssh-keygen -q -t ed25519 -N "" -C "ctrlteam-host-deploy" -f "$DEPLOY_KEY"
run chown root:"$TEAM_GROUP" "$DEPLOY_KEY" "$DEPLOY_KEY.pub"
run chmod 640 "$DEPLOY_KEY"
run chmod 644 "$DEPLOY_KEY.pub"
if [[ -d "$CHECKOUT/.git" ]]; then
  run sudo -u "$OWNER" git -C "$CHECKOUT" config core.sshCommand \
    "ssh -i $DEPLOY_KEY -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"
fi

# --- sshd: keys only ---------------------------------------------------------
say "SSH: disable password login"
SSHD_CONF="/etc/ssh/sshd_config.d/100-ctrlteam.conf"
if (( DRY )); then echo "  [dry-run] write $SSHD_CONF (PasswordAuthentication no)"
else
  printf '%s\n' "# Managed by ctrl-team-ssh" "PasswordAuthentication no" "KbdInteractiveAuthentication no" > "$SSHD_CONF"
fi

echo
echo "Done. Remaining manual steps (see infra/README.md):"
echo "  1. System Settings > General > Sharing > Remote Login: ON"
echo "  2. Register the deploy key on GitHub (once, write access):"
echo "       gh repo deploy-key add $DEPLOY_KEY.pub --allow-write --title 'ctrlteam host'"
[[ -d "$CHECKOUT/.git" ]] || {
echo "  3. Clone the shared checkout (as $OWNER), then re-run this script:"
echo "       git clone git@github.com:nicolaslee2000/ctrl-team-ssh.git $CHECKOUT"; }
echo "  Tunnel: infra/host/tunnel.sh keygen && infra/aws/setup-jump-host.sh && infra/host/tunnel.sh install"
echo "Source checkout used for this run: $REPO_SRC"
