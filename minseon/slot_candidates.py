"""Pick placement-slot candidates from Vlad's plan and give their ABB-base coordinates.

Read-only use of nicolaslee's Phase 1 run (data/runs/phase1-bed-pile-ryE24a):
  * six-views/results.json  - per wrist photo: camera pose in the bed map (PnP) and the arm pose
  * alignment/evaluation.json - the refined plan -> bed-map correction (all_view_grid_transform)
For each photo, bed-map -> camera comes from PnP and camera -> ABB base from the arm pose + handeye,
so every photo gives its own bed -> base transform. We report the mean over the six photos and the
spread between them (a rough self-consistency check, NOT an independent mm measurement).
Occupancy is checked from the wrist depth: paver top ~0 mm, sand ~-78 mm in the bed frame.

Run: vlad/.venv/bin/python minseon/slot_candidates.py
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "nick"))
import bed_pnp_map as m  # noqa: E402

RUN = ROOT / "data/runs/phase1-bed-pile-ryE24a"
OUT = ROOT / "data/minseon-slot-candidates"
bed = m.fit.bed
lens = m.fit.Lens(bed.HANDEYE)
PIVOT = np.array([1900, 1100, 0])   # same pivot as alignment/fit_shared.py
REACH_MM = 1000                     # same horizontal-reach screen Johan used for next10
PAVER_H = 78


def model(x, p):
    """Plan frame -> bed-map frame, identical to alignment/fit_shared.model."""
    return (p - PIVOT) @ Rotation.from_rotvec(np.radians(x[3:6])).as_matrix().T + PIVOT + x[:3]


def views():
    rows = json.loads((RUN / "six-views/results.json").read_text())
    out = []
    for row in rows:
        shot = RUN / "wrist-captures" / row["shot"]
        pose = json.loads((shot / "meta.json").read_text())["robot_before"]["pose"]
        Rb, cb, *_ = m.fit.wrist.camera_in_base([pose[k] for k in "xyz"], pose["q"])
        tr = row["trials"][row["method"]]
        Rm, cm = np.array(tr["R_camera_to_bed"]), np.array(tr["camera_in_bed_mm"])
        R = Rb @ Rm.T                       # bed-map axes -> base axes
        out.append(dict(name=row["name"], shot=shot, Rm=Rm, cm=cm, R=R, t=cb - R @ cm))
    return out


def depth_cloud(vs):
    import cv2
    pts = []
    for v in vs:
        im = cv2.imread(str(next(v["shot"].glob("*rgb.jpg"))))
        xyz, _ = m.wrist_points(v["shot"], lens, im.shape)
        pts.append(xyz @ v["Rm"].T + v["cm"])
    b = np.concatenate(pts)
    return b[(b[:, 2] > -190) & (b[:, 2] < 90)]


def main():
    plan = json.loads(Path(bed.PLAN).read_text())
    grid = np.array(json.loads((RUN / "alignment/evaluation.json").read_text())["all_view_grid_transform"])
    vs = views()
    cloud = depth_cloud(vs)
    tree = cKDTree(cloud[:, :2])

    laid_xy = np.array([[s["x_mm"], s["y_mm"]] for s in plan["stones"] if s.get("already_laid")])
    rows = []
    for s in plan["stones"]:
        if s.get("already_laid") or s.get("ellipse_status") not in (None, "lay"):
            continue
        c_plan = np.array([s["x_mm"], s["y_mm"], 0.0])            # finished paver-top centre
        c_map = model(grid, c_plan[None])[0]
        per = np.array([v["R"] @ c_map + v["t"] for v in vs])
        mean, spread = per.mean(0), np.linalg.norm(per - per.mean(0), axis=1).max()
        # Long axis direction in base, for the wrist yaw.
        a = math.radians(s["angle_deg"])
        tip = model(grid, (c_plan + [100 * math.cos(a), 100 * math.sin(a), 0])[None])[0]
        # A paver is symmetric under 180 deg: average the doubled angle, report in (-90, 90].
        ang = [2 * math.atan2(*((v["R"] @ (tip - c_map))[[1, 0]])) for v in vs]
        yaw = math.degrees(math.atan2(np.mean(np.sin(ang)), np.mean(np.cos(ang)))) / 2
        # Depth inside the slot footprint (shrunk 20 mm) in the bed-map frame.
        ids = tree.query_ball_point(c_map[:2], 35)
        z = cloud[ids, 2] if len(ids) else np.array([])
        zmed = float(np.median(z)) if len(z) >= 30 else None
        state = ("unknown (no depth)" if zmed is None else
                 "OCCUPIED (paver top)" if zmed > -30 else
                 "empty (sand)" if zmed < -55 else "unclear")
        # Neighbours already laid that touch this slot: gives the gripper a reference and a free side.
        d = np.linalg.norm(laid_xy - c_plan[:2], axis=1)
        touching = int((d < 150).sum())
        rows.append(dict(order=s["laying_order"], type=s["type"], angle_plan_deg=s["angle_deg"],
                         plan_xy_mm=[s["x_mm"], s["y_mm"]],
                         base_xyz_mm=[round(float(v), 1) for v in mean],
                         base_yaw_deg=round(yaw, 1), view_spread_mm=round(float(spread), 1),
                         reach_xy_mm=round(float(np.hypot(*mean[:2])), 0),
                         depth_z_mm=None if zmed is None else round(zmed, 1), depth_samples=len(z),
                         state=state, laid_neighbours=touching))

    rows.sort(key=lambda r: r["order"])
    good = [r for r in rows if r["reach_xy_mm"] <= REACH_MM and r["state"].startswith("empty")
            and r["laid_neighbours"] > 0]
    OUT.mkdir(parents=True, exist_ok=True)
    result = dict(
        source_run=str(RUN.relative_to(ROOT)), plan=str(Path(bed.PLAN).relative_to(ROOT)),
        frame="ABB base, mm; point = centre of the finished paver TOP surface; yaw = paver long axis",
        caveat=("Mean of six per-photo bed->base transforms. view_spread_mm is self-consistency only; "
                "absolute accuracy needs the Phase 1 touch check (physical-reference.json is empty)."),
        reach_screen_mm=REACH_MM, candidates=good, all_unlaid=rows)
    (OUT / "candidates.json").write_text(json.dumps(result, indent=1))
    print(f"{len(rows)} unlaid plan slots, {len(good)} pass reach<= {REACH_MM}, empty sand, next to laid")
    for r in good[:15]:
        print(r["order"], r["type"][:4], r["angle_plan_deg"], r["base_xyz_mm"], r["base_yaw_deg"],
              r["view_spread_mm"], r["reach_xy_mm"], r["depth_z_mm"], r["depth_samples"], r["laid_neighbours"])
    print("--- near but rejected")
    for r in rows:
        if r["reach_xy_mm"] <= REACH_MM and r not in good:
            print(r["order"], r["state"], r["depth_z_mm"], r["laid_neighbours"], r["reach_xy_mm"])
    # Sanity: laid stones should read as paver top in depth.
    chk = []
    for s in plan["stones"]:
        if s.get("already_laid"):
            c = model(grid, np.array([[s["x_mm"], s["y_mm"], 0.0]]))[0]
            ids = tree.query_ball_point(c[:2], 35)
            if len(ids) >= 30:
                chk.append(float(np.median(cloud[ids, 2])))
    print("laid-stone depth check: n=%d median=%.1f p10=%.1f p90=%.1f" % (
        len(chk), np.median(chk), np.percentile(chk, 10), np.percentile(chk, 90)))
    return result


if __name__ == "__main__":
    main()
