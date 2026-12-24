import os
import sys
import time

import numpy as np
import pytest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "..", "scripts", "startup", "mira_studio", "cam"))
sys.path.insert(0, HERE)

import engine as cam  # noqa: E402
from meshes import box, car_panel, sphere  # noqa: E402


def brute_drop(h, res, cutter, floor):
    R = cutter.radius
    n = int(np.ceil(R / res))
    hp = np.pad(h, n, constant_values=floor)
    ny, nx = h.shape
    out = np.full((ny, nx), -np.inf)
    for iy in range(ny):
        for ix in range(nx):
            best = -np.inf
            for dy in range(-n, n + 1):
                for dx in range(-n, n + 1):
                    r = np.hypot(dx * res, dy * res)
                    if r > R + 1e-9:
                        continue
                    best = max(best, hp[iy + n + dy, ix + n + dx] - cutter.profile(r))
            out[iy, ix] = best
    return out


def test_rasterize_box():
    g = cam.Grid.around(-20, -20, 120, 70, 1.0)
    h, covered = cam.rasterize(box(0, 0, 0, 100, 50, 30), g, floor=0.0)
    ix, iy = g.to_index(50, 25)
    assert h[iy, ix] == pytest.approx(30.0)
    ix, iy = g.to_index(-10, -10)
    assert h[iy, ix] == 0.0 and not covered[iy, ix]
    assert covered.sum() == pytest.approx(100 * 50, rel=0.05)


def test_rasterize_sphere_top():
    g = cam.Grid.around(-60, -60, 60, 60, 0.5)
    h, _ = cam.rasterize(sphere(50), g, floor=-50)
    assert h.max() == pytest.approx(50.0, abs=0.3)


@pytest.mark.parametrize("kind", [cam.FLAT, cam.BALL])
def test_drop_cutter_matches_brute_force(kind):
    rng = np.random.default_rng(1)
    h = rng.uniform(0, 10, (14, 17)).astype(np.float32)
    cutter = cam.Cutter(kind, 3.0)
    fast = cam.drop_cutter(h, 0.5, cutter, floor=0.0)
    ref = brute_drop(h.astype(np.float64), 0.5, cutter, 0.0)
    assert np.allclose(fast, ref, atol=1e-4)


def test_patch_holes_fills_small_gaps():
    tris = car_panel(400, 300, 80, n=40)
    centre = tris.reshape(-1, 9)[:, [0, 1]].reshape(-1, 1, 2)
    keep = ~((np.abs(tris[:, :, 0].mean(1) - 200) < 8) & (np.abs(tris[:, :, 1].mean(1) - 150) < 8))
    g = cam.Grid.around(-10, -10, 410, 310, 1.0)
    h, covered = cam.rasterize(tris[keep], g, floor=0.0)
    ix, iy = g.to_index(200, 150)
    assert not covered[iy, ix]
    patched, n = cam.patch_holes(h, covered, 12)
    assert n > 0
    assert patched[iy, ix] > 50  # filled from the surrounding surface, not left at the floor


def _job(tris, **kw):
    ops = cam.default_operations(12.0, 6.0)
    return cam.Job(tris, ops, resolution=kw.pop("resolution", 1.0), **kw)


def test_full_job_is_safe_and_round_trips():
    tris = car_panel(600, 400, 100, n=60)
    res = _job(tris).run()
    assert len(res.toolpaths) == 2
    top = res.stock_box[5]
    floor = res.stock_box[2]
    for tp, comp in zip(res.toolpaths, res.comps):
        assert cam.check_gouge(tp, comp, res.grid) == 0.0
        pts = tp.all_points()
        assert pts[:, 2].min() >= floor - 1e-6
        assert pts[:, 2].max() <= res.safe_z + 1e-6
        # rapids never go below 2 mm above the stock top, except straight up
        for s in tp.segments:
            if s.kind == cam.RAPID:
                assert s.points[:, 2].min() >= min(res.safe_z, top + 2.0) - 1e-6
        text = res.gcode(res.toolpaths.index(tp))
        moves = cam.parse_moves(text)
        assert len(moves) > 10
        assert moves[:, 2].max() == pytest.approx(res.safe_z - res.origin[2], abs=1e-3)
        assert moves[:, 2].min() >= floor - res.origin[2] - 1e-3
        assert moves[:, 0].min() >= -1e-3 and moves[:, 1].min() >= -1e-3  # front-left zero


def test_roughing_respects_stepdown_and_allowance():
    tris = box(0, 0, 0, 200, 100, 60)
    res = _job(tris).run()
    rough, comp = res.toolpaths[0], res.comps[0]
    op = rough.operation
    zs = sorted({round(float(z), 3) for z in rough.all_points()[:, 2]})
    assert min(zs) == pytest.approx(res.stock_box[2] + op.allowance, abs=1e-3)
    # layers are no more than one stepdown apart
    levels = [z for z in zs if z < res.stock_box[5] - 1e-6]
    assert np.all(np.diff(levels) <= op.stepdown + 1e-6) or len(levels) < 2


def test_richauto_output_has_no_comments_or_tool_changes():
    res = _job(box(0, 0, 0, 100, 100, 20)).run()
    text = res.gcode(0)
    assert "(" not in text
    assert "M6" not in text and "T1" not in text
    assert text.splitlines()[0] == "G90" and "M30" in text
    assert res.file_names("mould")[0] == "mould_01_roughing_12mm_flat.nc"


def test_generic_post_has_comments():
    res = _job(box(0, 0, 0, 100, 100, 20), machine="GENERIC").run()
    assert res.gcode(0).startswith("(")


def test_machine_travel_warning():
    res = _job(box(0, 0, 0, 3000, 500, 20), resolution=4.0).run()
    assert any("rotated" in w for w in res.warnings)


def test_large_panel_performance():
    tris = car_panel(1200, 600, 150, n=120)
    t = time.time()
    res = _job(tris, resolution=1.0).run()
    elapsed = time.time() - t
    assert elapsed < 120, elapsed
    print("\n" + "\n".join(res.summary()), f"\nplanned in {elapsed:.1f} s")


def test_number_format_keeps_whole_numbers():
    from engine.post import _fmt
    assert _fmt(1000, 0) == "1000"
    assert _fmt(3000.0, 0) == "3000"
    assert _fmt(10.5, 3) == "10.5"
    assert _fmt(10.0, 3) == "10"
    assert _fmt(-0.0001, 3) == "0"


@pytest.mark.parametrize("machine", ["C2141", "GENERIC"])
def test_feeds_and_spindle_are_written_exactly(machine):
    res = _job(box(0, 0, 0, 120, 80, 30), machine=machine).run()
    for i, tp in enumerate(res.toolpaths):
        op = tp.operation
        text = res.gcode(i)
        feeds = {int(w[1:]) for line in text.splitlines() for w in line.split() if w.startswith("F")}
        assert feeds == {int(op.feed), int(op.plunge)}, feeds
        assert f"M3 S{op.spindle}" in text


def test_richauto_states_the_move_type_on_every_line():
    res = _job(box(0, 0, 0, 120, 80, 30)).run()
    for line in res.gcode(0).splitlines():
        if any(line.startswith(a) for a in "XYZ"):
            raise AssertionError(f"move without G0/G1: {line}")
