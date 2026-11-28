#!/usr/bin/env python3
"""Block picking by detection: wrist-camera scan -> find blocks -> choose one -> gripper pose -> straight approach.

Same two-scan flow Johan used on 28 Nov (data/johan-handeye/adhoc/e2e.py), with a learned detector instead of
the template fit:

  1. far scan from grab_start: straight-down view of the stack layer in robot base mm (1 mm per pixel)
  2. Grounding DINO finds blocks by text ("concrete paving brick"), SAM 2 cuts each box to the block's exact
     outline, a rotated rectangle is fitted -> centre (mm), long-axis angle, size (must be about 195 x 95)
  3. choose a block that can be gripped: complete in view, right size, nothing at the same height where the
     camera sits next to the cups (Johan's lens-contact finding), as close to the taught orientation as possible
  4. close scan over that block: detect again at 0.5 mm per pixel, read the top height from the depth points
  5. gripper pose: taught pick orientation turned by the block angle; tool xy = block centre minus the cup offset;
     pressed z = taught pressed height shifted by the measured layer height
  6. approach straight down: over -> 150 above -> 20 above (slow) -> pressed (5 mm/s) -> suction -> lift 40

Offline (saved scans, nothing moves):
    vlad/.venv/bin/python vlad/block_detection/pick_pipeline.py \
        --far data/johan-handeye/scan1 --close data/johan-handeye/scan2
Simulator (own state file, the shared data/sim/state.json is not touched):
    ... same --sim
From shots taken with `python3 scripts/paving.py capture --label stack_far` (folders under data/captures/):
    ... --far data/captures/<session>/<HHMMSS>_stack_far --close data/captures/<session>/<HHMMSS>_stack_close
Whole live flow without hardware (fake robot, camera replays Johan's scans through the real capture code):
    ... --live --fake
Real robot: --live --real. Takes the shots itself with the capture tool (saved under <out>/captures),
asks before every move. Run only with the robot operator, on the computer cabled to the robot and camera.

Capture shots: the 3D points come from port2 (O3R222 ToF) in the head's user frame; they are turned into the
colour camera frame with the factory extrinsic of port0 (johan/paving/calibration/o3r_port0_rgb_info.json),
exactly as Johan's pick_tools.grab_3d does. Valid as long as nobody changes the head's extrinsic on the VPU.

Numbers that are NOT settled (see johan/paving/calibration/grip_offset.json): the cup offset from tool0
(--cup-offset, default 30 10 mm) and the pressed height (--pressed-z / --layer-z, taught -119 on layer -164).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

HANDEYE = REPO / "johan/paving/calibration/handeye.json"
POSITIONS = REPO / "data/site/positions.json"
WEIGHTS = REPO / "data/vlad-blocks-dataset/weights"
OUT = REPO / "data/vlad-blocks-dataset/pick_runs"

L, W = 195.0, 95.0                     # block top face, mm
PROMPT = "concrete paving brick. rectangular concrete block."


# ---------------------------------------------------------------- geometry
def quat_to_R(q):
    w, x, y, z = np.asarray(q, float) / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def R_to_quat(R):
    w = math.sqrt(max(0.0, 1 + R[0, 0] + R[1, 1] + R[2, 2])) / 2
    if w > 1e-6:
        q = np.array([w, (R[2, 1] - R[1, 2]) / (4 * w), (R[0, 2] - R[2, 0]) / (4 * w), (R[1, 0] - R[0, 1]) / (4 * w)])
    else:
        x = math.sqrt(max(0.0, 1 + R[0, 0] - R[1, 1] - R[2, 2])) / 2
        q = np.array([(R[2, 1] - R[1, 2]) / (4 * x), x, (R[0, 1] + R[1, 0]) / (4 * x), (R[0, 2] + R[2, 0]) / (4 * x)])
    return q / np.linalg.norm(q)


def Rz(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


# ---------------------------------------------------------------- scans
def load_handeye():
    he = json.loads(HANDEYE.read_text())
    return (np.array(he["T_tool0_cam"]["R"]), np.array(he["T_tool0_cam"]["t_m"]) * 1000,
            np.array(he["lens_fisheye"]["K"]), np.array(he["lens_fisheye"]["D"], float).reshape(4, 1))


def make_scan(img, P_cam_m, tool_xyz, q):
    """img: wrist colour image; P_cam_m: depth points in the colour camera frame (m); tool pose of tool0."""
    Rc, tc, K, D = load_handeye()
    Rt = quat_to_R(q)
    Rbc, tbc = Rt @ Rc, Rt @ tc + np.asarray(tool_xyz, float)
    B = (np.asarray(P_cam_m) * 1000) @ Rbc.T + tbc
    return dict(img=img, B=B, Rbc=Rbc, tbc=tbc, K=K, D=D, tool=np.asarray(tool_xyz, float), q=np.asarray(q, float))


def load_scan(tag):
    """Johan's scan: <tag>.npz (P in the colour camera frame, tool, q) + <tag>.png. Or a capture folder."""
    tag = Path(tag)
    if tag.is_dir():
        return load_capture(tag)
    S = np.load(f"{tag}.npz")
    return make_scan(cv2.imread(f"{tag}.png"), S["P"], S["tool"], S["q"])


# The O3R222 head has the 2D camera on port0 and the 3D (ToF) camera on port2. The XYZ buffer of port2 is in
# the head's "user" frame; the factory extrinsic of port0 (optic -> user) takes it into the colour camera frame,
# which is the frame handeye.json is calibrated for. Same conversion as pick_tools.grab_3d (Johan).
O3R_2D_INFO = REPO / "johan/paving/calibration/o3r_port0_rgb_info.json"
WRIST_2D, WRIST_3D = "port0_O3R222", "port2_O3R222"
MIN_RANGE_M = 0.05


def user_to_optic():
    e = json.loads(O3R_2D_INFO.read_text())["extrinsic_optic_to_user"]
    Re = cv2.Rodrigues(np.array([e["rot_x"], e["rot_y"], e["rot_z"]], float))[0]
    te = np.array([e["trans_x"], e["trans_y"], e["trans_z"]], float)
    return Re, te


def xyz_to_colour_frame(xyz, dist=None):
    """O3R XYZ buffer (H x W x 3 or N x 3, metres, user frame) -> N x 3 points in the colour camera frame."""
    xyz = np.asarray(xyz, np.float64).reshape(-1, 3)
    if dist is not None:
        ok = np.asarray(dist).reshape(-1) > MIN_RANGE_M
    else:
        ok = np.linalg.norm(xyz, axis=1) > MIN_RANGE_M
    Re, te = user_to_optic()
    return (xyz[ok] - te) @ Re


def colour_to_user_frame(P):
    """Inverse of xyz_to_colour_frame (used to build test captures from Johan's scans)."""
    Re, te = user_to_optic()
    return np.asarray(P, np.float64) @ Re.T + te


def load_capture(shot, max_moved_mm=1.0):
    """A shot folder written by `scripts/paving.py capture` (src/paving/capture.py)."""
    shot = Path(shot)
    meta = json.loads((shot / "meta.json").read_text())
    if meta.get("camera_error"):
        raise SystemExit(f"{shot.name}: the camera failed during this shot: {meta['camera_error']}")
    moved = meta.get("moved_during_shot_mm")
    if moved is None or moved > max_moved_mm:
        raise SystemExit(f"{shot.name}: arm moved {moved} mm during the shot (or pose unknown): take it again")
    pose = (meta.get("robot_before") or {}).get("pose")
    if not pose:
        raise SystemExit(f"{shot.name}: no robot pose recorded")
    he = meta.get("handeye") or {}
    import hashlib
    ours = hashlib.sha1(HANDEYE.read_bytes()).hexdigest()[:12]
    if he.get("sha1") and he["sha1"] != ours:
        print(f"WARNING {shot.name}: shot was taken with hand-eye {he.get('path')} ({he['sha1']}), "
              f"this run uses {HANDEYE.relative_to(REPO)} ({ours})")
    rgb = shot / f"{WRIST_2D}_rgb.jpg"
    xyz_f, dist_f = shot / f"{WRIST_3D}_xyz.npy", shot / f"{WRIST_3D}_distance.npy"
    for f in (rgb, xyz_f):
        if not f.exists():
            raise SystemExit(f"{shot.name}: {f.name} missing (camera files: {meta.get('camera_files')})")
    dist = np.load(dist_f) if dist_f.exists() else None
    P = xyz_to_colour_frame(np.load(xyz_f), dist)
    s = make_scan(cv2.imread(str(rgb)), P, [pose["x"], pose["y"], pose["z"]], pose["q"])
    s.update(source=str(shot), conf=pose.get("conf"), label=meta.get("label"))
    return s


def top_view(s, z, x0, x1, y0, y1, mm):
    """Image of the plane at height z seen straight down; row = y, column = x (base frame)."""
    xs, ys = np.arange(x0, x1, mm), np.arange(y0, y1, mm)
    X, Y = np.meshgrid(xs, ys)
    pc = (np.stack([X, Y, np.full_like(X, z)], -1).reshape(-1, 3) - s["tbc"]) @ s["Rbc"]
    uv = cv2.fisheye.projectPoints(pc.reshape(-1, 1, 3).astype(np.float64), np.zeros(3), np.zeros(3), s["K"], s["D"])[0]
    uv = uv.reshape(len(ys), len(xs), 2).astype(np.float32)
    h, w = s["img"].shape[:2]
    bad = (pc[:, 2] <= 0).reshape(len(ys), len(xs)) | (uv[..., 0] < 0) | (uv[..., 1] < 0) | (uv[..., 0] >= w) | (uv[..., 1] >= h)
    uv[bad] = -1
    img = cv2.remap(s["img"], uv[..., 0], uv[..., 1], cv2.INTER_LINEAR, borderValue=(0, 0, 0))
    return dict(img=img, x0=x0, y0=y0, mm=mm, valid=~bad)


def view_bounds(s, margin=50.0, max_side=1400.0):
    """Area of the scan that the camera sees on the ground, clipped around the point below the camera."""
    B = s["B"]
    x0, x1 = np.percentile(B[:, 0], [2, 98])
    y0, y1 = np.percentile(B[:, 1], [2, 98])
    cx, cy = s["tbc"][0], s["tbc"][1]
    half = max_side / 2
    return (max(x0 - margin, cx - half), min(x1 + margin, cx + half), max(y0 - margin, cy - half), min(y1 + margin, cy + half))


def depth_in_rect(s, centre, yaw, shrink=15.0, size=(W, L), points=False):
    """Depth points (base frame) inside the block rectangle, shrunk away from the joints (z only, or xyz)."""
    d = s["B"][:, :2] - np.asarray(centre)
    R = Rz(-yaw)[:2, :2]
    local = d @ R.T                                   # x across the block, y along it
    m = (np.abs(local[:, 0]) < size[0] / 2 - shrink) & (np.abs(local[:, 1]) < size[1] / 2 - shrink)
    return s["B"][m] if points else s["B"][m, 2]


def top_plane(pts):
    """Least-squares plane z = a x + b y + c through the top-face points: tilt from horizontal in degrees."""
    A = np.c_[pts[:, 0], pts[:, 1], np.ones(len(pts))]
    (ax, by, _), *_ = np.linalg.lstsq(A, pts[:, 2], rcond=None)
    n = np.array([-ax, -by, 1.0])
    return math.degrees(math.acos(n[2] / np.linalg.norm(n))), n / np.linalg.norm(n)


# ---------------------------------------------------------------- detection
class Detector:
    """Grounding DINO boxes -> SAM 2 masks -> rotated rectangles."""

    def __init__(self, device=None):
        import torch
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor
        from ultralytics import SAM

        self.torch = torch
        self.device = device or ("mps" if torch.backends.mps.is_available() else "cpu")
        name = "IDEA-Research/grounding-dino-tiny"
        self.proc = AutoProcessor.from_pretrained(name)
        self.dino = AutoModelForZeroShotObjectDetection.from_pretrained(name).to(self.device).eval()
        self.sam = SAM(str(WEIGHTS / "sam2.1_b.pt"))

    def boxes(self, img, threshold=0.2):
        from PIL import Image

        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        inputs = self.proc(images=pil, text=PROMPT, return_tensors="pt").to(self.device)
        with self.torch.no_grad():
            out = self.dino(**inputs)
        res = self.proc.post_process_grounded_object_detection(
            out, inputs.input_ids, threshold=threshold, text_threshold=0.2, target_sizes=[pil.size[::-1]])[0]
        return [(list(map(float, b)), float(sc)) for b, sc in zip(res["boxes"].cpu().numpy(), res["scores"].cpu().numpy())]

    def __call__(self, view):
        """Rotated block rectangles in base mm for a top view."""
        img, mm = view["img"], view["mm"]
        boxes = self.boxes(img)
        stone_px = (L * W) / (mm * mm)
        boxes = [(b, sc) for b, sc in boxes if (b[2] - b[0]) * (b[3] - b[1]) < 3.0 * stone_px / 0.5]   # no "whole stack" boxes
        if not boxes:
            return []
        res = self.sam.predict(img, bboxes=[b for b, _ in boxes], device=self.device, verbose=False)[0]
        masks = res.masks.data.cpu().numpy() if res.masks is not None else []
        rects = []
        for (box, score), m in zip(boxes, masks):
            if m.shape != img.shape[:2]:
                m = cv2.resize(m.astype(np.uint8), (img.shape[1], img.shape[0]), interpolation=cv2.INTER_NEAREST)
            r = mask_to_rect(m > 0.5, view, score)
            if r:
                rects.append(r)
        return dedupe(rects)


def mask_to_rect(mask, view, score):
    cs, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cs:
        return None
    c = max(cs, key=cv2.contourArea)
    (cx, cy), (w, h), a = cv2.minAreaRect(c)
    if min(w, h) < 5:
        return None
    mm = view["mm"]
    long_px, short_px = max(w, h), min(w, h)
    # long-axis direction in pixels = in base x, y (row = y, column = x)
    th = math.radians(a if w >= h else a + 90)
    vx, vy = math.cos(th), math.sin(th)
    yaw = math.degrees(math.atan2(-vx, vy))           # 0 = long side along base +y (taught pick orientation)
    yaw = (yaw + 90) % 180 - 90
    poly = cv2.boxPoints(((cx, cy), (w, h), a))
    edge = (poly[:, 0].min() < 3 or poly[:, 1].min() < 3 or poly[:, 0].max() > mask.shape[1] - 4
            or poly[:, 1].max() > mask.shape[0] - 4)
    inside = view["valid"][np.clip(poly[:, 1].astype(int), 0, mask.shape[0] - 1),
                           np.clip(poly[:, 0].astype(int), 0, mask.shape[1] - 1)].all()
    return dict(
        centre=[view["x0"] + cx * mm, view["y0"] + cy * mm], yaw_deg=round(yaw, 2),
        length_mm=round(long_px * mm, 1), width_mm=round(short_px * mm, 1),
        fill=round(cv2.contourArea(c) / (w * h), 3), score=round(score, 3),
        complete=bool(not edge and inside),
        poly_mm=[[view["x0"] + p[0] * mm, view["y0"] + p[1] * mm] for p in poly],
    )


def dedupe(rects, dist=40.0):
    out = []
    for r in sorted(rects, key=lambda r: -r["score"]):
        if all(math.dist(r["centre"], o["centre"]) > dist for o in out):
            out.append(r)
    return out


# ---------------------------------------------------------------- choice and grasp
def camera_spot(centre, yaw, ahead=95.0):
    """Where the wrist camera sits beside the cups (Johan, 28 Nov: stone centre + 95 mm in base x at yaw 0)."""
    v = Rz(yaw) @ np.array([ahead, 0.0, 0.0])
    return np.asarray(centre) + v[:2]


PITCH = 78.0                           # block height = layer pitch on the stack, mm


def place_in_layers(rects, s, z_render, far_depth=True):
    """Each block's height from how big it looks in the top view rendered at z_render: a block one layer
    (78 mm) lower looks about 7 % smaller (it is farther from the camera). Heights are snapped to layers of
    78 mm below the highest layer found, and the outline is moved along the camera rays to that height.
    Independent of the ToF depth, which reads bright tops 20-80 mm high in a far scan (used only to cross-check
    the order). Adds layer (0 = top), z_layer, z_far (depth, biased) and poly_view (outline as drawn)."""
    c, cz = s["tbc"][:2], float(s["tbc"][2])
    H_r = cz - z_render
    for r in rects:
        scale = (r["length_mm"] + r["width_mm"]) / (L + W)
        r["z_size"] = round(cz - H_r / scale, 1)
        zf = depth_in_rect(s, r["centre"], r["yaw_deg"]) if far_depth else []
        r["z_far"] = round(float(np.median(zf)), 1) if len(zf) >= 15 else None
    good = sorted((r["z_size"] for r in rects if r["complete"]), reverse=True)
    if not good:
        good = sorted((r["z_size"] for r in rects), reverse=True)
    top = [good[0]]                    # highest cluster: values within half a pitch of the highest one
    for z in good[1:]:
        if top[-1] - z < PITCH / 2:
            top.append(z)
        else:
            break
    z0 = float(np.median(top))
    for r in rects:
        layer = max(0, int(round((z0 - r["z_size"]) / PITCH)))
        z_layer = z0 - PITCH * layer
        k = (cz - z_layer) / H_r       # rays: view plane -> the block's own height
        move = lambda q: [float(c[0] + (q[0] - c[0]) * k), float(c[1] + (q[1] - c[1]) * k)]
        r["poly_view"] = r["poly_mm"]
        r.update(layer=layer, z_layer=round(z_layer, 1), centre=move(r["centre"]),
                 poly_mm=[move(q) for q in r["poly_mm"]],
                 length_mm=round(r["length_mm"] * k, 1), width_mm=round(r["width_mm"] * k, 1))
    # second opinion from the far depth. Its error differs per layer (bright top layer reads 50-80 mm high,
    # lower layers 0-45), so it can only say "top layer or lower", not which lower layer.
    top_d = [r["z_far"] for r in rects if r["layer"] == 0 and r["z_far"] is not None]
    d0 = float(np.median(top_d)) if top_d else None
    for r in rects:
        lower = None if d0 is None or r["z_far"] is None else bool(r["z_far"] < d0 - PITCH / 2)
        r["layer_depth"] = None if lower is None else (">=1" if lower else "0")
        r["layer_sure"] = lower is None or lower == (r["layer"] > 0)
        r["layer_hi"] = r["layer"] if r["layer_sure"] else 0          # unclear: others treat it as top layer
    return z0


def grown(r, by):
    return cv2.boxPoints(((float(r["centre"][0]), float(r["centre"][1])), (W + 2 * by, L + 2 * by),
                          -float(r["yaw_deg"]))).astype(np.float32)


def check(r, all_rects, a, scan=None, layer_z=None):
    why = []
    if not r["complete"]:
        why.append("cut by the edge of the view")
    if abs(r["length_mm"] - L) > a.size_tol_long or abs(r["width_mm"] - W) > a.size_tol_short:
        why.append(f"size {r['length_mm']:.0f} x {r['width_mm']:.0f} mm is not a 195 x 95 block")
    if r["fill"] < 0.85:
        why.append(f"outline not rectangular (fill {r['fill']:.2f})")
    if abs(r["yaw_deg"]) > a.max_yaw:
        why.append(f"turned {r['yaw_deg']:+.0f} deg, more than {a.max_yaw:g} from the taught pick orientation")
    cam = camera_spot(r["centre"], r["yaw_deg"])
    my_layer = r.get("layer", 0)
    if not r.get("layer_sure", True):
        why.append(f"layer unclear: size says layer {r['layer']}, depth says layer {r['layer_depth']}")
    for o in all_rects:
        if o is r or o.get("layer_hi", o.get("layer", 0)) >= my_layer:
            continue
        area, _ = cv2.intersectConvexConvex(grown(r, a.clearance), np.array(o["poly_mm"], np.float32))
        if area > 1.0:
            why.append(f"a block one layer higher is within {a.clearance:g} mm (gripper / camera would hit it)")
            break
    for o in all_rects:
        if o is r or o.get("layer_hi", o.get("layer", 0)) > my_layer:      # lower blocks are out of the camera's way
            continue
        loc = Rz(-o["yaw_deg"])[:2, :2] @ (cam - np.asarray(o["centre"]))
        if abs(loc[0]) < W / 2 + 10 and abs(loc[1]) < L / 2 + 10:
            why.append("another block lies where the camera goes (lens would touch it)")
            break
    if scan is not None and layer_z is not None:
        near = scan["B"][np.linalg.norm(scan["B"][:, :2] - cam, axis=1) < 35, 2]
        if len(near) > 20 and np.percentile(near, 80) > layer_z - 25:
            why.append("depth: something at block height under the camera")
        d = scan["B"][:, :2] - np.asarray(r["centre"])
        loc = d @ Rz(-r["yaw_deg"])[:2, :2].T
        ring = ((np.abs(loc[:, 0]) < W / 2 + a.clearance) & (np.abs(loc[:, 1]) < L / 2 + a.clearance)
                & ~((np.abs(loc[:, 0]) < W / 2 + 8) & (np.abs(loc[:, 1]) < L / 2 + 8)))
        zr = scan["B"][ring, 2]
        if len(zr) > 30 and np.mean(zr > layer_z + PITCH / 2) > 0.05:
            why.append(f"depth: something about one layer higher within {a.clearance:g} mm of the block")
    return why


def grasp_pose(centre, yaw, top_z, a, q_taught):
    """Tool0 pose for this block. Height from the block's own top (3D, close scan):
    lips touch at  z_contact = top + lip length (flange face -> uncompressed lip),
    pressed        z_pressed = z_contact - press (part of the 10 mm rubber bellows)."""
    off = Rz(yaw) @ np.array([a.cup_offset[0], a.cup_offset[1], 0.0])
    tx, ty = centre[0] - off[0], centre[1] - off[1]
    if a.pressed_z is not None:                      # old way: taught pressed height, shifted by the layer
        zp = a.pressed_z + (top_z - a.layer_z)
        zc = zp + a.press
    else:
        zc = top_z + a.depth_bias + a.lip_length
        zp = zc - a.press
    q = R_to_quat(Rz(yaw) @ quat_to_R(q_taught))
    return dict(x=round(float(tx), 1), y=round(float(ty), 1), z_contact=round(float(zc), 1),
                z_pressed=round(float(zp), 1), q=[round(float(v), 6) for v in q])


def cup_fit(length_mm, width_mm, a):
    """How far the cup pair may sit off the block centre and still have both lips fully on the top face.
    Two cups of a.cup_diameter, a.cup_spacing apart centre to centre, in a row along the block's long side."""
    along = (length_mm - (a.cup_spacing + a.cup_diameter)) / 2
    across = (width_mm - a.cup_diameter) / 2
    return round(along, 1), round(across, 1)


def cup_centres(centre, yaw, a):
    v = Rz(yaw) @ np.array([0.0, a.cup_spacing / 2, 0.0])
    c = np.asarray(centre, float)
    return [c - v[:2], c + v[:2]]


def approach(g, a, conf):
    """Straight-down approach, as in Johan's grab: speeds in mm/s."""
    from paving.robot.base import Pose

    q = tuple(g["q"])
    P = lambda z: Pose(g["x"], g["y"], z, q, tuple(conf))
    zc, zp = g["z_contact"], g["z_pressed"]
    return [("over the block", P(a.over_z), 30), ("150 above the lips' touch", P(zc + 150), 30),
            ("20 above the touch", P(zc + 20), 15), ("lips touch the block", P(zc), 5),
            (f"pressed {zc - zp:.0f} mm into the rubber", P(zp), 3), ("SUCTION ON", None, 0),
            ("lift 40", P(zp + 40), 20), ("carry height", P(a.carry_z), 20)]


# ---------------------------------------------------------------- drawing
def draw(view, rects, chosen=None, reasons=None, grasp=None, title=""):
    img = view["img"].copy()
    mm, x0, y0 = view["mm"], view["x0"], view["y0"]
    to_px = lambda p: (int(round((p[0] - x0) / mm)), int(round((p[1] - y0) / mm)))
    for i, r in enumerate(rects):
        ok = not (reasons or {}).get(i)
        col = (0, 220, 0) if r is chosen else ((0, 200, 255) if ok else (0, 0, 255))
        poly = r.get("poly_view", r["poly_mm"])
        pts = np.array([to_px(p) for p in poly], np.int32)
        cv2.polylines(img, [pts], True, col, 3 if r is chosen else 2)
        label = str(i) + (f" L{r['layer']}" if "layer" in r else "")
        cv2.putText(img, label, tuple(pts.mean(axis=0).astype(int)), cv2.FONT_HERSHEY_SIMPLEX, 0.5 / max(mm, 0.5), col, 2, cv2.LINE_AA)
    if chosen is not None and "poly_view" not in chosen:
        c = np.asarray(chosen["centre"])
        v = Rz(chosen["yaw_deg"]) @ np.array([0.0, L / 2, 0])
        cv2.line(img, to_px(c - v[:2]), to_px(c + v[:2]), (0, 220, 0), 1)
        cv2.circle(img, to_px(camera_spot(c, chosen["yaw_deg"])), int(35 / mm), (255, 0, 255), 2)
    if grasp is not None:
        cv2.drawMarker(img, to_px((grasp["x"], grasp["y"])), (255, 255, 0), cv2.MARKER_CROSS, int(30 / mm), 2)
        for cc in grasp.get("cups", []):
            cv2.circle(img, to_px(cc), int(grasp["cup_r"] / mm), (255, 255, 0), 2)
    cv2.rectangle(img, (0, 0), (img.shape[1], 30), (0, 0, 0), -1)
    cv2.putText(img, title, (8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    return img


# ---------------------------------------------------------------- live camera (robot laptop only)
def live_scan(robot, out, label, grabber=None):
    """Take a shot with the team's capture tool (saved with the robot pose), then load it."""
    from paving.capture import capture, grab_o3r

    time.sleep(1.0)                                   # let the arm settle
    shot = capture(robot, Path(out) / "captures", label, "pick_pipeline", grabber or (lambda d: grab_o3r(d, "192.168.0.69")))
    print(f"   shot saved: {shot}")
    return load_capture(shot)


def live_box_fake():
    """FakeRobot checked against the workspace box that was live on the controller on 28 Nov
    (X -1100..850, Y -1000..400, Z -300..900, from the configuration audit), not the .mod file defaults
    (Z >= 50), which would refuse every pressed height on the stack. NOTE: after a module (re)load the
    controller is back on the file defaults until the limits are set again (robot.set_limits)."""
    from paving.robot import FakeRobot
    from paving.robot.base import RobotError

    box = {"x": (-1100.0, 850.0), "y": (-1000.0, 400.0), "z": (-300.0, 900.0)}

    class LiveBoxFake(FakeRobot):
        def move(self, target, speed=50.0, linear=True, timeout=60.0):
            for ax, (lo, hi) in box.items():
                if not lo <= getattr(target, ax) <= hi:
                    raise RobotError(f"target outside the live workspace box ({ax} = {getattr(target, ax):.0f})")
            self._say(f"MoveL to ({target.x:.1f}, {target.y:.1f}, {target.z:.1f}) at {speed:g} mm/s")
            self.log.append(("move", target, speed, linear))
            self._pose = target

    return LiveBoxFake(time_scale=0.0, verbose=False)


def replay_grabber(tag):
    """Fake camera for --live --fake: writes a capture shot from one of Johan's saved scans, in the
    exact files the real camera writes (colour jpg + O3R XYZ / distance arrays in the user frame)."""
    S = np.load(f"{tag}.npz")
    img = cv2.imread(f"{tag}.png")
    xyz = colour_to_user_frame(S["P"]).astype(np.float32).reshape(-1, 1, 3)

    def grab(shot):
        cv2.imwrite(str(shot / f"{WRIST_2D}_rgb.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
        np.save(shot / f"{WRIST_3D}_xyz.npy", xyz)
        np.save(shot / f"{WRIST_3D}_distance.npy", np.linalg.norm(xyz, axis=2).astype(np.float32))
        return [f"{WRIST_2D}_rgb.jpg", f"{WRIST_3D}_xyz.npy", f"{WRIST_3D}_distance.npy"]
    return grab, S["tool"], S["q"]


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--far", type=Path, help="saved far scan: capture shot folder, or Johan scan tag (path without .npz/.png)")
    src.add_argument("--live", action="store_true", help="take the scans with the robot camera")
    ap.add_argument("--close", type=Path, help="saved close scan (capture folder or scan tag); live mode takes it itself")
    ap.add_argument("--sim", action="store_true", help="run the approach in the simulator")
    ap.add_argument("--real", action="store_true", help="run on the real robot, asking before every move")
    ap.add_argument("--fake", action="store_true",
                    help="with --live: fake robot + fake camera replaying --replay-far / --replay-close, "
                         "through the real capture code (no hardware)")
    ap.add_argument("--replay-far", type=Path, default=REPO / "data/johan-handeye/scan1")
    ap.add_argument("--replay-close", type=Path, default=REPO / "data/johan-handeye/scan2")
    ap.add_argument("--layer-z", type=float, default=-164.0,
                    help="expected stack top z: far-scan top view and the height when there is no close scan")
    ap.add_argument("--lip-length", type=float, default=71.5,
                    help="tool0 (flange centre) straight down to the uncompressed cup lip, mm. Measured by Vlad, 28 Nov: "
                         "the L-bracket's upright is 65 mm = flange diameter, so the cup plate is 32.5 mm below the "
                         "flange centre; cup 39 mm from its mount to the lip")
    ap.add_argument("--depth-bias", type=float, default=-22.5,
                    help="added to the block top read from the close depth scan, mm. -22.5 makes the 28 Nov hand-taught "
                         "press come out right (tool z -119 pressed 4 mm on a top read at -164): the camera reads the "
                         "top about 22 mm too high, or the lip length is off. CHECK by touching a block once")
    ap.add_argument("--press", type=float, default=4.0, help="mm pushed into the 10 mm rubber bellows after touch")
    ap.add_argument("--cup-spacing", type=float, default=135.0, help="cup centre to centre, mm (measured)")
    ap.add_argument("--cup-diameter", type=float, default=55.0, help="cup lip diameter, mm (measured)")
    ap.add_argument("--pressed-z", type=float, default=None,
                    help="old way: taught tool z pressed on --layer-z, shifted by the measured top (overrides lip length)")
    ap.add_argument("--cup-offset", type=float, nargs=2, default=(30.0, 0.0), metavar=("ACROSS", "ALONG"),
                    help="cup-pair centre minus tool0 in the block frame at yaw 0, mm. Measured by Vlad, 28 Nov: cup plate "
                         "192 mm long, both cups (55 mm, 135 apart) pushed to its ends and against the upright that "
                         "sits on the flange, so ACROSS = upright thickness + 27.5 (about 30) and ALONG = 0 (bracket "
                         "checked centred on the flange). The old +10 along was a hand-placement record, and the "
                         "28 Nov camera grab that used it landed off-centre along the block")
    ap.add_argument("--max-yaw", type=float, default=30.0, help="largest wrist turn from the taught orientation")
    ap.add_argument("--max-tilt", type=float, default=4.0, help="largest tilt of the block top, deg")
    ap.add_argument("--clearance", type=float, default=60.0,
                    help="no block one layer higher within this distance of the block's outline, mm")
    ap.add_argument("--size-tol-long", type=float, default=22.0)
    ap.add_argument("--size-tol-short", type=float, default=15.0)
    ap.add_argument("--over-z", type=float, default=390.0)
    ap.add_argument("--carry-z", type=float, default=150.0)
    ap.add_argument("--pick", type=int, help="take this candidate number instead of the best one")
    ap.add_argument("--force", action="store_true", help="offline/sim only: report failed checks but go on")
    ap.add_argument("--out", type=Path, default=OUT / time.strftime("%Y%m%d-%H%M%S"))
    a = ap.parse_args()
    if a.real and not a.live:
        ap.error("--real needs --live (fresh scans of the stack as it is now)")
    if a.fake and (a.real or a.sim or not a.live):
        ap.error("--fake goes with --live only")
    a.out.mkdir(parents=True, exist_ok=True)
    log = {"args": {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(a).items()}}
    P = json.loads(POSITIONS.read_text())
    taught = P["row_pick"]

    robot = None
    if a.live or a.sim:
        from paving.robot import connect
        from paving.robot.sim import SimRobot

        if a.fake:
            robot = live_box_fake()
        elif a.sim and not a.real:
            robot = SimRobot(time_scale=0.1, state_file=a.out / "sim_state.json", reset=True)
        else:
            robot = connect()
    grabber = None

    def say(t):
        print(time.strftime("%H:%M:%S"), t, flush=True)
        log.setdefault("steps", []).append(t)

    def move(name, pose, speed):
        if robot is None:
            return
        if a.real:
            st = robot.state()
            if not st.ready_to_move:
                raise SystemExit(f"STOP: robot not ready ({st.ctrl_state}, rapid running {st.rapid_running})")
            if input(f"   move: {name} -> ({pose.x:.0f}, {pose.y:.0f}, {pose.z:.0f}) at {speed} mm/s. Type y: ").strip() != "y":
                raise SystemExit("STOP: operator said no")
        robot.move(pose, speed=speed, linear=True, timeout=300)
        p = robot.pose()
        say(f"   {name}: tool at ({p.x:.0f}, {p.y:.0f}, {p.z:.0f})")

    det = Detector()

    # 1-3: far scan, detect everything, choose
    if a.live:
        from paving.robot.base import Pose
        if a.fake:
            grabber, tool, q = replay_grabber(a.replay_far)
            robot.move(Pose(*map(float, tool), tuple(map(float, q))))
            say(f"fake: arm put at the replayed far scan pose ({tool[0]:.0f}, {tool[1]:.0f}, {tool[2]:.0f})")
        else:
            if a.real and input("   move to grab_start (joint move)? Type y: ").strip() != "y":
                raise SystemExit("STOP: operator said no")
            robot.move_joints(P["grab_start"]["joints"], speed=60)
        far = live_scan(robot, a.out, "stack_far", grabber)
    else:
        far = load_scan(a.far)
    x0, x1, y0, y1 = view_bounds(far)
    fv = top_view(far, a.layer_z, x0, x1, y0, y1, 1.0)
    t = time.time()
    rects = det(fv)
    z0 = place_in_layers(rects, far, a.layer_z)
    n_layers = 1 + max((r["layer"] for r in rects), default=0)
    say(f"far scan: {len(rects)} blocks found in {time.time() - t:.1f} s (view x {x0:.0f}..{x1:.0f}, y {y0:.0f}..{y1:.0f}); "
        f"{n_layers} layer(s), top layer at about z {z0:.0f} by block size")
    reasons = {i: check(r, rects, a) for i, r in enumerate(rects)}
    for i, r in enumerate(rects):
        say(f"  [{i}] layer {r['layer']}{'' if r['layer_sure'] else '?'} (z {r['z_layer']:.0f}; depth read {r['z_far']}) centre ({r['centre'][0]:.0f}, "
            f"{r['centre'][1]:.0f}) yaw {r['yaw_deg']:+.1f} size {r['length_mm']:.0f} x {r['width_mm']:.0f} "
            f"score {r['score']:.2f}: " + ("; ".join(reasons[i]) or "OK"))
    ok = [i for i in reasons if not reasons[i]]
    if a.pick is not None:
        ci = a.pick
    elif ok:
        # prefer the most confident, least turned block; then the one nearest the robot (shorter reach)
        ci = min(ok, key=lambda i: (rects[i]["layer"], -round(rects[i]["score"], 1), abs(rects[i]["yaw_deg"]),
                                    math.hypot(*rects[i]["centre"])))
    else:
        cv2.imwrite(str(a.out / "far.jpg"), draw(fv, rects, None, reasons, title="far scan: no block can be gripped"))
        raise SystemExit("STOP: no block passes the checks (see far.jpg)")
    chosen = rects[ci]
    cv2.imwrite(str(a.out / "far.jpg"), draw(fv, rects, chosen, reasons, title=f"far scan: {len(rects)} found, chose [{ci}]"))
    say(f"chose [{ci}] at ({chosen['centre'][0]:.0f}, {chosen['centre'][1]:.0f}), yaw {chosen['yaw_deg']:+.1f}")
    log.update(far={"blocks": rects, "reasons": reasons, "chosen": ci})

    # 4: close scan over the chosen block, refine centre / angle, measure height
    if a.live:
        look = grasp_pose(chosen["centre"], chosen["yaw_deg"], a.layer_z, a, taught["q"])
        from paving.robot.base import Pose
        move("close look", Pose(chosen["centre"][0] - 125, chosen["centre"][1] + 18, a.over_z, tuple(look["q"]), tuple(taught["conf"])), 40)
        if a.fake:
            grabber, tool, q = replay_grabber(a.replay_close)
            p = robot.pose()
            robot.move(Pose(*map(float, tool), tuple(map(float, q))))
            say(f"fake: arm snapped to the replayed close scan pose, {math.dist((p.x, p.y, p.z), tool):.0f} mm from the commanded look pose")
        close = live_scan(robot, a.out, "stack_close", grabber)
    elif a.close:
        close = load_scan(a.close)
    else:
        close = None
    top_z, final = chosen.get("z_layer", a.layer_z), chosen
    if close is not None:
        zs = depth_in_rect(close, chosen["centre"], chosen["yaw_deg"])
        if len(zs) < 30:
            raise SystemExit("STOP: no depth on the block in the close scan")
        top_z, spread = float(np.median(zs)), float(np.subtract(*np.percentile(zs, [90, 10])))
        cx, cy = chosen["centre"]
        cv_ = top_view(close, top_z, cx - 200, cx + 200, cy - 220, cy + 220, 0.5)
        near = det(cv_)
        if not near:
            raise SystemExit("STOP: the close scan finds no block")
        final = min(near, key=lambda r: math.dist(r["centre"], chosen["centre"]))
        shift = math.dist(final["centre"], chosen["centre"])
        zs = depth_in_rect(close, final["centre"], final["yaw_deg"])
        top_z, spread = float(np.median(zs)), float(np.subtract(*np.percentile(zs, [90, 10])))

        for r in near:                                   # close depth is accurate: layer from the 78 mm block height
            z = depth_in_rect(close, r["centre"], r["yaw_deg"])
            r["z_close"] = float(np.median(z)) if len(z) > 30 else None
            r["layer"] = 0 if r["z_close"] is None else int(round((top_z - r["z_close"]) / PITCH))
            r["layer_hi"], r["layer_sure"] = r["layer"], True
        near = [r for r in near if r is final or (r["z_close"] is not None and r["layer"] >= -1)]
        why = check(final, near, a, close, top_z)
        tilt, normal = top_plane(depth_in_rect(close, final["centre"], final["yaw_deg"], points=True))
        say(f"block top in 3D (robot base, mm): centre ({final['centre'][0]:.1f}, {final['centre'][1]:.1f}, {top_z:.1f}), "
            f"long side turned {final['yaw_deg']:+.1f} deg, top tilted {tilt:.1f} deg from level")
        if tilt > a.max_tilt:
            why.append(f"top tilted {tilt:.1f} deg (> {a.max_tilt:g}): cups would not seal on a straight-down approach")
        say(f"close scan: centre ({final['centre'][0]:.1f}, {final['centre'][1]:.1f}), yaw {final['yaw_deg']:+.2f}, "
            f"size {final['length_mm']:.0f} x {final['width_mm']:.0f}, top z {top_z:.1f} (spread {spread:.1f} mm, "
            f"{len(zs)} points), shift from far {shift:.0f} mm")
        g = grasp_pose(final["centre"], final["yaw_deg"], top_z, a, taught["q"])
        g.update(cups=cup_centres(final["centre"], final["yaw_deg"], a), cup_r=a.cup_diameter / 2)
        cv2.imwrite(str(a.out / "close.jpg"), draw(cv_, near, final, {i: [] for i in range(len(near))}, g,
                                                     title=f"close scan 0.5 mm/px: top z {top_z:.0f}, shift {shift:.0f} mm"))
        log.update(close={"block": final, "top_z": top_z, "spread": spread, "shift_mm": shift, "tilt_deg": tilt,
                          "checks": why})
        stop = []
        if shift > 40:
            stop.append(f"close block {shift:.0f} mm from the far one")
        if spread > 12:
            stop.append(f"top not flat ({spread:.0f} mm spread)")
        if abs(top_z - a.layer_z) > 80:
            stop.append(f"top z {top_z:.0f} is more than one layer from {a.layer_z:.0f}: re-teach the pressed height")
        stop += why
        if stop and a.force and not a.real:
            say("WOULD STOP (ignored with --force, offline/sim only): " + "; ".join(stop))
            stop = []
        if stop:
            json.dump(log, open(a.out / "log.json", "w"), indent=1, default=float)
            raise SystemExit("STOP before gripping: " + "; ".join(stop))

    # 5-6: gripper pose and straight approach
    g = grasp_pose(final["centre"], final["yaw_deg"], top_z, a, taught["q"])
    log["grasp"] = g
    along, across = cup_fit(final["length_mm"], final["width_mm"], a)
    g["cup_margin_mm"] = {"along": along, "across": across}
    say(f"grip: tool0 ({g['x']:.1f}, {g['y']:.1f}), lips touch at z {g['z_contact']:.1f} (block top read {top_z:.1f}, "
        f"{a.depth_bias:+g} depth correction, + lip {a.lip_length:g}), pressed z {g['z_pressed']:.1f}, "
        f"wrist turned {final['yaw_deg']:+.1f} deg")
    say(f"cups ({a.cup_spacing:g} mm apart, {a.cup_diameter:g} mm lips) stay on the block if the grip is off centre by at most "
        f"{along:.1f} mm along / {across:.1f} mm across")
    if along < 5:
        say(f"   WARNING: only {along:.1f} mm along the block: an error in --cup-offset ALONG larger than that puts a lip "
            "over the end of the block (28 Nov: about 10 mm off). Measure the cup offset before a real grip")
    moves = approach(g, a, taught["conf"])
    log["moves"] = [(n, None if p is None else [p.x, p.y, p.z, list(p.q)], s) for n, p, s in moves]
    if robot is None:
        for n, p, s in moves:
            say(f"   would {n}" + ("" if p is None else f": ({p.x:.0f}, {p.y:.0f}, {p.z:.0f}) at {s} mm/s"))
    else:
        if a.sim:
            s = robot._load()
            s["joints"] = P["grab_start"]["joints"]
            # the simulator keeps a block at the tool point that grips it (centre minus the cup offset)
            s["blocks"] = []
            for i, r in enumerate(rects):
                bb = final if math.dist(r["centre"], chosen["centre"]) < 1 else r
                tool = grasp_pose(bb["centre"], bb["yaw_deg"], top_z, a, taught["q"])
                s["blocks"].append({"id": f"det{i}", "x": tool["x"], "y": tool["y"], "top": float(g["z_contact"]),
                                    "yaw": 90.0 + bb["yaw_deg"], "held": False})
            robot._save(s)
        for n, p, s in moves:
            if p is None:
                robot.vacuum(True)
                time.sleep(0.5 if a.sim else 2.5)
                say("   suction on")
            else:
                move(n, p, s)
        if a.sim:
            held = [b for b in robot._load()["blocks"] if b["held"]]
            say(f"simulator: holding {[b['id'] for b in held] or 'nothing'}")
            log["sim_held"] = [b["id"] for b in held]
    json.dump(log, open(a.out / "log.json", "w"), indent=1, default=float)
    say(f"saved {a.out}")


if __name__ == "__main__":
    main()
