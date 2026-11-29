#!/bin/bash
# Wait (up to 3 min) until the wrist camera's 2D and 3D heads both deliver a frame. Exit 1 if they do not.
cd ~/ctrl-team-ssh
for i in $(seq 1 30); do
  out=$($HOME/paving/.venv/bin/python -s -c '
import sys; sys.path.insert(0, "src")
from paving import stack
from ifm3dpy.device import O3R
from ifm3dpy.framegrabber import FrameGrabber, buffer_id
s = stack.site(); o = O3R(s["camera_ip"]); r = []
for port, b in ((s["port_2d"], buffer_id.JPEG_IMAGE), (s["port_3d"], buffer_id.XYZ)):
    fg = FrameGrabber(o, pcic_port=o.port(port).pcic_port); fg.start([b]); ok, f = fg.wait_for_frame().wait_for(5000); fg.stop()
    r.append(port + (" ok" if ok else " NO FRAME"))
print(", ".join(r))' 2>&1 | grep -v Warn | tail -1)
  case "$out" in *"ok, "*" ok") echo "camera: $out"; exit 0;; esac
  echo "$(date +%H:%M:%S) camera not ready: $out"
  sleep 6
done
echo "camera did not come up: check the cable to the camera box"; exit 1
