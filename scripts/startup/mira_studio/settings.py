# SPDX-FileCopyrightText: 2026 Mira Studio contributors
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Mira Studio settings, saved to <config>/mira/settings.json.

They live outside the .blend file and Blender's own preferences, so they
apply to every file and survive "Load Factory Settings".
"""
import json
import os

import bpy
from bpy.props import BoolProperty

DEFAULTS = {
    "show_switcher": True,
    "hide_blender_tabs": True,
    "max_keys": True,
    "quad_menu": True,
    "millimetres": True,
}
_values = dict(DEFAULTS)


def _path():
    folder = bpy.utils.user_resource('CONFIG', path="mira", create=True)
    return os.path.join(folder, "settings.json")


def load():
    try:
        with open(_path(), encoding="utf-8") as fh:
            stored = json.load(fh)
        for key in DEFAULTS:
            if isinstance(stored.get(key), bool):
                _values[key] = stored[key]
    except (OSError, ValueError):
        pass


def save():
    try:
        with open(_path(), "w", encoding="utf-8") as fh:
            json.dump(_values, fh, indent=2)
    except OSError:
        pass


class _Settings:
    """Read-only view used by the rest of Mira Studio: settings().max_keys."""

    def __getattr__(self, key):
        if key in _values:
            return _values[key]
        raise AttributeError(key)


_view = _Settings()


def settings():
    return _view


def _prop(key, name, description):
    def get(_self):
        return _values[key]

    def set(_self, value):
        _values[key] = bool(value)
        save()
        if key in ("max_keys", "quad_menu"):
            from . import max_layer
            max_layer.sync_keymaps(_view)
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                area.tag_redraw()

    return BoolProperty(name=name, description=description, get=get, set=set)


class MiraSettings(bpy.types.PropertyGroup):
    show_switcher: _prop("show_switcher", "Workspace dropdown",
                         "Show the workspace dropdown at the top left")
    hide_blender_tabs: _prop("hide_blender_tabs", "Hide workspace tabs",
                             "Use only the dropdown to change workspaces, for a cleaner top bar")
    max_keys: _prop("max_keys", "3ds Max shortcuts",
                    "W move, E rotate, R scale, Q select, F3 wireframe, F4 edged faces, Z zoom to "
                    "selection, Alt+W maximise viewport, Alt+X see-through")
    quad_menu: _prop("quad_menu", "Quad menu on right-click",
                     "Right-click in Object Mode opens a 3ds Max-style quad menu")
    millimetres: _prop("millimetres", "Millimetres in new files",
                       "Show lengths in millimetres in new files, to match CAD and CAM")


class MIRA_PT_settings(bpy.types.Panel):
    bl_space_type = 'TOPBAR'
    bl_region_type = 'HEADER'
    bl_label = "Mira Studio Settings"
    bl_ui_units_x = 14

    def draw(self, context):
        s = context.window_manager.mira
        layout = self.layout
        layout.label(text="Mira Studio Settings", icon='PREFERENCES')
        col = layout.column()
        col.label(text="Interface")
        col.prop(s, "show_switcher")
        sub = col.column()
        sub.active = s.show_switcher
        sub.prop(s, "hide_blender_tabs")
        col.separator()
        col.label(text="3ds Max workflow")
        col.prop(s, "max_keys")
        col.prop(s, "quad_menu")
        col.separator()
        col.label(text="Units")
        col.prop(s, "millimetres")


classes = (MiraSettings, MIRA_PT_settings)


def register():
    load()
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.mira = bpy.props.PointerProperty(type=MiraSettings)


def unregister():
    del bpy.types.WindowManager.mira
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
