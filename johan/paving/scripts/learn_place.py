"""Learning loop for placing a block in an L-corner of the laying front (28 Nov, after the Fable research).

One cycle (block already held or picked from the stack, see --from):
  1. LOOK   at the corner without a block (servo_to_corner): gives the hover pose, the corner, the sand height.
  2. PLACE  research recipe: hover 10 mm away from both faces, lower until the block overlaps the neighbours by
            only ~12 mm, push diagonally to contact + 2 mm (bellows give), back off by joint + 2 mm, lower straight
            to the seat at 5 mm/s, suction off, lift.
  3. MEASURE from the same look pose: the placed block's two free faces -> gap to the tooth (end joint) and to the
            row (long joint), height step to the neighbours, tilt.
  4. LEARN  correction for the next try = -0.7 x (measured gap - wanted joint), bounded to +-10 mm, kept in
            data/place/learn/params.json; every cycle is appended to data/place/learn/log.jsonl with its photos.
  5. RESET  grip the placed block again where it lies and lift it clear, so the next cycle can place it again
            (laid blocks of the team are never touched, the stack is not used up).
"""
import json
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import handeye as h  # noqa: E402
import pick_tools as pt  # noqa: E402
import place_tools as pl  # noqa: E402

LEARN = ROOT / "data" / "place" / "learn"
LIPS_BELOW_LENS = 43.0
DEFAULT = {"corr_u": 0.0, "corr_v": 0.0, "joint": 5.0, "away": 10.0, "overlap": 12.0, "push_past": 2.0, "gain": 0.7}


def params():
    f = LEARN / "params.json"
    return {**DEFAULT, **(json.loads(f.read_text()) if f.exists() else {})}


def save_params(p):
    LEARN.mkdir(parents=True, exist_ok=True)
    (LEARN / "params.json").write_text(json.dumps(p, indent=1))


def uv_to_base(du, dv):
    """Camera level frame at the laying front: +U ~ base -x, +V ~ base +y (measured with 40 mm test moves)."""
    return -du, dv


def seat_z(look):
    """Tool z at which a held block rests on the sand (block top at the lips)."""
    return look["z"] - (look["lens_above_sand"] - LIPS_BELOW_LENS - pl.BLOCK_H)


def measure_placed(P, corner, plane=None):
    """Gap between the placed block and the tooth (per band, from the depth image), joint to the row, height."""
    U, V, H, lens = pl.level_frame(P, plane)
    Uc, Vc = corner
    top = pl.BLOCK_H
    hi = H > 0.55 * top
    gaps = []
    for v0 in np.arange(Vc - 95, Vc - 30, 10):          # leave out the rounded corner next to the row
        m = hi & (V >= v0) & (V < v0 + 10) & (U > Uc - 60) & (U < Uc + 50)
        if m.sum() >= 8:
            us = np.sort(U[m])
            k = int(np.argmax(np.diff(us)))
            gaps.append(float(us[k + 1] - us[k]))
    # left end face: per 6 mm band of V inside the block, the first block-high U coming from the left
    lv, lu = [], []
    for v0 in np.arange(Vc - 85, Vc - 15, 6):
        m = hi & (V >= v0) & (V < v0 + 6) & (U > Uc - 260) & (U < Uc - 120)
        if m.sum() > 4:
            lv.append(v0 + 3)
            lu.append(np.percentile(U[m], 5))
    # far long face: per 6 mm band of U inside the block, the first block-high V coming from the far side
    fu, fv = [], []
    for u0 in np.arange(Uc - 180, Uc - 25, 6):
        m = hi & (U >= u0) & (U < u0 + 6) & (V > Vc - 160) & (V < Vc - 40)
        if m.sum() > 4:
            fu.append(u0 + 3)
            fv.append(np.percentile(V[m], 5))
    if len(gaps) < 3:
        return {"ok": False, "reason": f"gap to the tooth not found ({len(gaps)} bands)"}
    if len(lu) < 5 or len(fv) < 5:
        return {"ok": True, "end_joint_mm": round(float(np.median(gaps)), 1), "end_gaps_mm": [round(g, 1) for g in gaps],
                "long_joint_mm": None, "note": "free faces not found"}
    left = float(np.median(lu))
    far = float(np.median(fv))
    blk = hi & (U > left + 20) & (U < Uc - 25) & (V > far + 15) & (V < Vc - 15)
    nb = (H > 0.55 * top) & (((U > Uc + 10) & (U < Uc + 60) & (V > Vc - 80) & (V < Vc - 10)) |
                             ((U > Uc - 150) & (U < Uc - 30) & (V > Vc + 15) & (V < Vc + 60)))
    rep = {"ok": True, "left_face_U": left, "far_face_V": far,
           "end_joint_mm": round(float(np.median(gaps)), 1),          # gap between block and tooth (measured)
           "end_gaps_mm": [round(g, 1) for g in gaps],
           "long_joint_mm": round(Vc - (far + pl.BLOCK_W), 1),        # gap between block and row
           "block_top_mm": round(float(np.median(H[blk])), 1) if blk.sum() > 30 else None,
           "neighbour_top_mm": round(float(np.median(H[nb])), 1) if nb.sum() > 30 else None}
    if blk.sum() > 60:
        a, b, _ = np.linalg.lstsq(np.c_[U[blk], V[blk], np.ones(blk.sum())], H[blk], rcond=None)[0]
        rep["tilt_along_deg"], rep["tilt_across_deg"] = round(math.degrees(math.atan(a)), 2), round(math.degrees(math.atan(b)), 2)
    if rep["block_top_mm"] is not None and rep["neighbour_top_mm"] is not None:
        rep["height_step_mm"] = round(rep["block_top_mm"] - rep["neighbour_top_mm"], 1)
    return rep


def place_in_corner(robot, look, prm, log_dir):
    """Research recipe from the look pose (block held)."""
    from paving.robot import Pose
    q, conf = tuple(look["q"]), tuple(look["conf"])
    tx, ty = look["place_x"], look["place_y"]
    cx, cy = uv_to_base(prm["corr_u"], prm["corr_v"])
    tx, ty = tx + cx, ty + cy                                    # learned correction
    seat = seat_z(look)
    away_x, away_y = uv_to_base(-prm["away"], -prm["away"])     # away from the tooth (-U) and from the row (-V)
    push_x, push_y = uv_to_base(prm["joint"] + prm["push_past"], prm["joint"] + prm["push_past"])
    shallow = seat + pl.BLOCK_H - prm["overlap"]

    def snap(tag):
        time.sleep(0.5)
        cv2.imwrite(str(log_dir / f"{tag}.jpg"), h.grab_2d())

    p = robot.pose()
    robot.move(Pose(tx + away_x, ty + away_y, max(p.z, seat + 150), q, conf), speed=60, linear=True)
    robot.move(Pose(tx + away_x, ty + away_y, shallow + 30, q, conf), speed=40, linear=True)
    robot.move(Pose(tx + away_x, ty + away_y, shallow, q, conf), speed=5, linear=True)
    snap("p1_shallow")
    robot.move(Pose(tx + push_x, ty + push_y, shallow, q, conf), speed=5, linear=True)     # into the corner, +2 mm
    snap("p2_pushed")
    robot.move(Pose(tx, ty, shallow, q, conf), speed=5, linear=True)                       # back off by joint + 2
    robot.move(Pose(tx, ty, seat, q, conf), speed=5, linear=True)                          # lower straight
    time.sleep(0.5)
    snap("p3_seated")
    robot.vacuum(False)
    time.sleep(1.0)
    robot.move(Pose(tx, ty, seat + 40, q, conf), speed=15, linear=True)
    return {"target": [tx, ty], "seat_z": seat, "shallow_z": shallow}


HELD_MIN = 0.68   # pt._texture_match score: 0.70-0.84 on held blocks, 0.03-0.04 on the two failed re-grips (28 Nov)


class NotHeld(RuntimeError):
    """The gripper is empty when a block should hang on it. Stop: placing or learning now would be meaningless."""


def set_grip_state(held, **extra):
    f = LEARN / "grip_state.json"
    st = json.loads(f.read_text()) if f.exists() else {}
    st.update(held=bool(held), checked=time.strftime("%H:%M:%S"), **extra)
    LEARN.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st))


def check_held(ref, img, what):
    """ref: photo with the cups pressed on the block and suction on; img: photo after lifting. A block that hangs
    on the cups keeps its place in the image. Raises NotHeld otherwise. Suction is left as it is: if the check
    is wrong and a block does hang there, switching off would drop it."""
    score = pt._texture_match(ref, img)[2]
    held = score > HELD_MIN
    set_grip_state(held, score=score, after=what)
    print(f"held check after {what}: score {score:.2f} -> {'HELD' if held else 'NOT HELD'}")
    if not held:
        raise NotHeld(f"no block on the gripper after {what} (match {score:.2f}, needs > {HELD_MIN}). "
                      "Suction is still on. Look at the photos, then grip again by hand or with pick_tools.")
    return score


def regrip(robot, placed, look, log_dir=None):
    """Grip the placed block again where it lies and lift it clear. Raises NotHeld if the block stayed down
    (on 28 Nov that went unnoticed and three cycles ran with an empty gripper)."""
    from paving.robot import Pose
    q, conf = tuple(look["q"]), tuple(look["conf"])
    tx, ty = placed["target"]
    pressed = placed["seat_z"] - pt.FIRST_TOUCH_ABOVE_PRESSED
    robot.vacuum(False)
    robot.move(Pose(tx, ty, placed["seat_z"] + 30, q, conf), speed=30, linear=True)
    robot.move(Pose(tx, ty, pressed, q, conf), speed=5, linear=True)
    robot.vacuum(True)
    time.sleep(2.5)
    ref = h.grab_2d()
    robot.move(Pose(tx, ty, placed["seat_z"] + 120, q, conf), speed=20, linear=True)
    time.sleep(0.8)
    img = h.grab_2d()
    if log_dir is not None:
        cv2.imwrite(str(Path(log_dir) / "regrip_pressed.jpg"), ref)
        cv2.imwrite(str(Path(log_dir) / "regrip_lifted.jpg"), img)
    return check_held(ref, img, "re-grip")


def cycle(robot, look, n):
    """One place + measure + learn step. Refuses to start unless the last held check passed."""
    f = LEARN / "grip_state.json"
    st = json.loads(f.read_text()) if f.exists() else {}
    if not st.get("held"):
        raise NotHeld("grip_state.json says no block is held: grip one first (regrip() or a pick followed by "
                      "set_grip_state(True)); a cycle with an empty gripper teaches the correction nonsense")
    prm = params()
    d = LEARN / f"{n:03d}"
    d.mkdir(parents=True, exist_ok=True)
    placed = place_in_corner(robot, look, prm, d)
    set_grip_state(False, after="place")       # released: the next cycle needs a fresh, checked grip
    from paving.robot import Pose
    robot.move(Pose(look["x"], look["y"], look["z"], tuple(look["q"]), tuple(look["conf"])), speed=30, linear=True)
    time.sleep(1.0)
    P = pt.grab_3d()
    np.save(str(d / "after.npy"), P.astype(np.float32))
    cv2.imwrite(str(d / "after.jpg"), h.grab_2d())
    plane = pl.sand_plane(np.load(LEARN / "look" / "s0.npy").astype(np.float64))
    rep = measure_placed(P, look["corner"], plane)
    rec = {"n": n, "time": time.strftime("%H:%M:%S"), "params": prm, "placed": placed, "measured": rep}
    if rep.get("ok"):
        eu = rep["end_joint_mm"] - prm["joint"]      # + = gap too big -> move toward the tooth (+U)
        ev = 0.0 if rep.get("long_joint_mm") is None else rep["long_joint_mm"] - prm["joint"]
        new = dict(prm)
        new["corr_u"] = float(np.clip(prm["corr_u"] + prm["gain"] * eu, -15, 15))
        new["corr_v"] = prm["corr_v"]          # long joint not trusted yet (grazing view): learn only the end joint
        rec["next_params"] = new
        save_params(new)
    (d / "cycle.json").write_text(json.dumps(rec, indent=1))
    with open(LEARN / "log.jsonl", "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(f"cycle {n}: {json.dumps(rep)}")
    return rec, placed
