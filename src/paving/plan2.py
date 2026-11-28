"""Plan one stone from calibrated camera observations in the current parking position."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import cv2
import numpy as np

from . import plan, stack
from .robot import Pose
from .run import FIRST_TOUCH_ABOVE_PRESSED, Recipe, check_plan


@dataclass
class BedFrame:
    # Bottom-left plan origin at paver-top height and plan axes, all in base mm.
    origin: np.ndarray
    axes: np.ndarray
    reprojection_px: float
    board_type: str | None = None

    def to_base(self, xyz):
        return self.origin + self.axes @ xyz

    def local_points(self, scan):
        return (scan.B - self.origin) @ self.axes


def _grid_points(image):
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    board = cv2.aruco.GridBoard((2, 2), 40, 20, dictionary)
    corners, ids, _ = cv2.aruco.ArucoDetector(dictionary).detectMarkers(image)
    if ids is None:
        return None
    if len(set(ids.ravel()).intersection(board.getIds().ravel())) < 2:
        return None
    objects, pixels = board.matchImagePoints(corners, ids)
    if objects is None or len(objects) < 8 or len(set(ids.ravel())) != len(ids):
        return None
    return objects, pixels


def _a3_points(image):
    # Geometry of the landscape charuco_A3.pdf, in millimetres.
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_5X5_100)
    board = cv2.aruco.CharucoBoard((9, 6), 42, 31, dictionary)
    corners, ids, _, markers = cv2.aruco.CharucoDetector(board).detectBoard(image)
    if ids is None or len(ids) < 8 or board.checkCharucoCornersCollinear(ids):
        return None
    # The smaller A4 print shares IDs 0..16 but has a different scale.
    if markers is None or not np.any((markers >= 17) & (markers < 27)):
        return None
    return board.matchImagePoints(corners, ids)


def locate_board(scan, marker_xy):
    """Locate one supported sheet using the bottom-left of its active pattern."""
    fits = []
    for name, height, detect in (('grid-2x2', 100, _grid_points), ('charuco-A3', 252, _a3_points)):
        points = detect(scan.img)
        if points is not None:
            frame = _fit_board(scan, marker_xy, *points, height, name)
            if frame is not None:
                fits.append(frame)
    # One measured offset cannot describe two different sheets in the same view.
    return fits[0] if len(fits) == 1 else None


def _fit_board(scan, marker_xy, objects, pixels, height, name):
    objects = objects.reshape(-1, 3).astype(float)
    # Use marker-local right/up coordinates for PnP, then subtract the plan offset.
    objects[:, 1] = height - objects[:, 1]
    pixels = pixels.reshape(-1, 1, 2).astype(float)
    normalized = cv2.fisheye.undistortPoints(pixels, scan.K, scan.D)
    ok, rv, tv = cv2.solvePnP(objects, normalized, np.eye(3), None)
    if not ok:
        return None
    rotation = cv2.Rodrigues(rv)[0]
    camera_points = objects @ rotation.T + tv.ravel()
    projected = cv2.fisheye.projectPoints(objects[:, None, :], rv, tv, scan.K, scan.D)[0]
    error = float(np.sqrt(np.mean(np.sum((projected - pixels) ** 2, axis=2))))
    axes = scan.Rbc @ rotation
    if (not np.isfinite(error) or error > 3 or camera_points[:, 2].min() <= 0
            or axes[2, 2] < math.cos(math.radians(6))):
        return None
    origin = scan.tbc + scan.Rbc @ tv.ravel() - axes @ np.array([*marker_xy, 0.0])
    return BedFrame(origin, axes, error, name)


def surface(points, stone, margin=0.0):
    """Return local surface height only when all nine footprint regions have depth."""
    xy = points[:, :2] - [stone['x_mm'], stone['y_mm']]
    angle = math.radians(stone['angle_deg'])
    c, s = math.cos(angle), math.sin(angle)
    # Axis-aligned precrop avoids rotating the full scene for every plan slot.
    length = stone['length_mm'] + 2 * margin
    width = stone['width_mm'] + 2 * margin
    near = np.max(np.abs(xy), axis=1) <= math.hypot(length, width) / 2
    uv = xy[near] @ np.array([[c, -s], [s, c]]) / [length, width] + 0.5
    inside = np.all((uv >= 0) & (uv < 1), axis=1)
    if inside.sum() < 36:
        return None
    bins = (uv[inside] * 3).astype(int)
    if np.min(np.bincount(bins[:, 0] * 3 + bins[:, 1], minlength=9)) < 2:
        return None
    z = points[near, 2][inside]
    low, high = np.percentile(z, [3, 97])
    if margin >= 0 and np.any(z > np.median(z) + 12):
        # A small obstruction at the edge can disappear in a percentile spread.
        return None
    if high - low > 12:
        return None
    return float(np.median(z))


def capture_bed(scan, frame, layout, joint):
    points = frame.local_points(scan)
    if not len(points):
        return []
    low, high = points[:, :2].min(axis=0), points[:, :2].max(axis=0)
    slots, levels = [], {}
    for stone in layout['stones']:
        x, y = stone['x_mm'], stone['y_mm']
        if not (low[0] < x < high[0] and low[1] < y < high[1]):
            continue
        z = surface(points, stone, -8)
        if z is None:
            continue
        if abs(z) <= 10:
            state = 'filled'
        elif abs(z + stone['height_mm']) <= 12:
            z = surface(points, stone, joint)
            if z is None or abs(z + stone['height_mm']) > 12:
                continue
            state = 'empty'
        else:
            continue
        slots.append({**stone, 'state': state})
        levels[stone['laying_order']] = z
    candidates = plan.local_candidates(layout, {'frame': 'vlad_bed_mm', 'slots': slots})
    return [(s, levels[s['laying_order']]) for s in candidates]


@dataclass
class Planner:
    layout: dict
    marker_xy: tuple
    reference: Pose
    settings: dict
    joint: float
    box: dict
    frame: BedFrame | None = None
    slots: list = field(default_factory=list)
    candidates: list = field(default_factory=list)
    pickup: stack.Stone | None = None
    target: dict | None = None
    reasons: list = field(default_factory=list)

    def outside_bed(self, xy):
        if self.frame is None:
            return True
        # XY projection of the bed plane (tilt is limited by locate_board).
        local = np.linalg.solve(self.frame.axes[:2, :2], np.asarray(xy) - self.frame.origin[:2])
        size = self.layout['parameters']['real_interior_size_mm']
        return bool(np.any((local < -stack.L / 2) | (local > size + stack.L / 2)))

    def observe(self, scan, role):
        """Ingest one fresh view. Only close wrist evidence can qualify a grip."""
        if role in ('overview', 'bed'):
            frame = locate_board(scan, self.marker_xy)
            if frame is not None:
                self.frame = frame
                self.slots = []
            if self.frame is not None:
                current = capture_bed(scan, self.frame, self.layout, self.joint)
                if current or role == 'bed':
                    self.slots = current
        if role in ('overview', 'pile') and len(scan.B) >= 200:
            # Estimate a search plane from this pile, without a taught pile location.
            z = float(np.percentile(scan.B[:, 2], 85))
            found = [{**c, 'search_z': z} for c in stack.far_candidates(scan, z)
                     if self.outside_bed([c['x'], c['y']])]
            if found or role == 'pile':
                self.candidates = found
                self.pickup = None
        self.candidates = [c for c in self.candidates if self.outside_bed([c['x'], c['y']])]
        if self.pickup and not self.outside_bed([self.pickup.x, self.pickup.y]):
            self.pickup = None
        self.reasons = []
        if role == 'close':
            self.pickup = None
            rejected = []
            for candidate in self.candidates:
                xy = [candidate['x'], candidate['y']]
                on = np.linalg.norm(scan.B[:, :2] - xy, axis=1) < 30
                if on.sum() < 50:
                    continue
                settings = {**self.settings, 'layer_top_z': float(np.median(scan.B[on, 2]))}
                stone = stack.examine(scan, candidate, settings)
                if stone.ok and self.outside_bed([stone.x, stone.y]):
                    self.pickup = stone
                    break
                rejected.append(candidate)
                self.reasons.append(stone.reason or 'candidate overlaps bed')
            # Try an unexamined stone first on the next close look.
            self.candidates = [c for c in self.candidates if c not in rejected] + rejected
        self.target = self.build_target()

    def missing(self):
        missing = []
        if self.frame is None or not self.slots:
            missing.append('bed')
        if not self.candidates:
            missing.append('pile')
        elif self.pickup is None:
            missing.append('close')
        elif self.target is None and self.slots:
            missing.append('bed')
        return missing

    def next_view(self, available):
        """Prioritize views capable of resolving missing evidence; stable tie order."""
        needs = self.missing()
        if not needs:
            return None
        def value(view):
            role = view[0]
            if role == 'overview':
                return sum(n in ('bed', 'pile') for n in needs)
            return int(role in needs)
        return max((v for v in available if value(v)), key=value, default=None)

    def build_target(self):
        if self.pickup is None or self.frame is None:
            return None
        grip = self.pickup
        settings = self.settings
        contact_offset = settings['pressed_z'] - settings['layer_top_z']
        pick = stack.pick_pose(grip, self.reference, settings)
        pick.z = grip.top_z + contact_offset
        bed_yaw = math.degrees(math.atan2(self.frame.axes[1, 0], self.frame.axes[0, 0]))
        for stone, ground in self.slots:
            top = self.frame.to_base([stone['x_mm'], stone['y_mm'], ground + stone['height_mm']])
            # At the reference tool orientation the stone's long axis points along base Y.
            yaw = bed_yaw + stone['angle_deg'] - 90
            yaw = grip.yaw + (yaw - grip.yaw + 90) % 180 - 90
            x, y = stack.tool_xy(top[:2], yaw, settings)
            place = Pose(float(x), float(y), float(top[2]) + contact_offset + FIRST_TOUCH_ABOVE_PRESSED,
                         stack.turn_z(self.reference.q, yaw), self.reference.conf)
            t = dict(stone=stone['laying_order'], pick=pick, place=place, column=0, layer=grip.layer,
                     carry_z=max(pick.z + FIRST_TOUCH_ABOVE_PRESSED, place.z) + 150)
            problems = check_plan([t], self.box, Recipe())
            if not problems:
                return t
            self.reasons.extend(problems)
        return None


def main(argv=None):
    from .run2 import command
    return command(argv, planning_only=True)


if __name__ == '__main__':
    raise SystemExit(main())
