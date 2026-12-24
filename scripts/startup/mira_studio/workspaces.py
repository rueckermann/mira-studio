# SPDX-License-Identifier: GPL-3.0-or-later
"""The Fusion-style workspace dropdown.

Each category maps to a Blender workspace. Workspaces that do not exist in
the open file are appended on first use, either from Blender's own bundled
templates or from workspaces.blend shipped with this extension.
"""
import os
from dataclasses import dataclass

import bpy
from bpy.props import EnumProperty

from .settings import settings

HERE = os.path.dirname(__file__)
OWN_BLEND = os.path.join(HERE, "data", "workspaces.blend")


def _system_template(name):
    base = bpy.utils.system_resource('SCRIPTS', path="startup/bl_app_templates_system")
    return os.path.join(base, name, "startup.blend") if base else ""


@dataclass
class Category:
    id: str
    label: str
    description: str
    icon: str
    workspace: str          # workspace name in the file
    source: str = ""        # "" (Blender default), "own", or a system template folder
    sidebar_tab: str = ""   # 3D view sidebar tab to open after switching

    def source_path(self):
        if self.source == "own":
            return OWN_BLEND
        if self.source:
            return _system_template(self.source)
        return ""


CATEGORIES = [
    Category("MODEL", "3D", "Modelling and scene layout", 'MESH_CUBE', "Layout", sidebar_tab="Command"),
    Category("ANIMATE", "Animation", "Character animation, rigging and keyframes", 'ARMATURE_DATA', "Animation"),
    Category("PHYSICS", "Physics", "Fluids, fire, smoke, cloth and rigid bodies", 'PHYSICS', "Physics", "own"),
    Category("RENDER", "Render", "Materials, lighting and Cycles rendering", 'SHADING_RENDERED', "Shading",
             sidebar_tab="Look"),
    Category("PHOTO", "Photo", "Paint and retouch images", 'IMAGE_DATA', "Photo", "own"),
    Category("VIDEO", "Video", "Edit video on a timeline", 'SEQUENCE', "Video Editing", "Video_Editing"),
    Category("VFX", "VFX", "Node compositing and motion tracking", 'NODE_COMPOSITING', "Compositing"),
    Category("COLOUR", "Colour", "Colour grading with scopes", 'COLOR', "Colour", "own"),
    Category("CAD", "CAD", "Precision drafting in millimetres", 'SNAP_GRID', "CAD", "own", sidebar_tab="CAD"),
    Category("CAM", "CAM", "CNC toolpaths and G-code", 'MOD_SCREW', "CAM", "own", sidebar_tab="CAM"),
]
BY_ID = {c.id: c for c in CATEGORIES}


def category_for_workspace(name):
    for c in CATEGORIES:
        if name == c.workspace or name.startswith(c.workspace + "."):
            return c
    return None


def _after_switch(cat):
    """Runs a moment after the switch, once the new workspace is on screen."""
    try:
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if cat.id == "PHOTO":
                    # the Photo layout is the 3D layout with its editors turned into image editors
                    if area.type == 'VIEW_3D':
                        area.ui_type = 'IMAGE_EDITOR'
                        area.spaces.active.ui_mode = 'PAINT'
                        area.spaces.active.show_region_ui = True
                    elif area.type == 'DOPESHEET_EDITOR':
                        area.ui_type = 'IMAGE_EDITOR'
                if cat.sidebar_tab and area.type == 'VIEW_3D':
                    area.spaces.active.show_region_ui = True
                    for region in area.regions:
                        if region.type == 'UI':
                            region.active_panel_category = cat.sidebar_tab
                area.tag_redraw()
    except Exception:  # never let a cosmetic step break the switch
        pass
    return None


class MIRA_OT_set_workspace(bpy.types.Operator):
    """Switch to another workspace"""
    bl_idname = "mira.set_workspace"
    bl_label = "Switch Workspace"
    bl_options = {'INTERNAL'}

    category: EnumProperty(items=[(c.id, c.label, c.description) for c in CATEGORIES])

    @classmethod
    def description(cls, context, properties):
        c = BY_ID.get(properties.category)
        return c.description if c else cls.__doc__

    def execute(self, context):
        cat = BY_ID[self.category]
        ws = bpy.data.workspaces.get(cat.workspace)
        if ws is None:
            path = cat.source_path()
            if not path or not os.path.exists(path):
                self.report({'ERROR'}, f"The {cat.label} workspace is missing and could not be loaded")
                return {'CANCELLED'}
            try:
                bpy.ops.workspace.append_activate(idname=cat.workspace, filepath=path)
            except RuntimeError as err:
                self.report({'ERROR'}, f"Could not load the {cat.label} workspace: {err}")
                return {'CANCELLED'}
        else:
            context.window.workspace = ws
        if cat.sidebar_tab or cat.id == "PHOTO":
            bpy.app.timers.register(lambda: _after_switch(cat), first_interval=0.15)
        return {'FINISHED'}


class MIRA_MT_workspaces(bpy.types.Menu):
    bl_idname = "MIRA_MT_workspaces"
    bl_label = "Workspace"

    def draw(self, context):
        layout = self.layout
        for i, c in enumerate(CATEGORIES):
            if c.id in ("ANIMATE", "PHOTO", "CAD"):
                layout.separator()
            layout.operator(MIRA_OT_set_workspace.bl_idname, text=c.label, icon=c.icon).category = c.id
        layout.separator()
        layout.menu("TOPBAR_MT_workspace_menu", text="Blender Workspaces", icon='WORKSPACE')


def draw_switcher(layout, context):
    ws = context.workspace
    cat = category_for_workspace(ws.name) if ws else None
    label = cat.label if cat else (ws.name if ws else "Workspace")
    icon = cat.icon if cat else 'WORKSPACE'
    row = layout.row()
    row.scale_x = 1.15
    row.menu(MIRA_MT_workspaces.bl_idname, text=label, icon=icon)


def draw_top_bar(layout, context):
    """Called by the top bar (bl_ui/space_topbar.py): the dropdown, then
    Blender's workspace tabs only if the user wants them too."""
    s = settings()
    if s.show_switcher:
        draw_switcher(layout, context)
    if not s.show_switcher or not s.hide_blender_tabs:
        if s.show_switcher:
            layout.separator(type='LINE')
        layout.template_ID_tabs(context.window, "workspace", new="workspace.add",
                                menu="TOPBAR_MT_workspace_menu")


classes = (MIRA_OT_set_workspace, MIRA_MT_workspaces)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
