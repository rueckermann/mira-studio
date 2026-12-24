# SPDX-License-Identifier: GPL-3.0-or-later
"""Roughing and finishing toolpaths over a height map.

A toolpath is a list of Segments run in order. Each segment is a polyline
of tool-tip positions (mm) and a kind: RAPID (G0), PLUNGE (G1 at plunge
feed) or CUT (G1 at cutting feed).
"""
from dataclasses import dataclass, field

import numpy as np

from .cutters import BALL, FLAT, Cutter, drop_cutter

RAPID = "RAPID"
PLUNGE = "PLUNGE"
CUT = "CUT"

ROUGH = "ROUGH"
FINISH = "FINISH"


@dataclass
class Segment:
    kind: str
    points: np.ndarray  # (n, 3)


@dataclass
class Operation:
    name: str = "Roughing"
    kind: str = ROUGH
    cutter: Cutter = field(default_factory=lambda: Cutter(FLAT, 12.0))
    stepover: float = 5.0        # mm between passes
    stepdown: float = 10.0       # mm per layer (roughing)
    allowance: float = 1.0       # mm of material left for finishing (roughing)
    direction: str = "X"         # X, Y or XY (finishing both ways)
    feed: float = 3000.0         # mm/min
    plunge: float = 800.0        # mm/min
    spindle: int = 18000         # rpm


@dataclass
class Toolpath:
    operation: Operation
    segments: list
    warnings: list = field(default_factory=list)

    def length(self, kind):
        total = 0.0
        for s in self.segments:
            if s.kind == kind and len(s.points) > 1:
                total += float(np.linalg.norm(np.diff(s.points, axis=0), axis=1).sum())
        return total

    def estimated_minutes(self, rapid_rate=6000.0):
        op = self.operation
        return (self.length(CUT) / op.feed + self.length(PLUNGE) / op.plunge
                + self.length(RAPID) / rapid_rate)

    def all_points(self, kinds=(CUT, PLUNGE)):
        pts = [s.points for s in self.segments if s.kind in kinds]
        return np.concatenate(pts) if pts else np.zeros((0, 3))


def simplify(points, tol):
    """Douglas-Peucker: drop points that lie within `tol` mm of a straight line."""
    n = len(points)
    if n < 3 or tol <= 0:
        return points
    keep = np.zeros(n, bool)
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        p0, p1 = points[a], points[b]
        seg = p1 - p0
        L2 = float(seg @ seg)
        mid = points[a + 1:b]
        if L2 < 1e-18:
            d = np.linalg.norm(mid - p0, axis=1)
        else:
            t = np.clip(((mid - p0) @ seg) / L2, 0.0, 1.0)
            d = np.linalg.norm(mid - (p0 + t[:, None] * seg), axis=1)
        i = int(np.argmax(d))
        if d[i] > tol:
            k = a + 1 + i
            keep[k] = True
            stack.append((a, k))
            stack.append((k, b))
    return points[keep]


class _Planner:
    """Shared row/link logic. Works on a map whose rows run along X."""

    def __init__(self, comp, xs, ys, top, safe_z, stepover, res, tol):
        self.comp = comp
        self.xs = xs
        self.ys = ys
        self.top = top
        self.safe_z = safe_z
        self.res = res
        self.tol = tol
        step = max(1, int(round(stepover / res)))
        rows = list(range(0, comp.shape[0], step))
        if rows[-1] != comp.shape[0] - 1:
            rows.append(comp.shape[0] - 1)
        self.rows = rows
        self.segments = []
        self.pos = None  # current tool position

    def _comp_at(self, x, y):
        """Safe tip height at arbitrary points: max of the 4 surrounding cells."""
        fx = (np.asarray(x) - self.xs[0]) / self.res
        fy = (np.asarray(y) - self.ys[0]) / self.res
        ny, nx = self.comp.shape
        x0 = np.clip(np.floor(fx).astype(int), 0, nx - 1)
        y0 = np.clip(np.floor(fy).astype(int), 0, ny - 1)
        x1 = np.clip(x0 + 1, 0, nx - 1)
        y1 = np.clip(y0 + 1, 0, ny - 1)
        c = self.comp
        return np.maximum.reduce([c[y0, x0], c[y0, x1], c[y1, x0], c[y1, x1]])

    def _emit(self, kind, pts):
        pts = np.asarray(pts, dtype=np.float64)
        if kind == CUT:
            pts = simplify(pts, self.tol)
        self.segments.append(Segment(kind, pts))
        self.pos = pts[-1].copy()

    def retract_and_move(self, target):
        """Lift to safe height, travel above `target`, then plunge into it.

        Rapids only go down to 2 mm above the top of the stock; everything
        below that is fed at the plunge rate, so a rapid never hits material.
        """
        target = np.asarray(target, dtype=np.float64)
        if self.pos is not None and self.pos[2] < self.safe_z - 1e-9:
            self._emit(RAPID, [[self.pos[0], self.pos[1], self.safe_z]])
        self._emit(RAPID, [[target[0], target[1], self.safe_z]])
        approach = min(self.safe_z, self.top + 2.0)
        if target[2] < approach - 1e-9 and approach < self.safe_z - 1e-9:
            self._emit(RAPID, [[target[0], target[1], approach]])
        self._emit(PLUNGE, [target])

    def link(self, target, floor_level, max_link):
        """Feed from the current position to `target` without gouging.

        Short links (the step from one pass to the next) are fed directly,
        riding over the model wherever it is higher. Long links retract.
        """
        a = self.pos
        target = np.asarray(target, dtype=np.float64)
        d = float(np.linalg.norm(target[:2] - a[:2]))
        if d > max_link:
            self.retract_and_move(target)
            return
        n = max(2, int(np.ceil(d / self.res)) + 1)
        t = np.linspace(0.0, 1.0, n)
        x = a[0] + (target[0] - a[0]) * t
        y = a[1] + (target[1] - a[1]) * t
        z = np.minimum(np.maximum(floor_level, self._comp_at(x, y)), self.top)
        z[0] = max(z[0], a[2])
        z[-1] = max(z[-1], target[2])
        pts = np.column_stack([x, y, z])
        pts[0] = a
        if np.linalg.norm(pts[-1] - target) > 1e-9:
            pts = np.vstack([pts, target])
        self._emit(CUT, pts)

    def run_rows(self, level, prev_level, lead, max_link, only_where_cutting):
        flip = False
        started = False
        for iy in self.rows:
            z = np.minimum(np.maximum(level, self.comp[iy]), self.top)
            if only_where_cutting:
                cutting = z < prev_level - 1e-6
                if not cutting.any():
                    continue
                idx = np.nonzero(cutting)[0]
                i0 = max(0, idx[0] - lead)
                i1 = min(len(z) - 1, idx[-1] + lead)
            else:
                i0, i1 = 0, len(z) - 1
            span = np.arange(i0, i1 + 1)
            if flip:
                span = span[::-1]
            pts = np.column_stack([self.xs[span], np.full(len(span), self.ys[iy]), z[span]])
            if not started:
                self.retract_and_move(pts[0])
                started = True
            else:
                self.link(pts[0], level, max_link)
            self._emit(CUT, pts)
            flip = not flip
        return started


def _plan(comp, xs, ys, top, safe_z, op, res, tol, levels):
    planner = _Planner(comp, xs, ys, top, safe_z, op.stepover, res, tol)
    lead = int(np.ceil(op.cutter.radius / res))
    max_link = max(4.0 * op.stepover, 4.0 * op.cutter.diameter)
    prev = top
    for level in levels:
        planner.run_rows(level, prev, lead, max_link, only_where_cutting=op.kind == ROUGH)
        prev = level
    if planner.pos is not None:
        planner._emit(RAPID, [[planner.pos[0], planner.pos[1], safe_z]])
    return planner.segments


def _swap_xy(segments):
    for s in segments:
        s.points = s.points[:, [1, 0, 2]]
    return segments


def plan_operation(heights, grid, op, top, floor, safe_z, tol=0.02):
    """Plan one operation. Returns a Toolpath."""
    warnings = []
    if op.kind == ROUGH:
        comp = drop_cutter(heights, grid.res, op.cutter, floor, extra_radius=op.allowance) + op.allowance
        bottom = float(max(comp.min(), floor + op.allowance))
        depth = top - bottom
        nlev = max(1, int(np.ceil(depth / op.stepdown - 1e-9)))
        levels = [max(top - op.stepdown * (k + 1), bottom) for k in range(nlev)]
    else:
        comp = drop_cutter(heights, grid.res, op.cutter, floor)
        levels = [float(comp.min())]
        bottom = float(comp.min())
    comp = np.minimum(comp, top)

    if top - bottom > op.cutter.flute_length:
        warnings.append(
            f"{op.name}: cutting {top - bottom:.0f} mm deep but the {op.cutter.describe()} "
            f"has {op.cutter.flute_length:g} mm of flute. Use a longer tool or cut from both sides.")

    xs, ys = grid.xs, grid.ys
    directions = ["X", "Y"] if op.direction == "XY" else [op.direction]
    segments = []
    for d in directions:
        if d == "X":
            segs = _plan(comp, xs, ys, top, safe_z, op, grid.res, tol, levels)
        else:
            segs = _swap_xy(_plan(comp.T.copy(), ys, xs, top, safe_z, op, grid.res, tol, levels))
        segments.extend(segs)
    return Toolpath(op, segments, warnings), comp


def check_gouge(toolpath, comp, grid, tolerance=0.05):
    """Return the worst amount (mm) any cutting point sits below the safe
    tip height. 0 means no gouging was found at the grid resolution."""
    pts = toolpath.all_points()
    if len(pts) == 0:
        return 0.0
    ix, iy = grid.to_index(pts[:, 0], pts[:, 1])
    below = comp[iy, ix] - pts[:, 2]
    worst = float(below.max())
    return max(0.0, worst - tolerance) if worst > tolerance else 0.0
