#!/usr/bin/env bash
# Asks for the robot login and stores it in .env next to this script, where paving/config.py reads it
# (only readable by you). Nothing is printed.
f="$(cd "$(dirname "$0")" && pwd)/.env"
touch "$f"
read -r -p "Robot username (default user: Default User): " u
read -r -s -p "Robot password (not shown while typing): " p; echo
[ -z "$u" ] && { echo "No username given, nothing changed."; exit 1; }
tmp=$(mktemp)
grep -v -E '^(ROBOT_USER|ROBOT_PASSWORD)=' "$f" > "$tmp"
printf 'ROBOT_USER="%s"\nROBOT_PASSWORD="%s"\n' "$u" "$p" >> "$tmp"
cat "$tmp" > "$f"; rm -f "$tmp"; chmod 600 "$f"
echo "Saved. You can close this tab."
