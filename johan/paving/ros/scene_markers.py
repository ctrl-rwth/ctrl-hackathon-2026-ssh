"""Digital-twin scene for RViz: ground, stack pallet, every block (from the simulator state or a scene file),
the block on the gripper, the laying plan (optional) and pick/place targets.

    python3 -s ros/scene_markers.py                            blocks from ~/.paving_sim.json (simulator)
    python3 -s ros/scene_markers.py --ros-args -p plan:=true   also draw Vlad's laying plan (needs calibration/bed_in_base.json)

Publishes /paving/scene (visualization_msgs/MarkerArray) in frame base_link at 2 Hz.
Targets: put a JSON list [{"name": "...", "x": mm, "y": mm, "z": mm}] into data/sim/targets.json.
"""
import json
import math
import os
import sys
from pathlib import Path

import rclpy
from geometry_msgs.msg import Point
from rclpy.node import Node
from visualization_msgs.msg import Marker, MarkerArray

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from paving.robot.sim import BLOCK, GROUND_Z, STATE  # noqa: E402

PLAN = Path(os.environ.get("PAVING_PLAN", str(ROOT.parent / "ctrl-team-ssh" / "vlad" / "paving_plan.json")))
BED = ROOT / "calibration" / "bed_in_base.json"
TARGETS = ROOT / "data" / "sim" / "targets.json"


def _q_yaw(deg):
    a = math.radians(deg) / 2
    return 0.0, 0.0, math.sin(a), math.cos(a)


class Scene(Node):
    def __init__(self):
        super().__init__("paving_scene")
        self.plan = self.declare_parameter("plan", False).value
        self.pub = self.create_publisher(MarkerArray, "paving/scene", 1)
        self.create_timer(0.5, self.tick)

    def box(self, mid, ns, x, y, z, sx, sy, sz, yaw, rgba):
        m = Marker()
        m.header.frame_id, m.header.stamp = "base_link", self.get_clock().now().to_msg()
        m.ns, m.id, m.type, m.action = ns, mid, Marker.CUBE, Marker.ADD
        m.pose.position.x, m.pose.position.y, m.pose.position.z = x / 1000, y / 1000, z / 1000
        qx, qy, qz, qw = _q_yaw(yaw)
        m.pose.orientation.x, m.pose.orientation.y, m.pose.orientation.z, m.pose.orientation.w = qx, qy, qz, qw
        m.scale.x, m.scale.y, m.scale.z = sx / 1000, sy / 1000, sz / 1000
        m.color.r, m.color.g, m.color.b, m.color.a = rgba
        return m

    def tick(self):
        arr = MarkerArray()
        # ground (sand level) around the robot
        arr.markers.append(self.box(0, "ground", 0, -600, GROUND_Z - 5, 3000, 2600, 10, 0, (0.35, 0.33, 0.30, 0.6)))
        try:
            s = json.loads(STATE.read_text())
        except Exception:
            s = {"blocks": []}
        for k, b in enumerate(s.get("blocks", [])):
            col = (0.95, 0.55, 0.1, 1.0) if b.get("held") else (0.78, 0.78, 0.74, 1.0)
            arr.markers.append(self.box(k, "blocks", b["x"], b["y"], b["top"] - BLOCK[2] / 2, BLOCK[0], BLOCK[1], BLOCK[2],
                                        b.get("yaw", 0.0), col))
        stack = [b for b in s.get("blocks", []) if str(b.get("id", "")).startswith("stack")]
        if stack:
            top = min(b["top"] for b in stack)
            pallet_top = top - BLOCK[2] - BLOCK[2]          # one full layer under the top layer on 28 Nov
            arr.markers.append(self.box(0, "pallet", stack[0]["x"], sum(b["y"] for b in stack) / len(stack),
                                        (pallet_top + GROUND_Z) / 2, 800, 1200, max(10.0, pallet_top - GROUND_Z), 0,
                                        (0.45, 0.32, 0.18, 0.8)))
        if self.plan and BED.exists() and PLAN.exists():
            bed = json.loads(BED.read_text())
            c, sn = math.cos(math.radians(bed["yaw_deg"])), math.sin(math.radians(bed["yaw_deg"]))
            for k, st in enumerate(json.loads(PLAN.read_text())["stones"]):
                if st.get("ellipse_status") == "skip":
                    continue
                x = bed["x0"] + c * st["x_mm"] - sn * st["y_mm"]
                y = bed["y0"] + sn * st["x_mm"] + c * st["y_mm"]
                col = (0.3, 0.6, 0.9, 0.35) if st["zone"] == "herringbone" else (0.6, 0.4, 0.9, 0.35)
                arr.markers.append(self.box(k, "plan", x, y, GROUND_Z + st["height_mm"] / 2, st["length_mm"],
                                            st["width_mm"], st["height_mm"], st["angle_deg"] + bed["yaw_deg"], col))
        if TARGETS.exists():
            try:
                for k, t in enumerate(json.loads(TARGETS.read_text())):
                    m = Marker()
                    m.header.frame_id, m.header.stamp = "base_link", self.get_clock().now().to_msg()
                    m.ns, m.id, m.type, m.action = "targets", k, Marker.SPHERE, Marker.ADD
                    m.pose.position.x, m.pose.position.y, m.pose.position.z = t["x"] / 1000, t["y"] / 1000, t["z"] / 1000
                    m.pose.orientation.w = 1.0
                    m.scale.x = m.scale.y = m.scale.z = 0.03
                    m.color.r, m.color.g, m.color.b, m.color.a = 0.1, 0.9, 0.2, 1.0
                    arr.markers.append(m)
                    lab = Marker()
                    lab.header = m.header
                    lab.ns, lab.id, lab.type, lab.action = "target_names", k, Marker.TEXT_VIEW_FACING, Marker.ADD
                    lab.pose.position.x, lab.pose.position.y, lab.pose.position.z = t["x"] / 1000, t["y"] / 1000, t["z"] / 1000 + 0.05
                    lab.pose.orientation.w = 1.0
                    lab.scale.z = 0.04
                    lab.color.r = lab.color.g = lab.color.b = lab.color.a = 1.0
                    lab.text = t.get("name", f"t{k}")
                    arr.markers.append(lab)
            except Exception as e:
                self.get_logger().warn(f"targets.json: {e}", throttle_duration_sec=10)
        self.pub.publish(arr)


def main():
    rclpy.init()
    n = Scene()
    try:
        rclpy.spin(n)
    except KeyboardInterrupt:
        pass
    n.destroy_node()
    rclpy.try_shutdown()


if __name__ == "__main__":
    main()
