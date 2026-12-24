# SPDX-License-Identifier: GPL-3.0-or-later
"""Cutters, and the "drop the cutter onto the surface" calculation.

For every grid cell we find the lowest height the tool tip can sit at
without any part of the cutter going below the model surface. That is a
grey-scale dilation of the height map by the cutter's shape.
"""
from dataclasses import dataclass

import numpy as np

FLAT = "FLAT"
BALL = "BALL"


@dataclass
class Cutter:
    kind: str = FLAT        # FLAT or BALL end mill
    diameter: float = 6.0   # mm
    flute_length: float = 25.0  # mm, used for depth warnings

    @property
    def radius(self):
        return self.diameter / 2.0

    def profile(self, r):
        """Height of the cutter surface above its tip at distance r from the axis."""
        r = np.asarray(r, dtype=np.float64)
        if self.kind == BALL:
            R = self.radius
            return R - np.sqrt(np.clip(R * R - r * r, 0.0, None))
        return np.zeros_like(r)

    def describe(self):
        kind = "ball nose" if self.kind == BALL else "flat end mill"
        return f"{self.diameter:g} mm {kind}"


def _pad(h, n, value):
    return np.pad(h, n, mode="constant", constant_values=value)


def _window_max(wide, width, nx):
    """Max over windows of `width` cells along axis 1.

    `wide` has nx + width - 1 columns; output column i is the max of
    wide[:, i:i + width]. Uses a sparse table: two overlapping power-of-two
    windows cover any width.
    """
    if width <= 1:
        return wide[:, :nx]
    span = 1
    m = wide
    while span * 2 <= width:
        m = np.maximum(m[:, :-span], m[:, span:])
        span *= 2
    return np.maximum(m[:, :nx], m[:, width - span:width - span + nx])


def drop_cutter(h, res, cutter, floor, extra_radius=0.0):
    """Return the tool-tip height map for `cutter` over height map `h`.

    extra_radius widens the cutter (used to leave a roughing allowance).
    Cells outside the map are treated as `floor`.
    """
    R = cutter.radius + extra_radius
    n = int(np.ceil(R / res))
    hp = _pad(h.astype(np.float32), n, np.float32(floor))
    ny, nx = h.shape
    out = np.full((ny, nx), -np.inf, dtype=np.float32)
    if cutter.kind == FLAT:
        # a flat cutter is a disc: for each row offset, a 1-D running max
        # over the chord of the disc at that offset, then a max over rows
        for dy in range(-n, n + 1):
            yy = dy * res
            if abs(yy) > R + 1e-9:
                continue
            half = int(np.floor(np.sqrt(max(R * R - yy * yy, 0.0)) / res + 1e-9))
            rows = hp[n + dy:n + dy + ny, n - half:n + half + nx]
            np.maximum(out, _window_max(rows, 2 * half + 1, nx), out=out)
        return out
    # ball: every offset has its own drop, so take them one by one
    prof_cutter = Cutter(cutter.kind, 2 * R)
    for dy in range(-n, n + 1):
        for dx in range(-n, n + 1):
            r = np.hypot(dx * res, dy * res)
            if r > R + 1e-9:
                continue
            drop = np.float32(prof_cutter.profile(r))
            np.maximum(out, hp[n + dy:n + dy + ny, n + dx:n + dx + nx] - drop, out=out)
    return out
