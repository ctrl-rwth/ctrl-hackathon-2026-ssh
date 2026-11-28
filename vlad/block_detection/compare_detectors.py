#!/usr/bin/env python3
"""Run several detectors, all without training, on photos of the paver stack and save overlays.

Usage (from the repo root):
    vlad/.venv/bin/python vlad/block_detection/compare_detectors.py \
        data/vlad-blocks-dataset/iphone_2026-11-28/*.png --out data/vlad-blocks-dataset/detector_compare

Detectors:
  opencv     classical: bright regions split by the dark joints, kept if they look like a 2:1 rectangle
  owlv2      Google OWLv2, text query, axis-aligned boxes
  gdino      Grounding DINO (tiny), text query, axis-aligned boxes
  yoloworld  YOLO-World v2 (x), text classes, axis-aligned boxes
  sam2       SAM 2.1 "segment everything", masks kept if they look like a 2:1 rectangle -> rotated boxes
  fastsam    FastSAM-x "segment everything", same filter as sam2

Output: <out>/<detector>/<image>.jpg overlays, <out>/results.json, <out>/sheet_<image>.jpg
"""

import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np

QUERIES = ["concrete paving brick", "rectangular concrete block", "paver stone"]
PAVER_RATIO = 195 / 95  # top face of a rectangular paver


def rect_filter(mask, img_area, min_frac=0.004, max_frac=0.08):
    """Keep a mask if it is a solid rectangle close to the paver's 2:1 top face."""
    mask = mask.astype(np.uint8)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    c = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(c)
    if not (min_frac * img_area <= area <= max_frac * img_area):
        return None
    (cx, cy), (w, h), ang = cv2.minAreaRect(c)
    if w == 0 or h == 0:
        return None
    fill = area / (w * h)
    ratio = max(w, h) / min(w, h)
    if fill < 0.85 or not (1.5 <= ratio <= 2.6):
        return None
    box = cv2.boxPoints(((cx, cy), (w, h), ang))
    return {"poly": box.tolist(), "score": round(float(fill), 3), "ratio": round(float(ratio), 2)}


def nms_polys(dets, iou_thr=0.5):
    """Greedy NMS on rotated/axis polygons via mask IoU (small images, few boxes)."""
    dets = sorted(dets, key=lambda d: -d["score"])
    kept = []
    for d in dets:
        p = np.array(d["poly"], np.float32)
        ok = True
        for k in kept:
            q = np.array(k["poly"], np.float32)
            inter, _ = cv2.intersectConvexConvex(p, q)
            union = cv2.contourArea(p) + cv2.contourArea(q) - inter
            if union > 0 and inter / union > iou_thr:
                ok = False
                break
        if ok:
            kept.append(d)
    return kept


def box_poly(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


# ---------------------------------------------------------------- detectors

def det_opencv(img):
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    # joints and shadows are darker than the faces around them
    thr = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 51, -2)
    thr = cv2.morphologyEx(thr, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    n, labels = cv2.connectedComponents(thr)
    area = img.shape[0] * img.shape[1]
    out = []
    for i in range(1, n):
        r = rect_filter(labels == i, area)
        if r:
            out.append(r)
    return nms_polys(out)


class Owl:
    def __init__(self, device):
        from transformers import Owlv2ForObjectDetection, Owlv2Processor

        name = "google/owlv2-base-patch16-ensemble"
        self.proc = Owlv2Processor.from_pretrained(name)
        self.model = Owlv2ForObjectDetection.from_pretrained(name).to(device).eval()
        self.device = device

    def __call__(self, img):
        import torch
        from PIL import Image

        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        inputs = self.proc(text=[QUERIES], images=pil, return_tensors="pt").to(self.device)
        with torch.no_grad():
            outputs = self.model(**inputs)
        # OWLv2 pads to a square; target size is the padded square
        side = max(pil.size)
        res = self.proc.post_process_grounded_object_detection(
            outputs, threshold=0.15, target_sizes=torch.tensor([[side, side]], device=self.device)
        )[0]
        out = []
        for b, s in zip(res["boxes"].cpu().numpy(), res["scores"].cpu().numpy()):
            out.append({"poly": box_poly(*map(float, b)), "score": round(float(s), 3)})
        return nms_polys(out)


class GDino:
    def __init__(self, device):
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor

        name = "IDEA-Research/grounding-dino-tiny"
        self.proc = AutoProcessor.from_pretrained(name)
        self.model = AutoModelForZeroShotObjectDetection.from_pretrained(name).to(device).eval()
        self.device = device

    def __call__(self, img):
        import torch
        from PIL import Image

        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        text = ". ".join(QUERIES) + "."
        inputs = self.proc(images=pil, text=text, return_tensors="pt").to(self.device)
        with torch.no_grad():
            outputs = self.model(**inputs)
        res = self.proc.post_process_grounded_object_detection(
            outputs, inputs.input_ids, threshold=0.25, text_threshold=0.2, target_sizes=[pil.size[::-1]]
        )[0]
        out = []
        h, w = img.shape[:2]
        for b, s in zip(res["boxes"].cpu().numpy(), res["scores"].cpu().numpy()):
            x0, y0, x1, y1 = map(float, b)
            if (x1 - x0) * (y1 - y0) > 0.3 * w * h:  # "the whole stack" box
                continue
            out.append({"poly": box_poly(x0, y0, x1, y1), "score": round(float(s), 3)})
        return nms_polys(out)


class YoloWorld:
    def __init__(self, device):
        from ultralytics import YOLOWorld

        self.model = YOLOWorld("yolov8x-worldv2.pt")
        self.model.set_classes(QUERIES)
        self.device = device

    def __call__(self, img):
        r = self.model.predict(img, conf=0.05, device=self.device, verbose=False, imgsz=1280)[0]
        out = []
        for b, s in zip(r.boxes.xyxy.cpu().numpy(), r.boxes.conf.cpu().numpy()):
            out.append({"poly": box_poly(*map(float, b)), "score": round(float(s), 3)})
        return nms_polys(out)


class SegEverything:
    def __init__(self, device, weights):
        if weights.startswith("FastSAM"):
            from ultralytics import FastSAM

            self.model = FastSAM(weights)
        else:
            from ultralytics import SAM

            self.model = SAM(weights)
        self.device = device
        self.weights = weights

    def __call__(self, img):
        kw = {"device": self.device, "verbose": False}
        if self.weights.startswith("FastSAM"):
            kw.update(imgsz=1024, conf=0.2, iou=0.7, retina_masks=True)
        r = self.model.predict(img, **kw)[0]
        if r.masks is None:
            return []
        masks = r.masks.data.cpu().numpy()
        area = img.shape[0] * img.shape[1]
        out = []
        for m in masks:
            if m.shape != img.shape[:2]:
                m = cv2.resize(m.astype(np.uint8), (img.shape[1], img.shape[0]), interpolation=cv2.INTER_NEAREST)
            rr = rect_filter(m > 0.5, area)
            if rr:
                out.append(rr)
        return nms_polys(out, 0.4)


# ---------------------------------------------------------------- drawing

COLORS = {
    "opencv": (0, 200, 255),
    "owlv2": (255, 120, 0),
    "gdino": (0, 0, 255),
    "yoloworld": (255, 0, 200),
    "sam2": (0, 220, 0),
    "fastsam": (200, 200, 0),
}


def draw(img, dets, name, seconds):
    out = img.copy()
    for d in dets:
        p = np.array(d["poly"], np.int32)
        cv2.polylines(out, [p], True, COLORS[name], 3)
    label = f"{name}: {len(dets)} found, {seconds:.1f}s"
    cv2.rectangle(out, (0, 0), (len(label) * 15 + 20, 40), (0, 0, 0), -1)
    cv2.putText(out, label, (10, 29), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--only", nargs="*", help="subset of detectors")
    a = ap.parse_args()

    import torch

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    builders = {
        "opencv": lambda: det_opencv,
        "owlv2": lambda: Owl(device),
        "gdino": lambda: GDino(device),
        "yoloworld": lambda: YoloWorld(device),
        "sam2": lambda: SegEverything(device, "sam2.1_b.pt"),
        "fastsam": lambda: SegEverything(device, "FastSAM-x.pt"),
    }
    names = a.only or list(builders)
    a.out.mkdir(parents=True, exist_ok=True)
    results_path = a.out / "results.json"
    results = json.loads(results_path.read_text()) if results_path.exists() else {}
    imgs = {p.stem: cv2.imread(str(p)) for p in a.images}

    for name in names:
        print(f"== {name}", flush=True)
        try:
            det = builders[name]()
        except Exception as e:  # a model that cannot load should not stop the others
            print(f"   could not load: {e}")
            continue
        (a.out / name).mkdir(exist_ok=True)
        for stem, img in imgs.items():
            t = time.time()
            try:
                dets = det(img)
            except Exception as e:
                print(f"   {stem}: failed: {e}")
                continue
            dt = time.time() - t
            results.setdefault(stem, {})[name] = {"seconds": round(dt, 2), "detections": dets}
            cv2.imwrite(str(a.out / name / f"{stem}.jpg"), draw(img, dets, name, dt), [cv2.IMWRITE_JPEG_QUALITY, 85])
            print(f"   {stem}: {len(dets)} in {dt:.1f}s", flush=True)
        results_path.write_text(json.dumps(results, indent=1))

    # one sheet per image with every detector side by side
    for stem, img in imgs.items():
        tiles = []
        for name in builders:
            f = a.out / name / f"{stem}.jpg"
            if f.exists():
                tiles.append(cv2.resize(cv2.imread(str(f)), (480, 640)))
        if tiles:
            while len(tiles) % 3:
                tiles.append(np.full_like(tiles[0], 255))
            rows = [np.hstack(tiles[i:i + 3]) for i in range(0, len(tiles), 3)]
            cv2.imwrite(str(a.out / f"sheet_{stem}.jpg"), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])


if __name__ == "__main__":
    main()
