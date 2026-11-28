#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 4 ]]; then
    printf 'Usage: %s <ssh-host> <absolute-wsl-project-dir> <virtual-controller-port> <status|demo>\n' "$0" >&2
    exit 2
fi

destination=$1
project=$2
port=$3
action=$4

if [[ "$project" != /* ]]; then
    printf 'Use the absolute WSL path to the paving project.\n' >&2
    exit 2
fi
if [[ ! "$port" =~ ^[1-9][0-9]{0,4}$ ]] || (( port > 65535 )); then
    printf 'Use the Virtual Controller port (1–65535).\n' >&2
    exit 2
fi
case "$action" in
    status|demo) ;;
    *) printf 'Choose status or demo.\n' >&2; exit 2 ;;
esac

{
    printf 'project=%q\nport=%q\naction=%q\n' "$project" "$port" "$action"
    cat <<'REMOTE'
set -euo pipefail
cd -- "$project"

export ROBOT_HOST="127.0.0.1:$port"
export ROBOT_SOURCE_IP=
export ROBOT_SIM=0
export NO_PROXY=127.0.0.1,localhost
export no_proxy=$NO_PROXY

if [[ -f scripts/paving.py && -d src/paving ]]; then
    case "$action" in
        status) exec python3 -s scripts/paving.py status ;;
        demo) exec python3 -s scripts/paving.py sim-demo --real ;;
    esac
fi
case "$action" in
    status) exec python3 -s scripts/status.py ;;
    demo) exec python3 -s scripts/sim_demo.py --real ;;
esac
REMOTE
} | ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=5 -- "$destination" wsl -e bash -s
