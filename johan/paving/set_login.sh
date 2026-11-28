#!/usr/bin/env bash
# Ask for the robot login and save it in the checkout's ignored config.
set -e
umask 077
project="$(cd "$(dirname "$0")" && pwd)"
shared_scripts="$(cd "$project/../.." && pwd)/scripts"
f="$project/.env"
if [[ -f "$shared_scripts/.env.example" ]]; then
    f="$shared_scripts/.env"
fi
f="${ROBOT_ENV_FILE:-$f}"
read -r -p "Robot username (default user: Default User): " u
read -r -s -p "Robot password (not shown while typing): " p; echo
[ -z "$u" ] && { echo "No username given, nothing changed."; exit 1; }
tmp=$(mktemp "$f.transfer.XXXXXXXX")
trap 'if [[ -e "$tmp" ]]; then unlink "$tmp"; fi' EXIT
if [[ "$(uname -s)" == Darwin ]]; then chmod -N "$tmp"; fi
chmod 600 "$tmp"
if [[ -f "$f" ]]; then
    awk '!/^(ROBOT_USER|ROBOT_PASSWORD)=/' "$f" > "$tmp"
else
    printf 'ROBOT_HOST=192.168.125.1\n' > "$tmp"
fi
printf 'ROBOT_USER="%s"\nROBOT_PASSWORD="%s"\n' "$u" "$p" >> "$tmp"
mv -- "$tmp" "$f"
echo "Saved. You can close this tab."
