"""Helpers for camera-guided picking next to the ChArUco board (level wrist only).

look(tag)        grab 2D + 3D, find the board, return the camera pose in board coordinates
move(...)        relative straight move of tool0 in the base frame, optional turn about the vertical
BOARD_TO_BASE    maps a shift measured in board x/y (mm) to a tool shift in base x/y (measured 28 Nov from a
                 250 mm level move: the camera saw 251.0 mm, 0.8 deg rotation)

The board frame has z pointing DOWN into the stack; the flat stone layer is the plane z = 0.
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

_info = json.loads((ROOT / "calibration" / "o3r_port0_rgb_info.json").read_text())
_p = _info["intrinsic"]["parameters"]
K = np.array([[_p[0], 0, _p[2]], [0, _p[1], _p[3]], [0, 0, 1]])
D = np.array(_p[5:9], float).reshape(4, 1)

# shift in board x/y -> shift in base x/y (a reflection, because board z points down)
_PSI = math.radians(90.4)
BOARD_TO_BASE = np.array([[math.cos(_PSI), math.sin(_PSI)], [math.sin(_PSI), -math.cos(_PSI)]])


def board_pose(img):
    """(R, t, n): board -> camera transform (metres) and corner count, or None."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    f = h.detect(gray)
    if f and len(f[3]) >= 12:
        obj, px = f[1].getChessboardCorners()[f[3]].astype(np.float64), f[2].astype(np.float64)
    else:  # close to the board only a few squares are in view: use the marker corners themselves
        board = h.board_for(h.BOARDS["A3"])
        mc, mi, _ = cv2.aruco.ArucoDetector(board.getDictionary()).detectMarkers(gray)
        if mi is None or len(mi) < 2:
            return None
        objs = {int(i): np.array(o, np.float64) for i, o in zip(board.getIds().ravel(), board.getObjPoints())}
        keep = [(objs[int(i)], c.reshape(4, 2)) for i, c in zip(mi.ravel(), mc) if int(i) in objs]
        obj, px = np.concatenate([k[0] for k in keep]), np.concatenate([k[1] for k in keep]).astype(np.float64)
    und = cv2.fisheye.undistortPoints(px.reshape(-1, 1, 2), K, D)
    ok, rv, tv = cv2.solvePnP(obj, und, np.eye(3), None)
    return cv2.Rodrigues(rv)[0], tv.ravel(), len(px)


def look(tag, out="data/pick"):
    """Grabs a colour image, saves it, returns dict with the camera pose in board coordinates (mm, deg)."""
    d = ROOT / out
    d.mkdir(parents=True, exist_ok=True)
    time.sleep(0.8)
    img = h.grab_2d()
    cv2.imwrite(str(d / f"{tag}.jpg"), img)
    bp = board_pose(img)
    if bp is None:
        print(f"[{tag}] board NOT found")
        return None
    R, t, n = bp
    cam = -R.T @ t * 1000
    res = {"tag": tag, "corners": n, "cam_xyz_board_mm": cam.round(1).tolist(),
           "cam_x_angle_deg": round(math.degrees(math.atan2(R[0, 1], R[0, 0])), 1),
           "optical_axis_board": R[2].round(3).tolist(), "R": R.tolist(), "t": t.tolist()}
    (d / f"{tag}.json").write_text(json.dumps(res))
    print(f"[{tag}] corners {n}  camera at board x {cam[0]:.0f} y {cam[1]:.0f} mm, {-cam[2]:.0f} mm above the flat layer, "
          f"camera x-axis {res['cam_x_angle_deg']} deg from board x")
    return res


def move(robot, dboard_xy=(0, 0), dz_up=0.0, yaw_deg=0.0, speed=50.0):
    """Straight move of tool0: shift given in board x/y (mm), up/down in mm (+ = up), turn about base z (deg)."""
    from paving.robot import Pose
    p = robot.pose()
    dxy = BOARD_TO_BASE @ np.array(dboard_xy, float)
    q = p.q
    if yaw_deg:
        q = tuple(h.R_to_quat(h.rot([0, 0, 1], yaw_deg) @ h.quat_to_R(np.array(p.q))))
    robot.move(Pose(p.x + dxy[0], p.y + dxy[1], p.z + dz_up, q, p.conf), speed=speed, linear=True)
    p2, j = robot.pose(), robot.joints()
    print(f"tool now x {p2.x:.0f} y {p2.y:.0f} z {p2.z:.0f}  joints {[round(a, 1) for a in j]}")
    return p2


# ---------------------------------------------------------------- pick attempts (every one is logged)
ATTEMPTS = ROOT / "data" / "pick" / "attempts"


def _texture_match(a, b):
    """How the stone surface in the image centre moved between two photos: (dx, dy, score).
    If the stone hangs on the cups it keeps its distance to the camera, so nothing moves."""
    # the gripped stone lies in the lower half of the image (the gripper sits behind the camera); the upper
    # half shows the neighbour stone, which always drops away when the arm lifts (28 Nov: that fooled the check)
    ga, gb = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)
    tpl = ga[500:660, 330:730]
    res = cv2.matchTemplate(gb[440:720, 270:790], tpl, cv2.TM_CCOEFF_NORMED)
    _, sc, _, loc = cv2.minMaxLoc(res)
    return loc[0] - 60, loc[1] - 60, round(float(sc), 3)


FIRST_TOUCH_ABOVE_PRESSED = 17.0     # mm: a hanging block is seated when the tool is this far above the pressed height


def set_down(robot, x, y, touch_z, q, conf):
    """Gentle set-down of a held block: fast only while clearly in the air, the last 30 mm at 5 mm/s, stop at
    the height where the block is seated (no pressing), then suction off. On 28 Nov a 30 mm/s approach to
    14 mm above the pressed height hit the stack with the block and triggered the robot's collision stop."""
    from paving.robot import Pose
    seat = touch_z + FIRST_TOUCH_ABOVE_PRESSED
    if robot.pose().z > seat + 32:
        robot.move(Pose(x, y, seat + 30, q, conf), speed=30, linear=True)
    robot.move(Pose(x, y, seat, q, conf), speed=5, linear=True)
    time.sleep(0.5)
    robot.vacuum(False)
    time.sleep(1.0)


def attempt(robot, note, shift_board_xy=(0, 0), touch_z=None, lift=40.0, settle=2.5, keep_holding=False):
    """One logged pick try from the current hover pose: shift (board mm), go down to tool z = touch_z, vacuum on,
    lift, compare photos. Saves photos + poses + result in data/pick/attempts/NNN/ and appends to log.jsonl."""
    from paving.robot import Pose
    if touch_z is None:
        raise ValueError("touch_z needed (checked before the suction is switched off)")
    ATTEMPTS.mkdir(parents=True, exist_ok=True)
    n = len([d for d in ATTEMPTS.iterdir() if d.is_dir()]) + 1
    d = ATTEMPTS / f"{n:03d}"
    d.mkdir()
    rec = {"n": n, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "note": note, "shift_board_xy": list(shift_board_xy),
           "touch_z": touch_z, "lift": lift}

    def snap(name):
        time.sleep(0.6)
        img = h.grab_2d()
        cv2.imwrite(str(d / f"{name}.jpg"), img)
        p = robot.pose()
        rec[name] = {"xyz": [p.x, p.y, p.z], "q": list(p.q), "joints": robot.joints()}
        return img

    robot.vacuum(False)              # suction really off before going down: go down first, then switch on
    if any(shift_board_xy):
        move(robot, dboard_xy=shift_board_xy, speed=20)
    snap("1_hover")
    p = robot.pose()
    robot.move(Pose(p.x, p.y, touch_z + 6, p.q, p.conf), speed=15, linear=True)
    robot.move(Pose(p.x, p.y, touch_z, p.q, p.conf), speed=5, linear=True)
    a = snap("2_down")
    robot.vacuum(True)
    time.sleep(settle)
    b = snap("3_vacuum")
    rec["vacuum_vs_down"] = _texture_match(a, b)
    robot.move(Pose(p.x, p.y, touch_z + lift, p.q, p.conf), speed=20, linear=True)
    time.sleep(1.0)
    c = snap("4_lifted")
    m = _texture_match(b, c)
    rec["lifted_vs_vacuum"] = m
    # stays near -> surface still matches (0.78-0.80 seen, hanging block may shift 40 px); left behind -> 0.4-0.57
    rec["stone_lifted"] = bool(m[2] > 0.68)
    if not (rec["stone_lifted"] and keep_holding):
        # never let go in the air: the check has been wrong before and dropped the block (28 Nov)
        set_down(robot, p.x, p.y, touch_z, p.q, p.conf)
        robot.move(Pose(p.x, p.y, touch_z + lift, p.q, p.conf), speed=20, linear=True)
    (d / "attempt.json").write_text(json.dumps(rec, indent=1))
    with open(ATTEMPTS / "log.jsonl", "a") as f:
        f.write(json.dumps({k: rec[k] for k in ("n", "time", "note", "shift_board_xy", "touch_z", "stone_lifted",
                                                 "vacuum_vs_down", "lifted_vs_vacuum")}) + "\n")
    print(f"attempt {n}: down to z {touch_z:.1f}: vacuum-on change {rec['vacuum_vs_down']}, after lift {m} -> "
          f"{'STONE LIFTED' if rec['stone_lifted'] else 'stone stayed down'}")
    return rec


def lift_and_return(robot, rec, top_z=150.0, hold_s=3.0):
    """After a successful attempt(keep_holding=True): lift straight up in checked steps, hold, then set the
    block back down gently and only then switch suction off. Returns True if it was held all the way."""
    from paving.robot import Pose
    d = ATTEMPTS / f"{rec['n']:03d}"
    ref = cv2.imread(str(d / "4_lifted.jpg"))
    p, touch_z, log, ok = robot.pose(), rec["touch_z"], [], True

    def held(tag):
        time.sleep(0.8)
        img = h.grab_2d()
        cv2.imwrite(str(d / f"{tag}.jpg"), img)
        m = _texture_match(ref, img)
        log.append({"tag": tag, "tool_z": round(robot.pose().z, 1), "match": m, "held": bool(m[2] > 0.68)})
        print(f"{tag}: tool z {robot.pose().z:6.1f}  match {m} -> {'HELD' if m[2] > 0.68 else 'NOT held'}")
        return m[2] > 0.68

    for z in [z for z in (0.0, 80.0, top_z) if z > p.z + 10]:
        robot.move(Pose(p.x, p.y, z, p.q, p.conf), speed=20, linear=True)
        ok = held(f"6_up_{int(z):+04d}")
        if not ok:
            break
    if ok:
        time.sleep(hold_s)
        ok = held("7_hold_at_top")
    set_down(robot, p.x, p.y, touch_z, p.q, p.conf)                                # always down first
    robot.move(Pose(p.x, p.y, touch_z + 60, p.q, p.conf), speed=20, linear=True)
    time.sleep(0.8)
    cv2.imwrite(str(d / "8_set_down_released.jpg"), h.grab_2d())
    (d / "lift_higher.json").write_text(json.dumps(log, indent=1))
    print("set down and released; held all the way:", bool(ok))
    return bool(ok)


def place_slide(robot, x, y, touch_z, q, conf, toward_husky_xy=(1.0, 0.0), offset=30.0, half=39.0, log_dir=None):
    """Slide-in placement of a held block (the user's method, 28 Nov): setting a block straight down drags on
    its neighbours and leaves gaps. Instead: come in `offset` mm toward the Husky, go down only about half
    the block height (`half` above the seated height), slide away from the Husky into the final x/y, then
    lower the rest and let go.  x, y = final tool position; touch_z = pressed pick height for this layer;
    toward_husky_xy = unit vector in base x/y pointing from the slot toward the Husky (across the block)."""
    from paving.robot import Pose
    seat = touch_z + FIRST_TOUCH_ABOVE_PRESSED
    dx, dy = np.array(toward_husky_xy, float) / np.linalg.norm(toward_husky_xy) * offset

    def snap(tag):
        if log_dir is not None:
            time.sleep(0.6)
            cv2.imwrite(str(log_dir / f"{tag}.jpg"), h.grab_2d())

    p = robot.pose()
    if p.z < seat + 78 + 10:
        raise RuntimeError(f"block not lifted clear of its neighbours (tool z {p.z:.0f}, need > {seat + 88:.0f})")
    robot.move(Pose(x + dx, y + dy, p.z, q, conf), speed=20, linear=True)              # 1 offset toward the Husky
    snap("p1_offset")
    robot.move(Pose(x + dx, y + dy, seat + half + 30, q, conf), speed=30, linear=True)  # 2 down, fast part
    robot.move(Pose(x + dx, y + dy, seat + half, q, conf), speed=5, linear=True)        #   half depth, slow
    snap("p2_half_depth")
    robot.move(Pose(x, y, seat + half, q, conf), speed=5, linear=True)                  # 3 slide away from the Husky
    snap("p3_slid_in")
    robot.move(Pose(x, y, seat, q, conf), speed=5, linear=True)                         # 4 lower the rest
    time.sleep(0.5)
    snap("p4_seated")
    robot.vacuum(False)
    time.sleep(1.0)
    robot.move(Pose(x, y, seat + 60, q, conf), speed=20, linear=True)
    snap("p5_released")
    print(f"placed by slide-in: offset {offset:g} mm, half depth at tool z {seat + half:.0f}, seated at {seat:.0f}")


# ---------------------------------------------------------------- is the placed block really seated?
LOOK_Z = 80.0                 # tool z from which the depth head sees the block and a strip of its neighbours
GRIPPER_BEHIND_NADIR = 55.0   # mm, block centre lies this far behind the point straight below the lens


def grab_3d():
    """Depth points (N x 3, metres) in the colour camera's frame."""
    from ifm3dpy.device import O3R
    from ifm3dpy.framegrabber import FrameGrabber, buffer_id
    o3r = O3R(h.CAM_IP)
    fg = FrameGrabber(o3r, pcic_port=o3r.port("port2").pcic_port)
    fg.start([buffer_id.XYZ, buffer_id.RADIAL_DISTANCE_IMAGE])
    try:
        for _ in range(3):
            ok, frame = fg.wait_for_frame().wait_for(3000)
            if not ok:
                raise RuntimeError("no 3D frame from the camera")
        xyz = np.asarray(frame.get_buffer(buffer_id.XYZ), dtype=np.float32)
        dist = np.asarray(frame.get_buffer(buffer_id.RADIAL_DISTANCE_IMAGE), dtype=np.float32)
    finally:
        fg.stop()
    e = _info["extrinsic_optic_to_user"]
    Re = cv2.Rodrigues(np.array([e["rot_x"], e["rot_y"], e["rot_z"]]))[0]
    te = np.array([e["trans_x"], e["trans_y"], e["trans_z"]])
    return (xyz[dist > 0.05].reshape(-1, 3) - te) @ Re


DEPTH_TILT_BIAS_ALONG = 2.4   # deg: the depth head reads an untouched, level block as slanted this much along its length


def seat_report(P, max_dh=8.0, max_tilt=3.5):
    """From depth points taken at LOOK_Z above a placed block: how high the block's top is against the
    neighbour behind it and how much it is tilted. flush = within max_dh mm and max_tilt degrees. A jammed
    block sits 20-40 mm high or is tilted by many degrees; an untouched one read 1 mm / 2.3 deg / 1.8 deg."""
    def plane(Q):
        c = Q.mean(0)
        n = np.linalg.svd(Q - c)[2][2]
        return c, (n if n[2] > 0 else -n)
    # rough level frame from everything near the optical axis, then refined on the neighbours only
    near = (np.abs(P[:, 0]) < 0.12) & (np.abs(P[:, 1]) < 0.09)
    c, n = plane(P[near])
    for _ in range(2):
        r = (P[near] - c) @ n
        c, n = plane(P[near][np.abs(r - np.median(r)) < 0.012])
    def frame(c, n):
        nad = n * (n @ c)
        u = np.array([1.0, 0, 0]) - n * n[0]
        u /= np.linalg.norm(u)
        v = np.cross(n, u)
        return (P - nad) @ u * 1000, (P - nad) @ v * 1000 - GRIPPER_BEHIND_NADIR, -((P - c) @ n) * 1000
    U, V, H = frame(c, n)            # U along the block, V across it (0 = block centre line), H = height
    nb = ((np.abs(U) < 80) & (V < -55) & (V > -85)) | ((np.abs(U) > 107) & (np.abs(U) < 127) & (np.abs(V) < 35))
    nb &= np.abs(H) < 30
    if nb.sum() > 80:
        c, n = plane(P[nb])
        U, V, H = frame(c, n)
    blk = (np.abs(U) < 80) & (np.abs(V) < 32) & (np.abs(H) < 60)
    far = (np.abs(U) < 80) & (V < -55) & (V > -85) & (np.abs(H) < 60)
    ends = (np.abs(U) > 107) & (np.abs(U) < 127) & (np.abs(V) < 35) & (np.abs(H) < 60)
    if blk.sum() < 100:
        return {"flush": False, "reason": "block not visible in the depth image", "points": int(blk.sum())}
    A = np.c_[U[blk], V[blk], np.ones(blk.sum())]
    a, b, d0 = np.linalg.lstsq(A, H[blk], rcond=None)[0]
    rep = {"block_height_mm": round(float(np.median(H[blk])), 1),
           "far_neighbour_mm": round(float(np.median(H[far])), 1) if far.sum() > 30 else None,
           "end_neighbours_mm": round(float(np.median(H[ends])), 1) if ends.sum() > 30 else None,
           "tilt_along_deg": round(math.degrees(math.atan(a)), 2), "tilt_across_deg": round(math.degrees(math.atan(b)), 2),
           "lens_above_layer_mm": round(float(n @ c * 1000)), "points": int(blk.sum())}
    ref = rep["far_neighbour_mm"] if rep["far_neighbour_mm"] is not None else 0.0
    rep["step_to_far_neighbour_mm"] = round(rep["block_height_mm"] - ref, 1)
    rep["flush"] = bool(abs(rep["step_to_far_neighbour_mm"]) <= max_dh
                        and abs(rep["tilt_along_deg"] - DEPTH_TILT_BIAS_ALONG) <= max_tilt
                        and abs(rep["tilt_across_deg"]) <= max_tilt)
    return rep


def place_checked(robot, x, y, touch_z, q, conf, retries=2, log_dir=None):
    """Set a held block straight down (slow), then MEASURE with the depth head whether it sits flush. If not,
    grip it again where it lies, lift it clear and set it down again, up to `retries` times.
    Returns the last seat report (rep["flush"] tells whether it ended up seated)."""
    from paving.robot import Pose
    seat = touch_z + FIRST_TOUCH_ABOVE_PRESSED
    rep = None
    for k in range(retries + 1):
        set_down(robot, x, y, touch_z, q, conf)
        robot.move(Pose(x, y, LOOK_Z, q, conf), speed=40, linear=True)
        time.sleep(0.8)
        P = grab_3d()
        rep = seat_report(P)
        rep["try"] = k + 1
        if log_dir is not None:
            cv2.imwrite(str(log_dir / f"seat_{k + 1}.jpg"), h.grab_2d())
            np.save(str(log_dir / f"seat_{k + 1}.npy"), P.astype(np.float32))
            (log_dir / f"seat_{k + 1}.json").write_text(json.dumps(rep))
        print(f"seat check {k + 1}: {json.dumps(rep)}")
        if rep.get("flush") or k == retries:
            break
        # not seated: grip it again where it lies (it is higher than a seated block), lift clear, try again
        up = max(0.0, float(rep.get("block_height_mm") or 0.0))
        robot.vacuum(False)
        robot.move(Pose(x, y, touch_z + up + 30, q, conf), speed=30, linear=True)
        robot.move(Pose(x, y, touch_z + up, q, conf), speed=5, linear=True)
        robot.vacuum(True)
        time.sleep(2.5)
        robot.move(Pose(x, y, seat + 95, q, conf), speed=20, linear=True)
        print(f"retry {k + 1}: gripped again {up:.0f} mm higher than normal and lifted clear")
    return rep
