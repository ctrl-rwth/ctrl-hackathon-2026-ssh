"""Export three independently printable bench-fit modules for the GoFa mount."""

import json

from manifold3d import CrossSection, Manifold

import make_wrist_l_bracket_preview as cad
from export_wrist_print_candidates import export, no_overlap


OUTPUT = cad.ROOT / "data" / "3dmodel" / "modular_fit"
RAIL_CENTERS_Y = (-47, 47)
RAIL_WIDTH = 17
ROBOT_JOINT_X = (46, 55)
CAMERA_JOINT_X = (76, 85)
JOINT_HOLE_DIAMETER = 4.5
JOINT_BOLT = "M4 x 0.7 x 25 through bolt with two washers and a metal nut"
SHELF_Z = (cad.SHELF_BOTTOM, cad.SHELF_BOTTOM + cad.SHELF_THICKNESS)
BRIDGE_Z = (SHELF_Z[1], SHELF_Z[1] + 6)


def rail_limits(y):
    return (y - RAIL_WIDTH / 2, y + RAIL_WIDTH / 2)


def joint_points(positions_x):
    return [(x, y) for x in positions_x for y in RAIL_CENTERS_Y]


def drill_joint(part, positions_x):
    for x, y in joint_points(positions_x):
        part -= cad.bore_z(x, y, SHELF_Z[0] - 1, BRIDGE_Z[1] - SHELF_Z[0] + 2,
                           JOINT_HOLE_DIAMETER / 2)
    return part


def robot_interface():
    face = cad.robot_face(
        cad.BOLT_CENTERS_YZ, (SHELF_Z[0], cad.WEB_TOP), cad.CENTER_OPENING, cad.HOSE_RELIEF_RADIUS,
        thickness=5, pad_depth=cad.ROBOT_FIXING["reinforced_pad_total_thickness_mm"],
        slot_width=cad.ROBOT_FIXING["printed_sleeve_slot_width_mm"],
        travel=cad.ROBOT_FIXING["printed_sleeve_slot_travel_per_side_mm"],
    )
    gusset = CrossSection([[(3, -16), (36, -16), (3, 23)]]).extrude(7).rotate((90, 0, 0))
    for y in RAIL_CENTERS_Y:
        face += cad.box((0, 60.5), rail_limits(y), SHELF_Z)
        face += gusset.translate((0, y + 3.5, 0))
    return drill_joint(face, ROBOT_JOINT_X)


def bridge():
    # One crossbar holds the two lap-joint rails at the same spacing.
    part = cad.box((61, 67), (rail_limits(RAIL_CENTERS_Y[0])[0], rail_limits(RAIL_CENTERS_Y[1])[1]),
                   BRIDGE_Z)
    for y in RAIL_CENTERS_Y:
        part += cad.box((40.5, 90.5), rail_limits(y), BRIDGE_Z)
    return drill_joint(part, (*ROBOT_JOINT_X, *CAMERA_JOINT_X))


def camera_seat():
    # Reuse the exact camera plate interface and extend it into two lap-joint tabs.
    full = cad.bracket(cad.CAMERA_PLATE)
    part = full ^ cad.box((91, 157), (-56, 56), SHELF_Z)
    for y in RAIL_CENTERS_Y:
        part += cad.box((70.5, 92), rail_limits(y), SHELF_Z)
    return drill_joint(part, CAMERA_JOINT_X)


def validate(robot, link, camera):
    assert no_overlap(robot, link) and no_overlap(robot, camera) and no_overlap(link, camera)
    for part, positions in ((robot, ROBOT_JOINT_X), (camera, CAMERA_JOINT_X)):
        for x, y in joint_points(positions):
            bolt = cad.bore_z(x, y, SHELF_Z[0] - 3, BRIDGE_Z[1] - SHELF_Z[0] + 10, 2)
            assert no_overlap(bolt, part) and no_overlap(bolt, link)
            contact = cad.bore_z(x, y, BRIDGE_Z[0] - 0.4, 0.8, 4.5)
            assert (contact ^ part).volume() > 10 and (contact ^ link).volume() > 10

    plate = cad.CAMERA_PLATE
    for dx, y in plate["outer_holes"]["centers_from_pattern_center_xy_mm"]:
        bolt = cad.bore_z(cad.CAMERA_X + dx, y, SHELF_Z[0] - 1, 17, 1.5)
        assert no_overlap(bolt, camera) and no_overlap(bolt, link)
    inner = plate["inner_holes"]
    for dx, y in inner["centers_from_outer_pattern_center_xy_mm"]:
        head = cad.bore_z(
            cad.CAMERA_X + dx, y, SHELF_Z[0], inner["approximate_installed_screw_head_protrusion_mm"],
            inner["approximate_installed_screw_head_diameter_mm"] / 2,
        )
        assert no_overlap(head, camera)

    paver = json.loads((cad.ROOT / "data/paving_geometry.json").read_text())["pavers"]["rectangular"]
    reference = cad.assembly(robot, paver, plate, cad.MEASUREMENTS["ifm_camera"])
    for name in (
        "Existing bent L-shaped suction tool steel plate", "Existing protruding screw heads",
        "Existing vacuum fitting locations on the return", "Suction hoses, proposed edge routing",
        "Robot wrist envelope", "Outer M3 plate fasteners", "Camera cable",
    ):
        assert all(no_overlap(piece, reference[name][0]) for piece in (robot, link, camera)), name


def main():
    robot, link, camera = robot_interface(), bridge(), camera_seat()
    validate(robot, link, camera)
    prefix = {
        "status": "Bench fit prototype; no powered robot motion or working load validation",
        "module_joint": JOINT_BOLT,
        "module_joint_print_hole_diameter_mm": JOINT_HOLE_DIAMETER,
        "assembly_axes": {"X": "tool-to-camera", "Y": "long edge", "Z": "up in inspection pose"},
    }
    export("01_robot_interface", robot, {
        **prefix,
        "test": "With the tool stationary, check both M8 locations, flange screw clearance, bent steel return and vacuum hose/fitting clearance.",
        "robot_mount": "Provisional bolt pitch 156 mm, central opening 74 mm, hose relief R8, compression pads 12 mm",
        "bridge_joint_centers_xy_mm": joint_points(ROBOT_JOINT_X),
        "print_orientation": "Flat robot mating face on bed, already oriented",
    }, flat_face=True, output_dir=OUTPUT)
    export("02_bridge", link, {
        **prefix,
        "test": "Hand-assemble both lap joints and check reach, wiring path and hand-fit alignment.",
        "robot_side_centers_xy_mm": joint_points(ROBOT_JOINT_X),
        "camera_side_centers_xy_mm": joint_points(CAMERA_JOINT_X),
        "rail_center_spacing_mm": 94,
        "print_orientation": "Flat rail underside on bed, already oriented",
    }, output_dir=OUTPUT)
    export("03_camera_seat", camera, {
        **prefix,
        "test": "Check four upward M3 screws, underside plate seating, center screw heads, and connector clearance.",
        "gray_plate_reference": "data/ifm-loan-camera-plate.json",
        "outer_camera_plate_pitch_long_short_mm": [88, 48.5],
        "m3_hole_diameter_mm": cad.CAMERA_PLATE["outer_holes"]["printed_bracket_through_diameter_mm"],
        "camera_screw_head_window_mm": cad.DESIGN["camera_head_window_size_xy_mm"],
        "bridge_joint_centers_xy_mm": joint_points(CAMERA_JOINT_X),
        "print_orientation": "Flat camera-plate mating face on bed, already oriented",
    }, output_dir=OUTPUT)
    (OUTPUT / "assembly.json").write_text(json.dumps({
        "status": "Bench fit assembly",
        "overlap_geometry": "Bridge sits on top of both sets of tabs; camera metal plate bolts below its seat.",
        "joint_hardware": JOINT_BOLT,
        "bolt_count_per_joint": 4,
        "bolt_count_total": 8,
        "recommended_order": ["03_camera_seat", "01_robot_interface", "02_bridge"],
        "feedback_to_capture": [
            "Robot: hole coordinates, fastener access, and any point touching the steel, center screw group or pneumatic lines.",
            "Camera: which holes align, whether metal sits flat, and any connector obstruction.",
            "Bridge: camera-to-tool reach, cable direction, and whether the lap joints align.",
        ],
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
