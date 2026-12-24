"""Draw Mira Studio's splash screen and app icon.

    python mira/tools/make_brand.py
writes release/datafiles/splash.png (1000x500, shown at start-up),
release/windows/icons/winblender.ico and mira/brand/*.png.
Needs: pip install cairocffi fonttools brotli pillow
"""
import io
import math
import os
import shutil
import subprocess

import cairocffi as cairo
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BRAND = os.path.join(ROOT, "mira", "brand")
FONT_DIR = os.path.expanduser("~/.fonts")

VIOLET = (0.427, 0.365, 0.988)  # #6D5DFC
CYAN = (0.133, 0.765, 0.933)    # #22C3EE
CORAL = (1.0, 0.478, 0.349)     # #FF7A59


def install_fonts():
    """Make Light and SemiBold cuts of Inter (Blender's UI font) for cairo."""
    os.makedirs(FONT_DIR, exist_ok=True)
    src = os.path.join(ROOT, "release", "datafiles", "fonts", "Inter.woff2")
    for weight, name in ((300, "MiraInter Light"), (600, "MiraInter SemiBold")):
        font = TTFont(src)
        if "fvar" in font:
            font = instancer.instantiateVariableFont(font, {"wght": weight})
        font.flavor = None
        for rec in font["name"].names:
            if rec.nameID in (1, 4, 16):
                rec.string = name
            elif rec.nameID in (2, 17):
                rec.string = "Regular"
            elif rec.nameID == 6:
                rec.string = name.replace(" ", "-")
        font.save(os.path.join(FONT_DIR, name.replace(" ", "") + ".ttf"))
    subprocess.run(["fc-cache", "-f", FONT_DIR], check=False, capture_output=True)


def text(ctx, s, family, size, x, y, rgba, tracking=0.0):
    ctx.select_font_face(family)
    ctx.set_font_size(size)
    ctx.set_source_rgba(*rgba)
    if tracking == 0:
        ctx.move_to(x, y)
        ctx.show_text(s)
        return ctx.text_extents(s)[4]
    cx = x
    for ch in s:
        ctx.move_to(cx, y)
        ctx.show_text(ch)
        cx += ctx.text_extents(ch)[4] + tracking
    return cx - x


def glow(ctx, x, y, r, rgb, alpha):
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0.0, *rgb, alpha)
    g.add_color_stop_rgba(0.45, *rgb, alpha * 0.45)
    g.add_color_stop_rgba(1.0, *rgb, 0.0)
    ctx.set_source(g)
    ctx.arc(x, y, r, 0, 2 * math.pi)
    ctx.fill()


def star(ctx, x, y, r, waist=0.18):
    """A four-pointed star: Mira is a star."""
    ctx.move_to(x, y - r)
    for i in range(4):
        a = -math.pi / 2 + i * math.pi / 2
        b = a + math.pi / 4
        c = a + math.pi / 2
        ctx.curve_to(x + math.cos(a) * r * waist, y + math.sin(a) * r * waist,
                     x + math.cos(b) * r * waist, y + math.sin(b) * r * waist,
                     x + math.cos(c) * r, y + math.sin(c) * r)
    ctx.close_path()


def splash(path, w=1000, h=500):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    ctx = cairo.Context(surf)
    bg = cairo.LinearGradient(0, 0, w, h)
    bg.add_color_stop_rgb(0, 0.043, 0.047, 0.063)
    bg.add_color_stop_rgb(1, 0.078, 0.086, 0.114)
    ctx.set_source(bg)
    ctx.paint()

    # light: soft coloured glows behind a thin orbit, on the right
    ctx.set_operator(cairo.OPERATOR_ADD)
    glow(ctx, 775, 210, 260, VIOLET, 0.55)
    glow(ctx, 890, 330, 210, CYAN, 0.42)
    glow(ctx, 690, 365, 170, CORAL, 0.28)
    ctx.set_operator(cairo.OPERATOR_OVER)

    ring = cairo.LinearGradient(600, 80, 960, 430)
    ring.add_color_stop_rgba(0, 1, 1, 1, 0.0)
    ring.add_color_stop_rgba(0.5, 1, 1, 1, 0.55)
    ring.add_color_stop_rgba(1, 1, 1, 1, 0.05)
    ctx.set_source(ring)
    ctx.set_line_width(1.6)
    ctx.save()
    ctx.translate(790, 255)
    ctx.rotate(-0.35)
    ctx.scale(1.0, 0.42)
    ctx.arc(0, 0, 200, 0, 2 * math.pi)
    ctx.restore()
    ctx.stroke()

    glow(ctx, 857, 168, 46, (1, 1, 1), 0.35)
    ctx.set_source_rgba(1, 1, 1, 0.96)
    star(ctx, 857, 168, 26)
    ctx.fill()
    ctx.set_source_rgba(1, 1, 1, 0.75)
    star(ctx, 913, 128, 9)
    ctx.fill()

    # wordmark
    x0 = 64
    wd = text(ctx, "Mira", "MiraInter SemiBold", 76, x0, 282, (1, 1, 1, 1))
    text(ctx, " Studio", "MiraInter Light", 76, x0 + wd, 282, (1, 1, 1, 0.82))
    text(ctx, "3D  \u00b7  ANIMATION  \u00b7  RENDER  \u00b7  PHOTO  \u00b7  VIDEO  \u00b7  VFX  \u00b7  CAD  \u00b7  CAM",
         "MiraInter SemiBold", 11.5, x0 + 3, 322, (1, 1, 1, 0.55), tracking=1.4)
    text(ctx, "Free and open source  \u00b7  based on Blender", "MiraInter Light", 13, x0 + 3, 452,
         (1, 1, 1, 0.45))
    surf.write_to_png(path)


def icon_png(size):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surf)
    s = size / 256.0
    ctx.scale(s, s)
    # rounded square ("squircle-ish"), diagonal violet to cyan
    r, m = 58, 8
    ctx.new_sub_path()
    ctx.arc(256 - m - r, m + r, r, -math.pi / 2, 0)
    ctx.arc(256 - m - r, 256 - m - r, r, 0, math.pi / 2)
    ctx.arc(m + r, 256 - m - r, r, math.pi / 2, math.pi)
    ctx.arc(m + r, m + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()
    g = cairo.LinearGradient(0, 0, 256, 256)
    g.add_color_stop_rgb(0, *VIOLET)
    g.add_color_stop_rgb(1, *CYAN)
    ctx.set_source(g)
    ctx.fill_preserve()
    ctx.clip()
    glow(ctx, 70, 210, 150, CORAL, 0.45)
    ctx.reset_clip()
    ctx.set_source_rgba(1, 1, 1, 1)
    star(ctx, 120, 136, 82)
    ctx.fill()
    ctx.set_source_rgba(1, 1, 1, 0.85)
    star(ctx, 192, 70, 24)
    ctx.fill()
    buf = io.BytesIO()
    surf.write_to_png(buf)
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGBA")


def main():
    install_fonts()
    os.makedirs(BRAND, exist_ok=True)
    splash(os.path.join(ROOT, "release", "datafiles", "splash.png"))
    shutil.copy(os.path.join(ROOT, "release", "datafiles", "splash.png"), os.path.join(BRAND, "splash.png"))
    sizes = [16, 24, 32, 48, 64, 128, 256]
    images = {n: icon_png(n) for n in sizes + [512]}
    for n, im in images.items():
        im.save(os.path.join(BRAND, f"mira-studio-{n}.png"))
    ico = os.path.join(ROOT, "release", "windows", "icons", "winblender.ico")
    images[256].save(ico, sizes=[(n, n) for n in sizes], bitmap_format="bmp")
    shutil.copy(ico, os.path.join(BRAND, "mira-studio.ico"))
    # the icon Windows shows for .blend files (it was Blender's logo)
    shutil.copy(ico, os.path.join(ROOT, "release", "windows", "icons", "winblenderfile.ico"))
    print("splash and icons written")


if __name__ == "__main__":
    main()
