"""Plan one stone from calibrated camera observations in the current parking position."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import cv2
import numpy as np

from . import pile_model, plan, stack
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


def bed_observations(scan, frame, layout, joint):
    points = frame.local_points(scan)
    if not len(points):
        return {}
    low, high = points[:, :2].min(axis=0), points[:, :2].max(axis=0)
    seen = {}
    for stone in layout['stones']:
        x, y = stone['x_mm'], stone['y_mm']
        if not (low[0] < x < high[0] and low[1] < y < high[1]):
            continue
        # Unknown evidence at a previously observed slot invalidates its old
        # verdict. A slot entirely outside this view keeps its previous evidence.
        half = math.hypot(stone['length_mm'], stone['width_mm']) / 2 + joint
        local = points[(abs(points[:, 0]-x) <= half) & (abs(points[:, 1]-y) <= half)]
        if not len(local) or not np.any(np.linalg.norm(local[:, :2] - [x, y], axis=1) < stone['width_mm']/2):
            continue
        z = surface(local, stone, -8)
        state = 'unknown'
        if z is not None and abs(z) <= 10:
            state = 'filled'
        elif z is not None and abs(z + stone['height_mm']) <= 12:
            z = surface(local, stone, joint)
            if z is not None and abs(z + stone['height_mm']) <= 12:
                state = 'empty'
        seen[stone['laying_order']] = (state, z)
    return seen


def bed_slots(layout, evidence):
    slots = [{**layout['by_order'][order], 'state': state} for order, (state, _) in evidence.items()]
    candidates = plan.local_candidates(layout, {'frame': 'vlad_bed_mm', 'slots': slots})
    return [(s, evidence[s['laying_order']][1]) for s in candidates]


def easy_slots(layout, evidence, candidates):
    """Prefer three free sides, then two adjacent free sides, on the observed laying front."""
    cells = {}
    for order, (state, _) in evidence.items():
        stone = layout['by_order'][order]
        x0, y0, x1, y1 = plan.grid_bounds(stone)
        if stone.get('ellipse_status') == 'lay':
            for x in range(x0, x1):
                for y in range(y0, y1):
                    cells[x, y] = state
    eligible = []
    for stone, z in candidates:
        x0, y0, x1, y1 = plan.grid_bounds(stone)
        sides = ([(x, y0-1) for x in range(x0, x1)], [(x1, y) for y in range(y0, y1)],
                 [(x, y1) for x in range(x0, x1)], [(x0-1, y) for y in range(y0, y1)])
        free = [all(cells.get(cell) == 'empty' for cell in side) for side in sides]
        if any(free[i] and free[(i+1) % 4] for i in range(4)):
            eligible.append((-sum(free), stone['laying_order'], stone, z))
    return [(stone, z) for _, _, stone, z in sorted(eligible)]


def capture_bed(scan, frame, layout, joint):
    return bed_slots(layout, bed_observations(scan, frame, layout, joint))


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

    detector: object | None = None
    bed_evidence: dict = field(default_factory=dict)
    far_scan: object | None = None
    modeled: list = field(default_factory=list)
    attempted_close: set = field(default_factory=set)
    survey_poses: tuple = ()
    stationary_bed: bool = False
    slot_policy: str = "open"
    bed_depth_views: list = field(default_factory=list)

    def record_bed_depth(self, scan):
        """Keep observed geometry from all bed views in this stationary survey."""
        points = self.frame.local_points(scan)
        size = self.layout['parameters']['real_interior_size_mm']
        inside = ((points[:, :2] >= 0) & (points[:, :2] < size)).all(axis=1)
        self.bed_depth_views.append(points[inside].astype(np.float32))

    def save_bed_model(self, directory):
        """Median measured Z per 10 mm cell, sample counts and unseen cells (NaN)."""
        size = self.layout['parameters']['real_interior_size_mm']
        n = math.ceil(size / 10)
        points = np.concatenate(self.bed_depth_views)
        # A later marker fit can move the reference by a few mm. Keep each
        # view in the original, stationary bed frame throughout a survey.
        xy = np.clip(np.floor(points[:, :2] / 10).astype(int), 0, n - 1)
        cell = xy[:, 1]*n + xy[:, 0]
        order = np.lexsort((points[:, 2], cell))
        cells, starts, counts = np.unique(cell[order], return_index=True, return_counts=True)
        height = np.full(n*n, np.nan, np.float32)
        samples = np.zeros(n*n, np.int32)
        z = points[order, 2]
        height[cells] = (z[starts + (counts-1)//2] + z[starts + counts//2]) / 2
        samples[cells] = counts
        np.savez_compressed(directory/'bed-model.npz', top_z_mm=height.reshape(n, n),
                            sample_count=samples.reshape(n, n), cell_mm=10.,
                            bed_origin_base_mm=self.frame.origin, bed_axes_base=self.frame.axes)
        return dict(file='bed-model.npz', measured_cells=len(cells), total_cells=n*n,
                    views=len(self.bed_depth_views))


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
                if self.frame is not None:
                    size = self.layout['parameters']['real_interior_size_mm']
                    # A displaced anchor changes every slot's physical location.
                    corners = ([0, 0, 0], [size, 0, 0], [0, size, 0], [size, size, 0])
                    shift = max(np.linalg.norm(frame.to_base(v)-self.frame.to_base(v)) for v in corners)
                    if self.stationary_bed and shift > 25:
                        raise ValueError(f'stationary bed anchor disagrees by {shift:.0f} mm across the plan')
                    if not self.stationary_bed and shift > 5:
                        self.bed_evidence.clear()
                        self.bed_depth_views.clear()
                        self.frame = frame
                else:
                    self.frame = frame
            if self.frame is not None:
                self.record_bed_depth(scan)
                self.bed_evidence.update(bed_observations(scan, self.frame, self.layout, self.joint))
                self.slots = bed_slots(self.layout, self.bed_evidence)
                if self.slot_policy == 'easy':
                    self.slots = easy_slots(self.layout, self.bed_evidence, self.slots)
        if role in ('overview', 'pile') and len(scan.B) >= 200:
            # Estimate a search plane from this pile, without a taught pile location.
            z = float(np.percentile(scan.B[:, 2], 85))
            if self.detector is None:
                proposals = [{**c, 'search_z': z} for c in stack.far_candidates(scan, z)]
            else:
                proposals = self.detector.propose(scan, self.settings['layer_top_z'])
            found = [c for c in proposals if self.outside_bed([c['x'], c['y']])]
            if found or role == 'pile':
                self.far_scan = scan
                self.attempted_close.clear()
                self.modeled = []
                self.candidates = found
                self.pickup = None
        self.candidates = [c for c in self.candidates if self.outside_bed([c['x'], c['y']])]
        if self.pickup and not self.outside_bed([self.pickup.x, self.pickup.y]):
            self.pickup = None
        self.reasons = []
        if role == 'close' and self.detector is not None:
            self._model_close(scan)
        elif role == 'close':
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

    def _model_close(self, scan):
        self.pickup = None
        self.modeled = []
        if self.far_scan is None or not self.candidates:
            self.reasons.append('no wrist pile overview')
            return
        if np.linalg.norm(scan.tbc - self.far_scan.tbc) < 1:
            self.reasons.append('close scan repeats the overview camera position')
            return
        for row in self.detector.match(self.far_scan, scan, self.candidates):
            idx = row['id']
            if 'pose' not in row:
                self.reasons.append(f"pile #{idx}: {row['reason']}")
                continue
            pose = row['pose']
            stone = pile_model.qualify(scan, pose, self.settings)
            if not self.outside_bed([stone.x, stone.y]):
                stone.ok, stone.reason = False, 'model overlaps the bed'
            self.modeled.append(dict(id=idx, pose=pose, grip_ok=stone.ok, reason=stone.reason, checks=stone.checks))
            if stone.ok:
                self.pickup = stone
                return
            self.reasons.append(f'pile #{idx}: {stone.reason}')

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
            role, source = view
            if source == 'candidate' and self.detector is not None and not any(
                    c['id'] not in self.attempted_close for c in self.candidates):
                return 0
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
