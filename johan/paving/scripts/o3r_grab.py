"""Grabs one colour and one depth frame from each ifm O3R head on the OVP810 box and saves them.

    python scripts/o3r_grab.py                 all heads, into data/o3r/
    python scripts/o3r_grab.py --ip 192.168.0.69 --out data/o3r

Needs ifm3dpy (in the project's .venv). On the laptop: WSL in mirrored networking mode, box on ETH0.
If no frames arrive, read the box's diagnostics (printed below); a reboot of the box has fixed watchdog errors.
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from ifm3dpy.device import O3R
from ifm3dpy.framegrabber import FrameGrabber, buffer_id


def colour_depth(dist: np.ndarray) -> np.ndarray:
    valid = dist > 0
    if not valid.any():
        return np.zeros((*dist.shape, 3), np.uint8)
    lo, hi = np.percentile(dist[valid], 2), np.percentile(dist[valid], 98)
    img = cv2.applyColorMap(((np.clip(dist, lo, hi) - lo) / max(hi - lo, 1e-6) * 255).astype(np.uint8), cv2.COLORMAP_TURBO)
    img[~valid] = 0
    return cv2.resize(img, (dist.shape[1] * 4, dist.shape[0] * 4), interpolation=cv2.INTER_NEAREST)


def grab(o3r: O3R, port: str, buffers: list, timeout_ms: int = 3000):
    fg = FrameGrabber(o3r, pcic_port=o3r.port(port).pcic_port)
    fg.start(buffers)
    ok, frame = fg.wait_for_frame().wait_for(timeout_ms)
    fg.stop()
    return frame if ok else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ip", default="192.168.0.69")
    ap.add_argument("--out", default="data/o3r")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    o3r = O3R(a.ip)
    ports = o3r.get().get("ports", {})
    for name, p in sorted(ports.items()):
        info = p.get("info", {})
        kind, part = info.get("features", {}).get("type"), info.get("partNumber", "?")
        if kind == "3D":
            f = grab(o3r, name, [buffer_id.RADIAL_DISTANCE_IMAGE, buffer_id.XYZ, buffer_id.NORM_AMPLITUDE_IMAGE])
            if f is None:
                print(f"{name} {part} 3D: no frame")
                continue
            dist = np.asarray(f.get_buffer(buffer_id.RADIAL_DISTANCE_IMAGE), dtype=np.float32)
            valid = dist > 0
            med = float(np.median(dist[valid])) if valid.any() else float("nan")
            print(f"{name} {part} 3D: {dist.shape}, valid {valid.mean() * 100:.0f} %, median {med:.2f} m")
            np.save(out / f"{name}_{part}_distance.npy", dist)
            np.save(out / f"{name}_{part}_xyz.npy", np.asarray(f.get_buffer(buffer_id.XYZ), dtype=np.float32))
            cv2.imwrite(str(out / f"{name}_{part}_depth.png"), colour_depth(dist))
        elif kind == "2D":
            f = grab(o3r, name, [buffer_id.JPEG_IMAGE])
            if f is None:
                print(f"{name} {part} 2D: no frame")
                continue
            img = cv2.imdecode(np.asarray(f.get_buffer(buffer_id.JPEG_IMAGE), dtype=np.uint8), cv2.IMREAD_COLOR)
            print(f"{name} {part} 2D: {img.shape}")
            cv2.imwrite(str(out / f"{name}_{part}_rgb.jpg"), img)
    diag = o3r.get_diagnostic_filtered({"state": "active"}).get("events", [])
    print("active diagnostics:", json.dumps([(e["name"], e["severity"]) for e in diag]) if diag else "none")


if __name__ == "__main__":
    main()
