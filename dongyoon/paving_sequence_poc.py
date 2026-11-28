"""Compare placement and inspection policies on a fixed-width paving strip.

Run from the repo root: python3 dongyoon/paving_sequence_poc.py
This is a 1D geometric model with rotated 195 x 95 mm paver envelopes.
The noise parameters are hypothetical. No robot or camera is used.
"""

import argparse
import math
import random
from dataclasses import dataclass


WIDTH = 95.0
LENGTH = 195.0
MIN_JOINT = 3.0
MAX_JOINT = 5.0
SLOTS = 5
EASY_FIRST = (0, 2, 4, 1, 3)
IN_SEQUENCE = tuple(range(SLOTS))


@dataclass(frozen=True)
class Attempt:
    placement_x: float
    placement_yaw: float
    observed_centre_error: float
    observed_left_error: float
    observed_right_error: float


def envelope(centre, yaw):
    angle = math.radians(yaw)
    half = (WIDTH * abs(math.cos(angle)) + LENGTH * abs(math.sin(angle))) / 2
    return centre - half, centre + half


def select_inspection(policy, slot, laid):
    if policy == "all":
        return True
    if policy == "none":
        return False
    at_boundary = slot in (0, SLOTS - 1)
    closes_gap = slot - 1 in laid and slot + 1 in laid
    leaves_single_slot = any(slot + step not in laid and slot + 2 * step in laid for step in (-1, 1))
    return at_boundary or closes_gap or leaves_single_slot


def local_edges(laid, slot, pitch):
    """Use an existing neighbour, or reserve a nominal envelope for a future one."""
    left = laid.get(slot - 1, envelope((slot - 1) * pitch, 0))[1]
    right = laid.get(slot + 1, envelope((slot + 1) * pitch, 0))[0]
    return left, right


def fits(bounds, laid, slot):
    left = max(end for index, (_, end) in laid.items() if index < slot)
    right = min(start for index, (start, _) in laid.items() if index > slot)
    return bounds[0] >= left and bounds[1] <= right


def corrected_centre(left, right):
    """Find a centre that satisfies both joints for a straight nominal paver."""
    half = WIDTH / 2
    low = max(left + half + MIN_JOINT, right - half - MAX_JOINT)
    high = min(left + half + MAX_JOINT, right - half - MIN_JOINT)
    return (low + high) / 2 if low <= high else None


def simulate(order, policy, joint, draws):
    pitch = WIDTH + joint
    laid = {-1: envelope(-pitch, 0), SLOTS: envelope(SLOTS * pitch, 0)}
    inspections = retries = rejected = 0
    for slot in order:
        detailed = select_inspection(policy, slot, laid)
        inspections += int(detailed)
        first, second = draws[slot]
        centre = slot * pitch + first.placement_x
        initial = envelope(centre, first.placement_yaw)
        chosen = initial if fits(initial, laid, slot) else None
        rejected += int(chosen is None)
        if detailed:
            left, right = local_edges(laid, slot, pitch)
            left += first.observed_left_error
            right += first.observed_right_error
            observed_left = initial[0] + first.observed_centre_error
            observed_right = initial[1] + first.observed_centre_error
            reported_joints = (observed_left - left, right - observed_right)
            new_centre = corrected_centre(left, right)
            if new_centre is not None and (
                chosen is None or any(not MIN_JOINT <= gap <= MAX_JOINT for gap in reported_joints)
            ):
                retries += 1
                inspections += 1
                retry = envelope(new_centre + second.placement_x, second.placement_yaw)
                # A rejected retry sends the lifted paver to a buffer, leaving the slot open.
                chosen = retry if fits(retry, laid, slot) else None
                rejected += int(chosen is None)
        if chosen is not None:
            laid[slot] = chosen

    placed = len(laid) - 2
    gaps = [laid[i + 1][0] - laid[i][1] for i in range(-1, SLOTS) if i in laid and i + 1 in laid]
    good = sum(MIN_JOINT <= gap <= MAX_JOINT for gap in gaps)
    return placed, good, good == SLOTS + 1, inspections, retries, rejected


def make_draws(rng, x_sigma, yaw_sigma, measurement_sigma, retry_multiplier):
    def attempt(multiplier):
        return Attempt(
            rng.gauss(0, x_sigma * multiplier),
            rng.gauss(0, yaw_sigma * multiplier),
            rng.gauss(0, measurement_sigma),
            rng.gauss(0, measurement_sigma),
            rng.gauss(0, measurement_sigma),
        )

    return [(attempt(1), attempt(retry_multiplier)) for _ in range(SLOTS)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=20261128)
    args = parser.parse_args()
    if args.rows < 1:
        parser.error("--rows must be positive")
    policies = [
        (f"{label} / {policy}", order, policy)
        for label, order in [("easy-first", EASY_FIRST), ("in sequence", IN_SEQUENCE)]
        for policy in ("none", "selective", "all")
    ]
    scenarios = [
        (4.0, 1.2, 0.35, 0.25, 0.35),
        (4.0, 2.4, 0.70, 0.60, 0.35),
        (4.0, 2.4, 0.70, 0.60, 1.00),
        (2.4, 1.2, 0.35, 0.25, 0.35),
    ]
    for joint, x_sigma, yaw_sigma, measurement, retry_multiplier in scenarios:
        rng = random.Random(args.seed)
        print(f"\n{args.rows} strips per policy | nominal joint {joint:g} mm | "
              f"initial noise {x_sigma:g} mm / {yaw_sigma:g} deg | observation noise {measurement:g} mm | "
              f"retry noise factor {retry_multiplier:g}")
        print("policy                        placed/5   good joints/6   all good   inspections   retries   rejected")
        totals = [[0] * 6 for _ in policies]
        for _ in range(args.rows):
            draws = make_draws(rng, x_sigma, yaw_sigma, measurement, retry_multiplier)
            for total, (_, order, policy) in zip(totals, policies):
                for index, value in enumerate(simulate(order, policy, joint, draws)):
                    total[index] += value
        for total, (label, _, _) in zip(totals, policies):
            placed, good, all_good, inspected, retried, rejected = (count / args.rows for count in total)
            print(f"{label:29} {placed:>8.2f} {good:>15.2f} {all_good:>10.1%} {inspected:>13.2f} "
                  f"{retried:>9.2f} {rejected:>10.2f}")


if __name__ == "__main__":
    main()
