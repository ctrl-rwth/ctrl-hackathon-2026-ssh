"""ROS 2 bridge for the ABB GoFa over EGM: real-time joint streaming (250 Hz from the controller).

Publishes   /joint_states        sensor_msgs/JointState   joint_1..joint_6 in rad, at publish_hz
            /gofa/egm_status     std_msgs/String          JSON: connected, rate, EGM/motor state, reference, target
Subscribes  /gofa/joint_goal     sensor_msgs/JointState   6 joint angles in rad: ramp there at max_speed_deg_s
Services    /gofa/egm_hold       std_srvs/Trigger         drop the goal, stand still

Needs rapid/PavingEgm.mod running on the robot (see docs/2026-11-28-egm-setup.md). With
enable_motion:=false (default) goals are refused and the robot is held still: a dry run.
Do not run together with gofa_bridge.py: both publish /joint_states.

    python3 -s ros/gofa_egm_bridge.py --ros-args -p enable_motion:=true -p max_speed_deg_s:=5.0
"""
import json
import math
import sys
from pathlib import Path

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import String
from std_srvs.srv import Trigger

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from paving.robot.egm import EgmStreamer  # noqa: E402
from paving.robot.kinematics import GofaKinematics, box_check  # noqa: E402

JOINT_NAMES = [f"joint_{i}" for i in range(1, 7)]


class GofaEgmBridge(Node):
    def __init__(self):
        super().__init__("gofa_egm_bridge")
        port = self.declare_parameter("port", 6510).value
        enable = self.declare_parameter("enable_motion", False).value
        speed = self.declare_parameter("max_speed_deg_s", 10.0).value
        hz = self.declare_parameter("publish_hz", 50.0).value
        # tool workspace box in mm, base frame: the paving side by default (same as PavingServer.mod)
        box = {a: (self.declare_parameter(f"box_{a}_min", lo).value, self.declare_parameter(f"box_{a}_max", hi).value)
               for a, lo, hi in (("x", -1500.0, -300.0), ("y", -800.0, 800.0), ("z", 50.0, 900.0))}

        kin = GofaKinematics()
        self.egm = EgmStreamer(port=port, max_speed_deg_s=speed, enable_motion=enable,
                               joint_limits_deg=kin.limits_deg, target_check=box_check(kin, box)).start()
        self.pub_joints = self.create_publisher(JointState, "joint_states", 10)
        self.pub_status = self.create_publisher(String, "gofa/egm_status", 10)
        self.create_timer(1.0 / hz, self.publish_joints)
        self.create_timer(0.5, self.publish_status)
        self.create_subscription(JointState, "gofa/joint_goal", self.on_goal, 1)
        self.create_service(Trigger, "gofa/egm_hold", self.on_hold)
        self.get_logger().info(f"EGM on UDP port {port}, motion {'ENABLED' if enable else 'disabled (dry run)'}, "
                               f"max {speed:g} deg/s, tool box {box}")

    def publish_joints(self):
        snap = self.egm.snapshot()
        if not snap["connected"] or len(snap["joints"]) < 6:
            return
        js = JointState()
        js.header.stamp = self.get_clock().now().to_msg()
        js.name, js.position = JOINT_NAMES, [math.radians(a) for a in snap["joints"][:6]]
        self.pub_joints.publish(js)

    def publish_status(self):
        self.pub_status.publish(String(data=json.dumps(self.egm.snapshot())))

    def on_goal(self, msg: JointState):
        if msg.name and list(msg.name) != JOINT_NAMES:
            self.get_logger().error(f"goal refused: joint names must be {JOINT_NAMES}")
            return
        target = [math.degrees(a) for a in msg.position]
        err = self.egm.set_target(target)
        if err:
            self.get_logger().error(f"goal refused: {err}")
        else:
            self.get_logger().info("goal accepted: " + ", ".join(f"{a:.1f}" for a in target) + " deg")

    def on_hold(self, _req, res):
        self.egm.hold()
        res.success, res.message = True, "holding"
        self.get_logger().warn("hold requested")
        return res


def main():
    rclpy.init()
    node = GofaEgmBridge()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.egm.close()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
