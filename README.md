# Mira Studio

![Mira Studio](mira/brand/splash.png)

Mira Studio is a free, open-source creative studio for 3D, animation, rendering, photo, video, VFX, colour, CAD and CAM, all in one program. You switch between them with one workspace dropdown, like Autodesk Fusion's. The 3D workspace works the way 3ds Max users expect, and the CAM workspace turns 3D models into CNC toolpaths.

Mira Studio is its own program, built from the source code of [Blender](https://www.blender.org) 5.3.1. Blender provides the modelling, animation, physics, Cycles rendering, compositing and video editing underneath. Mira adds its own name and look, the workspace dropdown, the 3ds Max layer, the CAM engine and more. Its settings are kept separate from Blender's, and it opens and saves standard `.blend` files.

> Mira Studio is not made or endorsed by the Blender Foundation. "Blender" is a trademark of the Blender Foundation, used here only to credit the code Mira Studio is based on.

## What's in 0.2.0

| | |
| --- | --- |
| **Its own program** | Mira Studio name, splash screen, icon, window title, About box, installer and settings folder (`%APPDATA%\Mira Studio`) |
| **Workspace dropdown** | 3D, Animation, Physics, Render, Photo, Video, VFX, Colour, CAD and CAM, at the top left in place of the row of tabs |
| **3ds Max layer** | W/E/R/Q, F3, F4, Z, Alt+W and Alt+X shortcuts, a right-click quad menu, and a command panel (Create, Modify, Hierarchy, Utilities) with Max-named modifiers |
| **Look** | 12 realistic Cycles material presets, studio and outdoor lighting rigs, one-click render setup |
| **CAM** | Mesh to roughing and finishing toolpaths, G-code for RichAuto DSP and generic controllers, one file per tool, plus a job sheet |
| **Settings** | Mira menu (top left) > Mira Studio Settings |

## Download

Windows installers are built automatically by GitHub Actions (`.github/workflows/build-windows.yml`). Open the **Actions** tab, choose **Build Mira Studio for Windows**, then **Run workflow**. After 2–4 hours the run offers `Mira-Studio-<version>-Setup.exe` and a portable `.zip` to download. Pushing a tag such as `v0.2.0` also creates a draft release.

## Build it yourself

Mira Studio builds exactly like Blender ([Blender's build guide](https://developer.blender.org/docs/handbook/building_blender/)), with these differences:

1. Use Blender's precompiled libraries from the `blender-v5.3-release` branch in `lib/<platform>`.
2. **Windows:**
   ```
   cmake -S . -B ../build -G "Visual Studio 17 2022" -A x64 -C mira/build/mira_windows_release.cmake
   cmake --build ../build --config Release --target INSTALL
   ```
   Then run `mira/installer/package_windows.ps1` to rename the program and make the installer.
3. **Linux:** the test build used for development is a `lite` build with system libraries. See `mira/docs/BUILDING-LINUX.md`.

## Where Mira's own code lives

| Path | What it is |
| --- | --- |
| `scripts/startup/mira_studio/` | Mira's features: workspaces, 3ds Max layer, look presets, CAM (the engine is plain Python + NumPy) |
| `source/blender/blenkernel/BKE_mira.hh` | Mira's name and version |
| `mira/tools/apply_branding.py` | Every rebranding change to Blender's code, re-runnable on a newer Blender |
| `mira/tools/make_brand.py` | Draws the splash screen and icons |
| `mira/installer/` | Windows packaging and installer |
| `mira/tests/` | Tests: CAM geometry, G-code safety, and an in-program run of every Mira feature |

Run the tests with Blender's Python module (`pip install bpy==5.3.1 numpy pytest pillow`):

```
python -m pytest mira/tests -q
```

## Licence

GPL-3.0-or-later, the same as Blender. You may use, change and share Mira Studio; if you share a changed version, you share its source code too. Everything you make with it (models, renders, video, G-code) is yours. See [COPYING](COPYING) and [README_BLENDER.md](README_BLENDER.md).
