"""Share the latest O3R color and depth frames through a read-only HTTP viewer."""
import argparse
import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import cv2
import numpy as np
from ifm3dpy.device import O3R
from ifm3dpy.framegrabber import FrameGrabber, buffer_id


PAGE = b"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Live robot cameras</title>
<style>body{font:16px system-ui;background:#16191e;color:#eee;margin:1.5rem}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:1rem}
figure{margin:0}img{display:block;width:100%;margin-top:.5rem}figcaption{font-weight:600}
small{font-weight:normal;color:#bdc7cf}</style>
<h1>Live robot cameras</h1><p id="status">Connecting to the viewer...</p><main></main>
<script>
const main=document.querySelector('main'), statusLine=document.querySelector('#status');
async function update(){
 try{
  const response=await fetch('/status.json',{cache:'no-store',signal:AbortSignal.timeout(3000)});
  if(!response.ok)throw Error();
  const feeds=await response.json();
  statusLine.textContent=feeds.length?'':'Waiting for camera ports...';
  for(const fig of [...main.children])if(!feeds.some(f=>f.port===fig.id))fig.remove();
  for(const f of feeds){
   let fig=document.getElementById(f.port);
   if(!fig){
    fig=document.createElement('figure');fig.id=f.port;
    fig.innerHTML='<figcaption></figcaption><small></small><img hidden>';
    main.append(fig);
   }
   fig.querySelector('figcaption').textContent=f.label;
   const img=fig.querySelector('img');
   const live=f.age!==null && f.age<3;
   fig.querySelector('small').textContent=live?'Live':'Waiting for fresh frames';
   if(!live){img.style.display='none';continue;}
   if(img.dataset.seq!==String(f.seq) && (!img.src || img.complete)){
    img.src='/frame/'+f.port+'?v='+f.seq;img.dataset.seq=f.seq;
   }
   img.style.display='block';
  }
 }catch{statusLine.textContent='Viewer disconnected. Reconnecting...';main.replaceChildren();}
 setTimeout(update,300);
}
update();
</script></html>"""


class Feed:
    def __init__(self, ip, port, label, kind):
        self.ip, self.port, self.label, self.kind = ip, port, label, kind
        self.stop = threading.Event()
        self.frame = (0, 0.0, b'')

    def read(self):
        while not self.stop.is_set():
            grabber = None
            try:
                camera = O3R(self.ip)
                grabber = FrameGrabber(camera, pcic_port=camera.port(self.port).pcic_port)
                channel = buffer_id.JPEG_IMAGE if self.kind == '2D' else buffer_id.RADIAL_DISTANCE_IMAGE
                grabber.start([channel])
                while not self.stop.is_set():
                    ok, frame = grabber.wait_for_frame().wait_for(3000)
                    if not ok:
                        break
                    raw = frame.get_buffer(channel)
                    if self.kind == '2D':
                        jpeg = bytes(np.asarray(raw, dtype=np.uint8))
                    else:
                        depth = np.asarray(raw)
                        valid = np.isfinite(depth) & (depth > 0)
                        scaled = np.zeros(depth.shape, np.uint8)
                        scaled[valid] = (np.clip(depth[valid], 0, 3) * 85).astype(np.uint8)
                        image = cv2.applyColorMap(scaled, cv2.COLORMAP_TURBO)
                        image[~valid] = 0
                        ok, encoded = cv2.imencode('.jpg', image)
                        if not ok:
                            continue
                        jpeg = encoded.tobytes()
                    self.frame = (self.frame[0]+1, time.monotonic(), jpeg)
            except Exception as exc:
                logging.warning('%s: %s', self.port, exc)
            finally:
                if grabber is not None:
                    try:
                        grabber.stop()
                    except Exception as exc:
                        logging.warning('%s stop: %s', self.port, exc)
            self.stop.wait(1)


class Viewer:
    def __init__(self, ip):
        self.ip = ip
        self.feeds = {}
        self.lock = threading.Lock()

    def discover(self):
        while True:
            try:
                ports = O3R(self.ip).get()['ports']
                current = {}
                for name, port in ports.items():
                    info = port['info']
                    kind = info.get('features', {}).get('type')
                    if kind in ('2D', '3D'):
                        label = 'Color' if kind == '2D' else 'Depth (0-3 m)'
                        current[name] = (f"{info['partNumber']} / {name} / {label}", kind)
                with self.lock:
                    for name, feed in list(self.feeds.items()):
                        if current.get(name) != (feed.label, feed.kind):
                            feed.stop.set()
                            del self.feeds[name]
                    for name, (label, kind) in current.items():
                        if name not in self.feeds:
                            feed = Feed(self.ip, name, label, kind)
                            self.feeds[name] = feed
                            threading.Thread(target=feed.read, daemon=True).start()
            except Exception as exc:
                logging.warning('Camera inventory: %s', exc)
            time.sleep(5)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        with self.server.viewer.lock:
            feeds = self.server.viewer.feeds.copy()
        if path == '/':
            mime, data = 'text/html; charset=utf-8', PAGE
        elif path == '/status.json':
            rows = []
            for port, feed in sorted(feeds.items()):
                seq, stamp, _ = feed.frame
                rows.append(dict(port=port, label=feed.label, seq=seq,
                                 age=round(time.monotonic()-stamp, 2) if seq else None))
            mime, data = 'application/json', json.dumps(rows).encode()
        elif path.startswith('/frame/') and path[7:] in feeds:
            seq, stamp, data = feeds[path[7:]].frame
            if not seq or time.monotonic()-stamp >= 3:
                self.send_error(503, 'Waiting for fresh frames')
                return
            mime = 'image/jpeg'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ip', default='192.168.0.69')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.viewer = Viewer(args.ip)
    threading.Thread(target=server.viewer.discover, daemon=True).start()
    server.serve_forever()
