"""Rebrand Blender's source as Mira Studio.

Run from the repository root:  python mira/tools/apply_branding.py
Every replacement must match exactly once (or the stated number of times), so
the script stops loudly when a new Blender version moves the code around.
The "based on Blender" credit and every copyright notice are kept.
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

EDITS = [
    # ---- the window title: "file.blend — Mira Studio 0.2.0"
    ("source/blender/windowmanager/intern/wm_window.cc", [
        ('#include "WM_api.hh"', '#include "WM_api.hh"\n\n#include "BKE_mira.hh"', 1),
        ('win_title.append(StringRef("Blender"));', 'win_title.append(StringRef(MIRA_STUDIO_NAME));', 1),
        ('win_title.append(StringRef(" — Blender "));\n  win_title.append(StringRef(BKE_blender_version_string()));',
         'win_title.append(StringRef(" — " MIRA_STUDIO_NAME " " MIRA_STUDIO_VERSION));', 1),
    ]),
    # ---- splash version label and the About dialog
    ("source/blender/windowmanager/intern/wm_splash_screen.cc", [
        ('#include "WM_api.hh"', '#include "WM_api.hh"\n\n#include "BKE_mira.hh"', 1),
        ('wm_block_splash_add_label(block,\n                              BKE_blender_version_string(),',
         'wm_block_splash_add_label(block,\n                              mira_studio_version_label().c_str(),', 1),
        ('/* Blender logo. */', '/* Logo (Mira Studio does not show the Blender logo, a Blender Foundation trademark). */', 1),
        ('ImBuf *ibuf = ui::svg_icon_bitmap(ICON_BLENDER_LOGO_LARGE, size, show_color);',
         'ImBuf *ibuf = nullptr;\n  UNUSED_VARS(size);', 1),
        ('uiItemL_ex(&col, IFACE_("Blender"), ICON_NONE, true, false);',
         'uiItemL_ex(&col, IFACE_(MIRA_STUDIO_NAME), ICON_NONE, true, false);', 1),
        ('ot->name = "About Blender";', 'ot->name = "About Mira Studio";', 1),
        ('ot->description = "Open a window with information about Blender";',
         'ot->description = "Open a window with information about Mira Studio";', 1),
    ]),
    # ---- settings and cache folders: separate from Blender's own
    ("intern/ghost/intern/GHOST_SystemPathsWin32.cc", [
        ('"\\\\Blender Foundation\\\\Blender\\\\"', '"\\\\Mira Studio\\\\Mira Studio\\\\"', 2),
    ]),
    ("intern/ghost/intern/GHOST_SystemPathsUnix.cc", [
        ('user_path = string(home) + "/blender/" + versionstr;',
         'user_path = string(home) + "/mira-studio/" + versionstr;', 1),
        ('user_path = string(home) + "/.config/blender/" + versionstr;',
         'user_path = string(home) + "/.config/mira-studio/" + versionstr;', 1),
    ]),
    ("intern/ghost/intern/GHOST_SystemPathsCocoa.mm", [
        ('"%s/Blender/%s"', '"%s/Mira Studio/%s"', None),
    ]),
    ("source/blender/blenkernel/intern/appdir.cc", [
        ('"Blender Foundation",\n                "Blender",\n                "Cache",',
         '"Mira Studio",\n                "Mira Studio",\n                "Cache",', 1),
        ('BLI_path_join(path, path_maxncpy, caches_root_path->c_str(), "Blender", SEP_STR);',
         'BLI_path_join(path, path_maxncpy, caches_root_path->c_str(), "Mira Studio", SEP_STR);', 1),
        ('BLI_path_join(path, path_maxncpy, caches_root_path->c_str(), "blender", SEP_STR);',
         'BLI_path_join(path, path_maxncpy, caches_root_path->c_str(), "mira-studio", SEP_STR);', 1),
    ]),
    # ---- Windows: program details shown in Explorer and Task Manager
    ("release/windows/icons/winblender.rc", [
        ('VALUE "CompanyName", "Blender Foundation"', 'VALUE "CompanyName", "Mira Studio project"', 1),
        ('VALUE "FileDescription", "Blender"', 'VALUE "FileDescription", "Mira Studio"', 1),
        ('VALUE "LegalCopyright", "GPLv3 (Blender Foundation)"',
         'VALUE "LegalCopyright", "GPLv3. Mira Studio is based on Blender (Blender Foundation)"', 1),
        ('VALUE "OriginalFilename", "blender.exe"', 'VALUE "OriginalFilename", "mira-studio.exe"', 1),
        ('VALUE "ProductName", "Blender"', 'VALUE "ProductName", "Mira Studio"', 1),
    ]),
    # ---- Windows launcher starts mira-studio.exe (the installer renames blender.exe)
    ("source/creator/blender_launcher_win32.c", [
        ('L"blender.exe"', 'L"mira-studio.exe"', 1),
    ]),
    # ---- Windows code that finds the program by file name (the installer
    #      renames blender.exe -> mira-studio.exe, blender-launcher.exe -> Mira Studio.exe)
    ("source/blender/blenlib/intern/system_win32.cc", [
        ('PathAppendW(executable_path, L"blender-launcher.exe")',
         'PathAppendW(executable_path, L"Mira Studio.exe")', 1),
    ]),
    ("source/blender/blenlib/intern/winstuff.cc", [
        ('strstr(blender_path, "blender.exe")', 'strstr(blender_path, "mira-studio.exe")', 1),
        ('strcpy(blender_app, "blender-launcher.exe");', 'strcpy(blender_app, "Mira Studio.exe");', 1),
    ]),
    ("intern/ghost/intern/GHOST_WindowWin32.cc", [
        ('strstr(blender_path, "blender.exe")', 'strstr(blender_path, "mira-studio.exe")', 1),
        ('strcpy(blender_app, "blender-launcher.exe");', 'strcpy(blender_app, "Mira Studio.exe");', 1),
    ]),
    ("intern/ghost/intern/GHOST_SystemWin32.cc", [
        ('strstr(filename, "blender.exe")', 'strstr(filename, "mira-studio.exe")', 1),
    ]),
    # ---- Linux menu entry
    ("release/freedesktop/blender.desktop", [
        ("Name=Blender", "Name=Mira Studio", 1),
    ]),
    # ---- everyday dialogs and window names
    ("source/blender/windowmanager/intern/wm_files.cc", [
        ('IFACE_("Blender will start next time as it is now.")', 'IFACE_("Mira Studio will start next time as it is now.")', 1),
        ('title = IFACE_("Load Factory Blender Preferences");', 'title = IFACE_("Load Factory Mira Studio Preferences");', 1),
    ]),
    ("source/blender/windowmanager/intern/wm_event_system.cc", [
        ('IFACE_("Blender File View")', 'IFACE_("Mira Studio File View")', 1),
    ]),
    ("source/blender/editors/screen/screen_ops.cc", [
        ('IFACE_("Blender Drivers Editor")', 'IFACE_("Mira Studio Drivers Editor")', 1),
        ('IFACE_("Blender Info Log")', 'IFACE_("Mira Studio Info Log")', 1),
        ('IFACE_("Blender Version")', 'IFACE_("Version")', 1),
    ]),
    ("scripts/startup/bl_ui/space_userpref.py", [
        ('text="Load Factory Blender Preferences"', 'text="Load Factory Mira Studio Preferences"', 1),
        ('text="Blender Version")', 'text="Version")', 1),
        ('text="A restart of Blender is required"', 'text="A restart of Mira Studio is required"', 1),
        ('text="Open blend files with this Blender version"', 'text="Open .blend files with Mira Studio"', 1),
    ]),
    ("scripts/startup/bl_ui/space_topbar.py", [
        ('text="Load Factory Blender Settings"', 'text="Load Factory Mira Studio Settings"', 1),
    ]),
]

HEADER = """/* SPDX-FileCopyrightText: 2026 Mira Studio contributors
 *
 * SPDX-License-Identifier: GPL-3.0-or-later */

/** \\file
 * \\ingroup bke
 *
 * Mira Studio's own name and version. Mira Studio is based on Blender;
 * Blender's version (BKE_blender_version.h) stays as it is, so files stay compatible.
 */

#pragma once

#define MIRA_STUDIO_NAME "Mira Studio"
#define MIRA_STUDIO_VERSION "0.2.0"

#ifdef __cplusplus
#  include <string>
#  include "BKE_blender_version.h"

/** "Mira Studio 0.2.0 · Blender 5.3.1", for the splash screen. */
inline std::string mira_studio_version_label()
{
  return std::string(MIRA_STUDIO_NAME " " MIRA_STUDIO_VERSION "  \\xC2\\xB7  Blender ") +
         ::blender::BKE_blender_version_string();
}
#endif
"""


def main():
    failed = False
    header = os.path.join(ROOT, "source/blender/blenkernel/BKE_mira.hh")
    with open(header, "w", newline="\n") as fh:
        fh.write(HEADER)
    for rel, edits in EDITS:
        path = os.path.join(ROOT, rel)
        text = open(path, encoding="utf-8").read()
        for old, new, count in edits:
            if new in text:
                continue  # already applied
            n = text.count(old)
            if n == 0 or (count is not None and n != count):
                print(f"FAILED {rel}: expected {count} match(es) of {old[:60]!r}, found {n}")
                failed = True
                continue
            text = text.replace(old, new)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    if failed:
        sys.exit(1)
    print("branding applied")


if __name__ == "__main__":
    main()
