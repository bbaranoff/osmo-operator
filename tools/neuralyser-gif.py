#!/usr/bin/python3
# neuralyser-gif.py - the neuralyser as a GIF, for where nothing can draw it.
#
#     /usr/bin/python3 tools/neuralyser-gif.py configs/plymouth/travelling/neuralyser.gif
#
# The stick and its RED light are drawn by configs/crypthome/osmo-flash (cairo)
# for the desktop. At shutdown the desktop is gone: the console only had an
# ASCII stick. This renders the very same drawing, frame by frame, into a GIF
# that the Plymouth theme plays (configs/plymouth/travelling, status
# « osmo-neuralyser », sent by osmo-racine-live fin):
#   60 frames  the red light blinks, faster and faster (3 s)
#    8 frames  the white flash bursts from the tip
#    1 frame   white
# The GIF is committed: the build needs neither cairo nor this script. Run it
# again only when the drawing in osmo-flash changes.
# Needs python3-cairo and Pillow.
import os
import sys

import cairo
from PIL import Image

ICI = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.environ.get("CONFIGS_ROOT") or "/opt/GSM/configs", "crypthome", "osmo-flash")
COTE, PAS_MS, CHARGE, ECLAT_N = 480, 50, 60, 8

# the drawing functions of osmo-flash, without its window
code = open(SRC, encoding="utf-8").read().split('\nif "--png" in sys.argv[1:]:')[0]
ns = {"__name__": "osmo_flash"}
_argv, sys.argv = sys.argv, [SRC]
exec(compile(code, SRC, "exec"), ns)
sys.argv = _argv


def image(dessin, *a):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, COTE, COTE)
    dessin(cairo.Context(surf), COTE, COTE, *a)
    return Image.frombuffer("RGBA", (COTE, COTE), bytes(surf.get_data()), "raw", "BGRA", 0, 1).convert("RGB")


def main():
    if len(sys.argv) != 2:
        sys.exit("usage : neuralyser-gif.py FICHIER.gif")
    imgs = [image(ns["dessiner_baton"], i / (CHARGE - 1)) for i in range(CHARGE)]
    imgs += [image(ns["dessiner_flash"], ns["ECLAT"] * (i + 1) / (ECLAT_N + 1), True) for i in range(ECLAT_N)]
    imgs.append(Image.new("RGB", (COTE, COTE), (255, 255, 255)))
    # one palette for the whole film: no flicker between frames
    planche = Image.new("RGB", (COTE * 4, COTE * 2))
    for k, i in enumerate((1, 20, 40, 55, 59, 62, 65, 68)):
        planche.paste(imgs[i], ((k % 4) * COTE, (k // 4) * COTE))
    pal = planche.quantize(colors=255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    q = [im.quantize(palette=pal, dither=Image.Dither.NONE) for im in imgs]
    q[0].save(sys.argv[1], save_all=True, append_images=q[1:], duration=PAS_MS, loop=0, optimize=False)
    print("%s : %d images, %d ms chacune" % (sys.argv[1], len(q), PAS_MS))


if __name__ == "__main__":
    main()
