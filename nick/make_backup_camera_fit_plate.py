"""Make the team's own-camera fit plate for the compact camera stand."""

import argparse
import json
from math import sqrt
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from manifold3d import CrossSection
import numpy as np
import trimesh

from make_ifm_floor_stand import as_mesh
from make_ifm_tripod_mount import bore, hole_centers, intrusion, rounded_rectangle


ROOT = Path(__file__).resolve().parent.parent
STEM = "backup-camera-fit-plate"
BRACKET_HOLES = {"A": [0, 0], "B": [27, 0], "C": [7, 7], "D": [21, 7]}
BRACKET_THICKNESS = 3
PLATE_THICKNESS = 7
NUT_THICKNESS = 2.4
NUT_SEAT = 3
NUT_POCKET_FLATS = 5.9
NUT_FLATS = 5.5
M3_CLEARANCE = 3.6
WASHER_THICKNESS = 0.5
CAMERA_BOLT_LENGTH = 10


def centered_camera_centers():
    # In the view from the mount side, reported X is right and reported Y is down.
    xy = np.asarray(list(BRACKET_HOLES.values()), dtype=float)
    xy[:, 1] *= -1
    center = (xy.min(axis=0) + xy.max(axis=0)) / 2
    return xy - center


def nut_hex(flats, height, x, y, bottom):
    return CrossSection.circle(flats / sqrt(3), circular_segments=6).extrude(height).translate(
        (x, y, bottom)
    )


def build_plate(loan):
    short, long = loan["plate"]["measured_outline_xy"]
    short_pitch, long_pitch = loan["outer_holes"]["measured_center_spacing_xy"]
    stand_pattern = hole_centers((long_pitch, short_pitch))
    camera_pattern = centered_camera_centers()
    solid = rounded_rectangle(long, short, 3).extrude(PLATE_THICKNESS)
    for x, y in [*stand_pattern, *camera_pattern]:
        solid -= bore(x, y, M3_CLEARANCE, -1, PLATE_THICKNESS + 1)
    for x, y in camera_pattern:
        solid -= nut_hex(NUT_POCKET_FLATS, PLATE_THICKNESS - NUT_SEAT + 1, x, y, NUT_SEAT)

    penetration = CAMERA_BOLT_LENGTH - BRACKET_THICKNESS - WASHER_THICKNESS
    if not NUT_SEAT + NUT_THICKNESS < penetration <= PLATE_THICKNESS - 0.4:
        raise ValueError("Choose a camera screw that engages the nut and keeps the back flat.")
    for x, y in camera_pattern:
        seated_nut = nut_hex(NUT_FLATS, NUT_THICKNESS, x, y, NUT_SEAT)
        if intrusion(solid, seated_nut) > 1e-6:
            raise ValueError("Nut fit is blocked.")
    for x, y in [*stand_pattern, *camera_pattern]:
        if intrusion(solid, bore(x, y, 3.0, 0, PLATE_THICKNESS)) > 1e-6:
            raise ValueError("A screw path is blocked.")
    return solid, camera_pattern, (long, short, PLATE_THICKNESS), penetration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--loan-plate", type=Path, default=ROOT / "data" / "ifm-loan-camera-plate.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "3dmodel" / STEM)
    args = parser.parse_args()
    loan = json.loads(args.loan_plate.read_text(encoding="utf-8"))
    if loan["units"] != "mm":
        raise ValueError("Expected millimeter measurements.")
    solid, pattern, extents, penetration = build_plate(loan)
    args.output.mkdir(parents=True, exist_ok=True)
    stl = args.output / f"{STEM}.stl"
    as_mesh(solid, (43, 86, 114, 255)).export(stl)
    mesh = trimesh.load_mesh(stl)
    if not (mesh.is_volume and mesh.body_count == 1 and np.allclose(mesh.extents, extents)):
        raise ValueError("The exported plate failed the solid mesh checks.")
    notes = args.output / "print-notes.txt"
    notes.write_text(
        "BACKUP CAMERA FIT PLATE\n"
        "\n"
        "This PETG plate mates the team's K381790-110 camera bracket to the compact "
        "tilt stand. It is 99 x 59 x 7 mm. The 88 x 48.5 mm outer M3 pattern is "
        "the same as on the existing stand cradle. The inner pattern is centered "
        "and based on the team's hand measurements.\n"
        "\n"
        "Print in the supplied orientation, flat face down and hex pockets up, "
        "at 100% scale in mm. Start with PETG, a 0.4 mm nozzle, 0.20 mm layers, "
        "and five walls. The flat plate and open pockets require no internal support.\n"
        "\n"
        "Camera side: use four M3 x 10 mm screws, 0.5 mm M3 washers under their "
        "heads, and four standard steel M3 hex nuts (5.5 mm across flats and "
        "2.4 mm thick) in the rear pockets. Insert screws from the camera side "
        "through its black bracket, with the heads facing the camera. With the "
        "reported 3 mm bracket thickness, the screw tips should end 0.5 mm below "
        "the mount face. Verify the actual screws and washers and check with a straightedge.\n"
        "\n"
        "Stand side: use four M3 x 25 mm bolts with nuts and washers through the "
        "plate and the existing 10 mm tilt cradle. Check tool access and thread engagement.\n"
        "\n"
        "Status: digitally checked fit prototype. Confirm the hand-measured hole "
        "pattern and bracket footprint against the physical camera. All four "
        "screws should enter without force and the two mating faces should lie flat.\n",
        encoding="utf-8",
    )
    spec = args.output / "measurements.json"
    spec.write_text(json.dumps({
        "units": "mm",
        "camera_holes_from_A_cable_right_x_right_y_down": BRACKET_HOLES,
        "bracket_thickness": BRACKET_THICKNESS,
        "bracket_face_outline": None,
        "measurement_note": "Hand readings were interpreted as centimeters and converted to mm.",
        "plate_outline_long_short_thickness": extents,
        "stand_hole_pitch_long_short": list(reversed(loan["outer_holes"]["measured_center_spacing_xy"])),
        "camera_holes_xy_from_plate_center_viewed_from_mount_side": pattern.tolist(),
        "camera_screw_length": CAMERA_BOLT_LENGTH,
        "camera_screw_washer_thickness": WASHER_THICKNESS,
        "modeled_screw_tip_clearance_from_mount_face": PLATE_THICKNESS - penetration,
        "status": "geometry checked; physical fit pending",
    }, indent=2) + "\n", encoding="utf-8")
    with ZipFile(args.output / f"{STEM}.zip", "w", compression=ZIP_DEFLATED) as bundle:
        for path in (stl, notes, spec):
            bundle.write(path, path.name)
    print(f"{stl}: watertight, {extents} mm; camera bolt rear clearance {PLATE_THICKNESS - penetration:.1f} mm.")


if __name__ == "__main__":
    main()
