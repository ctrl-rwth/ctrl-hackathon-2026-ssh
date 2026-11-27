#!/usr/bin/env python3

import argparse
import csv
import json
import math
import sys
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, Rectangle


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
        "nominal_interior_surface": {"length": 2435, "width": 2435},
    },
    "oval_object": {
        "shape": "ellipse",
        "long_diameter": 365,
        "short_diameter": 271,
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
    if stone_type == "rectangular":
        stone_length = paver["length"]
        stone_width = paver["width"]
        stone_height = paver["height"]
        if wc == 2:
            angle_deg = 0
        else:
            angle_deg = 90
    else:
        stone_length = paver["length"]
        stone_width = paver["width"]
        stone_height = paver["height"]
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
        "x_mm": x,
        "y_mm": y,
        "length_mm": stone_length,
        "width_mm": stone_width,
        "height_mm": stone_height,
        "angle_deg": angle_deg,
    }
    stones.append(stone)


def generate_plan(gap):
    rectangular = CONFIG["pavers"]["rectangular"]
    square = CONFIG["pavers"]["square"]
    pitch = square["width"] + gap

    if rectangular["length"] + gap != 2 * pitch:
        print(
            "WARNING: rectangular length + joint width does not equal "
            f"2 * pitch ({rectangular['length']} + {gap} != 2 * {pitch})."
        )

    stones_per_side = CONFIG["layout"]["rectangular_pavers_per_side"]
    grid_size = 2 * stones_per_side + 1
    real_size = grid_size * pitch - gap
    nominal = CONFIG["layout"]["nominal_interior_surface"]["length"]
    difference = real_size - nominal
    print(
        f"WARNING: nominal interior length is {nominal} mm, but the grid model "
        f"is {real_size:.1f} mm; difference = {difference:+.1f} mm."
    )
    print(
        f"Grid: N={grid_size}, pitch={pitch} mm, joint={gap} mm, "
        f"real interior size={real_size} mm."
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

    for gy in range(-1, grid_size + 1):
        for gx in range(-1, grid_size + 1):
            m = (gx - gy) % 4
            if m == 0:
                candidate = [(gx, gy), (gx + 1, gy)]
                wc, hc = 2, 1
            elif m == 3:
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
                if (
                    interior_min <= cx0 <= interior_max
                    and interior_min <= cy0 <= interior_max
                ):
                    add_stone(
                        stones,
                        occupied,
                        cx0,
                        cy0,
                        wc,
                        hc,
                        "rectangular",
                        "herringbone",
                        pitch,
                        gap,
                    )
            elif len(inside) == 1:
                cx0, cy0 = inside[0]
                add_stone(
                    stones,
                    occupied,
                    cx0,
                    cy0,
                    1,
                    1,
                    "square",
                    "edge_square",
                    pitch,
                    gap,
                )

    uncovered = []
    for cy in range(grid_size):
        for cx in range(grid_size):
            if (cx, cy) not in occupied:
                uncovered.append((cx, cy))
    if uncovered:
        print(
            f"WARNING: {len(uncovered)} grid cells remain uncovered."
        )

    for laying_order, stone in enumerate(stones, start=1):
        stone["laying_order"] = laying_order

    return {
        "units": "mm",
        "parameters": {
            "joint_width_mm": gap,
            "grid_pitch_mm": pitch,
            "grid_size_cells": grid_size,
            "nominal_interior_size_mm": nominal,
            "real_interior_size_mm": real_size,
            "nominal_difference_mm": difference,
        },
        "source_config": CONFIG,
        "stones": stones,
    }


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


def ellipse_status(stone, ellipse):
    angle_deg = ellipse["angle_deg"]
    angle_rad = math.radians(angle_deg)
    cos_angle = math.cos(angle_rad)
    sin_angle = math.sin(angle_rad)
    center_x = ellipse["center_x_mm"]
    center_y = ellipse["center_y_mm"]
    semi_a = ellipse["semi_axis_a_mm"]
    semi_b = ellipse["semi_axis_b_mm"]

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
            world_x = stone["x_mm"] + local_x
            world_y = stone["y_mm"] + local_y
            delta_x = world_x - center_x
            delta_y = world_y - center_y
            ellipse_x = cos_angle * delta_x + sin_angle * delta_y
            ellipse_y = -sin_angle * delta_x + cos_angle * delta_y
            normalized = (
                ellipse_x * ellipse_x / (semi_a * semi_a)
                + ellipse_y * ellipse_y / (semi_b * semi_b)
            )
            if normalized <= 1:
                inside_count += 1

    if inside_count == 81:
        return "skip"
    if inside_count == 0:
        return "lay"
    return "cut"


def apply_obstacle(plan, args, frame_size):
    from_file = load_obstacle_json(args.obstacle_json)

    center_x = None
    center_y = None
    angle_deg = None
    position_assumed = False
    angle_assumed = False

    if "center_x_mm" in from_file:
        center_x = from_file["center_x_mm"]
    if "center_y_mm" in from_file:
        center_y = from_file["center_y_mm"]
    if args.ellipse_center is not None:
        center_x, center_y = args.ellipse_center
    if "angle_deg" in from_file:
        angle_deg = from_file["angle_deg"]
    if args.ellipse_angle is not None:
        angle_deg = args.ellipse_angle

    if center_x is None or center_y is None:
        center_x = frame_size / 2
        center_y = frame_size / 2
        position_assumed = True
        print(
            "Oval position not measured, using frame centre as a placeholder"
        )
    if angle_deg is None:
        angle_deg = 0.0
        angle_assumed = True
        print(
            "Oval angle not measured, using 0 degrees as a placeholder"
        )

    ellipse = {
        "shape": "ellipse",
        "center_x_mm": center_x,
        "center_y_mm": center_y,
        "semi_axis_a_mm": CONFIG["oval_object"]["long_diameter"] / 2,
        "semi_axis_b_mm": CONFIG["oval_object"]["short_diameter"] / 2,
        "angle_deg": angle_deg,
        "position_assumed": position_assumed,
        "angle_assumed": angle_assumed,
    }

    counts = {"lay": 0, "cut": 0, "skip": 0}
    for stone in plan["stones"]:
        status = ellipse_status(stone, ellipse)
        stone["ellipse_status"] = status
        counts[status] += 1

    plan["parameters"]["ellipse"] = ellipse
    plan["parameters"]["ellipse_status_counts"] = counts
    plan["position_assumed"] = position_assumed
    print(
        f"Oval placement: lay={counts['lay']}, cut={counts['cut']}, "
        f"skip={counts['skip']}."
    )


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
    ]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for stone in plan["stones"]:
            writer.writerow({column: stone[column] for column in columns})
    print(f"Exported CSV: {path}")


def draw_plan(plan, path):
    pitch = plan["parameters"]["grid_pitch_mm"]
    gap = plan["parameters"]["joint_width_mm"]
    grid_size = plan["parameters"]["grid_size_cells"]

    fig, ax = plt.subplots(figsize=(10, 10))
    colors = {
        "border": "#E67E22",
        "herringbone": "#4C78A8",
        "edge_square": "#59A14F",
    }

    for stone in plan["stones"]:
        cx0 = stone["cx0"]
        cy0 = stone["cy0"]
        wc = stone["wc"]
        hc = stone["hc"]
        left = cx0 * pitch
        bottom = cy0 * pitch
        width = wc * pitch - gap
        height = hc * pitch - gap
        rect = Rectangle(
            (left, bottom),
            width,
            height,
            facecolor=colors[stone["zone"]],
            edgecolor="black",
            linewidth=0.8,
        )
        ax.add_patch(rect)

    frame_size = grid_size * pitch - gap
    ax.set_xlim(-0.05 * frame_size, 1.05 * frame_size)
    ax.set_ylim(-0.05 * frame_size, 1.05 * frame_size)
    ax.set_aspect("equal")
    ax.set_title("Paving Laying Plan")
    ax.set_xlabel("X position (mm)")
    ax.set_ylabel("Y position (mm)")
    ax.grid(True, linestyle=":", linewidth=0.5)

    legend_items = [
        Rectangle((0, 0), 1, 1, facecolor=colors[name], edgecolor="black")
        for name in ("border", "herringbone", "edge_square")
    ]
    ax.legend(
        legend_items,
        ["Border", "Herringbone", "Edge square"],
        loc="upper right",
    )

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
        legend_labels = [
            "Border",
            "Herringbone",
            "Edge square",
            "Oval obstacle (position assumed)" if obstacle["position_assumed"] else "Oval obstacle",
        ]
        ax.legend(legend_items, legend_labels, loc="upper right")

    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"Exported plot: {path}")


def parse_args():
    script_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        description="Generate a digital paving laying plan."
    )
    parser.add_argument(
        "--g",
        "--joint-width",
        dest="gap",
        type=float,
        default=5.0,
        help="Joint width in millimetres (default: 5).",
    )
    parser.add_argument(
        "--json",
        type=Path,
        default=script_dir / "paving_plan.json",
        help="JSON output path.",
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=script_dir / "paving_plan.csv",
        help="CSV output path.",
    )
    parser.add_argument(
        "--plot",
        type=Path,
        default=script_dir / "paving_plan.png",
        help="Matplotlib plot output path.",
    )
    parser.add_argument(
        "--no-plot",
        action="store_true",
        help="Skip plot generation.",
    )
    parser.add_argument(
        "--ellipse-center",
        nargs=2,
        type=float,
        metavar=("X", "Y"),
        help="Measured ellipse centre from the inner bottom-left frame corner.",
    )
    parser.add_argument(
        "--ellipse-angle",
        type=float,
        help="Measured ellipse long-axis direction in degrees.",
    )
    parser.add_argument(
        "--obstacle-json",
        type=Path,
        help="JSON file containing ellipse centre and angle.",
    )
    parser.add_argument(
        "--no-ellipse",
        action="store_true",
        help="Generate the plan without ellipse analysis.",
    )
    return parser, parser.parse_args()


def main():
    parser, args = parse_args()
    if args.gap < 0:
        parser.error("Joint width must be non-negative.")

    try:
        plan = generate_plan(args.gap)
        frame_size = plan["parameters"]["real_interior_size_mm"]
        if args.no_ellipse:
            for stone in plan["stones"]:
                stone["ellipse_status"] = "not_applicable"
            plan["parameters"]["ellipse"] = None
            plan["parameters"]["ellipse_status_counts"] = {
                "lay": 0,
                "cut": 0,
                "skip": 0,
            }
            plan["position_assumed"] = False
            print("Oval ellipse analysis disabled.")
        else:
            apply_obstacle(plan, args, frame_size)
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
