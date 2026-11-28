"""Publishes the RealSense D435i as a coloured 3D point cloud, levelled to the floor.

Publishes   /camera/points       sensor_msgs/PointCloud2   xyz + rgb in frame "camera" (optical: x right, y down, z forward)
            /tf_static           floor -> camera           from a plane fit on the floor seen in the first frames

The "floor" frame has z up and its origin on the floor directly below the camera; x points where the camera looks.
The link to the robot (base_link) is NOT known here: that needs a calibration.

Run with the project's .venv python after sourcing ROS (pyrealsense2 lives in the .venv):
    source /opt/ros/humble/setup.bash && .venv/bin/python ros/realsense_cloud.py

Through usbip in WSL only low stream settings arrive reliably: 424x240 at 6 fps.
"""
import math

import numpy as np
import pyrealsense2 as rs
import rclpy
from geometry_msgs.msg import TransformStamped
from rclpy.node import Node
from sensor_msgs.msg import PointCloud2, PointField
from tf2_ros import StaticTransformBroadcaster

W, H, FPS = 424, 240, 6
POINT = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("rgb", "<u4")])
FIELDS = [PointField(name=n, offset=o, datatype=PointField.FLOAT32, count=1)
          for n, o in (("x", 0), ("y", 4), ("z", 8), ("rgb", 12))]


def fit_floor(points: np.ndarray, iterations: int = 300, tol: float = 0.02):
    """RANSAC plane through the floor. Returns (unit normal pointing up towards the camera, camera height in m)."""
    rng = np.random.default_rng(0)
    best, best_count = None, 0
    for _ in range(iterations):
        a, b, c = points[rng.choice(len(points), 3, replace=False)]
        n = np.cross(b - a, c - a)
        norm = np.linalg.norm(n)
        if norm < 1e-6:
            continue
        n /= norm
        d = -n @ a
        count = int((np.abs(points @ n + d) < tol).sum())
        if count > best_count:
            best, best_count = (n, d), count
    n, d = best
    if d < 0:  # make the normal point from the floor towards the camera (camera is at the origin)
        n, d = -n, -d
    return n, float(d), best_count / len(points)


def quat_from_matrix(R: np.ndarray):
    w = math.sqrt(max(0.0, 1 + R[0, 0] + R[1, 1] + R[2, 2])) / 2
    if w > 1e-6:
        return (R[2, 1] - R[1, 2]) / (4 * w), (R[0, 2] - R[2, 0]) / (4 * w), (R[1, 0] - R[0, 1]) / (4 * w), w
    x = math.sqrt(max(0.0, 1 + R[0, 0] - R[1, 1] - R[2, 2])) / 2
    return x, (R[0, 1] + R[1, 0]) / (4 * x), (R[0, 2] + R[2, 0]) / (4 * x), 0.0


class RealsenseCloud(Node):
    def __init__(self):
        super().__init__("realsense_cloud")
        self.pub = self.create_publisher(PointCloud2, "camera/points", 2)
        self.tf_static = StaticTransformBroadcaster(self)
        self.pipe, cfg = rs.pipeline(), rs.config()
        cfg.enable_stream(rs.stream.depth, W, H, rs.format.z16, FPS)
        cfg.enable_stream(rs.stream.color, W, H, rs.format.bgr8, FPS)
        prof = self.pipe.start(cfg)
        self.scale = prof.get_device().first_depth_sensor().get_depth_scale()
        self.align = rs.align(rs.stream.color)
        i = prof.get_stream(rs.stream.color).as_video_stream_profile().get_intrinsics()
        u, v = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
        self.ray_x, self.ray_y = (u - i.ppx) / i.fx, (v - i.ppy) / i.fy
        self.levelled = False
        self.create_timer(1.0 / FPS, self.tick)
        self.get_logger().info(f"RealSense streaming {W}x{H} at {FPS} fps")

    def tick(self):
        ok, frames = self.pipe.try_wait_for_frames(1000)
        if not ok:
            self.get_logger().warn("no frame from the camera", throttle_duration_sec=5.0)
            return
        frames = self.align.process(frames)
        depth, colour = frames.get_depth_frame(), frames.get_color_frame()
        if not depth or not colour:
            return
        z = np.asanyarray(depth.get_data()).astype(np.float32) * self.scale
        bgr = np.asanyarray(colour.get_data())
        valid = (z > 0.2) & (z < 6.0)
        xyz = np.stack([self.ray_x * z, self.ray_y * z, z], axis=-1)

        if not self.levelled:
            lower = valid.copy()
            lower[: H // 2] = False  # the floor fills the lower half of the picture
            if lower.sum() > 2000:
                self.level(xyz[lower])

        pts = np.zeros(int(valid.sum()), POINT)
        pts["x"], pts["y"], pts["z"] = xyz[valid].T
        b, g, r = (bgr[valid][:, k].astype(np.uint32) for k in range(3))
        pts["rgb"] = (r << 16) | (g << 8) | b
        msg = PointCloud2()
        msg.header.stamp, msg.header.frame_id = self.get_clock().now().to_msg(), "camera"
        msg.height, msg.width, msg.fields = 1, len(pts), FIELDS
        msg.is_bigendian, msg.point_step, msg.row_step, msg.is_dense = False, POINT.itemsize, POINT.itemsize * len(pts), True
        msg.data = pts.tobytes()
        self.pub.publish(msg)

    def level(self, floor_points: np.ndarray):
        n, height, share = fit_floor(floor_points)
        forward = np.array([0.0, 0.0, 1.0])
        x_f = forward - (forward @ n) * n
        x_f /= np.linalg.norm(x_f)
        R = np.stack([x_f, np.cross(n, x_f), n])  # camera coordinates -> floor coordinates
        tilt = math.degrees(math.asin(max(-1.0, min(1.0, -(forward @ n)))))
        t = TransformStamped()
        t.header.stamp, t.header.frame_id, t.child_frame_id = self.get_clock().now().to_msg(), "floor", "camera"
        t.transform.translation.z = height
        q = t.transform.rotation
        q.x, q.y, q.z, q.w = quat_from_matrix(R)
        self.tf_static.sendTransform(t)
        self.levelled = True
        self.get_logger().info(f"floor found: camera {height:.3f} m above it, looking {tilt:.1f} deg below horizontal "
                               f"({share * 100:.0f} % of the lower picture is floor)")


def main():
    rclpy.init()
    node = RealsenseCloud()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.pipe.stop()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
