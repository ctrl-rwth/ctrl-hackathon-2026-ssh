"""Export the two side-printing camera brackets and shared aluminum plate in mm."""

from itertools import pairwise, product
from math import cos, hypot, radians, sin, tan
from pathlib import Path
from struct import pack

from make_ifm_o3r_jig import (
    HOLE_X, HOLE_Y, M3_CLEARANCE_RADIUS, PLATE_HEIGHT, PLATE_WIDTH,
    perimeter, rectangle,
)


THICKNESS = 18.0
M5_RADIUS = 2.8
MAST_HOLE_HEIGHTS = (15.0, 55.0)
CLEAT_OFFSET = 10.0
PLATE_STATIONS = (-25.0, 25.0)
PLATE_BOLT_X = 23.0


def bracket_profile(pitch):
    """Return convex profile cells with one bolt bore each, in the print plane."""
    angle = radians(90 - pitch)
    rear, middle, nose = 28.0, 66.5, 105.0
    split, top = 35.0, 75.0
    middle_floor = (middle - rear) * tan(angle)
    nose_floor = (nose - rear) * tan(angle)
    yield rectangle(0, 0, rear, split), (CLEAT_OFFSET, MAST_HOLE_HEIGHTS[0])
    yield rectangle(0, split, rear, top), (CLEAT_OFFSET, MAST_HOLE_HEIGHTS[1])
    angled_cells = (
        [(rear, 0), (middle, middle_floor), (middle, top), (rear, top), (rear, split)],
        [(middle, middle_floor), (nose, nose_floor), (nose, top), (middle, top)],
    )
    for outline, station in zip(angled_cells, PLATE_STATIONS, strict=True):
        yield outline, (
            middle + station * cos(angle) - CLEAT_OFFSET * sin(angle),
            middle_floor + station * sin(angle) + CLEAT_OFFSET * cos(angle),
        )


def write_bracket(path, pitch):
    facets = []
    boundaries = set()

    def face(a, b, c):
        ux, uy, uz = (end - start for start, end in zip(a, b, strict=True))
        vx, vy, vz = (end - start for start, end in zip(a, c, strict=True))
        normal = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
        length = hypot(*normal)
        facets.append(pack("<12fH", *(axis / length for axis in normal), *a, *b, *c, 0))

    def wall(start, end):
        a, b = (*start, 0), (*end, 0)
        c, d = (*end, THICKNESS), (*start, THICKNESS)
        face(a, b, c)
        face(a, c, d)

    for outline, (cx, cy) in bracket_profile(pitch):
        rim = list(perimeter(outline))
        bore = []
        for x, y in rim:
            distance = hypot(x - cx, y - cy)
            bore.append((cx + M5_RADIUS * (x - cx) / distance,
                         cy + M5_RADIUS * (y - cy) / distance))

        for (a, b), (c, d) in zip(pairwise([*rim, rim[0]]),
                                  pairwise([*bore, bore[0]]), strict=True):
            face((*a, THICKNESS), (*b, THICKNESS), (*d, THICKNESS))
            face((*a, THICKNESS), (*d, THICKNESS), (*c, THICKNESS))
            face((*a, 0), (*d, 0), (*b, 0))
            face((*a, 0), (*c, 0), (*d, 0))
            wall(d, c)
            if (b, a) in boundaries:
                boundaries.remove((b, a))
            else:
                boundaries.add((a, b))

    for start, end in sorted(boundaries):
        wall(start, end)

    header = f"ifm Husky camera bracket, {pitch} degree downward pitch (mm)".encode()
    path.write_bytes(header.ljust(80, b" ") + pack("<I", len(facets)) + b"".join(facets))


def write_backplate(path):
    pairs = [(0, "SECTION"), (2, "HEADER"), (9, "$ACADVER"), (1, "AC1015"),
             (9, "$INSUNITS"), (70, 4), (0, "ENDSEC"), (0, "SECTION"), (2, "ENTITIES")]
    pairs += [(0, "LWPOLYLINE"), (100, "AcDbEntity"), (8, "0"),
              (100, "AcDbPolyline"), (90, 4), (70, 1)]
    for x, y in rectangle(0, 0, PLATE_WIDTH, PLATE_HEIGHT):
        pairs += [(10, x), (20, y)]

    for x_sign, y_sign in product((-1, 1), repeat=2):
        for offset_x, offset_y, radius in (
            (HOLE_X, HOLE_Y, M3_CLEARANCE_RADIUS),
            (PLATE_BOLT_X, PLATE_STATIONS[1], M5_RADIUS),
        ):
            x = round(PLATE_WIDTH / 2 + x_sign * offset_x, 6)
            y = round(PLATE_HEIGHT / 2 + y_sign * offset_y, 6)
            pairs += [(0, "CIRCLE"), (100, "AcDbEntity"), (8, "0"),
                      (100, "AcDbCircle"), (10, x), (20, y), (30, 0), (40, radius)]
    pairs += [(0, "ENDSEC"), (0, "EOF")]
    path.write_text("".join(f"{code}\n{value}\n" for code, value in pairs), encoding="ascii")


if __name__ == "__main__":
    output = Path(__file__).resolve().parent
    write_bracket(output / "ifm-pickup-bracket-60deg.stl", 60)
    write_bracket(output / "ifm-paving-bracket-54deg.stl", 54)
    write_backplate(output / "ifm-dual-camera-heat-spreader.dxf")
