"""Live view of the RealSense D435i in a web browser, with a button that saves a shot.

    python -s scripts/rs_live.py                then open http://localhost:8765 (on the laptop: any browser)

Each click saves rgb.jpg, depth.png (coloured), depth_m.npy (metres, aligned to colour) and intrinsics.json
into data/realsense/live/NN_<label>/. Runs at 6 fps: over USB-IP into WSL, 15 fps loses the depth stream.
"""
import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "realsense" / "live"

PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>RealSense live</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{font-family:sans-serif;margin:12px;background:#111;color:#eee}
img{max-width:49%;height:auto}button{font-size:22px;padding:12px 28px;margin:8px 8px 8px 0}
input{font-size:20px;padding:8px;width:180px}#msg{font-size:18px;margin-top:8px}</style></head><body>
<div><input id="label" value="stack" placeholder="label">
<button onclick="shoot()">Capture</button><span id="msg"></span></div>
<div id="st"></div><img src="/stream?k=rgb"><img src="/stream?k=depth">
<script>
async function shoot(){
  document.getElementById('msg').textContent='saving...';
  const r = await fetch('/capture?label='+encodeURIComponent(document.getElementById('label').value));
  document.getElementById('msg').textContent = await r.text();
}
setInterval(async()=>{try{document.getElementById('st').textContent='camera: '+await (await fetch('/status')).text()}catch(e){}},1500);
</script></body></html>"""


SHM = Path("/dev/shm/rs_live")


def camera_process(fps):
    """Runs in its own process (librealsense can block the whole interpreter while the camera is missing).
    Writes the newest frames to /dev/shm/rs_live with atomic renames."""
    import pyrealsense2 as rs
    SHM.mkdir(parents=True, exist_ok=True)

    def put(name, data: bytes):
        tmp = SHM / (name + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(SHM / name)

    while True:
        pipe = rs.pipeline()
        cfg = rs.config()
        cfg.enable_stream(rs.stream.depth, 640, 480, rs.format.z16, fps)
        cfg.enable_stream(rs.stream.color, 640, 480, rs.format.bgr8, fps)
        try:
            prof = pipe.start(cfg)
            scale = prof.get_device().first_depth_sensor().get_depth_scale()
            align = rs.align(rs.stream.color)
            ci = prof.get_stream(rs.stream.color).as_video_stream_profile().get_intrinsics()
            put("intrinsics.json", json.dumps({"width": ci.width, "height": ci.height, "fx": ci.fx, "fy": ci.fy,
                                               "ppx": ci.ppx, "ppy": ci.ppy, "model": str(ci.model),
                                               "coeffs": list(ci.coeffs), "depth_scale": scale}).encode())
            put("status.txt", b"ok")
            while True:
                fr = align.process(pipe.wait_for_frames(5000))
                d = np.asanyarray(fr.get_depth_frame().get_data()).astype(np.float32) * scale
                c = np.asanyarray(fr.get_color_frame().get_data())
                valid = d > 0
                vis = np.zeros_like(c)
                if valid.any():
                    lo, hi = np.percentile(d[valid], 2), np.percentile(d[valid], 98)
                    vis = cv2.applyColorMap(((np.clip(d, lo, hi) - lo) / max(hi - lo, 1e-6) * 255).astype(np.uint8),
                                            cv2.COLORMAP_TURBO)
                    vis[~valid] = 0
                put("rgb.jpg", cv2.imencode(".jpg", c, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes())
                put("depth.png", cv2.imencode(".png", vis)[1].tobytes())
                tmp = SHM / "depth_m.npy.tmp"
                with open(tmp, "wb") as f:
                    np.save(f, d)
                tmp.replace(SHM / "depth_m.npy")
        except Exception as e:  # camera dropped (cable moved): try again
            print("camera:", e, flush=True)
            put("status.txt", f"camera not available: {e}".encode())
            try:
                pipe.stop()
            except Exception:
                pass
            time.sleep(2)


class Camera:
    """The web side: reads what camera_process wrote."""

    def __init__(self, fps):
        import multiprocessing as mp
        self.fps = fps
        self.proc = mp.get_context("spawn").Process(target=camera_process, args=(fps,), daemon=True)
        self.proc.start()

    def status(self):
        f = SHM / "status.txt"
        st = f.read_text() if f.exists() else "starting"
        age = time.time() - (SHM / "rgb.jpg").stat().st_mtime if (SHM / "rgb.jpg").exists() else 1e9
        return st if age < 3 else f"{st} (no new frame for {age:.0f} s)" if age < 1e8 else st

    def jpeg(self, kind):
        f = SHM / ("rgb.jpg" if kind == "rgb" else "depth.png")
        if f.exists() and time.time() - f.stat().st_mtime < 3:
            data = f.read_bytes()
            if kind == "rgb":
                return data
            img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            if img is not None:
                return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
        img = np.zeros((480, 640, 3), np.uint8)
        cv2.putText(img, "waiting for camera...", (150, 240), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
        return cv2.imencode(".jpg", img)[1].tobytes()

    def capture(self, label):
        f = SHM / "rgb.jpg"
        if not f.exists() or time.time() - f.stat().st_mtime > 3:
            return "no live frame: " + self.status()
        OUT.mkdir(parents=True, exist_ok=True)
        n = len([p for p in OUT.iterdir() if p.is_dir()])
        safe = "".join(ch for ch in label if ch.isalnum() or ch in "-_")[:30] or "shot"
        out = OUT / f"{n:02d}_{safe}"
        out.mkdir()
        for name in ("rgb.jpg", "depth.png", "depth_m.npy", "intrinsics.json"):
            (out / name).write_bytes((SHM / name).read_bytes())
        d = np.load(out / "depth_m.npy")
        valid = d > 0
        msg = f"saved {out.name}: valid depth {valid.mean() * 100:.0f} %" + (
            f", median {np.median(d[valid]):.2f} m" if valid.any() else "")
        print(msg, flush=True)
        return msg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--fps", type=int, default=6)
    a = ap.parse_args()
    cam = Camera(a.fps)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path == "/":
                body = PAGE.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
            elif u.path == "/status":
                body = cam.status().encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
            elif u.path == "/capture":
                body = cam.capture(q.get("label", ["shot"])[0]).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
            elif u.path == "/stream":
                kind = q.get("k", ["rgb"])[0]
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                try:
                    while True:
                        j = cam.jpeg(kind)
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                         + str(len(j)).encode() + b"\r\n\r\n" + j + b"\r\n")
                        time.sleep(1.0 / a.fps)
                except (BrokenPipeError, ConnectionResetError):
                    pass
            else:
                self.send_error(404)

    print(f"live view on http://localhost:{a.port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", a.port), H).serve_forever()


if __name__ == "__main__":
    main()
