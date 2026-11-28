"""Export the O3R222/O3R225 punch template and aluminum backplate in mm."""

from itertools import pairwise, product
from math import hypot
from pathlib import Path
from struct import pack


PLATE_WIDTH = 125.0
PLATE_HEIGHT = 100.0
JIG_THICKNESS = 3.0
PUNCH_RADIUS = 1.5
M3_CLEARANCE_RADIUS = 1.75
HOLE_X = 41.7
HOLE_Y = 12.2
SEGMENTS_PER_EDGE = 20


def rectangle(x_min, y_min, x_max, y_max):
    return [(x_min, y_min), (x_max, y_min), (x_max, y_max), (x_min, y_max)]


def edges(points):
    return pairwise([*points, points[0]])


def perimeter(corners):
    for (x1, y1), (x2, y2) in edges(corners):
        for index in range(SEGMENTS_PER_EDGE):
            fraction = index / SEGMENTS_PER_EDGE
            yield (round(x1 + fraction * (x2 - x1), 6),
                   round(y1 + fraction * (y2 - y1), 6))


def hole_point(point, center):
    x, y = point
    cx, cy = center
    radius = hypot(x - cx, y - cy)
    return (cx + PUNCH_RADIUS * (x - cx) / radius,
            cy + PUNCH_RADIUS * (y - cy) / radius)


def stl_jig(path):
    facets = []

    def triangle(normal, *vertices):
        coordinates = [coordinate for vertex in vertices for coordinate in vertex]
        facets.append(pack("<12fH", *normal, *coordinates, 0))

    def wall(start, end):
        a, b = (*start, 0), (*end, 0)
        c, d = (*end, JIG_THICKNESS), (*start, JIG_THICKNESS)
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = hypot(dx, dy)
        normal = (dy / length, -dx / length, 0)
        triangle(normal, a, b, c)
        triangle(normal, a, c, d)

    half_width, half_height = PLATE_WIDTH / 2, PLATE_HEIGHT / 2
    for x_sign, y_sign in product((-1, 1), repeat=2):
        x_min, x_max = sorted((0, x_sign * half_width))
        y_min, y_max = sorted((0, y_sign * half_height))
        rim = list(perimeter(rectangle(x_min, y_min, x_max, y_max)))
        center = (x_sign * HOLE_X, y_sign * HOLE_Y)
        hole = [hole_point(point, center) for point in rim]
        # Each quadrant is a ring. The four rings share their inside edges.
        for (a, b), (c, d) in zip(edges(rim), edges(hole), strict=True):
            triangle((0, 0, 1), (*a, JIG_THICKNESS), (*b, JIG_THICKNESS), (*d, JIG_THICKNESS))
            triangle((0, 0, 1), (*a, JIG_THICKNESS), (*d, JIG_THICKNESS), (*c, JIG_THICKNESS))
            triangle((0, 0, -1), (*a, 0), (*d, 0), (*b, 0))
            triangle((0, 0, -1), (*a, 0), (*c, 0), (*d, 0))
            wall(d, c)
            if (a[0] == b[0] and abs(a[0]) == half_width
                    or a[1] == b[1] and abs(a[1]) == half_height):
                wall(a, b)

    header = b"ifm O3R222/O3R225 backplate center-punch guide (mm)".ljust(80, b" ")
    path.write_bytes(header + pack("<I", len(facets)) + b"".join(facets))


def dxf_backplate(path):
    pairs = [(0, "SECTION"), (2, "HEADER"), (9, "$ACADVER"), (1, "AC1015"),
             (9, "$INSUNITS"), (70, 4), (0, "ENDSEC"), (0, "SECTION"), (2, "ENTITIES")]
    pairs += [(0, "LWPOLYLINE"), (100, "AcDbEntity"), (8, "0"),
              (100, "AcDbPolyline"), (90, 4), (70, 1)]
    for x, y in rectangle(0, 0, PLATE_WIDTH, PLATE_HEIGHT):
        pairs += [(10, x), (20, y)]

    for x_sign, y_sign in product((-1, 1), repeat=2):
        x = round(PLATE_WIDTH / 2 + x_sign * HOLE_X, 6)
        y = round(PLATE_HEIGHT / 2 + y_sign * HOLE_Y, 6)
        pairs += [(0, "CIRCLE"), (100, "AcDbEntity"), (8, "0"), (100, "AcDbCircle"),
                  (10, x), (20, y), (30, 0), (40, M3_CLEARANCE_RADIUS)]

    pairs += [(0, "ENDSEC"), (0, "EOF")]
    path.write_text("".join(f"{code}\n{value}\n" for code, value in pairs), encoding="ascii")


if __name__ == "__main__":
    output = Path(__file__).resolve().parent
    stl_jig(output / "ifm-o3r-drill-jig.stl")
    dxf_backplate(output / "ifm-o3r-backplate.dxf")
