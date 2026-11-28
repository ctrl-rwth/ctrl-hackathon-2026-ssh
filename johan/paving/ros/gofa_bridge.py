"""ROS 2 bridge for the ABB GoFa: the arm as a ROS citizen, on top of the RWS client that already works.

Publishes   /joint_states        sensor_msgs/JointState      joint_1..joint_6 in rad (for robot_state_publisher / tf)
            /gofa/tool_pose      geometry_msgs/PoseStamped   tool0 in frame "base", metres
            /gofa/status         std_msgs/String             JSON: controller state, mode, ready, busy, last result
Subscribes  /gofa/goal_pose      geometry_msgs/PoseStamped   straight-line move of tool0 to this pose (frame "base")
Services    /gofa/vacuum         std_srvs/SetBool            vacuum on / off
            /gofa/stop           std_srvs/Trigger            stop the RAPID program (halts motion)
            /gofa/start          std_srvs/Trigger            reset the program pointer to PavingMain and start
                                                             (after hand-jogging; avoids the "regain" swing)

Motion stays in the RAPID program PavingServer (workspace box, speed cap). With enable_motion:=false
(the default) goals and vacuum requests are only logged: a dry run.

    python3 -s ros/gofa_bridge.py --ros-args -p fake:=true
    python3 -s ros/gofa_bridge.py --ros-args -p enable_motion:=true -p speed_mm_s:=30.0
    ros2 param set /gofa_bridge enable_motion true      (arm or disarm a running bridge)
"""
import json
import math
import sys
import threading
from pathlib import Path

import rclpy
from geometry_msgs.msg import PoseStamped
from rcl_interfaces.msg import SetParametersResult
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import String
from std_srvs.srv import SetBool, Trigger

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from paving.robot import Pose, connect  # noqa: E402

JOINT_NAMES = [f"joint_{i}" for i in range(1, 7)]
BASE_FRAMES = ("base", "base_link")  # identical in the robot model


class GofaBridge(Node):
    def __init__(self):
        super().__init__("gofa_bridge")
        self.fake = self.declare_parameter("fake", False).value
        self.sim = self.declare_parameter("sim", False).value          # simulated GoFa with kinematics (paving.robot.sim)
        self.enable_motion = self.declare_parameter("enable_motion", False).value
        self.speed = min(100.0, self.declare_parameter("speed_mm_s", 30.0).value)
        rate = self.declare_parameter("rate_hz", 10.0).value

        # two connections: the state timer keeps polling while a move blocks on the other one
        self.reader = connect(fake=self.fake, sim=self.sim or None)
        self.commander = connect(fake=self.fake, sim=self.sim or None)
        self.busy = threading.Lock()
        self.last_result = "none"
        self.conf = (0, 0, 0, 0)

        self.pub_joints = self.create_publisher(JointState, "joint_states", 10)
        self.pub_pose = self.create_publisher(PoseStamped, "gofa/tool_pose", 10)
        self.pub_status = self.create_publisher(String, "gofa/status", 10)

        poll, cmd = MutuallyExclusiveCallbackGroup(), MutuallyExclusiveCallbackGroup()
        self.create_timer(1.0 / rate, self.publish_state, callback_group=poll)
        self.create_timer(1.0, self.publish_status, callback_group=poll)
        self.create_subscription(PoseStamped, "gofa/goal_pose", self.on_goal, 1, callback_group=cmd)
        self.create_service(SetBool, "gofa/vacuum", self.on_vacuum, callback_group=cmd)
        self.create_service(Trigger, "gofa/stop", self.on_stop, callback_group=cmd)
        self.create_service(Trigger, "gofa/start", self.on_start, callback_group=cmd)

        self.add_on_set_parameters_callback(self.on_params)  # motion and speed can be changed while running

        mode = "FAKE robot" if self.fake else ("SIMULATED GoFa" if self.sim else "real GoFa")
        self.get_logger().info(f"{mode}, motion {'ENABLED' if self.enable_motion else 'disabled (dry run)'}, "
                               f"speed {self.speed:g} mm/s")

    def on_params(self, params):
        """`ros2 param set /gofa_bridge enable_motion true` arms the bridge; `speed_mm_s` is capped at 100."""
        for p in params:
            if p.name == "enable_motion":
                self.enable_motion = bool(p.value)
                self.get_logger().warn(f"motion {'ENABLED' if self.enable_motion else 'disabled (dry run)'}")
            elif p.name == "speed_mm_s":
                if not 1.0 <= float(p.value) <= 100.0:
                    return SetParametersResult(successful=False, reason="speed_mm_s must be 1..100")
                self.speed = float(p.value)
                self.get_logger().info(f"speed {self.speed:g} mm/s")
        return SetParametersResult(successful=True)

    # ---- state out
    def publish_state(self):
        try:
            joints, pose = self.reader.joints(), self.reader.pose()
        except Exception as e:  # network hiccup: keep the node alive
            self.get_logger().warn(f"state read failed: {e}", throttle_duration_sec=5.0)
            return
        now = self.get_clock().now().to_msg()
        js = JointState()
        js.header.stamp, js.name, js.position = now, JOINT_NAMES, [math.radians(a) for a in joints]
        self.pub_joints.publish(js)

        self.conf = pose.conf
        ps = PoseStamped()
        ps.header.stamp, ps.header.frame_id = now, "base"
        ps.pose.position.x, ps.pose.position.y, ps.pose.position.z = pose.x / 1000, pose.y / 1000, pose.z / 1000
        w, x, y, z = pose.q  # ABB order is w, x, y, z
        ps.pose.orientation.w, ps.pose.orientation.x, ps.pose.orientation.y, ps.pose.orientation.z = w, x, y, z
        self.pub_pose.publish(ps)

    def publish_status(self):
        try:
            st = self.reader.state()
        except Exception as e:
            self.get_logger().warn(f"status read failed: {e}", throttle_duration_sec=5.0)
            return
        self.pub_status.publish(String(data=json.dumps({
            "controller": st.ctrl_state, "mode": st.op_mode, "rapid_running": st.rapid_running,
            "ready_to_move": st.ready_to_move, "busy": self.busy.locked(),
            "motion_enabled": self.enable_motion, "fake": self.fake, "last_result": self.last_result})))

    # ---- commands in
    def on_goal(self, msg: PoseStamped):
        if msg.header.frame_id not in BASE_FRAMES:
            self.last_result = f"rejected: goal must be in frame 'base', got '{msg.header.frame_id}'"
            self.get_logger().error(self.last_result)
            return
        p, o = msg.pose.position, msg.pose.orientation
        norm = math.sqrt(o.w ** 2 + o.x ** 2 + o.y ** 2 + o.z ** 2)
        if abs(norm - 1.0) > 0.01:
            self.last_result = "rejected: orientation is not a unit quaternion"
            self.get_logger().error(self.last_result)
            return
        target = Pose(p.x * 1000, p.y * 1000, p.z * 1000, (o.w / norm, o.x / norm, o.y / norm, o.z / norm), self.conf)
        text = f"MoveL to x={target.x:.1f} y={target.y:.1f} z={target.z:.1f} mm at {self.speed:g} mm/s"
        if not self.enable_motion:
            self.last_result = f"dry run: would {text}"
            self.get_logger().info(self.last_result)
            return
        if not self.busy.acquire(blocking=False):
            self.get_logger().warn("busy, goal ignored")
            return
        try:
            self.get_logger().info(text)
            self.commander.move(target, speed=self.speed, linear=True)
            self.last_result = f"done: {text}"
        except Exception as e:
            self.last_result = f"failed: {e}"
            self.get_logger().error(self.last_result)
        finally:
            self.busy.release()

    def on_vacuum(self, req, res):
        if not self.enable_motion:
            res.success, res.message = False, f"dry run: would switch vacuum {'on' if req.data else 'off'}"
        else:
            try:
                self.commander.vacuum(req.data)
                res.success, res.message = True, f"vacuum {'on' if req.data else 'off'}"
            except Exception as e:
                res.success, res.message = False, str(e)
        self.last_result = res.message
        self.get_logger().info(res.message)
        return res

    def on_stop(self, _req, res):
        try:
            if hasattr(self.reader, "stop_program"):
                self.reader.stop_program()  # on the reader connection: must work while a move blocks the other
            res.success, res.message = True, "RAPID program stopped"
        except Exception as e:
            res.success, res.message = False, str(e)
        self.last_result = res.message
        self.get_logger().warn(res.message)
        return res

    def on_start(self, _req, res):
        """Starts PavingMain from its first line. Refused while the program runs or in manual mode."""
        if self.fake or self.sim:
            res.success, res.message = True, "simulated robot: nothing to start"
            return res
        try:
            st = self.commander.state()
            if st.rapid_running:
                res.success, res.message = True, "program already running"
            elif st.op_mode != "AUTO" or st.ctrl_state != "motoron":
                res.success, res.message = False, f"not started: robot is {st.ctrl_state}, mode {st.op_mode} (needs AUTO, motors on)"
            elif not self.enable_motion:
                res.success, res.message = False, "dry run: would reset the program pointer and start PavingMain"
            else:
                self.commander.pp_to_routine("PavingMain", "PavingServer")
                self.commander.start_program()
                res.success, res.message = True, "program pointer reset, PavingMain started"
        except Exception as e:
            res.success, res.message = False, str(e)
        self.last_result = res.message
        self.get_logger().info(res.message)
        return res


def main():
    rclpy.init()
    node = GofaBridge()
    executor = MultiThreadedExecutor(num_threads=3)
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        for r in (node.reader, node.commander):
            r.close()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
