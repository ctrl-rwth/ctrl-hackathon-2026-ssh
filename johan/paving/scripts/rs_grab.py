"""Grabs one depth and one colour frame from the Intel RealSense D435i and saves them.

    python scripts/rs_grab.py                  into data/realsense/

On the Windows laptop the camera must be passed to WSL first (Windows, admin):
    usbipd attach --wsl --busid <id from `usbipd list`>
Keep an Ubuntu window open, or WSL stops and the camera detaches. Use a USB 3 port.
"""
import argparse
from pathlib import Path

import cv2
import numpy as np
import pyrealsense2 as rs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/realsense")
    ap.add_argument("--fps", type=int, default=15)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    devs = list(rs.context().query_devices())
    if not devs:
        raise SystemExit("no RealSense found (attached to WSL? see the docstring)")
    d = devs[0]
    print(d.get_info(rs.camera_info.name), d.get_info(rs.camera_info.serial_number),
          "USB", d.get_info(rs.camera_info.usb_type_descriptor))

    pipe, cfg = rs.pipeline(), rs.config()
    cfg.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, a.fps)
    cfg.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, a.fps)
    prof = pipe.start(cfg)
    try:
        for _ in range(15):  # let auto-exposure settle
            frames = pipe.wait_for_frames(5000)
        scale = prof.get_device().first_depth_sensor().get_depth_scale()
        depth = np.asanyarray(frames.get_depth_frame().get_data()).astype(np.float32) * scale
        colour = np.asanyarray(frames.get_color_frame().get_data())
    finally:
        pipe.stop()

    valid = depth > 0
    print(f"depth {depth.shape}: valid {valid.mean() * 100:.0f} %"
          + (f", median {np.median(depth[valid]):.2f} m" if valid.any() else ""))
    np.save(out / "depth_m.npy", depth)
    cv2.imwrite(str(out / "rgb.jpg"), colour)
    if valid.any():
        lo, hi = np.percentile(depth[valid], 2), np.percentile(depth[valid], 98)
        img = cv2.applyColorMap(((np.clip(depth, lo, hi) - lo) / max(hi - lo, 1e-6) * 255).astype(np.uint8), cv2.COLORMAP_TURBO)
        img[~valid] = 0
        cv2.imwrite(str(out / "depth.png"), img)
    print("saved to", out)


if __name__ == "__main__":
    main()
