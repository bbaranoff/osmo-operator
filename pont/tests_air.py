#!/usr/bin/env python3
"""tests_air.py - the seed (pont/graine.py) and the multiplexer (pont/air.py --graine), off the bench.

A real Graine with a fake Trx, a real air.py as a child, a fake BSP (udp) and a fake TX ring for
instance 9, on ports that are not the bench's. Checked: the call and the answer, the downlink
given to the BSP, a RACH and a normal burst going up, the IMMEDIATE ASSIGNMENT that gives the
instance its timeslot (and its calypso_dcch_cfg), the release, a seed that restarts.

    python3 pont/tests_air.py
"""
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
from pont import graine, gsm          # noqa: E402

PORT = 16791
N = 9
BSP = 6702 + 10 * (N - 1) + 30
BSIC = 7


class Cfg:
    arfcn, bsic = 514, BSIC


class Horloge:
    def fn(self):
        return 4242


class FauxTrx:
    graine = None

    def __init__(self):
        self.ul = []
        self.sources = []

    def send_ul(self, tn, fn, burst, cipher, source=1):
        self.ul.append((tn, fn, bytes(burst)))
        self.sources.append(source)


def attendre(cond, s=3.0):
    fin = time.monotonic() + s
    while time.monotonic() < fin:
        if cond():
            return True
        time.sleep(0.01)
    return False


def rach_bits(ra, bsic):
    """An access burst carrying ra (libosmocoding), as the ROM publishes it."""
    import ctypes
    out = (ctypes.c_ubyte * 36)()
    gsm._cod.gsm0503_rach_encode(out, ctypes.byref(ctypes.c_ubyte(ra)), ctypes.c_uint8(bsic))
    return bytes(8 + 41) + bytes(out) + bytes(148 - 8 - 41 - 36)


class Anneau:
    def __init__(self, chemin, slots=64):
        self.f = open(chemin, "w+b")
        self.slots, self.w = slots, 0
        self.f.write(struct.pack("<II", 0, slots) + bytes(slots * 160))
        self.f.flush()

    def ecrire(self, fn, typ, bits, src=0):
        self.w += 1
        case = struct.pack("<IIBBBB", self.w, fn, typ, 7, 0, src) + bytes(bits)
        os.pwrite(self.f.fileno(), case, 8 + ((self.w - 1) % self.slots) * 160)
        os.pwrite(self.f.fileno(), struct.pack("<I", self.w), 0)


def essai_demux(verifier):
    """pont/demux.py alone: the eight lanes, their outputs, one uplink burst per frame."""
    from pont import demux
    d = demux.Demultiplexeur({0: "CCCH+SDCCH4", 1: "SDCCH8", 2: "TCH/F"})
    vus = {"tous": [], "ts0": [], "tch": []}
    d.brancher("tous", lambda tn, fn, paquet, bits: vus["tous"].append(tn))
    d.brancher("ts0", lambda tn, fn, paquet, bits: vus["ts0"].append(tn), 1 << 0)
    d.brancher("tch", lambda tn, fn, paquet, bits: vus["tch"].append(tn), demux.lire_voies("2-7"))
    for tn in range(8):
        d.descendant(tn, 100, None, None)
    verifier("demux : huit voies, chaque sortie ne recoit que les siennes",
             vus == {"tous": list(range(8)), "ts0": [0], "tch": [2, 3, 4, 5, 6, 7]}
             and [v.dl for v in d.voies] == [1] * 8 and d.voies[1].canal == "SDCCH8")
    d.brancher("ts0", lambda tn, fn, paquet, bits: vus["ts0"].append(10 + tn), 1 << 1)
    d.descendant(0, 101, None, None)
    d.descendant(1, 101, None, None)
    verifier("demux : une sortie rebranchee change de voie", vus["ts0"] == [0, 11] and d.voies[0].noms == ("tous",))
    verifier("demux : montant, une trame par voie : la premiere source la tient",
             d.montant(0, 500, 1) and d.montant(0, 500, 1) and not d.montant(0, 500, 4)
             and d.montant(1, 500, 4) and d.montant(0, 501, 4)
             and d.voies[0].collisions == 1 and d.voies[0].sources == {1: 2, 4: 1})


def main():
    rep = tempfile.mkdtemp(prefix="tests_air_")
    os.mkdir(os.path.join(rep, "calypso%d" % N))
    anneau = Anneau(os.path.join(rep, "calypso%d" % N, "calypso_tx_rom"))
    bsp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    bsp.bind(("127.0.0.1", BSP))
    bsp.settimeout(2.0)
    trx = FauxTrx()
    g = graine.Graine(Cfg, Horloge(), trx, port=PORT)
    g.start()
    air = subprocess.Popen([sys.executable, "-u", os.path.join(ICI, "air.py"), "--graine", str(PORT),
                            "--instances", str(N), "--shm", os.path.join(rep, "calypso%d")],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    ok = True

    def verifier(nom, cond):
        nonlocal ok
        print("%-62s %s" % (nom, "ok" if cond else "ECHEC"))
        ok = ok and bool(cond)

    try:
        essai_demux(verifier)
        verifier("l'air appelle, la graine l'abonne", attendre(g.ecoute))

        # downlink: the BSP of the instance gets the packet as is
        paquet = bytes([0]) + struct.pack(">L", 1000) + bytes([0, 0, 0]) + bytes([1, 0] * 74)
        trx.graine.burst(paquet)
        try:
            recu = bsp.recv(2048)
        except socket.timeout:
            recu = b""
        verifier("descendant : le BSP de l'instance recoit le paquet tel quel", recu == paquet)

        time.sleep(0.2)                    # the air has opened the ring (from its end)
        # a normal burst without a dedicated channel: default timeslot (0)
        nb = bytes([1, 1, 0, 0] * 37)
        anneau.ecrire(2000, 2, nb)
        verifier("montant : burst normal sans canal dedie -> TS0, son fn",
                 attendre(lambda: (0, 2000, nb) in trx.ul))

        verifier("montant : l'instance est nommee au demultiplexeur du pont", trx.sources[-1:] == [N])

        # a RACH, then the IMMEDIATE ASSIGNMENT that answers it (SDCCH/8, TS1, SS0)
        ra = 0x0C
        anneau.ecrire(2010, 1, rach_bits(ra, BSIC))
        verifier("montant : RACH -> TS0", attendre(lambda: any(t == 0 and f == 2010 for t, f, _ in trx.ul)))
        cn = 0x41                          # 01000 001: SDCCH/8 subchannel 0, TN 1
        l2 = bytes([0x2D, 0x06, 0x3F, 0x00, cn, 0x00, 0x00, ra]) + bytes(15)
        graine.imm_ass(l2, 2040)
        dcch = os.path.join(rep, "calypso%d" % N, "calypso_dcch_cfg")
        verifier("IMMEDIATE ASSIGNMENT : calypso_dcch_cfg de l'instance ecrit",
                 attendre(lambda: os.path.exists(dcch) and open(dcch, "rb").read()[4:8] == bytes([1, 0, 1, cn])))
        anneau.ecrire(2050, 2, nb)
        verifier("montant : burst normal sur le creneau dedie (TS1)",
                 attendre(lambda: (1, 2050, nb) in trx.ul))

        # the instance moved to a TCH on TS3 (its BSP says so)
        with open(os.path.join(rep, "calypso%d" % N, "calypso_bsp_dedie"), "w") as f:
            f.write("tn=3 tch\n")
        time.sleep(0.05)
        anneau.ecrire(2060, 2, nb)
        verifier("montant : creneau suivi dans calypso_bsp_dedie (TS3)",
                 attendre(lambda: (3, 2060, nb) in trx.ul))

        # 3 s without a burst: released
        verifier("liberation apres 3 s sans burst (calypso_dcch_cfg : 0xFF)",
                 attendre(lambda: open(dcch, "rb").read()[4] == 0xFF, 6.0))

        # the uplink echo (flag 0xA5) reaches the BSP too
        echo = bytes([1]) + struct.pack(">L", 2050) + bytes([0, 0xA5, 0]) + nb
        trx.graine.burst(echo)
        try:
            recu = bsp.recv(2048)
        except socket.timeout:
            recu = b""
        verifier("echo du montant (drapeau 0xA5) rendu au BSP", recu == echo)

        # the seed restarts: the air finds the new one by itself
        g.sk.close()
        time.sleep(1.5)
        trx2 = FauxTrx()
        g2 = graine.Graine(Cfg, Horloge(), trx2, port=PORT)
        g2.boot = g.boot + 1
        g2.start()
        verifier("la graine redemarre : l'air se reabonne", attendre(g2.ecoute, 4.0))
        anneau.ecrire(3000, 2, nb)
        verifier("montant vers la nouvelle graine", attendre(lambda: (0, 3000, nb) in trx2.ul))
    finally:
        air.terminate()
        sortie = air.communicate(timeout=5)[0]
        shutil.rmtree(rep, ignore_errors=True)
    print("--- air.py ---")
    print(sortie.rstrip())
    print("---")
    print("TOUT PASSE" if ok else "ECHEC")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
