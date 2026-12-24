# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn a triangle mesh into a top-down height map.

The height map is the bridge between artist meshes and CAM: it only asks
"how high is the surface at this X/Y?", so holes, flipped normals,
overlapping parts and non-manifold geometry do not break it.
All units are millimetres.
"""
from dataclasses import dataclass

import numpy as np


@dataclass
class Grid:
    """A regular X/Y grid. Cell (iy, ix) has its centre at
    (x0 + (ix + 0.5) * res, y0 + (iy + 0.5) * res)."""

    x0: float
    y0: float
    res: float
    nx: int
    ny: int

    @classmethod
    def around(cls, xmin, ymin, xmax, ymax, res):
        nx = max(1, int(np.ceil((xmax - xmin) / res)))
        ny = max(1, int(np.ceil((ymax - ymin) / res)))
        return cls(float(xmin), float(ymin), float(res), nx, ny)

    @property
    def xs(self):
        return self.x0 + (np.arange(self.nx) + 0.5) * self.res

    @property
    def ys(self):
        return self.y0 + (np.arange(self.ny) + 0.5) * self.res

    def to_index(self, x, y):
        ix = np.floor((np.asarray(x) - self.x0) / self.res).astype(np.int64)
        iy = np.floor((np.asarray(y) - self.y0) / self.res).astype(np.int64)
        return np.clip(ix, 0, self.nx - 1), np.clip(iy, 0, self.ny - 1)


_SMALL = 8  # triangles whose bounding box fits in 8x8 cells are batched


def rasterize(tris, grid, floor):
    """Return (heights, covered).

    heights: float32 (ny, nx) array of the highest surface point above each
             cell centre, or `floor` where no triangle covers the cell.
    covered: bool (ny, nx) array, True where a triangle covers the cell.
    """
    tris = np.asarray(tris, dtype=np.float64).reshape(-1, 3, 3)
    h = np.full((grid.ny, grid.nx), -np.inf, dtype=np.float64)
    if len(tris) == 0:
        return np.full((grid.ny, grid.nx), floor, np.float32), np.zeros_like(h, bool)

    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
    det = (v1[:, 1] - v2[:, 1]) * (v0[:, 0] - v2[:, 0]) + (v2[:, 0] - v1[:, 0]) * (v0[:, 1] - v2[:, 1])
    keep = np.abs(det) > 1e-12  # vertical / degenerate triangles add nothing from above
    v0, v1, v2, det = v0[keep], v1[keep], v2[keep], det[keep]

    xmin = np.minimum(np.minimum(v0[:, 0], v1[:, 0]), v2[:, 0])
    xmax = np.maximum(np.maximum(v0[:, 0], v1[:, 0]), v2[:, 0])
    ymin = np.minimum(np.minimum(v0[:, 1], v1[:, 1]), v2[:, 1])
    ymax = np.maximum(np.maximum(v0[:, 1], v1[:, 1]), v2[:, 1])
    ix0 = np.ceil((xmin - grid.x0) / grid.res - 0.5).astype(np.int64)
    ix1 = np.floor((xmax - grid.x0) / grid.res - 0.5).astype(np.int64)
    iy0 = np.ceil((ymin - grid.y0) / grid.res - 0.5).astype(np.int64)
    iy1 = np.floor((ymax - grid.y0) / grid.res - 0.5).astype(np.int64)
    ix0 = np.clip(ix0, 0, grid.nx)
    iy0 = np.clip(iy0, 0, grid.ny)
    ix1 = np.clip(ix1, -1, grid.nx - 1)
    iy1 = np.clip(iy1, -1, grid.ny - 1)
    w = ix1 - ix0 + 1
    hgt = iy1 - iy0 + 1
    hit = (w > 0) & (hgt > 0)

    def sample(idx, ix, iy, valid):
        px = grid.x0 + (ix + 0.5) * grid.res
        py = grid.y0 + (iy + 0.5) * grid.res
        a0, a1, a2, d = v0[idx], v1[idx], v2[idx], det[idx]
        if ix.ndim == 2:
            a0, a1, a2, d = a0[:, None, :], a1[:, None, :], a2[:, None, :], d[:, None]
        l1 = ((a1[..., 1] - a2[..., 1]) * (px - a2[..., 0]) + (a2[..., 0] - a1[..., 0]) * (py - a2[..., 1])) / d
        l2 = ((a2[..., 1] - a0[..., 1]) * (px - a2[..., 0]) + (a0[..., 0] - a2[..., 0]) * (py - a2[..., 1])) / d
        l3 = 1.0 - l1 - l2
        eps = -1e-9
        inside = valid & (l1 >= eps) & (l2 >= eps) & (l3 >= eps)
        z = l1 * a0[..., 2] + l2 * a1[..., 2] + l3 * a2[..., 2]
        np.maximum.at(h, (iy[inside], ix[inside]), z[inside])

    small = np.nonzero(hit & (w <= _SMALL) & (hgt <= _SMALL))[0]
    oy, ox = np.divmod(np.arange(_SMALL * _SMALL), _SMALL)
    for start in range(0, len(small), 20000):
        idx = small[start:start + 20000]
        ix = ix0[idx][:, None] + ox[None, :]
        iy = iy0[idx][:, None] + oy[None, :]
        valid = (ox[None, :] < w[idx][:, None]) & (oy[None, :] < hgt[idx][:, None])
        ix = np.minimum(ix, grid.nx - 1)
        iy = np.minimum(iy, grid.ny - 1)
        sample(idx, ix, iy, valid)

    for t in np.nonzero(hit & ~((w <= _SMALL) & (hgt <= _SMALL)))[0]:
        gy, gx = np.mgrid[iy0[t]:iy1[t] + 1, ix0[t]:ix1[t] + 1]
        gx = gx.ravel()
        gy = gy.ravel()
        sample(np.full(gx.shape, t), gx, gy, np.ones(gx.shape, bool))

    covered = np.isfinite(h)
    h[~covered] = floor
    return h.astype(np.float32), covered


def _shift_max(a, r):
    """Grey dilation by a (2r+1) square: the max of each cell's neighbourhood."""
    out = a.copy()
    for _ in range(r):
        p = np.pad(out, 1, mode="edge")
        out = np.maximum.reduce([p[1:-1, 1:-1], p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]])
    return out


def patch_holes(h, covered, max_gap_cells):
    """Fill small uncovered gaps inside the model (mesh holes, missing faces).

    Gaps up to `max_gap_cells` wide are filled with the highest nearby
    surface, which is the safe choice: the cutter stays higher, never lower.
    Returns (patched_heights, number_of_cells_patched).
    """
    if max_gap_cells <= 0 or covered.all() or not covered.any():
        return h, 0
    c = covered
    for _ in range(max_gap_cells):  # close = dilate then erode the coverage mask
        p = np.pad(c, 1, mode="constant", constant_values=False)
        c = p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    for _ in range(max_gap_cells):
        p = np.pad(c, 1, mode="constant", constant_values=True)
        c = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    holes = c & ~covered
    n = int(holes.sum())
    if n == 0:
        return h, 0
    masked = np.where(covered, h, -np.inf).astype(np.float32)
    filled = _shift_max(masked, max_gap_cells)
    out = h.copy()
    out[holes] = np.where(np.isfinite(filled[holes]), filled[holes], h[holes])
    return out, n
