"""Runs the extension inside Blender (the bpy module) in background mode."""
import ast
import os
import sys
import tempfile

import numpy as np
import pytest

bpy = pytest.importorskip("bpy")

HERE = os.path.dirname(__file__)
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
EXT = os.path.join(ROOT, "scripts", "startup")
PKG = os.path.join(EXT, "mira_studio")
sys.path.insert(0, HERE)
sys.path.insert(0, EXT)

from meshes import car_panel  # noqa: E402

OUT = os.path.join(ROOT, "mira", "docs", "images")


@pytest.fixture(scope="module")
def suite():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import mira_studio
    mira_studio.register()
    yield mira_studio
    mira_studio.unregister()


def test_every_icon_exists(suite):
    """A wrong icon name breaks a panel at draw time, so check them all here."""
    from mira_studio import max_layer, workspaces
    valid = set(bpy.types.UILayout.bl_rna.functions['prop'].parameters['icon'].enum_items.keys())
    used = {c.icon for c in workspaces.CATEGORIES} | {p[2] for p in max_layer.PRIMITIVES} | \
        {m[4] for m in max_layer.MODIFIERS}
    for folder, _, files in os.walk(PKG):
        for f in files:
            if f.endswith(".py"):
                for node in ast.walk(ast.parse(open(os.path.join(folder, f)).read())):
                    if isinstance(node, ast.keyword) and node.arg == "icon" and isinstance(node.value, ast.Constant):
                        used.add(node.value.value)
                    if isinstance(node, ast.Tuple) and len(node.elts) == 5 and isinstance(node.elts[3], ast.Constant) \
                            and isinstance(node.elts[3].value, str) and node.elts[3].value.isupper():
                        used.add(node.elts[3].value)  # icons in EnumProperty item tuples
    bad = sorted(i for i in used if i not in valid)
    assert not bad, bad


def test_workspace_sources_exist(suite):
    from mira_studio import workspaces
    with bpy.data.libraries.load(workspaces.OWN_BLEND) as (src, _):
        own = set(src.workspaces)
    for c in workspaces.CATEGORIES:
        if c.source == "own":
            assert c.workspace in own, c.workspace
        elif c.source:
            path = c.source_path()
            assert os.path.exists(path), path
            with bpy.data.libraries.load(path) as (src, _):
                assert c.workspace in src.workspaces
        else:
            assert c.workspace in [w.name for w in bpy.data.workspaces] or \
                c.workspace in ("Layout", "Animation", "Shading", "Compositing")


def test_panels_reference_real_settings(suite):
    from mira_studio.cam import blender_ui
    names = set(blender_ui.MiraCamSettings.__annotations__)
    src = open(os.path.join(PKG, "cam", "blender_ui.py")).read()
    for prop in ("rough_dia", "finish_dir", "use_floor", "patch_gap", "resolution", "machine", "post", "origin"):
        assert prop in names and prop in src


def _make_object(name, tris_mm, scene):
    scale = scene.unit_settings.scale_length * 1000.0
    v = tris_mm.reshape(-1, 3) / scale
    faces = np.arange(len(v)).reshape(-1, 3).tolist()
    me = bpy.data.meshes.new(name)
    me.from_pydata(v.tolist(), [], faces)
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)  # one connected surface
    bm.to_mesh(me)
    bm.free()
    me.validate()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def test_cam_generate_and_export(suite):
    from mira_studio.cam import blender_ui
    scene = bpy.context.scene
    ob = _make_object("Bonnet buck", car_panel(800, 500, 120, n=70), scene)
    ob.modifiers.new("Smooth", 'SUBSURF').levels = 1  # CAM must see the model as displayed
    for o in scene.objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    s = scene.mira_cam
    s.resolution = 1.0
    s.rough_flute = s.finish_flute = 130.0  # long foam-cutting bits
    assert bpy.ops.mira_cam.generate() == {'FINISHED'}
    assert s.warnings == "", s.warnings  # a clean, connected mesh needs no hole filling
    col = bpy.data.collections[blender_ui.COLLECTION]
    names = sorted(o.name for o in col.objects)
    assert "CAM Stock" in names and "CAM 1 Roughing" in names and "CAM 2 Finishing" in names
    assert "Total machining time" in s.summary
    result = blender_ui._results[scene.name]
    with tempfile.TemporaryDirectory() as tmp:
        written = blender_ui.export_gcode(result, os.path.join(tmp, "bonnet_buck.nc"))
        base = [os.path.basename(p) for p in written]
        assert base == ["bonnet_buck_01_roughing_12mm_flat.nc", "bonnet_buck_02_finishing_6mm_ball.nc",
                        "bonnet_buck_job_sheet.txt"]
        text = open(written[0]).read()
        assert text.startswith("G90") and "M30" in text and "(" not in text
        os.makedirs(os.path.join(ROOT, "mira", "docs", "sample_gcode"), exist_ok=True)
        for p in written:
            data = open(p).read()
            if p.endswith(".nc"):
                lines = data.splitlines()
                data = "\n".join(lines[:60]) + f"\n... ({len(lines)} lines in the full file)\n"
            open(os.path.join(ROOT, "mira", "docs", "sample_gcode", os.path.basename(p)), "w").write(data)


def test_max_layer_operators(suite):
    from mira_studio import max_layer
    for pid, *_ in max_layer.PRIMITIVES:
        assert bpy.ops.mira.create(kind=pid) == {'FINISHED'}, pid
    bpy.ops.mira.create(kind="BOX")
    box = bpy.context.active_object
    for mid, *_ in max_layer.MODIFIERS:
        assert bpy.ops.mira.add_modifier(kind=mid) == {'FINISHED'}, mid
    assert len(box.modifiers) == len(max_layer.MODIFIERS)
    first = box.modifiers[0].name
    bpy.ops.mira.modifier_action(name=first, action="UP")
    assert box.modifiers[1].name == first
    bpy.ops.mira.modifier_action(name=first, action="DELETE")
    assert first not in box.modifiers
    assert bpy.ops.mira.reset_xform() == {'FINISHED'}
    for md in box.modifiers:
        for prop in max_layer.KEY_PROPS.get(md.type, ()):
            if prop in ("angle", "factor") and md.type == 'SIMPLE_DEFORM':
                continue
            assert hasattr(md, prop), (md.type, prop)


def test_materials_lighting_and_cycles_render(suite):
    from mira_studio import render_presets
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=6)
    floor = bpy.context.active_object
    bpy.ops.mesh.primitive_monkey_add(location=(0, 0, 1))
    monkey = bpy.context.active_object
    monkey.modifiers.new("Smooth", 'SUBSURF').levels = 2
    bpy.ops.object.shade_smooth()
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(1.6, 0.3, 0.5))
    sphere = bpy.context.active_object
    bpy.ops.object.shade_smooth()
    bpy.ops.mesh.primitive_cube_add(size=0.8, location=(-1.6, 0.2, 0.4))
    cube = bpy.context.active_object
    for ob, preset in ((monkey, "CAR_PAINT"), (sphere, "CHROME"), (cube, "CARBON"), (floor, "CONCRETE")):
        for o in scene.objects:
            o.select_set(o == ob)
        bpy.context.view_layer.objects.active = ob
        assert bpy.ops.mira.apply_material(preset=preset) == {'FINISHED'}
    for key in render_presets.MATERIALS:
        render_presets.build_material(key)  # every preset builds without error
    assert bpy.ops.mira.lighting_rig(rig="OUTDOOR") == {'FINISHED'}
    assert bpy.ops.mira.lighting_rig(rig="STUDIO") == {'FINISHED'}
    assert len(bpy.data.collections["Studio Lighting"].objects) == 3
    device = render_presets.setup_cycles(scene, samples=48)
    assert scene.render.engine == 'CYCLES' and device in ('CPU', 'GPU')
    cam_data = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (0.0, -7.2, 3.0)
    cam.rotation_euler = (np.radians(74), 0, 0)
    scene.camera = cam
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = 960, 540, 100
    os.makedirs(OUT, exist_ok=True)
    r.filepath = os.path.join(OUT, "cycles_presets.png")
    bpy.ops.render.render(write_still=True)
    assert os.path.getsize(r.filepath) > 10000
