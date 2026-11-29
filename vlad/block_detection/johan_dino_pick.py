#!/usr/bin/env python3
"""Johan's stack picker (src/paving/stack.py) with Grounding DINO boxes as the stone finder. No SAM: fast enough
for a live pick (one DINO pass on a top view, then Johan's edge fit and depth checks).

Per wrist shot (RGB + depth + robot pose):
  1. top layer height from depth (pile_depth_first.regions: largest stone-sized flat area at the highest level)
  2. top view of the picture on that height (1 mm per pixel), DINO boxes on it -> stone seeds (centre, long side x/y)
  3. Johan's stack.examine on every seed: depth median -> layer, fit_outline (195 x 95 edge template, +-6 deg) ->
     exact centre and angle, check_grip -> flat, complete, nothing higher beside it, camera housing has room
     (both wrist options, 0 / 180 deg)
  4. both suction cups need flat depth under them (the cup check from pile_model.qualify)
  5. choice: highest layer, then the stone closest to the robot (Johan, 29 Nov: never reach across the pile)
  6. pick pose = stack.pick_pose (taught row_pick orientation turned by the stone angle, pressed height from the
     touched reference plus whole layers)
Johan's own far_candidates (outline peaks without DINO) run too, for comparison (grey in the picture).

    vlad/.venv/bin/python vlad/block_detection/johan_dino_pick.py --handeye HANDEYE.json --out DIR SHOT [SHOT ...]
SHOT = capture folder (meta.json, port0_O3R222_rgb.jpg, port2_O3R222_xyz.npy, port2_O3R222_distance.npy).
HANDEYE must be the calibration the shot was taken with (meta.json handeye.sha1). Nothing moves.
"""
import argparse
import hashlib
import json
import math
import sys
import time
from dataclasses import asdict
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from src.paving import pile_depth_first, pile_model, stack  # noqa: E402
from src.paving.robot import Pose  # noqa: E402

L, W = stack.L, stack.W
CUP_D, CUP_SPACING = 55.0, 135.0
ANY_HANDEYE = False
CAMERA_ROOM = None
PRESS_BELOW_TOP = 45.0          # Johan's site numbers: pressed_z -119 for a layer top read at -164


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


def load_shot(folder: Path, handeye: Path):
    if folder.suffix == ".npz":                       # run2 recording: <name>.npz + .png + .camera.json (calibration inside)
        rec = json.loads(folder.with_suffix(".camera.json").read_text())
        with np.load(folder) as z:
            return stack.make_scan(cv2.imread(str(folder.with_suffix(".png"))), z["P"], z["tool"], z["q"],
                                   rec["calibration"], f"{folder.parent.name}_{folder.stem}")
    meta = json.loads((folder / "meta.json").read_text())
    raw = handeye.read_bytes()
    want = (meta.get("handeye") or {}).get("sha1")
    if want and hashlib.sha1(raw).hexdigest()[:12] != want and not ANY_HANDEYE:
        raise SystemExit(f"{folder.name}: taken with hand-eye {want}, not {handeye} - wrong calibration for this shot")
    p = meta["robot_before"]["pose"]
    img = cv2.imread(str(folder / "port0_O3R222_rgb.jpg"))
    P = stack.colour_points(np.load(folder / "port2_O3R222_xyz.npy"), np.load(folder / "port2_O3R222_distance.npy"))
    return stack.make_scan(img, P, [p["x"], p["y"], p["z"]], p["q"], json.loads(raw), folder.name)


def level(scan, up):
    """Turn the scan about the camera so the depth "up" (largest plane normal) is base z. The pile is horizontal;
    a camera mount that moved against the hand-eye file makes every flat stone read 4-9 deg tilted (28 Nov)."""
    u = np.asarray(up, float) / np.linalg.norm(up)
    v, c = np.cross(u, [0, 0, 1.0]), float(u[2])
    if np.linalg.norm(v) < 1e-9:
        return scan, 0.0
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    R = np.eye(3) + vx + vx @ vx / (1 + c)
    scan.B = (scan.B - scan.tbc) @ R.T + scan.tbc
    scan.Rbc = R @ scan.Rbc
    return scan, math.degrees(math.acos(min(1.0, c)))


def seeds_from_dino(dino, scan, top_z):
    raw = vars(scan)
    view = pile_model.top_view(raw, top_z, *pile_model.view_bounds(raw), 1.0)
    out = []
    for (x0, y0, x1, y1), score in dino.boxes(view["img"], 0.2):
        w, h = x1 - x0, y1 - y0                       # mm (1 mm per pixel); axis-aligned box of a turned stone
        if not (70 <= min(w, h) <= 170 and 150 <= max(w, h) <= 270):
            continue                                  # not one stone (half, pair, whole stack)
        cx, cy = view["x0"] + (x0 + x1) / 2, view["y0"] + (y0 + y1) / 2
        out.append(dict(x=cx, y=cy, angle=0.0, long_y=h >= w, score=score, box=[view["x0"] + x0, view["y0"] + y0,
                                                                              view["x0"] + x1, view["y0"] + y1]))
    kept = []
    for d in sorted(out, key=lambda d: -d["score"]):
        if all(math.hypot(d["x"] - k["x"], d["y"] - k["y"]) > 60 for k in kept):
            kept.append(d)
    return kept, view


def cups_ok(scan, st):
    yaw = st.angle if st.long_y else st.angle + 90
    for off in (-CUP_SPACING / 2, CUP_SPACING / 2):
        c = np.array([st.x, st.y]) + stack.rz(yaw, (0, off))
        pts = scan.B[np.linalg.norm(scan.B[:, :2] - c, axis=1) <= CUP_D / 2]
        if len(pts) < 30 or np.percentile(np.abs(pts[:, 2] - st.top_z), 75) > 12:
            return False
    return True


def project(scan, P):
    pc = (np.atleast_2d(np.asarray(P, float)) - scan.tbc) @ scan.Rbc
    uv = cv2.fisheye.projectPoints(pc.reshape(-1, 1, 3), np.zeros(3), np.zeros(3), scan.K, scan.D)[0].reshape(-1, 2)
    return uv, pc[:, 2] > 0


def rect(cx, cy, size, angle):
    return cv2.boxPoints(((cx, cy), size, angle))


def draw(scan, view, seeds, johan, stones, chosen, s, path):
    img = scan.img.copy()
    top = view["img"].copy()
    tx = lambda P: ((np.asarray(P)[:, :2] - [view["x0"], view["y0"]]) / view["mm"]).astype(np.int32)

    def poly(P3, col, t):
        uv, ok = project(scan, P3)
        if ok.all():
            cv2.polylines(img, [uv.astype(np.int32)], True, col, t, cv2.LINE_AA)
        cv2.polylines(top, [tx(P3)], True, col, t, cv2.LINE_AA)

    for d in seeds:                                   # DINO boxes (top view only)
        b = d["box"]
        cv2.rectangle(top, tuple(tx([[b[0], b[1]]])[0]), tuple(tx([[b[2], b[3]]])[0]), (0, 230, 255), 1)
    for st in johan:                                  # Johan's outline-only candidates
        size = (W, L) if st.long_y else (L, W)
        z = st.top_z if np.isfinite(st.top_z) else s["layer_top_z"]
        poly(np.c_[rect(st.x, st.y, size, st.angle), np.full(4, z)], (150, 150, 150), 1)
    for i, st in enumerate(stones):
        size = (W, L) if st.long_y else (L, W)
        z = st.top_z if np.isfinite(st.top_z) else s["layer_top_z"]
        col = (0, 220, 0) if st is chosen else ((0, 200, 255) if st.ok else (0, 90, 255))
        P3 = np.c_[rect(st.x, st.y, size, st.angle), np.full(4, z)]
        poly(P3, col, 3 if st is chosen else 2)
        c = P3.mean(0)
        uv, ok = project(scan, c)
        if ok[0]:
            cv2.putText(img, str(i), tuple(uv[0].astype(int) - [8, -8]), cv2.FONT_HERSHEY_SIMPLEX, 0.8, col, 2)
        cv2.putText(top, str(i), tuple(tx(c[None])[0] - [8, -8]), cv2.FONT_HERSHEY_SIMPLEX, 0.8, col, 2)
    if chosen is not None:
        st, yaw = chosen, chosen.yaw
        z = st.top_z
        ring = np.c_[np.cos(np.linspace(0, 2 * np.pi, 40)), np.sin(np.linspace(0, 2 * np.pi, 40))] * CUP_D / 2
        for off in (-CUP_SPACING / 2, CUP_SPACING / 2):          # suction cups on the stone top
            c = np.array([st.x, st.y]) + stack.rz(yaw, (0, off))
            poly(np.c_[ring + c, np.full(40, z)], (255, 0, 255), 2)
        tool = stack.tool_xy((st.x, st.y), yaw, s)                # flange over the ground
        cam = stack.camera_xy(tool, yaw, scan.cam_in_tool)        # camera housing at the pressed pose
        poly(np.c_[rect(*cam, (80, 80), yaw), np.full(4, z)], (255, 255, 0), 2)
        for P3, col in (([*tool, z], (255, 0, 255)), ([*cam, z], (255, 255, 0))):
            uv, ok = project(scan, P3)
            if ok[0]:
                cv2.circle(img, tuple(uv[0].astype(int)), 6, col, -1)
            cv2.circle(top, tuple(tx(np.array([P3]))[0]), 6, col, -1)
    h = img.shape[0]
    top = cv2.resize(top, (int(top.shape[1] * h / top.shape[0]), h))
    cv2.imwrite(str(path), np.hstack([img, top]))


def run(folder, dino, handeye, out, do_level=True):
    t0 = time.time()
    scan = load_shot(folder, handeye)
    regs, up = pile_depth_first.regions(scan)
    tilt_fix = 0.0
    if do_level and up is not None:
        scan, tilt_fix = level(scan, up)
        regs, _ = pile_depth_first.regions(scan)
    top_z = regs[0]["z"] if regs else float(np.percentile(scan.B[:, 2], 95))
    s = stack.site()
    s.update(layer_top_z=top_z, pressed_z=top_z + PRESS_BELOW_TOP)
    if CAMERA_ROOM is not None:
        s["camera_room_mm"] = CAMERA_ROOM
    t1 = time.time()
    seeds, view = seeds_from_dino(dino, scan, top_z)
    t2 = time.time()
    stones = []
    for d in seeds:
        st = stack.examine(scan, d, s, allow_flip=True)
        st.checks["dino_score"] = round(d["score"], 2)
        if st.ok and not cups_ok(scan, st):
            st.ok, st.reason = False, "missing or uneven depth at a suction cup"
        if all(math.hypot(st.x - o.x, st.y - o.y) > 60 for o in stones):     # two boxes fitted onto one stone
            stones.append(st)
    t3 = time.time()
    johan = [stack.examine(scan, c, s, allow_flip=True) for c in stack.far_candidates(scan, top_z)]
    good = [st for st in stones if st.ok]
    chosen = min(good, key=lambda st: (-st.layer, math.hypot(st.x, st.y))) if good else None
    r = json.loads((REPO / "data/site/positions.json").read_text())[s["ref_pose"]]
    ref = Pose(r["x"], r["y"], r["z"], tuple(r["q"]), tuple(r["conf"]))
    pose = stack.pick_pose(chosen, ref, s) if chosen else None
    draw(scan, view, seeds, johan, stones, chosen, s, out / f"{scan.name}.jpg")
    res = dict(shot=scan.name, top_z=round(top_z, 1), level_fix_deg=round(tilt_fix, 2), dino_boxes=len(seeds),
               timing_s=dict(depth=round(t1 - t0, 2), dino=round(t2 - t1, 2), johan_checks=round(t3 - t2, 2)),
               stones=[dict(i=i, ok=st.ok, x=round(st.x, 1), y=round(st.y, 1), angle=round(st.angle, 1),
                            long_y=st.long_y, layer=st.layer, top_z=round(st.top_z, 1), yaw=st.yaw,
                            reason=st.reason, checks=st.checks) for i, st in enumerate(stones)],
               johan_only=[dict(x=round(st.x), y=round(st.y), ok=st.ok, reason=st.reason) for st in johan],
               chosen=None if chosen is None else stones.index(chosen),
               pick_pose=None if pose is None else dict(x=round(pose.x, 1), y=round(pose.y, 1), z=round(pose.z, 1),
                                                        gripper_turn_deg=round(chosen.yaw, 1), q=pose.q))
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("shots", nargs="+", type=Path)
    ap.add_argument("--handeye", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--level", action="store_true", help="level the scan by the depth plane (only for shots whose hand-eye no longer fits)")
    ap.add_argument("--camera-room", type=float, help="camera_room_mm (robot laptop data/site/stack.json: -10, 29 Nov)")
    ap.add_argument("--any-handeye", action="store_true", help="use HANDEYE even if the shot was taken with another one")
    a = ap.parse_args()
    global ANY_HANDEYE, CAMERA_ROOM
    CAMERA_ROOM = a.camera_room
    ANY_HANDEYE = a.any_handeye
    a.out.mkdir(parents=True, exist_ok=True)
    dino = Dino()
    results = []
    for f in a.shots:
        res = run(f, dino, a.handeye, a.out, a.level)
        results.append(res)
        c = res["chosen"]
        line = f"{f.name}: top {res['top_z']}, level fix {res['level_fix_deg']} deg, {res['dino_boxes']} DINO boxes, {len(res['stones'])} stones, timing {res['timing_s']}"
        print(line)
        for st in res["stones"]:
            print(f"   {st['i']:2d} ({st['x']:.0f},{st['y']:.0f}) ang {st['angle']:+.1f} L{st['layer']:+d} "
                  + ("OK" if st["ok"] else st["reason"][:90]) + ("   <== PICK" if st["i"] == c else ""))
        if res["pick_pose"]:
            print(f"   pick pose {res['pick_pose']}")
    (a.out / "results.json").write_text(json.dumps(results, indent=1, default=float))


if __name__ == "__main__":
    main()
