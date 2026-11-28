#!/usr/bin/env bash
# Starts the RealSense point cloud and an RViz window showing the 3D scene (fixed frame: floor).
#   ros/start_scene.sh            cloud + RViz
#   ros/start_scene.sh --no-rviz  cloud only
# The camera must be attached to WSL first (Windows: usbipd attach --wsl --busid <id>).
cd "$(dirname "$0")/.."
source /opt/ros/humble/setup.bash
unset ROS_LOCALHOST_ONLY
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-77}"
export DISPLAY="${DISPLAY:-:0}" WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}" XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/mnt/wslg/runtime-dir}"
export LIBGL_ALWAYS_SOFTWARE=1
if [ "$1" != "--no-rviz" ]; then
  rviz2 -d ros/scene.rviz > /tmp/scene_rviz.log 2>&1 &
fi
exec .venv/bin/python ros/realsense_cloud.py
