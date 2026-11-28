"""Starts the GoFa bridge, the robot model (tf) and optionally RViz.

    ros2 launch ros/gofa.launch.py                       real robot, dry run (no motion)
    ros2 launch ros/gofa.launch.py fake:=true rviz:=true
    ros2 launch ros/gofa.launch.py sim:=true rviz:=true          digital twin: simulated GoFa + scene (no robot needed)
    ros2 launch ros/gofa.launch.py enable_motion:=true speed_mm_s:=30.0
    ros2 launch ros/gofa.launch.py egm:=true rviz:=true        EGM streaming instead of RWS (see docs/2026-11-28-egm-setup.md)
"""
from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.conditions import IfCondition, UnlessCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

ROS_DIR = Path(__file__).resolve().parent
DESCRIPTION = ROS_DIR / "description"


def robot_description() -> str:
    """The URDF with its package:// mesh paths pointed at this folder, so no built ROS package is needed."""
    urdf = (DESCRIPTION / "urdf" / "abb_crb15000_10_152.urdf").read_text()
    return urdf.replace("package://abb_crb15000_support/meshes", f"file://{DESCRIPTION}/meshes")


def generate_launch_description():
    args = [DeclareLaunchArgument("fake", default_value="false"),
            DeclareLaunchArgument("sim", default_value="false"),
            DeclareLaunchArgument("plan", default_value="false"),
            DeclareLaunchArgument("enable_motion", default_value="false"),
            DeclareLaunchArgument("speed_mm_s", default_value="30.0"),
            DeclareLaunchArgument("rviz", default_value="false"),
            DeclareLaunchArgument("egm", default_value="false"),
            DeclareLaunchArgument("max_speed_deg_s", default_value="10.0")]
    bridge = ExecuteProcess(
        cmd=["python3", "-s", str(ROS_DIR / "gofa_bridge.py"), "--ros-args",
             "-p", ["fake:=", LaunchConfiguration("fake")],
             "-p", ["sim:=", LaunchConfiguration("sim")],
             "-p", ["enable_motion:=", LaunchConfiguration("enable_motion")],
             "-p", ["speed_mm_s:=", LaunchConfiguration("speed_mm_s")]],
        condition=UnlessCondition(LaunchConfiguration("egm")), output="screen")
    egm_bridge = ExecuteProcess(
        cmd=["python3", "-s", str(ROS_DIR / "gofa_egm_bridge.py"), "--ros-args",
             "-p", ["enable_motion:=", LaunchConfiguration("enable_motion")],
             "-p", ["max_speed_deg_s:=", LaunchConfiguration("max_speed_deg_s")]],
        condition=IfCondition(LaunchConfiguration("egm")), output="screen")
    model = Node(package="robot_state_publisher", executable="robot_state_publisher",
                 parameters=[{"robot_description": robot_description()}], output="screen")
    rviz = Node(package="rviz2", executable="rviz2", arguments=["-d", str(ROS_DIR / "gofa.rviz")],
                condition=IfCondition(LaunchConfiguration("rviz")), output="log")
    scene = ExecuteProcess(
        cmd=["python3", "-s", str(ROS_DIR / "scene_markers.py"), "--ros-args", "-p", ["plan:=", LaunchConfiguration("plan")]],
        output="log")
    return LaunchDescription(args + [bridge, egm_bridge, model, rviz, scene])
