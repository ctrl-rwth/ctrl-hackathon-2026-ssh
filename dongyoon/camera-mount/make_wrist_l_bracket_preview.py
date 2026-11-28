"""Generate the GoFa L-bracket concept and a color-coded wrist assembly in mm."""

import json
from math import sqrt
from pathlib import Path

from manifold3d import CrossSection, Manifold, OpType
import numpy as np
import trimesh


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STEM = "gofa-wrist-l-bracket-concept"
MEASUREMENTS = json.loads((ROOT / "data/gofa_wrist_l_bracket_measurements.json").read_text())
DESIGN = MEASUREMENTS["printed_l_bracket"]
TOOL = MEASUREMENTS["robot_and_vacuum_tool"]["fit_check_cad_only"]
ROBOT_FIXING = DESIGN["robot_fastening_design"]

# Inspection pose: +X points away from the held block, +Z points up,
# and the original steel plate runs along Y. Unmeasured values are for layout.
STEEL_LENGTH = DESIGN["web_y_length_mm"]
WEB_BOTTOM, WEB_TOP = DESIGN["web_z_bounds_mm"]
WEB_THICKNESS = DESIGN["web_thickness_mm"]
BOLT_CENTERS_YZ = DESIGN["robot_hole_centers_yz_mm"]
BOLT_OPENING = DESIGN["existing_robot_steel_hole_cad_diameter_mm"]
CENTER_OPENING = DESIGN["central_u_cut_diameter_mm"]
HOSE_RELIEF_RADIUS = DESIGN["hose_relief_radius_mm"]
CAMERA_X = DESIGN["camera_outer_pattern_center_x_mm"]
SHELF_BOTTOM = DESIGN["shelf_bottom_z_mm"]
SHELF_THICKNESS = DESIGN["shelf_thickness_mm"]
TOOL_RETURN_END = TOOL["return_outermost_x_mm"]
CUP_X = TOOL["cup_axis_x_mm"]
CUP_Y = TOOL["cup_axes_y_mm"]
PAVER_TOP = TOOL["cup_contact_z_mm"]


def grid_centers(pitch, offset=(0, 0)):
    return [(offset[0] + x * pitch[0] / 2, offset[1] + y * pitch[1] / 2)
            for y in (-1, 1) for x in (-1, 1)]


def loan_plate():
    source = json.loads((ROOT / "data/ifm-loan-camera-plate.json").read_text())
    plate = MEASUREMENTS["camera_plate"]
    outline, outer, inner = (plate[key] for key in ("outline", "outer_holes", "inner_holes"))
    outline["design_xy_short_long_mm"] = source["plate"]["measured_outline_xy"]
    outline["measured_thickness_mm"] = source["plate"]["measured_thickness"]
    pitch = source["outer_holes"]["measured_center_spacing_xy"]
    corner = source["edge_measurements"]["outer_hole_P_center_xy"]
    outer["pattern_center_from_plate_corner_xy_mm"] = [
        origin + distance / 2 for origin, distance in zip(corner, pitch, strict=True)
    ]
    outer["centers_from_pattern_center_xy_mm"] = grid_centers(pitch)
    inner_source = source["inner_holes"]
    offset = inner_source["estimated_center_offset_from_outer_pattern_xy"]
    inner["estimated_pattern_offset_from_outer_center_xy_mm"] = offset
    inner["centers_from_outer_pattern_center_xy_mm"] = grid_centers(
        inner_source["nominal_center_spacing_xy"], offset
    )
    inner["approximate_installed_screw_head_diameter_mm"] = inner_source["installed_head_diameter"]
    inner["approximate_installed_screw_head_protrusion_mm"] = inner_source["installed_head_protrusion"]
    return plate


CAMERA_PLATE = loan_plate()


def box(x, y, z):
    return Manifold.cube(tuple(b - a for a, b in (x, y, z))).translate((x[0], y[0], z[0]))


def bore_z(x, y, z, depth, radius):
    return Manifold.cylinder(depth, radius, circular_segments=64).translate((x, y, z))


def bore_x(x, y, z, depth, radius, segments=64):
    return Manifold.cylinder(depth, radius, circular_segments=segments).rotate(
        (0, 90, 0)
    ).translate((x, y, z))


def ring_x(x, y, z, depth, outer_radius, inner_radius, segments=64):
    return bore_x(x, y, z, depth, outer_radius, segments) - bore_x(
        x - 0.1, y, z, depth + 0.2, inner_radius
    )


def ring_z(x, y, z, depth, outer_radius, inner_radius, segments=64):
    outside = Manifold.cylinder(depth, outer_radius, circular_segments=segments).translate((x, y, z))
    return outside - bore_z(x, y, z - 0.1, depth + 0.2, inner_radius)


def capsule(a, b, radius):
    a, b = np.asarray(a), np.asarray(b)
    direction = b - a
    length = np.linalg.norm(direction)
    axis = direction / length
    reference = np.array([0, 0, 1]) if abs(axis[2]) < 0.9 else np.array([0, 1, 0])
    first = np.cross(reference, axis)
    first /= np.linalg.norm(first)
    second = np.cross(axis, first)
    return Manifold.cylinder(length, radius, circular_segments=24).transform(
        np.column_stack((first, second, axis, a))
    )


def hose_line(points, radius=3):
    return Manifold.batch_boolean(
        [capsule(a, b, radius) for a, b in zip(points, points[1:])]
        + [Manifold.sphere(radius, 16).translate(p) for p in points[1:-1]],
        OpType.Add,
    )


def robot_face(
    bolt_centers,
    web_bounds,
    center_opening,
    relief_radius,
    *,
    thickness,
    pad_depth,
    slot_width,
    travel,
):
    half_y = STEEL_LENGTH / 2
    web = box((0, thickness), (-half_y, half_y), web_bounds)
    web -= bore_x(-1, 0, 0, thickness + 2, center_opening / 2)
    slot_radius = slot_width / 2
    for y, z in bolt_centers:
        if pad_depth > thickness:
            pad_radius = ROBOT_FIXING["reinforced_pad_diameter_mm"] / 2
            web += bore_x(thickness - 0.25, y, z, pad_depth - thickness + 0.25, pad_radius)
        slot = box((-1, pad_depth + 1), (y - travel, y + travel), (z - slot_radius, z + slot_radius))
        for end in (y - travel, y + travel):
            slot += bore_x(-1, end, z, pad_depth + 2, slot_radius)
        web -= slot
    for notch_y, notch_z in DESIGN["hose_relief_centers_yz_mm"]:
        edge = sorted((notch_y, np.copysign(half_y + 1, notch_y)))
        web -= box(
            (-1, pad_depth + 1),
            edge,
            (notch_z - relief_radius, notch_z + relief_radius),
        ) + bore_x(-1, notch_y, notch_z, pad_depth + 2, relief_radius)
    return web


def bracket(
    plate_data,
    *,
    bolt_centers=BOLT_CENTERS_YZ,
    web_bounds=(WEB_BOTTOM, WEB_TOP),
    center_opening=CENTER_OPENING,
    relief_radius=HOSE_RELIEF_RADIUS,
):
    outer = plate_data["outer_holes"]
    web = robot_face(
        bolt_centers, web_bounds, center_opening, relief_radius,
        thickness=WEB_THICKNESS,
        pad_depth=ROBOT_FIXING["reinforced_pad_total_thickness_mm"],
        slot_width=ROBOT_FIXING["printed_sleeve_slot_width_mm"],
        travel=ROBOT_FIXING["printed_sleeve_slot_travel_per_side_mm"],
    )

    # An open center keeps the four existing camera screw heads free behind the gray plate.
    z = (SHELF_BOTTOM, SHELF_BOTTOM + SHELF_THICKNESS)
    inner_edge, outer_edge = DESIGN["camera_head_window_x_mm"]
    window_y_min, window_y_max = DESIGN["camera_head_window_y_mm"]
    half_shelf_y = DESIGN["shelf_y_span_mm"] / 2
    shelf = box((TOOL_RETURN_END + 1, inner_edge), (-half_shelf_y, half_shelf_y), z)
    # Clear the projecting flange screw ring and leave the bent tool return exposed.
    for a, b in ((-54, -40), (40, 54)):
        shelf += box((0, TOOL_RETURN_END + 2), (a, b), z)
    shelf += box((outer_edge, DESIGN["overall_bounding_box_xyz_mm"][0]), (-half_shelf_y, half_shelf_y), z)
    for a, b in ((-half_shelf_y, window_y_min), (window_y_max, half_shelf_y)):
        shelf += box((inner_edge - 2, outer_edge + 2), (a, b), z)
    for dx, y in outer["centers_from_pattern_center_xy_mm"]:
        shelf -= bore_z(
            CAMERA_X + dx, y, z[0] - 1, SHELF_THICKNESS + 2,
            outer["printed_bracket_through_diameter_mm"] / 2,
        )
    solid = web + shelf
    rib_thickness = DESIGN["rib_thickness_mm"]
    gusset = CrossSection([DESIGN["rib_profile_xz_mm"]]).extrude(rib_thickness).rotate((90, 0, 0))
    for y in DESIGN["rib_center_y_mm"]:
        solid += gusset.translate((0, y + rib_thickness / 2, 0))
    return solid


def original_vacuum_plate():
    """Bent steel shown in the source photos, in the cup-down inspection pose."""
    bend_x, bend_z = 5, -24
    angles = np.deg2rad(np.linspace(180, 270, 13))

    def arc(radius, theta):
        return [(bend_x + radius * np.cos(a), bend_z + radius * np.sin(a)) for a in theta]

    profile = [(-5, 34), *arc(10, angles), (TOOL_RETURN_END, -34),
               (TOOL_RETURN_END, -29), *arc(5, angles[::-1]), (0, 34)]
    plate = CrossSection([profile]).extrude(STEEL_LENGTH).rotate((90, 0, 0)).translate(
        (0, STEEL_LENGTH / 2, 0)
    )
    for y, z in BOLT_CENTERS_YZ:
        plate -= bore_x(-6, y, z, 7, BOLT_OPENING / 2)
    for y in CUP_Y:
        plate -= bore_z(CUP_X, y, -36, 9, 6)
    return plate


def assembly(solid, paver, plate_data, camera_data):
    outline, outer, inner = (plate_data[key] for key in ("outline", "outer_holes", "inner_holes"))
    gray_w, gray_l = outline["design_xy_short_long_mm"]
    gray_thickness = outline["measured_thickness_mm"]
    origin_x, origin_y = outer["pattern_center_from_plate_corner_xy_mm"]
    gray_bottom = SHELF_BOTTOM - gray_thickness
    gray_plate = box(
        (CAMERA_X - origin_x, CAMERA_X + gray_w - origin_x),
        (-origin_y, gray_l - origin_y),
        (gray_bottom, SHELF_BOTTOM),
    )
    outer_centers = outer["centers_from_pattern_center_xy_mm"]
    inner_centers = inner["centers_from_outer_pattern_center_xy_mm"]
    for centers, pattern in ((outer_centers, outer), (inner_centers, inner)):
        radius = pattern["metal_hole_visual_cad_diameter_mm"] / 2
        for dx, y in centers:
            gray_plate -= bore_z(CAMERA_X + dx, y, gray_bottom - 1, gray_thickness + 2, radius)

    inner_heads = Manifold()
    for dx, y in inner_centers:
        inner_heads += bore_z(
            CAMERA_X + dx, y, SHELF_BOTTOM, inner["approximate_installed_screw_head_protrusion_mm"],
            inner["approximate_installed_screw_head_diameter_mm"] / 2,
        )

    plate_bolts = Manifold()
    shelf_top = SHELF_BOTTOM + SHELF_THICKNESS
    for dx, y in outer_centers:
        x = CAMERA_X + dx
        under_head = gray_bottom - 0.5
        plate_bolts += bore_z(x, y, under_head, outer["candidate_bolt_length_mm"], 1.5)
        plate_bolts += bore_z(x, y, under_head - 3, 3, 2.75)
        plate_bolts += ring_z(x, y, under_head, 0.5, 3.5, 1.6)
        plate_bolts += ring_z(x, y, shelf_top, 0.5, 3.5, 1.6)
        plate_bolts += ring_z(x, y, shelf_top + 0.5, 2.4, 3.2, 1.5, segments=6)

    dx, dy = inner["estimated_pattern_offset_from_outer_center_xy_mm"]
    cam_x = CAMERA_X + dx
    cam_l, cam_w, cam_d = camera_data["housing_length_width_depth_mm"]
    cam_bottom = gray_bottom - cam_d
    camera = box(
        (cam_x - cam_w / 2, cam_x + cam_w / 2),
        (dy - cam_l / 2, dy + cam_l / 2),
        (cam_bottom, gray_bottom),
    )
    lens_offset = camera_data["drawing_dimensions_mm"]["two_d_lens_offset_from_body_center_along_long_side"]
    lens = bore_z(cam_x, dy + lens_offset, cam_bottom - 1.5, 2, 8)
    depth_window = box(
        (cam_x - 10, cam_x + 10), (dy + 5, dy + 34), (cam_bottom - 1, cam_bottom + 1)
    )
    camera_cable = hose_line([
        (CAMERA_X, 44, cam_bottom + 12), (CAMERA_X, 59, cam_bottom + 12),
        (CAMERA_X - 11, 70, cam_bottom + 20), (CAMERA_X - 30, 81, cam_bottom + 22),
    ], 3.5)

    steel = original_vacuum_plate()
    wrist = bore_x(-83, 0, 0, 67, 50)
    wrist += capsule((-75, 0, 6), (-124, 0, 47), 48)
    wrist += Manifold.sphere(48, 32).translate((-124, 0, 47))
    flange = bore_x(-17, 0, 0, 12, 39)
    heads = Manifold()
    screws = Manifold()
    sleeves = Manifold()
    hoses = Manifold()
    cups = Manifold()
    stems = Manifold()
    fittings = Manifold()
    for angle in np.arange(0, 360, 60):
        y, z = 27 * np.array([np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))])
        heads += bore_x(-1, y, z, 7, 4)
    pad_depth = ROBOT_FIXING["reinforced_pad_total_thickness_mm"]
    washer_thickness = ROBOT_FIXING["washer_thickness_mm"]
    back_steel_face = -TOOL["existing_steel_thickness_mm"]
    washer_outer = ROBOT_FIXING["washer_outer_diameter_mm"] / 2
    washer_inner = ROBOT_FIXING["washer_inner_diameter_mm"] / 2
    for y, z in BOLT_CENTERS_YZ:
        under_head = back_steel_face - washer_thickness
        screws += bore_x(under_head, y, z, ROBOT_FIXING["candidate_length_mm"], 4)
        screws += bore_x(under_head - 8, y, z, 8, 6.5)
        screws += ring_x(under_head, y, z, washer_thickness, washer_outer, washer_inner)
        screws += ring_x(pad_depth, y, z, washer_thickness, washer_outer, washer_inner)
        screws += ring_x(pad_depth + washer_thickness, y, z, 8, 13 / sqrt(3), 4, segments=6)
        sleeves += ring_x(
            0, y, z, ROBOT_FIXING["compression_sleeve_length_mm"],
            ROBOT_FIXING["compression_sleeve_od_mm"] / 2,
            ROBOT_FIXING["compression_sleeve_id_mm"] / 2,
        )
    for y in CUP_Y:
        side = 1 if y > 0 else -1
        stems += bore_z(CUP_X, y, PAVER_TOP + 16, -34 - PAVER_TOP - 16, 8)
        fittings += bore_z(CUP_X, y, -34, 13, 5.8)
        cups += Manifold.cylinder(16, 20, 11, 48).translate((CUP_X, y, PAVER_TOP))
        hoses += hose_line([
            (CUP_X, y, -21), (CUP_X, y, -11), (CUP_X, side * 80, -8),
            (14, side * 88, -12), (5, side * 93, -16), (-3, side * 100, -27),
            (-12, side * 104, -40),
        ])
    length, width, height = (paver[key] for key in ("length", "width", "height"))
    brick = box(
        (CUP_X - width / 2, CUP_X + width / 2), (-length / 2, length / 2),
        (PAVER_TOP - height, PAVER_TOP),
    )
    return {
        "Printed L bracket": (solid, "#0c9b81"),
        "The gray metal camera plate": (gray_plate, "#cbd6de"),
        "Outer M3 plate fasteners": (plate_bolts, "#efbd69"),
        "Inner M3 camera screw heads": (inner_heads, "#a6adba"),
        "Camera housing": (camera, "#253743"),
        "Camera lens": (lens, "#59b6e5"),
        "Depth window": (depth_window, "#486680"),
        "Camera cable": (camera_cable, "#415562"),
        "Existing bent L-shaped suction tool steel plate": (steel, "#99acb9"),
        "Robot wrist envelope": (wrist, "#e9edf0"),
        "Wrist flange": (flange, "#a7bbc8"),
        "Existing protruding screw heads": (heads, "#f8cf76"),
        "M8 robot through bolts, washers and locknuts": (screws, "#f1b84b"),
        "Steel compression sleeves inside pads": (sleeves, "#a5b6c0"),
        "Suction hoses, proposed edge routing": (hoses, "#2b86f3"),
        "Existing vacuum fitting locations on the return": (fittings, "#d6ae69"),
        "Cup stems": (stems, "#7b8d9c"),
        "Suction cups": (cups, "#3a75ad"),
        f"Held paver {length} x {width} x {height} mm": (brick, "#a97159"),
    }


def mesh_from(solid):
    mesh = solid.to_mesh()
    return trimesh.Trimesh(vertices=mesh.vert_properties[:, :3], faces=mesh.tri_verts, process=False)


def main():
    paving = json.loads((ROOT / "data/paving_geometry.json").read_text())
    solid = bracket(CAMERA_PLATE)
    printed = mesh_from(solid)
    assert printed.is_watertight and printed.is_volume and len(solid.decompose()) == 1
    printed.apply_translation(-printed.bounds[0])
    printed.export(HERE / f"{STEM}.stl")

    parts = assembly(solid, paving["pavers"]["rectangular"], CAMERA_PLATE, MEASUREMENTS["ifm_camera"])
    scene = trimesh.Scene()
    for name, (part, color) in parts.items():
        mesh = mesh_from(part)
        rgba = [int(color[i:i + 2], 16) for i in (1, 3, 5)] + [255]
        mesh.visual = trimesh.visual.TextureVisuals(
            material=trimesh.visual.material.PBRMaterial(
                baseColorFactor=rgba, metallicFactor=0.05, roughnessFactor=0.75
            ),
        )
        scene.add_geometry(mesh, geom_name=name, node_name=name)
    # glTF uses meters and Y-up; STL remains in printer millimeters.
    scene.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
    scene.apply_scale(0.001)
    (HERE / f"{STEM}-assembly.glb").write_bytes(scene.export(file_type="glb"))
    print(f"Single watertight bracket, {printed.extents.tolist()} mm, {len(printed.faces)} faces")


if __name__ == "__main__":
    main()
