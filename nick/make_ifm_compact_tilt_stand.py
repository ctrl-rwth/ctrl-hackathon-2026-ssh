"""Generate a low, indexed-tilt stand for the existing ifm O3R222 plate."""

import argparse
import json
from math import cos, radians, sin
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from manifold3d import CrossSection, Manifold
import numpy as np
import trimesh

from make_ifm_floor_stand import as_mesh, box, profile
from make_ifm_tripod_mount import bore, hole_centers, intrusion


ROOT = Path(__file__).resolve().parent.parent
NAME = "ifm-compact-tilt-stand"
ANGLES = (30, 45, 60, 75)
REFERENCE_ANGLE = 45
PIVOT = (0, 18, 73)
LOCK_RADIUS = 32
PLATE_STANDOFF = 16
PIN_CLEARANCE = 5.6
BASE_COLOR = (43, 86, 114, 255)
CRADLE_COLOR = (67, 122, 155, 255)


def translate_negative(part, offset):
    return part.translate(tuple(-value for value in offset))


def swing(part, down_angle):
    return (
        translate_negative(part, PIVOT)
        .rotate((REFERENCE_ANGLE - down_angle, 0, 0))
        .translate(PIVOT)
    )


def mount_pose(part, down_angle=REFERENCE_ANGLE):
    return (
        part.translate((0, 0, PLATE_STANDOFF))
        .rotate((-90 - down_angle, 0, 0))
        .translate(PIVOT)
    )


def pin_bore(y, z, diameter=PIN_CLEARANCE, width=46):
    return Manifold.cylinder(width, diameter / 2, circular_segments=48).rotate(
        (0, 90, 0)
    ).translate((-width / 2, y, z))


def side_profile(points, x, width):
    return CrossSection([points]).extrude(width).transform(
        ((0, 0, 1, x), (1, 0, 0, 0), (0, 1, 0, 0))
    )


def make_base():
    # The open front keeps the base out of the center of the downward view.
    rear = profile(140, 30, 9, y=-55)
    left = profile(21, 138, 9, y=-1).translate((-59.5, 0, 0))
    right = left.translate((119, 0, 0))
    web = profile(51, 51, 9, y=-33)
    outline = [
        (-46, 7), (-17, 7), (-14, 33), (-14, 58), (23, 64),
        (27, 68), (27, 78), (21, 83), (-24, 83), (-46, 48),
    ]
    fork = side_profile(outline, -17.5, 8) + side_profile(outline, 9.5, 8)
    base = rear + left + right + web + fork
    return base - pin_bore(PIVOT[1], PIVOT[2]) - pin_bore(PIVOT[1] - LOCK_RADIUS, PIVOT[2])


def rotated_centers(pattern, offset=(0, 0)):
    # The plate's long dimension lies along the pivot axis in this design.
    return [(-y, x) for x, y in hole_centers(pattern, offset)]


def make_cradle(plate):
    outer = rotated_centers(plate["outer_holes"]["measured_center_spacing_xy"])
    inner = plate["inner_holes"]
    inner_centers = rotated_centers(
        inner["nominal_center_spacing_xy"], inner["estimated_center_offset_from_outer_pattern_xy"]
    )
    frame = profile(101, 61, 10)
    for x in (-31.25, 31.25):
        frame -= profile(32.5, 36, 12, radius=2.5).translate((x, 0, -1))
    for x, y in outer:
        frame -= bore(x, y, 3.6, -1, 11)

    outline = [
        (-40, -20), (-27, -24), (-9, -14), (-1, -17), (6, -22),
        (21, -7), (22, 1), (8, 9), (-22, 15), (-39, 13),
    ]
    sector = side_profile([(y + PIVOT[1], z + PIVOT[2]) for y, z in outline], -9, 18)
    sector -= pin_bore(PIVOT[1], PIVOT[2])
    for angle in ANGLES:
        t = radians(angle - REFERENCE_ANGLE)
        sector -= pin_bore(PIVOT[1] - LOCK_RADIUS * cos(t), PIVOT[2] - LOCK_RADIUS * sin(t))
    cradle = mount_pose(frame) + sector

    recess = plate["printed_mount_recess_fit_check"]
    for x, y in inner_centers:
        gauge = bore(x, y, recess["suggested_initial_diameter"],
                     10 - recess["suggested_initial_depth"], 10.5)
        if intrusion(cradle, mount_pose(gauge)) > 0.01:
            raise ValueError("A window blocks camera screw-head clearance.")
    for x, y in outer:
        if intrusion(cradle, mount_pose(bore(x, y, 3.4, -4, 10.1))) > 0.01:
            raise ValueError("A plate bolt path is blocked.")
    return cradle


def verify_assembly(base, cradle, plate_face, camera):
    pivot_pin = pin_bore(PIVOT[1], PIVOT[2], diameter=5)
    lock_pin = pin_bore(PIVOT[1] - LOCK_RADIUS, PIVOT[2], diameter=5)
    for angle in range(min(ANGLES), max(ANGLES) + 1):
        tilted = swing(cradle, angle)
        plate = mount_pose(plate_face, angle)
        housing = mount_pose(camera, angle)
        for part in (tilted, plate, housing):
            if intrusion(base, part) > 0.01 or part.bounding_box()[2] < 0:
                raise ValueError(f"Base or floor interference at {angle} degrees.")
        if intrusion(tilted, plate) > 0.01:
            raise ValueError(f"Cradle interferes with plate seating at {angle} degrees.")
        if intrusion(tilted, pivot_pin) > 0.01:
            raise ValueError(f"The pivot bolt path is blocked at {angle} degrees.")
        if angle in ANGLES and intrusion(tilted, lock_pin) > 0.01:
            raise ValueError(f"The locking bolt path is blocked at {angle} degrees.")
        if angle in ANGLES:
            # Check the approximate central sightlines of both camera apertures.
            light_paths = [mount_pose(bore(x, 0, 1.5, 40, 200), angle) for x in (-24, 18)]
            if any(intrusion(base, path) > 0.01 for path in light_paths):
                raise ValueError(f"The base blocks a camera sightline at {angle} degrees.")
    print("Clearance checked through the 30–75 degree sweep and at all four lock positions.")


def write_stl(solid, path, color):
    if len(solid.decompose()) != 1:
        raise ValueError(f"{path.name} must be one connected solid.")
    mesh = as_mesh(solid, color)
    mesh.apply_translation((0, 0, -mesh.bounds[0, 2]))
    mesh.export(path)
    saved = trimesh.load_mesh(path)
    if not (saved.is_volume and saved.body_count == 1 and np.isclose(saved.bounds[0, 2], 0)):
        raise ValueError(f"{path.name} did not round-trip as a printable solid.")
    if np.any(saved.extents > (325, 320, 325)):
        raise ValueError(f"{path.name} exceeds the H2D build volume.")
    print(f"{path.name}: {np.round(saved.extents, 1)} mm, watertight")


def write_preview(base, cradle, plate_face, camera, output, angle=60):
    scene = trimesh.Scene()
    gold = (190, 148, 75, 255)
    components = [
        ("base", base, BASE_COLOR),
        ("cradle", swing(cradle, angle), CRADLE_COLOR),
        ("metal plate", mount_pose(plate_face, angle), (180, 192, 203, 255)),
        ("camera", mount_pose(camera, angle), (39, 47, 54, 255)),
        ("pivot bolt", pin_bore(PIVOT[1], PIVOT[2], 5, 41), gold),
        ("lock bolt", pin_bore(PIVOT[1] - LOCK_RADIUS, PIVOT[2], 5, 41), gold),
    ]
    for x, radius in ((-24, 6), (18, 4.5)):
        optical_window = mount_pose(bore(x, 0, 2 * radius, 38.7, 40), angle)
        components.append((f"illustrative lens {x}", optical_window, (19, 24, 30, 255)))
    for name, solid, color in components:
        scene.add_geometry(as_mesh(solid, color), node_name=name, geom_name=name)
    scene.apply_scale(0.001)
    scene.export(output / f"assembly-{angle}deg.glb")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plate", type=Path, default=ROOT / "data" / "ifm-loan-camera-plate.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "3dmodel" / NAME)
    args = parser.parse_args()
    plate = json.loads(args.plate.read_text(encoding="utf-8"))
    if plate["units"] != "mm":
        raise ValueError("Plate dimensions must be in millimeters.")
    base, cradle = make_base(), make_cradle(plate)
    width, length = plate["plate"]["measured_outline_xy"]
    thickness = plate["plate"]["measured_thickness"]
    plate_face = box(length, width, 10, 10 + thickness)
    camera = box(90, 31, 10 + thickness, 10 + thickness + 26)
    verify_assembly(base, cradle, plate_face, camera)
    args.output.mkdir(parents=True, exist_ok=True)
    base_stl, cradle_stl = (args.output / name for name in ("base.stl", "camera-cradle.stl"))
    write_stl(base, base_stl, BASE_COLOR)
    # Flip the flat metal-plate face to the bottom for printing.
    write_stl(cradle.rotate((270 + REFERENCE_ANGLE, 0, 0)), cradle_stl, CRADLE_COLOR)
    for angle in ANGLES:
        write_preview(base, cradle, plate_face, camera, args.output, angle)
    notes = args.output / "print-notes.txt"
    notes.write_text(
        "IFM O3R222 COMPACT TILT STAND\n"
        "\n"
        "Print one base and one camera cradle. The U-shaped base is 140 x 138 mm. "
        "The head locks at 30, 45, 60 or 75 degrees below horizontal. The original "
        "metal plate uses four outer M3 bolts on its 48.5 x 88 mm pattern. The "
        "windows give the four inner camera screw heads clearance.\n"
        "\n"
        "Print flat in the supplied orientations at 100% scale in mm. H2D starting "
        "settings: PETG, 0.4 mm nozzle, 0.20 mm layers, 5 walls and 35-40% infill. "
        "Use removable build-plate supports under any overhanging fork or cradle "
        "faces flagged by the slicer. Check the small horizontal pin holes.\n"
        "\n"
        "Hardware: two M5 x 45 mm metal bolts with washers and locknuts. One is the "
        "pivot and the second is the angle lock. Use four M3 x 18 mm metal bolts "
        "with washers and nuts for the original metal plate.\n"
        "\n"
        "Install the cradle between the base cheeks and insert the pivot bolt. "
        "Support the camera when changing angles. Rotate the cradle until a matching "
        "hole lines up with the rear lock hole of the base. Pass the second M5 bolt "
        "through both cheeks and the cradle, then secure both nuts. Check for play. "
        "Attach the existing metal plate to the cradle with the M3 bolts.\n"
        "\n"
        "For a higher viewpoint use a rigid, level platform with full support under "
        "the stand. Place the camera toward the front edge of the platform for "
        "steep views. Anchor the cable with slack to avoid pulling on the head.\n"
        "\n"
        "Digital fit was checked through the adjustment range. Test print the joint, "
        "check screw access and dry-fit with a dummy load before using the camera. "
        "Physical load, stiffness and camera framing remain untested.\n",
        encoding="utf-8",
    )
    with ZipFile(args.output / f"{NAME}.zip", "w", compression=ZIP_DEFLATED) as bundle:
        for path in (base_stl, cradle_stl, notes):
            bundle.write(path, path.name)


if __name__ == "__main__":
    main()
