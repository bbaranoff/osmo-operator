#!/usr/bin/env python3
# plymouth-render-chrome.py - draws the "chrome" Plymouth theme.
#
#     python3 tools/plymouth-render-chrome.py --out /usr/share/plymouth/themes/chrome
#
# THE MARK. A circle made of two chrome arcs, a clean gap between them, a
# bright dot in the gap, and a soft reflection on the metal. It is the visual
# of the "other users" (normal osmo-operator boot); the "mode utilisateur"
# boots the postmarketOS logo instead (configs/plymouth/pmos-spin).
#
# A Plymouth script theme is a set of PNGs. Drawing is code here, not thirty
# binaries in the diff: rerun the script and the next ISO has the new ring.
# The animation is 24 pre-rotated RGBA frames (Plymouth cannot rotate a
# sprite in every version); the background is painted once.
#
# Depends only on Pillow, like plymouth-render.py and wallpaper-render.py.
import argparse
import math
import os

from PIL import Image, ImageDraw, ImageFilter

W, H = 1920, 1080
RING = 720                     # side of the square ring frames
FRAMES = 24
OUTER = RING * 0.42            # ring radius, in pixels
THICK = RING * 0.075           # metal thickness
GAP_START, GAP_END = 62.0, 86.0  # degrees, the opening (0 = right, CCW)
DOT_R = RING * 0.036


def chrome(deg):
    """A metallic colour for one degree: broad dark/light bands, a colder
    blue reflection and a sharp specular highlight on the upper-left."""
    a = math.radians(deg)
    v = 0.52 + 0.24 * math.sin(2 * a - 1.1) + 0.11 * math.sin(5 * a + 0.7) \
        + 0.05 * math.sin(11 * a)
    # Specular: a narrow bright lobe around 205 degrees.
    d = math.atan2(math.sin(a - math.radians(205)), math.cos(a - math.radians(205)))
    v += 0.38 * math.exp(-(d * d) / (2 * 0.16 * 0.16))
    v = max(0.16, min(1.0, v))
    r = int(255 * min(1.0, v * 0.95))
    g = int(255 * min(1.0, v * 0.98))
    b = int(255 * min(1.0, v * 1.04))
    return (r, g, b, 255)


def background():
    img = Image.new("RGB", (W, H), (8, 12, 26))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        c = (int(8 + 8 * t), int(12 + 14 * t), int(26 + 26 * t))
        d.line([(0, y), (W, y)], fill=c)
    # A cold halo behind the mark, painted once.
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for i in range(90, 0, -1):
        r = int((W * 0.32) * i / 90)
        a = int(16 * (1 - i / 90) ** 2)
        gd.ellipse([W / 2 - r, H / 2 - r, W / 2 + r, H / 2 + r],
                   fill=(40, 120, 220, a))
    img = Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")
    return img


def ring_layer():
    s = RING * 2                     # draw at 2x, downscale for smooth edges
    cx = cy = s / 2
    outer = OUTER * 2
    thick = THICK * 2
    layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    box = [cx - outer, cy - outer, cx + outer, cy + outer]
    # One wedge per degree: the chrome bands follow the circle.
    for deg in range(360):
        d.pieslice(box, deg, deg + 1.2, fill=chrome(deg))
    # Keep only the annulus, then cut the opening.
    mask = Image.new("L", (s, s), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse(box, fill=255)
    inner = outer - thick
    md.ellipse([cx - inner, cy - inner, cx + inner, cy + inner], fill=0)
    md.pieslice(box, GAP_START, GAP_END, fill=0)
    layer.putalpha(mask)
    # Soft reflection: a blurred copy, offset, at low opacity.
    refl = layer.filter(ImageFilter.GaussianBlur(14))
    refl.putalpha(refl.split()[3].point(lambda p: int(p * 0.22)))
    layer.alpha_composite(refl, (0, int(thick * 0.7)))
    # Glossy highlight on the upper-left arc.
    gloss = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gloss)
    gd.arc(box, 150, 250, fill=(255, 255, 255, 190), width=int(thick * 0.42))
    gloss = gloss.filter(ImageFilter.GaussianBlur(10))
    layer.alpha_composite(gloss)
    # The dot, in the opening: a chrome bead with a light core.
    mid = math.radians((GAP_START + GAP_END) / 2)
    dx = cx + outer * math.cos(mid)
    dy = cy - outer * math.sin(mid)
    dot = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dot)
    rr = DOT_R * 2
    for i in range(int(rr), 0, -1):
        t = i / rr
        v = 0.35 + 0.65 * (1 - t)
        dd.ellipse([dx - i, dy - i, dx + i, dy + i],
                   fill=(int(210 * v), int(225 * v), int(255 * v), 255))
    dot = dot.filter(ImageFilter.GaussianBlur(0.8))
    layer.alpha_composite(dot)
    return layer.resize((RING, RING), Image.LANCZOS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    background().save(os.path.join(a.out, "background.png"), "PNG", optimize=True)
    ring = ring_layer()
    for i in range(FRAMES):
        frame = ring.rotate(i * (360.0 / FRAMES), resample=Image.BICUBIC)
        frame.save(os.path.join(a.out, "ring-%02d.png" % i), "PNG", optimize=True)
    print("chrome: %d frames + background in %s" % (FRAMES, a.out))


if __name__ == "__main__":
    main()
