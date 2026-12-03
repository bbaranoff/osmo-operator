#!/usr/bin/env python3
# dsp-dump-diff.py - compare a DSP ROM dump made INSIDE the emulation with the real ROM.
#
# The osmocom-bb firmware compal_dsp_dump (tools/osmo-firmware-seul.sh start compal_e88
# compal_dsp_dump.highram.elf) loads its own stage-3 loader in the DSP and prints the registers,
# the DROM, the PDROM and the four PROM pages on the console. Run in the emulation, it exercises
# the whole chain (ROM boot loader, API RAM, C54x core, UART); the real dump
# (c54x_exe/rom/calypso_dsp.txt, same tool on a real phone) is the exact reference.
#
#   tools/dsp-dump-diff.py /tmp/c54x-pont4/osmocon.log [calypso_dsp.txt] [--texte dump.txt]
#
# Exit status 0 when every ROM word read is identical (the registers are live state and never
# count), 1 otherwise.
import re
import sys

REF = "/opt/GSM/c54x_exe/rom/calypso_dsp.txt"
ORDRE = ["Registers", "DROM", "PDROM", "PROM0", "PROM1", "PROM2", "PROM3"]


def console(chemin):
    """The console text out of an osmocon log: HDLC frames of sercomm, DLCI 10."""
    brut = bytearray()
    clair = []          # osmocon stops its hex dumps after the download: the console is then plain text
    for l in open(chemin, errors="replace"):
        m = re.match(r"got \d+ bytes from modem, data looks like: ((?:[0-9a-f]{2} )+)", l)
        if m:
            brut += bytes.fromhex(m.group(1).replace(" ", ""))
            clair = []
        elif not l.startswith("got "):
            clair.append(l)
    txt = bytearray()
    for f in brut.split(b"\x7e"):
        if len(f) < 3 or f[0] != 0x0A:
            continue
        o = bytearray()
        i = 0
        while i < len(f):
            if f[i] == 0x7D and i + 1 < len(f):
                o.append(f[i + 1] ^ 0x20)
                i += 2
            else:
                o.append(f[i])
                i += 1
        txt += o[2:]
    t = txt.decode("latin1")
    # the junction: the line cut by the end of the hex dumps goes on in the first plain line
    return re.sub(r">i\s*$", "", t) + "".join(clair)


def lire(t):
    """{section: {address: word}}. The section comes from the "DSP dump:" header, or from the
    address when the header is missing (a log that starts in the middle)."""
    sec = {}
    cur = None
    for l in t.split("\n"):
        m = re.match(r"DSP dump: (\S+) \[([0-9a-f]+)-([0-9a-f]+)\]", l)
        if m:
            cur = m.group(1)
            sec.setdefault(cur, {})
            continue
        # osmocon prints its own messages in the middle of the console ("Progress: 3%09600 : ...")
        m = re.search(r"(?<![0-9a-f])([0-9a-f]{5}) : (.*)", l)
        if not m:
            continue
        a = int(m.group(1), 16)
        if cur is None:
            cur = ("Registers" if a < 0x60 else "PROM0" if a < 0x9000 else "DROM" if a < 0xE000
                   else "PDROM" if a < 0x10000 else "PROM1" if a < 0x20000 else "PROM2" if a < 0x30000 else "PROM3")
        sec.setdefault(cur, {})
        for k, w in enumerate(m.group(2).split()):
            if re.fullmatch(r"[0-9a-f]{4}", w):
                sec[cur][a + k] = int(w, 16)
    return sec


def main():
    argv = sys.argv[1:]
    sortie = None
    if "--texte" in argv:
        i = argv.index("--texte")
        sortie = argv[i + 1]
        del argv[i:i + 2]
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__ or "usage: dsp-dump-diff.py osmocon.log [calypso_dsp.txt] [--texte sortie.txt]", file=sys.stderr)
        return 2
    texte = console(args[0])
    if sortie:
        open(sortie, "w").write(texte)
    moi = lire(texte)
    vrai = lire(open(args[1] if len(args) > 1 else REF).read())
    faux = 0
    manque = 0
    for s in ORDRE:
        v = vrai.get(s, {})
        m = moi.get(s, {})
        d = [a for a in v if a in m and m[a] != v[a]]
        absents = len([a for a in v if a not in m])
        print("%-10s vrai %6d mots, dump %6d mots, differents %5d, absents %5d" % (s, len(v), len(m), len(d), absents))
        if s != "Registers":
            faux += len(d)
            manque += absents
        for a in d[:32]:
            print("     %05x : vrai %04x  dump %04x" % (a, v[a], m[a]))
        if len(d) > 32:
            print("     ... %d autres" % (len(d) - 32))
    # A FEW WORDS NEVER PRINTED ARE NOT WRONG READS: osmocon answers a prompt it believes it sees in
    # the stream and swallows one line of the console while it talks (16 to 46 words per run, always
    # in the DROM, never the same). Beyond 64 the dump is incomplete.
    if faux:
        print("%d mots de ROM FAUX" % faux)
    elif manque > 64:
        print("dump incomplet : %d mots absents" % manque)
    else:
        print("ROM identique a la vraie : tous les mots lus sont justes"
              + (" (%d mots d'une ligne avalee par osmocon, non imprimes)" % manque if manque else ""))
    return 0 if not faux and manque <= 64 else 1


if __name__ == "__main__":
    sys.exit(main())
