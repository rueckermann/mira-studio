# SPDX-License-Identifier: GPL-3.0-or-later
"""Look development: realistic material presets, lighting rigs and a
one-click Cycles quality setup."""
import math

import bpy
from bpy.props import EnumProperty
from mathutils import Vector

# name -> Principled BSDF inputs (+ optional "pattern")
SKY_STRENGTH = 0.12
MIRA_POWER = 120.0

MATERIALS = {
    "CAR_PAINT": ("Car paint (gloss red)", {"Base Color": (0.55, 0.02, 0.02, 1), "Metallic": 0.5,
                  "Roughness": 0.35, "Coat Weight": 1.0, "Coat Roughness": 0.03}),
    "GELCOAT": ("Fibreglass gelcoat (white)", {"Base Color": (0.85, 0.85, 0.83, 1), "Roughness": 0.12,
                "Coat Weight": 0.6, "Coat Roughness": 0.05}),
    "CARBON": ("Carbon fibre", {"Base Color": (0.012, 0.012, 0.014, 1), "Roughness": 0.25,
               "Anisotropic": 0.6, "Coat Weight": 1.0, "Coat Roughness": 0.02, "pattern": "weave"}),
    "ALUMINIUM": ("Brushed aluminium", {"Base Color": (0.91, 0.92, 0.92, 1), "Metallic": 1.0,
                  "Roughness": 0.28, "Anisotropic": 0.8}),
    "CHROME": ("Chrome", {"Base Color": (0.95, 0.95, 0.95, 1), "Metallic": 1.0, "Roughness": 0.02}),
    "GLASS": ("Clear glass", {"Base Color": (1, 1, 1, 1), "Roughness": 0.0, "IOR": 1.5,
              "Transmission Weight": 1.0}),
    "RUBBER": ("Rubber / tyre", {"Base Color": (0.025, 0.025, 0.025, 1), "Roughness": 0.85}),
    "MATTE_BLACK": ("Matte black paint", {"Base Color": (0.02, 0.02, 0.02, 1), "Roughness": 0.7}),
    "FOAM": ("PU foam", {"Base Color": (0.80, 0.68, 0.40, 1), "Roughness": 0.95, "pattern": "foam"}),
    "OAK": ("Oak wood", {"Base Color": (0.45, 0.28, 0.14, 1), "Roughness": 0.5, "pattern": "wood"}),
    "CONCRETE": ("Concrete", {"Base Color": (0.5, 0.5, 0.48, 1), "Roughness": 0.85, "pattern": "concrete"}),
    "MARBLE": ("Polished marble", {"Base Color": (0.9, 0.9, 0.88, 1), "Roughness": 0.08,
               "pattern": "marble"}),
}


def _node_tree(idblock):
    if getattr(idblock, "node_tree", None) is None and hasattr(idblock, "use_nodes"):
        idblock.use_nodes = True
    return idblock.node_tree


def _set_inputs(node, values):
    for name, value in values.items():
        sock = node.inputs.get(name)
        if sock is not None:
            sock.default_value = value


def build_material(key):
    label, values = MATERIALS[key]
    mat = bpy.data.materials.new(label)
    tree = _node_tree(mat)
    nodes, links = tree.nodes, tree.links
    bsdf = next((n for n in nodes if n.type == 'BSDF_PRINCIPLED'), None) or nodes.new("ShaderNodeBsdfPrincipled")
    values = dict(values)
    pattern = values.pop("pattern", None)
    _set_inputs(bsdf, values)
    mat.diffuse_color = values.get("Base Color", (0.8, 0.8, 0.8, 1))  # solid-view colour
    if pattern:
        _add_pattern(nodes, links, bsdf, pattern, values.get("Base Color", (0.5, 0.5, 0.5, 1)))
    return mat


def _add_pattern(nodes, links, bsdf, pattern, base):
    coord = nodes.new("ShaderNodeTexCoord")
    dark = tuple(c * 0.55 for c in base[:3]) + (1,)
    if pattern == "weave":
        tex = nodes.new("ShaderNodeTexChecker")
        tex.inputs["Scale"].default_value = 150.0
        tex.inputs["Color1"].default_value = (0.006, 0.006, 0.007, 1)
        tex.inputs["Color2"].default_value = (0.03, 0.03, 0.033, 1)
        links.new(coord.outputs["Object"], tex.inputs["Vector"])
        links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        return
    if pattern == "wood":
        tex = nodes.new("ShaderNodeTexWave")
        tex.inputs["Scale"].default_value = 3.0
        tex.inputs["Distortion"].default_value = 6.0
    else:
        tex = nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = {"foam": 300.0, "concrete": 40.0, "marble": 4.0}[pattern]
        tex.inputs["Detail"].default_value = 12.0
    links.new(coord.outputs["Object"], tex.inputs["Vector"])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = dark
    ramp.color_ramp.elements[1].color = base
    links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.15 if pattern != "marble" else 0.0
    links.new(tex.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])


class MIRA_OT_apply_material(bpy.types.Operator):
    """Give the selected objects a realistic material"""
    bl_idname = "mira.apply_material"
    bl_label = "Apply Material"
    bl_options = {'REGISTER', 'UNDO'}

    preset: EnumProperty(items=[(k, v[0], "") for k, v in MATERIALS.items()])

    @classmethod
    def poll(cls, context):
        return any(o.type in {'MESH', 'CURVE', 'FONT'} for o in context.selected_objects)

    def execute(self, context):
        mat = build_material(self.preset)
        for ob in context.selected_objects:
            if ob.type not in {'MESH', 'CURVE', 'FONT'}:
                continue
            if ob.data.materials:
                ob.data.materials[0] = mat
            else:
                ob.data.materials.append(mat)
        return {'FINISHED'}


def _scene_bounds(scene):
    lo = Vector((math.inf,) * 3)
    hi = Vector((-math.inf,) * 3)
    found = False
    for ob in scene.objects:
        if ob.type != 'MESH' or ob.hide_render:
            continue
        for c in ob.bound_box:
            p = ob.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
            found = True
    if not found:
        return Vector((0, 0, 0)), 2.0
    return (lo + hi) / 2, max((hi - lo).length, 0.1)


def _rig_collection(scene):
    name = "Studio Lighting"
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
    if col.name not in scene.collection.children:
        scene.collection.children.link(col)
    for ob in list(col.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    return col


def _aim(ob, target):
    ob.rotation_euler = (target - ob.location).to_track_quat('-Z', 'Y').to_euler()


def _world(scene):
    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    tree = _node_tree(world)
    return world, tree


def build_studio_rig(scene):
    centre, size = _scene_bounds(scene)
    col = _rig_collection(scene)
    d = size * 1.6
    power = MIRA_POWER * size * size  # keeps exposure similar at any scale
    for name, offset, energy, area in (("Key", (1.0, -1.0, 1.1), 1.0, 0.6),
                                       ("Fill", (-1.2, -0.6, 0.5), 0.3, 0.8),
                                       ("Rim", (0.0, 1.3, 1.0), 0.7, 0.4)):
        light = bpy.data.lights.new(f"Studio {name}", 'AREA')
        light.energy = power * energy
        light.size = size * area
        ob = bpy.data.objects.new(f"Studio {name}", light)
        ob.location = centre + Vector(offset) * d
        _aim(ob, centre)
        col.objects.link(ob)
    world, tree = _world(scene)
    bg = next((n for n in tree.nodes if n.type == 'BACKGROUND'), None) or tree.nodes.new("ShaderNodeBackground")
    for link in list(bg.inputs["Color"].links):  # drop a sky left by the outdoor rig
        tree.links.remove(link)
    bg.inputs["Color"].default_value = (0.05, 0.05, 0.055, 1)
    bg.inputs["Strength"].default_value = 1.0
    return col


def build_outdoor_rig(scene):
    centre, size = _scene_bounds(scene)
    col = _rig_collection(scene)
    sun = bpy.data.lights.new("Sun", 'SUN')
    sun.energy = 3.0
    sun.angle = math.radians(1.0)
    ob = bpy.data.objects.new("Sun", sun)
    ob.location = centre + Vector((0, 0, size))
    ob.rotation_euler = (math.radians(50), 0, math.radians(35))
    col.objects.link(ob)
    world, tree = _world(scene)
    nodes, links = tree.nodes, tree.links
    bg = next((n for n in nodes if n.type == 'BACKGROUND'), None) or nodes.new("ShaderNodeBackground")
    sky = next((n for n in nodes if n.type == 'TEX_SKY'), None) or nodes.new("ShaderNodeTexSky")
    for kind in ("MULTIPLE_SCATTERING", "NISHITA", "HOSEK_WILKIE"):
        try:
            sky.sky_type = kind
            break
        except TypeError:
            continue
    # the Sun lamp provides the sun; the sky texture only provides the sky dome
    for attr, value in (("sun_elevation", math.radians(40)), ("sun_rotation", math.radians(215)),
                        ("sun_disc", False)):
        if hasattr(sky, attr):
            setattr(sky, attr, value)
    links.new(sky.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = SKY_STRENGTH
    return col


class MIRA_OT_lighting_rig(bpy.types.Operator):
    """Light the scene with a ready-made rig (replaces the previous rig)"""
    bl_idname = "mira.lighting_rig"
    bl_label = "Lighting Rig"
    bl_options = {'REGISTER', 'UNDO'}

    rig: EnumProperty(items=[("STUDIO", "Studio softboxes", "Three soft area lights, dark backdrop"),
                             ("OUTDOOR", "Outdoor sun and sky", "Physical sun and sky")])

    def execute(self, context):
        (build_studio_rig if self.rig == "STUDIO" else build_outdoor_rig)(context.scene)
        return {'FINISHED'}


def setup_cycles(scene, samples=256):
    scene.render.engine = 'CYCLES'
    cy = scene.cycles
    cy.samples = samples
    cy.preview_samples = 64
    cy.use_denoising = True
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.refresh_devices() if hasattr(prefs, "refresh_devices") else prefs.get_devices()
        if prefs.compute_device_type != 'NONE' and any(d.type != 'CPU' for d in prefs.devices):
            cy.device = 'GPU'
        else:
            cy.device = 'CPU'
    except Exception:
        cy.device = 'CPU'
    return cy.device


class MIRA_OT_setup_cycles(bpy.types.Operator):
    """Switch to Cycles with good quality settings and the graphics card if there is one"""
    bl_idname = "mira.setup_cycles"
    bl_label = "Realistic Render Settings"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        device = setup_cycles(context.scene)
        self.report({'INFO'}, f"Cycles is ready, rendering on the {device}")
        return {'FINISHED'}


class MIRA_PT_look(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Look"
    bl_label = "Materials and Lighting"

    def draw(self, context):
        layout = self.layout
        layout.operator_menu_enum(MIRA_OT_apply_material.bl_idname, "preset", text="Apply Material",
                                  icon='MATERIAL')
        col = layout.column(align=True)
        col.label(text="Lighting")
        col.operator(MIRA_OT_lighting_rig.bl_idname, text="Studio Softboxes", icon='LIGHT_AREA').rig = "STUDIO"
        col.operator(MIRA_OT_lighting_rig.bl_idname, text="Outdoor Sun and Sky", icon='LIGHT_SUN').rig = "OUTDOOR"
        col = layout.column(align=True)
        col.label(text="Render")
        col.operator(MIRA_OT_setup_cycles.bl_idname, icon='SHADING_RENDERED')
        col.operator("render.render", text="Render Image", icon='RENDER_STILL')


classes = (MIRA_OT_apply_material, MIRA_OT_lighting_rig, MIRA_OT_setup_cycles, MIRA_PT_look)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
