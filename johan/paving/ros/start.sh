#!/usr/bin/env bash
# Starts the GoFa ROS 2 bridge (+ robot model, + RViz) with the environment WSL needs.
#   ros/start.sh                      real robot, dry run, with RViz
#   ros/start.sh fake:=true           fake robot
#   ros/start.sh enable_motion:=true speed_mm_s:=30.0
cd "$(dirname "$0")/.."
source /opt/ros/humble/setup.bash
unset ROS_LOCALHOST_ONLY                      # the interactive shell sets it; nodes then fail to start
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-77}"
# RViz window on the laptop screen through WSLg; software rendering avoids the black-window bug
export DISPLAY="${DISPLAY:-:0}" WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}" XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/mnt/wslg/runtime-dir}"
export LIBGL_ALWAYS_SOFTWARE=1
exec ros2 launch ros/gofa.launch.py rviz:=true "$@"
