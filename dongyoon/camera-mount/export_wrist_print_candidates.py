"""Export H2D bracket variants and a flat tool-face gauge as millimetre STLs."""

import json

import numpy as np
import trimesh

import make_wrist_l_bracket_preview as cad


OUTPUT = cad.ROOT / "data" / "3dmodel"
VARIANTS = (
    ("01_reference_156", 156, 74, 8, 46),
    ("02_inward_152_extra_clearance", 152, 78, 10, 49),
    ("03_outward_160_extra_clearance", 160, 78, 10, 49),
)
H2D_SINGLE_NOZZLE = (325, 320, 325)
H2D_DUAL_NOZZLE = (300, 320, 325)
EPSILON_VOLUME = 0.001


def centers(spacing):
    return [(sign * spacing / 2, z) for sign, (_, z) in zip((-1, 1), cad.BOLT_CENTERS_YZ, strict=True)]


def no_overlap(first, second):
    return abs((first ^ second).volume()) < EPSILON_VOLUME


def camera_mount_check(solid):
    plate = cad.CAMERA_PLATE
    for dx, y in plate["outer_holes"]["centers_from_pattern_center_xy_mm"]:
        hole_probe = cad.bore_z(
            cad.CAMERA_X + dx, y, cad.SHELF_BOTTOM - 0.5, cad.SHELF_THICKNESS + 1, 1.65
        )
        assert no_overlap(hole_probe, solid), ("M3 passage", dx, y)
    inner = plate["inner_holes"]
    for dx, y in inner["centers_from_outer_pattern_center_xy_mm"]:
        head_probe = cad.bore_z(
            cad.CAMERA_X + dx, y, cad.SHELF_BOTTOM,
            inner["approximate_installed_screw_head_protrusion_mm"],
            inner["approximate_installed_screw_head_diameter_mm"] / 2,
        )
        assert no_overlap(head_probe, solid), ("camera screw head", dx, y)


def robot_mount_check(solid, bolt_centers, reference_parts):
    pad = cad.ROBOT_FIXING["reinforced_pad_total_thickness_mm"]
    travel = cad.ROBOT_FIXING["printed_sleeve_slot_travel_per_side_mm"]
    sleeve_radius = cad.ROBOT_FIXING["compression_sleeve_od_mm"] / 2
    tool_radius = cad.ROBOT_FIXING["minimum_modeled_tool_access_diameter_mm"] / 2
    for y, z in bolt_centers:
        for offset in (-travel, 0, travel):
            sleeve = cad.bore_x(0, y + offset, z, pad, sleeve_radius)
            assert no_overlap(sleeve, solid), ("sleeve passage", y, offset)
            for start, length in ((pad, 27), (-34, 29)):
                tool = cad.bore_x(start, y + offset, z, length, tool_radius)
                assert all(no_overlap(tool, part) for part in reference_parts), ("tool access", y, offset)


def export(name, solid, metadata, *, flat_face=False, output_dir=OUTPUT):
    assert len(solid.decompose()) == 1, name
    mesh = cad.mesh_from(solid)
    assert mesh.is_volume and mesh.is_watertight, name
    if flat_face:
        mesh.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2, (0, 1, 0)))
    mesh.apply_translation(-mesh.bounds[0])
    assert np.isclose(mesh.bounds[0, 2], 0)
    assert np.all(mesh.extents < H2D_SINGLE_NOZZLE) and np.all(mesh.extents < H2D_DUAL_NOZZLE)
    folder = output_dir / name
    folder.mkdir(parents=True, exist_ok=True)
    stl = folder / f"{name}.stl"
    mesh.export(stl)
    restored = trimesh.load(stl)
    assert restored.is_volume and restored.is_watertight
    assert np.allclose(restored.extents, mesh.extents)
    metadata["units"] = "mm"
    metadata["stl"] = stl.name
    metadata["printer"] = "Bambu Lab H2D"
    metadata["slicer_starting_point"] = {"material": "PETG", "nozzle_diameter_mm": 0.4, "layer_height_mm": 0.2}
    metadata["print_xyz_mm"] = np.round(mesh.extents, 3).tolist()
    metadata["solid_volume_cm3"] = round(mesh.volume / 1000, 2)
    (folder / "spec.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"{name}: {metadata['print_xyz_mm']} mm, {metadata['solid_volume_cm3']} cm³")


def main():
    paver = json.loads((cad.ROOT / "data/paving_geometry.json").read_text())["pavers"]["rectangular"]
    flat_bottom = cad.SHELF_BOTTOM
    reference = cad.bracket(cad.CAMERA_PLATE)
    assembled = cad.assembly(reference, paver, cad.CAMERA_PLATE, cad.MEASUREMENTS["ifm_camera"])
    tool_parts = [assembled[name][0] for name in (
        "Suction hoses, proposed edge routing",
        "Existing vacuum fitting locations on the return",
        "Robot wrist envelope",
        "Existing bent L-shaped suction tool steel plate",
    )]
    outer = cad.CAMERA_PLATE["outer_holes"]
    slot_axis_width = cad.ROBOT_FIXING["printed_sleeve_slot_width_mm"]
    slot_travel = cad.ROBOT_FIXING["printed_sleeve_slot_travel_per_side_mm"]
    for name, spacing, opening, relief, top in VARIANTS:
        bolt_centers = centers(spacing)
        solid = cad.bracket(
            cad.CAMERA_PLATE, bolt_centers=bolt_centers,
            web_bounds=(flat_bottom, top), center_opening=opening, relief_radius=relief,
        )
        camera_mount_check(solid)
        robot_mount_check(solid, bolt_centers, [solid, *tool_parts])
        assert all(no_overlap(solid, part) for part in tool_parts)
        export(name, solid, {
            "role": "Full bracket for bench fit check, then supervised validation",
            "robot_interface_status": "Provisional hole centers and pneumatic envelope; confirm both at the robot",
            "robot_hole_centers_yz_from_design_origin_mm": bolt_centers,
            "nominal_robot_hole_center_spacing_mm": spacing,
            "robot_compression_sleeve_slot_width_length_mm": [slot_axis_width, slot_axis_width + 2 * slot_travel],
            "robot_slot_travel_per_side_along_y_mm": slot_travel,
            "central_u_opening_diameter_mm": opening,
            "hose_relief_radius_mm": relief,
            "m8_hardware": cad.ROBOT_FIXING,
            "camera_plate_outer_pitch_long_short_mm": np.ptp(
                outer["centers_from_pattern_center_xy_mm"], axis=0
            )[::-1].tolist(),
            "camera_plate_outer_hole_diameter_on_print_mm": outer["printed_bracket_through_diameter_mm"],
            "camera_plate_attachment": "Four M3 bolts upward, metal nuts above; confirm screw length in actual stack",
            "camera_head_clearance_window_mm": cad.DESIGN["camera_head_window_size_xy_mm"],
            "print_orientation": "Shelf underside and web bottom are coplanar at Z=0; keep STL orientation",
            "fit_limit": "Slot adjustment is longitudinal. Both steel openings and rear nut access must be free. Compare hose envelope with the actual tool.",
        })

    gauge_thickness = 3.2
    gauge_pitch = 156
    gauge_travel = 6
    gauge_diameter = 8.6
    gauge_centers = centers(gauge_pitch)
    gauge = cad.robot_face(
        gauge_centers, (flat_bottom, 46), 74, 8,
        thickness=gauge_thickness, pad_depth=gauge_thickness, slot_width=gauge_diameter,
        travel=gauge_travel,
    )
    for y, z in gauge_centers:
        for offset in (-gauge_travel, gauge_travel):
            assert no_overlap(gauge, cad.bore_x(0, y + offset, z, gauge_thickness, 4))
    export("04_robot_face_gauge", gauge, {
        "role": "Flat hand-held face-fit gauge",
        "fit_scope": "Matches the reference 74 mm center opening and R8 side relief. Long M8 slots locate approximate spacing with both holes on the assumed same row.",
        "thickness_mm": gauge_thickness,
        "m8_gauge_slot_width_length_mm": [gauge_diameter, gauge_diameter + 2 * gauge_travel],
        "nominal_slot_center_spacing_mm": gauge_pitch,
        "spacing_span_for_bolt_centers_mm": [gauge_pitch - 2 * gauge_travel, gauge_pitch + 2 * gauge_travel],
        "print_orientation": "Flat at Z=0, mating face down",
        "fit_limit": "Hand-fit coupon only, with no camera or load. Full bracket slot and joint fit require their own check.",
    }, flat_face=True)


if __name__ == "__main__":
    main()
