# SPDX-FileCopyrightText: 2026 Mira Studio contributors
#
# SPDX-License-Identifier: GPL-3.0-or-later
"""Mira Studio's own features, built into the program.

Loaded at start-up with Blender's other built-in scripts (scripts/startup):
- workspaces:     the Fusion-style workspace dropdown in the top bar
- max_layer:      3ds Max shortcuts, quad menu and command panel
- render_presets: realistic Cycles materials, lighting rigs, render setup
- cam:            the CAM workspace (mesh -> toolpaths -> G-code)
"""
import bpy
from bpy.app.handlers import persistent

MIRA_STUDIO_NAME = "Mira Studio"
MIRA_STUDIO_VERSION = "0.2.0"  # keep in step with source/blender/blenkernel/BKE_mira.hh

from . import cam, max_layer, render_presets, settings, workspaces

modules = (settings, workspaces, max_layer, render_presets, cam)


@persistent
def _on_load(_):
    if settings.settings().millimetres and not bpy.data.filepath:
        for scene in bpy.data.scenes:
            if scene.unit_settings.length_unit in {'METERS', 'ADAPTIVE'}:
                max_layer.set_millimetres(scene)


def register():
    for m in modules:
        m.register()
    bpy.app.handlers.load_post.append(_on_load)


def unregister():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    for m in reversed(modules):
        m.unregister()
