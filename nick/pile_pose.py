"""Model individual pile bricks from paired wrist RGB-D captures. Outputs brick poses in ABB base mm."""
import argparse
import json
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vlad/block_detection"))
import pick_pipeline as picker
sys.path.insert(0, str(ROOT / "src"))
from paving import pile_model


def draw_pose(img, scan, corners, z, label):
    xyz = np.column_stack([corners, np.full(4, z)])
    cam = (xyz-scan["tbc"]) @ scan["Rbc"]
    uv = cv2.fisheye.projectPoints(cam.reshape(-1, 1, 3), np.zeros(3), np.zeros(3),
                                   scan["K"], scan["D"])[0].reshape(-1, 2)
    uv = np.rint(uv).astype(np.int32)
    cv2.polylines(img, [uv], True, (60, 235, 55), 3, cv2.LINE_AA)
    cv2.putText(img, str(label), tuple(uv.mean(axis=0).astype(int)), 0, .8, (30, 250, 235), 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--far", type=Path, required=True)
    parser.add_argument("--close", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--candidate", type=int, help="score only this overview detection")
    parser.add_argument("--view-z", type=float, default=-164, help="overview rendering plane in base mm")
    args = parser.parse_args()
    if args.far.resolve() == args.close.resolve():
        parser.error("supply two different wrist observations")
    def load(path):
        return picker.load_scan(path.with_suffix("") if path.suffix == ".npz" else path)
    far, close = load(args.far), load(args.close)
    detector = pile_model.Detector()
    view = pile_model.top_view(far, args.view_z, *pile_model.view_bounds(far), 1.0)
    blocks = detector(view)
    if args.candidate is not None and not 0 <= args.candidate < len(blocks):
        parser.error("candidate outside overview detections")
    rows = []
    images = [far["img"].copy(), close["img"].copy()]
    for idx, block in enumerate(blocks):
        if args.candidate is not None and idx != args.candidate:
            continue
        row = dict(id=idx, overview_yaw_deg=block["yaw_deg"])
        try:
            pose = pile_model.close_match(detector, far, close, block, args.view_z)
            row["pose"] = pose
            draw_pose(images[0], far, block["poly_mm"], args.view_z, idx)
            draw_pose(images[1], close, pose["poly_mm"], pose["top_z_mm"], idx)
        except ValueError as exc:
            row["rejection"] = str(exc)
        rows.append(row)
    args.out.mkdir(parents=True, exist_ok=True)
    report = dict(far=str(args.far), close=str(args.close), overview_count=len(blocks), bricks=rows)
    (args.out/"poses.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    for name, img in zip(["overview", "close"], images):
        cv2.imwrite(str(args.out/f"{name}.jpg"), img)
    return 0 if any("pose" in r for r in rows) else 2


if __name__ == "__main__":
    sys.exit(main())
