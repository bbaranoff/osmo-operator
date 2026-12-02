#!/usr/bin/env python3
# plymouth-render-gif.py - a GIF as the PNG frames of a Plymouth script theme.
#
#     python3 tools/plymouth-render-gif.py --gif F.gif --out DIR --nom frame --pas 100
#
# Plymouth plays no GIF: a script theme shows PNGs. The GIF stays the source
# in the repository (configs/plymouth/travelling/*.gif) and its frames are
# written at build time (86-finitions.sh), like the other themes are drawn.
# The frames of a GIF do not all last the same; a Plymouth script counts
# refreshes (50 per second). So the film is SAMPLED every --pas milliseconds:
# DIR/NOM-000.png, NOM-001.png... each shown the same time. The number of
# frames is printed (the theme script has it written in).
# --uni NAME=R,G,B (repeatable): a small plain PNG, DIR/NAME.png (a screen
# filled with one colour, scaled by the script).
# --ciel R,G,B : the sky around the film - DIR/etoiles.png (1920x1080, that
# colour, sown with stars: always the same ones, the seed is fixed) and
# DIR/filante.png (a shooting star: a white head, a tail fading behind it,
# heading down to the right; transparent, the script moves it).
# Depends only on Pillow, like plymouth-render.py.
import argparse
import os
import random

from PIL import Image, ImageDraw, ImageFilter


def ciel(out, fond):
    W, H = 1920, 1080
    im = Image.new("RGB", (W, H), fond)
    px = im.load()
    rnd = random.Random(1969)
    for _ in range(1500):                          # the dust: one pixel, dim
        x, y, v = rnd.randrange(W), rnd.randrange(H), rnd.randint(45, 130)
        px[x, y] = (v, v, min(255, v + 18))
    d = ImageDraw.Draw(im)
    for _ in range(170):                           # the stars one sees
        x, y, v = rnd.randrange(W), rnd.randrange(H), rnd.randint(150, 255)
        teinte = rnd.choice(((1.0, 1.0, 1.0), (0.82, 0.90, 1.0), (1.0, 0.93, 0.80)))
        c = tuple(int(v * k) for k in teinte)
        r = rnd.choice((0.6, 0.6, 0.9, 0.9, 1.3))
        d.ellipse((x - r, y - r, x + r, y + r), fill=c)
        if r > 1.0:                                # a short cross on the brightest
            f = tuple(k // 3 for k in c)
            d.line((x - 4, y, x + 4, y), fill=f)
            d.line((x, y - 4, x, y + 4), fill=f)
            d.ellipse((x - r, y - r, x + r, y + r), fill=c)
    im.save(os.path.join(out, "etoiles.png"), optimize=True)
    # the shooting star, drawn four times too large then reduced (smooth)
    w, h, k = 260, 130, 4
    big = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    x0, y0, x1, y1 = 6 * k, 6 * k, (w - 8) * k, (h - 8) * k
    n = 120
    for i in range(n):
        a, b = i / n, (i + 1) / n
        alpha = int(255 * a ** 2.2)
        d.line((x0 + (x1 - x0) * a, y0 + (y1 - y0) * a, x0 + (x1 - x0) * b, y0 + (y1 - y0) * b),
               fill=(255, 255, 255, alpha), width=max(1, int(k * (0.6 + 2.2 * a))))
    d.ellipse((x1 - 2.6 * k, y1 - 2.6 * k, x1 + 2.6 * k, y1 + 2.6 * k), fill=(255, 255, 255, 255))
    halo = big.filter(ImageFilter.GaussianBlur(3 * k))
    big = Image.alpha_composite(halo, big)
    big.resize((w, h), Image.LANCZOS).save(os.path.join(out, "filante.png"), optimize=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gif", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--nom", default="frame")
    ap.add_argument("--pas", type=int, default=100, help="milliseconds per frame written")
    ap.add_argument("--uni", action="append", default=[])
    ap.add_argument("--ciel", default="")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.ciel:
        ciel(a.out, tuple(int(x) for x in a.ciel.split(",")))
    im = Image.open(a.gif)
    debuts, t = [], 0
    for i in range(im.n_frames):
        im.seek(i)
        debuts.append(t)
        t += max(10, im.info.get("duration", 100))
    n, src = t // a.pas, 0
    for k in range(n):
        while src + 1 < len(debuts) and debuts[src + 1] <= k * a.pas:
            src += 1
        im.seek(src)
        im.convert("RGB").save(os.path.join(a.out, "%s-%03d.png" % (a.nom, k)), optimize=True)
    for u in a.uni:
        nom, _, rvb = u.partition("=")
        Image.new("RGB", (16, 16), tuple(int(x) for x in rvb.split(","))).save(os.path.join(a.out, nom + ".png"))
    print(n)


if __name__ == "__main__":
    main()
