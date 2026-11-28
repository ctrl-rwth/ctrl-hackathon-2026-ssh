"""Build a metric bed map from ABB wrist RGB-D captures and localize wrist RGB images in it."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

import bed_image_fit as fit
from pick_pipeline import WRIST_2D, WRIST_3D, xyz_to_colour_frame


def detected(image):
    keys, descriptors = cv2.SIFT_create(nfeatures=6500).detectAndCompute(image, None)
    if descriptors is None:
        raise ValueError("No image features")
    return np.array([k.pt for k in keys]), descriptors


def wrist_points(shot, lens, shape):
    depth = np.load(shot / f"{WRIST_3D}_distance.npy")
    xyz = xyz_to_colour_frame(np.load(shot / f"{WRIST_3D}_xyz.npy"), depth) * 1000
    xyz = xyz[np.isfinite(xyz).all(axis=1) & (xyz[:, 2] > 0)]
    uv = lens.pixels(xyz[:, :2] / xyz[:, 2, None])
    h, w = shape[:2]
    inside = (uv >= 0).all(axis=1) & (uv < [w-1, h-1]).all(axis=1)
    return xyz[inside], uv[inside]


def seed_frame(view, model, camera_xyz, uv):
    """Align the rim-based initial bed frame with the depth-measured paver surface."""
    nominal, keep = fit.reference_landmarks(view, model, uv)
    top = keep & (abs(nominal[:, 2]) < 1)
    basis = Rotation.from_euler("ZYX", model[3:6], degrees=True).as_matrix()
    raw = (camera_xyz @ view.r.T + view.camera - model[:3]) @ basis
    top &= (abs(raw[:, 2]) < 150)
    sample = raw[top]
    if len(sample) < 100:
        raise ValueError("Insufficient paver-top depth to anchor the bed")
    design = np.c_[sample[:, :2], np.ones(len(sample))]
    a, b, c = least_squares(lambda p: design @ p - sample[:, 2], [0, 0, 0],
                            loss="soft_l1", f_scale=6).x
    normal = np.array([-a, -b, 1.])
    camera = (view.camera - model[:3]) @ basis
    scale = 1 - c / (camera @ normal)
    origin = view.camera + scale * (model[:3] - view.camera)
    up = basis @ normal / np.linalg.norm(normal)
    y = np.cross(up, basis[:, 0])
    y /= np.linalg.norm(y)
    axes = np.column_stack([np.cross(y, up), y, up])
    return axes.T @ view.r, axes.T @ (view.camera-origin), axes, origin


def mapping_mask(root, view):
    # Plan overlays hide the manhole so that projected bricks never cover it.
    # For depth fusion it is a real bed feature. Keep it, mask the board and equipment.
    mask = np.zeros(view.image.shape[:2], np.uint8)
    if view.desc.get("occluders"):
        for poly in json.loads((root/view.desc["occluders"]).read_text()):
            contour = np.int32(poly)
            manhole = view.desc.get("manhole")
            if manhole and cv2.pointPolygonTest(contour, tuple(manhole), False) >= 0:
                continue
            cv2.fillPoly(mask, [contour], 255)
    return mask


def segment(mask, uv, world):
    x, y = np.rint(uv).astype(int).T
    return ((mask[y, x] == 0) & (world[:, :2] >= 0).all(axis=1)
            & (world[:, :2] <= fit.SIDE).all(axis=1)
            & (world[:, 2] >= -220) & (world[:, 2] <= 100))


def add_view(view, mask, xyz, uv, rotation, center):
    world = xyz @ rotation.T + center
    valid = segment(mask, uv, world)
    pixels, descriptors = detected(view.image)
    # Require local depth support and reject features crossing a depth discontinuity.
    if len(xyz) < 4:
        raise ValueError("Insufficient wrist depth")
    distance, indices = cKDTree(uv).query(pixels, k=4)
    z = xyz[indices, 2]
    keep = (distance[:, -1] < 8) & (np.ptp(z, axis=1) < 45) & valid[indices].all(axis=1)
    rays = view.lens.rays(pixels[keep])
    camera = np.c_[rays, np.ones(len(rays))] * np.median(z[keep], axis=1)[:, None]
    x, y = np.rint(uv[valid]).astype(int).T
    return (camera @ rotation.T + center, descriptors[keep],
            world[valid], view.image[y, x, ::-1])


def estimate(image, lens, landmarks):
    pixels, descriptors = detected(image)
    matches = {}
    for xyz, desc in landmarks:
        if not len(desc) or len(descriptors) < 2:
            continue
        for first, second in cv2.BFMatcher().knnMatch(desc, descriptors, k=2):
            ratio = first.distance / max(second.distance, 1e-8)
            i = first.trainIdx
            if ratio < 0.73 and (i not in matches or ratio < matches[i][0]):
                matches[i] = (ratio, xyz[first.queryIdx])
    if len(matches) < 12:
        raise ValueError("Fewer than 12 matched map landmarks")
    points = np.array([v[1] for v in matches.values()])
    image_points = pixels[list(matches)]
    rays = lens.rays(image_points)
    cv2.setRNGSeed(71233)
    ok, rv, t, ids = cv2.solvePnPRansac(
        points, rays, np.eye(3), None, iterationsCount=3500, confidence=0.999,
        reprojectionError=4 / lens.k[0, 0], flags=cv2.SOLVEPNP_EPNP)
    if not ok or ids is None or len(ids) < 12:
        raise ValueError("Insufficient PnP inliers")
    ids = ids.ravel()
    rv, t = cv2.solvePnPRefineLM(points[ids], rays[ids], np.eye(3), None, rv, t)
    rotation = cv2.Rodrigues(rv)[0].T
    center = -rotation @ t.ravel()
    camera = (points[ids] - center) @ rotation
    reproj = lens.pixels(camera[:, :2] / camera[:, 2, None])
    errors = np.linalg.norm(reproj - image_points[ids], axis=1)
    support = (camera[:, 2] > 0) & (errors < 4)
    region = image_points[ids][support]
    if len(region) < 12 or np.ptp(region, axis=0).min() < 100:
        raise ValueError("Insufficient spatially distributed PnP inliers")
    return rotation, center, dict(matches=len(matches), inliers=len(region),
                                 median_inlier_px=float(np.median(errors[support])),
                                 camera_in_bed_mm=center.tolist(),
                                 R_camera_to_bed=rotation.tolist())


def export(out, points, colors):
    unique, index = np.unique(np.floor(points/5).astype(int), axis=0, return_inverse=True)
    counts = np.bincount(index)
    def average(values):
        return np.column_stack([np.bincount(index, weights=col)/counts for col in values.T])
    xyz, rgb = average(points), average(colors).round().astype("u1")
    packed = np.empty(len(unique), dtype=[("xyz", "<f4", 3), ("rgb", "u1", 3)])
    packed["xyz"], packed["rgb"] = xyz, rgb
    header = (f"ply\nformat binary_little_endian 1.0\ncomment bed coordinates in millimetres\n"
              f"element vertex {len(xyz)}\nproperty float x\nproperty float y\nproperty float z\n"
              "property uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n")
    (out/"bed-mm.ply").write_bytes(header.encode()+packed.tobytes())
    # Observed cells only, with a dark background where no depth returned.
    cell = 10
    n = int(np.ceil(fit.SIDE/cell))
    x, y = np.floor(xyz[:, :2]/cell).astype(int).T
    preview = np.full((n,n,3), (32,32,32), np.uint8)
    order = xyz[:,2].argsort()
    preview[n-1-y[order], x[order]] = rgb[order, ::-1]
    cv2.imwrite(str(out/"bed-top.png"), cv2.resize(preview, None, fx=2, fy=2,
                                                   interpolation=cv2.INTER_NEAREST))
    return len(xyz), round(len(np.unique(y*n+x))/(n*n)*100,1)


def build(args):
    root = args.annotations.parent
    config = json.loads(args.annotations.read_text())
    lens = fit.Lens(fit.bed.HANDEYE)
    views = [fit.View(root,d,lens) for d in config["views"]]
    held = views[config["held_out"]]
    training = [v for v in views if v is not held]
    start = np.r_[config["initial_origin"], config["initial_yaw_deg"], 0., 0., -fit.bed.SAND_Z]
    model = fit.fit(training[:1], start, fixed_drop=-fit.bed.SAND_Z)
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    landmarks, clouds, colors = [], [], []
    report = dict(frame="bed millimetres, anchor rim + measured paver-top plane",
                  view_sources="ABB wrist O3R222 port0 RGB and port2 XYZ only", training={})
    for view in training:
        xyz, uv = wrist_points(root/view.desc["shot"], lens, view.image.shape)
        if not landmarks:
            rotation, center, axes, origin = seed_frame(view, model, xyz, uv)
            report["estimated_T_base_bed"] = np.vstack([np.c_[axes, origin], [0,0,0,1]]).tolist()
            info = dict(method="rim and measured paver-top depth")
        else:
            rotation, center, info = estimate(view.image, lens, landmarks)
            info["method"] = "PnP against accumulated RGB-D landmarks"
        keys, descriptors, cloud, rgb = add_view(view, mapping_mask(root, view), xyz, uv, rotation, center)
        landmarks.append((keys, descriptors))
        clouds.append(cloud)
        colors.append(rgb)
        report["training"][view.name] = dict(**info, depth_samples=len(cloud), landmarks=len(keys))
    archive = dict(K=lens.k, D=lens.d, source=np.repeat(np.arange(len(landmarks)),[len(k) for k,d in landmarks]),
                   xyz=np.concatenate([k for k,d in landmarks]), descriptors=np.concatenate([d for k,d in landmarks]))
    np.savez_compressed(out/"landmarks.npz", **archive)
    count, coverage = export(out, np.concatenate(clouds), np.concatenate(colors))
    report.update(voxels_5mm=count, observed_bed_area_percent_10mm_grid=coverage)
    queries = [(held.name,held.image)] + [(p.stem,cv2.imread(str(p))) for p in args.query]
    report["queries"] = {}
    for name,image in queries:
        if image is None:
            raise ValueError(f"Missing image for {name}")
        try:
            rotation, center, info = estimate(image,lens,landmarks)
        except ValueError as exc:
            report["queries"][name] = dict(status="unlocalized", reason=str(exc))
            continue
        if name == held.name:
            bed_axes = held.r @ rotation.T
            bed_origin = held.camera - bed_axes @ center
            pose = np.r_[bed_origin,Rotation.from_matrix(bed_axes).as_euler("ZYX",degrees=True),model[6]]
            info["independent_rim_px"] = fit.stats(held,pose)
            fit.render(held,pose,out/"held-out")
        report["queries"][name] = dict(status="localized", **info)
    (out/"report.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report,indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command",required=True)
    builder = sub.add_parser("build")
    builder.add_argument("annotations",type=Path)
    builder.add_argument("--out",type=Path,required=True)
    builder.add_argument("--query",action="append",type=Path,default=[],help="Additional wrist RGB image")
    query = sub.add_parser("locate")
    query.add_argument("map",type=Path,help="landmarks.npz")
    query.add_argument("wrist_rgb",type=Path)
    args = parser.parse_args()
    if args.command == "build":
        build(args)
        return
    with np.load(args.map) as archive:
        lens = fit.Lens.__new__(fit.Lens)
        lens.k, lens.d = archive["K"], archive["D"]
        groups = archive["source"]
        xyz, desc = archive["xyz"], archive["descriptors"]
        landmarks = [(xyz[groups==i],desc[groups==i]) for i in np.unique(groups)]
    image = cv2.imread(str(args.wrist_rgb))
    if image is None:
        parser.error("Wrist RGB image could not be opened")
    try:
        _, _, info = estimate(image,lens,landmarks)
    except ValueError as exc:
        parser.exit(2, f"Unlocalized: {exc}\n")
    print(json.dumps(info,indent=2))


if __name__ == "__main__":
    main()
