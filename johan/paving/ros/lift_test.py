"""First lift test through ROS: vacuum on, lift the stone a little, hold, put it back, vacuum off.

Uses only the bridge's ROS interface (/gofa/status, /gofa/tool_pose, /gofa/goal_pose, /gofa/vacuum, /gofa/start),
so everything shows up in RViz. Arms the bridge for the test and disarms it again afterwards, also on failure.

    python3 -s ros/lift_test.py                    lift 30 mm, hold 3 s
    python3 -s ros/lift_test.py --lift 50 --hold 5 --speed 20
"""
import argparse
import copy
import json
import time

import rclpy
from geometry_msgs.msg import PoseStamped
from rcl_interfaces.msg import Parameter, ParameterType, ParameterValue
from rcl_interfaces.srv import SetParameters
from rclpy.node import Node
from std_msgs.msg import String
from std_srvs.srv import SetBool, Trigger


class LiftTest(Node):
    def __init__(self):
        super().__init__("lift_test")
        self.status, self.pose = {}, None
        self.create_subscription(String, "gofa/status", lambda m: self.status.update(json.loads(m.data)), 10)
        self.create_subscription(PoseStamped, "gofa/tool_pose", self.on_pose, 10)
        self.goal = self.create_publisher(PoseStamped, "gofa/goal_pose", 1)
        self.params = self.create_client(SetParameters, "gofa_bridge/set_parameters")
        self.vacuum_srv = self.create_client(SetBool, "gofa/vacuum")
        self.start_srv = self.create_client(Trigger, "gofa/start")

    def on_pose(self, msg):
        self.pose = msg

    def spin(self, seconds, until=lambda: False):
        t0 = time.time()
        while time.time() - t0 < seconds and not until():
            rclpy.spin_once(self, timeout_sec=0.1)

    def call(self, client, request, timeout=10.0):
        if not client.wait_for_service(timeout_sec=5.0):
            raise RuntimeError(f"service {client.srv_name} not available (is the bridge running?)")
        future = client.call_async(request)
        self.spin(timeout, future.done)
        if not future.done():
            raise RuntimeError(f"{client.srv_name}: no answer")
        return future.result()

    def arm(self, on: bool):
        p = Parameter(name="enable_motion", value=ParameterValue(type=ParameterType.PARAMETER_BOOL, bool_value=on))
        return self.call(self.params, SetParameters.Request(parameters=[p])).results[0].successful

    def vacuum(self, on: bool):
        r = self.call(self.vacuum_srv, SetBool.Request(data=on))
        if not r.success:
            raise RuntimeError(f"vacuum {'on' if on else 'off'} refused: {r.message}")
        print(f"vacuum {'ON ' if on else 'OFF'} ({r.message})")

    def move_z(self, start: PoseStamped, dz: float, label: str):
        g = copy.deepcopy(start)
        g.header.stamp = self.get_clock().now().to_msg()
        g.pose.position.z += dz
        self.status["last_result"] = ""
        t0 = time.time()
        self.goal.publish(g)
        self.spin(60, lambda: str(self.status.get("last_result", "")).startswith(("done", "failed", "rejected"))
                  and not self.status.get("busy"))
        self.spin(0.5)
        result = self.status.get("last_result", "")
        z = self.pose.pose.position.z * 1000
        print(f"{label:5s} z={z:.1f} mm ({time.time() - t0:.1f} s): {result}")
        if not str(result).startswith("done"):
            raise RuntimeError(f"move {label} did not finish: {result}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lift", type=float, default=30.0, help="mm")
    ap.add_argument("--hold", type=float, default=3.0, help="seconds")
    ap.add_argument("--speed", type=float, default=20.0, help="mm/s")
    ap.add_argument("--settle", type=float, default=1.5, help="seconds for the vacuum to build up")
    a = ap.parse_args()

    rclpy.init()
    n = LiftTest()
    n.spin(6, lambda: n.status and n.pose is not None)
    if not n.status or n.pose is None:
        raise SystemExit("no status from the bridge: is ros/start.sh running?")
    print("robot:", {k: n.status.get(k) for k in ("controller", "mode", "rapid_running", "ready_to_move")})

    vacuum_on = False
    try:
        n.arm(True)
        p = Parameter(name="speed_mm_s", value=ParameterValue(type=ParameterType.PARAMETER_DOUBLE, double_value=a.speed))
        n.call(n.params, SetParameters.Request(parameters=[p]))
        if not n.status.get("rapid_running"):
            r = n.call(n.start_srv, Trigger.Request())
            print("start:", r.message)
            n.spin(3, lambda: n.status.get("ready_to_move"))
        if not n.status.get("ready_to_move"):
            raise RuntimeError(f"robot not ready: {n.status}")
        start = copy.deepcopy(n.pose)
        p0 = start.pose.position
        print(f"start x={p0.x * 1000:.1f} y={p0.y * 1000:.1f} z={p0.z * 1000:.1f} mm")
        n.vacuum(True)
        vacuum_on = True
        time.sleep(a.settle)
        n.move_z(start, a.lift / 1000, "up")
        print(f"holding {a.hold:g} s - look: is the stone hanging on the cups?")
        time.sleep(a.hold)
        n.move_z(start, 0.0, "down")
    except Exception as e:
        print("STOPPED:", e)
    finally:
        try:
            if vacuum_on:
                n.vacuum(False)
        except Exception as e:
            print("vacuum off failed:", e)
        try:
            print("bridge back to dry run:", n.arm(False))
        except Exception as e:
            print("disarm failed:", e)
        n.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
