#!/usr/bin/python3
# console-font-katakana.py - a console font that can show the Matrix rain.
#
#     /usr/bin/python3 tools/console-font-katakana.py configs/console/osmo-matrix.psf.gz [apercu.png]
#
# The Linux text console shows 256 glyphs, and none of the fonts of
# console-setup has the half-width katakana (U+FF66..U+FF9D) that the rain of
# the films is made of: unimatrix -l k printed 56 times the same lozenge, and
# the REC screen of a write at shutdown (configs/crypthome/osmo-rec) had to
# rain in ASCII. This makes ONE 8x16 font for that screen:
#   - the glyphs of Lat15-Fixed16 (console-setup: the bench's own font) for
#     ASCII, Latin-1, the box drawings and the blocks of the REC bar;
#   - the 56 katakana, taken from the X11 bitmap font 8x16rk (JIS X 0201,
#     xfonts-base: same cell, drawn for it), in the place of 56 glyphs of
#     Lat15 the bench never prints (Latin Extended, Cyrillic bits...).
# osmo-rec loads it for the time of the rain (setfont) and puts the console's
# font back after. The result is committed: the build needs neither font.
# Needs Pillow (PcfFontFile).
import gzip
import struct
import sys

from PIL import Image, PcfFontFile

BASE = "/usr/share/consolefonts/Lat15-Fixed16.psf.gz"
KANA = "/usr/share/fonts/X11/misc/8x16rk.pcf.gz"
KATAKANA = [chr(c) for c in range(0xFF66, 0xFF9E)]            # the set « k » of unimatrix


def lire_psf(chemin):
    """-> (glyphs: list of 16 bytes, codes: list of lists of code points)"""
    d = gzip.open(chemin).read()
    if d[:2] == b"\x36\x04":                                    # PSF1
        mode, h = d[2], d[3]
        n = 512 if mode & 1 else 256
        g = [d[4 + i * h:4 + (i + 1) * h] for i in range(n)]
        codes, p = [], 4 + n * h
        for _ in range(n):
            l = []
            seq = False
            while True:
                (u,) = struct.unpack_from("<H", d, p)
                p += 2
                if u == 0xFFFF:
                    break
                if u == 0xFFFE:
                    seq = True
                elif not seq:
                    l.append(u)
            codes.append(l)
        return h, g, codes
    magic, _v, hs, _fl, n, cs, h, w = struct.unpack_from("<8I", d, 0)
    assert magic == 0x864AB572 and w == 8
    g = [d[hs + i * cs:hs + (i + 1) * cs] for i in range(n)]
    codes, p = [], hs + n * cs
    for _ in range(n):
        fin = d.index(b"\xff", p)
        codes.append([ord(c) for c in d[p:fin].split(b"\xfe")[0].decode("utf-8")])
        p = fin + 1
    return h, g, codes


def utile(cps):
    return any(c < 0x100 or 0x2500 <= c <= 0x259F or c == 0xFFFD for c in cps)


def main():
    if len(sys.argv) < 2:
        sys.exit("usage : console-font-katakana.py SORTIE.psf.gz [apercu.png]")
    h, glyphes, codes = lire_psf(BASE)
    assert h == 16 and len(glyphes) == 256
    pcf = PcfFontFile.PcfFontFile(gzip.open(KANA))
    libres = [i for i in range(256) if not utile(codes[i])]
    # not enough of them: Latin-1 signs no French or English text of the bench uses
    for car in "ÐÞðþÝý¤¦¬¶¸¹³¼½¾":
        if len(libres) >= len(KATAKANA):
            break
        for i in range(256):
            if codes[i] and all(c == ord(car) for c in codes[i]) and i not in libres:
                libres.append(i)
    assert len(libres) >= len(KATAKANA), "pas assez de glyphes a ceder : %d" % len(libres)
    for k, car in enumerate(KATAKANA):
        g = pcf.glyph[0xA6 + k]                                 # JIS X 0201: U+FF66 is 0xA6
        assert g is not None, hex(0xA6 + k)
        im = g[3].convert("1")
        assert im.size == (8, 16), im.size
        i = libres[k]
        glyphes[i] = bytes(sum((1 << (7 - x)) for x in range(8) if im.getpixel((x, y))) for y in range(16))
        codes[i] = [ord(car)]
    # PSF2, with its unicode table
    table = b"".join("".join(chr(c) for c in cps).encode("utf-8") + b"\xff" for cps in codes)
    tete = struct.pack("<8I", 0x864AB572, 0, 32, 1, 256, 16, 16, 8)
    with gzip.GzipFile(sys.argv[1], "wb", mtime=0) as f:
        f.write(tete + b"".join(glyphes) + table)
    print("%s : 256 glyphes dont %d katakana" % (sys.argv[1], len(KATAKANA)))
    if len(sys.argv) > 2:                                       # what the rain will be made of
        txt = "".join(KATAKANA) + "0123456789" + "osmooperator"
        ou = {c: i for i, cps in enumerate(codes) for c in cps}
        im = Image.new("L", (8 * 39 * 3, 16 * 2 * 3), 0)
        for n, car in enumerate(txt):
            g = glyphes[ou[ord(car)]]
            for y in range(16):
                for x in range(8):
                    if g[y] & (1 << (7 - x)):
                        X, Y = ((n % 39) * 8 + x) * 3, ((n // 39) * 16 + y) * 3
                        for dx in range(3):
                            for dy in range(3):
                                im.putpixel((X + dx, Y + dy), 255)
        im.save(sys.argv[2])


if __name__ == "__main__":
    main()
