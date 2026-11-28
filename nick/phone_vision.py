"""Compare two stationary phone photos against a paving plan for visual review."""

import argparse
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parent.parent
COLORS = {
    "filled": (55, 180, 55),
    "empty": (20, 130, 245),
    "unknown": (175, 175, 175),
    "excluded": (215, 80, 180),
}
NEXT_COLOR = (255, 240, 25)


def project(points, matrix):
    points = np.asarray(points, dtype=np.float64).reshape(1, -1, 2)
    return cv2.perspectiveTransform(points, matrix)[0]


def photo_points(points, image, setup):
    width, height = setup["annotation_image_size_px"]
    return np.asarray(points, dtype=np.float64) * [image.shape[1] / width, image.shape[0] / height]


def reference_board():
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    return dictionary, cv2.aruco.GridBoard((2, 2), 40.0, 20.0, dictionary)


def write_board(path):
    _, board = reference_board()
    cells = board.generateImage((60, 60), marginSize=0)
    squares = "".join(f"M{x},{y}h1v1h-1z" for y, x in np.argwhere(cells == 0))
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="120mm" height="120mm" viewBox="-6 -6 72 72">'
        f'<rect x="-6" y="-6" width="72" height="72" fill="white"/><path d="{squares}"/></svg>\n',
        encoding="utf-8",
    )


def bed_registration(image, setup):
    width, height = setup["bed_size_mm"]
    if "paver_references" in setup:
        refs = setup["paver_references"]
        bed_points = np.asarray([ref["plan_mm"] for ref in refs])
        pixels = photo_points([ref["photo_px"] for ref in refs], image, setup)
        return fit_registration(bed_points, pixels, "manual_paver_seams", minimum_inliers=6)
    if "corners_px" in setup:
        bed = np.array([[0, 0], [width, 0], [width, height], [0, height]], dtype=np.float32)
        pixels = photo_points(setup["corners_px"], image, setup)
        matrix = cv2.getPerspectiveTransform(bed, pixels.astype(np.float32))
        if np.linalg.matrix_rank(matrix) != 3:
            raise ValueError("The supplied bed corners do not define a valid perspective transform.")
        return matrix, {"source": "manual_bed_corners"}

    dictionary, board = reference_board()
    corners, ids, _ = cv2.aruco.ArucoDetector(dictionary).detectMarkers(image)
    object_points = dict(zip(board.getIds().flatten(), board.getObjPoints()))
    origin = np.asarray(setup["board_bottom_left_mm"], dtype=float)
    bed_points, pixel_points = [], []
    for marker, pixels in zip(ids.flatten() if ids is not None else [], corners):
        if marker in object_points:
            xy = object_points[marker][:, :2].copy()
            xy[:, 1] = 100 - xy[:, 1]
            bed_points.extend(xy + origin)
            pixel_points.extend(pixels.reshape(-1, 2))
    if len(bed_points) < 8:
        raise ValueError("At least two markers from the reference board must be visible.")
    return fit_registration(bed_points, pixel_points, "aruco_reference_board", minimum_inliers=8)


def fit_registration(bed_points, pixel_points, source, minimum_inliers):
    bed_points, pixel_points = np.asarray(bed_points), np.asarray(pixel_points)
    if len(bed_points) < minimum_inliers:
        raise ValueError(f"{source} requires at least {minimum_inliers} correspondences.")
    matrix, inliers = cv2.findHomography(bed_points, pixel_points, cv2.RANSAC, 5.0)
    if matrix is None or int(inliers.sum()) < minimum_inliers:
        raise ValueError(f"Could not fit a perspective transform using {source}.")
    used = inliers.ravel().astype(bool)
    residual = project(bed_points[used], matrix) - pixel_points[used]
    return matrix, {
        "source": source,
        "fit_inliers": int(used.sum()),
        "reference_count": len(bed_points),
        "reprojection_rmse_px": round(float(np.sqrt(np.mean(np.sum(residual**2, axis=1)))), 2),
    }


def footprint(stone, fraction=1.0):
    rectangle = (
        (float(stone["x_mm"]), float(stone["y_mm"])),
        (stone["length_mm"] * fraction, stone["width_mm"] * fraction),
        float(stone["angle_deg"]),
    )
    return cv2.boxPoints(rectangle)


def samples(lab, points, setup):
    references = []
    for x, y in photo_points(points, lab, setup).round().astype(int):
        if x < 5 or y < 5 or x + 5 >= lab.shape[1] or y + 5 >= lab.shape[0]:
            raise ValueError("Color sample is too close to the edge of the photo.")
        references.append(np.median(lab[y - 5:y + 6, x - 5:x + 6], axis=(0, 1)))
    if not references:
        raise ValueError("At least one color sample is required for each surface.")
    return np.asarray(references)


def surface_state(lab, polygon, occlusion, empty, filled):
    pixels = polygon.round().astype(np.int32)
    x, y, width, height = cv2.boundingRect(pixels)
    if min(x, y) < 0 or x + width > lab.shape[1] or y + height > lab.shape[0]:
        return "unknown"
    mask = np.zeros((height, width), dtype=np.uint8)
    cv2.fillConvexPoly(mask, pixels - [x, y], 1)
    region = mask.astype(bool)
    blocked = occlusion[y:y + height, x:x + width][region]
    if len(blocked) < 20 or blocked.mean() > 0.05:
        return "unknown"
    colors = lab[y:y + height, x:x + width][region][~blocked]
    empty_distance = np.linalg.norm(colors[:, None] - empty[None], axis=2).min(axis=1)
    filled_distance = np.linalg.norm(colors[:, None] - filled[None], axis=2).min(axis=1)
    if ((empty_distance + 4 < filled_distance) & (empty_distance < 24)).mean() >= 0.80:
        return "empty"
    if ((filled_distance + 4 < empty_distance) & (filled_distance < 24)).mean() >= 0.80:
        return "filled"
    return "unknown"


def outline(image, polygon, color, thickness):
    cv2.polylines(image, [polygon.round().astype(np.int32)], True, color, thickness, cv2.LINE_AA)


def label(image, point, message, color):
    x, y = (int(value) for value in point)
    cv2.putText(image, message, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 1.25, (0, 0, 0), 7, cv2.LINE_AA)
    cv2.putText(image, message, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 1.25, color, 2, cv2.LINE_AA)


def compare_layout(preview, matrix, setup, plan):
    observed = setup.get("observed_pavers")
    if not observed:
        return {"state": "unverified"}
    keys = ("cx0", "cy0", "wc", "hc")
    planned = {tuple(stone[key] for key in keys) for stone in plan["stones"]}
    pitch, gap = (plan["parameters"][key] for key in ("grid_pitch_mm", "joint_width_mm"))
    mismatches = []
    for x, y, width, height in observed:
        key = (x, y, width, height)
        if key in planned:
            continue
        mismatches.append(list(key))
        left, bottom = x * pitch, y * pitch
        right, top = (x + width) * pitch - gap, (y + height) * pitch - gap
        polygon = project([[left, bottom], [right, bottom], [right, top], [left, top]], matrix)
        outline(preview, polygon, NEXT_COLOR, 6)
    return {
        "state": "mismatch" if mismatches else "sample_matches",
        "checked": len(observed),
        "mismatches_cx_cy_width_height": mismatches,
    }


def analyze_bed(image, setup, plan):
    matrix, registration = bed_registration(image, setup)
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.float32)
    empty = samples(lab, setup["empty_samples_px"], setup)
    filled = samples(lab, setup["filled_samples_px"], setup)
    mask = np.zeros(image.shape[:2], dtype=np.uint8)
    for points in setup.get("occlusion_polygons_px", []):
        polygon = photo_points(points, image, setup).round().astype(np.int32)
        cv2.fillPoly(mask, [polygon], 1)
    occlusion = mask.astype(bool)
    preview = image.copy()
    slots = []
    next_slot = None
    next_polygon = None
    bed_size = np.asarray(setup["bed_size_mm"])
    for stone in sorted(plan["stones"], key=lambda item: item["laying_order"]):
        full = footprint(stone)
        polygon = project(full, matrix)
        if stone["ellipse_status"] != "lay":
            state, detail = "excluded", stone["ellipse_status"]
        elif (full < -0.01).any() or (full > bed_size + 0.01).any():
            state, detail = "excluded", "outside_configured_bed"
        else:
            # Sample the interior so the nominal joints do not dominate color classification.
            interior = project(footprint(stone, 0.8), matrix)
            state = surface_state(lab, interior, occlusion, empty, filled)
            detail = "ambiguous_or_obscured" if state == "unknown" else "surface_color"
            if state == "empty" and surface_state(lab, polygon, occlusion, empty, filled) != "empty":
                state, detail = "unknown", "mixed_surface_or_obscured_footprint"
        slot = {
            **{key: stone[key] for key in ("laying_order", "type", "x_mm", "y_mm", "angle_deg")},
            "state": state,
            "detail": detail,
        }
        slots.append(slot)
        x, y = polygon.mean(axis=0).round().astype(int)
        if 0 <= x < image.shape[1] and 0 <= y < image.shape[0] and not occlusion[y, x]:
            outline(preview, polygon, COLORS[state], 2)
        if state == "empty" and next_slot is None:
            next_slot, next_polygon = slot, polygon

    labels = {"filled": "Paver surface", "empty": "Exposed bedding", "unknown": "Unknown", "excluded": "Excluded"}
    for row, (state, color) in enumerate(COLORS.items()):
        label(preview, (32, 56 + 50 * row), labels[state], color)
    layout = compare_layout(preview, matrix, setup, plan)
    if layout["state"] == "mismatch":
        label(preview, (32, 256), "Cyan: observed pavers that differ from plan", NEXT_COLOR)
        next_slot = None
    if next_slot:
        outline(preview, next_polygon, NEXT_COLOR, 7)
        candidates = [str(next_slot["laying_order"]), next_slot["type"]]
        label(preview, next_polygon.mean(axis=0) - [0, 15], f"NEXT {' '.join(candidates)}", NEXT_COLOR)

    warnings = []
    plan_size = plan["parameters"]["real_interior_size_mm"]
    if not np.allclose(plan_size, bed_size, atol=0.5, rtol=0):
        warnings.append(f"Vlad plan spans {plan_size:g} mm per side. Configured bed is "
                        f"{bed_size[0]:g} x {bed_size[1]:g} mm. Plan was not rescaled.")
    if registration["source"] == "manual_bed_corners":
        warnings.append("Photo registration uses hand-estimated bed corners.")
    if registration["source"] == "manual_paver_seams":
        warnings.append("Photo registration uses hand-identified paver seam correspondences.")
    if layout["state"] == "mismatch":
        warnings.append("Observed paver footprints disagree with the plan. Placement and pickup selection were withheld.")
    earlier_unknown = []
    if next_slot:
        earlier_unknown = [
            slot["laying_order"] for slot in slots
            if slot["laying_order"] < next_slot["laying_order"] and slot["state"] == "unknown"
        ]
    return preview, {
        "frame": "vlad_bed_mm",
        "origin": "inner bed lower-left in plan orientation",
        "robot_ready": False,
        "registration": registration,
        "counts": dict(Counter(slot["state"] for slot in slots)),
        "warnings": warnings,
        "layout_check": layout,
        "next_slot": next_slot,
        "earlier_unknown_orders": earlier_unknown,
        "slots": slots,
    }


def analyze_stack(image, setup, next_slot):
    preview = image.copy()
    candidates = []
    required_type = next_slot["type"] if next_slot else None
    for candidate in setup["candidates"]:
        polygon = photo_points(candidate["top_face_px"], image, setup)
        if polygon.shape != (4, 2) or not cv2.isContourConvex(polygon.astype(np.float32)):
            raise ValueError(f"Expected a convex four-point top face for {candidate['id']}.")
        # The intersection of a projected rectangle's diagonals is its projected center.
        diagonals = np.column_stack((polygon[2] - polygon[0], polygon[1] - polygon[3]))
        position, _ = np.linalg.solve(diagonals, polygon[1] - polygon[0])
        center = polygon[0] + position * (polygon[2] - polygon[0])
        candidates.append({
            "id": candidate["id"],
            "type": candidate["type"],
            "top_face_px": polygon.round(1).tolist(),
            "center_px": center.round(1).tolist(),
            "source": "manual_outline",
        })

    selected = next((candidate for candidate in candidates if candidate["type"] == required_type), None)
    for candidate in candidates:
        color = NEXT_COLOR if candidate == selected else COLORS["unknown"]
        outline(preview, np.asarray(candidate["top_face_px"]), color, 5)
        cv2.circle(preview, tuple(np.rint(candidate["center_px"]).astype(int)), 9, color, -1)
        description = "PICK" if candidate == selected else "Candidate"
        label(preview, np.asarray(candidate["center_px"]) - [0, 26],
              f"{description} {candidate['id']} ({candidate['type']})", color)
    return preview, {
        "frame": "stack_image_px",
        "robot_ready": False,
        "required_type": required_type,
        "selected_candidate": selected,
        "candidates": candidates,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-board", type=Path, help="write a printable ArUco board SVG")
    parser.add_argument("--bed-photo", type=Path)
    parser.add_argument("--stack-photo", type=Path)
    parser.add_argument("--scene", type=Path, default=Path(__file__).with_name("example_scene.json"))
    parser.add_argument("--plan", type=Path, default=ROOT / "vlad" / "paving_plan.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "nick-vision")
    args = parser.parse_args()
    if args.write_board:
        write_board(args.write_board)
    if args.bed_photo is None and args.stack_photo is None and args.write_board:
        return
    if args.bed_photo is None or args.stack_photo is None:
        parser.error("Provide both --bed-photo and --stack-photo, or use --write-board.")
    bed_photo, stack_photo = [cv2.imread(str(path)) for path in (args.bed_photo, args.stack_photo)]
    if bed_photo is None or stack_photo is None:
        parser.error("Could not open both photos. Use readable JPG or PNG files.")

    try:
        scene = json.loads(args.scene.read_text(encoding="utf-8"))
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        bed_preview, bed = analyze_bed(bed_photo, scene["bed"], plan)
        stack_preview, stack = analyze_stack(stack_photo, scene["stack"], bed["next_slot"])
        args.output.mkdir(parents=True, exist_ok=True)
        for name, preview in (("bed", bed_preview), ("stack", stack_preview)):
            if not cv2.imwrite(str(args.output / f"{name}.png"), preview):
                raise OSError(f"Could not write the {name} preview.")
        result = {"bed": bed, "stack": stack}
        (args.output / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    except (KeyError, ValueError, OSError, np.linalg.LinAlgError, cv2.error) as error:
        parser.error(str(error))
    print(f"Bed counts: {bed['counts']}")
    print(f"Next slot: {bed['next_slot']}")
    print(f"Stack selection: {stack['selected_candidate']}")
    print(f"Results: {args.output}")


if __name__ == "__main__":
    main()
