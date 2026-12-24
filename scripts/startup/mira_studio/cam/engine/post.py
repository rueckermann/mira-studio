# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-processors: turn a Toolpath into G-code text for a controller.

One file is written per tool, because simple controllers such as RichAuto
DSP handhelds have no tool-change or tool-length-offset support: the
operator changes the bit and re-zeroes Z between files.
"""
from dataclasses import dataclass

import numpy as np

from .toolpaths import CUT, PLUNGE, RAPID


@dataclass
class PostProcessor:
    key: str
    label: str
    extension: str = ".nc"
    comments: bool = True
    line_numbers: bool = False
    decimals: int = 3
    header: tuple = ("G90", "G21", "G17")
    footer: tuple = ("M05", "M30")
    spindle_dwell: float = 0.0  # seconds to wait after spindle start (G4)
    modal: bool = True          # False = write G0/G1 on every move line


POSTS = {
    "GENERIC": PostProcessor("GENERIC", "Generic G-code (GRBL, LinuxCNC, Mach3)", ".nc",
                             comments=True, spindle_dwell=3.0),
    "RICHAUTO": PostProcessor("RICHAUTO", "RichAuto DSP (A11/A18 handheld)", ".nc",
                              comments=False, header=("G90", "G21", "G17"),
                              footer=("M05", "M30"), spindle_dwell=0.0, modal=False),
}


@dataclass
class Machine:
    key: str
    label: str
    x_travel: float
    y_travel: float
    z_travel: float  # None = unknown, not checked
    post: str
    rapid_rate: float = 6000.0
    max_rpm: int = 24000


MACHINES = {
    # Z travel and maximum rpm are not checked until confirmed on the machine.
    "C2141": Machine("C2141", "CORMAK C2141 (2100 x 4000, RichAuto)", 2100.0, 4000.0, None,
                     "RICHAUTO", 6000.0, 10 ** 6),
    "GENERIC": Machine("GENERIC", "Generic router", 1300.0, 2500.0, 150.0, "GENERIC"),
}


def _fmt(v, d):
    """Shortest exact text for a number: 10.500 -> 10.5, 1000 -> 1000, -0.000 -> 0."""
    s = f"{v:.{d}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def write_gcode(toolpath, post, origin_offset, safe_z, title="Studio CAM"):
    """Return G-code text.

    origin_offset: (ox, oy, oz) subtracted from every point, so the
    machine's work zero lands where the job asked (e.g. stock top, front left).
    """
    op = toolpath.operation
    ox, oy, oz = origin_offset
    d = post.decimals
    out = []
    n = [0]

    def line(text):
        if post.line_numbers:
            n[0] += 10
            out.append(f"N{n[0]} {text}")
        else:
            out.append(text)

    if post.comments:
        line(f"({title})")
        line(f"({op.name}: {op.cutter.describe()})")
        line(f"(Feed {op.feed:g} mm/min, plunge {op.plunge:g} mm/min, spindle {op.spindle} rpm)")
        line("(Zero: see job sheet. Air-cut first with Z raised.)")
    for h in post.header:
        line(h)
    line(f"G0 Z{_fmt(safe_z - oz, d)}")
    line(f"M3 S{int(op.spindle)}")
    if post.spindle_dwell > 0:
        line(f"G4 P{_fmt(post.spindle_dwell, 1)}")

    last = [None, None, None]
    last_feed = None
    last_mode = None
    for seg in toolpath.segments:
        mode = "G0" if seg.kind == RAPID else "G1"
        feed = None if seg.kind == RAPID else (op.plunge if seg.kind == PLUNGE else op.feed)
        for p in seg.points:
            x, y, z = float(p[0] - ox), float(p[1] - oy), float(p[2] - oz)
            words = []
            for i, (axis, v) in enumerate((("X", x), ("Y", y), ("Z", z))):
                s = _fmt(v, d)
                if last[i] != s:
                    words.append(f"{axis}{s}")
                    last[i] = s
            if not words:
                continue
            prefix = mode if (mode != last_mode or not post.modal) else ""
            if feed is not None and feed != last_feed:
                words.append(f"F{_fmt(feed, 0)}")
                last_feed = feed
            if mode == "G0":
                last_feed = None if last_mode != "G0" else last_feed
            line((prefix + " " if prefix else "") + " ".join(words))
            last_mode = mode
            if mode == "G0":
                # many controllers forget the feed after a rapid; resend it
                last_feed = None
    line(f"G0 Z{_fmt(safe_z - oz, d)}")
    for f in post.footer:
        line(f)
    return "\n".join(out) + "\n"


def parse_moves(text):
    """Read back X/Y/Z positions from G-code (for tests and previews)."""
    pos = [0.0, 0.0, 0.0]
    pts = []
    for raw in text.splitlines():
        s = raw.split("(")[0].strip().upper()
        if not s:
            continue
        moved = False
        for word in s.split():
            if word[0] in "XYZ":
                pos["XYZ".index(word[0])] = float(word[1:])
                moved = True
        if moved:
            pts.append(tuple(pos))
    return np.array(pts) if pts else np.zeros((0, 3))
