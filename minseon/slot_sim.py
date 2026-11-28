"""Simulate pick -> carry -> place for the candidate slots from slot_candidates.py, under several
PavingServer z floors, with the team's GoFa simulator (src/paving/robot/sim.py) and the real runner
sequence (src/paving/run.lay_stone). Writes data/minseon-slot-candidates/sim.json and sim_viewer.html.

What it checks: reach, joint limits (6 deg margin in move_joints, 1 deg on lines), wrist flips on
straight moves, the workspace box, carry height rules, and travel time at the runner's speeds.
What it cannot check: mm accuracy of the bed map, suction, collisions with the Husky/pile/neighbours.

Inputs (read only): candidates.json, nicolaslee's Phase 1 run, data/site/positions.json (row_pick,
row_place taught by Johan on 28 Nov), vlad/paving_plan.json.

Run: vlad/.venv/bin/python minseon/slot_sim.py
"""
import copy
import json
import math
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "minseon"))
from paving import run as lay_row                      # noqa: E402
from paving.plan import rot_z                         # noqa: E402
from paving.robot import Pose                         # noqa: E402
from paving.robot import sim as simmod                # noqa: E402
from paving.robot.sim import SimRobot, _R, _rot       # noqa: E402
import slot_candidates as sc                          # noqa: E402

OUT = sc.OUT
LIP = 71.5                 # flange face -> uncompressed cup lip (pick_pipeline --lip-length)
CUP_OFFSET = (30.0, 0.0)   # pick_pipeline --cup-offset: across, along, in the taught pick frame
FLOORS = [50.0, -300.0, -350.0, -400.0]   # live PavingServer now / 28 Nov box / two lower options
FLOOR_NAMES = {50.0: "+50 (now)", -300.0: "-300 (28 Nov box)", -350.0: "-350", -400.0: "-400"}


def load_pose(name):
    s = json.loads((ROOT / "data/site/positions.json").read_text())[name]
    return Pose(float(s["x"]), float(s["y"]), float(s["z"]), tuple(s["q"]), tuple(s["conf"]))


PICK, PLACE_REF = load_pose("row_pick"), load_pose("row_place")
# Gripper long axis and cup offset in the flange frame: at the taught pick the block's long side is base +y.
AXIS_F = _R(PICK.q).T @ np.array([0.0, 1.0, 0.0])
OFFSET_F = _R(PICK.q).T @ np.array([CUP_OFFSET[0], CUP_OFFSET[1], 0.0])


def place_pose(cand, flip=False):
    """Seated tool0 pose for a candidate: lips on the paver top, cup row along the paver's long axis."""
    a = _R(PLACE_REF.q) @ AXIS_F
    phi = math.degrees(math.atan2(a[1], a[0]))
    d = (cand["base_yaw_deg"] - phi + 90) % 180 - 90 + (180 if flip else 0)
    q = rot_z(PLACE_REF.q, d)
    off = _R(q) @ OFFSET_F
    x, y, z = cand["base_xyz_mm"]
    return Pose(x - off[0], y - off[1], z + LIP, q, PLACE_REF.conf), d


def link_points(kin, joints):
    """Joint origins along the chain (mm), for drawing the arm."""
    T, pts, it = np.eye(4), [[0.0, 0.0, 0.0]], iter(joints)
    for fixed, axis in kin.links:
        T = T @ fixed
        if axis is not None:
            A = np.eye(4)
            A[:3, :3] = _rot(axis, math.radians(next(it)))
            T = T @ A
        pts.append((T[:3, 3] * 1000).tolist())
    return pts


def simulate(cand, floor, flip=False):
    place, turn = place_pose(cand, flip)
    state = Path(tempfile.mkdtemp()) / "state.json"
    robot = SimRobot(time_scale=0.0, verbose=False, reset=True, state_file=state)
    box = {"x": (-1100.0, 850.0), "y": (-900.0, 400.0), "z": (floor, 900.0)}
    robot.set_limits(*box.values())
    s = robot._load()
    # Start at Johan's grab_start (the sim default stack_view_high has joint 4 at -179.5, inside the 1 deg margin).
    s["joints"] = json.loads((ROOT / "data/site/positions.json").read_text())["grab_start"]["joints"]
    # One block under the taught pick: top = tool z at first touch (sim convention).
    s["blocks"] = [{"id": "pick", "x": PICK.x, "y": PICK.y, "top": PICK.z + lay_row.FIRST_TOUCH_ABOVE_PRESSED,
                    "yaw": 90.0, "held": False}]
    robot._save(s)

    frames, total = [], [0.0]
    orig = robot._run

    def run_hook(path, duration_s, text):
        total[0] += duration_s
        for q in path[::max(1, len(path) // 25)] + [path[-1]]:
            frames.append([round(v, 2) for v in q])
        frames.append({"label": text})
        orig(path, 0.0, text)
    robot._run = run_hook
    orig_vac = robot.vacuum

    def vac_hook(on):
        frames.append({"vacuum": bool(on)})
        orig_vac(on)
    robot.vacuum = vac_hook

    recipe = lay_row.Recipe()
    plan = [{"stone": cand["order"], "column": 0, "layer": 0, "pick": PICK, "place": place,
             "carry_z": max(PICK.z + lay_row.FIRST_TOUCH_ABOVE_PRESSED, place.z) + 150.0}]
    rec, status = {"steps": []}, {"holding": False}
    problems = lay_row.check_plan(plan, box, recipe)
    result = "ok"
    if problems:
        result = "refused before moving: " + "; ".join(problems)
    else:
        real_sleep = time.sleep
        time.sleep = lambda *_: None          # runner and set_down pauses: skip, they are not motion
        try:
            lay_row.lay_stone(robot, plan[0], recipe, lay_row.held_auto, rec, status, sleep=lambda *_: None)
        except Exception as e:  # noqa: BLE001
            result = f"{type(e).__name__}: {e}"
        finally:
            time.sleep = real_sleep
    end = robot._load()
    block = next(b for b in end["blocks"] if b["id"] == "pick")
    # The sim's sand is Johan's measured seat (tool z -277 on 28 Nov). A release above it shows as a fall.
    johan_seat = simmod.GROUND_Z + simmod.BLOCK[2]
    joints = [f for f in frames if isinstance(f, list)]
    j = np.array(joints) if joints else np.zeros((0, 6))
    margins = [min(v - lo, hi - v) for (lo, hi), v in
               zip(robot.kin.limits_deg, (j.min(0) if len(j) else [0] * 6))] if len(j) else []
    return dict(order=cand["order"], floor=floor, flip=flip, wrist_turn_deg=round(turn, 1),
                place_tool=[round(place.x, 1), round(place.y, 1), round(place.z, 1)], place_q=list(place.q),
                carry_z=round(plan[0]["carry_z"], 1), result=result, ok=result == "ok",
                steps_done=[r["step"] for r in rec["steps"]], motion_s=round(total[0], 1),
                block_end=[round(block["x"], 1), round(block["y"], 1), round(block["top"], 1)],
                seat_above_johan_mm=round(place.z - johan_seat, 1),
                released=any("release" in s for s in [r["step"] for r in rec["steps"]]),
                joint_range=[[round(float(a), 1), round(float(b), 1)] for a, b in zip(j.min(0), j.max(0))] if len(j) else [],
                joint_limits=[list(l) for l in robot.kin.limits_deg],
                frames=[link_points(robot.kin, f) if isinstance(f, list) else f for f in frames])


def scene():
    """Bed, plan stones, candidates and the pile pick, in ABB base mm, for the viewer."""
    plan = json.loads(Path(sc.bed.PLAN).read_text())
    grid = np.array(json.loads((sc.RUN / "alignment/evaluation.json").read_text())["all_view_grid_transform"])
    vs = sc.views()

    def to_base(p):
        p = sc.model(grid, np.atleast_2d(p))
        return np.mean([p @ v["R"].T + v["t"] for v in vs], axis=0)

    side = sc.bed.SIDE
    rim = to_base(np.array([[0, 0, 0], [side, 0, 0], [side, side, 0], [0, side, 0]], float))
    stones = []
    for (poly, laid), s in zip(sc.bed.plan_polys(sc.bed.PLAN), plan["stones"]):
        stones.append(dict(order=s["laying_order"], laid=bool(laid), status=s.get("ellipse_status", "lay"),
                           poly=np.round(to_base(np.c_[poly, np.zeros(4)]), 1).tolist()))
    e = np.linspace(0, 2 * np.pi, 48)
    mh = np.c_[sc.bed.MANHOLE[0] + sc.bed.MANHOLE_AXES[0] * np.cos(e),
               sc.bed.MANHOLE[1] + sc.bed.MANHOLE_AXES[1] * np.sin(e), np.zeros(len(e))]
    return dict(rim=np.round(rim, 1).tolist(), stones=stones, manhole=np.round(to_base(mh), 1).tolist(),
                pick=[PICK.x, PICK.y, PICK.z - LIP + lay_row.FIRST_TOUCH_ABOVE_PRESSED])


def main():
    cands = json.loads((OUT / "candidates.json").read_text())["candidates"]
    runs = []
    for c in cands:
        for floor in FLOORS:
            r = simulate(c, floor)
            if not r["ok"] and floor <= -350:
                alt = simulate(c, floor, flip=True)     # the paver is symmetric: try the wrist the other way
                if alt["ok"]:
                    r = alt
            runs.append(r)
            print(f"#{c['order']} floor {floor:+.0f} flip={r['flip']} turn {r['wrist_turn_deg']:+.0f}: "
                  f"{r['result'][:110]}  {r['motion_s']} s")
    out = dict(made=time.strftime("%Y-%m-%d %H:%M"), floors=FLOORS, floor_names=FLOOR_NAMES,
               candidates=cands, runs=runs, scene=scene(),
               assumptions=dict(pick="row_pick (taught by Johan 28 Nov, pressed on a stack stone)",
                                place_orientation="row_place tool orientation turned about vertical to the slot yaw",
                                lip_mm=LIP, cup_offset_mm=CUP_OFFSET,
                                seat="tool0 z = paver top + lip (row_place 28 Nov: -272 = observed top -343.5 + 71.5)"))
    (OUT / "sim.json").write_text(json.dumps(out))
    print("wrote", OUT / "sim.json")


if __name__ == "__main__":
    main()
