# SPDX-License-Identifier: GPL-3.0-or-later
"""Studio CAM engine: mesh -> height map -> toolpaths -> G-code.

Pure Python + NumPy, no Blender dependency, so it can be tested and reused
on its own. All units are millimetres.
"""
from .cutters import BALL, FLAT, Cutter, drop_cutter
from .heightmap import Grid, patch_holes, rasterize
from .job import ORIGINS, Job, JobResult, Stock, default_operations
from .post import MACHINES, POSTS, parse_moves, write_gcode
from .toolpaths import CUT, FINISH, PLUNGE, RAPID, ROUGH, Operation, Toolpath, check_gouge

__all__ = [
    "BALL", "FLAT", "Cutter", "drop_cutter", "Grid", "patch_holes", "rasterize",
    "ORIGINS", "Job", "JobResult", "Stock", "default_operations",
    "MACHINES", "POSTS", "parse_moves", "write_gcode",
    "CUT", "FINISH", "PLUNGE", "RAPID", "ROUGH", "Operation", "Toolpath", "check_gouge",
]
