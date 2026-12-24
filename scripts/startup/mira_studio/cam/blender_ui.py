# SPDX-License-Identifier: GPL-3.0-or-later
"""CAM workspace: settings, toolpath preview objects and G-code export."""
import os
import time

import bpy
import numpy as np
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty,
                       StringProperty)
from bpy_extras.io_utils import ExportHelper

from . import engine

COLLECTION = "CAM Toolpaths"
_results = {}  # scene name -> (JobResult, settings fingerprint)


def _machine_items(self, context):
    return [(k, m.label, "") for k, m in engine.MACHINES.items()]


def _post_items(self, context):
    return [("AUTO", "Machine default", "Use the machine's own post-processor")] + [
        (k, p.label, "") for k, p in engine.POSTS.items()]


DIRECTIONS = [("X", "Along X", "Passes run left to right"),
              ("Y", "Along Y", "Passes run front to back"),
              ("XY", "Both", "A pass in each direction for a smoother finish")]


class MiraCamSettings(bpy.types.PropertyGroup):
    machine: EnumProperty(name="Machine", items=_machine_items)
    post: EnumProperty(name="G-code style", items=_post_items)
    origin: EnumProperty(name="Work zero", items=[(k, v, "") for k, v in engine.ORIGINS.items()])

    resolution: FloatProperty(name="Detail", description="Size of one height-map cell. Smaller is more "
                              "accurate but slower", default=0.5, min=0.05, max=10, unit='NONE', precision=2)
    margin: FloatProperty(name="Stock margin", description="Extra stock around the model (mm)",
                          default=15.0, min=0.0, max=500)
    top_extra: FloatProperty(name="Stock above model", description="Stock above the highest point (mm)",
                             default=2.0, min=0.0, max=200)
    use_floor: BoolProperty(name="Custom cut depth", default=False,
                            description="Stop cutting at a set height instead of the model's lowest point")
    floor: FloatProperty(name="Lowest cut (mm)", default=0.0)
    clearance: FloatProperty(name="Safe height", description="Height above the stock for rapid moves (mm)",
                             default=10.0, min=2.0, max=200)
    patch_gap: FloatProperty(name="Fill mesh holes up to", description="Holes in the mesh up to this size "
                             "are filled so the cutter does not dive into them (mm)", default=3.0, min=0, max=50)

    rough: BoolProperty(name="Roughing", default=True)
    rough_dia: FloatProperty(name="Flat end mill", default=12.0, min=0.5, max=60)
    rough_stepover: FloatProperty(name="Stepover", subtype='PERCENTAGE', default=45.0, min=5, max=95)
    rough_stepdown: FloatProperty(name="Stepdown (mm)", default=18.0, min=0.1, max=200)
    rough_allowance: FloatProperty(name="Leave for finishing (mm)", default=1.0, min=0.0, max=20)
    rough_flute: FloatProperty(name="Flute length (mm)", default=50.0, min=1, max=300)
    rough_feed: FloatProperty(name="Feed (mm/min)", default=3000.0, min=10, max=50000)
    rough_plunge: FloatProperty(name="Plunge (mm/min)", default=1000.0, min=10, max=50000)
    rough_rpm: IntProperty(name="Spindle (rpm)", default=16000, min=0, max=60000)
    rough_dir: EnumProperty(name="Direction", items=DIRECTIONS[:2])

    finish: BoolProperty(name="Finishing", default=True)
    finish_kind: EnumProperty(name="Cutter", items=[(engine.BALL, "Ball nose", ""), (engine.FLAT, "Flat", "")])
    finish_dia: FloatProperty(name="Diameter (mm)", default=6.0, min=0.5, max=60)
    finish_stepover: FloatProperty(name="Stepover", subtype='PERCENTAGE', default=15.0, min=1, max=95)
    finish_flute: FloatProperty(name="Flute length (mm)", default=50.0, min=1, max=300)
    finish_feed: FloatProperty(name="Feed (mm/min)", default=2500.0, min=10, max=50000)
    finish_plunge: FloatProperty(name="Plunge (mm/min)", default=800.0, min=10, max=50000)
    finish_rpm: IntProperty(name="Spindle (rpm)", default=18000, min=0, max=60000)
    finish_dir: EnumProperty(name="Direction", items=DIRECTIONS)

    summary: StringProperty()
    warnings: StringProperty()


def _operations(s):
    ops = []
    if s.rough:
        ops.append(engine.Operation(
            "Roughing", engine.ROUGH, engine.Cutter(engine.FLAT, s.rough_dia, s.rough_flute),
            stepover=s.rough_dia * s.rough_stepover / 100.0, stepdown=s.rough_stepdown,
            allowance=s.rough_allowance, direction=s.rough_dir, feed=s.rough_feed,
            plunge=s.rough_plunge, spindle=s.rough_rpm))
    if s.finish:
        ops.append(engine.Operation(
            "Finishing", engine.FINISH, engine.Cutter(s.finish_kind, s.finish_dia, s.finish_flute),
            stepover=s.finish_dia * s.finish_stepover / 100.0, direction=s.finish_dir,
            feed=s.finish_feed, plunge=s.finish_plunge, spindle=s.finish_rpm))
    return ops


def mm_per_unit(scene):
    return scene.unit_settings.scale_length * 1000.0


def mesh_triangles_mm(context, objects):
    """World-space triangles of the objects as they look in the viewport
    (modifiers applied), in millimetres."""
    depsgraph = context.evaluated_depsgraph_get()
    scale = mm_per_unit(context.scene)
    parts = []
    for ob in objects:
        ob_eval = ob.evaluated_get(depsgraph)
        me = ob_eval.to_mesh()
        try:
            me.calc_loop_triangles()
            n = len(me.vertices)
            if n == 0 or len(me.loop_triangles) == 0:
                continue
            co = np.empty(n * 3, np.float64)
            me.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            tri = np.empty(len(me.loop_triangles) * 3, np.int64)
            me.loop_triangles.foreach_get("vertices", tri)
            mw = np.array(ob_eval.matrix_world, dtype=np.float64)
            co = co @ mw[:3, :3].T + mw[:3, 3]
            parts.append(co[tri.reshape(-1, 3)] * scale)
        finally:
            ob_eval.to_mesh_clear()
    return np.concatenate(parts) if parts else np.zeros((0, 3, 3))


def build_job(context, objects):
    s = context.scene.mira_cam
    tris = mesh_triangles_mm(context, objects)
    return engine.Job(
        tris, _operations(s),
        engine.Stock(s.margin, s.top_extra, s.floor if s.use_floor else None),
        resolution=s.resolution, machine=s.machine, post=None if s.post == "AUTO" else s.post,
        origin=s.origin, clearance=s.clearance, patch_gap=s.patch_gap)


def _target_objects(context):
    obs = [o for o in context.selected_objects if o.type in {'MESH', 'CURVE', 'FONT', 'SURFACE', 'META'}
           and not o.name.startswith("CAM ")]
    if not obs and context.active_object and context.active_object.type == 'MESH':
        obs = [context.active_object]
    return obs


def _material(name, color):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = color
    return mat


def _curve_object(name, polylines, scale, color, collection):
    old = bpy.data.objects.get(name)
    if old is not None:
        data = old.data
        bpy.data.objects.remove(old, do_unlink=True)
        if data and data.users == 0:
            bpy.data.curves.remove(data)
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'
    for pts in polylines:
        if len(pts) < 2:
            continue
        sp = cu.splines.new('POLY')
        sp.points.add(len(pts) - 1)
        co = np.ones((len(pts), 4))
        co[:, :3] = pts / scale
        sp.points.foreach_set("co", co.ravel())
    ob = bpy.data.objects.new(name, cu)
    cu.materials.append(_material(name + " colour", color))
    ob.hide_select = True
    collection.objects.link(ob)
    return ob


def _stock_object(box, scale, collection):
    name = "CAM Stock"
    old = bpy.data.objects.get(name)
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)
    x0, y0, z0, x1, y1, z1 = (v / scale for v in box)
    me = bpy.data.meshes.new(name)
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    e = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
    me.from_pydata(v, e, [])
    ob = bpy.data.objects.new(name, me)
    ob.display_type = 'WIRE'
    ob.hide_select = True
    ob.hide_render = True
    collection.objects.link(ob)
    return ob


def _collection(scene):
    col = bpy.data.collections.get(COLLECTION)
    if col is None:
        col = bpy.data.collections.new(COLLECTION)
    if col.name not in scene.collection.children:
        scene.collection.children.link(col)
    col.hide_render = True
    return col


COLOURS = [(1.0, 0.45, 0.05, 1.0), (0.1, 0.75, 1.0, 1.0)]


def show_result(context, result):
    scene = context.scene
    scale = mm_per_unit(scene)
    col = _collection(scene)
    for name in [o.name for o in col.objects]:
        if name.startswith("CAM ") and name not in ("CAM Stock",):
            ob = bpy.data.objects.get(name)
            if ob is not None:
                bpy.data.objects.remove(ob, do_unlink=True)
    _stock_object(result.stock_box, scale, col)
    for i, tp in enumerate(result.toolpaths):
        cuts = [s.points for s in tp.segments if s.kind in (engine.CUT, engine.PLUNGE)]
        # join consecutive cut/plunge segments into continuous lines for display
        lines, current = [], None
        for s in tp.segments:
            if s.kind == engine.RAPID:
                if current is not None:
                    lines.append(np.vstack(current))
                    current = None
                continue
            current = [s.points] if current is None else current + [s.points]
        if current is not None:
            lines.append(np.vstack(current))
        _curve_object(f"CAM {i + 1} {tp.operation.name}", lines, scale, COLOURS[i % len(COLOURS)], col)
        del cuts


class MIRA_CAM_OT_generate(bpy.types.Operator):
    """Calculate toolpaths for the selected objects and show them in the viewport"""
    bl_idname = "mira_cam.generate"
    bl_label = "Generate Toolpaths"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(_target_objects(context)) and context.mode == 'OBJECT'

    def execute(self, context):
        s = context.scene.mira_cam
        objects = _target_objects(context)
        if not (s.rough or s.finish):
            self.report({'ERROR'}, "Turn on roughing, finishing or both")
            return {'CANCELLED'}
        t0 = time.time()
        wm = context.window_manager
        wm.progress_begin(0, 100)
        try:
            job = build_job(context, objects)
            result = job.run()
        except ValueError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        finally:
            wm.progress_end()
        _results[context.scene.name] = result
        show_result(context, result)
        s.summary = "\n".join(result.summary())
        s.warnings = "\n".join(result.warnings)
        msg = f"Toolpaths ready in {time.time() - t0:.1f} s"
        self.report({'WARNING'} if result.warnings else {'INFO'},
                    msg + (f", {len(result.warnings)} warning(s)" if result.warnings else ""))
        return {'FINISHED'}


class MIRA_CAM_OT_export(bpy.types.Operator, ExportHelper):
    """Save one G-code file per tool. Change the bit and re-zero Z between files"""
    bl_idname = "mira_cam.export"
    bl_label = "Export G-code"
    filename_ext = ".nc"
    filter_glob: StringProperty(default="*.nc;*.tap;*.gcode", options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return context.scene.name in _results

    def invoke(self, context, event):
        ob = context.active_object
        self.filepath = bpy.path.clean_name(ob.name if ob else "toolpath") + ".nc"
        return super().invoke(context, event)

    def execute(self, context):
        result = _results.get(context.scene.name)
        if result is None:
            self.report({'ERROR'}, "Generate toolpaths first")
            return {'CANCELLED'}
        written = export_gcode(result, self.filepath)
        self.report({'INFO'}, f"Saved {len(written)} file(s): " + ", ".join(os.path.basename(p) for p in written))
        return {'FINISHED'}


def export_gcode(result, filepath):
    folder = os.path.dirname(filepath) or "."
    base = os.path.splitext(os.path.basename(filepath))[0]
    written = []
    for i, name in enumerate(result.file_names(base)):
        path = os.path.join(folder, name)
        with open(path, "w", newline="\n") as fh:
            fh.write(result.gcode(i, title=base))
        written.append(path)
    sheet = os.path.join(folder, f"{base}_job_sheet.txt")
    with open(sheet, "w", newline="\n") as fh:
        fh.write("\n".join(result.summary()) + "\n\n")
        fh.write("Run the files in order. Before each file: fit the bit it names, zero Z on the stock "
                 "top (or the table if the job says so), and air-cut with Z raised the first time.\n")
        if result.warnings:
            fh.write("\nWarnings:\n" + "\n".join("- " + w for w in result.warnings) + "\n")
    written.append(sheet)
    return written


class MIRA_CAM_OT_clear(bpy.types.Operator):
    """Remove the toolpath preview"""
    bl_idname = "mira_cam.clear"
    bl_label = "Clear Toolpaths"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        col = bpy.data.collections.get(COLLECTION)
        if col:
            for ob in list(col.objects):
                bpy.data.objects.remove(ob, do_unlink=True)
        _results.pop(context.scene.name, None)
        context.scene.mira_cam.summary = ""
        context.scene.mira_cam.warnings = ""
        return {'FINISHED'}


class MIRA_CAM_OT_send_to_cam(bpy.types.Operator):
    """Open the selected model in the CAM workspace"""
    bl_idname = "mira_cam.send_to_cam"
    bl_label = "Send to CAM"

    def execute(self, context):
        return bpy.ops.mira.set_workspace(category="CAM")


def _multiline(context, layout, text, icon='NONE'):
    """Labels don't wrap, so wrap the text to the sidebar's width ourselves."""
    import textwrap
    width = context.region.width if context.region else 300
    chars = max(18, int(width / (6.4 * context.preferences.system.ui_scale)) - 8)
    first = True
    for paragraph in text.splitlines():
        for line in textwrap.wrap(paragraph, chars) or [""]:
            layout.label(text=line, icon=icon if first else 'BLANK1')
            first = False


class _CamPanel:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "CAM"


class MIRA_CAM_PT_main(_CamPanel, bpy.types.Panel):
    bl_label = "CNC Toolpaths"

    def draw(self, context):
        layout = self.layout
        s = context.scene.mira_cam
        obs = _target_objects(context)
        if obs:
            layout.label(text=", ".join(o.name for o in obs[:3]) + ("..." if len(obs) > 3 else ""),
                         icon='OBJECT_DATA')
        else:
            layout.label(text="Select the model to cut", icon='INFO')
        col = layout.column()
        col.use_property_split = True
        col.use_property_decorate = False
        col.prop(s, "machine", text="Machine")
        col.prop(s, "post", text="G-code")
        col.prop(s, "origin", text="Work zero")
        row = layout.row()
        row.scale_y = 1.5
        row.operator(MIRA_CAM_OT_generate.bl_idname, icon='PLAY')
        row = layout.row(align=True)
        row.operator(MIRA_CAM_OT_export.bl_idname, icon='EXPORT')
        row.operator(MIRA_CAM_OT_clear.bl_idname, text="", icon='TRASH')
        if s.summary:
            _multiline(context, layout.box(), s.summary, 'INFO')
        if s.warnings:
            _multiline(context, layout.box(), s.warnings, 'ERROR')
        layout.label(text="Always air-cut first with Z raised", icon='LOCKED')


class MIRA_CAM_PT_stock(_CamPanel, bpy.types.Panel):
    bl_label = "Stock"
    bl_parent_id = "MIRA_CAM_PT_main"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        s = context.scene.mira_cam
        col = self.layout.column()
        col.prop(s, "margin")
        col.prop(s, "top_extra")
        col.prop(s, "use_floor")
        sub = col.column()
        sub.active = s.use_floor
        sub.prop(s, "floor")
        col.prop(s, "clearance")
        col.prop(s, "resolution", text="Detail (mm)")
        col.prop(s, "patch_gap")


class MIRA_CAM_PT_rough(_CamPanel, bpy.types.Panel):
    bl_label = "Roughing"
    bl_parent_id = "MIRA_CAM_PT_main"

    def draw_header(self, context):
        self.layout.prop(context.scene.mira_cam, "rough", text="")

    def draw(self, context):
        s = context.scene.mira_cam
        col = self.layout.column()
        col.active = s.rough
        for p in ("rough_dia", "rough_stepover", "rough_stepdown", "rough_allowance", "rough_flute",
                  "rough_feed", "rough_plunge", "rough_rpm", "rough_dir"):
            col.prop(s, p)


class MIRA_CAM_PT_finish(_CamPanel, bpy.types.Panel):
    bl_label = "Finishing"
    bl_parent_id = "MIRA_CAM_PT_main"

    def draw_header(self, context):
        self.layout.prop(context.scene.mira_cam, "finish", text="")

    def draw(self, context):
        s = context.scene.mira_cam
        col = self.layout.column()
        col.active = s.finish
        for p in ("finish_kind", "finish_dia", "finish_stepover", "finish_flute", "finish_feed",
                  "finish_plunge", "finish_rpm", "finish_dir"):
            col.prop(s, p)


class MIRA_CAD_PT_main(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "CAD"
    bl_label = "Precision"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        ts = scene.tool_settings
        layout.operator("mira.millimetres", icon='DRIVER_DISTANCE')
        col = layout.column(align=True)
        col.prop(ts, "use_snap", text="Snapping")
        col.prop(ts, "snap_elements", text="")
        layout.operator("wm.tool_set_by_id", text="Measure", icon='DRIVER_DISTANCE').name = "builtin.measure"
        ob = context.active_object
        if ob is not None:
            mm = mm_per_unit(scene)
            box = layout.box()
            box.label(text=ob.name, icon='OBJECT_DATA')
            d = ob.dimensions
            box.label(text=f"Size: {d.x * mm:.2f} x {d.y * mm:.2f} x {d.z * mm:.2f} mm")
            box.prop(ob, "location")
            box.prop(ob, "rotation_euler", text="Rotation")
        layout.label(text="Sketch constraints and STEP files are next", icon='INFO')


classes = (MiraCamSettings, MIRA_CAM_OT_generate, MIRA_CAM_OT_export, MIRA_CAM_OT_clear,
           MIRA_CAM_OT_send_to_cam, MIRA_CAM_PT_main, MIRA_CAM_PT_stock, MIRA_CAM_PT_rough,
           MIRA_CAM_PT_finish, MIRA_CAD_PT_main)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.mira_cam = PointerProperty(type=MiraCamSettings)


def unregister():
    del bpy.types.Scene.mira_cam
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    _results.clear()
