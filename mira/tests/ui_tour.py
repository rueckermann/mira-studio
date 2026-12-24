"""Drive the real Mira Studio window and save screenshots (run inside Mira Studio).

    mira-studio --factory-startup scene.blend --python mira/tests/ui_tour.py -- <out_dir>

Each step runs from a timer once the window is up. Screenshots of the whole
screen (menus included) are taken from outside by mira/tests/run_ui_tour.sh,
which waits for the marker files this script writes.
"""
import os
import sys
import time

import bpy

OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "/tmp"
os.makedirs(OUT, exist_ok=True)
STEPS = []
log = open(os.path.join(OUT, "tour_log.txt"), "w")


def say(msg):
    log.write(msg + "\n")
    log.flush()


def mark(name):
    """Ask the outside script for a screenshot, and wait for it."""
    path = os.path.join(OUT, f"ready_{name}")
    open(path, "w").close()
    for _ in range(100):
        if not os.path.exists(path):
            return
        time.sleep(0.1)


def ctx():
    win = bpy.context.window_manager.windows[0]
    area = next((a for a in win.screen.areas if a.type == 'VIEW_3D'), win.screen.areas[0])
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return dict(window=win, screen=win.screen, area=area, region=region)


def step(fn):
    STEPS.append(fn)
    return fn


@step
def close_splash():
    bpy.context.preferences.view.smooth_view = 0
    mark("key_Escape")


@step
def start():
    win = bpy.context.window_manager.windows[0]
    say(f"workspace={win.workspace.name}")
    say(f"mira loaded={'mira_studio' in sys.modules}")
    say(f"units={bpy.context.scene.unit_settings.length_unit}")
    for area in win.screen.areas:
        area.tag_redraw()


@step
def shot_3d():
    mark("3d_workspace")


@step
def open_dropdown():
    with bpy.context.temp_override(**ctx()):
        bpy.ops.wm.call_menu(name="MIRA_MT_workspaces")


@step
def shot_dropdown():
    mark("dropdown")


@step
def close_dropdown():
    mark("key_Escape")


@step
def close_and_quad():
    with bpy.context.temp_override(**ctx()):
        bpy.ops.wm.call_menu_pie(name="MIRA_MT_quad_menu")


@step
def shot_quad():
    mark("quad_menu")


@step
def close_quad():
    mark("key_Escape")


@step
def to_cam():
    with bpy.context.temp_override(**ctx()):
        result = bpy.ops.mira.set_workspace(category="CAM")
    say(f"switch to CAM: {result}")


@step
def generate():
    win = bpy.context.window_manager.windows[0]
    say(f"workspace now={win.workspace.name}")
    ob = bpy.data.objects.get("Bonnet buck")
    if ob:
        for o in bpy.context.view_layer.objects:
            o.select_set(o == ob)
        bpy.context.view_layer.objects.active = ob
        bpy.context.scene.mira_cam.resolution = 1.0
        with bpy.context.temp_override(**ctx()):
            res = bpy.ops.mira_cam.generate()
            bpy.ops.view3d.view_selected()
        say(f"generate: {res}")
        say(bpy.context.scene.mira_cam.summary.replace("\n", " | "))


@step
def settle():
    # The CNC panel grows once the summary appears; let it finish animating.
    for area in bpy.context.window_manager.windows[0].screen.areas:
        area.tag_redraw()
    mark("move_1150_450")


@step
def settle_back():
    mark("move_700_600")


@step
def settle_more():
    for area in bpy.context.window_manager.windows[0].screen.areas:
        area.tag_redraw()


@step
def shot_cam():
    mark("cam_workspace")


@step
def about():
    with bpy.context.temp_override(**ctx()):
        bpy.ops.wm.splash_about('INVOKE_DEFAULT')


@step
def shot_about():
    mark("about")


@step
def finish():
    say("done")
    log.close()
    open(os.path.join(OUT, "ready_quit"), "w").close()
    bpy.ops.wm.quit_blender()


def run_next():
    if not STEPS:
        return None
    fn = STEPS.pop(0)
    try:
        fn()
    except Exception as err:  # keep going; the log says what broke
        say(f"{fn.__name__} failed: {err!r}")
    return 1.5


bpy.app.timers.register(run_next, first_interval=4.0)
