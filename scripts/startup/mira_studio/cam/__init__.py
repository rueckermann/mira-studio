# SPDX-License-Identifier: GPL-3.0-or-later
from . import blender_ui


def register():
    blender_ui.register()


def unregister():
    blender_ui.unregister()
