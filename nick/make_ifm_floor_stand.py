"""Build a freestanding, printable O3R222 camera stand in millimeters."""

import argparse
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from manifold3d import CrossSection, Manifold
import numpy as np
import trimesh

from make_ifm_tripod_mount import bore, hole_centers, intrusion, rounded_rectangle


ROOT = Path(__file__).resolve().parent.parent
NAME = "ifm-fixed-floor-stand"
POST_WIDTH = 30
POST_LENGTH = 220
POST_SOCKET = 30.8
POST_PIN_DIAMETER = 5.6
POST_PIN_FROM_END = 20
BASE_THICKNESS = 10
HEAD_ANGLE = -135
HEAD_FRAME_ORIGIN = (0, 50, 80)
PART_COLORS = {
    "base": (42, 78, 101, 255),
    "mast-section": (62, 113, 145, 255),
    "mast-collar": (33, 65, 88, 255),
    "camera-head": (38, 86, 114, 255),
}


def box(width, depth, bottom, top, x=0, y=0):
    return Manifold.cube((width, depth, top - bottom)).translate(
        (x - width / 2, y - depth / 2, bottom)
    )


def pin_bore(height, diameter=POST_PIN_DIAMETER):
    return Manifold.cylinder(48, diameter / 2, circular_segments=48).rotate((0, 90, 0)).translate(
        (-24, 0, height)
    )


def profile(width, depth, height, y=0, radius=3):
    return rounded_rectangle(width, depth, radius).extrude(height).translate((0, y, 0))


def make_base():
    spine = profile(46, 248, BASE_THICKNESS, -12)
    front = profile(242, 26, BASE_THICKNESS, 99)
    rear = profile(242, 26, BASE_THICKNESS, -122)
    ballast_rail = profile(242, 26, BASE_THICKNESS, -49)
    socket = profile(42, 42, 42).translate((0, 0, BASE_THICKNESS - 1))
    shoulder = (
        CrossSection.square((60, 60), center=True)
        .extrude(17, scale_top=(0.7, 0.7))
        .translate((0, 0, BASE_THICKNESS - 1))
    )
    cavity = box(POST_SOCKET, POST_SOCKET, BASE_THICKNESS, 54)
    pin = pin_bore(BASE_THICKNESS + POST_PIN_FROM_END)
    return (spine + front + rear + ballast_rail + socket + shoulder) - cavity - pin


def make_mast():
    outside = profile(POST_WIDTH, POST_WIDTH, POST_LENGTH, radius=1.5)
    inside = profile(19, 19, POST_LENGTH + 2, radius=2).translate((0, 0, -1))
    return outside - inside - pin_bore(20) - pin_bore(200)


def make_collar():
    outside = profile(42, 42, 80)
    inside = box(POST_SOCKET, POST_SOCKET, -1, 81)
    return outside - inside - pin_bore(20) - pin_bore(60)


def head_frame_pose(part):
    return part.rotate((HEAD_ANGLE, 0, 0)).translate(HEAD_FRAME_ORIGIN)


def make_camera_head(plate):
    outer = hole_centers(plate["outer_holes"]["measured_center_spacing_xy"])
    inner = plate["inner_holes"]
    inner_centers = hole_centers(
        inner["nominal_center_spacing_xy"], inner["estimated_center_offset_from_outer_pattern_xy"]
    )
    frame = profile(61, 101, 10)
    for y in (-31.25, 31.25):
        frame -= profile(36, 32.5, 12, y=y, radius=2.5).translate((0, 0, -1))
    for x, y in outer:
        frame -= bore(x, y, 3.6, -1, 11)

    socket = profile(40, 42, 53)
    socket_cavity = box(POST_SOCKET, POST_SOCKET, -1, 41)
    # Turn the extruded polygon into a centered brace in the vertical Y/Z plane.
    brace_outline = [(-20, 18), (10, 40), (31, 60), (49, 78), (48, 84), (19, 83), (-20, 50)]
    brace = CrossSection([brace_outline]).extrude(28).transform(
        ((0, 0, 1, -14), (1, 0, 0, 0), (0, 1, 0, 0))
    )
    head = (socket + brace + head_frame_pose(frame)) - socket_cavity - pin_bore(20)
    for x, y in inner_centers:
        if intrusion(head, head_frame_pose(bore(x, y, 6.5, 6.5, 10.5))) > 0.01:
            raise ValueError("Camera screw head clearance is blocked.")
    for x, y in outer:
        gauge = head_frame_pose(bore(x, y, 3.4, -0.1, 10.1))
        nut_space = head_frame_pose(bore(x, y, 7.5, -6, -0.1))
        if intrusion(head, gauge) > 0.01 or intrusion(head, nut_space) > 0.01:
            raise ValueError("A camera plate hole or nut seat is blocked.")
    return head


def as_mesh(solid, color):
    data = solid.to_mesh()
    mesh = trimesh.Trimesh(vertices=data.vert_properties[:, :3], faces=data.tri_verts)
    mesh.visual.face_colors = color
    return mesh


def print_mesh(solid, name, output):
    if solid.is_empty() or len(solid.decompose()) != 1:
        raise ValueError(f"{name} is not one solid.")
    mesh = as_mesh(solid, PART_COLORS[name])
    mesh.apply_translation((0, 0, -mesh.bounds[0, 2]))
    path = output / f"{name}.stl"
    mesh.export(path)
    checked = trimesh.load_mesh(path)
    if not (checked.is_volume and checked.body_count == 1):
        raise ValueError(f"{name} did not round-trip as a watertight STL.")
    if np.any(checked.extents > (325, 320, 325)):
        raise ValueError(f"{name} exceeds the H2D build volume.")
    print(f"{path.name}: {np.round(checked.extents, 1)} mm, watertight")
    return path


def assembly(parts, plate):
    lower_start = BASE_THICKNESS
    upper_start = lower_start + POST_LENGTH
    head_start = upper_start + POST_LENGTH - 40
    poses = {
        "base": ("base", 0),
        "lower mast": ("mast-section", lower_start),
        "upper mast": ("mast-section", upper_start),
        "mast collar": ("mast-collar", upper_start - 40),
        "camera head": ("camera-head", head_start),
    }
    model = {}
    for name, (part_name, height) in poses.items():
        model[name] = (parts[part_name].translate((0, 0, height)), PART_COLORS[part_name])
    fit_pairs = [
        ("base", "lower mast"), ("lower mast", "mast collar"),
        ("upper mast", "mast collar"), ("upper mast", "camera head"),
    ]
    for left, right in fit_pairs:
        if intrusion(model[left][0], model[right][0]) > 0.05:
            raise ValueError(f"The {left} and {right} interfere.")
    for z in (30, 210, 250, 430):
        test_pin = pin_bore(z, diameter=5)
        if any(intrusion(part, test_pin) > 0.05 for part, _ in model.values()):
            raise ValueError(f"The M5 bolt at Z={z} is blocked.")

    width, length = plate["plate"]["measured_outline_xy"]
    thickness = plate["plate"]["measured_thickness"]
    metal = box(width, length, 10, 10 + thickness)
    camera = box(31, 90, 10 + thickness, 10 + thickness + 26)
    # Only the printable parts are exported as STLs. These visual envelopes
    # show the existing camera, metal plate and rear ballast in the assembly.
    for name, part, color in (
        ("metal camera plate", metal, (175, 188, 198, 255)),
        ("loan camera", camera, (42, 47, 52, 255)),
        ("camera face", box(26, 84, 10 + thickness + 26, 10 + thickness + 27), (54, 60, 66, 255)),
    ):
        model[name] = (head_frame_pose(part).translate((0, 0, head_start)), color)
    for x, y, radius in ((0, -24, 6), (0, 18, 4.5)):
        optic = head_frame_pose(bore(x, y, 2 * radius, 38.9, 40)).translate((0, 0, head_start))
        model[f"visual lens {y}"] = (optic, (22, 26, 31, 255))
    model["rear ballast paver"] = (box(195, 95, 10, 88, y=-90), (144, 120, 95, 255))
    scene = trimesh.Scene()
    for name, (solid, color) in model.items():
        scene.add_geometry(as_mesh(solid, color), node_name=name, geom_name=name)
    return scene


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plate", type=Path, default=ROOT / "data" / "ifm-loan-camera-plate.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "3dmodel" / NAME)
    args = parser.parse_args()
    plate = json.loads(args.plate.read_text(encoding="utf-8"))
    if plate["units"] != "mm":
        raise ValueError("Plate dimensions must be in millimeters.")
    parts = {
        "base": make_base(),
        "mast-section": make_mast(),
        "mast-collar": make_collar(),
        "camera-head": make_camera_head(plate),
    }
    preview = assembly(parts, plate)
    args.output.mkdir(parents=True, exist_ok=True)
    files = [print_mesh(part, name, args.output) for name, part in parts.items()]
    preview.apply_scale(0.001)
    preview.export(args.output / "assembly.glb")

    notes = args.output / "print-notes.txt"
    notes.write_text(
        "IFM O3R222 FREESTANDING FLOOR STAND\n"
        "\n"
        "Print five pieces from four STLs. No tripod is required. The existing "
        "metal camera plate attaches directly to the head. The camera looks down "
        "and forward at 45 degrees from vertical for a nearby paving patch. The "
        "approximate lens center height is 460 mm above the floor. Add one paver as rear "
        "ballast. The base is approximately 242 x 248 mm.\n"
        "\n"
        "PRINT AT 100% SCALE IN MM\n"
        "- base.stl x1. Flat base down, socket open up.\n"
        "- mast-section.stl x2. Upright in the supplied orientation. Add a brim "
        "and check slicer preview for the small cross holes.\n"
        "- mast-collar.stl x1. Stand upright with the square through-hole vertical.\n"
        "- camera-head.stl x1. Socket end down. Use removable build-plate support "
        "under the sloping frame and inside the socket as indicated by the slicer.\n"
        "H2D starting settings: PETG, 0.4 mm nozzle, 0.20 mm layers, 5 walls and "
        "35-40% infill. All STLs have been checked as watertight meshes.\n"
        "\n"
        "HARDWARE\n"
        "- Four M5 x 55 mm metal bolts, M5 nuts, and M5 flat washers for the base, "
        "collar and head connections. Confirm the nut and washer stack still "
        "leaves threads visible past the nut.\n"
        "- Four M3 x 18 mm metal bolts, M3 nuts and M3 flat washers for the "
        "metal camera plate. The plate uses its 48.5 x 88 mm outer holes.\n"
        "- One ~195 x 95 mm paver across the two rear rails as ballast.\n"
        "\n"
        "ASSEMBLE AND DRY-FIT\n"
        "1. Bolt the first mast section into the base socket. Join the second "
        "mast section with the collar and two M5 bolts. Fit the head and its "
        "last M5 bolt. Finger-align the matching holes before tightening.\n"
        "2. Fit the existing camera and its metal plate with the four M3 "
        "fasteners. Check that the two windows clear the protruding camera "
        "screw heads and that the plate sits flat.\n"
        "3. Put a paver across both rear rails. Place the stand on a stable "
        "surface, shim if needed, then verify it does not rock or tip during "
        "normal handling. Secure the camera cable to the mast with slack and "
        "keep the assembly outside the arm's travel.\n"
        "\n"
        "Status: digital geometry and joint clearance checked. Slicing, physical "
        "fit, stiffness, ballast stability, and camera framing still need a lab "
        "check before use.\n",
        encoding="utf-8",
    )
    with ZipFile(args.output / f"{NAME}.zip", "w", compression=ZIP_DEFLATED) as bundle:
        for path in [*files, notes]:
            bundle.write(path, path.name)


if __name__ == "__main__":
    main()
