"""Export two flat-printing PETG collar halves for a GoFa wrist fit check."""

import argparse
import json
from math import cos, pi, sin, sqrt
from pathlib import Path
from struct import pack

from manifold3d import CrossSection, Manifold


def block(x0, x1, y0, y1, height):
    return Manifold.cube((x1 - x0, y1 - y0, height)).translate((x0, y0, 0))


def bolt_bore(y, height, radius, half_length):
    # A 45-degree roof lets the lateral bore print without generated support.
    arc = [pi * (0.75 + 1.5 * index / 48) for index in range(49)]
    profile = [(radius * cos(a), radius * sin(a)) for a in arc]
    profile.append((0, radius * sqrt(2)))
    return CrossSection([profile]).extrude(2 * half_length).transform((
        (0, 0, 1, -half_length),
        (1, 0, 0, y),
        (0, 1, 0, height / 2),
    ))


def clamp_parts(diameter, spec, camera_pitch):
    height = spec["collar_height"]
    gap = spec["split_gap"] / 2
    bore = diameter / 2 + spec["liner_thickness"]
    outer = bore + spec["collar_wall"]
    lug = spec["lug_half_span_x"]
    bolt_y = bore + spec["bolt_offset_from_bore"]
    bolt_r = spec["clamp_bolt_clearance"] / 2
    ring = Manifold.cylinder(height, outer, circular_segments=192)
    opening = Manifold.cylinder(height + 2, bore, circular_segments=192).translate((0, 0, -1))
    for y in (-bolt_y, bolt_y):
        ring += block(-lug, lug, y - 9, y + 9, height)
    ring -= opening
    for y in (-bolt_y, bolt_y):
        ring -= bolt_bore(y, height, bolt_r, lug + 1)

    front = ring.trim_by_plane((1, 0, 0), gap)
    back = ring.trim_by_plane((-1, 0, 0), gap)
    camera = outer + spec["camera_center_from_outer_collar"]
    thickness = spec["camera_wing_thickness"]
    wing_outline = [(outer - 15, -23), (camera - 21, -28), (camera - 18, -51),
                    (camera + 18, -51), (camera + 21, -47), (camera + 21, 47),
                    (camera + 18, 51), (camera - 18, 51), (camera - 21, 28),
                    (outer - 15, 23)]
    wing = CrossSection([wing_outline]).extrude(thickness) - opening
    bridge_window = block(camera - 11, camera + 11, -30, 30, thickness + 2)
    wing -= bridge_window.translate((0, 0, -1))
    long_pitch, short_pitch = camera_pitch
    for x in (camera - short_pitch / 2, camera + short_pitch / 2):
        for y in (-long_pitch / 2, long_pitch / 2):
            hole = Manifold.cylinder(thickness + 2, spec["camera_m3_clearance"] / 2,
                                      circular_segments=48).translate((x, y, -1))
            wing -= hole
    return front + wing, back


def write_stl(path, solid):
    if solid.is_empty() or len(solid.decompose()) != 1:
        raise ValueError(f"{path.name} must be one connected solid")
    mesh = solid.to_mesh()
    faces = []
    for indices in mesh.tri_verts:
        a, b, c = [mesh.vert_properties[i, :3] for i in indices]
        ux, uy, uz = map(float, b - a)
        vx, vy, vz = map(float, c - a)
        normal = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
        length = sqrt(sum(axis * axis for axis in normal))
        faces.append(pack("<12fH", *(axis / length for axis in normal), *a, *b, *c, 0))
    header = b"GoFa wrist shell camera collar, static fit check only, mm"
    path.write_bytes(header.ljust(80, b" ") + pack("<I", len(faces)) + b"".join(faces))


if __name__ == "__main__":
    folder = Path(__file__).resolve().parent
    config = json.loads((folder.parents[1] / "data" / "wrist_camera_geometry.json").read_text())
    spec = config["shell_clamp_fit_prototype"]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diameter", type=float, default=spec["assumed_shell_diameter"])
    args = parser.parse_args()
    if not 100 <= args.diameter <= 140:
        parser.error("measure the cylindrical wrist shell; accepted diameters are 100–140 mm")
    camera_pitch = config["design"]["camera_m3_hole_pitch_long_short"]
    front, back = clamp_parts(args.diameter, spec, camera_pitch)
    for suffix, solid in (("camera-half", front), ("back-half", back)):
        write_stl(folder / f"ifm-gofa-shell-fit-{args.diameter:g}mm-{suffix}.stl", solid)
