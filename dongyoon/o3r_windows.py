"""Capture from a locally wired ifm camera and share selected files over SSH."""

import argparse
from datetime import datetime, timezone
from ipaddress import IPv4Address
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4


REPO = Path(__file__).resolve().parents[1]
CAPTURE_SCRIPT = REPO / "johan/paving/scripts/o3r_grab.py"
LOCAL_OUTPUT = REPO / "data/o3r-windows"
SHARED_OUTPUT = "/Users/Shared/ctrlteam/ctrl-team-ssh/data/o3r-windows"
CAMERA_FILES = {".jpg", ".jpeg", ".png", ".npy", ".npz", ".mp4", ".mov", ".avi", ".mkv", ".webm"}
SSH_OPTIONS = ["-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=2"]


def session_name():
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{uuid4().hex[:12]}"


def ssh_host(value):
    if not re.fullmatch(r"(?:[\w.-]+@)?[A-Za-z0-9][A-Za-z0-9_.-]*", value, re.ASCII):
        raise argparse.ArgumentTypeError("use an SSH alias or user@host")
    return value


def capture(camera_ip):
    directory = LOCAL_OUTPUT / session_name()
    print(f"Local capture: {directory}", flush=True)
    subprocess.run(
        [sys.executable, str(CAPTURE_SCRIPT), "--ip", str(camera_ip), "--out", str(directory)], check=True
    )
    rgb_heads = {p.name.split("_")[1] for p in directory.glob("port*_O3R*_rgb.jpg") if p.stat().st_size}
    depth_heads = {p.name.split("_")[1] for p in directory.glob("port*_O3R*_distance.npy") if p.stat().st_size}
    paired_heads = rgb_heads & depth_heads
    if not paired_heads:
        raise ValueError(f"No camera head produced both RGB and depth. Check {directory} for partial results.")
    print(f"RGB and depth received: {', '.join(sorted(paired_heads))}", flush=True)
    return directory


def upload(source, host):
    directory = source if source.is_dir() else source.parent
    candidates = sorted(source.iterdir()) if source.is_dir() else [source]
    files = [
        f"./{file.name}" for file in candidates
        if not file.name.startswith(".") and file.suffix.lower() in CAMERA_FILES
        and not file.is_symlink() and file.is_file() and file.stat().st_size
    ]
    if not files:
        raise ValueError(f"No camera images, depth arrays or videos to share in {source}")

    name = session_name()
    staging = f"{SHARED_OUTPUT}/.{name}.partial"
    destination = f"{SHARED_OUTPUT}/{name}"
    ssh = ["ssh", *SSH_OPTIONS, host]
    subprocess.run([*ssh, f"umask 002 && mkdir -p {SHARED_OUTPUT} && mkdir {staging}"], check=True)
    try:
        subprocess.run(["scp", *SSH_OPTIONS, *files, f"{host}:{staging}/"], cwd=directory, check=True)
        subprocess.run([*ssh, f"test ! -e {destination} && mv {staging} {destination}"], check=True)
    except (OSError, subprocess.CalledProcessError, KeyboardInterrupt):
        print(f"Upload interrupted. Local files are available at {source}.", file=sys.stderr)
        print(f"An incomplete transfer may be present at {host}:{staging}", file=sys.stderr)
        raise
    print(f"Shared with team: {host}:{destination}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    shot = commands.add_parser("capture", help="Save a fresh RGB and depth capture on this laptop.")
    shot.add_argument("--camera-ip", type=IPv4Address, default="192.168.0.69")
    shot.add_argument("--send-to", type=ssh_host, help="Publish the capture to the shared Mac over SSH.")
    share = commands.add_parser("upload", help="Share a selected file or the camera files in one folder.")
    share.add_argument("source", type=Path)
    share.add_argument("--to", required=True, type=ssh_host, help="SSH alias or user@host for the shared Mac.")
    args = parser.parse_args()

    try:
        if args.command == "capture":
            path = capture(args.camera_ip)
            if args.send_to:
                upload(path, args.send_to)
        else:
            upload(args.source, args.to)
    except subprocess.CalledProcessError as error:
        parser.exit(1, f"{Path(error.cmd[0]).name} exited with status {error.returncode}.\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
