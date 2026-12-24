# SPDX-License-Identifier: GPL-3.0-or-later
"""A CAM job: one model, its stock, a list of operations, one machine."""
from dataclasses import dataclass, field

import numpy as np

from .cutters import BALL, FLAT, Cutter
from .heightmap import Grid, patch_holes, rasterize
from .post import MACHINES, POSTS, write_gcode
from .toolpaths import FINISH, ROUGH, Operation, check_gouge, plan_operation

ORIGINS = {
    "TOP_FRONT_LEFT": "Stock top, front-left corner",
    "TOP_CENTER": "Stock top, centre",
    "TABLE_FRONT_LEFT": "Table surface (stock bottom), front-left corner",
}


@dataclass
class Stock:
    margin: float = 15.0      # mm of stock around the model in X and Y
    top_extra: float = 2.0    # mm of stock above the model's highest point
    floor: float = None       # deepest cut, mm; None = model's lowest point


@dataclass
class Job:
    triangles: np.ndarray                    # (n, 3, 3) in mm
    operations: list = field(default_factory=list)
    stock: Stock = field(default_factory=Stock)
    resolution: float = 0.5                  # mm per height-map cell
    machine: str = "C2141"
    post: str = None                         # None = the machine's own
    origin: str = "TOP_FRONT_LEFT"
    clearance: float = 10.0                  # mm above stock top for rapids
    patch_gap: float = 3.0                   # mm; mesh holes up to this size are filled
    tolerance: float = 0.02                  # mm; path simplification

    def run(self, progress=None):
        tris = np.asarray(self.triangles, dtype=np.float64).reshape(-1, 3, 3)
        if len(tris) == 0:
            raise ValueError("The model has no faces to machine.")
        lo = tris.reshape(-1, 3).min(axis=0)
        hi = tris.reshape(-1, 3).max(axis=0)
        reach = max([op.cutter.radius + (op.allowance if op.kind == ROUGH else 0.0)
                     for op in self.operations] or [0.0])
        margin = max(self.stock.margin, reach + self.resolution)
        floor = float(lo[2]) if self.stock.floor is None else float(self.stock.floor)
        top = float(hi[2]) + self.stock.top_extra
        grid = Grid.around(lo[0] - margin, lo[1] - margin, hi[0] + margin, hi[1] + margin, self.resolution)
        say = progress or (lambda msg: None)

        say("Reading the model from above")
        heights, covered = rasterize(tris, grid, floor)
        heights = np.maximum(heights, floor)
        gap_cells = int(round(self.patch_gap / self.resolution))
        heights, patched = patch_holes(heights, covered, gap_cells)

        safe_z = top + self.clearance
        stock_box = (grid.x0, grid.y0, floor, grid.x0 + grid.nx * grid.res, grid.y0 + grid.ny * grid.res, top)
        if self.origin == "TOP_CENTER":
            origin = ((stock_box[0] + stock_box[3]) / 2, (stock_box[1] + stock_box[4]) / 2, top)
        elif self.origin == "TABLE_FRONT_LEFT":
            origin = (stock_box[0], stock_box[1], floor)
        else:
            origin = (stock_box[0], stock_box[1], top)

        warnings = []
        if patched:
            warnings.append(f"Filled {patched * self.resolution ** 2:.0f} mm² of small holes in the mesh "
                            f"(gaps up to {self.patch_gap:g} mm). Check the model if that is unexpected.")
        machine = MACHINES.get(self.machine)
        if machine:
            sx, sy = stock_box[3] - stock_box[0], stock_box[4] - stock_box[1]
            fits = sx <= machine.x_travel and sy <= machine.y_travel
            fits_rotated = sy <= machine.x_travel and sx <= machine.y_travel
            if not fits and fits_rotated:
                warnings.append(f"The stock ({sx:.0f} x {sy:.0f} mm) only fits the {machine.label} "
                                f"if the model is rotated 90 degrees.")
            elif not fits:
                warnings.append(f"The stock ({sx:.0f} x {sy:.0f} mm) is larger than the "
                                f"{machine.x_travel:.0f} x {machine.y_travel:.0f} mm travel of the {machine.label}.")
            if machine.z_travel and (safe_z - floor) > machine.z_travel:
                warnings.append(f"The job needs {safe_z - floor:.0f} mm of Z travel; the machine has "
                                f"{machine.z_travel:.0f} mm.")

        toolpaths, comps = [], []
        for op in self.operations:
            say(f"Planning {op.name}")
            tp, comp = plan_operation(heights, grid, op, top, floor, safe_z, self.tolerance)
            gouge = check_gouge(tp, comp, grid)
            if gouge > 0:
                tp.warnings.append(f"{op.name}: a point sits {gouge:.2f} mm below the safe surface. "
                                   "Do not run this file; report it as a bug.")
            if machine and op.spindle > machine.max_rpm:
                tp.warnings.append(f"{op.name}: {op.spindle} rpm is above the machine's {machine.max_rpm} rpm.")
            toolpaths.append(tp)
            comps.append(comp)
            warnings.extend(tp.warnings)

        return JobResult(self, grid, heights, covered, toolpaths, comps, stock_box, origin, safe_z, warnings)


@dataclass
class JobResult:
    job: Job
    grid: Grid
    heights: np.ndarray
    covered: np.ndarray
    toolpaths: list
    comps: list
    stock_box: tuple
    origin: tuple
    safe_z: float
    warnings: list

    @property
    def post(self):
        key = self.job.post or MACHINES.get(self.job.machine, MACHINES["GENERIC"]).post
        return POSTS[key]

    def gcode(self, index, title="Studio CAM"):
        return write_gcode(self.toolpaths[index], self.post, self.origin, self.safe_z, title)

    def file_names(self, base):
        names = []
        for i, tp in enumerate(self.toolpaths, 1):
            c = tp.operation.cutter
            kind = "ball" if c.kind == BALL else "flat"
            safe = "".join(ch if ch.isalnum() else "_" for ch in tp.operation.name.lower()).strip("_")
            names.append(f"{base}_{i:02d}_{safe}_{c.diameter:g}mm_{kind}{self.post.extension}")
        return names

    def summary(self):
        x0, y0, z0, x1, y1, z1 = self.stock_box
        lines = [
            f"Stock: {x1 - x0:.1f} x {y1 - y0:.1f} x {z1 - z0:.1f} mm",
            f"Work zero: {ORIGINS[self.job.origin]}",
            f"Safe height: {self.safe_z - self.origin[2]:.1f} mm above zero",
        ]
        total = 0.0
        for i, tp in enumerate(self.toolpaths, 1):
            mins = tp.estimated_minutes(MACHINES.get(self.job.machine, MACHINES["GENERIC"]).rapid_rate)
            total += mins
            lines.append(f"{i}. {tp.operation.name} with {tp.operation.cutter.describe()}: "
                         f"{tp.length('CUT') / 1000:.1f} m of cutting, about {mins:.0f} min")
        lines.append(f"Total machining time: about {total:.0f} min")
        return lines


def default_operations(rough_diameter=12.0, finish_diameter=6.0, rough_feed=3000.0, finish_feed=2500.0):
    """A sensible starting point for foam moulds: rough with a flat end mill,
    finish with a ball nose. Every value can be edited afterwards."""
    return [
        Operation("Roughing", ROUGH, Cutter(FLAT, rough_diameter, 50.0),
                  stepover=rough_diameter * 0.45, stepdown=rough_diameter * 1.5, allowance=1.0,
                  direction="X", feed=rough_feed, plunge=rough_feed / 3, spindle=16000),
        Operation("Finishing", FINISH, Cutter(BALL, finish_diameter, 50.0),
                  stepover=finish_diameter * 0.15, direction="X",
                  feed=finish_feed, plunge=finish_feed / 3, spindle=18000),
    ]
