#!/usr/bin/env python3
# IC-gtk.py - THE CHIPS OF THE PHONE AND WHAT FLOWS BETWEEN THEM, LIVE.
#
# The schematic of a Calypso phone (Motorola C123: antenna switch, PA, TRF6151 "Rita",
# TWL3025 "Iota", Calypso = ARM7TDMI + DSP C54x + their peripherals, flash, screen, keypad,
# SIM), drawn from the documentation and from what qosmo / c54x_exe model. Each chip shows
# its registers; when a register of the RUNNING bench changes, electrons leave the chip
# that produced the value, follow the wires and enter the register, which takes its new
# value when they arrive.
#
# What is read (nothing is written, nothing with a side effect):
#   /dev/shm/calypso_api_ram     the API RAM shared by the ARM and the DSP (pages W, R, NDB)
#   /dev/shm/calypso_rf_arfcn    the TRF6151 programmings sent by the TPU through the TSP
#   /dev/shm/calypso_horloge     the frame number
#   /dev/shm/calypso_tx_rom      the uplink bursts leaving the DSP
#   /dev/shm/calypso_pcm_ul|dl   the voice samples
#   /dev/shm/calypso_lcd         the screen
#   the QEMU monitor             ARM registers, INTH (pending, mask), TPU, ARMIO
#   $RUNDIR/osmocon.log          the bytes of the modem UART
#
#   IC-gtk.py [--instance N]     N = 1: the bench; 4: the lone firmware; ...
import argparse
import math
import mmap
import os
import re
import socket
import struct
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

LARGEUR, HAUTEUR = 1900, 940
PAS_BIT, AMP_BIT = 7.0, 7.0   # a bit on a wire: its length and the height of the high level, in pixels


def bits_de(x):
    """The bits of a register value as they travel, most significant first (8 to 32 of them)."""
    try:
        v = int(x)
    except (TypeError, ValueError):
        v = hash(str(x))
    n = min(32, max(8, 8 * ((max(1, (v & 0xFFFFFFFF).bit_length()) + 7) // 8)))
    return [(v >> k) & 1 for k in range(n - 1, -1, -1)]


def sur_chemin(pts, s):
    """Point at distance s along the polyline, and the unit normal of its segment there."""
    for a, b in zip(pts, pts[1:]):
        seg = math.dist(a, b)
        if s <= seg or (a, b) == (pts[-2], pts[-1]):
            f = min(1.0, s / seg) if seg else 0.0
            dx, dy = ((b[0] - a[0]) / seg, (b[1] - a[1]) / seg) if seg else (1.0, 0.0)
            # the high level always on the same visual side: above a horizontal wire, right of a vertical one
            nx, ny = (dy, -dx) if dx > 0 or (dx == 0 and dy < 0) else (-dy, dx)
            return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, nx, ny
        s -= seg
    return pts[-1][0], pts[-1][1], 0.0, -1.0
VITESSE = 520.0          # pixels per second, at speed 1

# ── the schematic ───────────────────────────────────────────────────────────
# id: (title, subtitle, x, y, w, h, colour, what it is)
PUCES = {
    "ant": ("Antenne", "", 20, 50, 110, 80, (0.45, 0.45, 0.5),
            "L antenne. En reception elle amene les bursts de la BTS, en emission elle rayonne ceux du mobile."),
    "asm": ("ASM4532", "commutateur RX/TX", 20, 190, 110, 90, (0.5, 0.42, 0.3),
            "Le commutateur d antenne : relie l antenne au recepteur ou au PA. Commande par les bits TSPACT du TPU."),
    "pa": ("RF3166", "amplificateur", 20, 340, 110, 90, (0.6, 0.3, 0.25),
           "L amplificateur de puissance : amplifie le burst montant, sa rampe est tracee par l APC de l Iota."),
    "vcxo": ("VCTCXO", "26 MHz", 20, 500, 110, 80, (0.4, 0.45, 0.3),
             "L oscillateur 26 MHz, corrige en frequence par le DAC AFC de l Iota (valeur d_afc du L1)."),
    "trf": ("TRF6151 « Rita »", "emetteur-recepteur RF", 190, 150, 230, 220, (0.3, 0.42, 0.6),
            "L emetteur-recepteur : synthetiseur (ARFCN), LNA et gain programmes par le TPU a travers le lien "
            "serie TSP ; il descend le signal en I/Q bande de base pour l Iota (qosmo : calypso_trf6151.c)."),
    "iota": ("TWL3025 « Iota »", "bande de base analogique", 190, 430, 230, 250, (0.35, 0.5, 0.42),
             "L ABB : convertit l I/Q descendant (BDL) et montant (BUL), porte les DAC AFC et APC et le codec "
             "audio ; il parle au DSP par le port serie BSP (qosmo : calypso_iota.c, l1-dsp/calypso_bsp.c)."),
    "audio": ("Micro / ecouteur", "", 190, 740, 230, 90, (0.45, 0.4, 0.5),
              "La voix : 160 echantillons toutes les 20 ms dans chaque sens, entre le codec de l Iota et le DSP."),
    "dsp": ("DSP C54x « LEAD »", "ROM TI + patchs", 500, 90, 210, 200, (0.55, 0.35, 0.55),
            "Le DSP TMS320C54x du Calypso : il execute la ROM TI (emulee par c54x_exe), demodule les bursts "
            "(FB, SB, NB), les decode et rend ses resultats a l ARM dans l API RAM."),
    "tpu": ("TPU", "sequenceur de trame", 500, 330, 210, 130, (0.5, 0.45, 0.3),
            "Time Processing Unit : compte les quarts de bit de la trame (5000 par trame), joue les scenarios "
            "du L1 (fenetres RX/TX) et leve l IRQ de trame (qosmo : calypso_tpu.c)."),
    "tsp": ("TSP", "lien serie vers la RF", 500, 490, 210, 90, (0.5, 0.45, 0.3),
            "Time Serial Port : le lien serie par lequel le TPU programme le TRF6151 et l Iota au quart de bit "
            "pres (qosmo : calypso_tsp.c)."),
    "api": ("API RAM", "memoire partagee ARM / DSP", 750, 70, 200, 420, (0.3, 0.5, 0.55),
            "La memoire double acces (0xFFD00000 cote ARM, 0x0800 cote DSP). Page W : les taches que l ARM "
            "commande pour la trame. Page R : les resultats du DSP (TOA, PM, ANGLE, SNR, a_sch). NDB : l etat "
            "permanent (d_dsp_page, d_fb_det, d_error_status)."),
    "sim": ("Interface SIM", "ISO 7816", 750, 640, 200, 70, (0.45, 0.45, 0.35),
            "L interface carte a puce du Calypso (qosmo : calypso_sim.c, COMP128 dans calypso_comp128.c)."),
    "arm": ("ARM7TDMI", "le L1 et la pile", 990, 70, 190, 200, (0.6, 0.4, 0.3),
            "Le coeur ARM : il execute le firmware (layer1 d osmocom-bb ou Magnetite), commande le DSP par "
            "l API RAM et parle a l hote par l UART."),
    "inth": ("INTH", "controleur d interruptions", 990, 300, 190, 90, (0.55, 0.4, 0.4),
             "Le controleur d interruptions : IT_REG (sources en attente) et MASK. L IRQ 4 est la trame du TPU, "
             "la 5 la page du TPU, la 15 l API du DSP."),
    "armio": ("ARMIO", "GPIO et clavier", 990, 420, 190, 90, (0.45, 0.45, 0.5),
              "Les GPIO et la matrice du clavier (qosmo : calypso_armio.c)."),
    "uwire": ("uWire / I2C", "vers l ecran", 990, 540, 190, 70, (0.45, 0.45, 0.5),
              "Les bus serie de l ecran : I2C pour le ST7558 du C123, uWire pour les ecrans couleur."),
    "uart": ("UART modem", "sercomm", 990, 640, 190, 70, (0.45, 0.45, 0.5),
             "L UART du modem : le firmware y parle a osmocon (romload puis sercomm : L1CTL, console)."),
    "mem": ("Flash / SRAM", "le firmware", 1260, 70, 200, 110, (0.4, 0.4, 0.45),
            "La memoire externe : le firmware charge en RAM par osmocon (ou la flash de Magnetite)."),
    "clavier": ("Clavier", "", 1260, 400, 200, 80, (0.4, 0.4, 0.45), "La matrice de touches, lue par l ARMIO."),
    "lcd": ("Ecran", "", 1260, 520, 200, 100, (0.35, 0.45, 0.4),
            "L ecran du telephone (image partagee /dev/shm/calypso_lcd, fenetre osmo-c123-gtk.py)."),
    "hote": ("Hote", "osmocon, mobile", 1260, 650, 200, 90, (0.4, 0.4, 0.45),
             "Le PC : osmocon au bout du cable serie, et la pile L2/L3 (mobile) derriere le socket L1CTL."),
    "carte": ("Carte SIM", "", 750, 790, 200, 70, (0.55, 0.5, 0.3), "La carte SIM (IMSI, Ki du banc)."),
}
CALYPSO = (580, 30, 1010, 760)      # the big chip around the inner blocks
# where each chip sits on the sheet: x, y, w, h
PLACES = {
    "ant": (20, 50, 150, 80), "asm": (20, 190, 150, 90), "pa": (20, 340, 150, 90), "vcxo": (20, 500, 150, 80),
    "trf": (230, 150, 290, 220), "iota": (230, 430, 290, 250), "audio": (230, 740, 290, 90),
    "dsp": (600, 90, 300, 200), "tpu": (600, 330, 300, 130), "tsp": (600, 490, 300, 90), "sim": (600, 640, 300, 70),
    "api": (940, 70, 300, 460), "arm": (1280, 70, 290, 200), "inth": (1280, 300, 290, 90),
    "armio": (1280, 420, 290, 90), "uwire": (1280, 540, 290, 70), "uart": (1280, 640, 290, 70),
    "mem": (1650, 70, 230, 110), "clavier": (1650, 400, 230, 80), "lcd": (1650, 520, 230, 100),
    "hote": (1650, 650, 230, 90), "carte": (600, 850, 300, 70),
}
for _n, _p in PLACES.items():
    PUCES[_n] = PUCES[_n][:2] + _p + PUCES[_n][6:]

# id: (points, label, colour)
FILS = {
    "ant_asm": ([(110, 130), (110, 190)], "RF", (0.9, 0.6, 0.2)),
    "asm_trf": ([(170, 225), (230, 225)], "RX", (0.9, 0.6, 0.2)),
    "trf_iota": ([(310, 370), (310, 430)], "I/Q RX", (0.3, 0.8, 0.5)),
    "iota_dsp": ([(520, 470), (555, 470), (555, 200), (600, 200)], "BSP (BDL)", (0.3, 0.8, 0.5)),
    "dsp_api": ([(900, 180), (940, 180)], "0x0800", (0.4, 0.7, 0.9)),
    "api_arm": ([(1240, 150), (1280, 150)], "0xFFD00000", (0.4, 0.7, 0.9)),
    "tsp_trf": ([(600, 535), (540, 535), (540, 300), (520, 300)], "TSP", (0.9, 0.8, 0.3)),
    "tpu_tsp": ([(750, 460), (750, 490)], "MOVE", (0.9, 0.8, 0.3)),
    "tpu_inth": ([(900, 395), (920, 395), (920, 560), (1258, 560), (1258, 345), (1280, 345)], "IRQ 4 : trame", (0.9, 0.4, 0.4)),
    "inth_arm": ([(1425, 300), (1425, 270)], "nIRQ", (0.9, 0.4, 0.4)),
    "arm_tpu": ([(1280, 250), (1266, 250), (1266, 590), (910, 590), (910, 440), (900, 440)], "bus RHEA", (0.6, 0.6, 0.7)),
    "dsp_iota": ([(600, 250), (568, 250), (568, 560), (520, 560)], "BSP (BUL, AFC)", (0.8, 0.5, 0.8)),
    "iota_trf": ([(420, 430), (420, 370)], "I/Q TX", (0.8, 0.5, 0.8)),
    "trf_pa": ([(230, 340), (200, 340), (200, 385), (170, 385)], "TX", (0.8, 0.5, 0.8)),
    "pa_asm": ([(80, 340), (80, 280)], "", (0.8, 0.5, 0.8)),
    "asm_ant": ([(60, 190), (60, 130)], "", (0.8, 0.5, 0.8)),
    "iota_vcxo": ([(230, 540), (170, 540)], "AFC", (0.6, 0.8, 0.3)),
    "arm_mem": ([(1570, 120), (1650, 120)], "nCS0-3, A/D", (0.6, 0.6, 0.7)),
    "uwire_lcd": ([(1570, 575), (1650, 575)], "SDA / SDO", (0.5, 0.8, 0.7)),
    "clavier_armio": ([(1650, 455), (1570, 455)], "KBR / KBC", (0.7, 0.7, 0.5)),
    "uart_hote": ([(1570, 675), (1650, 675)], "TX / RX", (0.7, 0.6, 0.9)),
    "iota_audio": ([(330, 680), (330, 740)], "ecouteur", (0.6, 0.6, 0.9)),
    "audio_iota": ([(420, 740), (420, 680)], "micro", (0.6, 0.6, 0.9)),
    "sim_carte": ([(750, 710), (750, 850)], "IO / CLK / RST", (0.6, 0.6, 0.4)),
}
RX = [("ant_asm", 1), ("asm_trf", 1), ("trf_iota", 1), ("iota_dsp", 1)]
TX = [("dsp_iota", 1), ("iota_trf", 1), ("trf_pa", 1)]

# key: (chip, label, bits, path = [(wire, direction)], format, address: ARM side · DSP side)
REGISTRES = [
    ("ant.tx", "ant", "bursts TX", 16, TX + [("pa_asm", 1), ("asm_ant", 1)], "d", ""),
    ("asm.mode", "asm", "RX / TX", 2, [("tsp_trf", 1)], "mode", ""),
    ("pa.tx", "pa", "bursts", 16, TX, "d", ""),
    ("vcxo.afc", "vcxo", "AFC", 16, [("dsp_iota", 1), ("iota_vcxo", 1)], "s", "VAFC"),
    ("trf.arfcn", "trf", "ARFCN", 11, [("tsp_trf", 1)], "d", "TSP : PLL"),
    ("trf.gain", "trf", "gain RX dB", 8, [("tsp_trf", 1)], "s", "TSP : RX"),
    ("trf.mode", "trf", "mode", 2, [("tsp_trf", 1)], "mode", "TSP : PWR"),
    ("trf.n", "trf", "programmations", 16, [("tsp_trf", 1)], "d", ""),
    ("iota.afc", "iota", "DAC AFC", 16, [("dsp_iota", 1)], "s", "BSP"),
    ("iota.bul", "iota", "BUL (bursts)", 16, [("dsp_iota", 1)], "d", ""),
    ("iota.vdl", "iota", "voix DL", 16, [("dsp_iota", 1)], "d", ""),
    ("iota.vul", "iota", "voix UL", 16, [("audio_iota", 1)], "d", ""),
    ("audio.dl", "audio", "ecouteur", 16, [("dsp_iota", 1), ("iota_audio", 1)], "d", ""),
    ("dsp.page", "dsp", "d_dsp_page", 16, [("api_arm", -1), ("dsp_api", -1)], "x", "FFD001A8 · 08D4"),
    ("dsp.fb", "dsp", "d_fb_det", 16, RX, "x", "FFD001F0 · 08F8"),
    ("dsp.toa", "dsp", "FB TOA", 16, RX, "s", "FFD001F4 · 08FA"),
    ("dsp.pm", "dsp", "FB PM", 16, RX, "x", "FFD001F6 · 08FB"),
    ("dsp.err", "dsp", "d_error_status", 16, [], "x", "FFD001AA · 08D5"),
    ("tpu.fn", "tpu", "trame (FN)", 22, [], "d", "IRQ 4"),
    ("tpu.offset", "tpu", "OFFSET qbit", 13, [("arm_tpu", 1)], "d", "FFFF100C"),
    ("tpu.synchro", "tpu", "SYNCHRO", 13, [], "d", "FFFF100E"),
    ("tsp.n", "tsp", "envois", 16, [("tpu_tsp", 1)], "d", "FFFE0800"),
    ("api.w_task_d", "api", "W d_task_d", 16, [("api_arm", -1)], "x", "FFD00000 · 0800"),
    ("api.w_burst_d", "api", "W d_burst_d", 16, [("api_arm", -1)], "x", "FFD00002 · 0801"),
    ("api.w_task_u", "api", "W d_task_u", 16, [("api_arm", -1)], "x", "FFD00004 · 0802"),
    ("api.w_task_md", "api", "W d_task_md", 16, [("api_arm", -1)], "x", "FFD00008 · 0804"),
    ("api.w_task_ra", "api", "W d_task_ra", 16, [("api_arm", -1)], "x", "FFD0000E · 0807"),
    ("api.w_afc", "api", "W d_afc", 16, [("api_arm", -1)], "s", "FFD0001E · 080F"),
    ("api.r_task_d", "api", "R d_task_d", 16, [("dsp_api", 1)], "x", "FFD00050 · 0828"),
    ("api.r_toa", "api", "R TOA", 16, RX + [("dsp_api", 1)], "s", "FFD00060 · 0830"),
    ("api.r_pm", "api", "R PM", 16, RX + [("dsp_api", 1)], "x", "FFD00062 · 0831"),
    ("api.r_angle", "api", "R ANGLE", 16, RX + [("dsp_api", 1)], "s", "FFD00064 · 0832"),
    ("api.r_snr", "api", "R SNR", 16, RX + [("dsp_api", 1)], "x", "FFD00066 · 0833"),
    ("api.r_sch", "api", "R a_sch[0]", 16, RX + [("dsp_api", 1)], "x", "FFD0006E · 0837"),
    ("arm.pc", "arm", "PC", 32, [("arm_mem", -1)], "x8", "R15"),
    ("arm.lr", "arm", "LR", 32, [], "x8", "R14"),
    ("arm.sp", "arm", "SP", 32, [], "x8", "R13"),
    ("arm.psr", "arm", "CPSR", 32, [("inth_arm", 1)], "psr", "CPSR"),
    ("inth.pend", "inth", "IT_REG1", 16, [("tpu_inth", 1)], "x", "FFFFFA00"),
    ("inth.mask", "inth", "MASK1", 16, [], "x", "FFFFFA08"),
    ("armio.out", "armio", "LATCH_OUT", 16, [], "x", "FFFE4802"),
    ("armio.kbr", "armio", "KBR", 5, [("clavier_armio", 1)], "x", "FFFE480A"),
    ("uwire.n", "uwire", "images", 16, [], "d", "FFFE4000"),
    ("uart.n", "uart", "octets", 24, [], "d", "FFFF5800"),
    ("mem.adr", "mem", "adresse", 32, [("arm_mem", 1)], "x8", "A[22:0]"),
    ("lcd.seq", "lcd", "image n°", 16, [("uwire_lcd", 1)], "d", "/dev/shm"),
    ("lcd.taille", "lcd", "taille", 16, [], "taille", ""),
    ("hote.n", "hote", "octets recus", 24, [("uart_hote", 1)], "d", "/dev/pts"),
]


class Sources:
    """Reads the bench. valeurs(): {key: int}. A fast thread latches the task words of the
    API RAM (the ARM clears its W page every frame: a 10 Hz reader would only see zeros)."""

    def __init__(self, instance):
        n = "" if instance == 1 else str(instance)
        self.shm = "/dev/shm" if instance == 1 else "/dev/shm/calypso%s" % n
        self.moniteur = "/tmp/qemu-monitor-pont%s.sock" % n
        self.osmocon = "/tmp/c54x-pont%s/osmocon.log" % n
        self.v = {}
        self.brut = {"reg": {}, "mem": {}, "rf": []}             # for the table of the chip clicked
        self.etat = "en attente"
        self.sonde_t = 0.0                    # last answer of the monitor
        self.api = None
        self.loquet = {}                      # key -> (value, time)
        self.fin = False
        self.actif = False                    # set by the page while it is shown
        threading.Thread(target=self._fil_api, daemon=True).start()
        threading.Thread(target=self._fil_lent, daemon=True).start()

    def _ouvrir_api(self):
        try:
            with open(os.path.join(self.shm, "calypso_api_ram"), "rb") as f:
                self.api = mmap.mmap(f.fileno(), 0, prot=mmap.PROT_READ)
        except (OSError, ValueError):
            self.api = None

    def _mot(self, i):
        return struct.unpack_from("<H", self.api, 2 * i)[0]

    def _fil_api(self):
        w = (("api.w_task_d", 0), ("api.w_burst_d", 1), ("api.w_task_u", 2), ("api.w_task_md", 4), ("api.w_task_ra", 7))
        r = (("api.r_task_d", 0), ("api.r_toa", 8), ("api.r_pm", 9), ("api.r_angle", 10), ("api.r_snr", 11), ("api.r_sch", 15))
        while not self.fin:
            if not self.actif:
                time.sleep(0.2)
                continue
            if self.api is None:
                self._ouvrir_api()
                if self.api is None:
                    time.sleep(1)
                    continue
            try:
                t = time.time()
                for cle, i in w:
                    x = self._mot(i) or self._mot(20 + i)
                    if x or t - self.loquet.get(cle, (0, 0))[1] > 0.6:
                        self.loquet[cle] = (x, t)
                for cle, i in r:
                    x = self._mot(40 + i) or self._mot(60 + i)
                    if x or t - self.loquet.get(cle, (0, 0))[1] > 0.6:
                        self.loquet[cle] = (x, t)
                v = self.v
                for cle, (x, _t) in self.loquet.items():
                    v[cle] = x
                v["api.w_afc"] = self._mot(15)
                v["iota.afc"] = v["vcxo.afc"] = v["api.w_afc"]
                v["dsp.page"], v["dsp.err"] = self._mot(0xd4), self._mot(0xd5)
                v["dsp.fb"], v["dsp.toa"], v["dsp.pm"] = self._mot(0xd4 + 36), self._mot(0xd4 + 38), self._mot(0xd4 + 39)
            except (ValueError, struct.error):
                self.api = None
            time.sleep(0.002)

    def _lire(self, nom, n):
        try:
            with open(os.path.join(self.shm, nom), "rb") as f:
                return f.read(n)
        except OSError:
            return b""

    def _moniteur(self, commandes):
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(0.6)
        try:
            s.connect(self.moniteur)
            s.sendall(("".join(c + "\n" for c in commandes)).encode())
            out = b""
            t0 = time.time()
            while time.time() - t0 < 0.5:
                try:
                    b = s.recv(65536)
                except socket.timeout:
                    break
                if not b:
                    break
                out += b
                if out.count(b"(qemu)") > len(commandes) and out.rstrip().endswith(b"(qemu)"):
                    break
            return out.decode("latin1")
        except OSError:
            return None
        finally:
            s.close()

    def analyser(self, txt):
        """The answer of the QEMU monitor to COMMANDES (read here, or by the root probe)."""
        v = self.v
        self.etat = "en direct"
        self.sonde_t = time.time()
        reg = dict((a, int(b, 16)) for a, b in re.findall(r"(R\d\d|PSR)=([0-9a-f]{8})", txt))
        mem = dict((int(a, 16), [int(x, 16) for x in b.split()])
                   for a, b in re.findall(r"^0*([0-9a-f]{8}): ((?:0x[0-9a-f]{4} ?)+)", txt, re.M))
        self.brut["reg"], self.brut["mem"] = reg, mem
        if "R15" in reg:
            v["arm.pc"] = v["mem.adr"] = reg["R15"]
            v["arm.lr"], v["arm.sp"], v["arm.psr"] = reg["R14"], reg["R13"], reg.get("PSR", 0)
        if 0xfffffa00 in mem:
            v["inth.pend"] = mem[0xfffffa00][0]
        if 0xfffffa08 in mem:
            v["inth.mask"] = mem[0xfffffa08][0]
        if len(mem.get(0xffff1000, [])) >= 8:
            v["tpu.offset"], v["tpu.synchro"] = mem[0xffff1000][6], mem[0xffff1000][7]
        if len(mem.get(0xfffe4800, [])) >= 6:
            v["armio.out"], v["armio.kbr"] = mem[0xfffe4800][1], mem[0xfffe4800][5]

    def _fil_lent(self):
        while not self.fin:
            if not self.actif:
                time.sleep(0.2)
                continue
            v = self.v
            d = self._lire("calypso_rf_arfcn", 8 + 64 * 12)
            if len(d) >= 20:
                n = struct.unpack_from("<I", d, 4)[0]
                if n:
                    _fn, _q, arfcn, gain, drap = struct.unpack_from("<IhhhH", d, 8 + 12 * ((n - 1) % 64))
                    v["trf.arfcn"], v["trf.gain"] = (arfcn & 0x7ff if arfcn >= 0 else v.get("trf.arfcn", 0)), gain & 0xffff
                    v["trf.mode"] = v["asm.mode"] = drap >> 14
                    self.brut["rf"] = [struct.unpack_from("<IhhhH", d, 8 + 12 * ((n - 1 - k) % 64)) for k in range(min(n, 12))]
                v["trf.n"] = v["tsp.n"] = n & 0xffff
            d = self._lire("calypso_horloge", 16)
            if len(d) >= 12:
                v["tpu.fn"] = struct.unpack_from("<I", d, 8)[0]
            d = self._lire("calypso_tx_rom", 4)
            if len(d) == 4:
                v["iota.bul"] = v["pa.tx"] = v["ant.tx"] = struct.unpack("<I", d)[0] & 0xffff
            # THE VOICE. The audio bridge of the bench (run.sh step 5b) fills calypso_pcm_ul from
            # the microphone ALL THE TIME, call or not; the DSP only takes these samples on a
            # traffic channel, and only then writes calypso_pcm_dl. The microphone is therefore
            # shown flowing only while the downlink voice advances: during a call.
            d = self._lire("calypso_pcm_dl", 4)
            if len(d) == 4:
                dl = struct.unpack("<I", d)[0]
                if dl != getattr(self, "_dl", None):
                    self._dl, self._dl_t = dl, time.time()
                v["iota.vdl"] = v["audio.dl"] = (dl // 160) & 0xffff
            d = self._lire("calypso_pcm_ul", 4)
            if len(d) == 4 and time.time() - getattr(self, "_dl_t", 0) < 1.0:
                v["iota.vul"] = (struct.unpack("<I", d)[0] // 160) & 0xffff
            d = self._lire("calypso_lcd", 20)
            if len(d) >= 20:
                v["lcd.seq"] = v["uwire.n"] = struct.unpack_from("<I", d, 16)[0] & 0xffff
                v["lcd.taille"] = struct.unpack_from("<H", d, 8)[0] << 8 | struct.unpack_from("<H", d, 10)[0]
            try:
                v["uart.n"] = v["hote.n"] = os.path.getsize(self.osmocon) & 0xffffff
            except OSError:
                pass
            txt = self._moniteur(COMMANDES)
            if txt is None:
                if time.time() - self.sonde_t > 1.5:             # nor the root probe of osmo-gtk
                    self.etat = "QEMU absent ou reserve a root (%s)" % self.moniteur
            else:
                self.analyser(txt)
            time.sleep(0.12)


NOMS_W = ("d_task_d", "d_burst_d", "d_task_u", "d_burst_u", "d_task_md", "d_background", "d_debug", "d_task_ra", "d_fn",
          "d_ctrl_tch", "hole", "d_ctrl_abb", "a_a5fn[0]", "a_a5fn[1]", "d_power_ctl", "d_afc", "d_ctrl_system", "", "", "")
NOMS_R = ("d_task_d", "d_burst_d", "d_task_u", "d_burst_u", "d_task_md", "d_background", "d_debug", "d_task_ra",
          "a_serv_demod[TOA]", "a_serv_demod[PM]", "a_serv_demod[ANGLE]", "a_serv_demod[SNR]", "a_pm[0]", "a_pm[1]",
          "a_pm[2]", "a_sch[0]", "a_sch[1]", "a_sch[2]", "a_sch[3]", "a_sch[4]")
NOMS_NDB = {0: "d_dsp_page", 1: "d_error_status", 6: "d_version_number", 36: "d_fb_det", 37: "d_fb_mode",
            38: "a_sync_demod[TOA]", 39: "a_sync_demod[PM]", 40: "a_sync_demod[ANGLE]", 41: "a_sync_demod[SNR]"}
NOMS_INTH = {0: "WATCHDOG", 1: "TIMER1", 2: "TIMER2", 3: "TSP_RX", 4: "TPU_FRAME", 5: "TPU_PAGE", 6: "SIMCARD", 7: "UART_MODEM",
             8: "KEYPAD_GPIO", 9: "RTC_TIMER", 10: "RTC_ALARM_I2C", 11: "ULPD_GAUGING", 12: "EXTERNAL", 13: "SPI",
             14: "DMA", 15: "API", 16: "SIM_DETECT", 17: "EXTERNAL_FIQ", 18: "UART_IRDA", 19: "ULPD_GSM_TIMER", 20: "GEA"}


def table(src, puce):
    """Every address of a chip: [(address, name, value)]."""
    out = []
    mem, reg = src.brut["mem"], src.brut["reg"]
    if puce in ("api", "dsp") and src.api is not None:
        try:
            for nom, base, noms in (("W0", 0, NOMS_W), ("W1", 20, NOMS_W), ("R0", 40, NOMS_R), ("R1", 60, NOMS_R)):
                if (puce == "dsp") != (nom[0] == "R"):
                    continue
                for i in range(20):
                    out.append(("%08X · %04X" % (0xFFD00000 + 2 * (base + i), 0x800 + base + i), "%s %s" % (nom, noms[i]),
                                "%04x" % src._mot(base + i)))
            for i in range(48):
                out.append(("%08X · %04X" % (0xFFD001A8 + 2 * i, 0x8D4 + i), "NDB %s" % NOMS_NDB.get(i, "+%d" % i),
                            "%04x" % src._mot(0xd4 + i)))
        except (ValueError, struct.error):
            pass
    elif puce in ("arm", "mem"):
        for i in range(16):
            n = "R%02d" % i
            out.append((n, {13: "SP", 14: "LR", 15: "PC"}.get(i, ""), "%08x" % reg[n] if n in reg else "—"))
        out.append(("CPSR", _texte(reg.get("PSR"), "psr") if "PSR" in reg else "", "%08x" % reg.get("PSR", 0)))
    elif puce == "inth":
        att = (mem.get(0xfffffa00) or [0, 0])
        masque = (mem.get(0xfffffa08) or [0, 0])
        a, m = att[0] | att[1] << 16, masque[0] | masque[1] << 16
        out.append(("FFFFFA00", "IT_REG1", "%04x" % att[0]))
        out.append(("FFFFFA02", "IT_REG2", "%04x" % att[1]))
        out.append(("FFFFFA08", "MASK_IT_REG1", "%04x" % masque[0]))
        out.append(("FFFFFA0A", "MASK_IT_REG2", "%04x" % masque[1]))
        for i in range(21):
            out.append(("IRQ %d" % i, NOMS_INTH[i], ("en attente" if a >> i & 1 else "-") + (" (masquee)" if m >> i & 1 else "")))
    elif puce in ("tpu", "tsp"):
        noms = {0: "TPU_CTRL", 1: "TPU_INT_CTRL", 2: "TPU_INT_STAT", 6: "TPU_OFFSET", 7: "TPU_SYNCHRO"}
        for i, x in enumerate(mem.get(0xffff1000, [])):
            out.append(("%08X" % (0xffff1000 + 2 * i), noms.get(i, ""), "%04x" % x))
        out.append(("", "trame (FN)", "%d" % src.v.get("tpu.fn", 0)))
    elif puce in ("armio", "clavier"):
        noms = {0: "LATCH_IN", 1: "LATCH_OUT", 2: "IO_CNTL", 5: "KBR_LATCH", 6: "KBC"}
        for i, x in enumerate(mem.get(0xfffe4800, [])):
            out.append(("%08X" % (0xfffe4800 + 2 * i), noms.get(i, ""), "%04x" % x))
    elif puce in ("trf", "asm"):
        for fn, q, arfcn, gain, drap in src.brut["rf"]:
            out.append(("fn %d qbit %d" % (fn, q), "ARFCN %d, gain %d dB" % (arfcn, gain),
                        ("repos", "TX", "RX", "RX+TX")[drap >> 14] + (" montant" if drap & 0x2000 else "")))
    if not out:
        for cle, p, label, _b, _c, fmt, adr in REGISTRES:
            if p == puce:
                out.append((adr, label, _texte(src.v.get(cle), fmt)))
    return out


COMMANDES = ["info registers", "xp /2hx 0xfffffa00", "xp /2hx 0xfffffa08", "xp /8hx 0xffff1000", "xp /8hx 0xfffe4800"]


def sonde(chemin, duree=20.0):
    """--sonde: the QEMU monitor belongs to root. Run as root (by the root helper of osmo-gtk), this
    prints the monitor's answers, one block ended by @@FIN every 150 ms, for `duree` seconds: the
    page asks for it again while it is shown."""
    src = Sources.__new__(Sources)
    src.moniteur = chemin
    fin = time.time() + duree
    while time.time() < fin:
        txt = src._moniteur(COMMANDES)
        if txt is None:
            print("@@ABSENT", flush=True)
            time.sleep(1)
            continue
        print("\n".join(l for l in txt.replace("\r", "").split("\n") if re.match(r"R\d\d=|PSR=|0*[0-9a-f]{8}: ", l)))
        print("@@FIN", flush=True)
        time.sleep(0.15)


def _signe(v):
    return v - 65536 if v & 0x8000 else v


def _texte(v, fmt):
    if v is None:
        return "—"
    if fmt == "d":
        return "%d" % v
    if fmt == "s":
        return "%+d" % _signe(v)
    if fmt == "x8":
        return "%08x" % v
    if fmt == "mode":
        return ("repos", "TX", "RX", "RX+TX")[v & 3]
    if fmt == "psr":
        return "%s%s %s" % ("I" if v & 0x80 else "i", "F" if v & 0x40 else "f",
                             {0x10: "usr", 0x11: "fiq", 0x12: "irq", 0x13: "svc", 0x17: "abt", 0x1b: "und", 0x1f: "sys"}.get(v & 0x1f, "?"))
    if fmt == "taille":
        return "%dx%d" % (v >> 8, v & 0xff)
    return "%04x" % v


class Schema(Gtk.DrawingArea):
    def __init__(self, sources, choisi):
        super().__init__()
        self.sources, self.choisi = sources, choisi
        self.vitesse, self.pause = 1.0, False
        self.montre, self.eclat, self.attendu = {}, {}, {}     # key -> shown value / flash / value on its way
        self.electrons = []                     # [key, head distance, total, points, colour, bits, arrived]
        self.activite = {}                                      # wire -> glow
        self.pos = {}                                           # key -> (x, y, w) of its row
        self.selection = None
        rang = {}
        for cle, puce, _l, _b, _c, _f, _a in REGISTRES:
            _t, _s, x, y, w, _h, _col, _d = PUCES[puce]
            i = rang.get(puce, 0)
            rang[puce] = i + 1
            self.pos[cle] = (x + 8, y + 44 + 22 * i, w - 16)
        self.set_size_request(1000, 600)
        self.add_events(1 << 8)                                 # BUTTON_PRESS_MASK
        self.connect("draw", self._dessiner)
        self.connect("button-press-event", self._clic)
        self.t = time.time()
        GLib.timeout_add(33, self._tic)

    # ── the path of the electrons of a register ─────────────────────────────
    def _chemin(self, cle, fils):
        pts = []
        for f, sens in fils:
            p = FILS[f][0] if sens > 0 else FILS[f][0][::-1]
            pts += p
        x, y, w = self.pos[cle]
        ax = pts[-1][0]
        pts.append((x if abs(ax - x) < abs(ax - (x + w)) else x + w, y + 8))   # into the register, by the nearest side
        pts.append((x + w / 2, y + 8))
        return pts

    def _tic(self):
        if not self.get_mapped():
            self.t = time.time()
            return True
        t = time.time()
        dt, self.t = min(0.1, t - self.t), t
        if self.pause:
            return True
        v = self.sources.v
        for cle, _p, _l, _b, fils, _f, _a in REGISTRES:
            x = v.get(cle)
            if x is None or x == self.attendu.get(cle, self.montre.get(cle)):
                continue
            if not fils or cle not in self.montre:              # no wire, or first value: at once
                self.montre[cle] = x
                self.eclat[cle] = 1.0 if cle in self.attendu or fils else 0.6
                self.attendu[cle] = x
                continue
            en_vol = any(e[0] == cle for e in self.electrons)
            self.attendu[cle] = x
            if not en_vol:
                pts = self._chemin(cle, fils)
                total = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
                col = FILS[fils[-1][0]][2]
                # [2026-12-03] ONE TRAIN OF PULSES PER VALUE, not dots: the bits of the value that
                # travels, most significant first, as the square wave a probe would show on the wire
                self.electrons.append([cle, 0.0, total, pts, col, bits_de(x), False])
                for f, _s in fils:
                    self.activite[f] = 1.0
        reste = []
        for e in self.electrons:
            e[1] += VITESSE * self.vitesse * dt
            if e[1] >= e[2] and not e[6]:
                cle = e[0]
                e[6] = True
                if self.montre.get(cle) != self.attendu.get(cle):
                    self.montre[cle] = self.attendu[cle]        # the first bit is in: the register takes its value
                self.eclat[cle] = 1.0
            if e[1] - len(e[5]) * PAS_BIT < e[2]:               # until the last bit has entered
                reste.append(e)
        self.electrons = reste
        for d in (self.eclat, self.activite):
            for k in list(d):
                d[k] = max(0.0, d[k] - dt * 1.6)
        self.queue_draw()
        return True

    def _echelle(self):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        k = min(w / LARGEUR, h / HAUTEUR)
        return k, (w - LARGEUR * k) / 2, (h - HAUTEUR * k) / 2

    def _clic(self, _w, ev):
        k, ox, oy = self._echelle()
        x, y = (ev.x - ox) / k, (ev.y - oy) / k
        for n, (_t, _s, px, py, pw, ph, _c, _d) in PUCES.items():
            if px <= x <= px + pw and py <= y <= py + ph:
                self.selection = n
                self.choisi(n)
                return True
        return False

    @staticmethod
    def _arrondi(cr, x, y, w, h, r):
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
        cr.close_path()

    def _dessiner(self, _w, cr):
        k, ox, oy = self._echelle()
        cr.set_source_rgb(0.05, 0.065, 0.08)
        cr.paint()
        cr.translate(ox, oy)
        cr.scale(k, k)
        cr.select_font_face("sans")
        # the Calypso package
        x, y, w, h = CALYPSO
        self._arrondi(cr, x, y, w, h, 14)
        cr.set_source_rgb(0.09, 0.11, 0.13)
        cr.fill_preserve()
        cr.set_source_rgb(0.3, 0.36, 0.42)
        cr.set_line_width(2)
        cr.stroke()
        cr.set_source_rgb(0.5, 0.58, 0.66)
        cr.set_font_size(15)
        cr.move_to(x + 14, y + 24)
        cr.show_text("Calypso (HERCROM400G2) - bande de base numerique")
        # pins of the package
        cr.set_source_rgb(0.3, 0.36, 0.42)
        for i in range(48):
            cr.rectangle(x + 16 + i * 20.6, y + h, 8, 6)
            cr.rectangle(x + 16 + i * 20.6, y - 6, 8, 6)
        cr.fill()
        # wires
        for n, (pts, label, col) in FILS.items():
            a = self.activite.get(n, 0.0)
            cr.set_line_width(2 + 2 * a)
            cr.set_source_rgba(col[0], col[1], col[2], 0.35 + 0.65 * a)
            cr.move_to(*pts[0])
            for p in pts[1:]:
                cr.line_to(*p)
            cr.stroke()
            (xa, ya), (xb, yb) = pts[-2], pts[-1]              # the arrow head, and the two pins
            ang = math.atan2(yb - ya, xb - xa)
            cr.move_to(xb, yb)
            cr.line_to(xb - 9 * math.cos(ang - 0.45), yb - 9 * math.sin(ang - 0.45))
            cr.line_to(xb - 9 * math.cos(ang + 0.45), yb - 9 * math.sin(ang + 0.45))
            cr.close_path()
            cr.fill()
            cr.set_source_rgb(0.75, 0.75, 0.7)
            for px, py in (pts[0], pts[-1]):
                cr.rectangle(px - 3, py - 3, 6, 6)
            cr.fill()
            if label:
                (x0, y0), (x1, y1) = pts[len(pts) // 2 - 1], pts[len(pts) // 2]
                cr.set_font_size(10)
                cr.set_source_rgba(col[0], col[1], col[2], 0.9)
                cr.move_to((x0 + x1) / 2 + 4, (y0 + y1) / 2 - 4)
                cr.show_text(label)
        # chips
        for n, (titre, sous, x, y, w, h, col, _d) in PUCES.items():
            self._arrondi(cr, x, y, w, h, 8)
            cr.set_source_rgb(col[0] * 0.28, col[1] * 0.28, col[2] * 0.28)
            cr.fill_preserve()
            cr.set_source_rgb(*col) if n != self.selection else cr.set_source_rgb(1, 1, 1)
            cr.set_line_width(1.6 if n != self.selection else 2.4)
            cr.stroke()
            cr.arc(x + 10, y + 10, 3, 0, 2 * math.pi)           # pin 1 mark
            cr.fill()
            cr.set_source_rgb(0.95, 0.95, 0.97)
            cr.set_font_size(13)
            cr.move_to(x + 20, y + 17)
            cr.show_text(titre)
            cr.set_source_rgb(0.62, 0.66, 0.72)
            cr.set_font_size(10)
            cr.move_to(x + 20, y + 31)
            cr.show_text(sous)
        # registers
        for cle, _p, label, bits, _fils, fmt, adr in REGISTRES:
            x, y, w = self.pos[cle]
            e = self.eclat.get(cle, 0.0)
            v = self.montre.get(cle)
            cr.rectangle(x, y, w, 17)
            cr.set_source_rgb(0.03 + 0.5 * e, 0.04 + 0.45 * e, 0.05 + 0.1 * e)
            cr.fill_preserve()
            cr.set_source_rgb(0.25 + 0.7 * e, 0.3 + 0.6 * e, 0.34)
            cr.set_line_width(1)
            cr.stroke()
            cr.set_font_size(10)
            large = w >= 250
            if large and adr:                                   # the address: ARM side · DSP side
                cr.select_font_face("monospace")
                cr.set_font_size(8.5)
                cr.set_source_rgb(0.42, 0.62, 0.72)
                cr.move_to(x + 4, y + 12)
                cr.show_text(adr)
                cr.select_font_face("sans")
                cr.set_font_size(10)
            cr.set_source_rgb(0.7, 0.74, 0.8)
            cr.move_to(x + (104 if large else 4), y + 12)
            cr.show_text(label)
            cr.select_font_face("monospace")
            t = _texte(v, fmt)
            ext = cr.text_extents(t)
            cr.set_source_rgb(1.0, 0.95, 0.6) if e > 0.05 else cr.set_source_rgb(0.9, 0.93, 0.96)
            cr.move_to(x + w - ext.width - 5, y + 12)
            cr.show_text(t)
            cr.select_font_face("sans")
            if v is not None and w >= 200:                      # the bits, under the value
                n = min(bits, 16)
                for b in range(n):
                    cr.rectangle(x + w - 5 - 4 * (b + 1), y + 14, 3, 2)
                    if (v >> b) & 1:
                        cr.set_source_rgb(1.0, 0.85, 0.3)
                    else:
                        cr.set_source_rgb(0.18, 0.2, 0.24)
                    cr.fill()
        # the values on their way: square waves along the wires
        for _cle, d, total, pts, col, bits, _arrive in self.electrons:
            haut, bas = [], []
            for k, bit in enumerate(bits):
                s1, s0 = d - k * PAS_BIT, d - (k + 1) * PAS_BIT       # this bit, head first
                if s0 >= total or s1 <= 0:
                    continue
                s0, s1 = max(0.0, s0), min(total, s1)
                n = max(1, int((s1 - s0) / 3))
                for q in range(n, -1, -1):                              # from the head to the tail
                    x, y, nx, ny = sur_chemin(pts, s0 + (s1 - s0) * q / n)
                    bas.append((x, y))
                    haut.append((x + nx * AMP_BIT * bit, y + ny * AMP_BIT * bit))
            if not haut:
                continue
            cr.set_line_width(5.0)
            cr.set_source_rgba(col[0], col[1], col[2], 0.22)            # halo
            cr.move_to(*haut[0])
            for pt in haut[1:]:
                cr.line_to(*pt)
            cr.stroke()
            cr.set_line_width(1.8)
            cr.set_source_rgb(1.0, 0.97, 0.75)
            cr.move_to(*haut[0])
            for pt in haut[1:]:
                cr.line_to(*pt)
            cr.stroke()
        return False


class Page(Gtk.Box):
    """The schematic, its bar and the table of addresses: a widget, for the window below and
    for the page « Puces » of osmo-gtk. Nothing is read while it is not shown."""

    def __init__(self, instance=1, racine=None):
        """racine(argv, ligne, fin): runs argv as root, each line of output to ligne(txt), fin(rc)
        at the end (osmo-gtk's root helper); used when the QEMU monitor is root's."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.sources = Sources(instance)
        self.racine, self.sonde_active, self.bloc = racine, False, []
        GLib.timeout_add(1000, self._sonde)
        b = self
        barre = Gtk.Box(spacing=8)
        barre.set_border_width(6)
        b.pack_start(barre, False, False, 0)
        self.schema = Schema(self.sources, self._choisi)
        p = Gtk.ToggleButton(label="Pause")
        p.connect("toggled", lambda w: setattr(self.schema, "pause", w.get_active()))
        barre.pack_start(p, False, False, 0)
        barre.pack_start(Gtk.Label(label="Vitesse des electrons"), False, False, 0)
        s = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.1, 4.0, 0.1)
        s.set_value(1.0)
        s.set_size_request(220, -1)
        s.connect("value-changed", lambda w: setattr(self.schema, "vitesse", w.get_value()))
        barre.pack_start(s, False, False, 0)
        self.l_etat = Gtk.Label(xalign=1)
        barre.pack_end(self.l_etat, False, False, 0)
        volet = Gtk.Paned()
        b.pack_start(volet, True, True, 0)
        volet.pack1(self.schema, True, False)
        self.liste = Gtk.ListStore(str, str, str)
        vue = Gtk.TreeView(model=self.liste)
        for i, nom in enumerate(("Adresse (ARM · DSP)", "Nom", "Valeur")):
            c = Gtk.TreeViewColumn(nom, Gtk.CellRendererText(family="monospace", scale=0.9), text=i)
            c.set_resizable(True)
            vue.append_column(c)
        d = Gtk.ScrolledWindow()
        d.set_size_request(400, -1)
        d.add(vue)
        volet.pack2(d, False, False)
        self.puce = "api"
        self.schema.selection = "api"
        self.l_aide = Gtk.Label(xalign=0, wrap=True)
        self.l_aide.set_margin_start(10)
        self.l_aide.set_margin_end(10)
        self.l_aide.set_margin_top(6)
        self.l_aide.set_margin_bottom(8)
        self.l_aide.set_text("Cliquer une puce : ce qu elle fait, et toutes ses adresses a droite. Un registre qui change "
                             "recoit ses electrons de la puce qui a produit la valeur ; il prend sa nouvelle valeur "
                             "quand ils arrivent.")
        b.pack_start(self.l_aide, False, False, 0)
        GLib.timeout_add(500, self._etat)
        GLib.timeout_add(300, self._table)
        self.connect("map", lambda *_: setattr(self.sources, "actif", True))
        self.connect("unmap", lambda *_: setattr(self.sources, "actif", False))

    def _sonde(self):
        s = self.sources
        if (self.racine and not self.sonde_active and self.get_mapped() and os.path.exists(s.moniteur)
                and not os.access(s.moniteur, os.W_OK) and time.time() - s.sonde_t > 1.5):
            self.sonde_active = True
            self.racine(["/usr/bin/python3", os.path.realpath(__file__), "--sonde", s.moniteur], self._sonde_ligne,
                        lambda *_: setattr(self, "sonde_active", False))
        return True

    def _sonde_ligne(self, txt):
        for l in txt.split("\n"):
            if l.startswith("@@FIN"):
                self.sources.analyser("\n".join(self.bloc))
                self.bloc = []
            elif l and not l.startswith(("@@", "[fin")):
                self.bloc.append(l)
        return False

    def _etat(self):
        if self.get_mapped():
            self.l_etat.set_text("%s  ·  %d electrons" % (self.sources.etat, len(self.schema.electrons)))
        return True

    def _table(self):
        if not self.get_mapped():
            return True
        lignes = table(self.sources, self.puce)
        if len(lignes) != len(self.liste):
            self.liste.clear()
            for l in lignes:
                self.liste.append(list(l))
        else:
            for it, l in zip(self.liste, lignes):
                if tuple(it) != tuple(l):
                    it[0], it[1], it[2] = l
        return True

    def _choisi(self, n):
        self.puce = n
        titre, sous, *_reste, aide = PUCES[n]
        self.l_aide.set_markup("<b>%s</b>%s\n%s" % (GLib.markup_escape_text(titre),
                                                   GLib.markup_escape_text(" - " + sous if sous else ""),
                                                   GLib.markup_escape_text(aide)))


class Fenetre(Gtk.Window):
    def __init__(self, instance):
        super().__init__(title="IC - les puces du telephone (instance %d)" % instance)
        self.set_default_size(1880, 1000)
        self.add(Page(instance))
        self.connect("destroy", Gtk.main_quit)


def main():
    ap = argparse.ArgumentParser(description="Les puces du telephone Calypso et leurs registres, en direct.")
    ap.add_argument("--instance", type=int, default=1, help="1 : le banc (defaut) ; 4 : le firmware seul ; ...")
    ap.add_argument("--sonde", metavar="SOCKET", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.sonde:
        sonde(a.sonde)
        return
    Fenetre(a.instance).show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
