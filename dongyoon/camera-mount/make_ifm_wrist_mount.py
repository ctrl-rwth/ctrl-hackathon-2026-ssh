"""Export the wrist-camera bracket STL and its aluminum heat-spreader DXF."""

import json
from itertools import product
from math import hypot, sqrt
from pathlib import Path
from struct import pack

from make_ifm_o3r_jig import M3_CLEARANCE_RADIUS, edges, perimeter, rectangle


def clip_profile(points, axis, limit, keep_sign):
    """Clip a convex outline at one coordinate, retaining its winding."""
    result = []
    for a, b in edges(points):
        first = keep_sign * (a[axis] - limit)
        second = keep_sign * (b[axis] - limit)
        if first >= 0:
            result.append(a)
        if first * second < 0:
            fraction = first / (first - second)
            result.append(tuple(start + fraction * (end - start)
                                for start, end in zip(a, b, strict=True)))
    return result


def bore_point(point, center, radius, half_travel):
    """Intersect a ray with the wall of a round hole or X-aligned capsule."""
    x, y = (value - origin for value, origin in zip(point, center, strict=True))
    length = hypot(x, y)
    dx, dy = x / length, y / length
    if dy and abs(dx) * radius <= half_travel * abs(dy):
        distance = radius / abs(dy)
    else:
        distance = half_travel * abs(dx) + sqrt(radius**2 - (half_travel * dy)**2)
    return center[0] + distance * dx, center[1] + distance * dy


def export_bracket(path, design):
    outline = [tuple(point) for point in design["bracket_outline_xy"]]
    thickness = design["bracket_thickness"]
    radius = design["m5_clearance"] / 2
    slots = design["tool_tab_slots"]
    camera_x = design["camera_body_center_x"]
    camera_holes = design["camera_heat_spreader_m5_holes_relative_to_camera_center_xy"]
    holes = [(slots["center_x"], y, slots["straight_travel_x"] / 2)
             for y in slots["center_y"]]
    holes += [(camera_x + x, y, 0) for x, y in camera_holes]

    # Each convex cell contains one opening. Shared cell edges are internal.
    columns = sorted({x for x, _, _ in holes})
    limits = [(a + b) / 2 for a, b in zip(columns, columns[1:])]
    limits = [min(x for x, _ in outline), *limits, max(x for x, _ in outline)]
    facets = []
    outside = set()

    def triangle(a, b, c):
        ux, uy, uz = (end - start for start, end in zip(a, b, strict=True))
        vx, vy, vz = (end - start for start, end in zip(a, c, strict=True))
        normal = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
        length = hypot(*normal)
        facets.append(pack("<12fH", *(axis / length for axis in normal), *a, *b, *c, 0))

    def wall(start, end):
        a, b = (*start, 0), (*end, 0)
        c, d = (*end, thickness), (*start, thickness)
        triangle(a, b, c)
        triangle(a, c, d)

    for x, y, half_travel in holes:
        column = columns.index(x)
        cell = clip_profile(outline, 0, limits[column], 1)
        cell = clip_profile(cell, 0, limits[column + 1], -1)
        cell = clip_profile(cell, 1, 0, 1 if y > 0 else -1)
        rim = list(perimeter(cell))
        bore = [bore_point(point, (x, y), radius, half_travel) for point in rim]
        for (a, b), (c, d) in zip(edges(rim), edges(bore), strict=True):
            triangle((*a, thickness), (*b, thickness), (*d, thickness))
            triangle((*a, thickness), (*d, thickness), (*c, thickness))
            triangle((*a, 0), (*d, 0), (*b, 0))
            triangle((*a, 0), (*c, 0), (*d, 0))
            wall(d, c)
            if (b, a) in outside:
                outside.remove((b, a))
            else:
                outside.add((a, b))

    for a, b in sorted(outside):
        wall(a, b)

    header = b"ABB GoFa ifm wrist camera carrier; fit-check prototype; mm"
    path.write_bytes(header.ljust(80, b" ") + pack("<I", len(facets)) + b"".join(facets))


def export_heat_spreader(path, design):
    length, width, _ = design["metal_heat_spreader_long_short_thickness"]
    long_pitch, short_pitch = design["camera_m3_hole_pitch_long_short"]
    holes = [(sign_x * short_pitch / 2, sign_y * long_pitch / 2, M3_CLEARANCE_RADIUS)
             for sign_x, sign_y in product((-1, 1), repeat=2)]
    radius = design["m5_clearance"] / 2
    holes += [(x, y, radius)
              for x, y in design["camera_heat_spreader_m5_holes_relative_to_camera_center_xy"]]
    pairs = [(0, "SECTION"), (2, "HEADER"), (9, "$ACADVER"), (1, "AC1015"),
             (9, "$INSUNITS"), (70, 4), (0, "ENDSEC"), (0, "SECTION"), (2, "ENTITIES")]
    pairs += [(0, "LWPOLYLINE"), (100, "AcDbEntity"), (8, "0"),
              (100, "AcDbPolyline"), (90, 4), (70, 1)]
    for x, y in rectangle(0, 0, width, length):
        pairs += [(10, x), (20, y)]
    for x, y, radius in holes:
        pairs += [(0, "CIRCLE"), (100, "AcDbEntity"), (8, "0"), (100, "AcDbCircle"),
                  (10, round(width / 2 + x, 6)), (20, round(length / 2 + y, 6)),
                  (30, 0), (40, radius)]
    pairs += [(0, "ENDSEC"), (0, "EOF")]
    path.write_text("".join(f"{code}\n{value}\n" for code, value in pairs), encoding="ascii")


if __name__ == "__main__":
    script = Path(__file__).resolve()
    geometry = script.parents[2] / "data" / "wrist_camera_geometry.json"
    design = json.loads(geometry.read_text())["design"]
    export_bracket(script.with_name("ifm-gofa-wrist-camera-bracket.stl"), design)
    export_heat_spreader(script.with_name("ifm-gofa-wrist-heat-spreader.dxf"), design)
