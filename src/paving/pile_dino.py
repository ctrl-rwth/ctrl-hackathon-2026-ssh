"""Johan's stack picker (stack.py) with Grounding DINO boxes as the stone finder; no SAM, fast enough for live picks.

Per wrist scan:
  1. top layer height from depth (pile_depth_first.regions: stone-sized flat area at the highest level)
  2. the picture warped to a top view on that height (1 mm per pixel); Grounding DINO tiny boxes on it are stone
     seeds (centre, long side along base x or y). About 0.5 s on the Mac GPU.
  3. stack.examine per seed: layer from depth, fit_outline (195 x 95 edge template) gives centre and angle,
     check_grip: flat, complete, nothing higher beside it, camera housing has room (both wrist options)
  4. both suction cups need flat depth under them
  5. order: pickable first, highest layer, then closest to the robot (Johan, 29 Nov: never reach across the pile)

Tested offline on the 29 Nov live wrist frames (new hand-eye): two frames of the pile choose the same stone within
1 mm. Used by run4 (`--pile-model johan-dino`, the live default there).
"""
from __future__ import annotations

import math

import numpy as np

from . import pile_depth_first, pile_model, stack

L, W = stack.L, stack.W
CUP_D, CUP_SPACING = 55.0, 135.0
MATCH_MM = 80.0                 # a close-scan stone is the candidate if its centre is this near


class Dino:
    """Grounding DINO only (pile_model.Detector without SAM)."""

    def __init__(self, device=None):
        import torch
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor
        self.torch = torch
        self.device = device or ("mps" if torch.backends.mps.is_available() else "cpu")
        name = "IDEA-Research/grounding-dino-tiny"
        self.proc = AutoProcessor.from_pretrained(name, local_files_only=True)
        self.dino = AutoModelForZeroShotObjectDetection.from_pretrained(name, local_files_only=True).to(self.device).eval()

    boxes = pile_model.Detector.boxes


def top_height(scan) -> float:
    regs, _ = pile_depth_first.regions(scan)
    return float(regs[0]["z"]) if regs else float(np.percentile(scan.B[:, 2], 95))


def seeds(dino, scan, top_z):
    """Stone-sized DINO boxes on the top view at top_z, as stack candidates (x, y, angle 0, long_y)."""
    raw = vars(scan)
    view = pile_model.top_view(raw, top_z, *pile_model.view_bounds(raw), 1.0)
    out = []
    for (x0, y0, x1, y1), score in dino.boxes(view["img"], 0.2):
        w, h = x1 - x0, y1 - y0                       # mm; axis-aligned box of a slightly turned stone
        if not (70 <= min(w, h) <= 170 and 150 <= max(w, h) <= 270):
            continue                                  # half stone, two stones, the whole stack
        out.append(dict(x=view["x0"] + (x0 + x1) / 2, y=view["y0"] + (y0 + y1) / 2, angle=0.0, long_y=h >= w,
                        score=float(score), box=[view["x0"] + x0, view["y0"] + y0, view["x0"] + x1, view["y0"] + y1]))
    kept = []
    for d in sorted(out, key=lambda d: -d["score"]):
        if all(math.hypot(d["x"] - k["x"], d["y"] - k["y"]) > 60 for k in kept):
            kept.append(d)
    return kept, view


def yaw_from_base_y(st) -> float:
    a = st.angle if st.long_y else st.angle + 90.0
    return (a + 90.0) % 180.0 - 90.0


def cups_ok(scan, st) -> bool:
    yaw = yaw_from_base_y(st)
    for off in (-CUP_SPACING / 2, CUP_SPACING / 2):
        c = np.array([st.x, st.y]) + stack.rz(yaw, (0, off))
        pts = scan.B[np.linalg.norm(scan.B[:, :2] - c, axis=1) <= CUP_D / 2]
        if len(pts) < 30 or np.percentile(np.abs(pts[:, 2] - st.top_z), 75) > 12:
            return False
    return True


def stones(dino, scan, settings=None):
    """All DINO-seeded stones in one scan, judged by Johan's checks; best pick first. Returns (stones, top_z, seeds, view)."""
    top_z = top_height(scan)
    s = dict(settings or stack.site())
    pressed_below = s["pressed_z"] - s["layer_top_z"]
    s.update(layer_top_z=top_z, pressed_z=top_z + pressed_below)
    sd, view = seeds(dino, scan, top_z)
    out = []
    for d in sd:
        st = stack.examine(scan, d, s, allow_flip=True)
        st.checks["dino_score"] = round(d["score"], 2)
        if st.ok and not cups_ok(scan, st):
            st.ok, st.reason = False, "missing or uneven depth at a suction cup"
        if all(math.hypot(st.x - o.x, st.y - o.y) > 60 for o in out):     # two boxes fitted onto one stone
            out.append(st)
    out.sort(key=lambda st: (not st.ok, -st.layer, math.hypot(st.x, st.y)))
    return out, top_z, sd, view


def pose_row(st) -> dict:
    yaw = yaw_from_base_y(st)
    corners = [[float(st.x + v[0]), float(st.y + v[1])]
               for v in (stack.rz(yaw, (k[0] * W / 2, k[1] * L / 2)) for k in ((-1, -1), (1, -1), (1, 1), (-1, 1)))]
    return dict(centre_xy_mm=[float(st.x), float(st.y)], top_z_mm=float(st.top_z), yaw_from_base_y_deg=float(yaw),
                size_mm=[L, W], outline_iou=float(st.score), depth_points=int(st.checks.get("depth_points", 0)),
                depth_spread_mm=st.checks.get("spread_mm"), outline_source="DINO box + stack.fit_outline",
                dino_score=st.checks.get("dino_score"), checks=st.checks, poly_mm=corners)


class JohanDinoDetector:
    """Plan2 pile detector (propose / match), like pile_model.Detector and depth_first3.DepthFirstDetector."""

    def __init__(self, device=None):
        self.model = Dino(device)

    def propose(self, scan, plane_z):
        found, top_z, _, _ = stones(self.model, scan)
        return [dict(id=i, x=st.x, y=st.y, angle=st.angle, long_y=st.long_y, search_z=float(st.top_z) if np.isfinite(st.top_z) else top_z,
                     plane_z=plane_z, score=float(st.score), block=dict(method="johan-dino", ok=st.ok, reason=st.reason))
                for i, st in enumerate(found) if np.isfinite(st.top_z)]

    def match(self, far, close, candidates):
        found, _, _, _ = stones(self.model, close)
        rows = []
        for c in candidates:
            near = [st for st in found if math.hypot(st.x - c["x"], st.y - c["y"]) <= MATCH_MM]
            if not near:
                rows.append({"id": c["id"], "reason": "no DINO stone near this candidate in the close view"})
                continue
            st = min(near, key=lambda st: (not st.ok, math.hypot(st.x - c["x"], st.y - c["y"])))
            if not st.ok:                             # Johan's checks refused it; qualify must not see it again
                rows.append({"id": c["id"], "reason": st.reason or "refused by stack checks"})
                continue
            rows.append({"id": c["id"], "pose": pose_row(st)})
        return rows
