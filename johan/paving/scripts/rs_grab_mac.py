"""Grab colour + depth from the RealSense D435i plugged into the Mac (needs sudo on macOS).

    sudo .venv-rs/bin/python scripts/rs_grab_mac.py                 one shot into data/realsense/
    sudo .venv-rs/bin/python scripts/rs_grab_mac.py --loop 2        a new shot every 2 s until Ctrl+C

Saves color.jpg, depth.npy (mm, aligned to colour), depth.png (coloured) and intrinsics.json into --out
(the loop overwrites them, plus a numbered copy). Opens the camera by serial number in one context: on macOS
listing devices and then starting a pipeline in a fresh context fails with "No device connected".
"""
import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np
import pyrealsense2 as rs


def open_pipe(ctx, serial, w, h, fps):
    pipe, cfg = rs.pipeline(ctx), rs.config()
    cfg.enable_device(serial)
    cfg.enable_stream(rs.stream.depth, w, h, rs.format.z16, fps)
    cfg.enable_stream(rs.stream.color, w, h, rs.format.bgr8, fps)
    return pipe, pipe.start(cfg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/realsense")
    ap.add_argument("--w", type=int, default=848)
    ap.add_argument("--h", type=int, default=480)
    ap.add_argument("--fps", type=int, default=15)
    ap.add_argument("--loop", type=float, default=0.0, help="seconds between shots; 0 = one shot")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    ctx = rs.context()
    devs = list(ctx.query_devices())
    if not devs:
        raise SystemExit("no RealSense found")
    dev = devs[0]
    serial = dev.get_info(rs.camera_info.serial_number)
    print(dev.get_info(rs.camera_info.name), serial, "USB", dev.get_info(rs.camera_info.usb_type_descriptor))

    pipe = prof = None
    sizes = [(a.w, a.h), (640, 480), (640, 480), (424, 240)]
    for attempt in range(4):
        try:
            w, h = sizes[attempt]
            pipe, prof = open_pipe(ctx, serial, w, h, a.fps)
            print(f"streaming at {w}x{h}")
            break
        except RuntimeError as e:
            print(f"start attempt {attempt + 1} failed: {e}")
            if attempt == 1:
                try:
                    dev.hardware_reset()
                    print("hardware reset, waiting 6 s")
                    time.sleep(6)
                    ctx = rs.context()
                    dev = list(ctx.query_devices())[0]
                except Exception as e2:
                    print("reset failed:", e2)
            time.sleep(1.5)
    if pipe is None:
        raise SystemExit("could not start the camera; try a different USB 3 port or cable")

    align = rs.align(rs.stream.color)
    scale = prof.get_device().first_depth_sensor().get_depth_scale()
    ci = prof.get_stream(rs.stream.color).as_video_stream_profile().get_intrinsics()
    (out / "intrinsics.json").write_text(json.dumps({
        "width": ci.width, "height": ci.height, "fx": ci.fx, "fy": ci.fy, "ppx": ci.ppx, "ppy": ci.ppy,
        "model": str(ci.model), "coeffs": list(ci.coeffs), "depth_scale_m": scale, "serial": serial}, indent=1))
    try:
        for _ in range(20):          # let auto exposure settle
            pipe.wait_for_frames(5000)
        n = 0
        while True:
            fs = align.process(pipe.wait_for_frames(5000))
            d, c = fs.get_depth_frame(), fs.get_color_frame()
            if not d or not c:
                continue
            color = np.asanyarray(c.get_data())
            depth_mm = (np.asanyarray(d.get_data()).astype(np.float32) * scale * 1000).astype(np.uint16)
            cv2.imwrite(str(out / "color.jpg"), color)
            np.save(str(out / "depth.npy"), depth_mm)
            v = depth_mm[depth_mm > 0]
            lo, hi = (np.percentile(v, 2), np.percentile(v, 98)) if v.size else (0, 1)
            vis = cv2.applyColorMap(((np.clip(depth_mm, lo, hi) - lo) / max(hi - lo, 1) * 255).astype(np.uint8), cv2.COLORMAP_TURBO)
            vis[depth_mm == 0] = 0
            cv2.imwrite(str(out / "depth.png"), vis)
            if a.loop > 0:
                cv2.imwrite(str(out / f"color_{n:04d}.jpg"), color)
            print(f"shot {n}: colour {color.shape[1]}x{color.shape[0]}, depth valid {100 * (depth_mm > 0).mean():.0f} %, "
                  f"median {np.median(v) if v.size else 0:.0f} mm", flush=True)
            n += 1
            if a.loop <= 0:
                break
            time.sleep(a.loop)
    finally:
        pipe.stop()


if __name__ == "__main__":
    main()
