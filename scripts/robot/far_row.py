"""Teach the third pile row's grip correction (29 Nov). Phases, each run on its own:
  far_row.py back   held stone straight back down where it was picked, release, up       (Auto)
  far_row.py go     camera picks a THIRD-row stone, arm goes down onto it, suction OFF   (Auto)
  far_row.py read   operator has centred the cups by hand: read, save the correction     (MANUAL)
  far_row.py up     lift the arm 150 mm                                                  (Auto)
"""
import glob, json, os, sys, time
sys.path.insert(0, os.path.expanduser("~/ctrl-team-ssh/src"))
from paving import pick3, run, stack
from paving.config import POSITIONS, RUNS
from paving.robot import connect, Pose, RobotError
PLAN = "/tmp/far_row_planned.json"
SITE = os.path.expanduser("~/ctrl-team-ssh/data/site/stack.json")
phase = sys.argv[1]
r = connect()
if phase == "back":
    f = sorted(glob.glob(os.path.expanduser("~/ctrl-team-ssh/data/runs/lay_row/*-real.json")))[-1]
    pk = [x["pick_from_camera"] for x in json.load(open(f))["stones"] if x.get("pick_from_camera")][-1]
    p0 = Pose(pk["x"], pk["y"], pk["z"], tuple(pk["q"]), tuple(pk["conf"])); h = r.pose()
    r.move(Pose(p0.x, p0.y, max(h.z, p0.z + 40), p0.q, p0.conf), speed=30, linear=True)
    try:
        r.move(Pose(p0.x, p0.y, p0.z + 1, p0.q, p0.conf), speed=5, linear=True)
    except RobotError as e:
        print("touched:", str(e)[:60])
    time.sleep(0.5); p = r.pose(); print(f"stone {p.z - p0.z:+.1f} mm from where it was picked")
    if p.z - p0.z <= 10:
        r.vacuum(False); time.sleep(1); r.move(Pose(p.x, p.y, p.z + 150, p.q, p.conf), speed=60, linear=True); print("released, up")
    else:
        print("NOT released: not down")
elif phase == "go":
    store = json.load(open(POSITIONS)); s = stack.site()
    s = {**s, "pick_max_y_mm": s.get("pick_min_y_mm", -250.0), "pick_min_y_mm": -1e9}
    s.pop("far_row_shift_mm", None)
    save = RUNS / "far_row" / time.strftime("%Y%m%d-%H%M%S"); save.mkdir(parents=True, exist_ok=True)
    pk, st = pick3.camera_pick(r, store, save, s=s, box=run.workspace_box(r), look_at=(-860.0, -330.0))
    if pk is None:
        print("no third-row stone found"); sys.exit(1)
    rc = run.Recipe(); h = r.pose()
    r.move(Pose(pk.x, pk.y, max(h.z, pk.z + 150), pk.q, pk.conf), speed=150, linear=True)
    r.move(Pose(pk.x, pk.y, pk.z + rc.hover, pk.q, pk.conf), speed=100, linear=True)
    r.move(Pose(pk.x, pk.y, pk.z + 6, pk.q, pk.conf), speed=15, linear=True)
    r.move(pk, speed=5, linear=True)
    json.dump(dict(x=pk.x, y=pk.y, z=pk.z, stone=[st.x, st.y]), open(PLAN, "w"))
    print(f"cups on third-row stone ({st.x:.0f}, {st.y:.0f}), suction OFF. Centre them by hand in MANUAL.")
elif phase == "read":
    pl = json.load(open(PLAN)); got = r.pose(); dz = got.z - pl["z"]
    dx, dy = got.x - pl["x"], got.y - pl["y"]
    print(f"you moved the cups {dx:+.1f} / {dy:+.1f} mm (base x / y), height {dz:+.1f} mm")
    if abs(dz) > 25:
        print("NOT saved: the cups are not down on the stone"); sys.exit(1)
    d = json.load(open(SITE)); old = d.get("far_row_shift_mm", [0.0, 0.0])
    d["far_row_shift_mm"] = [round(old[0] + dx, 1), round(old[1] + dy, 1)]
    json.dump(d, open(SITE, "w"), indent=1); print("third-row correction saved:", d["far_row_shift_mm"])
elif phase == "up":
    h = r.pose(); r.move(Pose(h.x, h.y, h.z + 150, h.q, h.conf), speed=60, linear=True); print("up")
r.close()

# --- compare: hand pose saved in manual (/tmp/far_row_hand.json) vs the camera's pick for the same stone (Auto) ---
if phase == "compare":
    import math
    hand = json.load(open("/tmp/far_row_hand.json"))
    r = connect(); h = r.pose()
    r.move(Pose(h.x, h.y, max(h.z, hand["z"] + 150), h.q, h.conf), speed=40, linear=True)   # cups off the stone first
    store = json.load(open(POSITIONS)); s = stack.site()
    s = {**s, "pick_max_y_mm": s.get("pick_min_y_mm", -250.0), "pick_min_y_mm": -1e9}; s.pop("far_row_shift_mm", None)
    save = RUNS / "far_row" / time.strftime("%Y%m%d-%H%M%S"); save.mkdir(parents=True, exist_ok=True)
    cx, cy = hand["x"] + s["out_mm"], hand["y"] - s["along_mm"]          # roughly the stone under the hand pose
    pk, st = pick3.camera_pick(r, store, save, s=s, box=run.workspace_box(r), look_at=(cx - 100.0, cy))
    r.close()
    if pk is None:
        print("camera found no third-row stone"); sys.exit(1)
    dx, dy = hand["x"] - pk.x, hand["y"] - pk.y
    print(f"camera's pick for stone ({st.x:.0f}, {st.y:.0f}): tool ({pk.x:.1f}, {pk.y:.1f}); your hand pose ({hand['x']:.1f}, {hand['y']:.1f})")
    if math.hypot(dx, dy) > 30:
        print(f"NOT saved: {math.hypot(dx, dy):.0f} mm apart, probably a different stone"); sys.exit(1)
    d = json.load(open(SITE)); d["far_row_shift_mm"] = [round(dx, 1), round(dy, 1)]
    json.dump(d, open(SITE, "w"), indent=1); print("third-row correction saved:", d["far_row_shift_mm"], "mm (base x / y)")
