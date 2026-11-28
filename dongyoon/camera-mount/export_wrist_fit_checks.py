"""Export independent robot-face and camera-fit / sightline test fixtures."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import make_wrist_l_bracket_preview as cad
from export_wrist_print_candidates import camera_mount_check, export, no_overlap


OUTPUT = cad.ROOT / "data" / "3dmodel" / "fit_checks"
THICKNESS = 3.2
ROBOT_COUPON_OPENING = cad.DESIGN["robot_face_coupon_u_cut_diameter_mm"]
M8_TEST_SLOT_WIDTH = 8.6
M8_TEST_SLOT_TRAVEL = 6
CAMERA_RAIL_CENTERS = (-48, 48)
CAMERA_RAIL_WIDTH = 12
CAMERA_DATUM_TAB_DEPTH = 4
CAMERA_RAIL_RIB_WIDTH = 3.2
CAMERA_RAIL_RIB_HEIGHT = 10


def robot_coupon():
    solid = cad.robot_face(
        cad.BOLT_CENTERS_YZ, (cad.SHELF_BOTTOM, cad.WEB_TOP),
        ROBOT_COUPON_OPENING, cad.HOSE_RELIEF_RADIUS,
        thickness=THICKNESS, pad_depth=THICKNESS, slot_width=M8_TEST_SLOT_WIDTH,
        travel=M8_TEST_SLOT_TRAVEL,
    )
    for y, z in cad.BOLT_CENTERS_YZ:
        for offset in (-M8_TEST_SLOT_TRAVEL, 0, M8_TEST_SLOT_TRAVEL):
            probe = cad.bore_x(0, y + offset, z, THICKNESS, 4)
            assert no_overlap(probe, solid), (y, z, offset)
    return solid


def camera_coupon():
    plate = cad.CAMERA_PLATE
    outline = plate["outline"]["design_xy_short_long_mm"]
    dx, _ = plate["outer_holes"]["pattern_center_from_plate_corner_xy_mm"]
    plate_left = cad.CAMERA_X - dx
    plate_right = plate_left + outline[0]
    # Preserve the shelf interface but keep only two narrow reference rails.
    # Their rear faces reproduce the steel contact plane, without a robot mount.
    crop = cad.box(
        (plate_left - 1, plate_right + 1),
        (-cad.DESIGN["shelf_y_span_mm"] / 2, cad.DESIGN["shelf_y_span_mm"] / 2),
        (cad.SHELF_BOTTOM, cad.SHELF_BOTTOM + THICKNESS),
    )
    solid = cad.bracket(plate) ^ crop
    datum_z = cad.BOLT_CENTERS_YZ[0][1]
    assert all(z == datum_z for _, z in cad.BOLT_CENTERS_YZ)
    for y in CAMERA_RAIL_CENTERS:
        rail_y = (y - CAMERA_RAIL_WIDTH / 2, y + CAMERA_RAIL_WIDTH / 2)
        solid += cad.box((0, plate_left + 1), rail_y, (cad.SHELF_BOTTOM, cad.SHELF_BOTTOM + THICKNESS))
        solid += cad.box((0, CAMERA_DATUM_TAB_DEPTH), rail_y, (cad.SHELF_BOTTOM, datum_z))
        solid += cad.box(
            (CAMERA_DATUM_TAB_DEPTH - 0.5, plate_left - 2),
            (y - CAMERA_RAIL_RIB_WIDTH / 2, y + CAMERA_RAIL_RIB_WIDTH / 2),
            (cad.SHELF_BOTTOM + THICKNESS - 0.2, cad.SHELF_BOTTOM + THICKNESS + CAMERA_RAIL_RIB_HEIGHT),
        )
    camera_mount_check(solid)
    paver = json.loads((cad.ROOT / "data" / "paving_geometry.json").read_text())["pavers"]["rectangular"]
    reference = cad.assembly(solid, paver, plate, cad.MEASUREMENTS["ifm_camera"])
    for name in (
        "Existing bent L-shaped suction tool steel plate", "Existing protruding screw heads",
        "Suction hoses, proposed edge routing", "Existing vacuum fitting locations on the return",
        "The gray metal camera plate", "Camera housing", "Camera cable", "Outer M3 plate fasteners",
    ):
        assert no_overlap(reference[name][0], solid), name
    assert solid.bounding_box()[0] == 0
    return solid


def export_coupons(output_dir):
    export(
        "01_robot_face_coupon", robot_coupon(),
        {
            "role": "Independent hand-fit check. Keep the robot stationary.",
            "test": "Check both M8 passage paths, central screw heads, and side hose route at the steel mating face.",
            "thickness_mm": THICKNESS,
            "central_opening_diameter_mm": ROBOT_COUPON_OPENING,
            "nominal_slot_center_spacing_mm": cad.DESIGN["robot_hole_center_spacing_mm"],
            "hose_relief_radius_mm": cad.HOSE_RELIEF_RADIUS,
            "gauge_m8_slots_width_length_mm": [M8_TEST_SLOT_WIDTH, M8_TEST_SLOT_WIDTH + 2 * M8_TEST_SLOT_TRAVEL],
            "fit_limit": "Wide gauge slots check approximate position on the common row. They do not certify the final bolt centers, sleeve fit, or shelf-to-tool spacing.",
            "feedback": "Record both hole center coordinates from one common corner, plus the nearest edge or feature that touches the coupon.",
        },
        flat_face=True, output_dir=output_dir,
    )
    export(
        "02_camera_plate_coupon", camera_coupon(),
        {
            "role": "Independent bench fit and field-of-view check using the real loan camera and a separately supported paver.",
            "test": "Fit the four upward M3 screws and check that the plate sits flush. Hold the two rear datum faces against the stationary steel mounting plane and align the tab tops with the bolt-center row. Support the camera end and the paver independently. Compare camera frames with and without the paver in the intended pickup and placement poses.",
            "thickness_mm": THICKNESS,
            "printed_m3_hole_diameter_mm": cad.CAMERA_PLATE["outer_holes"]["printed_bracket_through_diameter_mm"],
            "outer_pitch_long_short_mm": [88, 48.5],
            "head_window_xy_mm": cad.DESIGN["camera_head_window_size_xy_mm"],
            "steel_datum_to_camera_outer_pattern_center_mm": cad.CAMERA_X,
            "datum_tab_top_to_plate_contact_plane_mm": cad.BOLT_CENTERS_YZ[0][1] - cad.SHELF_BOTTOM,
            "fit_limit": "Static bench jig only. It recreates the nominal design position, not measured field calibration, full cable motion clearance or load capacity.",
            "feedback": "Record binding or seating gaps, and save frames with and without the paver. If the target is blocked, record the measured outward shift that clears the desired view.",
        },
        output_dir=output_dir,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    output = parser.parse_args().output_dir
    output.mkdir(parents=True, exist_ok=True)

    # Complete geometry and STL validation for both coupons before publishing.
    with TemporaryDirectory(prefix=".fit-check-", dir=output) as stage:
        staged = Path(stage)
        export_coupons(staged)
        for source in sorted(staged.glob("*/*")):
            destination = output / source.relative_to(staged)
            destination.parent.mkdir(exist_ok=True)
            if not destination.exists() or source.read_bytes() != destination.read_bytes():
                source.replace(destination)


if __name__ == "__main__":
    main()
