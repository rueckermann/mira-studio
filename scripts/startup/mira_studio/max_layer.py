# SPDX-License-Identifier: GPL-3.0-or-later
"""3ds Max-style working layer: shortcuts, quad menu and command panel."""
import bpy
from bpy.props import EnumProperty

from .settings import settings

# --------------------------------------------------------------------------
# Command panel: Create / Modify / Hierarchy / Utilities
# --------------------------------------------------------------------------

PRIMITIVES = [
    # id, Max name, icon, operator, kwargs
    ("BOX", "Box", 'MESH_CUBE', "mesh.primitive_cube_add", {}),
    ("SPHERE", "Sphere", 'MESH_UVSPHERE', "mesh.primitive_uv_sphere_add", {}),
    ("GEOSPHERE", "GeoSphere", 'MESH_ICOSPHERE', "mesh.primitive_ico_sphere_add", {"subdivisions": 3}),
    ("CYLINDER", "Cylinder", 'MESH_CYLINDER', "mesh.primitive_cylinder_add", {}),
    ("CONE", "Cone", 'MESH_CONE', "mesh.primitive_cone_add", {}),
    ("TORUS", "Torus", 'MESH_TORUS', "mesh.primitive_torus_add", {}),
    ("PLANE", "Plane", 'MESH_PLANE', "mesh.primitive_plane_add", {}),
    ("TEAPOT", "Monkey", 'MESH_MONKEY', "mesh.primitive_monkey_add", {}),
    ("LINE", "Line", 'CURVE_BEZCURVE', "curve.primitive_bezier_curve_add", {}),
    ("CIRCLE", "Circle", 'MESH_CIRCLE', "curve.primitive_bezier_circle_add", {}),
    ("TEXT", "Text", 'OUTLINER_OB_FONT', "object.text_add", {}),
    ("POINT", "Omni light", 'LIGHT_POINT', "object.light_add", {"type": 'POINT'}),
    ("SPOT", "Spot light", 'LIGHT_SPOT', "object.light_add", {"type": 'SPOT'}),
    ("AREA", "Area light", 'LIGHT_AREA', "object.light_add", {"type": 'AREA'}),
    ("SUN", "Sun", 'LIGHT_SUN', "object.light_add", {"type": 'SUN'}),
    ("CAMERA", "Camera", 'CAMERA_DATA', "object.camera_add", {}),
]
PRIM_BY_ID = {p[0]: p for p in PRIMITIVES}

# Max modifier name -> (Blender type, settings, icon)
MODIFIERS = [
    ("TURBOSMOOTH", "TurboSmooth", 'SUBSURF', {"levels": 2, "render_levels": 2}, 'MOD_SUBSURF'),
    ("SHELL", "Shell", 'SOLIDIFY', {"thickness": 0.01}, 'MOD_SOLIDIFY'),
    ("SYMMETRY", "Symmetry", 'MIRROR', {}, 'MOD_MIRROR'),
    ("CHAMFER", "Chamfer", 'BEVEL', {"width": 0.005, "segments": 3}, 'MOD_BEVEL'),
    ("BEND", "Bend", 'SIMPLE_DEFORM', {"deform_method": 'BEND'}, 'MOD_SIMPLEDEFORM'),
    ("TWIST", "Twist", 'SIMPLE_DEFORM', {"deform_method": 'TWIST'}, 'MOD_SIMPLEDEFORM'),
    ("TAPER", "Taper", 'SIMPLE_DEFORM', {"deform_method": 'TAPER'}, 'MOD_SIMPLEDEFORM'),
    ("ARRAY", "Array", 'ARRAY', {}, 'MOD_ARRAY'),
    ("BOOLEAN", "Boolean", 'BOOLEAN', {}, 'MOD_BOOLEAN'),
    ("NOISE", "Noise", 'DISPLACE', {"strength": 0.05}, 'MOD_DISPLACE'),
    ("RELAX", "Relax", 'SMOOTH', {"factor": 0.5, "iterations": 5}, 'MOD_SMOOTH'),
    ("PROOPTIMIZER", "ProOptimizer", 'DECIMATE', {"ratio": 0.5}, 'MOD_DECIM'),
    ("WELD", "Vertex Weld", 'WELD', {}, 'AUTOMERGE_OFF'),
    ("FFD", "FFD 4x4x4", 'LATTICE', {}, 'MOD_LATTICE'),
]
MOD_BY_ID = {m[0]: m for m in MODIFIERS}

# key settings shown for each modifier in the stack
KEY_PROPS = {
    'SUBSURF': ("levels", "render_levels"),
    'SOLIDIFY': ("thickness", "offset"),
    'MIRROR': ("use_axis", "use_bisect_axis"),
    'BEVEL': ("width", "segments"),
    'SIMPLE_DEFORM': ("deform_method", "angle", "factor", "deform_axis"),
    'ARRAY': ("count", "relative_offset_displace"),
    'BOOLEAN': ("operation", "object"),
    'DISPLACE': ("strength", "mid_level"),
    'SMOOTH': ("factor", "iterations"),
    'DECIMATE': ("ratio",),
    'WELD': ("merge_threshold",),
    'LATTICE': ("object", "strength"),
}


class MIRA_OT_create(bpy.types.Operator):
    """Create an object at the 3D cursor"""
    bl_idname = "mira.create"
    bl_label = "Create"
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(items=[(p[0], p[1], "") for p in PRIMITIVES])

    def execute(self, context):
        _, label, _, op_path, kwargs = PRIM_BY_ID[self.kind]
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        mod, name = op_path.split(".")
        getattr(getattr(bpy.ops, mod), name)(**kwargs)
        if context.active_object:
            context.active_object.name = label.replace(" light", "")
        return {'FINISHED'}


class MIRA_OT_add_modifier(bpy.types.Operator):
    """Add a modifier to the top of the stack"""
    bl_idname = "mira.add_modifier"
    bl_label = "Add Modifier"
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(items=[(m[0], m[1], "") for m in MODIFIERS])

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.type in {'MESH', 'CURVE', 'FONT'}

    def execute(self, context):
        _, label, mtype, settings, _ = MOD_BY_ID[self.kind]
        ob = context.active_object
        md = ob.modifiers.new(label, mtype)
        if md is None:
            self.report({'WARNING'}, f"{label} can't be used on this kind of object")
            return {'CANCELLED'}
        for k, v in settings.items():
            if hasattr(md, k):
                setattr(md, k, v)
        if mtype == 'DISPLACE':
            tex = bpy.data.textures.new(f"{ob.name} noise", 'CLOUDS')
            md.texture = tex
        if mtype == 'LATTICE':
            md.object = _fit_lattice(context, ob)
        return {'FINISHED'}


def _fit_lattice(context, ob):
    """A 4x4x4 lattice around the object, like Max's FFD 4x4x4."""
    from mathutils import Vector
    lat = bpy.data.lattices.new(f"{ob.name} FFD")
    lat.points_u = lat.points_v = lat.points_w = 4
    lob = bpy.data.objects.new(f"{ob.name} FFD", lat)
    context.collection.objects.link(lob)
    corners = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    lo = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
    hi = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
    lob.location = (lo + hi) / 2
    lob.scale = [max(d, 1e-4) for d in (hi - lo)]
    return lob


class MIRA_OT_modifier_action(bpy.types.Operator):
    """Move or delete a modifier"""
    bl_idname = "mira.modifier_action"
    bl_label = "Modifier"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    name: bpy.props.StringProperty()
    action: EnumProperty(items=[("UP", "Up", ""), ("DOWN", "Down", ""), ("DELETE", "Delete", ""),
                                ("APPLY", "Collapse", "")])

    def execute(self, context):
        ob = context.active_object
        md = ob.modifiers.get(self.name) if ob else None
        if md is None:
            return {'CANCELLED'}
        mods = ob.modifiers
        i = list(mods).index(md)
        # the panel shows the stack upside down (top = applied last), like Max
        with context.temp_override(object=ob, active_object=ob):
            if self.action == "UP" and i < len(mods) - 1:
                bpy.ops.object.modifier_move_to_index(modifier=md.name, index=i + 1)
            elif self.action == "DOWN" and i > 0:
                bpy.ops.object.modifier_move_to_index(modifier=md.name, index=i - 1)
            elif self.action == "DELETE":
                mods.remove(md)
            elif self.action == "APPLY":
                bpy.ops.object.modifier_apply(modifier=md.name)
        return {'FINISHED'}


class MIRA_OT_reset_xform(bpy.types.Operator):
    """Reset XForm: bake rotation and scale into the mesh"""
    bl_idname = "mira.reset_xform"
    bl_label = "Reset XForm"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.selected_objects and context.mode == 'OBJECT'

    def execute(self, context):
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        return {'FINISHED'}


class MIRA_OT_collapse_stack(bpy.types.Operator):
    """Collapse the modifier stack into an editable mesh"""
    bl_idname = "mira.collapse_stack"
    bl_label = "Collapse Stack"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.active_object is not None and context.mode == 'OBJECT'

    def execute(self, context):
        bpy.ops.object.convert(target='MESH')
        return {'FINISHED'}


class MIRA_OT_toggle_edged_faces(bpy.types.Operator):
    """Show or hide wireframe edges over shaded objects (F4 in 3ds Max)"""
    bl_idname = "mira.toggle_edged_faces"
    bl_label = "Edged Faces"

    @classmethod
    def poll(cls, context):
        return context.space_data and context.space_data.type == 'VIEW_3D'

    def execute(self, context):
        ov = context.space_data.overlay
        ov.show_wireframes = not ov.show_wireframes
        return {'FINISHED'}


class MIRA_OT_millimetres(bpy.types.Operator):
    """Show lengths in millimetres (the model keeps its real size)"""
    bl_idname = "mira.millimetres"
    bl_label = "Use Millimetres"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        set_millimetres(context.scene)
        return {'FINISHED'}


def set_millimetres(scene):
    us = scene.unit_settings
    us.system = 'METRIC'
    us.length_unit = 'MILLIMETERS'


class MIRA_PT_command(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Command"
    bl_label = "Command Panel"

    def draw(self, context):
        layout = self.layout
        wm = context.window_manager
        layout.row().prop(wm, "mira_command_tab", expand=True, icon_only=True)
        tab = wm.mira_command_tab
        if tab == 'CREATE':
            self.draw_create(layout)
        elif tab == 'MODIFY':
            self.draw_modify(context, layout)
        elif tab == 'HIERARCHY':
            self.draw_hierarchy(context, layout)
        else:
            self.draw_utilities(context, layout)

    def draw_create(self, layout):
        groups = (("Geometry", PRIMITIVES[:8]), ("Shapes", PRIMITIVES[8:11]),
                  ("Lights", PRIMITIVES[11:15]), ("Cameras", PRIMITIVES[15:]))
        for title, items in groups:
            box = layout.box()
            box.label(text=title)
            grid = box.grid_flow(columns=2, even_columns=True, align=True)
            for pid, label, icon, _, _ in items:
                grid.operator(MIRA_OT_create.bl_idname, text=label, icon=icon).kind = pid

    def draw_modify(self, context, layout):
        ob = context.active_object
        if ob is None:
            layout.label(text="Select an object to modify")
            return
        layout.prop(ob, "name", text="")
        layout.operator_menu_enum(MIRA_OT_add_modifier.bl_idname, "kind", text="Modifier List",
                                  icon='MODIFIER')
        if ob.type == 'MESH':
            row = layout.row()
            row.operator("object.mode_set", text="Edit Poly", icon='EDITMODE_HLT').mode = 'EDIT'
        box = layout.box()
        if not ob.modifiers:
            box.label(text="Stack is empty", icon='INFO')
        for md in reversed(ob.modifiers):  # top of the stack first, like Max
            col = box.column(align=True)
            row = col.row(align=True)
            row.prop(md, "show_expanded", text="", emboss=False)
            row.prop(md, "show_viewport", text="", emboss=False)
            row.label(text=md.name)
            for action, icon in (("UP", 'TRIA_UP'), ("DOWN", 'TRIA_DOWN'), ("DELETE", 'X')):
                op = row.operator(MIRA_OT_modifier_action.bl_idname, text="", icon=icon, emboss=False)
                op.name = md.name
                op.action = action
            if md.show_expanded:
                inner = col.box().column()
                for prop in KEY_PROPS.get(md.type, ()):
                    if hasattr(md, prop):
                        inner.prop(md, prop)
                op = inner.operator(MIRA_OT_modifier_action.bl_idname, text="Collapse To", icon='CHECKMARK')
                op.name = md.name
                op.action = "APPLY"
        layout.operator(MIRA_OT_collapse_stack.bl_idname, icon='MESH_DATA')

    def draw_hierarchy(self, context, layout):
        ts = context.scene.tool_settings
        box = layout.box()
        box.label(text="Pivot")
        box.prop(ts, "use_transform_data_origin", text="Affect Pivot Only", toggle=True)
        col = box.column(align=True)
        col.operator("object.origin_set", text="Center to Object").type = 'ORIGIN_GEOMETRY'
        col.operator("object.origin_set", text="Pivot to Cursor").type = 'ORIGIN_CURSOR'
        col.operator(MIRA_OT_reset_xform.bl_idname, text="Reset Transform")
        box = layout.box()
        box.label(text="Link")
        col = box.column(align=True)
        col.operator("object.parent_set", text="Link to Active").type = 'OBJECT'
        col.operator("object.parent_clear", text="Unlink").type = 'CLEAR_KEEP_TRANSFORM'

    def draw_utilities(self, context, layout):
        ob = context.active_object
        if ob is not None:
            box = layout.box()
            box.label(text="Measure")
            mm = context.scene.unit_settings.scale_length * 1000.0
            d = ob.dimensions
            box.label(text=f"{d.x * mm:.1f} x {d.y * mm:.1f} x {d.z * mm:.1f} mm")
            box.operator("wm.tool_set_by_id", text="Tape Measure", icon='DRIVER_DISTANCE').name = "builtin.measure"
        col = layout.column(align=True)
        col.operator(MIRA_OT_reset_xform.bl_idname)
        col.operator(MIRA_OT_collapse_stack.bl_idname)
        col.operator(MIRA_OT_millimetres.bl_idname)
        col.separator()
        col.operator("mira_cam.send_to_cam", icon='MOD_SCREW')


# --------------------------------------------------------------------------
# Quad menu (right-click in Object Mode)
# --------------------------------------------------------------------------

class MIRA_MT_quad_menu(bpy.types.Menu):
    bl_idname = "MIRA_MT_quad_menu"
    bl_label = "Quad Menu"

    def draw(self, context):
        pie = self.layout.menu_pie()
        # order: left, right, bottom, top, top-left, top-right, bottom-left, bottom-right
        pie.operator("wm.tool_set_by_id", text="Move", icon='CON_TRANSLIKE').name = "builtin.move"
        pie.operator("wm.tool_set_by_id", text="Rotate", icon='DRIVER_ROTATIONAL_DIFFERENCE').name = "builtin.rotate"
        pie.operator("wm.tool_set_by_id", text="Scale", icon='FULLSCREEN_ENTER').name = "builtin.scale"
        pie.operator("object.mode_set", text="Convert to Editable Poly", icon='EDITMODE_HLT').mode = 'EDIT'
        pie.operator("object.duplicate_move", text="Clone", icon='DUPLICATE')
        pie.operator("view3d.localview", text="Isolate Selection", icon='HIDE_OFF')
        pie.operator("object.hide_view_set", text="Hide Selection", icon='HIDE_ON').unselected = False
        pie.operator("wm.call_menu", text="More...", icon='COLLAPSEMENU').name = "VIEW3D_MT_object_context_menu"


# --------------------------------------------------------------------------
# Shortcuts
# --------------------------------------------------------------------------

_keymaps = []  # (keymap, item, group) group is "keys" or "quad"

TOOL_KEYS = (("W", "builtin.move"), ("E", "builtin.rotate"), ("R", "builtin.scale"),
             ("Q", "builtin.select_box"))


def _add(km, idname, key, group, **kw):
    mods = {k: kw.pop(k) for k in ("ctrl", "alt", "shift") if k in kw}
    props = kw.pop("props", {})
    kmi = km.keymap_items.new(idname, key, 'PRESS', **mods)
    for k, v in props.items():
        setattr(kmi.properties, k, v)
    _keymaps.append((km, kmi, group))


def register_keymaps():
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc is None:  # background mode
        return
    for mode in ("Object Mode", "Mesh"):
        km = kc.keymaps.new(name=mode, space_type='EMPTY')
        for key, tool in TOOL_KEYS:
            _add(km, "wm.tool_set_by_id", key, "keys", props={"name": tool})
    km = kc.keymaps.new(name="Object Mode", space_type='EMPTY')
    _add(km, "wm.call_menu_pie", 'RIGHTMOUSE', "quad", props={"name": MIRA_MT_quad_menu.bl_idname})
    km = kc.keymaps.new(name="3D View", space_type='VIEW_3D')
    _add(km, "view3d.toggle_shading", 'F3', "keys", props={"type": 'WIREFRAME'})
    _add(km, MIRA_OT_toggle_edged_faces.bl_idname, 'F4', "keys")
    _add(km, "view3d.view_selected", 'Z', "keys")
    _add(km, "screen.screen_full_area", 'W', "keys", alt=True)
    _add(km, "view3d.toggle_xray", 'X', "keys", alt=True)
    sync_keymaps(settings())


def sync_keymaps(prefs):
    for _, kmi, group in _keymaps:
        if prefs is None:
            kmi.active = True
        elif group == "keys":
            kmi.active = prefs.max_keys
        else:
            kmi.active = prefs.quad_menu


def unregister_keymaps():
    for km, kmi, _ in _keymaps:
        try:
            km.keymap_items.remove(kmi)
        except (ReferenceError, RuntimeError):
            pass
    _keymaps.clear()


classes = (MIRA_OT_create, MIRA_OT_add_modifier, MIRA_OT_modifier_action, MIRA_OT_reset_xform,
           MIRA_OT_collapse_stack, MIRA_OT_toggle_edged_faces, MIRA_OT_millimetres,
           MIRA_PT_command, MIRA_MT_quad_menu)


def register():
    bpy.types.WindowManager.mira_command_tab = EnumProperty(
        name="Command Panel",
        items=[("CREATE", "Create", "Create objects", 'ADD', 0),
               ("MODIFY", "Modify", "Modifier stack", 'MODIFIER', 1),
               ("HIERARCHY", "Hierarchy", "Pivot and links", 'OUTLINER', 2),
               ("UTILITIES", "Utilities", "Measure, reset, units", 'TOOL_SETTINGS', 3)],
        default="CREATE")
    for cls in classes:
        bpy.utils.register_class(cls)
    register_keymaps()


def unregister():
    unregister_keymaps()
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    del bpy.types.WindowManager.mira_command_tab
