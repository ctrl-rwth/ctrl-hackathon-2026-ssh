#!/usr/bin/env python3
"""Digital laying plan for the paving bed.

Frame: origin at the inner corner of the purple frame that is already fully paved
(the corner where laying started), x and y along the inner frame edges, mm.
This is the same frame as Johan's bed model
(data/johan-realsense-2026-11-28/bed_model/bed_model.json) and Nick's phone vision.

Output fields read by other code (keep names and meanings, tell Johan before changing):
  stones[].laying_order, x_mm, y_mm, angle_deg, height_mm, type, ellipse_status
  stones[].cx0, cy0, wc, hc, length_mm, width_mm, zone
  parameters.real_interior_size_mm, grid_pitch_mm, joint_width_mm
New in this version: stones[].already_laid, stones[].placement_check,
  parameters.first_open_order, parameters.order_summary.
"""

import argparse
import csv
import json
import math
import sys
from pathlib import Path


CONFIG = {
    "units": "mm",
    "pavers": {
        "rectangular": {"length": 195, "width": 95, "height": 78},
        "square": {"length": 95, "width": 95, "height": 81},
    },
    "layout": {
        "surface_shape": "square",
        "rectangular_pavers_per_side": 12,
        "square_pavers_per_side": 1,
        # Measured inside the purple frame: 12 x 195 + 95 = 2435, i.e. the stones are laid
        # with (almost) no joint. The 25-cell lattice is fitted to this size.
        "nominal_interior_surface": {"length": 2435, "width": 2435},
    },
    "oval_object": {
        "shape": "ellipse",
        "long_diameter": 365,
        "short_diameter": 271,
        # Johan's RealSense bed model, 28 Nov: midpoint of the two lifting holes,
        # three shots agree within +-8 mm, total uncertainty about +-35 mm.
        # Replace with a tape measurement when there is one (--ellipse-center X Y).
        "measured_center_mm": [1095.0, 1488.0],
        "measured_angle_deg": 0.0,
        "measured_sigma_mm": 35.0,
        "measured_source": "data/johan-realsense-2026-11-28/bed_model/bed_model.json (manhole)",
    },
    # Herringbone phase and handedness as laid on the real bed. Nick checked 9 laid stones
    # against the old plan (nick/example_scene.json, observed_pavers): all 9 fit this rule,
    # 6 of 9 disagreed with the old one ((gx - gy) % 4), which was its mirror image.
    "herringbone": {
        "vertical_when_sum_mod4": 0,    # (gx + gy) % 4 == 0 -> 1 x 2 stone starting here
        "horizontal_when_sum_mod4": 2,  # (gx + gy) % 4 == 2 -> 2 x 1 stone starting here
        "check_cells": [
            [11, 9, 1, 2], [15, 9, 1, 2], [8, 8, 1, 2], [6, 6, 1, 2], [3, 5, 1, 2],
            [9, 9, 2, 1], [13, 9, 2, 1], [7, 7, 2, 1], [4, 6, 2, 1],
        ],
    },
    # What is already laid on the bed, in grid cells, read from Johan's orthophoto (28 Nov,
    # laying_front.snapped_100mm, +-30 mm). Update this after every session.
    "already_laid": {
        "source": "data/johan-realsense-2026-11-28/bed_model/bed_model.json (laying_front)",
        # [first column, last column + 1, rows laid from y = 0] for the paved front quarter
        "front_rows": [
            [0, 1, 9], [1, 3, 5], [3, 6, 7], [6, 8, 8], [8, 11, 10], [11, 12, 11],
            [12, 15, 10], [15, 16, 11], [16, 19, 10], [19, 20, 11],
            [20, 25, 10],  # hidden under the Husky in the photo: assumed like its neighbours
        ],
        # single border rows also seen: the whole x = max edge, and the far edge from x ~ 1950 mm
        "border_right_column": True,
        "border_top_from_x_mm": 1950,
    },
}


def add_stone(stones, occupied, cx0, cy0, wc, hc, stone_type, zone, pitch, gap):
    cells = {(cx, cy) for cx in range(cx0, cx0 + wc) for cy in range(cy0, cy0 + hc)}
    overlap = occupied & cells
    if overlap:
        raise ValueError(
            f"Overlap detected while placing {zone} {stone_type} at grid "
            f"({cx0}, {cy0}) on cells {sorted(overlap)}"
        )

    occupied |= cells
    paver = CONFIG["pavers"][stone_type]
    if stone_type == "rectangular" and wc == 1:
        angle_deg = 90
    else:
        angle_deg = 0

    x = cx0 * pitch + (wc * pitch - gap) / 2
    y = cy0 * pitch + (hc * pitch - gap) / 2
    stone = {
        "type": stone_type,
        "zone": zone,
        "cx0": cx0,
        "cy0": cy0,
        "wc": wc,
        "hc": hc,
        "x_mm": round(x, 2),
        "y_mm": round(y, 2),
        "length_mm": paver["length"],
        "width_mm": paver["width"],
        "height_mm": paver["height"],
        "angle_deg": angle_deg,
    }
    stones.append(stone)


def generate_plan(gap, bed_size):
    rectangular = CONFIG["pavers"]["rectangular"]
    stones_per_side = CONFIG["layout"]["rectangular_pavers_per_side"]
    grid_size = 2 * stones_per_side + 1

    # Fit the lattice to the measured bed instead of building it from stone size + joint.
    pitch = (bed_size + gap) / grid_size
    real_size = grid_size * pitch - gap
    span = 2 * pitch - gap
    slack = span - rectangular["length"]
    print(
        f"Grid: N={grid_size}, pitch={pitch:.2f} mm, joint={gap} mm, "
        f"interior={real_size:.1f} mm (bed {bed_size} mm)."
    )
    print(
        f"A rectangular stone gets {span:.1f} mm of lattice for its "
        f"{rectangular['length']} mm length ({slack:+.1f} mm)."
    )
    if slack < -1.0:
        print(
            f"WARNING: with a {gap} mm joint the stones do not fit the "
            f"{bed_size} mm bed ({slack:+.1f} mm per stone). The measured bed "
            "fits stones laid without a joint."
        )

    stones = []
    occupied = set()

    for k in range(stones_per_side):
        add_stone(stones, occupied, 2 * k, 0, 2, 1, "rectangular", "border", pitch, gap)
    for k in range(stones_per_side):
        add_stone(stones, occupied, grid_size - 1, 2 * k, 1, 2, "rectangular", "border", pitch, gap)
    for k in range(stones_per_side):
        add_stone(stones, occupied, 1 + 2 * k, grid_size - 1, 2, 1, "rectangular", "border", pitch, gap)
    for k in range(stones_per_side):
        add_stone(stones, occupied, 0, 1 + 2 * k, 1, 2, "rectangular", "border", pitch, gap)

    interior_min = 1
    interior_max = grid_size - 2
    pattern = CONFIG["herringbone"]

    for gy in range(-1, grid_size + 1):
        for gx in range(-1, grid_size + 1):
            m = (gx + gy) % 4
            if m == pattern["horizontal_when_sum_mod4"]:
                candidate = [(gx, gy), (gx + 1, gy)]
                wc, hc = 2, 1
            elif m == pattern["vertical_when_sum_mod4"]:
                candidate = [(gx, gy), (gx, gy + 1)]
                wc, hc = 1, 2
            else:
                continue

            inside = [
                cell
                for cell in candidate
                if interior_min <= cell[0] <= interior_max
                and interior_min <= cell[1] <= interior_max
            ]

            if len(inside) == 2:
                cx0, cy0 = candidate[0]
                add_stone(stones, occupied, cx0, cy0, wc, hc, "rectangular", "herringbone", pitch, gap)
            elif len(inside) == 1:
                cx0, cy0 = inside[0]
                add_stone(stones, occupied, cx0, cy0, 1, 1, "square", "edge_square", pitch, gap)

    uncovered = [
        (cx, cy)
        for cy in range(grid_size)
        for cx in range(grid_size)
        if (cx, cy) not in occupied
    ]
    if uncovered:
        print(f"WARNING: {len(uncovered)} grid cells remain uncovered.")

    planned = {(s["cx0"], s["cy0"], s["wc"], s["hc"]) for s in stones}
    misses = [c for c in pattern["check_cells"] if tuple(c) not in planned]
    if misses:
        print(f"WARNING: laid stones seen on the bed are not in the plan: {misses}")
    else:
        print(f"Pattern check: all {len(pattern['check_cells'])} laid stones seen on the bed match the plan.")

    return {
        "units": "mm",
        "frame": (
            "origin at the inner frame corner that is already fully paved; x, y along the "
            "inner frame edges (same as Johan's bed_model.json and Nick's phone vision)"
        ),
        "parameters": {
            "joint_width_mm": gap,
            "grid_pitch_mm": round(pitch, 4),
            "grid_size_cells": grid_size,
            "nominal_interior_size_mm": CONFIG["layout"]["nominal_interior_surface"]["length"],
            "real_interior_size_mm": round(real_size, 2),
            "nominal_difference_mm": round(real_size - bed_size, 2),
            "stone_lattice_slack_mm": round(slack, 2),
        },
        "source_config": CONFIG,
        "stones": stones,
    }


def mark_already_laid(plan):
    laid_cfg = CONFIG["already_laid"]
    grid_size = plan["parameters"]["grid_size_cells"]
    pitch = plan["parameters"]["grid_pitch_mm"]
    rows_laid = {}
    for first, last, rows in laid_cfg["front_rows"]:
        for cx in range(first, last):
            rows_laid[cx] = rows

    straddling = 0
    for stone in plan["stones"]:
        cells = [
            (cx, cy)
            for cx in range(stone["cx0"], stone["cx0"] + stone["wc"])
            for cy in range(stone["cy0"], stone["cy0"] + stone["hc"])
        ]
        below = [cy < rows_laid.get(cx, 0) for cx, cy in cells]
        laid = all(below)
        if any(below) and not laid:
            straddling += 1
        if stone["zone"] == "border":
            if laid_cfg["border_right_column"] and stone["cx0"] == grid_size - 1:
                laid = True
            if stone["cy0"] == grid_size - 1 and stone["cx0"] * pitch >= laid_cfg["border_top_from_x_mm"] - pitch:
                laid = True
        stone["already_laid"] = laid

    count = sum(s["already_laid"] for s in plan["stones"])
    print(f"Already laid: {count} stones; {straddling} stones cross the read laying front (photo +-30 mm).")


def side_cells(stone):
    x0, y0, wc, hc = stone["cx0"], stone["cy0"], stone["wc"], stone["hc"]
    return {
        "left": [(x0 - 1, y) for y in range(y0, y0 + hc)],
        "right": [(x0 + wc, y) for y in range(y0, y0 + hc)],
        "bottom": [(x, y0 - 1) for x in range(x0, x0 + wc)],
        "top": [(x, y0 + hc) for x in range(x0, x0 + wc)],
    }


def stone_cells(stone):
    return {
        (cx, cy)
        for cx in range(stone["cx0"], stone["cx0"] + stone["wc"])
        for cy in range(stone["cy0"], stone["cy0"] + stone["hc"])
    }


def placement_state(stone, filled, grid_size):
    """'open': at least one side of the stone has no stone and no frame next to it when it
    is set down, so it is not pushed into a closed slot. 'squeezed': all four sides are
    already closed (stones or the frame); the robot jams there. Also reports contact.

    A stricter rule (never between two parallel faces) cannot hold in a 90-degree
    herringbone: each horizontal stone sits between two vertical ones along its length,
    and each of those between it and another stone, so one of them always closes last."""
    touches_stone = False
    free_side = False
    for cells in side_cells(stone).values():
        hit_frame = any(not (0 <= cx < grid_size and 0 <= cy < grid_size) for cx, cy in cells)
        hit_stone = any(cell in filled for cell in cells)
        touches_stone = touches_stone or hit_stone
        free_side = free_side or not (hit_frame or hit_stone)
    return ("open" if free_side else "squeezed"), touches_stone


def assign_laying_order(plan):
    """Laid stones first (orders 1..K, as they are on the bed). Then the robot stones:
    row by row outward from the laid front (each row from the laid right-hand edge), always
    a stone that touches a stone already down and still has a free side. Among those it
    takes the one that closes in the fewest other stones (one step lookahead). A stone with
    no free side is taken only when nothing else is left; it is marked 'squeezed'.
    Stones marked cut or skip (manhole) come last and are left out of the check."""
    grid_size = plan["parameters"]["grid_size_cells"]
    stones = plan["stones"]
    laid = sorted((s for s in stones if s["already_laid"]), key=lambda s: (s["cy0"], s["cx0"]))
    todo = [s for s in stones if not s["already_laid"] and s["ellipse_status"] == "lay"]
    later = sorted(
        (s for s in stones if not s["already_laid"] and s["ellipse_status"] != "lay"),
        key=lambda s: (s["cy0"], s["cx0"]),
    )

    filled = set()
    order = []
    for stone in laid:
        stone["placement_check"] = "already_laid"
        filled |= stone_cells(stone)
        order.append(stone)

    def key(s):
        # row by row away from the laid front; within a row from the laid right-hand edge
        return (s["cy0"], -s["cx0"])

    cell_owner = {}
    for s in todo:
        for cell in stone_cells(s):
            cell_owner[cell] = s

    def neighbours(s):
        found = []
        for cells in side_cells(s).values():
            for cell in cells:
                other = cell_owner.get(cell)
                if other is not None and other is not s and other not in found:
                    found.append(other)
        return found

    def newly_squeezed(s, remaining_ids):
        # how many still-open neighbours placing s would close in (one step lookahead)
        after = filled | stone_cells(s)
        count = 0
        for other in neighbours(s):
            if id(other) not in remaining_ids:
                continue
            if placement_state(other, filled, grid_size)[0] == "open" and placement_state(other, after, grid_size)[0] == "squeezed":
                count += 1
        return count

    remaining = sorted(todo, key=key)
    squeezed = 0
    while remaining:
        remaining_ids = {id(s) for s in remaining}
        best = None
        fallback = None
        for s in remaining:
            state, touches = placement_state(s, filled, grid_size)
            if not touches and filled:
                continue
            if state == "open":
                score = (newly_squeezed(s, remaining_ids), key(s))
                if best is None or score < best[0]:
                    best = (score, s)
            elif fallback is None:
                fallback = s
        if best is not None:
            choice, state = best[1], "open"
        else:
            choice = fallback if fallback is not None else remaining[0]
            state = "squeezed"
            squeezed += 1
        choice["placement_check"] = state
        filled |= stone_cells(choice)
        order.append(choice)
        remaining.remove(choice)

    for stone in later:
        stone["placement_check"] = "not_laid_by_robot"
        order.append(stone)

    for laying_order, stone in enumerate(order, start=1):
        stone["laying_order"] = laying_order
    plan["stones"] = order

    first_open = len(laid) + 1
    plan["parameters"]["first_open_order"] = first_open
    plan["parameters"]["order_summary"] = {
        "already_laid": len(laid),
        "robot_open": len(todo) - squeezed,
        "robot_squeezed": squeezed,
        "cut_or_skip_last": len(later),
        "rule": (
            "laid stones first; then row by row from the laid front, each stone touching a "
            "stone already down and with at least one free side (no stone, no frame); "
            "'squeezed' = no free side, only when nothing else is left"
        ),
    }
    print(
        f"Laying order: {len(laid)} already laid (1-{len(laid)}), robot starts at "
        f"{first_open}; {len(todo) - squeezed} open, {squeezed} squeezed, "
        f"{len(later)} cut/skip at the end."
    )


def export_json(plan, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    print(f"Exported JSON: {path}")


def load_obstacle_json(path):
    if path is None:
        return {}
    if not path.exists():
        raise ValueError(f"Obstacle JSON file does not exist: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    obstacle = {}
    if "center" in data:
        center = data["center"]
        obstacle["center_x_mm"] = float(center[0])
        obstacle["center_y_mm"] = float(center[1])
    else:
        if "center_x_mm" in data:
            obstacle["center_x_mm"] = float(data["center_x_mm"])
        if "center_y_mm" in data:
            obstacle["center_y_mm"] = float(data["center_y_mm"])
    if "angle_deg" in data:
        obstacle["angle_deg"] = float(data["angle_deg"])
    elif "ellipse_angle_deg" in data:
        obstacle["angle_deg"] = float(data["ellipse_angle_deg"])
    return obstacle


def count_inside(stone, ellipse, grow):
    angle_rad = math.radians(ellipse["angle_deg"])
    cos_angle = math.cos(angle_rad)
    sin_angle = math.sin(angle_rad)
    semi_a = ellipse["semi_axis_a_mm"] + grow
    semi_b = ellipse["semi_axis_b_mm"] + grow

    if stone["angle_deg"] == 0:
        rectangle_width = stone["length_mm"]
        rectangle_height = stone["width_mm"]
    else:
        rectangle_width = stone["width_mm"]
        rectangle_height = stone["length_mm"]

    inside_count = 0
    for row in range(9):
        local_y = -rectangle_height / 2 + row * rectangle_height / 8
        for column in range(9):
            local_x = -rectangle_width / 2 + column * rectangle_width / 8
            delta_x = stone["x_mm"] + local_x - ellipse["center_x_mm"]
            delta_y = stone["y_mm"] + local_y - ellipse["center_y_mm"]
            ellipse_x = cos_angle * delta_x + sin_angle * delta_y
            ellipse_y = -sin_angle * delta_x + cos_angle * delta_y
            if ellipse_x * ellipse_x / (semi_a * semi_a) + ellipse_y * ellipse_y / (semi_b * semi_b) <= 1:
                inside_count += 1
    return inside_count


def ellipse_status(stone, ellipse):
    # 'skip' if fully under the manhole; 'lay' only if clear of it even when the manhole
    # sits anywhere within its measurement uncertainty; otherwise 'cut'.
    if count_inside(stone, ellipse, 0.0) == 81:
        return "skip"
    if count_inside(stone, ellipse, ellipse.get("margin_mm", 0.0)) == 0:
        return "lay"
    return "cut"


def apply_obstacle(plan, args, frame_size):
    from_file = load_obstacle_json(args.obstacle_json)
    oval = CONFIG["oval_object"]

    center_x, center_y = oval["measured_center_mm"]
    angle_deg = oval["measured_angle_deg"]
    margin = oval["measured_sigma_mm"]
    source = oval["measured_source"]

    if "center_x_mm" in from_file and "center_y_mm" in from_file:
        center_x, center_y = from_file["center_x_mm"], from_file["center_y_mm"]
        margin, source = 10.0, str(args.obstacle_json)
    if "angle_deg" in from_file:
        angle_deg = from_file["angle_deg"]
    if args.ellipse_center is not None:
        center_x, center_y = args.ellipse_center
        margin, source = 10.0, "--ellipse-center"
    if args.ellipse_angle is not None:
        angle_deg = args.ellipse_angle
    if args.ellipse_margin is not None:
        margin = args.ellipse_margin

    ellipse = {
        "shape": "ellipse",
        "center_x_mm": center_x,
        "center_y_mm": center_y,
        "semi_axis_a_mm": oval["long_diameter"] / 2,
        "semi_axis_b_mm": oval["short_diameter"] / 2,
        "angle_deg": angle_deg,
        "margin_mm": margin,
        "source": source,
        "position_assumed": False,
        "angle_assumed": False,
    }
    print(f"Manhole at ({center_x:.0f}, {center_y:.0f}) mm, {angle_deg:g} deg, margin {margin:g} mm ({source}).")

    counts = {"lay": 0, "cut": 0, "skip": 0}
    for stone in plan["stones"]:
        status = ellipse_status(stone, ellipse)
        stone["ellipse_status"] = status
        counts[status] += 1

    plan["parameters"]["ellipse"] = ellipse
    plan["parameters"]["ellipse_status_counts"] = counts
    plan["position_assumed"] = False
    print(f"Oval placement: lay={counts['lay']}, cut={counts['cut']}, skip={counts['skip']}.")


def export_csv(plan, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = [
        "laying_order",
        "type",
        "zone",
        "cx0",
        "cy0",
        "wc",
        "hc",
        "x_mm",
        "y_mm",
        "length_mm",
        "width_mm",
        "height_mm",
        "angle_deg",
        "ellipse_status",
        "already_laid",
        "placement_check",
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for stone in plan["stones"]:
            writer.writerow({column: stone[column] for column in columns})
    print(f"Exported CSV: {path}")


def draw_plan(plan, path):
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import Ellipse, Rectangle
    except ImportError:
        print("WARNING: matplotlib is not installed, plot skipped.")
        return

    pitch = plan["parameters"]["grid_pitch_mm"]
    gap = plan["parameters"]["joint_width_mm"]
    grid_size = plan["parameters"]["grid_size_cells"]

    fig, ax = plt.subplots(figsize=(11, 11))
    colors = {
        "already_laid": "#BDBDBD",
        "open": "#4C78A8",
        "squeezed": "#E45756",
        "not_laid_by_robot": "#F2CF5B",
    }
    first_open = plan["parameters"]["first_open_order"]

    for stone in plan["stones"]:
        left = stone["cx0"] * pitch
        bottom = stone["cy0"] * pitch
        width = stone["wc"] * pitch - gap
        height = stone["hc"] * pitch - gap
        ax.add_patch(
            Rectangle(
                (left, bottom),
                width,
                height,
                facecolor=colors[stone["placement_check"]],
                edgecolor="black",
                linewidth=0.6 if stone["type"] == "rectangular" else 0.6,
                hatch="//" if stone["type"] == "square" else None,
            )
        )
        if not stone["already_laid"]:
            ax.text(
                left + width / 2,
                bottom + height / 2,
                str(stone["laying_order"] - first_open + 1),
                ha="center",
                va="center",
                fontsize=5,
            )

    frame_size = grid_size * pitch - gap
    ax.set_xlim(-0.05 * frame_size, 1.05 * frame_size)
    ax.set_ylim(-0.05 * frame_size, 1.05 * frame_size)
    ax.set_aspect("equal")
    ax.set_title(
        f"Paving laying plan ({frame_size:.0f} mm). Numbers: robot sequence "
        f"(laying_order = number + {first_open - 1})"
    )
    ax.set_xlabel("x (mm) from the paved corner")
    ax.set_ylabel("y (mm) from the paved corner")
    ax.grid(True, linestyle=":", linewidth=0.5)

    legend_items = [Rectangle((0, 0), 1, 1, facecolor=colors[name], edgecolor="black") for name in colors]
    legend_labels = [
        "Already laid",
        "Robot: has a free side",
        "Robot: closed on all sides (jam risk)",
        "Cut / skip (manhole)",
    ]

    obstacle = plan["parameters"].get("ellipse")
    if obstacle:
        ellipse_patch = Ellipse(
            (obstacle["center_x_mm"], obstacle["center_y_mm"]),
            2 * obstacle["semi_axis_a_mm"],
            2 * obstacle["semi_axis_b_mm"],
            angle=obstacle["angle_deg"],
            fill=False,
            edgecolor="#D62728",
            linewidth=2,
            linestyle="--",
        )
        ax.add_patch(ellipse_patch)
        legend_items.append(ellipse_patch)
        legend_labels.append("Manhole")
    legend_items.append(Rectangle((0, 0), 1, 1, facecolor="white", edgecolor="black", hatch="//"))
    legend_labels.append("Square stone (by hand)")
    ax.legend(
        legend_items,
        legend_labels,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.07),
        ncol=3,
        fontsize=8,
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"Exported plot: {path}")


def parse_args():
    script_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Generate a digital paving laying plan.")
    parser.add_argument(
        "--g",
        "--joint-width",
        dest="gap",
        type=float,
        default=0.0,
        help="Joint width in millimetres (default: 0; the measured 2435 mm bed fits stones laid tight).",
    )
    parser.add_argument(
        "--bed-size",
        type=float,
        default=CONFIG["layout"]["nominal_interior_surface"]["length"],
        help="Inner size of the purple frame in mm (default: 2435).",
    )
    parser.add_argument("--json", type=Path, default=script_dir / "paving_plan.json", help="JSON output path.")
    parser.add_argument("--csv", type=Path, default=script_dir / "paving_plan.csv", help="CSV output path.")
    parser.add_argument("--plot", type=Path, default=script_dir / "paving_plan.png", help="Plot output path.")
    parser.add_argument("--no-plot", action="store_true", help="Skip plot generation.")
    parser.add_argument(
        "--ellipse-center",
        nargs=2,
        type=float,
        metavar=("X", "Y"),
        help="Measured manhole centre from the paved inner frame corner (default: Johan's bed model).",
    )
    parser.add_argument("--ellipse-angle", type=float, help="Manhole long-axis direction in degrees.")
    parser.add_argument(
        "--ellipse-margin",
        type=float,
        help="Keep-out margin around the manhole in mm (default: 35 for the photo estimate, 10 when measured).",
    )
    parser.add_argument("--obstacle-json", type=Path, help="JSON file containing manhole centre and angle.")
    parser.add_argument("--no-ellipse", action="store_true", help="Generate the plan without the manhole.")
    return parser, parser.parse_args()


def main():
    parser, args = parse_args()
    if args.gap < 0:
        parser.error("Joint width must be non-negative.")

    try:
        plan = generate_plan(args.gap, args.bed_size)
        frame_size = plan["parameters"]["real_interior_size_mm"]
        if args.no_ellipse:
            for stone in plan["stones"]:
                stone["ellipse_status"] = "lay"
            plan["parameters"]["ellipse"] = None
            plan["parameters"]["ellipse_status_counts"] = {"lay": len(plan["stones"]), "cut": 0, "skip": 0}
            plan["position_assumed"] = False
            print("Manhole left out.")
        else:
            apply_obstacle(plan, args, frame_size)
        mark_already_laid(plan)
        assign_laying_order(plan)
        export_json(plan, args.json)
        export_csv(plan, args.csv)
        if not args.no_plot:
            draw_plan(plan, args.plot)
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print(f"Generated {len(plan['stones'])} stones.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
