"""Export a flat-printing tripod mount for the ifm loan camera plate."""

import argparse
import json
from math import sqrt
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from manifold3d import CrossSection, Manifold, OpType
import numpy as np
import trimesh


ROOT = Path(__file__).resolve().parent.parent
STEM = "ifm-fixed-tripod-mount"
BODY_WXY = (61, 101)
BODY_HEIGHT = 10
WINDOW_XY = (36, 32.5)
WINDOW_CENTER_Y = 31.25
M3_CLEARANCE = 3.6
TRIPOD_CLEARANCE = 6.8
NUT_POCKET_ACROSS_FLATS = 11.65
NUT_SEAT_HEIGHT = 2.5
SEGMENTS = 64


def rounded_rectangle(width, length, radius):
    return CrossSection.square((width - 2 * radius, length - 2 * radius), center=True).offset(
        radius, circular_segments=SEGMENTS
    )


def hole_centers(pitch, offset=(0, 0)):
    return [
        (offset[0] + sign_x * pitch[0] / 2, offset[1] + sign_y * pitch[1] / 2)
        for sign_y in (-1, 1)
        for sign_x in (-1, 1)
    ]


def bore(x, y, diameter, bottom, top):
    return Manifold.cylinder(top - bottom, diameter / 2, circular_segments=SEGMENTS).translate(
        (x, y, bottom)
    )


def intrusion(model, clearance):
    return Manifold.batch_boolean([model, clearance], OpType.Intersect).volume()


def make_mount(plate):
    outer = plate["outer_holes"]["measured_center_spacing_xy"]
    inner = plate["inner_holes"]
    outer_centers = hole_centers(outer)
    inner_centers = hole_centers(
        inner["nominal_center_spacing_xy"], inner["estimated_center_offset_from_outer_pattern_xy"]
    )
    body = rounded_rectangle(*BODY_WXY, radius=3).extrude(BODY_HEIGHT)
    windows = [
        rounded_rectangle(*WINDOW_XY, radius=2.5)
        .extrude(BODY_HEIGHT + 2)
        .translate((0, y, -1))
        for y in (-WINDOW_CENTER_Y, WINDOW_CENTER_Y)
    ]
    plate_bores = [bore(x, y, M3_CLEARANCE, -1, BODY_HEIGHT + 1) for x, y in outer_centers]
    tripod_bore = bore(0, 0, TRIPOD_CLEARANCE, -1, BODY_HEIGHT + 1)
    nut_radius = NUT_POCKET_ACROSS_FLATS / sqrt(3)
    nut_pocket = (
        CrossSection.circle(nut_radius, circular_segments=6)
        .extrude(BODY_HEIGHT - NUT_SEAT_HEIGHT + 1)
        .translate((0, 0, NUT_SEAT_HEIGHT))
    )
    model = Manifold.batch_boolean(
        [body, *windows, *plate_bores, tripod_bore, nut_pocket], OpType.Subtract
    )
    if model.is_empty() or len(model.decompose()) != 1:
        raise ValueError("Expected a single connected solid.")

    recess = plate["printed_mount_recess_fit_check"]
    for x, y in inner_centers:
        gauge = bore(
            x, y, recess["suggested_initial_diameter"],
            BODY_HEIGHT - recess["suggested_initial_depth"], BODY_HEIGHT + 1,
        )
        if intrusion(model, gauge) > 1e-6:
            raise ValueError(f"Camera screw-head clearance is blocked at {(x, y)}.")

    # The nut seats on a printed shoulder around the tripod screw bore.
    if intrusion(model, bore(0, 0, 10, 0.5, NUT_SEAT_HEIGHT - 0.5)) < 10:
        raise ValueError("The tripod nut requires a solid bearing shoulder.")
    if any(intrusion(model, bore(x, y, 3.4, 0, BODY_HEIGHT)) > 1e-6 for x, y in outer_centers):
        raise ValueError("A plate bolt bore is blocked.")
    if intrusion(model, bore(0, 0, 6.35, 0, BODY_HEIGHT)) > 1e-6:
        raise ValueError("The tripod screw bore is blocked.")
    return model


def export_mount(model, output):
    stl = output / f"{STEM}.stl"
    mesh_data = model.to_mesh()
    mesh = trimesh.Trimesh(vertices=mesh_data.vert_properties[:, :3], faces=mesh_data.tri_verts)
    mesh.export(stl)
    reloaded = trimesh.load_mesh(stl)
    if not (
        reloaded.is_watertight
        and reloaded.is_winding_consistent
        and reloaded.body_count == 1
        and reloaded.volume > 0
        and np.allclose(reloaded.extents, (*BODY_WXY, BODY_HEIGHT), atol=0.05)
        and np.isclose(reloaded.bounds[0, 2], 0)
    ):
        raise ValueError("The exported STL did not pass the mesh checks.")
    return stl


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plate", type=Path, default=ROOT / "data" / "ifm-loan-camera-plate.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "3dmodel" / STEM)
    args = parser.parse_args()
    plate = json.loads(args.plate.read_text(encoding="utf-8"))
    if plate["units"] != "mm":
        raise ValueError("Plate dimensions must be in millimeters.")
    args.output.mkdir(parents=True, exist_ok=True)
    model = make_mount(plate)
    stl = export_mount(model, args.output)
    print(f"{stl} | watertight, positive volume, 61 x 101 x 10 mm")

    notes = args.output / "print-notes.txt"
    notes.write_text(
        "IFM O3R222 FIXED TRIPOD MOUNT\n"
        "\n"
        "For a stationary photo tripod with a 1/4-20 UNC camera screw. The existing "
        "59 x 99 x 2.8 mm metal camera plate attaches to the printed frame. The "
        "frame uses the plate's 48.5 x 88 mm outer M3 pattern and two open windows "
        "to clear the inner camera screw heads.\n"
        "\n"
        "PRINT\n"
        "Print one part at 100% scale in millimeters. On the Bambu H2D, start with "
        "PETG, a 0.4 mm nozzle, 0.20 mm layers, 5 walls, 5 top/bottom layers, "
        "and 40% infill. Use the STL orientation, with the flat tripod face down "
        "and the hex pocket open upward. The geometry has no enclosed overhangs.\n"
        "\n"
        "HARDWARE\n"
        "- One regular steel 1/4-20 UNC hex nut, nominally 7/16 in across flats.\n"
        "- A compatible tripod camera screw projecting 8-9 mm above the tripod's "
        "seating face. This includes the 2.5 mm printed nut shoulder. Check the "
        "actual tripod. A shorter screw needs a compatible longer replacement.\n"
        "- Four M3 x 18 mm metal bolts, four standard M3 hex nuts, and M3 flat "
        "washers. Verify the bolts fit through the original plate and the "
        "selected hardware leaves threads visible past each nut.\n"
        "\n"
        "ASSEMBLY AND FIT CHECK\n"
        "1. Drop the 1/4-20 nut into the open hex pocket on the camera side. "
        "Fasten the frame to the tripod screw by hand. Check for solid seating "
        "and that the screw tip remains below the camera-side face.\n"
        "2. Set the assembled camera and metal plate onto the frame. Fit four M3 "
        "bolts through the plate's outer holes and the frame, then secure them "
        "with washers and nuts on the exposed face. The metal plate should sit "
        "flat without rocking. Check nut access against the tripod head.\n"
        "3. Check that the assembly stays put when the tripod head is tilted. "
        "Secure the cable to the stand with enough slack at the camera.\n"
        "\n"
        "Status: STL geometry and clearances checked digitally. Physical fit "
        "with the lab's plate, tripod head, and hardware remains to be checked.\n",
        encoding="utf-8",
    )
    with ZipFile(args.output / f"{STEM}.zip", "w", compression=ZIP_DEFLATED) as bundle:
        bundle.write(stl, stl.name)
        bundle.write(notes, notes.name)


if __name__ == "__main__":
    main()
