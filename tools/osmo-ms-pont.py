#!/usr/bin/python3
# osmo-ms-pont.py - CONSTELLATION: THE BENCH IN ONE WINDOW, FROM ITS AIR. It
# STARTS the bench (or the chain alone), SHOWS its air (constellation, I/Q),
# its core network, its mobile, and INSTALLS it.
#
#   osmo-gtk / constellation / iq-visual / osmo-ms-pont   the same window (links;
#                                data/desktop/osmo-gtk.desktop, pinned in the dock)
#   osmo-gtk --onglet Kconfig    opens on a page, named by its identifier (Air, Core,
#                                L23, Journaux, Kconfig, Tests, Mobile, Reseau,
#                                Telephones, Trunk SIP, Notebooks, Wiki, Infos,
#                                Installation, Etat, Trames, FFT, Puces, Network
#                                Monitor) or by the name the column shows
#                                ("Coeur de reseau", "Vue d ensemble"...)
#   osmo-ms-pont                 the window; "Demarrer le banc" starts the bench
#   osmo-ms-pont --demo          the window fed with random bursts (no chain)
#   OSMO_MS_PONT_PORT=6790       UDP port of the air (copy of the bridge)
#
# THE LAYOUT (2026-12-04; the look is tools/osmo_gtk_style.py, the column
# tools/osmo_gtk_nav.py). Three fixed bands around the page:
#   - on top, THE BAR OF THE BENCH: "Demarrer le banc", "Arreter", then one button
#     that says the settings of the next start ("osmocom · ROM · A5/1") and opens
#     them (phone of the bench, vocoder, ciphering) with the other starts (for
#     Magnetite, the chain alone and its stop); the state of each process of the
#     chain; the last line the window's commands wrote; the root state;
#   - on the left, THE PAGES, grouped by what one comes to do: Radio (Air,
#     Spectres, Trames), Reseau (Coeur de reseau, WAN et LoRa, Trunk SIP), Mobiles
#     emules (Telephones emules, Couche 2/3, Puces du telephone), Vrais telephones
#     (Invitations et comptes, Network Monitor), Banc (Vue d ensemble, Machine et
#     services, Journaux), Construire (Configuration, Installation, Tests),
#     Documentation (Wiki, Notebooks);
#   - at the bottom, the 8 timeslots of the cell.
# Every page has the same frame: a title line (name, what it is for), one margin,
# its row of controls first, and it scrolls on its own. The window is dark: the
# plots, logs, consoles and schematics share one instrument surface.
#
# THE FULL START. "Demarrer le banc" runs launch.sh --service, as the
# launcher's "run standalone": osmo-banc.service brings up the whole bench
# (core network, chain, mobile, bridge; pont_dsp.py copies its bursts to udp
# 6790 by itself). "Arreter" stops osmo-banc.service, then runs run.sh --stop
# (for a chain started alone). "Demarrer la chaine seule" keeps the
# former start, below.
#
# THE CHAIN ALONE. "Demarrer la chaine seule" executes the steps of c54x_exe/run.sh WITHOUT the
# mobile (no layer 2/3): 1. c54x_exe --arm (the C54x DSP, TI mask-ROM),
# b. the noise injector (only if BRUIT_MODE is set), 2. qosmo (the ARM +
# osmocom-bb layer 1), 3. osmocon (romload, L1CTL relay), 5. pont_dsp.py
# (PONT=1, the bridge: BTS bursts -> DSP; it does not need the mobile).
# The state of each process is read from the
# pid files of RUNDIR (/tmp/c54x-pont), as ./run.sh --status does. run.sh
# needs root (SCHED_FIFO, taskset, /dev/shm): started as a user, the window
# asks for the root password ONCE (pkexec, see HELPER) and runs every root
# action through that one helper.
#
# ITS AIR. The bridge it launched is given one more copy port
# (PONT_DSP_COPIES = "6762 <port>", pont/trx.py): every downlink burst it
# hands to the DSP, and every uplink burst it sends to the BTS (marked 0xA5),
# also arrives here: tn, fn (big endian), rssi, marker, then the 148 bits.
# The window rebuilds the I/Q the DSP receives with THE SAME modulator as the
# BSP (qosmo calypso_gmsk.c: GMSK BT 0.3, 1 sample per symbol at instant 0.5,
# widening a = 0.3, calypso_bsp.c nb_moduler), adds white noise at the SNR of
# the bench (CALYPSO_BSP_SNR_DB of the running c54x_exe, else the slider), then
# receives it like a demodulator: derotation by j^-k, channel estimate on the
# training sequence (least squares), and shows:
#   - the constellation (derotated, normalised by the channel: two clouds at
#     +-1, stretched by the GMSK intersymbol interference), DL or UL;
#   - the eye diagram (real part, 8 samples per symbol);
#   - the I/Q of the last burst of EACH direction, both from the middle line:
#     the MS (uplink) above, drawn upwards, the BTS (downlink) below, drawn
#     downwards; training sequence highlighted;
#   - the correlation with the training sequence (lag -> TOA);
#   - the TDMA grid: 8 timeslots x the 51 frames of the multiframe, coloured by
#     burst type (FB, SB, NB per TSC, access burst, other);
#   - SNR and EVM measured on the training sequence, bursts per second.
# A burst seen here is the bridge's burst; its I/Q is MODELLED, not read in the
# DSP memory (the C54x DARAM is not exported).
#
# THE TABS: Air, Core, L23, Journaux (the logs: dsp, qemu, osmocon, mobile,
# pont, vsp, gdb...; the ARM <-> DSP mailbox, CALYPSO_MAILBOX=1; each Osmocom
# daemon, its file or its journal; osmo-banc, osmo-lte), Kconfig (start.sh --configure and make menuconfig,
# the kernel menu in GTK, kconfiglib), Tests (DSP replay, ROM, TOA, TCH/H;
# $GSM_ROOT/tests: banc-max and each of its rungs, pytest; TTCN-3 suites through
# scripts/ttcn.sh; checks/*), Notebooks (wiki/*.ipynb, runnable cell by cell), Wiki (README,
# wiki/*.md, c54x_exe docs), Infos (machine, isolation, DSP budget, chain,
# services, ports, radio plan, versions), Installation.
# "Mobile" (also --onglet Firmware, the tab merged into it): one more emulated phone on
# the air of the running bench. ONE launcher: the phone model and the firmware, picked in
# two lists read from $GSM_ROOT/firmware/board and the FreeCalypso Magnetite images
# (tools/osmo-firmware-seul.sh liste), the instance, the layer-2/3 program (mobile,
# ccch_scan... over a layer1: tools/osmo-ms-ajouter.sh; "aucun": the firmware alone, as
# banc-rssi: tools/osmo-firmware-seul.sh) and the vocoder (ROM by default for a mobile on
# a layer1, gapk by default for Magnetite, greyed when nothing speaks); "Ajouter un
# telephone" (one more phone with its own SIM); the phone shown with its live screen and,
# next to it, the log picked in "Journal": osmocon (the firmware) or the layer 2/3;
# Magnetite installed from there (addition.sh --magnetite).
# "Installation" (last): the steps of install.sh (--list), their
# state (--check), and buttons: check, install the selected step (--only),
# reinstall it (--only --reinstall), simulate everything (--dry-run), install
# everything; as root through the window's helper, the output in the tab.
# "Air": the plots above. "Core": the network daemons (HLR, MSC,
# BSC, STP, MGW, SGSN, GGSN, PCU, BTS, SIP; same list and VTY ports as
# tools/conky-osmo-status.sh core), their state, a VTY console on the one
# selected and its log: OSMO_CORE_LOGS/<daemon>.log (default /var/log/osmocom)
# when readable, else its systemd journal (journalctl -u, group adm). "L23": the osmocom-bb mobile
# (layer 2/3, step 4 of run.sh, which "Demarrer la chaine" leaves out): start
# it on the running chain, stop it, its log ($RUNDIR/mobile.log) and its VTY
# (the bind port of $MOBILE_CFG, default 4247).
import argparse
import collections
import glob
import json
import math
import os
import random
import re
import shlex
import shutil
import signal
import socket
import struct
import subprocess
import sys
import threading
import time

import numpy as np

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango  # noqa: E402

# the navigation (left column of pages, in groups that fold; sections that fold inside a
# page) and the page "Trames" (the web console drawn in GTK): tools/osmo_gtk_*.py, next to
# this file - found through the real path, since osmo-gtk is a symbolic link to it
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import osmo_gtk_style as style  # noqa: E402
from osmo_gtk_nav import NavOnglets, SectionRepliable, section  # noqa: E402
from osmo_gtk_trames import PageTrames  # noqa: E402
from osmo_gtk_fft import PageFft  # noqa: E402
import importlib.util  # noqa: E402
_ic = importlib.util.spec_from_file_location("ic_gtk", os.path.join(os.path.dirname(os.path.realpath(__file__)), "IC-gtk.py"))
ic_gtk = importlib.util.module_from_spec(_ic)
_ic.loader.exec_module(ic_gtk)       # tools/IC-gtk.py: the chips of the phone (page "Puces")

GSM_ROOT = os.environ.get("GSM_ROOT", "/opt/GSM")
RUN_SH = os.environ.get("RUN_SH", os.path.join(GSM_ROOT, "c54x_exe", "run.sh"))
RUNDIR = os.environ.get("RUNDIR", "/tmp/c54x-pont")
PORT = int(os.environ.get("OSMO_MS_PONT_PORT", "6790"))
ETAPES = ("dsp", "qemu", "osmocon", "mobile", "pont")
REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
INSTALL_SH = os.path.join(REPO, "install.sh")
# the Mobile tab: a firmware alone in an instance (4 by default, as banc-rssi), and Magnetite
FW_SEUL = os.path.join(REPO, "tools", "osmo-firmware-seul.sh")
A5_SH = os.path.join(REPO, "tools", "osmo-chiffrement.sh")
FW_INSTANCE = 4
MS_AJOUTER = os.path.join(REPO, "tools", "osmo-ms-ajouter.sh")   # tab "Mobile": one more phone on the air
WG_SH = os.path.join(REPO, "tools", "osmo-wg.sh")                # tab "Reseau": the WAN tunnel
BANC_ARGS = os.path.join(REPO, "tools", "osmo-banc-args.sh")     # ... and the WAN / LoRa start options of the bench
C123_GTK = os.path.join(REPO, "tools", "osmo-c123-gtk.py")
# display names of the osmocom-bb boards (the LIST of boards is read from the disk; a board
# missing here is shown under its directory name)
FW_MODELES = {"magnetite": "FreeCalypso Magnetite (vrai firmware TI du Motorola C139)",
              "compal_e88": "Motorola C115/C117/C118/C121/C123", "compal_e86": "Motorola C139/C140",
              "compal_e99": "Motorola C155", "gta0x": "Openmoko GTA01/GTA02", "pirelli_dpl10": "Pirelli DP-L10",
              "se_j100": "Sony Ericsson J100i", "fcdev3b": "FreeCalypso FCDEV3B", "gtm900b": "Huawei GTM900-B",
              "mt62xx": "MediaTek MT62xx"}
MG_SH = os.path.join(REPO, "scripts", "magnetite-c139.sh")
MG_IMG = os.path.join(GSM_ROOT, "firmware", "magnetite", "c139-flash.img")
MG_PID = "/dev/shm/magnetite/qemu.pid"
# its OWN screen and keypad: the defaults of magnetite-c139.sh (/dev/shm/calypso_lcd,
# /tmp/calypso_keys.sock) are those of instance 1 of the bench, which may be running
MG_ENV = {"CALYPSO_LCD_SHM": "/dev/shm/calypso_lcd_magnetite", "CALYPSO_KEYS_SOCK": "/tmp/calypso_keys_magnetite.sock"}
CORE_LOGS = os.environ.get("OSMO_CORE_LOGS", "/var/log/osmocom")
# name, process (comm, 15 characters at most for pgrep -x), VTY port (0: none)
CORE = (("HLR", "osmo-hlr", 4258), ("MSC", "osmo-msc", 4254), ("BSC", "osmo-bsc", 4242),
        ("STP", "osmo-stp", 4239), ("MGW", "osmo-mgw", 4243), ("SGSN", "osmo-sgsn", 4245),
        ("GGSN", "osmo-ggsn", 4260), ("PCU", "osmo-pcu", 4240), ("BTS", "osmo-bts-trx", 4241),
        ("SIP", "osmo-sip-connector", 4256), ("SMSC", "proto-smsc-daemon", 0), ("PBX", "asterisk", 0))

# ── GSM: training sequences (3GPP TS 45.002 5.2) ─────────────────────────────
TSC = [
    "00100101110000100010010111", "00101101110111100010110111",
    "01000011101110100100001110", "01000111101101000100011110",
    "00011010111001000001101011", "01001110101100000100111010",
    "10100111110110001010011111", "11101111000100101110111100",
]
SB_TRAIN = "1011100101100010000001000000111100101101010001010111011000011011"
AB_TRAIN = "01001011011111111001100110101010001111000"
TSC_B = [bytes(int(c) for c in t) for t in TSC]
SB_B = bytes(int(c) for c in SB_TRAIN)
AB_B = bytes(int(c) for c in AB_TRAIN)


def classer(bits):
    """(type, tsc, first bit of the training, its length): FB, SB, NB, AB, ?"""
    if not any(bits[3:145]):
        return "FB", None, 0, 0
    if bits[42:106] == SB_B:
        return "SB", None, 42, 64
    t = bits[61:87]
    for i, ref in enumerate(TSC_B):
        if t == ref:
            return "NB", i, 61, 26
    if bits[8:49] == AB_B:
        return "AB", None, 8, 41
    return "?", None, 0, 0


# ── the modulator of the BSP (qosmo calypso_gmsk.c) ──────────────────────────
OS = 8
_K = 2.0 * math.pi * 0.3 / math.sqrt(math.log(2.0))
_Q = lambda x: 0.5 * math.erfc(x / math.sqrt(2.0))  # noqa: E731
_TG = np.arange(3 * OS) / OS - 1.5 + 0.5 / OS
_G = np.array([_Q(_K * (t - 0.5)) - _Q(_K * (t + 0.5)) for t in _TG])
_G /= _G.sum()


def moduler(bits):
    """(1 sample/symbol at instant 0.5 as the BSP, oversampled trajectory)"""
    b = np.frombuffer(bits, dtype=np.uint8) & 1
    prev = np.concatenate(([1], b[:-1]))
    a = 1.0 - 2.0 * (b ^ prev)
    x = np.zeros(len(b) * OS)
    x[::OS] = a
    ph = (np.pi / 2) * np.cumsum(np.convolve(x, _G))
    w = np.exp(1j * ph)
    m = (np.arange(len(b)) + 2) * OS - 1
    return w[m], w[OS:OS + len(b) * OS]


def elargir(s, a=0.3):
    y = s.copy()
    y[1:] += a * s[:-1]
    y[:-1] += a * s[1:]
    return y / (1 + 2 * a)


# Derotation: the BSP samples symbol k at t = k + 0.5 (index (k+2)*OS-1 of the
# trajectory), where the GMSK phase is pi/2 (k+1) away from a +-1 point.
ROT = np.exp(-1j * np.pi / 2 * (np.arange(148) + 1))
ROT_OS = np.exp(-1j * np.pi / 2 * (np.arange(148 * OS) + 1) / OS)


def recevoir(bits, snr_db, rng):
    """Model + receiver of one burst -> dict, or None for an FB / unknown burst."""
    typ, tsc, t0, tl = classer(bits)
    s1, w = moduler(bits)
    s1 = elargir(s1)
    if snr_db is not None:
        sig = 10 ** (-snr_db / 20.0) / math.sqrt(2)
        s1 = s1 + sig * (rng.standard_normal(148) + 1j * rng.standard_normal(148))
        w = w + sig * (rng.standard_normal(w.size) + 1j * rng.standard_normal(w.size)) * 0.6
    d = s1 * ROT
    out = {"type": typ, "tsc": tsc, "t0": t0, "tl": tl, "iq": s1, "os": w * ROT_OS[:w.size]}
    if tl == 0:
        return out
    ref, _ = moduler(bits)                       # what the receiver knows: the training bits
    ref = elargir(ref) * ROT
    r = ref[t0:t0 + tl]
    y = d[t0:t0 + tl]
    h = np.vdot(r, y) / np.vdot(r, r)
    if abs(h) < 1e-9:
        return out
    z = d / h
    err = z[t0:t0 + tl] - r
    p_err = float(np.mean(np.abs(err) ** 2))
    out["const"] = z
    out["snr"] = 10 * math.log10(float(np.mean(np.abs(r) ** 2)) / p_err) if p_err > 1e-12 else 99.0
    out["evm"] = 100.0 * math.sqrt(p_err / float(np.mean(np.abs(r) ** 2)))
    lags = range(-6, 7)
    out["corr"] = [abs(np.vdot(r, d[t0 + l:t0 + l + tl])) / tl if 0 <= t0 + l and t0 + l + tl <= 148 else 0.0
                   for l in lags]
    return out


# ── the chain ────────────────────────────────────────────────────────────────
def pid_de(n):
    """Pid of step n if it lives. The chain runs as ROOT and this window as the
    desktop user: kill(pid, 0) then fails with EPERM, which means "it exists"."""
    try:
        with open(os.path.join(RUNDIR, n + ".pid")) as f:
            p = int(f.read().strip())
    except (OSError, ValueError):
        return None
    try:
        os.kill(p, 0)
    except PermissionError:
        return p
    except OSError:
        return None
    return p


def snr_du_banc():
    p = pid_de("dsp")
    if not p:
        return None
    try:
        with open("/proc/%d/environ" % p, "rb") as f:
            for kv in f.read().split(b"\0"):
                if kv.startswith(b"CALYPSO_BSP_SNR_DB="):
                    return float(kv.split(b"=", 1)[1])
    except (OSError, ValueError):
        pass
    return None


def commande_chaine(args, brut=None):
    """argv + env: args = [] runs steps 1, b, 2, 3, 5 (no mobile), else run.sh <args>;
    brut: that argv as is (as root, like run.sh)."""
    env = {"PONT": "1", "PONT_DSP_COPIES": "6762 %d" % PORT}
    if brut:
        base = list(brut)
    elif args:
        base = ["bash", RUN_SH] + args
    else:
        r = RUN_SH.replace("'", "")
        base = ["bash", "-c", "set -e; for e in 1 b 2 3 5; do bash '%s' --step $e; done" % r]
    return base, env


# ── ONE privilege elevation for the whole window ─────────────────────────────
# Started as the desktop user, the window asks for the root password ONCE
# (pkexec, at start or at the first root action): pkexec runs ONE helper,
# HELPER below, which then runs every root action of the window - chain, full
# start, stop, mobile, install.sh, tests, Kconfig save, the notebook kernel -
# and streams their output back. Protocol on its stdin/stdout, one JSON per
# line: {"id", "argv", "env", "cwd", "stdin"} starts a job, {"id", "in"} feeds
# its stdin, {"id", "signal"} signals its process group; back come {"id", "l"}
# (an output line) and {"id", "rc"} (the end). Jobs run in their own session:
# closing the window does not stop a bench it started. Only this window's own
# pipe reaches the helper.
HELPER = r'''
import json, os, subprocess, sys, threading
verrou = threading.Lock()
jobs, attente = {}, {}


def envoyer(d):
    with verrou:
        sys.stdout.write(json.dumps(d) + "\n")
        sys.stdout.flush()


def tache(j, argv, env, cwd, entree):
    try:
        p = subprocess.Popen(argv, env=env, cwd=cwd or "/", stdin=subprocess.PIPE if entree else subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    except OSError as e:
        envoyer({"id": j, "l": "echec : %s\n" % e})
        envoyer({"id": j, "rc": 127})
        return
    with verrou:
        jobs[j] = p
        for t in attente.pop(j, []):
            try:
                p.stdin.write(t.encode())
                p.stdin.flush()
            except OSError:
                pass
    for b in iter(p.stdout.readline, b""):
        envoyer({"id": j, "l": b.decode("utf-8", "replace")})
    rc = p.wait()
    with verrou:
        jobs.pop(j, None)
    envoyer({"id": j, "rc": rc})


base = dict(os.environ)
base["PATH"] = base.get("PATH") or "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
base.setdefault("HOME", "/root")
envoyer({"pret": os.geteuid()})
for ligne in sys.stdin:
    try:
        m = json.loads(ligne)
    except ValueError:
        continue
    j = m.get("id")
    if "argv" in m:
        env = dict(base)
        env.update(m.get("env") or {})
        threading.Thread(target=tache, args=(j, m["argv"], env, m.get("cwd"), m.get("stdin")), daemon=True).start()
    elif "in" in m:
        with verrou:
            p = jobs.get(j)
            if p is None:
                attente.setdefault(j, []).append(m["in"])
                continue
        try:
            p.stdin.write(m["in"].encode())
            p.stdin.flush()
        except OSError:
            pass
    elif "signal" in m:
        with verrou:
            p = jobs.get(j)
        if p:
            try:
                os.killpg(p.pid, m["signal"])
            except OSError:
                pass
'''


class Racine:
    """The root helper, seen from the window (see HELPER)."""

    def __init__(self):
        self.p = None
        self.ok = os.geteuid() == 0
        self.cb = {}
        self.n = 0
        self.lock = threading.Lock()
        self.debut = threading.Lock()
        self.pret = threading.Event()

    def disponible(self):
        return os.geteuid() == 0 or (self.ok and self.p is not None and self.p.poll() is None)

    def demarrer(self):
        """BLOCKING (call it from a thread): the pkexec password, once. True when root is there."""
        with self.debut:
            if self.disponible():
                return True
            pk = shutil.which("pkexec")
            if not pk:
                return False
            self.ok = False
            self.pret.clear()
            try:
                p = subprocess.Popen([pk, "/usr/bin/python3", "-u", "-c", HELPER], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            except OSError:
                return False
            self.p = p
            threading.Thread(target=self._lire, args=(p,), daemon=True).start()
            self.pret.wait(900)
            return self.ok

    def _lire(self, p):
        for b in p.stdout:
            try:
                m = json.loads(b)
            except ValueError:
                continue
            if "pret" in m:
                self.ok = m["pret"] == 0
                self.pret.set()
                continue
            c = self.cb.get(m.get("id"))
            if not c:
                continue
            if "l" in m:
                c[0](m["l"])
            elif "rc" in m:
                self.cb.pop(m["id"], None)
                c[1](m["rc"])
        self.ok = False                 # refused, or the helper is gone
        self.pret.set()
        for c in list(self.cb.values()):
            c[1](126)
        self.cb.clear()

    def _envoyer(self, d):
        with self.lock:
            self.p.stdin.write((json.dumps(d) + "\n").encode())
            self.p.stdin.flush()

    def lancer(self, argv, env, cwd, ligne, fin, stdin=False):
        with self.lock:
            self.n += 1
            j = self.n
        self.cb[j] = (ligne, fin)
        try:
            self._envoyer({"id": j, "argv": list(argv), "env": env, "cwd": cwd, "stdin": stdin})
        except (OSError, ValueError):
            self.cb.pop(j, None)
            fin(126)
        return Distant(self, j)


class Distant:
    """A job of the root helper."""

    def __init__(self, r, j):
        self.r, self.j = r, j

    def ecrire(self, t):
        self.r._envoyer({"id": self.j, "in": t})

    def signal(self, sig):
        try:
            self.r._envoyer({"id": self.j, "signal": int(sig)})
        except (OSError, ValueError):
            pass


class Local:
    """A job run directly (window already root, or no root needed)."""

    def __init__(self, p):
        self.p = p

    def ecrire(self, t):
        self.p.stdin.write(t.encode())
        self.p.stdin.flush()

    def signal(self, sig):
        try:
            os.killpg(self.p.pid, sig)
        except OSError:
            pass


def executer(racine, argv, env, cwd, ligne, fin, root=False, stdin=False):
    """Runs argv, as root through `racine` when asked (and the window is not root). ligne(text) per
    output line, fin(rc) at the end, both from a thread. BLOCKING the first time (password): call it
    from a thread. Returns a handle (.ecrire, .signal) or None."""
    if root and os.geteuid() != 0:
        if not racine.demarrer():
            ligne("root refuse (mot de passe) ou pkexec absent : action non lancee\n")
            fin(126)
            return None
        return racine.lancer(argv, env, cwd, ligne, fin, stdin)
    try:
        p = subprocess.Popen(argv, env=dict(os.environ, **env), cwd=cwd, stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    except OSError as e:
        ligne("echec : %s\n" % e)
        fin(127)
        return None

    def suivre():
        for b in p.stdout:
            ligne(b.decode("utf-8", "replace"))
        fin(p.wait())
    threading.Thread(target=suivre, daemon=True).start()
    return Local(p)


def port_mobile():
    cfg = os.environ.get("MOBILE_CFG", os.path.join(os.path.dirname(RUN_SH), "mobile_pont.cfg"))
    try:
        with open(cfg) as f:
            for l in f:
                m = re.match(r"\s*bind 127\.0\.0\.1 (\d+)", l)
                if m:
                    return int(m.group(1))
    except OSError:
        pass
    return 4247


# WHICH PROCESSES LIVE: ONE scan of /proc/*/comm every 2 s, in a background
# thread (about 20 ms), instead of one pgrep per daemon in the GTK loop (12
# pgrep = 0.46 s, twice every 2 s: the window stalled, and so did the desktop's
# few cpus once isoler.sh had reserved the others).
_PROCS = {"noms": set(), "parti": False}


def _veilleur_procs():
    while True:
        noms = set()
        try:
            ds = os.listdir("/proc")
        except OSError:
            ds = []
        for d in ds:
            if d.isdigit():
                try:
                    with open("/proc/%s/comm" % d) as f:
                        noms.add(f.read().strip())
                except OSError:
                    pass
        _PROCS["noms"] = noms
        time.sleep(2)


def pid_proc(nom):
    """True when a process of that name (comm, 15 characters) lives."""
    if not _PROCS["parti"]:
        _PROCS["parti"] = True
        threading.Thread(target=_veilleur_procs, daemon=True).start()
    return nom[:15] in _PROCS["noms"]


def vty(port, commandes, delai=3.0):
    """Runs the commands on the Osmocom VTY 127.0.0.1:port (after "enable"), returns the text."""
    invite = re.compile(rb"\r?\n?[\w.-]+(\([\w-]+\))?[>#] $")

    def lire(sk):
        buf = b""
        fin = time.monotonic() + delai
        while time.monotonic() < fin:
            try:
                d = sk.recv(65536)
            except socket.timeout:
                continue
            if not d:
                break
            buf += d
            if invite.search(buf):
                break
        return buf

    try:
        with socket.create_connection(("127.0.0.1", port), timeout=delai) as sk:
            sk.settimeout(0.3)
            lire(sk)
            sorties = []
            for c in ["enable"] + list(commandes):
                sk.sendall(c.encode() + b"\n")
                r = lire(sk)
                if c != "enable":
                    sorties.append(r)
            sk.sendall(b"exit\n")
    except OSError as e:
        return "VTY %d : %s\n" % (port, e)
    txt = b"".join(sorties).decode("utf-8", "replace").replace("\r", "")
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", txt)


def queue(chemin, n=300, ansi=False):
    """The last n lines of a file; ansi: keep the colour codes (the coloured log views read them)."""
    try:
        with open(chemin, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 200000))
            lignes = f.read().decode("utf-8", "replace").splitlines()[-n:]
        t = "\n".join(lignes) + "\n"
        return t if ansi else re.sub(r"\x1b\[[0-9;]*m", "", t)
    except OSError:
        return None


# ── LOG COLOURS ──────────────────────────────────────────────────────────────
# The log views (Journaux, Core, L23, Tests) are dark, like a terminal. A line
# that carries ANSI colour codes (the Osmocom log files) is shown with THEM;
# the others (journalctl, the bench, the tests) are coloured from what they
# say. colorer() runs in the worker thread: the GTK loop only inserts.
C_GRIS, C_ATTENUE, C_TEXTE = style.tm("#7f849c"), style.tm("#585b70"), style.tm("#cdd6f4")
C_ROUGE, C_JAUNE, C_VERT, C_ORANGE = style.tm("#f38ba8"), style.tm("#f9e2af"), style.tm("#a6e3a1"), style.tm("#fab387")
C_CYAN, C_BLEU, C_VIOLET, C_ROSE = style.tm("#89dceb"), style.tm("#89b4fa"), style.tm("#cba6f7"), style.tm("#f5c2e7")
_ANSI_BASE = [style.tm("#45475a"), style.tm("#f38ba8"), style.tm("#a6e3a1"), style.tm("#f9e2af"), style.tm("#89b4fa"), style.tm("#f5c2e7"), style.tm("#94e2d5"), style.tm("#bac2de"),
              style.tm("#585b70"), style.tm("#f38ba8"), style.tm("#a6e3a1"), style.tm("#f9e2af"), style.tm("#89b4fa"), style.tm("#f5c2e7"), style.tm("#94e2d5"), style.tm("#ffffff")]


def _ansi256(n):
    if n < 16:
        return _ANSI_BASE[n]
    if n < 232:
        n -= 16
        v = [0, 95, 135, 175, 215, 255]
        r, g, b = v[n // 36], v[n // 6 % 6], v[n % 6]
        # the dark cube colours (osmocom's 38;5;23) would vanish on a dark background: lightened
        if r + g + b < 200:
            r, g, b = (min(255, x + 90) for x in (r, g, b))
        return "#%02x%02x%02x" % (r, g, b)
    g = 8 + 10 * (n - 232)
    return "#%02x%02x%02x" % ((max(g, 110),) * 3)


def _ansi(ligne):
    """[(text, colour, bold)] of a line with SGR codes."""
    out, coul, gras = [], None, False
    for i, morceau in enumerate(re.split(r"\x1b\[([0-9;]*)m", ligne)):
        if i % 2 == 0:
            if morceau:
                out.append((morceau, coul, gras))
            continue
        codes = [int(c) for c in morceau.split(";") if c.isdigit()] or [0]
        k = 0
        while k < len(codes):
            c = codes[k]
            if c == 0:
                coul, gras = None, False
            elif c == 1:
                gras = True
            elif c == 22:
                gras = False
            elif 30 <= c <= 37:
                coul = _ANSI_BASE[c - 30 + (8 if gras else 0)]
            elif 90 <= c <= 97:
                coul = _ANSI_BASE[c - 90 + 8]
            elif c == 39:
                coul = None
            elif c == 38 and k + 2 < len(codes) and codes[k + 1] == 5:
                coul = _ansi256(codes[k + 2])
                k += 2
            elif c == 38 and k + 4 < len(codes) and codes[k + 1] == 2:
                coul = "#%02x%02x%02x" % tuple(codes[k + 2:k + 5])
                k += 4
            k += 1
    return out


# (regex, colour, bold), applied in order: a later rule wins on the characters it covers
_REGLES = [
    (re.compile(r"0x[0-9a-fA-F]+"), C_ATTENUE, False),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), C_BLEU, False),
    (re.compile(r"\b[\w./-]+\.(?:c|h|py|sh|cpp):\d+\b"), C_BLEU, False),
    (re.compile(r"<[0-9a-f]{4}>"), C_VIOLET, False),
    (re.compile(r"\b(?:IMSI|MSISDN|TMSI)[-=:][\w-]+|\b\d{15}\b"), C_ROSE, False),
    (re.compile(r"\bDEBUG\b"), C_GRIS, False),
    (re.compile(r"\bINFO\b"), C_VERT, False),
    (re.compile(r"\b(?:NOTICE|WARNING|WARN|warning)\b"), C_JAUNE, True),
    (re.compile(r"\b(?:Started|Starting|Reached|connected|accept\(\)ed|successful(?:ly)?|OK|ok|PASS(?:ED)?|DECODED)\b"), C_VERT, False),
    (re.compile(r"\b(?:Stopping|Stopped|Deactivated|Terminating|Scheduled restart|restart counter is at \d+|signal=\d+)"), C_ORANGE, False),
    (re.compile(r"\b(?:ERROR|FATAL|CRITICAL|Error|error|Failed|failed|FAILURE|FAILED|FAIL|Traceback|exit-code|"
                r"refused|timeout|TIMEOUT|segfault|Aborted|KO)\b|status=[1-9]\d*"), C_ROUGE, True),
    (re.compile(r"\[ OK \]|\[ +OK +\]|● ok|✓"), C_VERT, True),
    (re.compile(r"\[SKIP\]|\[ \.\. \]"), C_GRIS, False),
    (re.compile(r"\[FAIL\]|\[ KO \]|\[ECHEC\]|✗"), C_ROUGE, True),
    (re.compile(r"^\[fin, code 0\]$"), C_VERT, True),
    (re.compile(r"^\[fin, code [1-9]\d*\]$"), C_ROUGE, True),
    (re.compile(r"^\$ .*"), C_CYAN, True),
]
# a journalctl line: "nov. 23 15:06:38.566241 acer osmo-hlr[3320910]: message"
_JOURNAL = re.compile(r"^(\S+\.? \d+ \d\d:\d\d:\d\d(?:\.\d+)?) (\S+) ([^\s\[:]+)(\[\d+\])?: ")
_HORO = re.compile(r"^(?:\d{17}|\d{4}-\d\d-\d\d[ T][\d:.]+|\d\d:\d\d:\d\d(?:\.\d+)?) ")
_TALLOC = re.compile(r"full talloc report|contains +\d+ bytes in +\d+ blocks")


def _heuristique(ligne):
    n = len(ligne)
    coul = [None] * n
    gras = [False] * n

    def poser(a, b, c, g=False):
        for k in range(a, min(b, n)):
            coul[k] = c
            gras[k] = g
    debut = 0
    m = _JOURNAL.match(ligne)
    if m:
        poser(m.start(1), m.end(1), C_GRIS)
        poser(m.start(2), m.end(2), C_ATTENUE)
        poser(m.start(3), m.end(3), C_CYAN, True)
        if m.group(4):
            poser(m.start(4), m.end(4), C_ATTENUE)
        debut = m.end()
    h = _HORO.match(ligne[debut:])
    if h:
        poser(debut, debut + h.end(), C_GRIS)
    if _TALLOC.search(ligne, debut):
        poser(debut, n, C_ATTENUE)          # the memory report printed at every clean exit
    else:
        for rx, c, g in _REGLES:
            for mm in rx.finditer(ligne, debut):
                poser(mm.start(), mm.end(), c, g)
    out, k = [], 0
    while k < n:
        j = k
        while j < n and coul[j] == coul[k] and gras[j] == gras[k]:
            j += 1
        out.append((ligne[k:j], coul[k], gras[k]))
        k = j
    return out


def _vers_la_fin_tv(t):
    """Shows the end of the TextView t -- only while it follows (style.Molette: the wheel up stops it,
    the wheel back to the bottom resumes it). The end is posed again once GTK is idle: right after
    set_text the line heights are not known yet (measured: idle -> bottom, scroll_to_iter -> top)."""
    style.molette(t).bas()


def colorer(txt):
    """[(text, colour or None, bold)] for a whole text, line by line, newlines included."""
    segs = []
    for ligne in txt.split("\n"):
        segs.extend(_ansi(ligne) if "\x1b[" in ligne else _heuristique(ligne))
        segs.append(("\n", None, False))
    if segs:
        segs.pop()
    return segs


def _recouvrement_journal(avant, apres):
    """Length of the common suffix/prefix of two log snapshots, in lines."""
    if not apres:
        return 0
    # KMP: even a journal full of identical lines is handled in linear time.
    replis = [0] * len(apres)
    n = 0
    for i in range(1, len(apres)):
        while n and apres[i] != apres[n]:
            n = replis[n - 1]
        if apres[i] == apres[n]:
            n += 1
        replis[i] = n
    n = 0
    for ligne in avant:
        while n and (n == len(apres) or ligne != apres[n]):
            n = replis[n - 1]
        if ligne == apres[n]:
            n += 1
    return n


class _JournalDefilant:
    """A followed log (style.Molette: follows while its scrollbar is at the bottom, stays put while
    read higher up, follows again once the wheel is back at the bottom), whose tail is updated in
    place: the snapshot shown is kept while the user reads, the latest one waits."""
    def __init__(self, vue, inserer):
        self.vue = vue
        self.inserer = inserer
        self.buf = vue.get_buffer()
        self.m = style.molette(vue)
        self.m.sur_change = self._change
        self.source = None
        self.txt = None
        self.attente = None

    @property
    def suivre(self):
        return self.m.suivre

    def _change(self, suivre):
        # back at the bottom: what arrived meanwhile is shown at once
        if suivre and self.attente is not None:
            GLib.idle_add(lambda: (self.attente is not None and self.m.suivre and self.montrer(*self.attente), False)[1])

    def montrer(self, source, txt, segs):
        meme_source = self.txt is not None and source == self.source
        if meme_source and not self.suivre:
            # Keep even a line which has since fallen out of tail -n. Only the
            # latest unread snapshot is cached, so a pause cannot grow the view.
            self.attente = (source, txt, segs)
            return
        if not meme_source:
            self.m.suivre_a(True)   # another log: shown from its end
        self.attente = None
        if meme_source and txt == self.txt:
            return

        avant = self.txt.split("\n")[:-1] if meme_source else []
        apres = txt.split("\n")[:-1]
        gardees = len(avant) if apres[:len(avant)] == avant else _recouvrement_journal(avant, apres)
        if gardees:
            # The last (possibly incomplete) line is coloured again. Leave
            # the overlapping complete lines and all their tags in the buffer.
            self.buf.delete(self.buf.get_iter_at_line(len(avant)), self.buf.get_end_iter())
            if gardees < len(avant):
                self.buf.delete(self.buf.get_start_iter(), self.buf.get_iter_at_line(len(avant) - gardees))
            for i, (texte, _coul, _gras) in enumerate(segs):
                if texte == "\n":
                    gardees -= 1
                    if not gardees:
                        segs = segs[i + 1:]
                        break
        else:
            self.buf.delete(self.buf.get_start_iter(), self.buf.get_end_iter())
        self.inserer(self.vue, segs)
        self.source, self.txt = source, txt
        self.m.bas()


C54X = os.path.dirname(RUN_SH)
WIKI = os.path.join(REPO, "wiki")
NOTEBOOKS = sorted(os.path.join(WIKI, f) for f in (os.listdir(WIKI) if os.path.isdir(WIKI) else [])
                   if f.endswith(".ipynb"))


def _pages_wiki():
    p = [("README (osmo-operator)", os.path.join(REPO, "README.md"))]
    if os.path.isdir(WIKI):
        noms = sorted(f for f in os.listdir(WIKI) if f.endswith(".md"))
        noms.sort(key=lambda f: f != "Home.md")
        p += [(f[:-3].replace("-", " "), os.path.join(WIKI, f)) for f in noms]
    for f in ("README.md", "LAUNCH.md", "MAILBOX.md", "preuves/proof_toa_23.md"):
        p.append(("c54x_exe : " + os.path.basename(f)[:-3], os.path.join(C54X, f)))
    d = os.path.join(C54X, "docs")
    if os.path.isdir(d):
        p += [("c54x_exe : " + f[:-3], os.path.join(d, f)) for f in sorted(os.listdir(d)) if f.endswith(".md")]
    return [x for x in p if os.path.exists(x[1])]


PAGES_WIKI = _pages_wiki()


def _start_config():
    try:
        return subprocess.run(["bash", os.path.join(REPO, "tools", "start-config.sh"), "--path"], capture_output=True,
                              text=True, timeout=10).stdout.strip() or "/etc/osmocom/start.config"
    except (OSError, subprocess.TimeoutExpired):
        return "/etc/osmocom/start.config"


# title, Kconfig (relative to REPO), configuration written, generator run first
KCONFIGS = (("Demarrage du banc (start.sh --configure)", "kconfig/start/Kconfig", _start_config, "start"),
            ("Build et ISO (make menuconfig)", "Kconfig", os.path.join(REPO, ".config"), "build"))


def kc_arbre():
    """The tree the Kconfig files are read from ($srctree). The generators write
    kconfig/generated and kconfig/start/generated INSIDE the repository: on an
    installed bench the repository belongs to root and the window runs as the
    session account - "mkdir: Permission denied", then Kconfig.build "not found".
    The repository itself when it can be written; otherwise a tree of LINKS to it
    in the user's cache, where only the two generated/ directories are real."""
    if all(os.access(os.path.join(REPO, d), os.W_OK) for d in ("kconfig", "kconfig/start")):
        return REPO
    ombre = os.path.join(GLib.get_user_cache_dir(), "osmo-operator", "kconfig-src")

    def lier(src, dst):
        if os.path.islink(dst) and os.readlink(dst) == src:
            return
        if os.path.islink(dst) or os.path.isfile(dst):
            os.unlink(dst)
        if not os.path.exists(dst):
            os.symlink(src, dst)

    for d in ("kconfig/generated", "kconfig/start/generated"):
        os.makedirs(os.path.join(ombre, d), exist_ok=True)
    for rel, sauf in (("", ("kconfig",)), ("kconfig", ("start", "generated")), ("kconfig/start", ("generated",))):
        for e in os.listdir(os.path.join(REPO, rel)):
            if e not in sauf:
                lier(os.path.join(REPO, rel, e), os.path.join(ombre, rel, e))
    return ombre


def kc_generateurs(quoi, arbre):
    """The commands that write the generated Kconfig parts of `quoi` into `arbre`."""
    if quoi == "start":
        return [["bash", os.path.join(REPO, "kconfig/start/gen-start.sh"), os.path.join(arbre, "kconfig/start/generated")]]
    if arbre == REPO:
        return [["make", "-s", "kconfig-gen"]]
    g = os.path.join(arbre, "kconfig/generated")
    return [["bash", os.path.join(REPO, "kconfig/gen-features.sh"), g],
            ["bash", os.path.join(REPO, "kconfig/gen-params.sh"), "build", os.path.join(g, "Kconfig.params")]]

KC_VERROU = threading.Lock()
TESTS_DIR = os.environ.get("OSMO_TESTS", os.path.join(GSM_ROOT, "tests"))


def _barreaux():
    """The rungs of banc-max.sh (--list): name, description."""
    try:
        out = subprocess.run(["bash", os.path.join(TESTS_DIR, "banc-max.sh"), "--list"], capture_output=True,
                             text=True, timeout=20, cwd=TESTS_DIR).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [(m.group(1), m.group(2)) for m in (re.match(r"^\s{2}(\S+)\s+(.*)", l) for l in out.splitlines()) if m]


# group, name, argv, cwd, root, condition: "" (alone), "banc" (bench running), "lance" (starts the bench
# itself), "arret" (bench STOPPED: same ports), "long" (installs / compiles)
def _tests():
    T = [
        ("DSP et emulation", "Rejeu DSP : acquisition FB/SB deterministe", ["./c54x_exe", "--rejouer", "--trames", "4000"], C54X, False, ""),
        ("DSP et emulation", "ROM du DSP (verif_rom.sh)", ["bash", "verif_rom.sh"], C54X, False, ""),
        ("DSP et emulation", "TOA 23 : preuve reproduite (repro_toa.sh)", ["bash", "preuves/repro_toa.sh"], C54X, False, "long"),
        ("DSP et emulation", "TCH/H du pont contre osmo-bts (pont.tests_tchh)", ["python3", "-m", "pont.tests_tchh"], REPO, False, ""),
    ]
    bm = os.path.join(TESTS_DIR, "banc-max.sh")
    if os.path.exists(bm):
        T += [
            ("banc-max : l'echelle", "banc-max : DSP, redemarre, jusqu'au bout (defaut)", ["bash", "banc-max.sh"], TESTS_DIR, True, "lance"),
            ("banc-max : l'echelle", "banc-max --dsp : sur la pile en cours", ["bash", "banc-max.sh", "--dsp", "--continue"], TESTS_DIR, True, "banc"),
            ("banc-max : l'echelle", "banc-max --grgsm --restart : couche 1 gr-gsm", ["bash", "banc-max.sh", "--grgsm", "--restart", "--continue"], TESTS_DIR, True, "lance"),
            ("banc-max : l'echelle", "banc-max --campagne : grgsm puis dsp + rapport", ["bash", "banc-max.sh", "--campagne"], TESTS_DIR, True, "lance"),
            ("banc-max : l'echelle", "banc-max --full : 2 couches 1, 4G, multi, voix", ["bash", "banc-max.sh", "--full", "--continue"], TESTS_DIR, True, "lance"),
            ("banc-max : l'echelle", "banc-max --ms2 --data : + MS#2 et GPRS", ["bash", "banc-max.sh", "--dsp", "--continue", "--ms2", "--data"], TESTS_DIR, True, "banc"),
        ]
        for nom, desc in _barreaux():
            T.append(("banc-max : un barreau", "%s : %s" % (nom, desc[:70]), ["bash", "banc-max.sh", "--dsp", "--continue",
                      "--only=%s" % nom], TESTS_DIR, True, "banc"))
        if os.path.exists(os.path.join(TESTS_DIR, "sms-rafale.sh")):
            T.append(("banc-max : l'echelle", "sms-rafale.sh 5 : cinq SMS MO un par un", ["bash", "sms-rafale.sh", "5"], TESTS_DIR, True, "banc"))
    py = os.path.join(TESTS_DIR, "pytest")
    if os.path.isdir(py):
        # the SYSTEM python (apt python3-pytest), not the /root/.env venv that
        # run_tests.sh takes by default: the venv has no pytest
        T.append(("pytest (pile vivante)", "pytest : toute la suite (run_tests.sh)",
                  ["env", "CALYPSO_PY=/usr/bin/python3", "bash", "run_tests.sh"], py, True, "banc"))
        for f in sorted(os.listdir(py)):
            if f.startswith("test_") and f.endswith(".py"):
                T.append(("pytest (pile vivante)", "pytest %s" % f[:-3], ["/usr/bin/python3", "-m", "pytest", "-v", f], py, True, "banc"))
    if os.path.exists(os.path.join(REPO, "scripts", "ttcn.sh")):
        tt = ["bash", "scripts/ttcn.sh"]
        T += [
            ("TTCN-3 (osmo-ttcn3-hacks + TITAN)", "TTCN : installer eclipse-titan", tt + ["titan"], REPO, True, "long"),
            ("TTCN-3 (osmo-ttcn3-hacks + TITAN)", "TTCN : sources des suites", tt + ["sources"], REPO, True, "long"),
            ("TTCN-3 (osmo-ttcn3-hacks + TITAN)", "TTCN : compiler les suites", tt + ["build"], REPO, True, "long"),
        ]
        for suite in os.environ.get("TTCN_SUITES", "hlr stp mgw sip").split():
            T.append(("TTCN-3 (osmo-ttcn3-hacks + TITAN)", "TTCN : suite %s contre les binaires du banc" % suite,
                      tt + ["run", suite], REPO, True, "arret"))
        T.append(("TTCN-3 (osmo-ttcn3-hacks + TITAN)", "TTCN : toutes les suites + zip", ["bash", "-c",
                  "bash scripts/ttcn.sh run && bash scripts/ttcn.sh pack"], REPO, True, "arret"))
    if os.path.exists(os.path.join(REPO, "tools", "dsp-dump-test.sh")):
        T.append(("DSP : la ROM lue dans l'emulation", "Dump complet du DSP (compal_dsp_dump) compare a la vraie ROM, ~4 min",
                  ["bash", "tools/dsp-dump-test.sh"], REPO, True, ""))
    T += [
        ("Depot : verifications", "Verification de l'installation (install.sh --only verify)", ["bash", "install.sh", "--only", "verify"], REPO, True, ""),
        ("Depot : verifications", "Sante de chaque composant Osmocom (global_check.sh)", ["bash", "checks/global_check.sh"], REPO, True, "banc"),
        ("Depot : verifications", "Toutes les verifications (check_all.sh)", ["bash", "checks/check_all.sh"], REPO, True, "banc"),
        ("Depot : verifications", "SS7 : architecture inter-STP (ss7_check.sh)", ["bash", "checks/ss7_check.sh"], REPO, True, "banc"),
        ("Depot : verifications", "SS7 sur le WAN (wan_ss7_check.sh)", ["bash", "checks/wan_ss7_check.sh"], REPO, True, "banc"),
        ("Depot : verifications", "Resume des operateurs (operator_summary.sh)", ["bash", "checks/operator_summary.sh"], REPO, True, "banc"),
        ("Depot : verifications", "Annuaire des abonnes (annuaire.sh)", ["bash", "checks/annuaire.sh"], REPO, True, "banc"),
        ("Depot : verifications", "Diagnostic inter-STP (diag-interstp.sh)", ["bash", "checks/diag-interstp.sh"], REPO, True, "banc"),
        ("Depot : verifications", "Diagnostic STP de l'operateur (diag-stp-operator.sh)", ["bash", "checks/diag-stp-operator.sh"], REPO, True, "banc"),
        ("Depot : verifications", "Dump de toutes les VTY (vty-debug-dump.sh)", ["bash", "checks/vty-debug-dump.sh"], REPO, True, "banc"),
        ("Depot : verifications", "Console SS7 : toutes les commandes (test-console.sh)", ["bash", "navigation/test-console.sh"], REPO, True, "banc"),
        ("Depot : verifications", "Etat CS7 (scripts/check.sh)", ["bash", "scripts/check.sh"], REPO, True, "banc"),
    ]

    def present(t):
        cible = next((a for a in t[2] if a.endswith((".sh", ".py")) or a.startswith("./")), None)
        return cible is None or os.path.exists(os.path.join(t[3], cible))
    return tuple(t for t in T if present(t))


TESTS = _tests()
CONDITIONS = {"": "seul", "banc": "banc lance", "lance": "lance le banc", "arret": "banc ARRETE", "long": "installe / long"}

# the notebook kernel (see _onglet_notebooks)
NOYAU = r'''
import ast, json, os, subprocess, sys, tempfile, traceback, types
ns = {"__name__": "__main__"}


def display(*objs, **_kw):
    """IPython.display.display, for the window: an image (PIL) goes to the cell as a picture."""
    for o in objs:
        if hasattr(o, "save") and hasattr(o, "size"):
            f = tempfile.NamedTemporaryFile(prefix="constellation-", suffix=".png", delete=False)
            o.save(f, "PNG")
            f.close()
            os.chmod(f.name, 0o644)         # the kernel may be root, the window is not
            print("\x00IMG " + f.name, flush=True)
        else:
            print(o if isinstance(o, str) else repr(o), flush=True)


try:
    import IPython.display  # noqa: F401  (the real one when installed)
except ImportError:
    _ip, _ipd = types.ModuleType("IPython"), types.ModuleType("IPython.display")
    _ipd.display = display
    _ip.display = _ipd
    sys.modules["IPython"], sys.modules["IPython.display"] = _ip, _ipd
ns["display"] = display
while True:
    try:
        ligne = sys.stdin.readline()
    except KeyboardInterrupt:
        continue
    if not ligne:
        break
    m = json.loads(ligne)
    code, rc = m["code"], 0
    try:
        if code.lstrip().startswith("%%bash"):
            corps = code.lstrip().split("\n", 1)
            rc = subprocess.run(["bash", "-c", corps[1] if len(corps) > 1 else ""]).returncode
        else:
            t = ast.parse(code)
            fin = t.body.pop() if t.body and isinstance(t.body[-1], ast.Expr) else None
            exec(compile(t, "<cellule %d>" % m["id"], "exec"), ns)
            if fin is not None:
                v = eval(compile(ast.Expression(fin.value), "<cellule %d>" % m["id"], "eval"), ns)
                if v is not None:
                    display(v)
    except KeyboardInterrupt:
        print("interrompu"); rc = 130
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else 1
    except BaseException:
        traceback.print_exc(); rc = 1
    sys.stdout.flush(); sys.stderr.flush()
    print("\x00FIN %d %d" % (m["id"], rc), flush=True)
'''


def _rgba(c):
    from gi.repository import Gdk
    r = Gdk.RGBA()
    r.parse(style.t(c))
    return r


def _inline_pango(t):
    t = GLib.markup_escape_text(t)
    t = re.sub(r"`([^`]+)`", style.tm(r'<tt><span background="#2b303b" foreground="#e6e9ef">\1</span></tt>'), t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*([^*\s][^*]*)\*(?!\w)", r"<i>\1</i>", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", style.tm(r'<span foreground="#6cb0ff">\1</span>'), t)
    return t


def md_pango(src):
    """Markdown of a notebook cell -> Pango markup (headers, code, bold, lists)."""
    out, bloc = [], False
    for l in src.splitlines():
        if l.strip().startswith("```"):
            bloc = not bloc
            continue
        if bloc:
            out.append(style.tm('<tt><span background="#2b303b" foreground="#e6e9ef">%s</span></tt>') % GLib.markup_escape_text(l))
            continue
        m = re.match(r"^(#{1,6})\s+(.*)", l)
        if m:
            taille = {1: "x-large", 2: "large", 3: "medium"}.get(len(m.group(1)), "medium")
            out.append('<span size="%s"><b>%s</b></span>' % (taille, _inline_pango(m.group(2))))
        elif re.match(r"^\s*[-*]\s+", l):
            out.append("  • " + _inline_pango(re.sub(r"^\s*[-*]\s+", "", l)))
        else:
            out.append(_inline_pango(l))
    return "\n".join(out)


NB_CSS = style.tm(b"""
.nb-fond { background-color: transparent; }
.nb-md, .nb-md text { background-color: transparent; }
.nb-carte { background-color: #20242c; border: 1px solid #343a46; border-radius: 10px;
            box-shadow: 0 1px 3px rgba(27,31,36,0.12); }
.nb-carte.nb-encours { border-color: #d4a72c; box-shadow: 0 0 0 2px rgba(212,167,44,0.35); }
.nb-carte.nb-ok { border-left: 4px solid #2da44e; }
.nb-carte.nb-ko { border-left: 4px solid #cf222e; }
.nb-entete { padding: 4px 8px; }
.nb-num { font-family: "Ubuntu Mono", monospace; color: #8b94a5; }
button.nb-run { border-radius: 16px; min-width: 30px; min-height: 30px; padding: 0;
                background-image: none; background-color: #1f6feb; color: #ffffff; border: none; }
button.nb-run:hover { background-color: #388bfd; }
.nb-code, .nb-code text { background-color: #16181d; color: #d7dce5; }
.nb-code { border-radius: 6px; padding: 8px 10px; font-family: "Ubuntu Mono", monospace; }
.nb-sortie, .nb-sortie text { background-color: #101216; color: #d7dce5; }
.nb-sortie { border-radius: 6px; padding: 8px 10px; font-family: "Ubuntu Mono", monospace; }
.nb-barre { padding: 0 0 8px 0; border-bottom: 1px solid @borders; }
.nb-pastille { border-radius: 10px; padding: 2px 10px; background-color: alpha(@theme_fg_color, 0.07); }
""")

_PY_MOTS = (r"\b(?:False|None|True|and|as|assert|async|await|break|class|continue|def|del|elif|else|except|"
            r"finally|for|from|global|if|import|in|is|lambda|nonlocal|not|or|pass|raise|return|try|while|with|yield)\b")
_Q3, _A3 = '"' * 3, "'" * 3
_PY_JETONS = re.compile(
    r"(?P<com>#[^\n]*)"
    r"|(?P<chaine>[rbfRBF]{0,2}(?:" + _Q3 + r"[\s\S]*?" + _Q3 + "|" + _A3 + r"[\s\S]*?" + _A3
    + r"|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'))"
    r"|(?P<magie>^[ \t]*[!%][^\n]*)"
    r"|(?P<mot>" + _PY_MOTS + r")"
    r"|(?P<nombre>\b0[xX][0-9a-fA-F]+\b|\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)"
    r"|(?P<appel>\b[A-Za-z_]\w*(?=\())", re.M)
_PY_COUL = {"com": style.tm("#6c7086"), "chaine": style.tm("#a6e3a1"), "magie": style.tm("#f9e2af"), "mot": style.tm("#cba6f7"),
            "nombre": style.tm("#fab387"), "appel": style.tm("#89b4fa"), "var": style.tm("#f5c2e7")}
_SH_MOTS = (r"\b(?:if|then|else|elif|fi|for|in|do|done|while|until|case|esac|function|return|exit|local|export|"
            r"set|unset|source|cd|echo|printf|test|sudo|trap|shift|read|eval|exec)\b")
_SH_JETONS = re.compile(
    r"(?P<magie>^%%[^\n]*)"
    r"|(?P<com>(?:^|(?<=\s))#[^\n]*)"
    r"|(?P<chaine>\"(?:\\.|[^\"\\])*\"|'[^']*')"
    r"|(?P<var>\$\{[^}]*\}|\$[A-Za-z_]\w*|\$[0-9@#?*!$-])"
    r"|(?P<mot>" + _SH_MOTS + r")"
    r"|(?P<nombre>(?<![\w.-])\d+(?![\w.-]))", re.M)


def py_colorer(buf):
    """Syntax colours of a code cell (Python; lines starting with ! or % as shell)."""
    tt = buf.get_tag_table()
    for nom, coul in _PY_COUL.items():
        if not tt.lookup("py-" + nom):
            buf.create_tag("py-" + nom, foreground=coul,
                           **({"style": Pango.Style.ITALIC} if nom == "com" else {}))
    a, z = buf.get_start_iter(), buf.get_end_iter()
    for nom in _PY_COUL:
        buf.remove_tag_by_name("py-" + nom, a, z)
    txt = buf.get_text(a, z, False)
    jetons = _SH_JETONS if re.match(r"\s*%%(bash|sh|script)", txt) else _PY_JETONS
    for m in jetons.finditer(txt):
        buf.apply_tag_by_name("py-" + m.lastgroup, buf.get_iter_at_offset(m.start()), buf.get_iter_at_offset(m.end()))


_MD_EN_LIGNE = re.compile(
    r"`([^`]+)`"                                   # 1 code
    r"|!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)"   # 2,3 image
    r"|\[((?:[^\]\[]|\[[^\]]*\])+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)"   # 4,5 link
    r"|\*\*(.+?)\*\*|__(.+?)__"                    # 6,7 bold
    r"|~~(.+?)~~"                                  # 8 strike
    r"|(?<![\w*])\*([^*\s](?:[^*]*[^*\s])?)\*(?!\w)"   # 9 italic
    r"|(?<![\w_])_([^_\s](?:[^_]*[^_\s])?)_(?!\w)"     # 10 italic
    r"|<(https?://[^>\s]+)>"                       # 11 bare link
    r"|<img\s[^>]*?src=\"([^\"]+)\"[^>]*>"         # 12 html image
    r"|<br\s*/?>"                                  # line break
    r"|</?[a-zA-Z][^>]*>")                         # any other html tag: dropped


def md_segments(t, tags=()):
    """One line of Markdown -> [(text, tags, link, image)]: the inline marks
    interpreted, nested ones included (a link inside bold...)."""
    out, pos = [], 0
    for m in _MD_EN_LIGNE.finditer(t):
        if m.start() > pos:
            out.append((t[pos:m.start()], tags, None, None))
        pos = m.end()
        g = m.groups()
        if g[0] is not None:
            out.append((g[0], tags + ("code",), None, None))
        elif g[2] is not None:
            out.append((g[1] or "", tags, None, g[2]))
        elif g[4] is not None:
            out += [(x, tg + ("lien",), g[4], im) for x, tg, _l, im in md_segments(g[3], tags)]
        elif g[5] is not None or g[6] is not None:
            out += md_segments(g[5] if g[5] is not None else g[6], tags + ("gras",))
        elif g[7] is not None:
            out += md_segments(g[7], tags + ("barre",))
        elif g[8] is not None or g[9] is not None:
            out += md_segments(g[8] if g[8] is not None else g[9], tags + ("ital",))
        elif g[10] is not None:
            out.append((g[10], tags + ("lien",), g[10], None))
        elif g[11] is not None:
            out.append(("", tags, None, g[11]))
        elif m.group(0).lower().startswith("<br"):
            out.append(("\n", tags, None, None))
    if pos < len(t):
        out.append((t[pos:], tags, None, None))
    return out


def md_markup(t):
    """One line of Markdown -> Pango markup for a Gtk.Label (table cells):
    links are real <a href>."""
    out = []
    for txt, tags, lien, image in md_segments(t):
        if image and not txt:
            txt = "[image]"
        x = GLib.markup_escape_text(txt)
        if "code" in tags:
            x = style.tm('<tt><span background="#2b303b" foreground="#e6e9ef">%s</span></tt>') % x
        if "gras" in tags:
            x = "<b>%s</b>" % x
        if "ital" in tags:
            x = "<i>%s</i>" % x
        if "barre" in tags:
            x = "<s>%s</s>" % x
        if lien:
            x = '<a href="%s">%s</a>' % (GLib.markup_escape_text(lien), x)
        out.append(x)
    return "".join(out)


def md_tags(buf):
    """The tags md_buffer writes with (created once per buffer)."""
    if buf.get_tag_table().lookup("h1"):
        return
    mono = "Ubuntu Mono"
    buf.create_tag("h1", weight=Pango.Weight.BOLD, scale=1.7, pixels_above_lines=14, pixels_below_lines=8)
    buf.create_tag("h2", weight=Pango.Weight.BOLD, scale=1.4, pixels_above_lines=14, pixels_below_lines=6)
    buf.create_tag("h3", weight=Pango.Weight.BOLD, scale=1.18, pixels_above_lines=10, pixels_below_lines=4)
    buf.create_tag("h4", weight=Pango.Weight.BOLD, pixels_above_lines=8, pixels_below_lines=2)
    buf.create_tag("code", family=mono, background=style.tm("#2b303b"), foreground=style.tm("#e6e9ef"))
    buf.create_tag("bloc", family=mono, paragraph_background=style.tm("#20242c"), foreground=style.tm("#d7dce5"),
                   wrap_mode=Gtk.WrapMode.NONE, left_margin=28, right_margin=16)
    buf.create_tag("table", family=mono, wrap_mode=Gtk.WrapMode.NONE)
    buf.create_tag("gras", weight=Pango.Weight.BOLD)
    buf.create_tag("ital", style=Pango.Style.ITALIC)
    buf.create_tag("barre", strikethrough=True)
    buf.create_tag("lien", foreground=style.tm("#6cb0ff"), underline=Pango.Underline.SINGLE)
    buf.create_tag("cite", left_margin=34, style=Pango.Style.ITALIC, foreground=style.tm("#a9b1c0"),
                   paragraph_background=style.tm("#20242c"), pixels_above_lines=3, pixels_below_lines=3)
    buf.create_tag("regle", foreground=style.tm("#586070"), justification=Gtk.Justification.CENTER)
    buf.create_tag("para", pixels_below_lines=7)
    for k in range(4):
        buf.create_tag("puce%d" % k, left_margin=30 + 24 * k, indent=-14, pixels_below_lines=2)
    buf.create_tag("trouve", background=style.tm("#ffe066"), foreground=style.tm("#16181d"))


def md_buffer(buf, texte, vue=None, base=None, ouvrir=None):
    """Markdown page -> TextBuffer, INTERPRETED: headings, paragraphs (soft
    line breaks joined), bold/italic/strike/code, links (clickable through
    buf.md_liens: tag -> target), quotes, rules, nested and numbered lists,
    task boxes, fenced code, images (local files, shown in the page) and
    TABLES - real grids of cells when the view is given (child anchors),
    aligned text otherwise. base: directory the page's relative paths start
    from. ouvrir(target): called by a click on a link in a table cell."""
    md_tags(buf)
    buf.set_text("")
    buf.md_liens = {}
    largeur = 900

    def fin():
        return buf.get_end_iter()

    def image(src, alt):
        if re.match(r"^[a-z]+://", src):
            return False
        f = os.path.normpath(os.path.join(base or "", src.split("#")[0]))
        try:
            from gi.repository import GdkPixbuf
            pb = GdkPixbuf.Pixbuf.new_from_file(f)
            if pb.get_width() > largeur:
                pb = pb.scale_simple(largeur, int(pb.get_height() * largeur / pb.get_width()),
                                     GdkPixbuf.InterpType.BILINEAR)
            buf.insert_pixbuf(fin(), pb)
            return True
        except Exception:                                    # noqa: BLE001 - no image: its caption
            return False

    def ecrire(t, *tags):
        if tags:
            buf.insert_with_tags_by_name(fin(), t, *tags)
        else:
            buf.insert(fin(), t)

    def en_ligne(t, *tags):
        for txt, tg, lien, img in md_segments(t):
            if img is not None and image(img, txt):
                continue
            if img is not None:
                txt, tg = "[%s]" % (txt or os.path.basename(img)), tg + ("ital",)
                lien = lien or img
            if not txt:
                continue
            noms = list(dict.fromkeys(tags + tg))
            if lien:
                tag = buf.create_tag(None)
                buf.md_liens[tag] = lien
                buf.insert_with_tags(fin(), txt, tag, *[buf.get_tag_table().lookup(n) for n in noms])
            else:
                ecrire(txt, *noms)

    def cellules(l):
        l = l.strip()
        l = l[1:] if l.startswith("|") else l
        l = l[:-1] if l.endswith("|") and not l.endswith("\\|") else l
        return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", l)]

    def tableau(lignes):
        def sep(l):
            return re.match(r"^\s*\|?[\s:|-]*-[\s:|-]*\|?\s*$", l) is not None

        rangs = [cellules(l) for l in lignes if not sep(l)]
        entete = len(lignes) > 1 and sep(lignes[1])
        if entete and rangs and not any(rangs[0]):          # « | | | » : a table without header
            rangs, entete = rangs[1:], False
        if not rangs:
            return
        ncol = max(len(r) for r in rangs)
        if vue is None:
            brut = [[re.sub(r"<[^>]+>", "", "".join(x for x, *_ in md_segments(c))) for c in r] for r in rangs]
            larg = [max(len(r[i]) if i < len(r) else 0 for r in brut) for i in range(ncol)]
            for k, r in enumerate(brut):
                ecrire("  ".join((r[i] if i < len(r) else "").ljust(larg[i]) for i in range(ncol)).rstrip() + "\n",
                       *(("table", "gras") if entete and k == 0 else ("table",)))
            return
        grille = Gtk.Grid(column_spacing=0, row_spacing=0)
        grille.get_style_context().add_class("md-table")
        # a wrapped label takes its MINIMUM width inside a text view: each
        # column is given its width in characters - its longest cell, within
        # a budget shared in proportion when the table is too wide
        def large(c):          # code is set in a wider face than the text the widths are counted in
            return int(sum(len(x) * (1.3 if "code" in tg else 1.0) for x, tg, *_ in md_segments(c)))

        longs = [max([large(r[i]) if i < len(r) else 0 for r in rangs] + [3]) + 2 for i in range(ncol)]
        budget = 118 - 2 * ncol
        if sum(longs) > budget:
            longs = [max(8, min(n, int(budget * n / sum(longs)))) for n in longs]
        for k, r in enumerate(rangs):
            for i in range(ncol):
                c = r[i] if i < len(r) else ""
                lab = Gtk.Label(xalign=0, yalign=0, wrap=True, selectable=True)
                lab.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
                lab.set_width_chars(longs[i])
                lab.set_max_width_chars(longs[i])
                lab.set_markup(("<b>%s</b>" % md_markup(c)) if entete and k == 0 else md_markup(c))
                if ouvrir:
                    lab.connect("activate-link", lambda _l, uri: (ouvrir(uri), True)[1])
                cadre = Gtk.EventBox()
                cadre.get_style_context().add_class("md-tete" if entete and k == 0 else
                                                    ("md-pair" if k % 2 else "md-impair"))
                lab.set_margin_start(8), lab.set_margin_end(8), lab.set_margin_top(5), lab.set_margin_bottom(5)
                cadre.add(lab)
                grille.attach(cadre, i, k, 1, 1)
        ancre = buf.create_child_anchor(fin())
        vue.add_child_at_anchor(grille, ancre)
        grille.show_all()
        ecrire("\n")

    lignes = texte.replace("\r\n", "\n").split("\n")
    para, n, i = [], len(lignes), 0

    def vider():
        if para:
            en_ligne(" ".join(x.strip() for x in para), "para")
            ecrire("\n", "para")
            del para[:]

    while i < n:
        l = lignes[i]
        nu = l.strip()
        if nu.startswith("```") or nu.startswith("~~~"):
            vider()
            cloture = nu[:3]
            i += 1
            while i < n and not lignes[i].strip().startswith(cloture):
                ecrire(lignes[i] + "\n", "bloc")
                i += 1
            i += 1
            ecrire("\n")
            continue
        if nu.startswith("<!--"):
            vider()
            while i < n and "-->" not in lignes[i]:
                i += 1
            i += 1
            continue
        if not nu:
            vider()
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", l)
        if m:
            vider()
            h = {1: "h1", 2: "h2", 3: "h3"}.get(len(m.group(1)), "h4")
            en_ligne(m.group(2), h)
            ecrire("\n", h)
            i += 1
            continue
        if re.match(r"^\s*([-*_])(\s*\1){2,}\s*$", l):
            vider()
            ecrire("─" * 60 + "\n", "regle")
            i += 1
            continue
        if nu.startswith("|") or (i + 1 < n and "|" in l and re.match(r"^\s*\|?\s*:?-{2,}[\s:|-]*$", lignes[i + 1])):
            vider()
            bloc = []
            while i < n and lignes[i].strip() and "|" in lignes[i]:
                bloc.append(lignes[i])
                i += 1
            tableau(bloc)
            continue
        if nu.startswith(">"):
            vider()
            cit = []
            while i < n and lignes[i].strip().startswith(">"):
                cit.append(re.sub(r"^\s*>\s?", "", lignes[i]))
                i += 1
            en_ligne(" ".join(x.strip() for x in cit), "cite")
            ecrire("\n", "cite")
            ecrire("\n")
            continue
        m = re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)", l)
        if m:
            vider()
            niveau = min(3, len(m.group(1).replace("\t", "    ")) // 2)
            corps = m.group(3)
            # continuation lines of the item
            while i + 1 < n and lignes[i + 1].strip() and re.match(r"^\s+\S", lignes[i + 1]) \
                    and not re.match(r"^\s*([-*+]|\d+[.)])\s+", lignes[i + 1]) \
                    and not lignes[i + 1].strip().startswith(("```", "|", ">")):
                i += 1
                corps += " " + lignes[i].strip()
            marque = "•◦▪▫"[niveau] if m.group(2) in "-*+" else m.group(2)
            c = re.match(r"^\[([ xX])\]\s+(.*)", corps)
            if c:
                marque, corps = ("☑" if c.group(1) != " " else "☐"), c.group(2)
            en_ligne("%s %s" % (marque, corps), "puce%d" % niveau)
            ecrire("\n", "puce%d" % niveau)
            i += 1
            continue
        para.append(l)
        i += 1
    vider()


def _cmd(argv, timeout=10):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return (r.stdout + r.stderr).rstrip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return "(%s : %s)" % (argv[0], e)


def _lire(f):
    try:
        with open(f) as h:
            return h.read().rstrip()
    except OSError:
        return None


def infos_texte():
    s = []

    def titre(t):
        s.append("\n══ %s %s" % (t, "═" * max(0, 70 - len(t))))
    titre("MACHINE")
    s.append(_cmd(["bash", "-c", "lscpu | grep -E '^(Model name|CPU\\(s\\)|Thread|Core|Socket|CPU max MHz|CPU min MHz)'"]))
    gov = _lire("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    s.append("governor cpu0 : %s   profil : %s" % (gov, _cmd(["powerprofilesctl", "get"], 3)))
    s.append("frequences actuelles (MHz) : " + " ".join(
        str(int(int(_lire("/sys/devices/system/cpu/cpu%d/cpufreq/scaling_cur_freq" % c) or 0) / 1000))
        for c in range(os.cpu_count() or 1)))
    s.append(_cmd(["bash", "-c", "uptime; free -h | head -2; df -h /opt /tmp /dev/shm 2>/dev/null"]))
    t = _cmd(["bash", "-c", "sensors 2>/dev/null | grep -E 'Tctl|edge' | head -3"], 5)
    if t:
        s.append(t)

    titre("ISOLATION DES CPUS (c54x_exe/isoler.sh)")
    env = _lire("/run/c54x-isol.env")
    s.append(env if env else "inactive (./isoler.sh on pour reserver les cpus du banc)")
    s.append("isoles au boot : %s" % (_lire("/sys/devices/system/cpu/isolated") or "aucun"))

    titre("BUDGET DU DSP (INSNS)")
    s.append(_cmd(["bash", "-c", "eval \"$(sed -n '/^insns_auto() {/,/^}/p' '%s')\"; . /run/c54x-isol.env 2>/dev/null; "
                   "RT_CPUS_DSP=\"${ISOL_CPUS_DSP:-}\" insns_auto" % RUN_SH.replace("'", "")]) +
             " instructions C54x par trame  (frequence max du cpu du DSP / nproc x 4,615 ms ; plafond, le DSP s'arrete a IDLE)")
    s.append("nproc --all : %s" % _cmd(["nproc", "--all"]))

    titre("CHAINE (RUNDIR %s)" % RUNDIR)
    for n in ("dsp", "qemu", "osmocon", "mobile", "transceiver", "pont", "air", "rvinterf"):
        p = pid_de(n)
        if p or os.path.exists(os.path.join(RUNDIR, n + ".pid")):
            aff = _cmd(["taskset", "-cp", str(p)]).split(":")[-1].strip() if p else "-"
            s.append("%-12s %s  cpus %s" % (n, ("pid %d" % p) if p else "arrete", aff))
    snr = snr_du_banc()
    s.append("SNR du banc : %s" % ("%g dB" % snr if snr is not None else "-"))

    titre("SERVICES")
    unites = ["osmo-banc", "osmo-lte", "osmo-multi", "osmo-fft-snap", "osmo-egprs-web", "c54x-garde"] + \
             [p for _n, p, _v in CORE]
    etats = _cmd(["systemctl", "is-active"] + unites).splitlines()
    for u, e in zip(unites, etats + [""] * len(unites)):
        s.append("%-22s %s" % (u, e))

    titre("COEUR : PORTS VTY")
    ss = _cmd(["ss", "-ltn"])
    for nom, proc, port in CORE:
        if port:
            s.append("%-5s %-20s %5d  %s" % (nom, proc, port, "ecoute" if ":%d " % port in ss else "-"))
    s.append("mobile VTY %d  %s" % (port_mobile(), "ecoute" if ":%d " % port_mobile() in ss else "-"))

    titre("PLAN RADIO (/etc/osmocom/radio-plan.env)")
    s.append(_lire("/etc/osmocom/radio-plan.env") or "-")

    titre("CONFIGURATION DE DEMARRAGE")
    sc = _start_config()
    s.append("%s : %s" % (sc, "present" if os.path.exists(sc) else "absent"))
    if os.path.exists(sc):
        s.append("commande : " + _cmd(["bash", os.path.join(REPO, "tools", "start-config.sh"), "--print", sc]))

    titre("VERSIONS")
    for d in (REPO, C54X, os.path.join(GSM_ROOT, "qosmo"), os.path.join(GSM_ROOT, "osmocom-bb")):
        if os.path.isdir(os.path.join(d, ".git")):
            # a tree owned by another account (root's, read as osmocom) is still READ: without this
            # git answers "detected dubious ownership" instead of the version
            s.append("%-34s %s" % (d, _cmd(["git", "-c", "safe.directory=" + d, "-C", d, "log", "-1",
                                            "--format=%h %ad %s", "--date=short"])))
    s.append("noyau : " + _cmd(["uname", "-r"]))

    titre("COMMANDES UTILES")
    s.append("constellation | iq-visual          cette fenetre\n"
             "c54x_exe/isoler.sh on|off|status   les cpus reserves\n"
             "start.sh --configure               le menu de demarrage (onglet Kconfig ici)\n"
             "make menuconfig | make iso         build (onglet Kconfig, « Build et ISO »)\n"
             "banc-trx | banc-mobile | banc-rssi les chaines Calypso ; c123 la fenetre du telephone")
    return "\n".join(s).lstrip() + "\n"



# ── the logs (Journaux tab, and the log of the Core tab) ─────────────────────
NITB_LOGS = os.environ.get("OSMO_NITB_LOGS", "/tmp/osmo-nitb/logs")
# daemons the bench starts OUTSIDE systemd: their log is in NITB_LOGS
NITB_DE = {"osmo-bts-trx": "bts.log", "proto-smsc-daemon": "smsc-op1.log", "asterisk": "asterisk.log"}
MAILBOX = os.environ.get("CALYPSO_MAILBOX_FILE", os.path.join(os.environ.get("LOG_DIR", "/tmp/calypso/logs"), "mailbox.log"))


def sources_journaux():
    """group, name, kind (file | journal), target, hint when absent."""
    S = [("Fenetre", "commandes lancees (demarrage, arret, chaine, mobile)", "fenetre", "", "")]
    for n, d in (("dsp", "c54x_exe : le DSP C54x"), ("qemu", "qemu-system-arm : l'ARM (qosmo)"),
                 ("osmocon", "osmocon : romload, relais L1CTL"), ("mobile", "mobile : osmocom-bb layer 2/3"),
                 ("pont", "pont : rafales BTS <-> DSP"), ("vsp", "vsp : la voix (VSP)"), ("gdb", "gdb : console de l'ARM"),
                 ("qemu-debug", "qemu -d (QEMU_DEBUG_FLAGS)"), ("transceiver", "transceiver (OSMO_TRX=1)"),
                 ("air", "air.py : l'air entre deux Calypso"), ("rvinterf", "rvinterf (FreeCalypso)")):
        S.append(("Chaine Calypso", d, "file", os.path.join(RUNDIR, n + ".log"), "etape pas lancee"))
    S.append(("Mailbox ARM <-> DSP", "mailbox, cote DSP (c54x_exe)", "file", MAILBOX,
              "CALYPSO_MAILBOX=1 au demarrage pour l'ecrire"))
    S.append(("Mailbox ARM <-> DSP", "mailbox, cote ARM (QEMU)", "file", MAILBOX[:-4] + "-arm.log",
              "CALYPSO_MAILBOX=1 au demarrage pour l'ecrire"))
    for nom, proc, _port in CORE:
        S.append(("Osmocom", "%s (%s)" % (nom, proc), "osmo", proc, ""))
    noms = {"bts", "sidecar-bts", "sidecar-faketrx", "sidecar-trxcon", "sidecar-mobile", "asterisk", "smsc-op1", "gapk-auto"}
    if os.path.isdir(NITB_LOGS):
        noms |= {f[:-4] for f in os.listdir(NITB_LOGS) if f.endswith(".log")}
    for n in sorted(noms):
        S.append(("Banc (%s)" % NITB_LOGS, n, "file", os.path.join(NITB_LOGS, n + ".log"), "pas ecrit par ce mode"))
    for u, d in (("osmo-banc", "le service du banc (start.sh)"), ("osmo-lte", "la 4G"), ("c54x-garde", "le garde-fou temps reel")):
        S.append(("Services", "%s : %s" % (u, d), "journal", u, ""))
    return S


def lire_journal(kind, cible, n=1000):
    """(text, where it came from). osmo: the file when readable and not empty, else the journal."""
    if kind == "osmo":
        for f in (os.path.join(CORE_LOGS, cible + ".log"), os.path.join(NITB_LOGS, NITB_DE.get(cible, cible + ".log"))):
            if os.access(f, os.R_OK) and os.path.getsize(f) > 0:
                return queue(f, n, ansi=True) or "", f
        kind = "journal"
    if kind == "journal":
        try:
            out = subprocess.run(["journalctl", "-u", cible, "-n", str(n), "--no-pager", "-o", "short-precise"],
                                 capture_output=True, text=True, timeout=10)
            return re.sub(r"\x1b\[[0-9;]*m", "", out.stdout + out.stderr), "journalctl -u " + cible
        except (OSError, subprocess.TimeoutExpired) as e:
            return "journalctl : %s\n" % e, "journalctl -u " + cible
    t = queue(cible, n, ansi=True)
    return t, cible


# ── the air: UDP copies of the bridge ────────────────────────────────────────
# THE SIP TRUNK (tab « Trunk SIP »): what is written to TRUNK_DIR/pjsip_trunk.conf from what is
# typed in the tab. No operator, no login and no password in the repository.
TRUNK_DIR = os.environ.get("OSMO_ASTERISK_DIR", "/etc/asterisk")
TRUNK_MODELE = """; pjsip_trunk.conf - written by osmo-gtk (tab « Trunk SIP »), do not edit by hand.
; The SIP trunk of the bench: PJSIP/<number>@trunk_sip goes out, its calls come in [trunk_in].

[trunk_sip_auth]
type=auth
auth_type=userpass
username=%(user)s
password=%(mdp)s

[trunk_sip]
type=aor
contact=sip:%(serveur)s
qualify_frequency=60
qualify_timeout=5.0

[trunk_sip]
type=endpoint
transport=transport-udp
context=trunk_in
disallow=all
allow=gsm
allow=ulaw
allow=alaw
outbound_auth=trunk_sip_auth
aors=trunk_sip
from_user=%(numero)s
from_domain=%(hote)s
direct_media=no
rtp_symmetric=yes
force_rport=yes
rewrite_contact=yes
media_encryption=no
dtmf_mode=rfc4733

[trunk_sip-identify]
type=identify
endpoint=trunk_sip
match=%(hote)s
"""
TRUNK_REG = """
[trunk_sip_reg]
type=registration
transport=transport-udp
outbound_auth=trunk_sip_auth
server_uri=sip:%(serveur)s
client_uri=sip:%(user)s@%(serveur)s
contact_user=%(user)s
retry_interval=60
forbidden_retry_interval=600
expiration=300
line=yes
endpoint=trunk_sip
"""

# VTY shortcuts PER DAEMON: a command only exists on the daemon that defines
# it ("show bts" on the BSC and the BTS, "show cs7 ..." on what speaks SS7,
# "show subscribers all" on the HLR...). Every one below is in that daemon's
# own "list". "{ms}" is replaced by the name of the mobile's first MS.
RACCOURCIS_CORE = {
    "HLR": ["show subscribers all", "show subscribers last-seen", "show gsup-connections", "show runtime"],
    "MSC": ["show subscriber cache", "show connection", "show bsc", "show cs7 instance 0 asp",
            "show sms-queue", "show runtime"],
    "BSC": ["show bts", "show bts brief", "show trx", "show lchan summary", "show cs7 instance 0 asp",
            "show mscs", "show runtime"],
    "STP": ["show cs7 instance 0 asp", "show cs7 instance 0 as all", "show cs7 instance 0 route",
            "show cs7 instance 0 users", "show runtime"],
    "MGW": ["show mgcp", "show mgcp active", "show stats", "show runtime"],
    "SGSN": ["show mm-context all", "show pdp-context all", "show ns entities", "show bssgp", "show runtime"],
    "GGSN": ["show ggsn", "show stats", "show runtime"],
    "PCU": ["show bts statistics", "show bts pdch", "show ms all", "show tbf all", "show runtime"],
    "BTS": ["show bts", "show trx", "show lchan summary", "show transceiver", "show phy", "show runtime"],
    "SIP": ["show calls", "show calls summary", "show mncc-connection", "show runtime"],
}
RACCOURCIS_DEFAUT = ["show version", "show runtime", "show stats"]
CADENCE_RAPIDE_MS = 30          # "30 img/s" (the timer's period; the drawing takes the rest of the 33 ms)
CADENCE_LENTE_MS = 100          # "lent": 10 images/s, the former rate
OEIL_PAR_IMAGE = 2              # eye diagram: bursts added to the layer per image, at most
OEIL_FONDU = 0.08               # ...and how much each one fades the older traces
IQ_HZ = 10                      # the I/Q plot (one burst) is renewed at most 10 times a second
RAFALES_PAR_S = 120             # bursts demodulated per second, at most, whatever the rate
RACCOURCIS_MOBILE = ["show ms", "show subscriber {ms}", "show cell {ms}", "show neighbour-cells {ms}",
                     "show support {ms}", "show ba {ms}"]


class Air:
    def __init__(self):
        self.lock = threading.Lock()
        self.file = {"DL": collections.deque(maxlen=64), "UL": collections.deque(maxlen=64)}
        self.grille = {"DL": {}, "UL": {}}
        self.compte = {"DL": 0, "UL": 0}
        self.dernier = {"DL": None, "UL": None}

    def recu(self, data):
        if len(data) < 8 + 148:
            return
        tn = data[0] & 7
        fn = struct.unpack(">L", data[1:5])[0]
        sens = "UL" if data[6] == 0xA5 else "DL"
        bits = bytes(b & 1 for b in data[8:8 + 148])
        typ, tsc, _, _ = classer(bits)
        with self.lock:
            self.grille[sens][(tn, fn % 51)] = (typ, tsc, time.monotonic())
            self.compte[sens] += 1
            self.dernier[sens] = (fn, tn, data[5])
            self.file[sens].append((fn, tn, bits))

    def ecouter(self):
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sk.bind(("127.0.0.1", PORT))
        except OSError as e:
            print("[osmo-ms-pont] udp/%d : %s" % (PORT, e), file=sys.stderr)
            return
        while True:
            data, _ = sk.recvfrom(512)
            self.recu(data)

    def demo(self):
        """Random bursts as a BCCH carrier: FB/SB on TS0, NB TSC 7 elsewhere, RACH on UL."""
        fn = 0
        while True:
            for tn in range(8):
                m = fn % 51
                if tn == 0 and m % 10 == 0 and m != 50:
                    bits = bytes(148)
                elif tn == 0 and m % 10 == 1:
                    b = [random.getrandbits(1) for _ in range(148)]
                    b[42:106] = SB_B
                    bits = bytes(b)
                else:
                    b = [random.getrandbits(1) for _ in range(148)]
                    b[61:87] = TSC_B[7 if tn else 0]
                    bits = bytes(b)
                self.recu(bytes([tn]) + struct.pack(">L", fn) + bytes([60, 0, 0]) + bits)
                if tn == 2 and fn % 4 == 0:
                    b = [0] * 148
                    b[8:49] = AB_B
                    for i in range(49, 85):
                        b[i] = random.getrandbits(1)
                    self.recu(bytes([tn]) + struct.pack(">L", fn) + bytes([0, 0xA5, 0]) + bytes(b))
                elif tn == 2:
                    b = [random.getrandbits(1) for _ in range(148)]
                    b[61:87] = TSC_B[7]
                    self.recu(bytes([tn]) + struct.pack(">L", fn) + bytes([0, 0xA5, 0]) + bytes(b))
            fn = (fn + 1) % 2715648
            time.sleep(0.004615)


# ── drawing ──────────────────────────────────────────────────────────────────
FOND = style.rgb(style.FOND_INSTRUMENT)   # the one dark surface of the window (osmo_gtk_style.py)
GRILLE = style.rgb(style.TRAIT)
# the colours of the plots, through style.tr (the light mode darkens these inks for a white surface)
TEXTE = style.tr((0.51, 0.58, 0.59))
AMBRE = style.tr((1.0, 0.69, 0.0))
COUL = {k: style.tr(v) for k, v in {"FB": (1.0, 0.84, 0.37), "SB": (0.31, 0.88, 0.83), "AB": (1.0, 0.33, 0.33),
                                    "?": (0.36, 0.32, 0.19)}.items()}
COUL_TSC = [style.tr(c) for c in ((0.31, 0.98, 0.48), (0.41, 1.0, 0.58), (0.34, 0.65, 1.0), (0.49, 0.75, 1.0),
                                  (1.0, 0.47, 0.78), (1.0, 0.57, 0.87), (0.5, 0.95, 0.9), (0.75, 1.0, 0.35))]


def couleur(typ, tsc):
    return COUL_TSC[tsc] if typ == "NB" and tsc is not None else COUL.get(typ, COUL["?"])


def cadre(cr, w, h, titre):
    cr.set_source_rgb(*FOND)
    cr.paint()
    cr.set_source_rgb(*GRILLE)
    cr.set_line_width(1)
    cr.rectangle(0.5, 0.5, w - 1, h - 1)
    cr.stroke()
    cr.set_source_rgb(*AMBRE)
    cr.select_font_face("Ubuntu Mono")
    cr.set_font_size(13)
    cr.move_to(8, 16)
    cr.show_text(titre)


class Fenetre(Gtk.Window):
    A5_NOMS = ("A5/0 (en clair)", "A5/1", "A5/3", "A5/0 ou 1", "A5/0, 1 ou 3")

    def __init__(self, demo):
        super().__init__(title="Constellation - le banc, son air (I/Q), son coeur, son mobile")
        self.set_icon_name("osmo-constellation")
        ic = "/usr/share/osmo-operator/icons/osmo-constellation.svg"
        if os.path.exists(ic):
            try:
                self.set_icon_from_file(ic)
            except GLib.Error:
                pass
        self.set_default_size(1280, 820)
        self.connect("destroy", Gtk.main_quit)
        self.air = Air()
        self.rng = np.random.default_rng()
        self.sens = "DL"
        self.gel = False
        self.points = collections.deque(maxlen=148 * 24)
        self.yeux = collections.deque(maxlen=30)
        self.dernier = None
        self.mesures = collections.deque(maxlen=50)
        self.debit = {"DL": 0.0, "UL": 0.0}
        self._cpt = (time.monotonic(), 0, 0)
        self.chaine = None
        self.journal_txt = ""           # output of the commands the window runs (Journaux tab, "Fenetre")

        # [2026-12-04] ONE LOOK (tools/osmo_gtk_style.py) AND THREE FIXED BANDS: the bar of the bench
        # on top, the column of pages on the left, the strip of the timeslots at the bottom. They
        # never scroll; each PAGE scrolls on its own when the window is smaller than it (NavOnglets),
        # so the window still has no minimum size of its own: it maximises and tiles on any screen
        # (the reason of the scrolled area that wrapped the whole window before).
        style.installer()
        racine = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(racine)
        ecran = Gdk.Screen.get_default()
        if ecran is not None:
            mon = ecran.get_display().get_primary_monitor() or ecran.get_display().get_monitor(0)
            if mon is not None:
                z = mon.get_workarea()
                self.set_default_size(min(1280, z.width), min(820, z.height))

        # the chain: buttons + one state per step
        # THE BAR OF THE BENCH, left to right: start, stop, the settings of the next start (a
        # button that says them, a popover to change them and the other starts), the state of the
        # chain, the last line the window's commands wrote, the root state.
        haut = Gtk.Box(spacing=8)
        haut.get_style_context().add_class("osmo-barre")
        racine.pack_start(haut, False, False, 0)
        self.b_go = Gtk.Button(label="Demarrer le banc")
        self.b_go.get_style_context().add_class("suggested-action")
        self.b_go.set_tooltip_text("launch.sh --service : tout le banc (coeur, chaine, mobile, pont)")
        self.b_go.connect("clicked", lambda *_: self.lancer([], brut=["bash", os.path.join(REPO, "launch.sh"), "--service"]))
        self.b_stop = Gtk.Button(label="Arreter")
        self.b_stop.get_style_context().add_class("destructive-action")
        # [2026-12-02] THE MAIN STOP STOPS EVERYTHING THIS WINDOW CAN START: the
        # bench (core, radio, mobile), a chain started alone, the phones added
        # (tab Mobile), the lone firmware (instance 4, which the bench's own
        # stop spares on purpose) and Magnetite. The 4G has its own icon.
        self.b_stop.set_tooltip_text("TOUT : le banc (coeur, radio, mobile), la chaine seule, les telephones ajoutes, le firmware seul, Magnetite")
        self.b_stop.connect("clicked", lambda *_: self.lancer([], brut=["bash", "-c",
                            "systemctl stop osmo-banc; bash '%s' --stop; bash '%s' retirer tous; bash '%s' stop; bash '%s' stop; true"
                            % tuple(x.replace("'", "") for x in (RUN_SH, MS_AJOUTER, FW_SEUL, MG_SH))]))
        # THE CHAIN ALONE STOPS ALONE: run.sh --stop takes the Calypso chain of
        # instance 1 down (DSP, ARM, osmocon, bridge - and what hangs on it);
        # the core network, a systemd matter, is not touched.
        self.b_stop_chaine = Gtk.Button(label="Arreter la chaine seule")
        self.b_stop_chaine.set_tooltip_text("run.sh --stop : la chaine Calypso seulement ; le coeur de reseau continue")
        self.b_stop_chaine.connect("clicked", lambda *_: self.lancer(["--stop"]))
        self.b_chaine = Gtk.Button(label="Demarrer la chaine seule")
        self.b_chaine.set_tooltip_text("run.sh etapes 1, b, 2, 3, 5 : DSP, ARM, osmocon, pont, sans coeur ni mobile")
        self.b_chaine.connect("clicked", lambda *_: self.lancer([]))
        haut.pack_start(self.b_go, False, False, 0)
        haut.pack_start(self.b_stop, False, False, 0)
        # [2026-12-03] THE CIPHERING, CHOSEN BEFORE THE START. tools/osmo-chiffrement.sh writes it in
        # globals.conf and in the MSC and BSC configuration, and applies it at once through their VTY
        # when they already run. A5/0 is what a call to the TI firmware (Magnetite) needs.
        self.c_a5 = Gtk.ComboBoxText()
        self.c_a5_valeurs = ["a5 0", "a5 1", "a5 3", "a5 0 1", "a5 0 1 3"]
        for v, t in zip(self.c_a5_valeurs, self.A5_NOMS):
            self.c_a5.append_text(t)
        self.c_a5.set_tooltip_text("chiffrement du reseau : pris au demarrage, et applique a chaud au MSC et au BSC "
                                   "s ils tournent (tools/osmo-chiffrement.sh). A5/0 pour un appel vers Magnetite.")
        try:
            cur = subprocess.run(["bash", A5_SH], capture_output=True, text=True, timeout=5).stdout.strip()
        except Exception:
            cur = "a5 1"
        self.c_a5.set_active(self.c_a5_valeurs.index(cur) if cur in self.c_a5_valeurs else 1)
        self._c_a5_h = self.c_a5.connect("changed", lambda c: c.get_active() >= 0 and self.lancer(
            [], brut=["bash", A5_SH] + self.c_a5_valeurs[c.get_active()].split()))
        # [2026-12-04] THE VOCODER OF THE BENCH, CHOSEN BEFORE THE START. tools/osmo-banc-args.sh keeps
        # it in OSMO_BANC_ARGS (/etc/default/osmo-banc, read by osmo-banc.service): nothing for the
        # DSP ROM, --gapk for the host (osmo-gapk in the osmocom mobile; with --ms-magnetite the
        # bridge codes the voice, pont/voix_hote.py). Taken at the NEXT start of the bench.
        self.c_voc = Gtk.ComboBoxText()
        self.c_voc.append("rom", "ROM du DSP")
        self.c_voc.append("gapk", "gapk (hote)")
        self.c_voc.set_tooltip_text("qui code la voix du banc : la ROM du DSP emule (defaut) ou gapk sur l hote (start.sh --gapk : "
                                    "le DSP ne fait que le canal ; c est ce qu il faut pour la voix d un Magnetite). Garde dans "
                                    "/etc/default/osmo-banc, pris au PROCHAIN « Demarrer le banc »")
        lu = dict(x.split("=", 1) for x in _cmd(["bash", BANC_ARGS, "lire"], timeout=5).split() if "=" in x)
        voc = lu.get("voc", "rom")
        self.c_voc.set_active_id(voc if voc in ("rom", "gapk") else "rom")
        self._c_voc_h = self.c_voc.connect("changed", lambda c: c.get_active_id() and self.lancer(
            [], brut=["bash", BANC_ARGS, "vocodeur", c.get_active_id()],
            apres=lambda _rc: GLib.idle_add(self._profil_relire)))
        # THE PHONE OF THE BENCH, same file: the osmocom mobile, or the TI firmware (Magnetite) on the
        # bridge - start.sh --bts-classique --ms-magnetite --gapk, the start that gives it its voice
        # (the bridge codes it, so the vocoder goes to gapk with it).
        self.c_ms = Gtk.ComboBoxText()
        self.c_ms.append("osmocom", "mobile osmocom")
        self.c_ms.append("magnetite", "Magnetite (firmware TI, voix)")
        self.c_ms.set_tooltip_text("le telephone du banc au PROCHAIN « Demarrer le banc » : le mobile osmocom (defaut), ou le "
                                   "firmware TI Magnetite sur le pont avec sa voix codee par l hote "
                                   "(start.sh --bts-classique --ms-magnetite --gapk). Garde dans /etc/default/osmo-banc")
        self.c_ms.set_active_id(lu.get("ms") if lu.get("ms") in ("osmocom", "magnetite") else "osmocom")

        def telephone_choisi(c):
            if not c.get_active_id():
                return
            if c.get_active_id() == "magnetite":           # written by the same command: show it, do not run it twice
                self.c_voc.handler_block(self._c_voc_h)
                self.c_voc.set_active_id("gapk")
                self.c_voc.handler_unblock(self._c_voc_h)
            self.lancer([], brut=["bash", BANC_ARGS, "telephone", c.get_active_id()],
                        apres=lambda _rc: GLib.idle_add(self._profil_relire))
        self._c_ms_h = self.c_ms.connect("changed", telephone_choisi)
        # [2026-12-04] THE ASM LOGS OF THE EMULATED ARM, an option of the next start (start.sh
        # --assembly-logs, kept in OSMO_BANC_ARGS by osmo-banc-args.sh asm oui|non): QEMU -d in_asm
        # and the ring of executed blocks, in /var/tmp/c54x-pont (on the disk, not the tmpfs).
        self.c_asm = Gtk.CheckButton(label="Logs asm de l ARM")
        self.c_asm.set_tooltip_text("start.sh --assembly-logs au PROCHAIN « Demarrer le banc » : trace asm de l ARM emule "
                                    "(QEMU -d in_asm, chaque bloc a sa traduction) et anneau des blocs executes (tbring), "
                                    "dans /var/tmp/c54x-pont/qemu-asm.log et qemu-tbring. Garde dans /etc/default/osmo-banc")
        self.c_asm.set_active(lu.get("asm") == "oui")
        self._c_asm_h = self.c_asm.connect("toggled", lambda c: self.lancer(
            [], brut=["bash", BANC_ARGS, "asm", "oui" if c.get_active() else "non"],
            apres=lambda _rc: GLib.idle_add(self._profil_relire)))
        # [2026-12-04] THE COMMON PROFILE, the whole line: what the red phone, « Demarrer le banc »,
        # launch.sh and start.sh (without a set-up option) all start. Written by the lists above
        # word by word, here as a whole (osmo-banc-args.sh ecrire), or reset to the default bench.
        self.e_profil = Gtk.Entry()
        self.e_profil.set_hexpand(True)
        self.e_profil.set_width_chars(36)
        self.e_profil.set_placeholder_text("(aucune option : BTS classique, mobile osmocom, ROM)")
        self.e_profil.set_tooltip_text("le PROFIL COMMUN du banc, les options de start.sh de tous les demarrages : telephone "
                                       "rouge, « Demarrer le banc », launch.sh, start.sh sans option de montage. Dans "
                                       "/etc/default/osmo-banc (OSMO_BANC_ARGS) ; en ligne de commande : start.sh --regen-profil OPTIONS")
        self.b_profil_ecrire = Gtk.Button(label="Ecrire le profil")
        self.b_profil_ecrire.set_tooltip_text("osmo-banc-args.sh ecrire : la ligne ci-dessus devient le profil commun, pris au prochain demarrage")
        self.b_profil_reset = Gtk.Button(label="Reinitialiser")
        self.b_profil_reset.set_tooltip_text("osmo-banc-args.sh reset : profil vide, le banc par defaut (BTS classique, mobile osmocom, vocodeur ROM)")

        def profil_ecrire(*_):
            try:
                mots = shlex.split(self.e_profil.get_text())
            except ValueError as e:
                self.ecrire("profil : %s\n" % e)
                return
            self.lancer([], brut=["bash", BANC_ARGS, "ecrire"] + mots,
                        apres=lambda _rc: GLib.idle_add(self._profil_relire))
        self.b_profil_ecrire.connect("clicked", profil_ecrire)
        self.e_profil.connect("activate", profil_ecrire)
        self.b_profil_reset.connect("clicked", lambda *_: self.lancer(
            [], brut=["bash", BANC_ARGS, "reset"], apres=lambda _rc: GLib.idle_add(self._profil_relire)))
        # [2026-12-04] THE START FOR THE MAGNETITE AND ITS VOICE, in one button: the script checks the
        # conditions (flash image, libgsm), sets the ones it can (Magnetite on the bridge + gapk,
        # A5/0), stops what runs and starts the bench. The lists follow, without running twice.
        self.b_go_mg = Gtk.Button(label="Demarrer le banc pour Magnetite")
        self.b_go_mg.set_tooltip_text("tools/osmo-demarrage-magnetite.sh : verifie l image flash et libgsm, met le telephone du banc "
                                      "sur Magnetite (pont, instance 1) avec le vocodeur gapk et le chiffrement A5/0, arrete ce qui "
                                      "tourne puis demarre le banc - l appel et la voix du Magnetite")

        def demarrage_magnetite(*_):
            for c, h, v in ((self.c_ms, self._c_ms_h, "magnetite"), (self.c_voc, self._c_voc_h, "gapk")):
                c.handler_block(h)
                c.set_active_id(v)
                c.handler_unblock(h)
            if "a5 0" in self.c_a5_valeurs:
                self.c_a5.handler_block(self._c_a5_h)
                self.c_a5.set_active(self.c_a5_valeurs.index("a5 0"))
                self.c_a5.handler_unblock(self._c_a5_h)
            self.lancer([], brut=["bash", os.path.join(REPO, "tools", "osmo-demarrage-magnetite.sh")])
        self.b_go_mg.connect("clicked", demarrage_magnetite)
        # the settings: one button that SAYS them ("osmocom · ROM · A5/1"), a popover to change them
        self.b_reglages = Gtk.MenuButton()
        self.b_reglages.set_tooltip_text("les reglages du prochain demarrage (telephone du banc, vocodeur, chiffrement) "
                                         "et les autres demarrages : pour Magnetite, la chaine seule")
        bl = Gtk.Box(spacing=6)
        self.l_reglages = Gtk.Label()
        bl.pack_start(self.l_reglages, False, False, 0)
        bl.pack_start(Gtk.Image.new_from_icon_name("pan-down-symbolic", Gtk.IconSize.BUTTON), False, False, 0)
        self.b_reglages.add(bl)
        pop = Gtk.Popover()
        g = Gtk.Grid(column_spacing=10, row_spacing=6)
        g.set_border_width(12)

        def titre(texte, ligne):
            l = Gtk.Label(label=texte.upper(), xalign=0)
            l.get_style_context().add_class("osmo-reglages-titre")
            g.attach(l, 0, ligne, 2, 1)
        titre("Prochain demarrage du banc", 0)
        for ligne, (nom, c) in enumerate((("Telephone du banc", self.c_ms), ("Vocodeur", self.c_voc),
                                          ("Chiffrement", self.c_a5)), 1):
            g.attach(Gtk.Label(label=nom, xalign=0), 0, ligne, 1, 1)
            c.set_hexpand(True)
            g.attach(c, 1, ligne, 1, 1)
        g.attach(self.c_asm, 0, 4, 2, 1)
        g.attach(Gtk.Label(label="Profil commun", xalign=0), 0, 5, 1, 1)
        g.attach(self.e_profil, 1, 5, 1, 1)
        bp = Gtk.Box(spacing=6)
        bp.pack_start(self.b_profil_ecrire, True, True, 0)
        bp.pack_start(self.b_profil_reset, True, True, 0)
        g.attach(bp, 1, 6, 1, 1)
        sep = Gtk.Separator()
        sep.set_margin_top(6)
        g.attach(sep, 0, 7, 2, 1)
        titre("Autres demarrages", 8)
        for ligne, b in enumerate((self.b_go_mg, self.b_chaine, self.b_stop_chaine), 9):
            b.connect("clicked", lambda *_: pop.popdown())
            g.attach(b, 0, ligne, 2, 1)
        # [2026-12-04] the light mode (tools/osmo_gtk_style.py): the colours are taken once, at start,
        # so changing it reopens the window on the page shown (the bench is not touched)
        sep2 = Gtk.Separator()
        sep2.set_margin_top(6)
        g.attach(sep2, 0, 12, 2, 1)
        titre("Fenetre", 13)
        self.c_clair = Gtk.CheckButton(label="Mode clair")
        self.c_clair.set_active(style.CLAIR)
        self.c_clair.set_tooltip_text("fond clair au lieu de la surface sombre d instrument ; la fenetre se rouvre sur la "
                                      "meme page (le banc n est pas touche). Garde dans ~/.config/osmo-gtk/theme")
        self.c_clair.connect("toggled", lambda c: self._theme_changer(c.get_active()))
        g.attach(self.c_clair, 0, 14, 2, 1)
        g.show_all()
        pop.add(g)
        pop.connect("show", lambda *_: self._profil_relire())     # what is on the disk, each time
        self.b_reglages.set_popover(pop)
        for c in (self.c_ms, self.c_voc, self.c_a5):
            c.connect("changed", lambda *_: self._reglages_dire())
        self.c_asm.connect("toggled", lambda *_: self._reglages_dire())
        self._profil_relire()
        haut.pack_start(self.b_reglages, False, False, 0)
        pastilles = Gtk.Box(spacing=4)
        pastilles.get_style_context().add_class("osmo-pastilles")
        pastilles.set_tooltip_text("la chaine Calypso de l instance 1 : chaque processus, vert s il tourne")
        haut.pack_start(pastilles, False, False, 0)
        self.etats = {}
        for n in ETAPES:
            l = Gtk.Label()
            l.set_use_markup(True)
            l.get_style_context().add_class("osmo-pastille")
            pastilles.pack_start(l, False, False, 0)
            self.etats[n] = l
        if demo:
            for b in (self.b_go, self.b_go_mg, self.b_stop, self.b_chaine, self.b_stop_chaine):
                b.set_sensitive(False)
        self.racine = Racine()
        self.b_root = Gtk.Button(label="Mot de passe root")
        self.b_root.set_tooltip_text("une seule fois pour toute la fenetre (pkexec) : chaine, installation, tests, notebooks")
        self.b_root.connect("clicked", lambda *_: self.elever())
        self.b_root.set_no_show_all(True)
        self.l_root = Gtk.Label()
        haut.pack_end(self.b_root, False, False, 0)
        haut.pack_end(self.l_root, False, False, 0)
        # the output of the commands the window runs (start, stop, chain, mobile...) goes to the
        # page Journaux ("Fenetre"); its last line shows here, between the chain and the root state
        self.l_derniere = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.l_derniere.get_style_context().add_class("osmo-derniere")
        self.l_derniere.set_tooltip_text("derniere ligne des commandes lancees par la fenetre ; "
                                         "sortie complete : page Journaux, « Fenetre : commandes lancees »")
        haut.pack_start(self.l_derniere, True, True, 0)

        # the tabs: Air (the plots), Core, L23
        # [2026-12-03] 18 tabs in one row became a left column of pages, in groups that
        # fold, with a search field (tools/osmo_gtk_nav.py: it answers the Gtk.Notebook
        # calls made below and elsewhere in this file).
        self.onglets = NavOnglets()
        racine.pack_start(self.onglets, True, True, 0)
        racine.pack_start(self._ts_bande(), False, False, 0)
        air = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.onglets.append_page(air, Gtk.Label(label="Air"))
        self.onglets.append_page(self._onglet_core(), Gtk.Label(label="Core"))
        self.onglets.append_page(self._onglet_l23(), Gtk.Label(label="L23"))
        self.jx_page = self._onglet_journaux()
        self.onglets.append_page(self.jx_page, Gtk.Label(label="Journaux"))
        # the web console (osmo-egprs-web) is no longer a web page inside the window: its
        # frames, its decoding, its cells and its recorder are GTK widgets (osmo_gtk_trames.py)
        self.trames = PageTrames(self.WEB_URL, lancer_service=lambda apres: self.lancer(
            [], argv=["systemctl", "start", "osmo-egprs-web"], root=True, apres=lambda _rc: apres()))
        self.onglets.append_page(self.trames, Gtk.Label(label="Trames"))
        # [2026-12-03] the spectra of the console (its fft / spectres pages), in GTK too
        self.fft = PageFft(self.WEB_URL, lancer_service=self.trames.lancer_service)
        self.onglets.append_page(self.fft, Gtk.Label(label="FFT"))
        # [2026-12-03] the chips of the phone, their registers and what flows between them
        self.onglets.append_page(ic_gtk.Page(1, racine=lambda argv, ligne, fin: self.lancer(
            [], argv=argv, ecrire=ligne, apres=fin, root=True)), Gtk.Label(label="Puces"))
        for f, t in ((self._onglet_kconfig, "Kconfig"), (self._onglet_tests, "Tests"),
                     (self._onglet_mobile, "Mobile"), (self._onglet_reseau, "Reseau"),
                     (self._onglet_telephones, "Telephones"), (self._onglet_trunk, "Trunk SIP"),
                     (self._onglet_notebooks, "Notebooks"), (self._onglet_wiki, "Wiki"), (self._onglet_infos, "Infos"),
                     (self._onglet_install, "Installation"), (self._onglet_etat, "Etat"),
                     (self._onglet_netmon, "Network Monitor")):
            page = f()
            self.onglets.append_page(page, Gtk.Label(label=t))

        # the controls of the page: what is shown (direction, frozen or not, rate), then the noise
        # (the bench's, or the slider's), then the measures of the last burst
        bruit = Gtk.Box(spacing=8)
        air.pack_start(bruit, False, False, 0)
        bruit.pack_start(self._choix_sens(), False, False, 0)
        self.b_gel = Gtk.ToggleButton(label="Figer")
        self.b_gel.set_tooltip_text("fige les traces sur ce qui est affiche ; l air continue d etre recu")
        self.b_gel.connect("toggled", lambda b: setattr(self, "gel", b.get_active()))
        bruit.pack_start(self.b_gel, False, False, 0)
        # slow by default (it reads better); OSMO_GTK_RAPIDE=1 starts at 30 images/s
        self.periode = CADENCE_RAPIDE_MS if os.environ.get("OSMO_GTK_RAPIDE", "0") == "1" else CADENCE_LENTE_MS
        self.b_cadence = Gtk.ToggleButton(tooltip_text="cadence de l air : 30 images par seconde, ou lent (10)")
        self.b_cadence.set_active(self.periode == CADENCE_RAPIDE_MS)
        self._cadence(self.b_cadence)
        self.b_cadence.connect("toggled", self._cadence)
        bruit.pack_start(self.b_cadence, False, False, 0)
        bruit.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 2)
        self.c_bruit = Gtk.CheckButton(label="Bruit blanc, SNR (dB)")
        self.c_bruit.set_active(True)
        self.s_snr = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 40, 1)
        self.s_snr.set_value(20)
        self.s_snr.set_value_pos(Gtk.PositionType.RIGHT)
        self.s_snr.set_size_request(200, -1)
        self.l_bruit = Gtk.Label(xalign=0)
        bruit.pack_start(self.c_bruit, False, False, 0)
        bruit.pack_start(self.s_snr, False, False, 0)
        bruit.pack_start(self.l_bruit, False, False, 0)
        self.l_info = Gtk.Label(xalign=1, ellipsize=Pango.EllipsizeMode.START)
        attrs = Pango.AttrList()
        attrs.insert(Pango.attr_family_new("Ubuntu Mono"))
        self.l_info.set_attributes(attrs)
        bruit.pack_start(self.l_info, True, True, 0)

        # the plots
        g = Gtk.Grid(column_spacing=6, row_spacing=6, column_homogeneous=True, row_homogeneous=True)
        air.pack_start(g, True, True, 0)
        self.z_const = self._zone(self.dessin_const)
        self.z_oeil = self._zone(self.dessin_oeil)
        self.z_iq = self._zone(self.dessin_iq)
        self.z_corr = self._zone(self.dessin_corr)
        self.z_grille = self._zone(self.dessin_grille)
        g.attach(self.z_const, 0, 0, 1, 2)
        g.attach(self.z_oeil, 1, 0, 1, 1)
        g.attach(self.z_corr, 2, 0, 1, 1)
        g.attach(self.z_iq, 1, 1, 2, 1)
        g.attach(self.z_grille, 0, 2, 3, 1)

        threading.Thread(target=self.air.demo if demo else self.air.ecouter, daemon=True).start()
        # THE AIR, TWO SPEEDS (button of the Air tab): 30 images per second, or
        # slow (10). The period is that of the timer, minus nothing: the real
        # rate is measured and shown next to the measures.
        self._cad_t, self._cad_n, self.cadence_reelle = time.monotonic(), 0, 0.0
        GLib.timeout_add(self.periode, self._tic_cadence)
        GLib.timeout_add(1000, self.tic_etats)
        GLib.timeout_add(2000, self.tic_journaux)
        # Kconfig (gen-start.sh: 5 s), Installation and Infos load at their FIRST visit, in the background
        self._vus = set()
        self.onglets.connect("switch-page", self._onglet_change)
        self.tic_etats()
        self._root_etat()
        if not demo and os.geteuid() != 0 and os.environ.get("OSMO_GTK_ROOT", "1") == "1":
            GLib.idle_add(self.elever)          # the password, once, at start (OSMO_GTK_ROOT=0: at the first root action)
        self.show_all()

    # ── Core and L23 tabs ──────────────────────────────────────────────────
    @staticmethod
    def _texte(h=-1, sombre=True):      # every output is an instrument surface (dark)
        t = Gtk.TextView(editable=False, monospace=True)
        t.set_wrap_mode(Gtk.WrapMode.NONE)
        if sombre:
            t.get_style_context().add_class("osmo-journal")
        sw = Gtk.ScrolledWindow()
        sw.set_vexpand(True)
        if h > 0:
            sw.set_size_request(-1, h)
        sw.add(t)
        return t, sw

    def _tag(self, buf, coul, gras):
        nom = "c%s%s" % (coul or "", "g" if gras else "")
        tag = buf.get_tag_table().lookup(nom)
        if tag is None:
            kw = {"foreground": coul} if coul else {}
            if gras:
                kw["weight"] = Pango.Weight.BOLD
            tag = buf.create_tag(nom, **kw)
        return tag

    def _inserer(self, t, segs):
        buf = t.get_buffer()
        for texte, coul, gras in segs:
            if coul or gras:
                buf.insert_with_tags(buf.get_end_iter(), texte, self._tag(buf, coul, gras))
            else:
                buf.insert(buf.get_end_iter(), texte)

    @staticmethod
    def _oublier_journal(t):
        """t is written directly (a command's output): the followed log shown before is gone."""
        jd = getattr(t, "_journal_defilant", None)
        if jd is not None:
            jd.txt = jd.source = jd.attente = None

    def _remplir_couleur(self, t, txt, segs=None, bas=True):
        """Like _remplir, in colour (segs: colorer(txt), computed in the worker thread)."""
        self._oublier_journal(t)
        if getattr(t, "_osmo_txt", None) == txt:
            return False
        t._osmo_txt = txt
        t.get_buffer().set_text("")
        self._inserer(t, segs if segs is not None else colorer(txt))
        if bas:
            _vers_la_fin_tv(t)
        return False

    def _ajouter_couleur(self, t, txt):
        """Appends coloured text (streamed output: tests)."""
        self._oublier_journal(t)
        t._osmo_txt = None
        self._inserer(t, colorer(re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", txt) if "\x1b[" in txt and
                                      not re.search(r"\x1b\[[0-9;]*m", txt) else txt))
        _vers_la_fin_tv(t)

    def _actualiser_journal(self, t, source, txt, segs):
        if not hasattr(t, "_journal_defilant"):
            t._journal_defilant = _JournalDefilant(t, self._inserer)
        t._journal_defilant.montrer(source, txt, segs)

    @staticmethod
    def _remplir(t, txt, bas=True):
        t._osmo_txt = None                  # the coloured fill must not believe it is still shown
        Fenetre._oublier_journal(t)
        buf = t.get_buffer()
        if buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False) == txt:
            return False
        buf.set_text(txt)
        if bas:
            _vers_la_fin_tv(t)
        return False

    def _console(self, port_de, raccourcis):
        """A VTY console: shortcut buttons, an entry, the output. port_de() gives the port.
        raccourcis: a list, or a function giving the list for what is selected now (the box's
        raccourcis_maj() rebuilds the buttons). "{ms}" in a command is the mobile's first MS."""
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        ligne = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=12,
                            column_spacing=4, row_spacing=2, homogeneous=False)
        b.pack_start(ligne, False, False, 0)
        e = Gtk.Entry(placeholder_text="commande VTY (Entree) - « list » donne celles de ce demon")
        sortie, sw = self._texte(110)
        sortie.get_buffer().set_text("la reponse du VTY : un bouton ci-dessus, ou une commande\n")

        def executer(port, cmd):
            if "{ms}" in cmd:
                m = re.search(r"MS '([^']+)'", vty(port, ["show ms"]))
                cmd = cmd.replace("{ms}", m.group(1) if m else "1")
            return cmd, vty(port, [cmd])

        def envoyer(cmd):
            cmd = cmd.strip()
            if not cmd:
                return
            port = port_de()
            if not port:
                self._remplir(sortie, "pas de VTY pour ce demon\n")
                return
            self._remplir(sortie, "VTY %d > %s ...\n" % (port, cmd.replace(" {ms}", "")))

            def faire():
                c, r = executer(port, cmd)
                GLib.idle_add(self._remplir, sortie, "VTY %d > %s\n%s" % (port, c, r))
            threading.Thread(target=faire, daemon=True).start()

        def maj():
            for w in ligne.get_children():
                ligne.remove(w)
            for r in (raccourcis() if callable(raccourcis) else raccourcis):
                bt = Gtk.Button(label=r.replace(" {ms}", ""))
                bt.connect("clicked", lambda _b, c=r: envoyer(c))
                ligne.add(bt)
            ligne.show_all()
        maj()
        b.raccourcis_maj = maj
        e.connect("activate", lambda w: (envoyer(w.get_text()), w.set_text("")))
        b.pack_start(e, False, False, 0)
        b.pack_start(sw, True, True, 0)
        return b

    def _onglet_core(self):
        p = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        p.set_border_width(6)
        self.core_store = Gtk.ListStore(str, str, str, str, int)   # state markup, name, process, port, port
        for nom, proc, port in CORE:
            self.core_store.append(["", nom, proc, str(port) if port else "-", port])
        vue = Gtk.TreeView(model=self.core_store)
        for i, titre in ((0, ""), (1, "demon"), (2, "processus"), (3, "VTY")):
            r = Gtk.CellRendererText()
            vue.append_column(Gtk.TreeViewColumn(titre, r, **({"markup": 0} if i == 0 else {"text": i})))
        vue.get_selection().select_path(Gtk.TreePath.new_first())
        vue.get_selection().connect("changed", lambda *_: (self.core_console.raccourcis_maj(), self.tic_journaux()))
        self.core_vue = vue
        g = Gtk.ScrolledWindow()
        g.set_size_request(300, -1)
        g.add(vue)
        p.pack1(g, False, False)
        droite = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        self.core_console = self._console(
            self._core_port, lambda: RACCOURCIS_CORE.get(self._core_choisi()[0], RACCOURCIS_DEFAUT))
        droite.pack1(self.core_console, True, False)
        bas = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.core_titre = Gtk.Label(xalign=0)
        self.core_log, sw = self._texte(160, sombre=True)
        bas.pack_start(self.core_titre, False, False, 0)
        bas.pack_start(sw, True, True, 0)
        droite.pack2(bas, True, False)
        p.pack2(droite, True, False)
        return p

    def _core_choisi(self):
        m, it = self.core_vue.get_selection().get_selected()
        return (m[it][1], m[it][2], m[it][4]) if it else (None, None, 0)

    def _core_port(self):
        return self._core_choisi()[2]

    # THE LAYER 2/3 LAUNCHER, ON ITS OWN (not tied to the launcher of the Mobile tab): pick an
    # INSTANCE among those whose firmware serves L1CTL (a socket
    # /tmp/osmocom_l2[_N] exists), pick the program, put it. One client per
    # socket: the one in place is replaced (osmo-ms-ajouter.sh changer).
    # [2026-12-04] THE PAGE IS BUILT LIKE « Telephones emules »: bold titles, a grid of choices,
    # one row of actions with the state at its end, separators, "Journal" and its list right above
    # the log. Same words too: Lancer (suggested), Programme, Vocodeur. The page used to open on a
    # folding frame with one row of four lists and four buttons, wider than the page.
    #   MS affichee            the instance the whole page is on (state, VTY console, log)
    #   Sa couche 2/3          the program and the layer 1 to put on it: Appliquer / Liberer
    # NO REDUNDANCY between the two pages: an MS is started and stopped on « Telephones emules »
    # only, the layer 2/3 of a running MS is changed here only.
    #   Le mobile du banc      MS 1 is the bench's: its step 4
    def _l23_lanceur(self, v):
        def titre(texte):
            t = Gtk.Label(xalign=0)
            t.set_markup("<b>%s</b>" % texte)
            return t

        def champ(texte):
            return Gtk.Label(label=texte, xalign=0)

        l = Gtk.Box(spacing=6)
        v.pack_start(l, False, False, 0)
        l.pack_start(titre("MS affichee"), False, False, 0)
        self.l23_inst = Gtk.ComboBoxText()
        # [2026-12-03] THE VIEW FOLLOWS THE INSTANCE. The list only holds the instances that exist now
        # (a live L1CTL socket), each with the program on it ("2 - mobile", "4 - ccch_scan"), and is
        # rebuilt by the timer when one starts, stops or changes program. Picking one moves the
        # whole tab onto it: the state line, the VTY console and the log below.
        self.l23_inst.set_tooltip_text("les MS qui existent, avec leur programme ; en choisir une bascule la console VTY et le journal "
                                       "du bas sur elle. Socket /tmp/osmocom_l2_X, VTY 4247 + 100 x (X - 1). Une nouvelle MS se lance de la page « Telephones emules ».")
        self._l23_vu = None
        self._l23_gel = False
        self.l23_inst.connect("changed", lambda *_: self._l23_choisi())
        l.pack_start(self.l23_inst, False, False, 6)
        bt = Gtk.Button.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
        bt.set_tooltip_text("relit les MS en marche")
        bt.connect("clicked", lambda *_: self.l23_lister())
        l.pack_start(bt, False, False, 0)
        self.l23_l_etat = Gtk.Label(xalign=0)
        self.l23_l_etat.set_ellipsize(Pango.EllipsizeMode.END)
        l.pack_start(self.l23_l_etat, True, True, 6)

        v.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 4)
        v.pack_start(titre("Sa couche 2/3"), False, False, 0)
        g = Gtk.Grid(column_spacing=8, row_spacing=6)
        v.pack_start(g, False, False, 0)
        # THE LAYER 1 UNDER THIS MS, one choice per MS (start.sh --ms-only X --qemu | --faketrx | --virtphy)
        g.attach(champ("Couche 1"), 0, 0, 1, 1)
        self.l23_l1 = Gtk.ComboBoxText()
        for i, t in (("qemu", "QEMU (Calypso emule, par l air)"), ("faketrx", "fake_trx (side-car)"),
                     ("virtphy", "virtphy (cellule virtuelle)")):
            self.l23_l1.append(i, t)
        self.l23_l1.set_active_id("qemu")
        self.l23_l1.set_tooltip_text("QEMU : la cellule du banc, demarre avec --bts. fake_trx : le banc demarre avec --sidecar "
                                     "et FLOTTE_FAKETRX. virtphy : la cellule virtuelle, lancee au besoin.")
        self.l23_l1.set_hexpand(True)
        g.attach(self.l23_l1, 1, 0, 1, 1)
        g.attach(champ("Programme"), 0, 1, 1, 1)
        l = Gtk.Box(spacing=6)
        g.attach(l, 1, 1, 1, 1)
        self.l23_app = Gtk.ComboBoxText()
        for i, t in (("mobile", "mobile (un telephone complet)"), ("ccch_scan", "ccch_scan (ecoute du CCCH)"),
                     ("bcch_scan", "bcch_scan (lecture du BCCH)"), ("cell_log", "cell_log (journal des cellules)")):
            self.l23_app.append(i, t)
        self.l23_app.set_active_id("mobile")
        l.pack_start(self.l23_app, True, True, 0)
        # [2026-12-03] THE VOCODER, when the layer 1 is QEMU and the program the mobile: the DSP ROM
        # (voice port of the emulated Calypso) or gapk on the host (osmo-ms-ajouter.sh, 4th argument)
        self.l23_voc = self._vocodeur_choix(l)
        self.l23_l1.connect("changed", lambda *_: self._l23_voc_maj())
        self.l23_app.connect("changed", lambda *_: self._l23_voc_maj())
        self._l23_voc_maj()
        l = Gtk.Box(spacing=6)
        v.pack_start(l, False, False, 0)
        self.l23_boutons = []
        for lab, tip, f in (("Appliquer", "met ce programme (et cette couche 1) sur la MS affichee ; seul ce qui change est refait",
                             lambda: self._l23_commande("lancer")),
                            ("Liberer le socket", "plus de couche 2/3 sur cette MS ; sa couche 1 continue",
                             lambda: self._l23_commande("liberer"))):
            bt = Gtk.Button(label=lab)
            bt.set_tooltip_text(tip)
            bt.connect("clicked", lambda _b, f=f: f())
            l.pack_start(bt, False, False, 0)
            self.l23_boutons.append(bt)
        self.l23_boutons[0].get_style_context().add_class("suggested-action")
        note = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        note.set_text("lancer ou eteindre une MS : page « Telephones emules »")
        note.get_style_context().add_class("osmo-page-resume")
        l.pack_start(note, True, True, 6)

        v.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 4)
        l = Gtk.Box(spacing=6)
        v.pack_start(l, False, False, 0)
        l.pack_start(titre("Le mobile du banc (MS 1)"), False, False, 0)
        go = Gtk.Button(label="Demarrer le mobile (etape 4)")
        go.connect("clicked", lambda *_: self.lancer(["--step", "4"]))
        stop = Gtk.Button(label="Arreter le mobile")
        r = os.path.join(RUNDIR, "mobile.pid").replace("'", "")
        stop.connect("clicked", lambda *_: self.lancer([], brut=["bash", "-c",
                     "p=$(cat '%s' 2>/dev/null) && kill $p && rm -f '%s' && echo mobile arrete" % (r, r)]))
        self.l23_etat = Gtk.Label(xalign=0)
        self.l23_etat.set_use_markup(True)
        l.pack_start(go, False, False, 6)
        l.pack_start(stop, False, False, 0)
        l.pack_start(self.l23_etat, True, True, 6)
        v.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 4)
        return titre

    @staticmethod
    def _l23_prog(n):
        """(program, layer 1) on instance n - "aucune" when nothing holds its socket. Files only."""
        e = {}
        try:
            with open("/run/osmo-ms/ms-%d.env" % n) as f:
                e = dict(l.strip().split("=", 1) for l in f if "=" in l)
        except (OSError, ValueError):
            pass
        if e.get("L1") in ("faketrx", "virtphy"):
            return e.get("APP") or "aucune", e["L1"]
        try:
            with open("/tmp/c54x-pont%s/mobile.pid" % ("" if n == 1 else n)) as f:
                pid = int(f.read().strip())
            with open("/proc/%d/cmdline" % pid, "rb") as f:
                mots = f.read().decode("utf-8", "replace").split("\0")
        except (OSError, ValueError):
            return "aucune", "qemu"
        for m in mots:
            if m and not re.match(r"^(stdbuf|-oL|-eL|chrt|taskset|-f|-c|[0-9,-]+)$", m):
                return os.path.basename(m), "qemu"
        return "aucune", "qemu"

    def _l23_n(self):
        """The instance the tab is on (1, the bench's mobile, while nothing is chosen)."""
        n = self.l23_inst.get_active_id() if getattr(self, "l23_inst", None) is not None else None
        return int(n) if n and n.isdigit() else 1

    def _l23_port(self):
        """VTY of the chosen instance: only mobile and bcch_scan have one."""
        n = self._l23_n()
        if n == 1:
            return port_mobile()
        return 4247 + 100 * (n - 1) if self._l23_prog(n)[0] in ("mobile", "bcch_scan") else 0

    @staticmethod
    def _vocodeur_choix(boite):
        """The "Vocodeur" list (rom | gapk), packed in boite."""
        boite.pack_start(Gtk.Label(label="Vocodeur"), False, False, 6)
        c = Gtk.ComboBoxText()
        c.append("rom", "ROM du DSP")
        c.append("gapk", "gapk (hote)")
        c.set_active_id("rom")
        c.set_tooltip_text("qui code la voix d un mobile sur QEMU : la ROM du DSP emule (port voix du Calypso, le defaut) "
                           "ou gapk sur l hote (le mobile garde son io-handler gapk, port voix ferme)")
        boite.pack_start(c, False, False, 0)
        return c

    def _l23_voc_maj(self):
        """The vocoder only means something for a mobile on a QEMU layer 1."""
        if getattr(self, "l23_voc", None) is None or getattr(self, "l23_app", None) is None:
            return
        self.l23_voc.set_sensitive((self.l23_l1.get_active_id() or "qemu") == "qemu"
                                   and (self.l23_app.get_active_id() or "mobile") == "mobile")

    def l23_lister(self, doux=False):
        """Only what exists: a live L1CTL socket. doux (the timer): nothing is redone when the
        list has not changed, and the chosen instance stays chosen."""
        lignes = []
        for n in range(1, 17):
            if not os.path.exists("/tmp/osmocom_l2%s" % ("" if n == 1 else "_%d" % n)):
                continue
            prog, l1 = self._l23_prog(n)
            if l1 == "qemu" and not self._mo_vivant(n):
                continue                        # a socket left behind by a stopped chain
            lignes.append((str(n), "%d - %s%s" % (n, "pas de couche 2/3" if prog == "aucune" else prog,
                                                  "" if l1 == "qemu" else " (%s)" % l1)))
        if doux and lignes == self._l23_vu:
            return False
        self._l23_vu = lignes
        avant = self.l23_inst.get_active_id()
        ids = [i for i, _t in lignes]
        self._l23_gel = True
        self.l23_inst.remove_all()
        for i, t in lignes:
            self.l23_inst.append(i, t)
        apres = avant if avant in ids else ("1" if "1" in ids else ids[0] if ids else None)
        if apres:
            self.l23_inst.set_active_id(apres)
        jn = getattr(self, "l23_jn", None)
        if jn is not None:                      # the same instances, by the name of their program
            jn.remove_all()
            for i, t in lignes:
                jn.append(i, "%s (MS %s)" % (t.split(" - ", 1)[1], i))
            if apres:
                jn.set_active_id(apres)
        self._l23_gel = False
        if not ids:
            self.l23_l_etat.set_markup(style.tm('<span foreground="#888888">●</span> aucune MS en marche : demarrer le banc, '
                                       'puis lancer une MS de la page « Telephones emules »'))
        elif apres != avant or not doux:
            self._l23_choisi()
        return False

    def _l23_jn_choisi(self):
        """The "Journal" list: the tab moves onto the instance of that log."""
        n = self.l23_jn.get_active_id()
        if not self._l23_gel and n and n != self.l23_inst.get_active_id():
            self.l23_inst.set_active_id(n)      # -> _l23_choisi

    def _l23_choisi(self):
        """Another instance chosen: the state line, and the log below starts over on it."""
        if self._l23_gel:
            return
        jn, n = getattr(self, "l23_jn", None), self.l23_inst.get_active_id()
        if jn is not None and n and jn.get_active_id() != n:
            self._l23_gel = True
            jn.set_active_id(n)
            self._l23_gel = False
        self._l23_etat()
        self.tic_journaux()

    def _l23_etat(self):
        n = self.l23_inst.get_active_id()
        if not n:
            return
        l1 = _cmd(["bash", MS_AJOUTER, "l1", n], timeout=5).strip() or "arret"
        qui = _cmd(["bash", MS_AJOUTER, "l23", n], timeout=5).strip() or "inconnu"
        vty = 4247 + 100 * (int(n) - 1)
        if l1 == "arret":
            self.l23_l_etat.set_markup(style.tm('<span foreground="#888888">●</span> MS %s eteinte (socket /tmp/osmocom_l2_%s, VTY %d)') % (n, n, vty))
            return
        self.l23_l1.set_active_id(l1)
        self.l23_l_etat.set_markup('<span foreground="%s">●</span> MS %s : couche 1 %s, socket /tmp/osmocom_l2%s, %s' % (
            style.tm("#888888") if qui == "aucune" else style.tm("#50FA7B"), n, l1, "" if n == "1" else "_" + n,
            "aucune couche 2/3" if qui == "aucune" else "%s%s" % (
                GLib.markup_escape_text(qui), " (telnet 127.0.0.1 %d)" % vty if qui in ("mobile", "bcch_scan") else "")))

    def _l23_commande(self, quoi):
        n = self.l23_inst.get_active_id()
        if not n or getattr(self, "l23_occupe", False):
            return
        if n == "1":            # the bench's own instance: its step 4, as the buttons below
            self.l23_l_etat.set_text("MS 1 : utiliser « Demarrer le mobile » / « Arreter le mobile » ci-dessous")
            return
        app = self.l23_app.get_active_id() or "mobile"
        seule = 2 <= int(n) <= 5     # the MS this launcher starts and stops itself
        if quoi == "lancer":
            voc = self.l23_voc.get_active_id() or "rom"
            argv = ["lancer", n, app, self.l23_l1.get_active_id() or "qemu", voc] if seule else ["changer", n, app, voc]
        elif quoi == "liberer":
            argv = ["changer", n, "aucune"]
        else:
            return
        self.l23_occupe = True
        for bt in self.l23_boutons:
            bt.set_sensitive(False)

        def apres(_rc):
            self.l23_occupe = False
            for bt in self.l23_boutons:
                bt.set_sensitive(True)
            self.l23_lister()
        self.lancer([], argv=["bash", MS_AJOUTER] + argv, cwd=REPO, root=True, env={"GSM_ROOT": GSM_ROOT}, apres=apres)

    def _onglet_l23(self):
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        titre = self._l23_lanceur(b)
        # [2026-12-03] THE LOG SHOWN, one list right above it: "mobile (MS 1)", "ccch_scan (MS 2)"...
        # It is the "MS affichee" list by the name of the program: each follows the other.
        self.l23_jn = Gtk.ComboBoxText()
        self.l23_jn.set_tooltip_text("le journal affiche en bas : celui du programme de couche 2/3 de chaque MS en marche "
                                     "(mobile, ccch_scan, bcch_scan, cell_log)")
        self.l23_jn.connect("changed", lambda *_: self._l23_jn_choisi())
        p = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        b.pack_start(p, True, True, 0)
        haut = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        haut.pack_start(titre("Console VTY"), False, False, 0)
        haut.pack_start(self._console(self._l23_port, RACCOURCIS_MOBILE), True, True, 0)
        p.pack1(haut, True, False)
        bas = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        lj = Gtk.Box(spacing=6)
        lj.pack_start(titre("Journal"), False, False, 0)
        lj.pack_start(self.l23_jn, False, False, 6)
        bas.pack_start(lj, False, False, 0)
        self.l23_log, sw = self._texte(160, sombre=True)
        bas.pack_start(sw, True, True, 0)
        p.pack2(bas, True, False)
        return b

    def _onglet_install(self):
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        b.set_border_width(6)
        haut = Gtk.Box(spacing=6)
        b.pack_start(haut, False, False, 0)
        boutons = (("Verifier", "install.sh --check (sans root)", lambda: self.install_verifier()),
                   ("Installer l'etape", "install.sh --only <etape>", lambda: self._install(["--only", self._etape()])),
                   ("Reinstaller l'etape", "install.sh --only <etape> --reinstall",
                    lambda: self._install(["--only", self._etape(), "--reinstall"])),
                   ("Simulation", "install.sh --dry-run : parcourt tout, sans effet", lambda: self._install(["--dry-run"], root=False)),
                   ("Tout installer", "install.sh : toutes les etapes, dans l'ordre", lambda: self._install([])))
        for lab, tip, f in boutons:
            bt = Gtk.Button(label=lab)
            bt.set_tooltip_text(tip)
            bt.connect("clicked", lambda _b, f=f: f())
            haut.pack_start(bt, False, False, 0)
        self.install_racine = Gtk.Label(xalign=0)
        haut.pack_end(self.install_racine, False, False, 0)
        p = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        b.pack_start(p, True, True, 0)
        # state markup, slug, label, mandatory, after, state text
        self.install_store = Gtk.ListStore(str, str, str, str, str, str)
        vue = Gtk.TreeView(model=self.install_store)
        for i, titre in ((0, ""), (1, "etape"), (2, "description"), (3, ""), (4, "apres"), (5, "etat")):
            vue.append_column(Gtk.TreeViewColumn(titre, Gtk.CellRendererText(), **({"markup": 0} if i == 0 else {"text": i})))
        vue.connect("row-activated", lambda *_: self._install(["--only", self._etape()]))
        self.install_vue = vue
        sw = Gtk.ScrolledWindow()
        sw.set_size_request(-1, 260)
        sw.add(vue)
        p.pack1(sw, False, False)
        self.install_log, sw2 = self._texte(200, sombre=True)
        p.pack2(sw2, True, False)
        return b

    def _etape(self):
        m, it = self.install_vue.get_selection().get_selected()
        return m[it][1] if it else ""

    @staticmethod
    def _sans_couleur(txt):
        return re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", txt)

    def install_lister(self):
        try:
            out = subprocess.run(["bash", INSTALL_SH, "--list"], capture_output=True, text=True, timeout=20,
                                 env=dict(os.environ, NO_COLOR="1"), cwd=REPO).stdout
        except (OSError, subprocess.TimeoutExpired) as e:
            self._ecrire_install("install.sh --list : %s\n" % e)
            return
        self.install_store.clear()
        for l in self._sans_couleur(out).splitlines():
            m = re.match(r"^\s{2}(\S+)\s+(.+?)\s{2,}(obligatoire|optionnelle)(?:\s+apres:\s*(.*))?$", l)
            if m:
                self.install_store.append(["", m.group(1), m.group(2), m.group(3), m.group(4) or "", ""])
        r = re.search(r"GSM_ROOT\s*=\s*(\S+)", out)
        self.install_racine.set_text("GSM_ROOT = %s" % (r.group(1) if r else os.environ.get("GSM_ROOT", "/opt/GSM")))
        if len(self.install_store):
            self.install_vue.get_selection().select_path(Gtk.TreePath.new_first())
        self.install_verifier()

    def install_verifier(self):
        def faire():
            try:
                out = subprocess.run(["bash", INSTALL_SH, "--check"], capture_output=True, text=True, timeout=120,
                                     env=dict(os.environ, NO_COLOR="1"), cwd=REPO).stdout
            except (OSError, subprocess.TimeoutExpired) as e:
                out = "install.sh --check : %s\n" % e
            GLib.idle_add(self._etats_install, self._sans_couleur(out))
        threading.Thread(target=faire, daemon=True).start()

    def _etats_install(self, out):
        etats = {}
        for l in out.splitlines():
            m = re.match(r"^\[\s*(OK|----|\?|KO|!!)?\s*\]\s+(.+?)\s+\(([^)]*)\)\s*$", l)
            if m:
                etats[m.group(2)] = (m.group(1) or "?", m.group(3))
        couleurs = {"OK": style.tm("#50FA7B"), "----": style.tm("#FF5555"), "?": style.tm("#F1FA8C")}
        for row in self.install_store:
            code, txt = etats.get(row[2], ("?", ""))
            row[0] = '<span foreground="%s">●</span>' % couleurs.get(code, style.tm("#FF5555"))
            row[5] = txt
        self._remplir(self.install_log, "$ install.sh --check\n" + out)
        return False

    def _ecrire_install(self, txt):
        self._ajouter_couleur(self.install_log, txt)
        return False

    def _install(self, args, root=True):
        if "--only" in args and not self._etape():
            self._ecrire_install("choisir une etape dans la liste\n")
            return
        argv = ["bash", INSTALL_SH] + args
        self._remplir(self.install_log, "$ %s%s\n" % (" ".join(argv), "   [root]" if root else ""))
        self.lancer([], argv=argv, cwd=REPO, ecrire=self._ecrire_install, root=root, env={"GSM_ROOT": GSM_ROOT},
                    apres=lambda rc: self.install_verifier())

    # ══ THE FIRMWARES of the Mobile tab (its launcher: _onglet_mobile) ═════
    # tools/osmo-firmware-seul.sh lists them (liste) and reads the state of an instance (status):
    # the two lists are what it finds on the disk when the tab opens ("Relire" reads them again),
    # "Lancer" is greyed for a file the bench cannot load, with the reason below. Root actions go
    # through the window's helper, their output into the tab; the screens open as the desktop user.
    # THE SKINS of the phone window: the ones present in data/ (a photo zone file
    # <skin>-zones.json) that osmo-c123-gtk.py knows. With more than one, two
    # arrows next to the list switch from one to the next.
    SKINS_NOMS = {"c123": "Motorola C123", "c139": "Motorola C139", "c115": "Motorola C115",
                  "j100": "Sony Ericsson J100i", "k220": "Sony Ericsson K220i", "c155": "Motorola C155 (dessin)",
                  "dpl10": "Pirelli DP-L10 (dessin)"}

    def _skins(self):
        # every data/<skin>-zones.json: a skin dropped there shows without touching this file
        d = os.path.join(REPO, "data")
        ks = sorted(os.path.basename(f)[:-len("-zones.json")] for f in glob.glob(os.path.join(d, "*-zones.json")))
        for k in ks:
            self.SKINS_NOMS.setdefault(k, k.upper())
        return ks

    def _skin_choix(self, boite, change):
        """Packs « Habillage », the list and - with several skins - the two arrows; returns the list."""
        boite.pack_start(Gtk.Label(label="Habillage"), False, False, 0)
        combo = Gtk.ComboBoxText()
        combo.append("auto", "selon le firmware")
        skins = self._skins()
        for k in skins:
            combo.append(k, self.SKINS_NOMS[k])
        combo.set_active_id("auto")
        combo.set_tooltip_text("la photo du telephone autour de son ecran")
        ids = ["auto"] + skins

        def tourner(pas):
            i = ids.index(combo.get_active_id() or "auto")
            combo.set_active_id(ids[(i + pas) % len(ids)])
        if len(skins) > 1:
            for fleche, pas, tip in (("go-previous-symbolic", -1, "habillage precedent"), ("go-next-symbolic", 1, "habillage suivant")):
                bt = Gtk.Button.new_from_icon_name(fleche, Gtk.IconSize.BUTTON)
                bt.set_tooltip_text(tip)
                bt.connect("clicked", lambda _b, pas=pas: tourner(pas))
                boite.pack_start(bt, False, False, 0)
                if pas == -1:
                    boite.pack_start(combo, True, True, 0)
        else:
            boite.pack_start(combo, True, True, 0)
        combo.connect("changed", lambda *_: change())
        return combo

    def fw_lister(self):
        """The models and their firmwares, read from the disk (osmo-firmware-seul.sh liste)."""
        try:
            r = subprocess.run(["bash", FW_SEUL, "liste"], capture_output=True, text=True, timeout=20,
                               env=dict(os.environ, GSM_ROOT=GSM_ROOT), cwd=REPO)
            out, err = r.stdout, r.stderr
        except (OSError, subprocess.TimeoutExpired) as e:
            out, err = "", "%s liste : %s\n" % (FW_SEUL, e)
        elfs = {}
        for l in out.splitlines():
            c = l.split("\t")
            if len(c) >= 5:
                elfs.setdefault(c[0], []).append((os.path.basename(c[3]), c[1], c[2], c[4] == "oui", c[5] if len(c) > 5 else ""))
        avant = self.fw_modele.get_active_id()
        self.mg_b_installer2.set_visible("magnetite" not in elfs)
        self.fw_elfs = elfs
        self.fw_modele.remove_all()
        for m in sorted(elfs):
            self.fw_modele.append(m, "%s  -  %s" % (FW_MODELES[m], m) if m in FW_MODELES else m)
        if elfs:
            self.fw_modele.set_active_id(avant if avant in elfs else "compal_e88" if "compal_e88" in elfs else sorted(elfs)[0])
        else:
            self.fw_fichier.remove_all()
            self.fw_note.set_text((err.strip() + "\n" if err.strip() else "") +
                                  "Aucun firmware dans %s : les installer d abord (onglet Installation)."
                                  % os.path.join(GSM_ROOT, "firmware", "board"))
            self._mo_boutons()
        self.fw_etat_lire()
        return False

    def _fw_modele_choisi(self):
        liste = self.fw_elfs.get(self.fw_modele.get_active_id() or "", [])
        self.fw_fichier.remove_all()
        for fichier, app, variante, ok, _note in liste:
            self.fw_fichier.append(fichier, fichier if variante == "flash" else
                                   "%s (%s)%s" % (app, variante or "?", "" if ok else "  -  non lancable ici"))
        noms = [f[0] for f in liste]
        lancables = [f[0] for f in liste if f[3]]
        # the layer1 of a mobile first, else the application "that works", else the first loadable
        defaut = next((f for f in ("layer1.highram.elf", "rssi.highram.elf") if f in lancables), (lancables or noms or [None])[0])
        if defaut:
            self.fw_fichier.set_active_id(defaut)
        else:
            self._fw_fichier_choisi()

    def _fw_choisi(self):
        """(model, file, launchable, note) of the two lists, or None."""
        m, f = self.fw_modele.get_active_id(), self.fw_fichier.get_active_id()
        for fichier, _app, _variante, ok, note in self.fw_elfs.get(m or "", []):
            if fichier == f:
                return m, fichier, ok, note
        return None

    def _fw_app(self, c):
        """The application of a (model, file, ...) choice: "layer1", "rssi", "magnetite"..."""
        for fichier, app, _variante, _ok, _note in self.fw_elfs.get(c[0], []) if c else []:
            if fichier == c[1]:
                return app
        return ""

    def _fw_fichier_choisi(self):
        c = self._fw_choisi()
        # THE PROGRAM LIST FOLLOWS THE KIND OF FIRMWARE (rebuilt when the kind changes, the choice
        # kept within a kind): a layer1 takes a layer-2/3 program; Magnetite is « ms-magnetite »
        # (where the others say « mobile »: its stack is in the firmware, start.sh --ms-only X
        # --ms-magnetite); the others speak no L1CTL: « aucun ».
        genre = self._mo_genre()
        if genre != getattr(self, "_mo_app_genre", None):
            self._mo_app_genre = genre
            self.mo_app.remove_all()
            for i, t in {"layer1": self.MO_PROGRAMMES,
                         "magnetite": (("ms-magnetite", "ms-magnetite (le telephone complet, pile dans le firmware)"),),
                         }.get(genre, (("aucun", "aucun (le firmware seul)"),)):
                self.mo_app.append(i, t)
            self.mo_app.set_active(0)
            if genre == "magnetite" and "2" in [i for i, _t in (self._mo_x_vu or [])]:
                self.mo_x.set_active_id("2")    # where start.sh --ms-magnetite puts it
        self.mo_app.set_sensitive(genre == "layer1")
        self._mo_pret = False
        if c is None:
            self.fw_note.set_text("")
        elif not c[2]:
            self.fw_note.set_markup(style.tm('<span foreground="#FF5555">Non lancable ici</span> : %s. Choisir une variante highram.')
                                    % GLib.markup_escape_text(c[3]))
        elif c[3]:
            self.fw_note.set_markup(style.tm('<span foreground="#F1FA8C">Attention</span> : %s.') % GLib.markup_escape_text(c[3]))
        else:
            self._mo_pret = True
        self._mo_voc_maj()
        self._mo_boutons()

    # THE RULE OF THE LAUNCHER, in one place (the firmware decides, then the program):
    #   layer1     a layer-2/3 program goes over it (mobile, ccch_scan, bcch_scan, cell_log, or
    #              « aucun »); the vocoder only counts for the mobile (the scanners do not speak):
    #              ROM of the DSP by default, gapk on the host.
    #   Magnetite  the stack is in the firmware: no program; the vocoder counts: gapk (the host,
    #              the default: the ROM codec does not keep up in the emulated DSP) or ROM.
    #   the others (rssi, hello_world, menu, loader...): no program, no voice - ROM, greyed.
    def _mo_genre(self):
        c = self._fw_choisi()
        g = self._fw_app(c) if c else ""
        return g if g in ("layer1", "magnetite") else "autre"

    def _mo_voc_maj(self):
        if getattr(self, "mo_voc", None) is None:
            return
        genre = self._mo_genre()
        app = self.mo_app.get_active_id() or "mobile"
        if genre != getattr(self, "_mo_voc_genre", None):       # the default follows the KIND of firmware;
            self._mo_voc_genre = genre                          # within a kind the choice made is kept
            self.mo_voc.set_active_id("gapk" if genre == "magnetite" else "rom")
        self.mo_voc.set_sensitive(genre == "magnetite" or (genre == "layer1" and app == "mobile"))
        if getattr(self, "_mo_pret", False):
            voc = {"rom": "ROM du DSP", "gapk": "gapk (hote)"}.get(self.mo_voc.get_active_id() or "rom")
            if genre == "magnetite":
                quoi = "Magnetite (start.sh --ms-only %s --ms-magnetite %s), vocodeur %s" % (
                    self.mo_x.get_active_id() or "2", "--gapk" if self.mo_voc.get_active_id() == "gapk" else "--vocoder-rom", voc)
            elif genre == "layer1" and app == "mobile":
                quoi = "le layer1 puis mobile dessus, vocodeur %s" % voc
            elif genre == "layer1" and app != "aucun":
                quoi = "le layer1 puis %s dessus (pas de voix)" % app
            else:
                quoi = "le firmware seul (ni couche 2/3 ni voix)"
            self.fw_note.set_text("Pret : « Lancer » demarre %s ; le telephone s affiche tout seul." % quoi)

    @staticmethod
    def _mg_pid():
        """Pid of the Magnetite QEMU if it lives (root process seen from the desktop user: EPERM = alive)."""
        try:
            with open(MG_PID) as f:
                p = int(f.read().strip())
            os.kill(p, 0)
        except PermissionError:
            return p
        except (OSError, ValueError):
            return None
        return p

    def _fw_tic(self):
        if self.onglets.get_nth_page(self.onglets.get_current_page()) is self.mo_page:
            self.fw_etat_lire()
        return True

    def fw_etat_lire(self):
        """State of the chosen instance (osmo-firmware-seul.sh status, no root), read in a thread:
        the firmware loaded there, whoever launched it."""
        if getattr(self, "_fw_lecture", False):
            return
        self._fw_lecture = True
        inst = self._fw_inst()

        def faire():
            GLib.idle_add(self._fw_etat_montrer, _cmd(["env", "OSMO_FW_INSTANCE=%s" % inst, "bash", FW_SEUL, "status"], timeout=10))
        threading.Thread(target=faire, daemon=True).start()

    def _fw_inst(self):
        """The instance chosen in the launcher (FW_INSTANCE while it is not built)."""
        c = getattr(self, "mo_x", None)
        n = c.get_active_id() if c is not None else None
        return n if n and n.isdigit() else str(FW_INSTANCE)

    def _fw_etat_montrer(self, out):
        self._fw_lecture = False
        premiere = (out.splitlines() or [""])[0].replace("[firmware seul] ", "")
        self.fw_marche = premiere.startswith("en marche")
        air = "sur l air du banc" in out
        self.fw_etat.set_markup('<span foreground="%s">●</span> %s%s' % (
            style.tm("#50FA7B") if self.fw_marche else style.tm("#FF5555"), GLib.markup_escape_text(premiere or "etat inconnu"),
            " - sur l air du banc" if air else ""))
        self.fw_etat.set_tooltip_text(out)
        self._mo_boutons()
        return False

    # ── the serial console of a lone firmware: osmocon prints what the phone sends as
    # « got N bytes from modem, data looks like: 4c 61 ... »; those bytes are put back into
    # text, the other lines (osmocon's own) are shown as they are ────────────
    _FW_OCTETS = re.compile(r"^got \d+ bytes from modem, data looks like: ((?:[0-9a-f]{2} )+)")

    def _fw_console(self, txt):
        sortie = []
        for l in txt.split("\n"):
            m = self._FW_OCTETS.match(l)
            if m:
                sortie.append(bytes.fromhex(m.group(1).replace(" ", "")).decode("latin1"))
            elif not l.startswith("got "):
                sortie.append(l + "\n")
        return "".join(c for c in "".join(sortie) if c in "\n\t" or 32 <= ord(c) < 127)

    # one skin per board (the osmocom-bb directory of the firmware): « selon le firmware »
    # shows the phone the firmware was built for, when its photo is in data/
    FW_SKINS = {"compal_e88": "c123", "compal_e86": "c139", "compal_e99": "c155", "pirelli_dpl10": "dpl10",
                "se_j100": "j100", "se_k2xx": "k220", "magnetite": "c139"}

    @staticmethod
    def _mo_marque(n):
        """What was loaded in instance n: ("seul" | "ms", model, file), from the mark its launcher
        left in the RUNDIR (osmo-firmware-seul.sh: firmware-seul; osmo-ms-ajouter.sh: firmware-ms)."""
        d = "/tmp/c54x-pont%s" % ("" if str(n) == "1" else n)
        for genre in ("seul", "ms"):
            try:
                with open("%s/firmware-%s" % (d, genre)) as f:
                    mots = f.read(200).split()
            except OSError:
                continue
            return genre, mots[0] if mots else "", mots[1] if len(mots) > 1 else ""
        # [2026-12-04] THE MAGNETITE OF THE BENCH (start.sh --ms-magnetite, « Demarrer le banc pour Magnetite »)
        # leaves no mark: it is the phone of the bench itself, and it was taken for the osmocom
        # mobile (its empty osmocon.log, the C123 image). Its QEMU runs a flash image (-drive
        # if=pflash), which no osmocom firmware does: ("banc", "magnetite", ...).
        try:
            with open(d + "/qemu.pid") as f, open("/proc/%d/cmdline" % int(f.read().split()[0]), "rb") as c:
                if b"if=pflash" in c.read():
                    return "banc", "magnetite", "c139-flash.img"
        except (OSError, ValueError, IndexError):
            pass
        return None

    def _mo_skin_de(self, marque):
        k = self.mo_skin.get_active_id() or "auto"
        if k != "auto":
            return k
        k = self.FW_SKINS.get(marque[1]) if marque else None
        return k if k and k in self._skins() else "auto"

    def mo_lancer(self):
        """« Lancer »: the chosen firmware in the chosen instance. With a program, the MS (its SIM,
        its layer 2/3 over the layer1: osmo-ms-ajouter.sh lancer); with « aucun », the firmware
        alone (osmo-firmware-seul.sh start). What ran in the instance is stopped first."""
        c, x = self._fw_choisi(), self.mo_x.get_active_id() or ""
        if c is None or not c[2] or not x.isdigit() or x == "1":
            return
        app = self.mo_app.get_active_id() or "mobile"
        if self._fw_app(c) == "magnetite":
            # as the bench does it: start.sh --ms-only X --ms-magnetite --gapk | --vocoder-rom
            self._mo_commande(["--ms-only", x, "--ms-magnetite",
                               "--gapk" if (self.mo_voc.get_active_id() or "gapk") == "gapk" else "--vocoder-rom"],
                              script=os.path.join(REPO, "start.sh"),
                              env={"MAGNETITE_FLASH": os.path.join(GSM_ROOT, "firmware", "magnetite", c[1])}, voulu=x)
        elif app == "aucun" or self._fw_app(c) != "layer1":
            self._mo_commande(["start", c[0], c[1]], script=FW_SEUL, env={"OSMO_FW_INSTANCE": x}, voulu=x)
        else:
            self._mo_commande(["lancer", x, app, "qemu", self.mo_voc.get_active_id() or "rom", "%s/%s" % (c[0], c[1])])

    def mo_arreter(self):
        x = self.mo_x.get_active_id() or ""
        if not x.isdigit() or x == "1":
            return
        m = self._mo_marque(x)
        if m and m[0] == "seul":
            self._mo_commande(["stop"], script=FW_SEUL, env={"OSMO_FW_INSTANCE": x})
        else:
            self._mo_commande(["arreter", x])

    def mo_ajouter(self):
        """One more phone (instances 5 and up), on the chosen firmware when it is a layer1."""
        c = self._fw_choisi()
        fw = ["--firmware", "%s/%s" % (c[0], c[1])] if c and c[2] and self._fw_app(c) == "layer1" else []
        self._mo_commande(["ajouter", "--sans-ecran"] + fw)

    def mg_installer(self):
        if self.mg_occupe:
            return
        self.mg_occupe = True
        self.fw_note.set_markup(style.tm('<span foreground="#F1FA8C">●</span> installation de Magnetite en cours (long : la sortie est ci-dessous)...'))

        def apres(_rc):
            self.mg_occupe = False
            self.fw_lister()
            self.fw_note.set_text("Magnetite installe : il est dans la liste des telephones." if os.path.isfile(MG_IMG) else
                                  "Installation non aboutie : l image %s n existe pas (sortie : page Journaux, « Fenetre »)." % MG_IMG)
        self._mo_commande(["--magnetite"], script=os.path.join(REPO, "addition.sh"), apres=apres)

    # ══ MOBILE: the phones and their firmwares - ONE launcher, one phone shown ══
    # [2026-12-04] The tabs « Firmware » and « Mobile » are one. ONE launcher: the phone model
    # and the firmware (two lists read from $GSM_ROOT/firmware/board and the Magnetite images,
    # tools/osmo-firmware-seul.sh liste), the instance (with what runs there), the layer-2/3
    # program and the vocoder. « Lancer » starts
    #   - a layer1 with a program: the MS, its SIM and its layer 2/3 (osmo-ms-ajouter.sh lancer
    #     X APP qemu VOC MODEL/FILE), same BTS, same ARFCN, socket /tmp/osmocom_l2_X;
    #   - any firmware with « aucun » (rssi, hello_world, menu, loader, Magnetite, or a layer1
    #     left without layer 2/3): the firmware alone (osmo-firmware-seul.sh start).
    # « Ajouter un telephone » is osmo-ms-ajouter.sh ajouter: one more phone with its own SIM
    # (instances 5 and up), on the chosen firmware when it is a layer1.
    # ONE phone shown: the photo of the chosen instance with its live screen and its keys is
    # tools/osmo-c123-gtk.py --plug, embedded here (Gtk.Socket), in the skin of its board; next to
    # it the output of the running command, then the osmocon log of that instance (the serial
    # console put back into text for a lone firmware, the rvinterf traces for Magnetite).
    MO_PROGRAMMES = (("mobile", "mobile (un telephone complet)"), ("ccch_scan", "ccch_scan (ecoute du CCCH)"),
                     ("bcch_scan", "bcch_scan (lecture du BCCH)"), ("cell_log", "cell_log (journal des cellules)"),
                     ("aucun", "aucun (le firmware seul)"))

    def _onglet_mobile(self):
        # [2026-12-04] TWO COLUMNS. On the left THE PHONE SHOWN, full height on the instrument
        # surface: which one, its photo and live screen, its skin, switching it off. On the right
        # what one DOES, top to bottom: launch a phone (a form: model, firmware, instance, program,
        # vocoder), the phones added on the cell of the bench, then the log of the phone shown.
        # The long sentences that explained each block are the tooltips of their titles.
        b = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        self.mo_page = b
        self.mo_proc = None
        self.mo_occupe = False
        self.mg_occupe = False
        self.fw_elfs = {}           # model -> [(file, app, variant, launchable, note)]
        self.fw_marche = False

        def titre(texte, aide):
            t = Gtk.Label(xalign=0)
            t.set_markup("<b>%s</b>" % texte)
            t.set_tooltip_text(aide)
            return t

        def champ(texte):
            return Gtk.Label(label=texte, xalign=0)

        # ── left: the phone shown ───────────────────────────────────────────
        gauche = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        b.pack_start(gauche, False, False, 0)
        gauche.pack_start(titre("Telephone affiche", "le telephone montre ici, avec son ecran vivant et son clavier ; "
                                "son journal est a droite"), False, False, 0)
        self.mo_qui = Gtk.ComboBoxText()
        self.mo_qui.connect("changed", lambda *_: self.mo_afficher())
        gauche.pack_start(self.mo_qui, False, False, 0)
        self.mo_cadre = Gtk.ScrolledWindow()
        self.mo_cadre.get_style_context().add_class("osmo-instrument")
        self.mo_cadre.set_size_request(290, 300)
        gauche.pack_start(self.mo_cadre, True, True, 0)
        l = Gtk.Box(spacing=6)
        gauche.pack_start(l, False, False, 0)
        self.mo_skin = self._skin_choix(l, self.mo_afficher)
        self.mo_b_retirer = Gtk.Button(label="Eteindre ce telephone")
        self.mo_b_retirer.set_tooltip_text("eteint le telephone affiche, s il a ete ajoute d ici")
        self.mo_b_retirer.connect("clicked", lambda *_: self.mo_retirer())
        gauche.pack_start(self.mo_b_retirer, False, False, 0)

        # ── right: launch a phone ───────────────────────────────────────────
        droite = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        b.pack_start(droite, True, True, 0)
        droite.pack_start(titre("Lancer un telephone emule",
                                "un firmware dans une instance : un telephone emule de plus a cote du banc (il ecoute l air "
                                "du banc s il tourne), seul ou avec sa couche 2/3"), False, False, 0)
        g = Gtk.Grid(column_spacing=8, row_spacing=6)
        droite.pack_start(g, False, False, 0)
        g.attach(champ("Telephone"), 0, 0, 1, 1)
        self.fw_modele = Gtk.ComboBoxText()
        self.fw_modele.set_tooltip_text("les dossiers de %s, et Magnetite (le vrai firmware TI du C139) s il est installe"
                                        % os.path.join(GSM_ROOT, "firmware", "board"))
        self.fw_modele.connect("changed", lambda *_: self._fw_modele_choisi())
        self.fw_modele.set_hexpand(True)
        g.attach(self.fw_modele, 1, 0, 1, 1)
        g.attach(champ("Firmware"), 0, 1, 1, 1)
        self.fw_fichier = Gtk.ComboBoxText()
        self.fw_fichier.set_tooltip_text("les .elf du telephone choisi : application (variante)")
        self.fw_fichier.connect("changed", lambda *_: self._fw_fichier_choisi())
        self.fw_fichier.set_hexpand(True)
        g.attach(self.fw_fichier, 1, 1, 1, 1)
        bt = Gtk.Button.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
        bt.set_tooltip_text("relit les firmwares presents sur le disque et les telephones en marche")
        bt.connect("clicked", lambda *_: self.mo_ouvrir())
        g.attach(bt, 2, 0, 1, 1)
        g.attach(champ("Instance"), 0, 2, 1, 1)
        # EVERY INSTANCE, WITH WHAT RUNS THERE NOW: the list is rebuilt by _mo_tic when an instance
        # starts or stops (1 is the bench's own: shown, nothing is launched in it from here)
        self.mo_x = Gtk.ComboBoxText()
        self._mo_x_vu = None
        self.mo_x.set_tooltip_text("l instance Calypso (MS X) ou tourne ce firmware : son socket est /tmp/osmocom_l2_X ; plusieurs "
                                   "firmwares = plusieurs instances. La liste suit ce qui tourne dans chacune : prendre une "
                                   "instance libre (2 et 3 sont aussi celles du mobile du banc et du telephone du TS1 ; "
                                   "ce qui tourne dans l instance choisie est arrete d abord)")
        g.attach(self.mo_x, 1, 2, 1, 1)
        g.attach(champ("Programme"), 0, 3, 1, 1)
        l = Gtk.Box(spacing=6)
        g.attach(l, 1, 3, 1, 1)
        self.mo_app = Gtk.ComboBoxText()
        for i, t in self.MO_PROGRAMMES:
            self.mo_app.append(i, t)
        self.mo_app.set_active_id("mobile")
        self._mo_app_genre = "layer1"
        self.mo_app.set_tooltip_text("la couche 2/3 posee sur un firmware layer1 (start.sh --ms-only X --<programme>) ; rssi, "
                                     "hello_world, menu, loader et Magnetite n en ont pas : « aucun », liste grisee. Elle se "
                                     "change aussi de la page « Couche 2/3 », en choisissant cette instance")
        l.pack_start(self.mo_app, True, True, 0)
        self.mo_voc = self._vocodeur_choix(l)       # these MS are QEMU chains
        self.mo_voc.set_tooltip_text("qui code la voix : la ROM du DSP emule ou gapk sur l hote. Mobile sur un layer1 : ROM par "
                                     "defaut. Magnetite : gapk par defaut (le codec ROM ne tient pas le temps reel dans le DSP "
                                     "emule ; la voix est alors codee par le pont si le banc tourne en --ms-magnetite --gapk). "
                                     "Grise quand rien ne parle (ccch_scan, bcch_scan, cell_log, firmware seul)")
        self._mo_voc_genre = None
        self._mo_pret = False
        self.mo_app.connect("changed", lambda *_: self._mo_voc_maj())
        self.mo_voc.connect("changed", lambda *_: self._mo_voc_maj())

        l = Gtk.Box(spacing=6)
        droite.pack_start(l, False, False, 0)
        self.mo_b_x_lancer = Gtk.Button(label="Lancer")
        self.mo_b_x_lancer.get_style_context().add_class("suggested-action")
        self.mo_b_x_lancer.set_tooltip_text("lance ce firmware dans l instance choisie, avec ce programme (ou seul) ; "
                                            "rien du banc n est relance")
        self.mo_b_x_lancer.connect("clicked", lambda *_: self.mo_lancer())
        l.pack_start(self.mo_b_x_lancer, False, False, 0)
        self.mo_b_x_arreter = Gtk.Button(label="Arreter l instance")
        self.mo_b_x_arreter.set_tooltip_text("arrete l instance choisie seulement ; le banc n est pas touche")
        self.mo_b_x_arreter.connect("clicked", lambda *_: self.mo_arreter())
        l.pack_start(self.mo_b_x_arreter, False, False, 0)
        # ANY MS, not only 2..5: the swap applies to the phone SHOWN below (the
        # bench's mobile, an added phone, a lone layer1) - else to the instance chosen here
        # [2026-12-04] no "Changer le programme" here any more: the layer 2/3 of a phone that runs
        # is changed on the page « Couche 2/3 » (one place for it); here a phone is started and stopped
        self.fw_etat = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        l.pack_start(self.fw_etat, True, True, 6)
        self.fw_note = Gtk.Label(xalign=0, wrap=True)
        self.fw_note.get_style_context().add_class("osmo-page-resume")
        droite.pack_start(self.fw_note, False, False, 0)
        self.mg_b_installer2 = Gtk.Button(label="Installer FreeCalypso Magnetite (le vrai firmware du C139)")
        self.mg_b_installer2.set_tooltip_text("addition.sh --magnetite : Wine, compilateur TI, compilation ; long, une seule fois. "
                                              "Il apparait ensuite dans la liste des telephones.")
        self.mg_b_installer2.set_halign(Gtk.Align.START)
        self.mg_b_installer2.set_no_show_all(True)
        self.mg_b_installer2.connect("clicked", lambda *_: self.mg_installer())
        droite.pack_start(self.mg_b_installer2, False, False, 0)

        # ── right: the phones added on the cell of the bench ────────────────
        droite.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 4)
        l = Gtk.Box(spacing=6)
        droite.pack_start(l, False, False, 0)
        l.pack_start(titre("Sur la cellule du banc", "un telephone de plus sur le reseau, comme en allumer un : sa carte SIM, "
                           "son numero, il s inscrit sur la cellule du banc"), False, False, 0)
        self.mo_b_ajouter = Gtk.Button(label="Ajouter un telephone")
        self.mo_b_ajouter.set_tooltip_text("osmo-ms-ajouter.sh ajouter : le banc doit tourner (la cellule est sa radio). "
                                           "Il prend le firmware choisi ci-dessous si c est un layer1, sinon celui du banc")
        self.mo_b_ajouter.connect("clicked", lambda *_: self.mo_ajouter())
        l.pack_start(self.mo_b_ajouter, False, False, 6)
        self.mo_b_tous = Gtk.Button(label="Eteindre les telephones ajoutes")
        self.mo_b_tous.connect("clicked", lambda *_: self._mo_commande(["retirer", "tous"]))
        l.pack_start(self.mo_b_tous, False, False, 0)
        self.mo_etat = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        l.pack_start(self.mo_etat, True, True, 6)

        # ── right: the log of the phone shown ───────────────────────────────
        droite.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 4)
        l = Gtk.Box(spacing=6)
        droite.pack_start(l, False, False, 0)
        # WHICH LOG next to the phone (the photo and its live screen stay in both cases)
        l.pack_start(titre("Journal", "le journal du telephone affiche a gauche"), False, False, 0)
        self.mo_journal = Gtk.ComboBoxText()
        self.mo_journal.append("osmocon", "osmocon (le firmware)")
        self.mo_journal.append("l23", "couche 2/3 (mobile.log)")
        self.mo_journal.set_active_id("osmocon")
        self.mo_journal.set_tooltip_text("le journal montre a droite du telephone : osmocon (la console du firmware), la couche 2/3 de "
                                         "l instance (mobile.log : mobile, ccch_scan, bcch_scan, cell_log ; pour Magnetite ses traces "
                                         "rvinterf), et quand l instance les a : QEMU (l ARM emule et ses peripheriques) et DSP "
                                         "(c54x_exe). Le telephone reste affiche dans tous les cas")
        self._mo_journal_vu = [("osmocon", "osmocon (le firmware)"), ("l23", "couche 2/3 (mobile.log)")]
        self._mo_journal_h = self.mo_journal.connect("changed", lambda *_: self._mo_journal_choisi())
        l.pack_start(self.mo_journal, False, False, 6)
        self.mo_log_titre = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE)
        self.mo_log_titre.get_style_context().add_class("osmo-page-resume")
        l.pack_start(self.mo_log_titre, True, True, 0)
        self.mo_log, sw = self._texte(200, sombre=True)
        droite.pack_start(sw, True, True, 0)
        self.mo_log_vu = None
        self._mo_x_remplir()

        def instance_choisie(*_):
            if self.mo_x.get_active_id():       # not the empty moment of a rebuilt list
                self._mo_boutons()
                self.fw_etat_lire()
        self.mo_x.connect("changed", instance_choisie)
        b.connect("destroy", lambda *_: self._mo_fermer())
        GLib.timeout_add(1000, self._mo_tic)
        GLib.timeout_add(3000, self._fw_tic)
        return b

    def mo_ouvrir(self):
        """The tab opens (or « Relire »): the firmwares on the disk, then the phones that run."""
        self.fw_lister()
        self.mo_lister()

    @staticmethod
    def _mo_vivant(n):
        """Instance n runs (pid of its DSP; a root process seen from the desktop user: EPERM = alive)."""
        try:
            with open("/tmp/c54x-pont%s/dsp.pid" % ("" if n == 1 else n)) as f:
                os.kill(int(f.read().strip()), 0)
        except PermissionError:
            return True
        except (OSError, ValueError):
            return False
        return True

    MO_INSTANCES = (1, 2, 3, 4, 5, 6)   # from 1, the bench's own (shown, not launched from here)

    def _mo_occupant(self, n):
        """What runs in instance n, in a few words ("" = free). Files only, no root needed."""
        e = {}
        try:
            with open("/run/osmo-ms/ms-%d.env" % n) as f:      # written by osmo-ms-ajouter.sh (L1=, APP=)
                e = dict(l.strip().split("=", 1) for l in f if "=" in l)
        except (OSError, ValueError):
            pass
        if e.get("L1") in ("faketrx", "virtphy"):           # no Calypso chain: no dsp.pid to look at
            return "%s (%s)" % (e.get("APP") or "MS", e["L1"])
        if not self._mo_vivant(n):
            return ""
        if n == 1:
            m = self._mo_marque(1)
            return "le banc (%s)" % ("sa radio" if os.path.exists("/tmp/c54x-pont2/air.pid") else
                                     "Magnetite" if m and m[1] == "magnetite" else "son mobile")
        d = "/tmp/c54x-pont%d" % n
        if os.path.exists(d + "/firmware-seul"):            # the mark of tools/osmo-firmware-seul.sh
            try:
                with open(d + "/firmware-seul") as f:
                    nom = f.read(120).strip()   # "model file", written at launch
            except OSError:
                nom = ""
            return "firmware seul (%s)" % nom if nom else "firmware seul"
        if e.get("APP"):
            return e["APP"]
        quoi = {2: "le mobile du banc", 3: "la 2e radio"}.get(n, "en marche")
        try:
            with open(d + "/firmware-ms") as f:             # the mark of tools/osmo-ms-ajouter.sh: the firmware chosen
                nom = f.read(120).strip()
        except OSError:
            nom = ""
        return "MS (%s)" % nom if nom else quoi

    def _mo_x_remplir(self):
        """The MS list: one line per instance with its occupant; rebuilt only when it changes."""
        lignes = []
        for n in self.MO_INSTANCES:
            quoi = self._mo_occupant(n)
            lignes.append((str(n), "%d - %s" % (n, quoi or "libre")))
        if lignes == self._mo_x_vu:
            return
        self._mo_x_vu = lignes
        avant = self.mo_x.get_active_id()
        self.mo_x.remove_all()
        for i, t in lignes:
            self.mo_x.append(i, t)
        libres = [i for i, t in lignes if t.endswith(" - libre")]
        libres = [i for i in libres if i != "1"]            # 1 is never a place to start an MS
        self.mo_x.set_active_id(avant or (("5" if "5" in libres else libres[-1]) if libres else "5"))

    def _mo_vivants(self):
        return [n for n in range(1, 17) if self._mo_vivant(n)], self._mg_pid() is not None

    def mo_lister(self, doux=False, choisir=None):
        """doux: called by the timer - the phone shown stays in place if it still runs.
        choisir: the MS just launched ("Lancer cette MS") - it enters the Telephone menu and becomes
        the phone shown. While a command runs (mo_occupe) the menu follows what starts, but no screen
        is opened: the right pane shows the command, the screen comes when it has finished."""
        choisir = choisir or getattr(self, "_mo_voulu", None)
        roles = {1: "la radio du banc (ou son mobile)", 2: "le mobile du banc", 3: "la 2e radio", 4: "le firmware seul",
                 13: "firmware seul", 14: "firmware seul", 15: "firmware seul", 16: "firmware seul"}
        avant = self.mo_qui.get_active_id()
        self._mo_gel = True
        self.mo_qui.remove_all()
        vivants = [n for n in range(1, 17) if self._mo_vivant(n)]
        for n in vivants:
            # what really runs there (a mobile launched from here, a lone firmware), else its usual role
            quoi = self._mo_occupant(n) if n in self.MO_INSTANCES else ""
            self.mo_qui.append(str(n), "%d - %s" % (n, quoi or roles.get(n, "telephone ajoute")))
        if self._mg_pid() is not None:
            self.mo_qui.append("mg", "Magnetite C139")
        self._mo_gel = False
        ids = [str(n) for n in vivants] + (["mg"] if self._mg_pid() is not None else [])
        ajoutes = [n for n in vivants if 5 <= n <= 12]
        self.mo_etat.set_markup('<span foreground="%s">●</span> %s' % (
            (style.tm("#50FA7B"), "%d telephone(s) ajoute(s) : %s" % (len(ajoutes), ", ".join(map(str, ajoutes)))) if ajoutes
            else (style.tm("#888888"), "aucun telephone ajoute")))
        self._mo_vivants_vu = (vivants, self._mg_pid() is not None)
        self._mo_x_remplir()
        if self.mo_occupe:
            self._mo_gel = True                 # a command runs: the menu only, the screen afterwards
            if ids:
                self.mo_qui.set_active_id(choisir if choisir in ids else avant if avant in ids else ids[0])
            self._mo_gel = False
        elif choisir in ids:
            self._mo_voulu = None
            self._mo_gel = True
            self.mo_qui.set_active_id(choisir)
            self._mo_gel = False
            self.mo_afficher()                  # even if it was already the active line: its screen is (re)opened
        elif ids and doux and avant in ids and self.mo_proc is not None and self.mo_proc.poll() is None:
            self._mo_gel = True                 # same phone, still running: its screen is not redone
            self.mo_qui.set_active_id(avant)
            self._mo_gel = False
        elif ids:
            # the newest added phone first, else the bench's mobile, else what runs
            self.mo_qui.set_active_id(avant if avant in ids else str(ajoutes[-1]) if ajoutes else "2" if "2" in ids else ids[0])
            if self.mo_proc is None:
                self.mo_afficher()              # same line as before (no "changed"): its screen was closed by a command
        else:
            self._mo_fermer()
            self.mo_log_titre.set_text("Aucun telephone en marche : demarrer le banc, puis « Ajouter un telephone » ou « Lancer ».")
        self._mo_boutons()
        return False

    def _mo_boutons(self):
        q = self.mo_qui.get_active_id() or ""
        self.mo_b_ajouter.set_sensitive(not self.mo_occupe)
        self.mo_b_retirer.set_sensitive(not self.mo_occupe and q.isdigit() and 5 <= int(q) <= 12)
        self.mo_b_tous.set_sensitive(not self.mo_occupe)
        c, x = self._fw_choisi(), self.mo_x.get_active_id() or ""
        ici = not self.mo_occupe and x.isdigit() and x != "1"      # 1 is the bench's own
        self.mo_b_x_lancer.set_sensitive(ici and bool(c and c[2]))
        self.mo_b_x_arreter.set_sensitive(ici)
        # the program swap is for a layer1: « ms-magnetite » is not a program one can put over it
        self.mg_b_installer2.set_sensitive(not self.mo_occupe)

    def _mo_cible(self):
        """The instance the program swap applies to: the phone shown (2 and up), else the MS chosen."""
        q = self.mo_qui.get_active_id() or ""
        return q if q.isdigit() and int(q) >= 2 else (self.mo_x.get_active_id() or "5")

    def _mo_fermer(self):
        p, self.mo_proc = self.mo_proc, None
        if p is not None and p.poll() is None:
            p.terminate()
        c = self.mo_cadre.get_child()
        if c is not None:
            self.mo_cadre.remove(c)

    def mo_afficher(self):
        """The chosen phone in the left frame; on the right the log picked in « Journal »."""
        if getattr(self, "_mo_gel", False):
            return
        q = self.mo_qui.get_active_id()
        self._mo_fermer()
        self._mo_boutons()
        self.mo_log_vu = None
        if not q:
            return
        prise = Gtk.Socket()
        self.mo_cadre.add(prise)
        self.mo_cadre.show_all()
        if not prise.get_realized():
            prise.realize()
        argv = ["/usr/bin/python3", C123_GTK, "--plug", str(prise.get_id()), "--hauteur", "500"]
        env = dict(os.environ)
        if q == "mg":
            argv += ["--modele", "c139"]
            env.update(MG_ENV)
        else:
            argv += ["--instance", q, "--modele", self._mo_skin_de(self._mo_marque(q))]
        self._mo_log_choisir()
        try:
            self.mo_proc = subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                            stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError as e:
            self.mo_log_titre.set_text("ecran du telephone : %s" % e)
        self._mo_log_lire()

    def _mo_log_choisir(self):
        """The log of the phone shown, by the « Journal » list: osmocon (the firmware side: the osmocon
        log, the serial console put back into text for a lone firmware, the rvinterf traces for
        Magnetite) or the layer 2/3 of the instance (mobile.log, whatever the program)."""
        q = self.mo_qui.get_active_id()
        if not q:
            return
        self.mo_log_console = False
        self.mo_log_absent = None
        m = ("seul", "magnetite", "") if q == "mg" else self._mo_marque(q)   # what its launcher loaded there
        d = "/dev/shm/magnetite" if q == "mg" else "/tmp/c54x-pont%s" % ("" if q == "1" else q)
        mg = bool(m and m[1] == "magnetite")
        # [2026-12-04] THE LIST FOLLOWS THE PHONE SHOWN: QEMU and DSP are offered when the instance
        # has these logs (a Calypso chain; not faketrx / virtphy). For a Magnetite of an instance
        # the firmware entry IS QEMU's log, so it is not listed twice.
        mg_inst = mg and q != "mg"
        choix = [("osmocon", "firmware (journal de QEMU)" if mg_inst else "osmocon (le firmware)"),
                 ("l23", "couche 2/3 (traces rvinterf)" if mg else "couche 2/3 (mobile.log)")]
        if not mg_inst and os.path.exists(d + "/qemu.log"):
            choix.append(("qemu", "QEMU (l ARM emule)"))
        if os.path.exists(d + "/dsp.log"):
            choix.append(("dsp", "DSP (c54x_exe)"))
        # the bridge is the one of the bench (it serves instance 1, and the others through the
        # air); the air writes its own air.log (relay between Calypsos) or speaks in the log of
        # the bridge that launched it (lines « air : », shown alone)
        pont = next((c for c in (d + "/pont.log", "/dev/shm/pont.log") if os.path.exists(c)), None) if q != "mg" else None
        air = d + "/air.log" if os.path.exists(d + "/air.log") else None
        if pont:
            choix.append(("pont", "pont (BTS <-> telephones)"))
        if air or pont:
            choix.append(("air", "air (les autres instances)"))
        if choix != self._mo_journal_vu:
            self._mo_journal_vu = choix
            avant = self.mo_journal.get_active_id()
            self.mo_journal.handler_block(self._mo_journal_h)
            self.mo_journal.remove_all()
            for i, t in choix:
                self.mo_journal.append(i, t)
            self.mo_journal.set_active_id(avant if avant in [i for i, _t in choix] else "osmocon")
            self.mo_journal.handler_unblock(self._mo_journal_h)
        j = self.mo_journal.get_active_id() or "osmocon"
        self.mo_log_filtre = None
        if j in ("pont", "air"):
            self.mo_log_chemin = pont if j == "pont" or not air else air
            if j == "air" and not air:
                self.mo_log_filtre = "air"
            self.mo_log_titre.set_text("%s : %s" % (
                "pont" if j == "pont" else "air" if air else "air (ses lignes dans le journal du pont)", self.mo_log_chemin))
            return
        if j in ("qemu", "dsp"):
            self.mo_log_chemin = "%s/%s.log" % (d, j)
            self.mo_log_titre.set_text("%s : %s" % ("QEMU (ARM, peripheriques)" if j == "qemu" else "DSP C54x (c54x_exe)",
                                                    self.mo_log_chemin))
            return
        l23 = j == "l23"
        if l23:
            self.mo_log_chemin = d + "/mobile.log"
            prog = "aucune" if q == "mg" else self._l23_prog(int(q))[0]
            genre = "couche 2/3 (%s)" % ("pas de programme" if prog == "aucune" else prog)
            if mg:
                # the layer 2/3 of a Magnetite is in the firmware: its traces (RVTMUX), decoded by rvinterf
                self.mo_log_chemin = d + "/rvinterf.log"
                genre = "couche 2/3 dans le firmware Magnetite (traces rvinterf)"
                self.mo_log_absent = ("Magnetite : la couche 2/3 est dans le firmware, ses traces sont decodees par rvinterf,\n"
                                      "qui n est pas installe ici (/opt/GSM/fc-host-tools ; « Demarrer le banc pour Magnetite » le compile).\n"
                                      "Le journal du firmware : « osmocon (le firmware) ».\n")
            elif m and m[0] == "seul":
                self.mo_log_absent = ("Firmware seul (%s %s) : pas de couche 2/3 sur cette instance.\n"
                                      "Sa console : journal « osmocon (le firmware) ».\n" % m[1:])
            elif prog == "aucune":
                self.mo_log_absent = ("Pas de couche 2/3 sur cette instance : la lancer avec « Changer le programme du "
                                      "telephone affiche ».\n")
        elif mg:
            # Magnetite has no osmocon: the log of its firmware is QEMU's (UART, SIM, keypad...), as
            # before rvinterf was installed; the rvinterf traces are the « couche 2/3 » entry.
            # scripts/magnetite-c139.sh (q == "mg") only has rvinterf.log.
            self.mo_log_chemin = os.path.join(d, "rvinterf.log" if q == "mg" else "qemu.log")
            genre = "traces du firmware Magnetite"
        else:
            self.mo_log_chemin = d + "/osmocon.log"
            self.mo_log_console = bool(m and m[0] == "seul")
            genre = "console du firmware %s %s" % m[1:] if self.mo_log_console else \
                "osmocon (%s %s)" % m[1:] if m else "osmocon"
        self.mo_log_titre.set_text("%s : %s" % (genre, self.mo_log_chemin))

    def _mo_journal_choisi(self):
        """« Journal » changed: the right pane only - the phone and its screen are not touched."""
        if self.mo_occupe or not self.mo_qui.get_active_id():
            return                              # a command runs: its output stays, the choice applies after
        self.mo_log_vu = None
        self._mo_log_choisir()
        self._mo_log_lire()

    def _mo_log_lire(self):
        ch = getattr(self, "mo_log_chemin", None)
        if not ch:
            return
        try:
            st = os.stat(ch)
            if (st.st_size, st.st_mtime_ns) == self.mo_log_vu:
                return
            self.mo_log_vu = (st.st_size, st.st_mtime_ns)
            console = getattr(self, "mo_log_console", False)    # a lone firmware: its serial console as text
            filtre = getattr(self, "mo_log_filtre", None)       # only the lines starting with this word
            debut = max(0, st.st_size - (160000 if console else 600000 if filtre else 24000))
            with open(ch, "rb") as f:
                f.seek(debut)
                txt = f.read().decode("utf-8", "replace")
            if console:
                txt = self._fw_console(txt.split("\n", 1)[-1] if debut else txt)
            if filtre:
                txt = "\n".join([l for l in txt.split("\n") if l.startswith(filtre)][-400:]) + "\n"
        except OSError as e:
            if self.mo_log_vu != "x":
                self.mo_log_vu = "x"
                self._remplir(self.mo_log, getattr(self, "mo_log_absent", None) or "(journal pas encore la : %s)\n" % e)
            return
        # [2026-12-04] the followed log (osmocon, QEMU, DSP, bridge...): follows while its scrollbar is
        # at the bottom, stays put while read higher up -- _remplir sent it back down at every tick
        txt = re.sub(r"\x1b\[[0-9;]*m", "", txt)
        self._actualiser_journal(self.mo_log, (ch, filtre, console), txt, [(txt, None, False)])

    def _mo_tic(self):
        if self.onglets.get_tab_label_text(self.onglets.get_nth_page(self.onglets.get_current_page())) == "Mobile":
            self._mo_log_lire()
            # the instances followed: both lists (MS, Telephone) when one starts or stops
            self._mo_x_remplir()
            # also while a command runs: the MS being launched enters the Telephone menu as soon as its
            # chain is alive (mo_lister then touches the menu only)
            if self._mo_vivants() != getattr(self, "_mo_vivants_vu", None):
                self.mo_lister(doux=True)
        return True

    def _mo_commande(self, args, script=MS_AJOUTER, env=None, voulu=None, apres=None):
        """One root command of the tab at a time (osmo-ms-ajouter.sh, or another script: the lone
        firmware, the Magnetite installation), its output in the right pane."""
        if self.mo_occupe:
            return
        self.mo_occupe = True
        # the MS this command starts (lancer X, changer N, start in X): the one the Telephone menu must show next
        self._mo_voulu = voulu or (args[1] if len(args) > 1 and args[0] in ("lancer", "changer") and str(args[1]).isdigit() else None)
        self._mo_boutons()
        self._mo_fermer()
        argv = ["bash", script] + args
        apres_cmd = apres
        self.mo_log_chemin = None
        self.mo_log_titre.set_text("$ %s   [root]" % " ".join(argv))
        self._remplir(self.mo_log, "")

        def apres(rc):
            self.mo_occupe = False
            if apres_cmd:
                apres_cmd(rc)
            self.mo_lister()
            self._mo_voulu = None       # launch failed: nothing to jump to later
            self.fw_etat_lire()
        self.lancer([], argv=argv, cwd=REPO, ecrire=lambda t: self._ajouter_couleur(self.mo_log, t) and False,
                    root=True, env=dict({"GSM_ROOT": GSM_ROOT}, **(env or {})), apres=apres)

    def mo_retirer(self):
        q = self.mo_qui.get_active_id() or ""
        if q.isdigit() and 5 <= int(q) <= 12:
            self._mo_commande(["retirer", q])

    # ══ RESEAU: the WAN (WireGuard) and the LoRa link ═══════════════════════
    # WAN: tools/osmo-wg.sh - this node's address (10.99.0.1, the hub, by
    # default), its UDP port, its keys; an INVITATION file made here and opened
    # in the osmo-gtk of the other node replaces every exchange of keys.
    # LoRa: the voice of the inter-node call on a RNode (start.sh --lora N).
    # Both also say how the BENCH starts (tools/osmo-banc-args.sh).
    def _onglet_reseau(self):
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        b.set_border_width(6)
        self.rs_occupe = False
        cadre = SectionRepliable(" WAN - le tunnel WireGuard entre les noeuds ")
        b.pack_start(cadre, False, False, 0)
        g = Gtk.Grid(column_spacing=8, row_spacing=6)
        g.set_border_width(8)
        cadre.add(g)

        def ligne(r, texte, w, aide=None):
            lab = Gtk.Label(label=texte, xalign=0)
            g.attach(lab, 0, r, 1, 1)
            g.attach(w, 1, r, 1, 1)
            if aide:
                h = Gtk.Label(xalign=0)
                h.set_markup(style.tm('<span foreground="#888888">%s</span>') % aide)
                g.attach(h, 2, r, 1, 1)
        self.rs_etat = Gtk.Label(xalign=0)
        g.attach(self.rs_etat, 0, 0, 3, 1)
        self.rs_adresse = Gtk.Entry(text="10.99.0.1", width_chars=16)
        ligne(1, "Adresse de ce noeud", self.rs_adresse, "10.99.0.1 = le hub (par defaut) ; 10.99.0.N pour un autre noeud")
        self.rs_port = Gtk.Entry(text="51820", width_chars=8)
        ligne(2, "Port d ecoute (UDP)", self.rs_port, "WireGuard ecoute sur ce port, sur toutes les adresses de la machine")
        self.rs_privee = Gtk.Entry(width_chars=46, visibility=False,
                                   placeholder_text="vide = garder celle de la machine (creee ici si absente)")
        ligne(3, "Cle privee", self.rs_privee, "ne quitte jamais cette machine")
        self.rs_publique = Gtk.Entry(width_chars=46, editable=False)
        ligne(4, "Cle publique", self.rs_publique, "celle que les autres noeuds connaissent")
        l = Gtk.Box(spacing=6)
        g.attach(l, 0, 5, 3, 1)
        self.rs_boutons = []
        for lab, tip, f in (("Appliquer", "wg regler : ecrit l adresse, le port (et la cle si elle est donnee), monte le tunnel", self.rs_appliquer),
                            ("Monter", "wg up", lambda: self._rs_wg(["up"])),
                            ("Arreter", "wg down", lambda: self._rs_wg(["down"]))):
            bt = Gtk.Button(label=lab)
            bt.set_tooltip_text(tip)
            bt.connect("clicked", lambda _b, f=f: f())
            l.pack_start(bt, False, False, 0)
            self.rs_boutons.append(bt)
        l = Gtk.Box(spacing=6)
        g.attach(l, 0, 6, 3, 1)
        self.rs_public_ip = Gtk.Entry(width_chars=22, placeholder_text="adresse publique de ce hub")
        self.rs_public_ip.set_tooltip_text("l adresse (ou le nom) par laquelle l autre noeud joint cette machine ; vide = son adresse locale")
        for lab, tip, f in (("Inviter un noeud...", "sur le hub : accepte un noeud de plus et ecrit SON fichier de configuration", self.rs_inviter),
                            ("Ouvrir une invitation...", "sur l autre noeud : prend le fichier recu du hub, le tunnel est monte", self.rs_importer)):
            bt = Gtk.Button(label=lab)
            bt.set_tooltip_text(tip)
            bt.connect("clicked", lambda _b, f=f: f())
            l.pack_start(bt, False, False, 0)
            self.rs_boutons.append(bt)
        l.pack_start(self.rs_public_ip, False, False, 0)
        l = Gtk.Box(spacing=6)
        g.attach(l, 0, 7, 3, 1)
        self.rs_wan = Gtk.CheckButton(label="Le banc demarre en WAN, noeud")
        self.rs_wan.set_tooltip_text("start.sh --wan --node N --hub-ip <hub> a chaque demarrage du banc")
        l.pack_start(self.rs_wan, False, False, 0)
        self.rs_noeud = Gtk.SpinButton.new_with_range(1, 254, 1)
        l.pack_start(self.rs_noeud, False, False, 0)
        l.pack_start(Gtk.Label(label="hub"), False, False, 0)
        self.rs_hub = Gtk.Entry(text="10.99.0.1", width_chars=14)
        l.pack_start(self.rs_hub, False, False, 0)
        bt = Gtk.Button(label="Enregistrer")
        bt.connect("clicked", lambda *_: self._rs_args(["wan", str(self.rs_noeud.get_value_as_int()), self.rs_hub.get_text().strip()]
                                                       if self.rs_wan.get_active() else ["wan", "non"]))
        l.pack_start(bt, False, False, 0)
        self.rs_boutons.append(bt)

        cadre = SectionRepliable(" LoRa - la voix de l appel entre deux noeuds, par radio (RNode) ")
        b.pack_start(cadre, False, False, 0)
        l = Gtk.Box(spacing=6)
        l.set_border_width(8)
        cadre.add(l)
        self.rs_lora = Gtk.ComboBoxText()
        for i, t in (("non", "pas de LoRa"), ("1", "ce noeud est le noeud LoRa 1"), ("2", "ce noeud est le noeud LoRa 2")):
            self.rs_lora.append(i, t)
        self.rs_lora.set_active_id("non")
        l.pack_start(self.rs_lora, False, False, 0)
        l.pack_start(Gtk.Label(label="Radio"), False, False, 6)
        self.rs_lora_port = Gtk.ComboBoxText()
        self.rs_lora_port.set_tooltip_text("le port serie du RNode (Heltec V3) ; automatique = le premier trouve")
        l.pack_start(self.rs_lora_port, False, False, 0)
        bt = Gtk.Button(label="Enregistrer")
        bt.set_tooltip_text("start.sh --lora N [--lora-port=...] a chaque demarrage du banc")
        bt.connect("clicked", lambda *_: self.rs_lora_enregistrer())
        l.pack_start(bt, False, False, 0)
        self.rs_boutons.append(bt)
        self.rs_lora_etat = Gtk.Label(xalign=0)
        l.pack_start(self.rs_lora_etat, False, False, 6)

        self.rs_log, sw = self._texte(160, sombre=True)
        b.pack_start(sw, True, True, 0)
        return b

    def _rs_ecrire(self, txt):
        self._ajouter_couleur(self.rs_log, txt)
        return False

    def _rs_occupe(self, oui):
        self.rs_occupe = oui
        for bt in self.rs_boutons:
            bt.set_sensitive(not oui)

    def rs_actualiser(self):
        """What is in place: the tunnel (root: /etc/wireguard is closed), the bench options, the serial ports."""
        ports = sorted(glob.glob("/dev/serial/by-id/*") + glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))
        avant = self.rs_lora_port.get_active_id()
        self.rs_lora_port.remove_all()
        self.rs_lora_port.append("auto", "automatique")
        for p in ports:
            self.rs_lora_port.append(p, os.path.basename(p))
        self.rs_lora_etat.set_markup('<span foreground="%s">●</span> %s' % (
            (style.tm("#50FA7B"), "%d port(s) serie" % len(ports)) if ports else (style.tm("#F1FA8C"), "aucune radio branchee")))
        a = dict(x.split("=", 1) for x in _cmd(["bash", BANC_ARGS, "lire"], timeout=5).split() if "=" in x)
        self.rs_wan.set_active(a.get("wan", "non") != "non")
        if a.get("wan", "non").isdigit():
            self.rs_noeud.set_value(int(a["wan"]))
        self.rs_hub.set_text(a.get("hub", "10.99.0.1"))
        self.rs_lora.set_active_id(a.get("lora", "non") if a.get("lora") in ("1", "2") else "non")
        port = a.get("port", "auto")
        self.rs_lora_port.set_active_id(port if port in ports else avant if avant in ports else "auto")
        if self.rs_occupe:
            return False
        self._rs_occupe(True)
        recu = []

        def apres(_rc):
            self._rs_occupe(False)
            d = dict(l.split("=", 1) for l in "".join(recu).splitlines() if "=" in l)
            role = next((l for l in "".join(recu).splitlines() if l.split(" ")[0] in ("hub", "noeud", "aucun")), "aucun arrete")
            if d.get("adresse"):
                self.rs_adresse.set_text(d["adresse"])
            if d.get("port"):
                self.rs_port.set_text(d["port"])
            self.rs_publique.set_text(d.get("publique", ""))
            monte = role.endswith("monte")
            self.rs_etat.set_markup('<span foreground="%s">●</span> %s' % (
                style.tm("#50FA7B") if monte else style.tm("#FF5555") if not role.startswith("aucun") else style.tm("#888888"),
                "ce noeud est le hub, tunnel monte" if role == "hub monte" else
                "ce noeud est le hub, tunnel arrete" if role.startswith("hub") else
                "pas encore de tunnel : « Appliquer » fait de ce noeud le hub 10.99.0.1, ou « Ouvrir une invitation »" if role.startswith("aucun") else
                GLib.markup_escape_text(role.replace("monte", "- tunnel monte").replace("arrete", "- tunnel arrete"))))
        self.lancer([], argv=["bash", "-c", 'bash "$0" lire; bash "$0" role', WG_SH], cwd=REPO,
                    ecrire=lambda t: recu.append(t) and False, root=True, apres=apres)
        return False

    def _rs_wg(self, args, env=None):
        if self.rs_occupe:
            return
        self._rs_occupe(True)
        self._remplir(self.rs_log, "$ wg %s   [root]\n" % " ".join(args))

        def apres(_rc):
            self._rs_occupe(False)
            self.rs_privee.set_text("")
            self.rs_actualiser()
        self.lancer([], argv=["bash", WG_SH] + args, cwd=REPO, ecrire=self._rs_ecrire, root=True, env=env, apres=apres)

    def rs_appliquer(self):
        cle = self.rs_privee.get_text().strip()
        self._rs_wg(["regler", self.rs_adresse.get_text().strip(), self.rs_port.get_text().strip() or "51820"],
                    env={"OSMO_WG_CLE": cle} if cle else None)

    def _rs_fichier(self, titre, action, nom=None):
        d = Gtk.FileChooserDialog(title=titre, transient_for=self, action=action)
        d.add_buttons("Annuler", Gtk.ResponseType.CANCEL, "Choisir", Gtk.ResponseType.OK)
        if nom:
            d.set_current_name(nom)
            d.set_do_overwrite_confirmation(True)
        f = d.get_filename() if d.run() == Gtk.ResponseType.OK else None
        d.destroy()
        return f

    def rs_inviter(self):
        f = self._rs_fichier("Enregistrer l invitation du nouveau noeud", Gtk.FileChooserAction.SAVE, "osmo-wg-noeud.conf")
        if f:
            ep = self.rs_public_ip.get_text().strip()
            self._rs_wg(["inviter"] + ([ep] if ep else []) + [f if f.endswith(".conf") else f + ".conf"])

    def rs_importer(self):
        f = self._rs_fichier("Ouvrir l invitation recue du hub", Gtk.FileChooserAction.OPEN)
        if f:
            self._rs_wg(["importer", f])

    def _rs_args(self, args):
        if self.rs_occupe:
            return
        self._rs_occupe(True)
        self._remplir(self.rs_log, "$ osmo-banc-args.sh %s   [root]\n" % " ".join(args))

        def apres(_rc):
            self._rs_occupe(False)
        self.lancer([], argv=["bash", BANC_ARGS] + args, cwd=REPO, ecrire=self._rs_ecrire, root=True, apres=apres)

    def rs_lora_enregistrer(self):
        n, p = self.rs_lora.get_active_id() or "non", self.rs_lora_port.get_active_id() or "auto"
        self._rs_args(["lora", "non"] if n == "non" else ["lora", n] + ([p] if p != "auto" else []))

    # ══ KCONFIG: the kernel-style menu, in GTK ═════════════════════════════
    # The same Kconfig files as "start.sh --configure" (mconf, TUI) and
    # "make menuconfig", read with tools/kconfig/kconfiglib.py: the tree of
    # menus, a box per bool/tristate, a radio per choice entry, an editable
    # value per string/int/hex; the help of the selected line below. Each
    # change is re-evaluated at once (dependencies, visibility).
    def _onglet_kconfig(self):
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        b.set_border_width(6)
        haut = Gtk.Box(spacing=6)
        b.pack_start(haut, False, False, 0)
        self.kc_combo = Gtk.ComboBoxText()
        for titre, *_ in KCONFIGS:
            self.kc_combo.append_text(titre)
        self.kc_combo.set_active(0)
        self.kc_combo.connect("changed", lambda *_: self.kc_charger())
        haut.pack_start(self.kc_combo, False, False, 0)
        for lab, tip, f in (("Recharger", "relit le Kconfig et la configuration enregistree", self.kc_charger),
                            ("Enregistrer", "ecrit la configuration (.config / start.config)", self.kc_enregistrer),
                            ("Enregistrer et demarrer", "start.sh --config=<fichier> --no-attach (root)", self.kc_demarrer)):
            bt = Gtk.Button(label=lab)
            bt.set_tooltip_text(tip)
            bt.connect("clicked", lambda _b, f=f: f())
            haut.pack_start(bt, False, False, 0)
        self.kc_cherche = Gtk.SearchEntry(placeholder_text="chercher (symbole ou texte)")
        self.kc_cherche.connect("search-changed", lambda *_: self.kc_remplir())
        haut.pack_end(self.kc_cherche, False, False, 0)
        self.kc_fichier = Gtk.Label(xalign=0, selectable=True)
        b.pack_start(self.kc_fichier, False, False, 0)
        p = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        b.pack_start(p, True, True, 0)
        # prompt, value, active, toggle visible, radio, editable, index, symbol, row background
        self.kc_store = Gtk.TreeStore(str, str, bool, bool, bool, bool, int, str, str)
        vue = Gtk.TreeView(model=self.kc_store)
        vue.set_grid_lines(Gtk.TreeViewGridLines.HORIZONTAL)
        rt = Gtk.CellRendererToggle()
        rt.connect("toggled", self._kc_bascule)
        c = Gtk.TreeViewColumn("", rt, active=2, visible=3, radio=4, cell_background=8)
        vue.append_column(c)
        ro = Gtk.CellRendererText(ypad=4, ellipsize=Pango.EllipsizeMode.END)
        co = Gtk.TreeViewColumn("option", ro, markup=0, cell_background=8)
        co.set_expand(True)
        co.set_resizable(True)
        vue.append_column(co)
        re_ = Gtk.CellRendererText(family="Ubuntu Mono", foreground=style.tm("#6cb0ff"))
        re_.connect("edited", self._kc_edite)
        cv = Gtk.TreeViewColumn("valeur", re_, text=1, editable=5, cell_background=8)
        cv.set_resizable(True)
        cv.set_min_width(180)
        vue.append_column(cv)
        vue.append_column(Gtk.TreeViewColumn("symbole", Gtk.CellRendererText(foreground=style.tm("#8c959f"), scale=0.85,
                                                                              family="Ubuntu Mono"),
                                             text=7, cell_background=8))
        vue.get_selection().connect("changed", self._kc_aide)
        self.kc_vue = vue
        sw = Gtk.ScrolledWindow()
        sw.add(vue)
        p.pack1(sw, True, False)
        self.kc_help, sw2 = self._texte(170)
        self.kc_help.set_wrap_mode(Gtk.WrapMode.WORD)
        self.kc_help.set_monospace(False)          # the help is INTERPRETED (md_buffer), like the Wiki
        self.kc_help.set_left_margin(14)
        self.kc_help.set_right_margin(14)
        p.pack2(sw2, False, False)
        self.kc = None
        self.kc_cfg = None
        return b

    def _kc_lib(self):
        d = os.path.join(REPO, "tools", "kconfig")
        if d not in sys.path:
            sys.path.insert(0, d)
        import kconfiglib
        return kconfiglib

    def kc_charger(self):
        """gen-start.sh (several seconds) and the kconfiglib parse in a thread; the tree in the GTK loop."""
        titre, kfile, cfg, gen = KCONFIGS[self.kc_combo.get_active()]
        self.kc_fichier.set_text("chargement de %s ..." % kfile)
        self.kc_store.clear()
        self.kc_gen = getattr(self, "kc_gen", 0) + 1
        g = self.kc_gen

        def faire():
            c = cfg() if callable(cfg) else cfg
            msg = ""
            try:
                arbre = kc_arbre()
            except OSError as e:
                arbre, msg = REPO, "arbre Kconfig : %s\n" % e
            for cmd in kc_generateurs(gen, arbre):
                try:
                    r = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=180)
                    if r.returncode:
                        msg += "%s : code %d\n%s" % (" ".join(cmd), r.returncode, r.stdout[-2000:] + r.stderr[-2000:])
                except (OSError, subprocess.TimeoutExpired) as e:
                    msg += "%s : %s" % (" ".join(cmd), e)
            kc = None
            try:
                kl = self._kc_lib()
                with KC_VERROU:
                    ancien = {k: os.environ.get(k) for k in ("srctree", "KCONFIG_CONFIG")}
                    os.environ.update(srctree=arbre, KCONFIG_CONFIG=c)
                    try:
                        kc = kl.Kconfig(kfile, warn=False)
                        if os.path.exists(c):
                            kc.load_config(c)
                    finally:
                        for k, v in ancien.items():
                            if v is None:
                                os.environ.pop(k, None)
                            else:
                                os.environ[k] = v
            except Exception as e:              # kconfiglib raises its own errors
                msg += "\nlecture de %s impossible : %s" % (kfile, e)
            GLib.idle_add(self._kc_charge, g, kc, c, kfile, msg)
        threading.Thread(target=faire, daemon=True).start()
        return False

    def _kc_charge(self, g, kc, cfg, kfile, msg):
        if g != self.kc_gen:
            return False                        # another Kconfig was chosen meanwhile
        self.kc, self.kc_cfg = kc, cfg
        self.kc_fichier.set_text("%s  ->  %s%s" % (os.path.join(REPO, kfile), cfg,
                                                   "" if os.path.exists(cfg) else "  (pas encore ecrit)"))
        self.kc_remplir()
        if msg:
            self._remplir(self.kc_help, msg.strip() + "\n", bas=False)
        return False

    def kc_remplir(self):
        self.kc_store.clear()
        self.kc_noeuds = []
        if not self.kc:
            return
        kl = self._kc_lib()
        q = self.kc_cherche.get_text().strip().lower()

        def correspond(node):
            if not q:
                return True
            nom = getattr(node.item, "name", "") or ""
            return q in node.prompt[0].lower() or q in nom.lower()

        def ajout(parent, node):
            while node:
                visible = node.prompt and kl.expr_value(node.prompt[1])
                if visible:
                    if q:
                        if correspond(node):
                            self._kc_ligne(None, node, kl)
                        if node.list:
                            ajout(None, node.list)
                    else:
                        it = self._kc_ligne(parent, node, kl)
                        if node.list:
                            ajout(it, node.list)
                elif node.list and not node.prompt:
                    ajout(parent, node.list)
                node = node.next
        ajout(None, self.kc.top_node.list)
        self.kc_vue.expand_all()

    @staticmethod
    def _kc_prompt(texte):
        """A prompt as markup. The generated ones read « NAME : defaut : VALUE  (file:line) »:
        the name in bold, the default as code, where it comes from small and grey."""
        m = re.match(r"^(\S+) : defaut : (.*?)\s+\(([^()\s]+:\S*)\)$", texte)
        e = GLib.markup_escape_text
        if not m:
            return e(texte)
        return (style.tm('<b>%s</b>   <span foreground="#8b94a5">defaut</span> '
                '<tt><span background="#2b303b" foreground="#e6e9ef"> %s </span></tt>   '
                '<span size="small" foreground="#8c959f">%s</span>') % (e(m.group(1)), e(m.group(2)), e(m.group(3))))

    def _kc_ligne(self, parent, node, kl):
        it = node.item
        idx = len(self.kc_noeuds)
        self.kc_noeuds.append(node)
        p = self._kc_prompt(node.prompt[0])
        if it == kl.MENU:
            row = ['<span size="large"><b>%s</b></span>' % p, "", False, False, False, False, idx, "", style.tm("#2b303b")]
        elif it == kl.COMMENT:
            row = [style.tm('<span foreground="#8b94a5" size="small"><b>%s</b></span>') % GLib.markup_escape_text(
                node.prompt[0].upper()), "", False, False, False, False, idx, "", style.tm("#20242c")]
        elif isinstance(it, kl.Choice):
            sel = it.selection
            # the value of a choice: the TEXT of the option taken, not its symbol
            val = (sel.nodes[0].prompt[0] if sel and sel.nodes and sel.nodes[0].prompt else sel.name) if sel else ""
            row = [p if p.startswith("<b>") else "<b>%s</b>" % p, val, False, False, False, False, idx, it.name or "", None]
        else:
            t = it.orig_type
            if t in (kl.BOOL, kl.TRISTATE):
                radio = it.choice is not None
                val = kl.TRI_TO_STR[it.tri_value] if t == kl.TRISTATE else ""
                row = [p, val, it.tri_value > 0, True, radio, False, idx, it.name, None]
            else:
                row = [p, it.str_value, False, False, False, True, idx, it.name, None]
        return self.kc_store.append(parent, row)

    def _kc_noeud(self, chemin):
        return self.kc_noeuds[self.kc_store[chemin][6]]

    def _kc_bascule(self, _r, chemin):
        kl = self._kc_lib()
        sym = self._kc_noeud(chemin).item
        if not isinstance(sym, kl.Symbol):
            return
        if sym.choice is not None:
            sym.set_value(2)
        elif sym.assignable:
            a = list(sym.assignable)
            v = a[(a.index(sym.tri_value) + 1) % len(a)] if sym.tri_value in a else a[-1]
            if sym.orig_type == kl.BOOL:
                v = 0 if sym.tri_value else 2
            sym.set_value(v)
        else:
            self._remplir(self.kc_help, "%s n'est pas modifiable ici (dependances : %s)\n" % (
                sym.name, kl.expr_str(sym.direct_dep)), bas=False)
            return
        self.kc_remplir()

    def _kc_edite(self, _r, chemin, texte):
        sym = self._kc_noeud(chemin).item
        if not sym.set_value(texte):
            self._remplir(self.kc_help, "valeur refusee pour %s : %r\n" % (sym.name, texte), bas=False)
        self.kc_remplir()

    def _kc_aide(self, sel):
        """The help of the option selected, as a small Markdown page (md_buffer): its
        facts in a table, then the help text of the Kconfig."""
        m, it = sel.get_selected()
        if not it or not self.kc:
            return
        kl = self._kc_lib()
        node = self.kc_noeuds[m[it][6]]
        item = node.item

        def c(x):
            return "`%s`" % str(x).replace("`", "'").replace("|", "\\|")

        l = ["### %s" % (node.prompt[0] if node.prompt else ""), "", "| | |", "|---|---|"]
        if isinstance(item, (kl.Symbol, kl.Choice)):
            l.append("| symbole | %s |" % c("CONFIG_%s" % (item.name or "(choix)")))
            l.append("| type | %s |" % kl.TYPE_TO_STR[item.orig_type])
            l.append("| valeur | %s |" % c(item.str_value if item.str_value != "" else "(vide)"))
            l.append("| depend de | %s |" % c(kl.expr_str(node.dep)))
            if isinstance(item, kl.Symbol) and item.rev_dep is not self.kc.n:
                l.append("| selectionne par | %s |" % c(kl.expr_str(item.rev_dep)))
        l.append("| defini dans | %s |" % c("%s:%d" % (node.filename, node.linenr)))
        l += ["", getattr(node, "help", None) or "*(pas d'aide)*"]
        for w in self.kc_help.get_children():
            self.kc_help.remove(w)
        md_buffer(self.kc_help.get_buffer(), "\n".join(l) + "\n", vue=self.kc_help, base=REPO)

    def kc_enregistrer(self, ensuite=None):
        if not self.kc:
            return
        cfg = self.kc_cfg
        try:
            os.makedirs(os.path.dirname(cfg), exist_ok=True)
            msg = self.kc.write_config(cfg)
            self._remplir(self.kc_help, "%s\n" % msg, bas=False)
            if ensuite:
                ensuite()
        except OSError:
            tmp = os.path.join(GLib.get_tmp_dir(), "constellation-%d.config" % os.getpid())
            self.kc.write_config(tmp)
            self.lancer([], brut=["install", "-Dm644", tmp, cfg], ecrire=self._kc_ecrire,
                        apres=lambda rc: ensuite() if ensuite and rc == 0 else None)
        self.kc_fichier.set_text("%s  ->  %s" % (KCONFIGS[self.kc_combo.get_active()][1], cfg))

    def _kc_ecrire(self, txt):
        buf = self.kc_help.get_buffer()
        buf.insert(buf.get_end_iter(), txt)
        return False

    def kc_demarrer(self):
        cfg = self.kc_cfg
        if KCONFIGS[self.kc_combo.get_active()][1] != "kconfig/start/Kconfig":
            self._remplir(self.kc_help, "« Enregistrer et demarrer » sert la configuration de demarrage ; "
                                        "le build se lance par make (onglet Infos : commandes).\n", bas=False)
            return
        start = os.path.join(REPO, "start.sh").replace("'", "")
        c = cfg.replace("'", "")

        def go():
            self.onglets.set_current_page(0)
            self.lancer([], brut=["bash", "-c", "python3 '%s/tools/osmo-db.py' globals-depuis-config '%s' && "
                                  "OSMO_CONFIGURE=1 bash '%s' --config='%s' --no-attach" % (REPO, c, start, c)])
        self.kc_enregistrer(ensuite=go)

    # ══ TESTS ══════════════════════════════════════════════════════════════
    def _onglet_tests(self):
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        b.set_border_width(6)
        haut = Gtk.Box(spacing=6)
        b.pack_start(haut, False, False, 0)
        for lab, tip, f in (
                ("Lancer", "le test choisi, ou tout son groupe", lambda: self.tests_suite(self._tests_choisis())),
                ("Tests seuls", "ceux qui ne demandent ni banc, ni installation", lambda: self.tests_suite(
                    [i for i, t in enumerate(TESTS) if t[5] == ""])),
                ("Tests sur le banc lance", "ceux qui lisent la pile en cours", lambda: self.tests_suite(
                    [i for i, t in enumerate(TESTS) if t[5] == "banc"])),
                ("Arreter la suite", "le test en cours finit, les suivants ne partent pas", lambda: setattr(self, "test_file", []))):
            bt = Gtk.Button(label=lab)
            bt.set_tooltip_text(tip)
            bt.connect("clicked", lambda _b, f=f: f())
            haut.pack_start(bt, False, False, 0)
        self.test_bilan = Gtk.Label(xalign=0)
        haut.pack_end(self.test_bilan, False, False, 0)
        p = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        b.pack_start(p, True, True, 0)
        # state, name, condition, command, index (-1: a group)
        self.test_store = Gtk.TreeStore(str, str, str, str, int)
        self.test_iters = {}
        groupes = {}
        for i, (g, nom, argv, cwd, _root, cond) in enumerate(TESTS):
            if g not in groupes:
                groupes[g] = self.test_store.append(None, ["", "<b>%s</b>" % GLib.markup_escape_text(g), "", "", -1])
            self.test_iters[i] = self.test_store.append(groupes[g], ["", GLib.markup_escape_text(nom),
                                                                     CONDITIONS[cond], " ".join(argv), i])
        vue = Gtk.TreeView(model=self.test_store)
        vue.append_column(Gtk.TreeViewColumn("", Gtk.CellRendererText(), markup=0))
        vue.append_column(Gtk.TreeViewColumn("test", Gtk.CellRendererText(), markup=1))
        vue.append_column(Gtk.TreeViewColumn("condition", Gtk.CellRendererText(foreground="#888"), text=2))
        vue.get_selection().connect("changed", lambda s: self._test_decrire())
        vue.connect("row-activated", lambda *_: self.tests_suite(self._tests_choisis()))
        vue.set_tooltip_column(3)
        vue.expand_all()
        self.test_vue = vue
        sw = Gtk.ScrolledWindow()
        sw.set_size_request(560, -1)
        sw.add(vue)
        p.pack1(sw, False, False)
        self.test_log, sw2 = self._texte(sombre=True)
        p.pack2(sw2, True, False)
        self.test_sorties = {}
        self.test_file = []
        self.test_rc = {}
        return b

    def _test_choisi(self):
        m, it = self.test_vue.get_selection().get_selected()
        return m[it][4] if it and m[it][4] >= 0 else None

    def _tests_choisis(self):
        m, it = self.test_vue.get_selection().get_selected()
        if not it:
            return []
        if m[it][4] >= 0:
            return [m[it][4]]
        c = m.iter_children(it)
        out = []
        while c:
            out.append(m[c][4])
            c = m.iter_next(c)
        return out

    def _test_decrire(self):
        i = self._test_choisi()
        if i is None:
            return
        if i in self.test_sorties:
            self._remplir_couleur(self.test_log, self.test_sorties[i])
            return
        _g, nom, argv, cwd, root, cond = TESTS[i]
        fichier = next((os.path.join(cwd, a) for a in argv if a.endswith((".sh", ".py")) and
                        os.path.exists(os.path.join(cwd, a))), None)
        entete = []
        if fichier:
            with open(fichier, errors="replace") as f:
                for l in f.readlines()[1:70]:
                    if not l.startswith("#"):
                        break
                    entete.append(l[1:].rstrip())
        self._remplir(self.test_log, "%s\n$ (cd %s && %s)%s\ncondition : %s\n\n%s\n" % (
            nom, cwd, " ".join(argv), "   [root]" if root else "", CONDITIONS[cond],
            "\n".join(entete) or "(pas d'en-tete)"), bas=False)

    def _test_etat(self, i, markup):
        self.test_store[self.test_iters[i]][0] = markup

    def test_lancer(self, i, apres=None):
        if i is None:
            return
        _g, nom, argv, cwd, root, _cond = TESTS[i]
        self._test_etat(i, style.tm('<span foreground="#F1FA8C">●</span>'))
        self.test_sorties[i] = "$ (cd %s && %s)%s\n" % (cwd, " ".join(argv), "   [root]" if root else "")
        self.test_vue.get_selection().select_iter(self.test_iters[i])
        self._remplir_couleur(self.test_log, self.test_sorties[i])

        def ecrire(txt, i=i):
            self.test_sorties[i] += txt
            if len(self.test_sorties[i]) > 2000000:
                self.test_sorties[i] = self.test_sorties[i][-1500000:]
            if self._test_choisi() == i:
                self._ajouter_couleur(self.test_log, txt)
            return False

        def fini(rc, i=i):
            self.test_rc[i] = rc
            self._test_etat(i, '<span foreground="%s">●</span> %s' % (style.tm("#50FA7B") if rc == 0 else style.tm("#FF5555"), rc))
            ok = sum(1 for v in self.test_rc.values() if v == 0)
            self.test_bilan.set_text("%d reussis, %d en echec" % (ok, len(self.test_rc) - ok))
            if apres:
                apres(rc)
        self.lancer([], argv=list(argv), cwd=cwd, ecrire=ecrire, apres=fini, root=root)

    def tests_suite(self, liste):
        """Runs the tests one after the other (each waits for the previous one)."""
        self.test_file = list(liste)
        for i in self.test_file:
            self._test_etat(i, '<span foreground="#888">en attente</span>')
        self._test_suivant()

    def _test_suivant(self):
        if self.test_file:
            self.test_lancer(self.test_file.pop(0), apres=lambda rc: self._test_suivant())

    # ══ NOTEBOOKS: the wiki's Jupyter notebooks, runnable here ═════════════
    # One python3 per notebook acts as the kernel: the cells share its
    # namespace (the helpers of the first cell serve the next ones), a
    # %%bash cell runs in bash, the value of a last expression is printed,
    # as in Jupyter. "Interrompre" sends SIGINT to its process group.
    def _onglet_notebooks(self):
        from gi.repository import Gdk
        css = Gtk.CssProvider()
        css.load_from_data(NB_CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        haut = Gtk.Box(spacing=6)
        haut.get_style_context().add_class("nb-barre")
        b.pack_start(haut, False, False, 0)
        self.nb_combo = Gtk.ComboBoxText()
        for f in NOTEBOOKS:
            self.nb_combo.append_text(os.path.basename(f))
        self.nb_combo.connect("changed", lambda *_: self.nb_ouvrir())
        haut.pack_start(self.nb_combo, False, False, 0)
        for lab, icone, f in (("Tout executer", "media-playback-start-symbolic", self.nb_tout),
                              ("Interrompre", "media-playback-stop-symbolic", self.nb_interrompre),
                              ("Redemarrer le noyau", "view-refresh-symbolic", self.nb_redemarrer),
                              ("Enregistrer", "document-save-symbolic", self.nb_enregistrer)):
            bt = Gtk.Button(label=lab, image=Gtk.Image.new_from_icon_name(icone, Gtk.IconSize.BUTTON),
                            always_show_image=True)
            bt.connect("clicked", lambda _b, f=f: f())
            haut.pack_start(bt, False, False, 0)
        self.nb_etat = Gtk.Label(xalign=0)
        self.nb_etat.get_style_context().add_class("nb-pastille")
        haut.pack_end(self.nb_etat, False, False, 0)
        self.nb_boite = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.nb_boite.set_border_width(18)
        self.nb_boite.set_margin_start(40)
        self.nb_boite.set_margin_end(40)
        self.nb_sw = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                        vscrollbar_policy=Gtk.PolicyType.AUTOMATIC)
        fond = Gtk.EventBox()
        fond.get_style_context().add_class("nb-fond")
        fond.add(self.nb_boite)
        self.nb_sw.add(fond)
        b.pack_start(self.nb_sw, True, True, 0)
        self.nb_noyau = None
        self.nb_cellules = []
        self.nb_file = []
        self.nb_courante = None
        self.nb_compteur = 0
        if NOTEBOOKS:
            self.nb_combo.set_active(0)
        return b

    def _nb_classe(self, k, classe):
        """The look of a code cell: '', nb-encours, nb-ok or nb-ko."""
        ctx = self.nb_cellules[k]["carte"].get_style_context()
        for c in ("nb-encours", "nb-ok", "nb-ko"):
            ctx.remove_class(c)
        if classe:
            ctx.add_class(classe)

    def nb_ouvrir(self):
        i = self.nb_combo.get_active()
        if i < 0:
            return
        self.nb_redemarrer(silence=True)
        for w in self.nb_boite.get_children():
            self.nb_boite.remove(w)
        self.nb_chemin = NOTEBOOKS[i]
        with open(self.nb_chemin) as f:
            self.nb_json = json.load(f)
        self.nb_cellules = []
        self.nb_compteur = 0
        base = os.path.dirname(self.nb_chemin)

        def lien(u):
            subprocess.Popen(["xdg-open", u], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        for n, c in enumerate(self.nb_json.get("cells", [])):
            src = "".join(c.get("source", []))
            if c.get("cell_type") == "markdown":
                # the same interpreter as the Wiki tab: headings, tables, images, links
                t = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD,
                                 left_margin=6, right_margin=6)
                t.get_style_context().add_class("nb-md")
                md_buffer(t.get_buffer(), src, vue=t, base=base, ouvrir=lien)
                self.nb_boite.pack_start(t, False, False, 0)
                continue
            if c.get("cell_type") != "code":
                continue
            carte = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            carte.get_style_context().add_class("nb-carte")
            ligne = Gtk.Box(spacing=8)
            ligne.get_style_context().add_class("nb-entete")
            bt = Gtk.Button(label="▶", tooltip_text="executer cette cellule")
            bt.get_style_context().add_class("nb-run")
            num = Gtk.Label(label="[ ]", xalign=0)
            num.get_style_context().add_class("nb-num")
            statut = Gtk.Label(xalign=1)
            ligne.pack_start(bt, False, False, 0)
            ligne.pack_start(num, False, False, 0)
            ligne.pack_end(statut, False, False, 4)
            carte.pack_start(ligne, False, False, 0)
            code = Gtk.TextView(monospace=True)
            code.get_style_context().add_class("nb-code")
            code.get_buffer().set_text(src)
            py_colorer(code.get_buffer())
            code.get_buffer().connect("changed", py_colorer)
            # a long line scrolls inside its cell; the page itself never
            # scrolls sideways, so the text of the Markdown cells wraps
            sw_code = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
                                         vscrollbar_policy=Gtk.PolicyType.NEVER)
            sw_code.set_margin_start(8)
            sw_code.set_margin_end(8)
            sw_code.set_margin_bottom(8)
            sw_code.add(code)
            carte.pack_start(sw_code, False, False, 0)
            sortie = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.CHAR, cursor_visible=False)
            sortie.get_style_context().add_class("nb-sortie")
            sortie.set_margin_start(8)
            sortie.set_margin_end(8)
            sortie.set_margin_bottom(8)
            sortie.set_no_show_all(True)
            carte.pack_start(sortie, False, False, 0)
            k = len(self.nb_cellules)
            self.nb_cellules.append({"code": code, "sortie": sortie, "statut": statut, "index": n,
                                     "carte": carte, "num": num})
            bt.connect("clicked", lambda _b, k=k: self.nb_executer([k]))
            self.nb_boite.pack_start(carte, False, False, 0)
        self.nb_boite.show_all()
        self.nb_etat.set_text("%d cellules de code" % len(self.nb_cellules))

    def _nb_noyau(self):
        """The kernel of the notebook (started on demand, BLOCKING the first time: password). As root
        through the window's helper, so that the cells that use sudo / $SUDO or start the bench work."""
        if self.nb_noyau is not None:
            return self.nb_noyau
        gen = self.nb_gen = getattr(self, "nb_gen", 0) + 1
        tampon = [""]

        def ligne(t):
            if gen != self.nb_gen:
                return
            for l in (tampon[0] + t).splitlines(True):
                if not l.endswith("\n"):
                    tampon[0] = l
                    return
                im = re.match(r"\x00IMG (\S+)", l)
                m = re.match(r"\x00FIN (\d+) (-?\d+)", l)
                if im:
                    GLib.idle_add(self._nb_image, im.group(1))
                elif m:
                    GLib.idle_add(self._nb_fin, int(m.group(1)), int(m.group(2)))
                else:
                    GLib.idle_add(self._nb_sortie, l)
            tampon[0] = ""

        def fin(_rc):
            if gen == self.nb_gen:
                self.nb_noyau = None
                GLib.idle_add(self._nb_mort)
        self.nb_noyau = executer(self.racine, ["/usr/bin/python3", "-u", "-c", NOYAU], {"PYTHONUNBUFFERED": "1"},
                                 REPO, ligne, fin, root=True, stdin=True)
        return self.nb_noyau

    def nb_executer(self, liste):
        self.nb_file.extend(liste)
        for k in liste:
            self.nb_cellules[k]["statut"].set_markup('<span foreground="#888">en attente</span>')
        if self.nb_courante is None:
            self._nb_suivante()

    def nb_tout(self):
        self.nb_executer(list(range(len(self.nb_cellules))))

    def _nb_suivante(self):
        if not self.nb_file:
            self.nb_courante = None
            self.nb_etat.set_text("au repos")
            return
        k = self.nb_file.pop(0)
        c = self.nb_cellules[k]
        self.nb_courante = k
        buf = c["code"].get_buffer()
        src = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        c["sortie"].get_buffer().set_text("")
        c["sortie"].show()
        c["statut"].set_markup('<span foreground="%s">● en cours</span>' % style.JAUNE)
        c["num"].set_text("[*]")
        self._nb_classe(k, "nb-encours")
        self.nb_etat.set_text("cellule %d / %d" % (k + 1, len(self.nb_cellules)))
        def envoyer():
            try:
                n = self._nb_noyau()
                if n is None:
                    raise OSError("noyau non demarre")
                n.ecrire(json.dumps({"id": k, "code": src}) + "\n")
            except (OSError, ValueError) as e:
                GLib.idle_add(self._nb_sortie, "noyau : %s\n" % e)
                GLib.idle_add(self._nb_fin, k, 1)
        threading.Thread(target=envoyer, daemon=True).start()

    def _nb_sortie(self, txt):
        if self.nb_courante is None:
            return False
        v = self.nb_cellules[self.nb_courante]["sortie"]
        buf = v.get_buffer()
        buf.insert(buf.get_end_iter(), re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", txt))
        if buf.get_line_count() > 3000:
            buf.delete(buf.get_start_iter(), buf.get_iter_at_line(buf.get_line_count() - 3000))
        return False

    def _nb_image(self, chemin):
        if self.nb_courante is None:
            return False
        try:
            from gi.repository import GdkPixbuf
            pb = GdkPixbuf.Pixbuf.new_from_file(chemin)
        except GLib.Error as e:
            return self._nb_sortie("image %s : %s\n" % (chemin, e))
        try:
            os.unlink(chemin)
        except OSError:
            pass
        buf = self.nb_cellules[self.nb_courante]["sortie"].get_buffer()
        buf.insert_pixbuf(buf.get_end_iter(), pb)
        buf.insert(buf.get_end_iter(), "\n")
        return False

    def _nb_fin(self, k, rc):
        if k < len(self.nb_cellules):
            self.nb_cellules[k]["statut"].set_markup('<span foreground="%s">● %s</span>' % (
                (style.VERT, "ok") if rc == 0 else (style.ROUGE, "code %d" % rc)))
            self.nb_compteur += 1
            self.nb_cellules[k]["num"].set_text("[%d]" % self.nb_compteur)
            self._nb_classe(k, "nb-ok" if rc == 0 else "nb-ko")
        if rc != 0:
            for j in self.nb_file:
                self.nb_cellules[j]["statut"].set_text("")
            self.nb_file = []           # stop at the first failing cell, as "Run all" does
        self.nb_courante = None
        self._nb_suivante()
        return False

    def _nb_mort(self):
        if self.nb_courante is not None:
            self._nb_sortie("[noyau arrete]\n")
            self._nb_fin(self.nb_courante, 1)
        return False

    def nb_interrompre(self):
        if self.nb_noyau is not None:
            self.nb_noyau.signal(signal.SIGINT)

    def nb_redemarrer(self, silence=False):
        n, self.nb_noyau = self.nb_noyau, None
        self.nb_gen = getattr(self, "nb_gen", 0) + 1        # what the old kernel still says is ignored
        self.nb_file = []
        if n is not None:
            n.signal(signal.SIGTERM)
        self.nb_courante = None
        if not silence:
            self.nb_etat.set_text("noyau redemarre")
            for c in self.nb_cellules:
                c["statut"].set_text("")

    def nb_enregistrer(self):
        """Writes the edited code back into the .ipynb (outputs left out)."""
        cells = self.nb_json.get("cells", [])
        for c in self.nb_cellules:
            buf = c["code"].get_buffer()
            src = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
            cells[c["index"]]["source"] = src.splitlines(True)
        try:
            with open(self.nb_chemin, "w") as f:
                json.dump(self.nb_json, f, ensure_ascii=False, indent=1)
                f.write("\n")
            self.nb_etat.set_text("enregistre : %s" % os.path.basename(self.nb_chemin))
        except OSError as e:
            self.nb_etat.set_text("non enregistre : %s" % e)

    # ══ WIKI ═══════════════════════════════════════════════════════════════
    def _onglet_wiki(self):
        p = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        p.set_border_width(6)
        g = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.wiki_cherche = Gtk.SearchEntry(placeholder_text="chercher dans la page")
        self.wiki_cherche.connect("activate", lambda *_: self.wiki_suivant())
        self.wiki_cherche.connect("search-changed", lambda *_: self.wiki_suivant(depuis_debut=True))
        g.pack_start(self.wiki_cherche, False, False, 0)
        self.wiki_store = Gtk.ListStore(str, str)
        for titre, chemin in PAGES_WIKI:
            self.wiki_store.append([titre, chemin])
        vue = Gtk.TreeView(model=self.wiki_store, headers_visible=False)
        vue.append_column(Gtk.TreeViewColumn("", Gtk.CellRendererText(), text=0))
        vue.get_selection().connect("changed", self._wiki_ouvrir)
        sw = Gtk.ScrolledWindow()
        sw.set_size_request(260, -1)
        sw.add(vue)
        g.pack_start(sw, True, True, 0)
        p.pack1(g, False, False)
        self.wiki_vue = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD, left_margin=16, right_margin=16,
                                     top_margin=10, cursor_visible=False)
        md_tags(self.wiki_vue.get_buffer())
        css = Gtk.CssProvider()
        css.load_from_data(style.tm(b""".md-table { border: 1px solid #343a46; margin: 6px 0 10px 0; }
.md-tete { background-color: #2b303b; border: 1px solid #343a46; }
.md-pair { background-color: #20242c; border: 1px solid #343a46; }
.md-impair { background-color: #1a1d23; border: 1px solid #343a46; }
.md-tete label, .md-pair label, .md-impair label { color: #d7dce5; }"""))
        from gi.repository import Gdk
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.wiki_vue.connect("button-release-event", self._wiki_clic)
        self.wiki_vue.connect("motion-notify-event", self._wiki_survol)
        self._wiki_vue_liste = vue
        self._wiki_fichier = None
        sw2 = Gtk.ScrolledWindow()
        sw2.add(self.wiki_vue)
        p.pack2(sw2, True, False)
        if PAGES_WIKI:
            vue.get_selection().select_path(Gtk.TreePath.new_first())
        return p

    def _wiki_ouvrir(self, sel):
        m, it = sel.get_selected()
        if not it:
            return
        self._wiki_charger(m[it][1])

    def _wiki_charger(self, chemin):
        try:
            with open(chemin, errors="replace") as f:
                texte = f.read()
        except OSError as e:
            texte = "%s\n" % e
        self._wiki_fichier = chemin
        # the tables of the previous page are widgets of the view
        for w in self.wiki_vue.get_children():
            self.wiki_vue.remove(w)
        md_buffer(self.wiki_vue.get_buffer(), texte, vue=self.wiki_vue, base=os.path.dirname(chemin),
                  ouvrir=self._wiki_lien)
        self.wiki_vue.scroll_to_iter(self.wiki_vue.get_buffer().get_start_iter(), 0, False, 0, 0)

    def _wiki_lien_sous(self, ev):
        x, y = self.wiki_vue.window_to_buffer_coords(Gtk.TextWindowType.WIDGET, int(ev.x), int(ev.y))
        ok, it = self.wiki_vue.get_iter_at_location(x, y)
        if not ok:
            return None
        liens = getattr(self.wiki_vue.get_buffer(), "md_liens", {})
        for t in it.get_tags():
            if t in liens:
                return liens[t]
        return None

    def _wiki_survol(self, _w, ev):
        from gi.repository import Gdk
        win = self.wiki_vue.get_window(Gtk.TextWindowType.TEXT)
        if win:
            win.set_cursor(Gdk.Cursor.new_from_name(win.get_display(),
                                                    "pointer" if self._wiki_lien_sous(ev) else "text"))
        return False

    def _wiki_clic(self, _w, ev):
        if ev.button != 1 or self.wiki_vue.get_buffer().get_has_selection():
            return False
        cible = self._wiki_lien_sous(ev)
        if cible:
            self._wiki_lien(cible)
        return False

    def _wiki_lien(self, cible):
        """A link of the page: another Markdown page opens here, a heading
        (#...) is searched in the page, anything else goes to the desktop."""
        if cible.startswith("#"):
            mot = cible[1:].replace("-", " ")
            buf = self.wiki_vue.get_buffer()
            r = buf.get_start_iter().forward_search(mot, Gtk.TextSearchFlags.CASE_INSENSITIVE, None)
            if r:
                self.wiki_vue.scroll_to_iter(r[0], 0.0, True, 0, 0.05)
            return
        if re.match(r"^[a-z][a-z0-9+.-]*:", cible):
            subprocess.Popen(["xdg-open", cible], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        f = os.path.normpath(os.path.join(os.path.dirname(self._wiki_fichier or REPO), cible.split("#")[0]))
        if f.endswith(".md") and os.path.isfile(f):
            for k, rang in enumerate(self.wiki_store):
                if os.path.realpath(rang[1]) == os.path.realpath(f):
                    self._wiki_vue_liste.get_selection().select_path(Gtk.TreePath.new_from_indices([k]))
                    return
            self._wiki_charger(f)
        elif os.path.exists(f):
            subprocess.Popen(["xdg-open", f], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def wiki_suivant(self, depuis_debut=False):
        buf = self.wiki_vue.get_buffer()
        buf.remove_tag_by_name("trouve", buf.get_start_iter(), buf.get_end_iter())
        q = self.wiki_cherche.get_text()
        if not q:
            return
        depart = buf.get_start_iter() if depuis_debut or not getattr(self, "_wiki_pos", None) else \
            buf.get_iter_at_offset(self._wiki_pos)
        r = depart.forward_search(q, Gtk.TextSearchFlags.CASE_INSENSITIVE, None) or \
            buf.get_start_iter().forward_search(q, Gtk.TextSearchFlags.CASE_INSENSITIVE, None)
        if r:
            a, z = r
            buf.apply_tag_by_name("trouve", a, z)
            self._wiki_pos = z.get_offset()
            self.wiki_vue.scroll_to_iter(a, 0.1, True, 0, 0.3)

    # ══ TRUNK SIP: the way out to the public network, typed here ════════════
    def _onglet_trunk(self):
        """The SIP trunk of the bench (an account at a SIP operator). NOTHING of it is in the
        repository: server, SIP login and password are typed here and written to
        /etc/asterisk/pjsip_trunk.conf (root, mode 640, included by pjsip.conf), then Asterisk
        is reloaded. The dialplan reaches it as PJSIP/<number>@trunk_sip; its calls arrive in
        [trunk_in]."""
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        b.set_border_width(10)
        g = Gtk.Grid(column_spacing=10, row_spacing=6)
        b.pack_start(g, False, False, 0)
        self.tk = {}
        for i, (cle, lab, aide, secret) in enumerate((
                ("serveur", "Serveur SIP", "le registrar de l operateur, par exemple sip.exemple.net (ou hote:port)", False),
                ("user", "Identifiant SIP", "le login SIP du compte chez l operateur", False),
                ("mdp", "Mot de passe SIP", "il n est ecrit que dans /etc/asterisk/pjsip_trunk.conf (root, 640)", True),
                ("numero", "Numero presente", "facultatif : le numero montre a l appele (defaut : l identifiant)", False))):
            l = Gtk.Label(label=lab, xalign=1)
            e = Gtk.Entry(width_chars=42, placeholder_text=aide)
            if secret:
                e.set_visibility(False)
                e.set_input_purpose(Gtk.InputPurpose.PASSWORD)
            g.attach(l, 0, i, 1, 1)
            g.attach(e, 1, i, 1, 1)
            self.tk[cle] = e
        self.tk_reg = Gtk.CheckButton(label="s enregistrer aupres de l operateur (appels entrants)")
        self.tk_reg.set_active(True)
        g.attach(self.tk_reg, 1, 4, 1, 1)
        ligne = Gtk.Box(spacing=6)
        b.pack_start(ligne, False, False, 0)
        for lab, cls, f in (("Ecrire le trunk et recharger Asterisk", "suggested-action", self.tk_ecrire),
                            ("Etat", None, self.tk_etat), ("Retirer le trunk", "destructive-action", self.tk_retirer)):
            bt = Gtk.Button(label=lab)
            if cls:
                bt.get_style_context().add_class(cls)
            bt.connect("clicked", lambda _b, f=f: f())
            ligne.pack_start(bt, False, False, 0)
        self.tk_sortie, sw = self._texte(160)
        b.pack_start(sw, True, True, 0)
        self._remplir(self.tk_sortie, "Le trunk n est ecrit nulle part dans le depot : renseigner le compte, puis "
                                      "« Ecrire le trunk ».\n« Etat » montre ce qu Asterisk en dit (sans le mot de passe).\n")
        return b

    def _tk_dire(self, txt):
        buf = self.tk_sortie.get_buffer()
        buf.insert(buf.get_end_iter(), txt)
        _vers_la_fin_tv(self.tk_sortie)
        return False

    def tk_ecrire(self):
        v = {k: e.get_text().strip() for k, e in self.tk.items()}
        v["mdp"] = self.tk["mdp"].get_text()
        err = []
        if not re.match(r"^[A-Za-z0-9.-]+(:\d+)?$", v["serveur"]):
            err.append("serveur : un nom d hote ou une adresse (hote ou hote:port)")
        if not re.match(r"^[\w.@+-]+$", v["user"]):
            err.append("identifiant : lettres, chiffres, . @ + - _")
        if not v["mdp"] or re.search(r"[\r\n;]", v["mdp"]):
            err.append("mot de passe : requis, sans retour a la ligne ni point-virgule (commentaire d Asterisk)")
        if v["numero"] and not re.match(r"^[\w.+-]+$", v["numero"]):
            err.append("numero presente : chiffres, +, lettres")
        if err:
            return self._remplir(self.tk_sortie, "Refuse :\n  " + "\n  ".join(err) + "\n")
        v["numero"] = v["numero"] or v["user"]
        v["hote"] = v["serveur"].split(":")[0]
        conf = TRUNK_MODELE % v + ((TRUNK_REG % v) if self.tk_reg.get_active() else "")
        # through a file of the user's own (0600), installed by root, then removed
        fd, tmp = __import__("tempfile").mkstemp(prefix="trunk-", suffix=".conf")
        with os.fdopen(fd, "w") as f:
            f.write(conf)
        cmd = ("install -m 640 -o asterisk -g asterisk '%(t)s' %(d)s/pjsip_trunk.conf 2>/dev/null "
               "|| install -m 640 '%(t)s' %(d)s/pjsip_trunk.conf; rc=$?; rm -f '%(t)s'; [ $rc = 0 ] || exit $rc; "
               "grep -q '^#tryinclude pjsip_trunk.conf' %(d)s/pjsip.conf "
               "|| printf '\\n; the SIP trunk, written by osmo-gtk (tab Trunk SIP)\\n#tryinclude pjsip_trunk.conf\\n' >> %(d)s/pjsip.conf; "
               "asterisk -rx 'module reload res_pjsip.so' >/dev/null 2>&1; sleep 3; "
               "echo 'trunk ecrit : %(d)s/pjsip_trunk.conf'; asterisk -rx 'pjsip show registrations' 2>&1 | tail -n 6"
               % {"t": tmp, "d": TRUNK_DIR})
        self.tk["mdp"].set_text("")
        self._remplir(self.tk_sortie, "ecriture du trunk %s@%s ...\n" % (v["user"], v["serveur"]))
        self.lancer([], argv=["bash", "-c", cmd], cwd=REPO, ecrire=self._tk_dire)

    def tk_etat(self):
        self._remplir(self.tk_sortie, "")
        self.lancer([], argv=["bash", "-c",
                              "[ -f %(d)s/pjsip_trunk.conf ] && echo 'trunk : '$(sed -n 's/^client_uri=//p; s/^contact=//p' %(d)s/pjsip_trunk.conf | head -n 1) "
                              "|| echo 'pas de trunk ecrit (%(d)s/pjsip_trunk.conf)'; "
                              "asterisk -rx 'pjsip show registrations' 2>&1 | tail -n 8; "
                              "asterisk -rx 'pjsip show endpoint trunk_sip' 2>&1 | grep -E 'Endpoint:|Contact:|Unable' | head -n 4"
                              % {"d": TRUNK_DIR}], cwd=REPO, ecrire=self._tk_dire)

    def tk_retirer(self):
        self._remplir(self.tk_sortie, "")
        self.lancer([], argv=["bash", "-c",
                              "rm -f %(d)s/pjsip_trunk.conf && asterisk -rx 'module reload res_pjsip.so' >/dev/null 2>&1; "
                              "echo 'trunk retire : plus de sortie SIP vers l exterieur'" % {"d": TRUNK_DIR}],
                    cwd=REPO, ecrire=self._tk_dire)

    # ══ JOURNAUX: chain (dsp, qemu, osmocon, mobile, pont...), mailbox, Osmocom ══
    def _onglet_journaux(self):
        p = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        p.set_border_width(6)
        self.jx_sources = sources_journaux()
        self.jx_store = Gtk.TreeStore(str, str, int)       # state, name, index (-1: group)
        groupes, self.jx_iters = {}, {}
        for i, (g, nom, _k, _c, _h) in enumerate(self.jx_sources):
            if g not in groupes:
                groupes[g] = self.jx_store.append(None, ["", "<b>%s</b>" % GLib.markup_escape_text(g), -1])
            self.jx_iters[i] = self.jx_store.append(groupes[g], ["", GLib.markup_escape_text(nom), i])
        vue = Gtk.TreeView(model=self.jx_store, headers_visible=False)
        vue.append_column(Gtk.TreeViewColumn("", Gtk.CellRendererText(), markup=0))
        vue.append_column(Gtk.TreeViewColumn("", Gtk.CellRendererText(), markup=1))
        vue.expand_all()
        vue.get_selection().connect("changed", lambda *_: self.jx_lire(force=True))
        self.jx_vue = vue
        sw = Gtk.ScrolledWindow()
        sw.set_size_request(300, -1)
        sw.add(vue)
        p.pack1(sw, False, False)
        d = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        haut = Gtk.Box(spacing=6)
        d.pack_start(haut, False, False, 0)
        self.jx_suivre = Gtk.CheckButton(label="suivre")
        self.jx_suivre.set_active(True)
        self.jx_filtre = Gtk.SearchEntry(placeholder_text="filtre (texte ou regex)")
        self.jx_filtre.connect("search-changed", lambda *_: self.jx_lire(force=True))
        self.jx_n = Gtk.SpinButton.new_with_range(100, 20000, 100)
        self.jx_n.set_value(1000)
        self.jx_n.connect("value-changed", lambda *_: self.jx_lire(force=True))
        haut.pack_start(self.jx_suivre, False, False, 0)
        haut.pack_start(Gtk.Label(label="lignes"), False, False, 0)
        haut.pack_start(self.jx_n, False, False, 0)
        haut.pack_start(self.jx_filtre, True, True, 0)
        self.jx_ou = Gtk.Label(xalign=0, selectable=True)
        d.pack_start(self.jx_ou, False, False, 0)
        self.jx_texte, sw2 = self._texte(sombre=True)
        d.pack_start(sw2, True, True, 0)
        p.pack2(d, True, False)
        vue.get_selection().select_iter(self.jx_iters[0])
        GLib.timeout_add(1500, self._jx_tic)
        return p

    def _jx_tic(self):
        # only while the tab is shown: states of every source (file sizes, the /proc scan), then the
        # selected one re-read in a thread when followed
        if self.onglets.get_nth_page(self.onglets.get_current_page()) is not self.jx_page:
            return True
        for i, (_g, _n, k, c, _h) in enumerate(self.jx_sources):
            if k == "file":
                ok = os.path.exists(c) and os.path.getsize(c) > 0
                self.jx_store[self.jx_iters[i]][0] = '<span foreground="%s">●</span>' % (style.tm("#50FA7B") if ok else "#555")
            elif k == "osmo":
                self.jx_store[self.jx_iters[i]][0] = '<span foreground="%s">●</span>' % (
                    style.tm("#50FA7B") if pid_proc(c) else style.tm("#FF5555"))
        if self.jx_suivre.get_active() and not getattr(self, "_jx_occupe", False):
            self.jx_lire()
        return True

    def jx_lire(self, force=False):
        if not force and getattr(self, "_jx_occupe", False):
            return
        m, it = self.jx_vue.get_selection().get_selected()
        if not it or m[it][2] < 0:
            return
        source = m[it][2]
        _g, _nom, kind, cible, hint = self.jx_sources[source]
        n = int(self.jx_n.get_value())
        q = self.jx_filtre.get_text().strip()
        numero = self._jx_numero = getattr(self, "_jx_numero", 0) + 1

        def faire():
            if kind == "fenetre":
                txt, ou = "\n".join(self.journal_txt.splitlines()[-n:]) + "\n", "commandes lancees par cette fenetre"
            else:
                txt, ou = lire_journal(kind, cible, n)
            if txt is None:
                txt = "(%s absent%s)\n" % (cible, " : " + hint if hint else "")
            if q:
                nu = lambda l: re.sub(r"\x1b\[[0-9;]*m", "", l)
                try:
                    r = re.compile(q, re.I)
                    txt = "\n".join(l for l in txt.splitlines() if r.search(nu(l))) + "\n"
                except re.error:
                    txt = "\n".join(l for l in txt.splitlines() if q.lower() in nu(l).lower()) + "\n"
            GLib.idle_add(self._jx_montrer, numero, (source, n, q), txt, ou, colorer(txt))
        self._jx_occupe = True
        threading.Thread(target=faire, daemon=True).start()

    def _jx_montrer(self, numero, source, txt, ou, segs):
        if numero != self._jx_numero:
            return False
        self._jx_occupe = False
        self.jx_ou.set_text(ou)
        self._actualiser_journal(self.jx_texte, source, txt, segs)
        return False

    # ══ INFOS: the most the machine and the bench can say ══════════════════
    # ── Telephones: the phones of the node (Network Monitor, Android / postmarketOS) ──
    # One tab for what was only in a terminal: the invitation of a NAMED user as
    # a QR code (osmo-inscription --nouveau-qrcode), the accounts and who is on
    # line, the way out to the outside, the phone that lends its SIM (proxy) and
    # the Bluetooth line. Talks to the osmo-inscription service of THIS machine
    # (http://127.0.0.1:8088/admin/..., local only).
    TEL_API = "http://127.0.0.1:%s" % os.environ.get("OSMO_INSCRIPTION_PORT", "8088")

    def _tel_http(self, chemin, corps=None):
        import urllib.error
        import urllib.request
        req = urllib.request.Request(self.TEL_API + chemin, data=None if corps is None else json.dumps(corps).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.loads(r.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            try:
                return json.loads(e.read().decode() or "{}")
            except ValueError:
                return {"ok": False, "error": "HTTP %d" % e.code}
        except (OSError, ValueError) as e:
            return {"ok": False, "error": "service osmo-inscription injoignable (%s)" % e}

    def _tel_fil(self, chemin, corps, suite):
        threading.Thread(target=lambda: GLib.idle_add(suite, self._tel_http(chemin, corps)), daemon=True).start()

    def _onglet_telephones(self):
        p = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        p.set_border_width(6)
        # left: the invitation and its QR code
        g = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        g.set_size_request(380, -1)
        t = Gtk.Label(xalign=0)
        t.set_markup("<b>Inviter un telephone</b>")
        g.pack_start(t, False, False, 0)
        aide = Gtk.Label(xalign=0, wrap=True)
        aide.set_text("Un pseudo par personne (obligatoire), puis le QR code : dans Network Monitor "
                      "(Android ou postmarketOS), « Demarrage rapide » puis « Scanner le QR code ». "
                      "L invitation sert une fois.")
        g.pack_start(aide, False, False, 0)
        ligne = Gtk.Box(spacing=6)
        self.tel_pseudo = Gtk.Entry(placeholder_text="pseudo de la personne")
        self.tel_pseudo.connect("activate", lambda *_: self.tel_inviter())
        ligne.pack_start(self.tel_pseudo, True, True, 0)
        b = Gtk.Button(label="Creer le QR code")
        b.connect("clicked", lambda *_: self.tel_inviter())
        ligne.pack_start(b, False, False, 0)
        g.pack_start(ligne, False, False, 0)
        self.tel_qr = Gtk.Image()
        g.pack_start(self.tel_qr, False, False, 6)
        self.tel_lien = Gtk.Label(xalign=0, wrap=True, selectable=True)
        self.tel_lien.set_line_wrap_mode(Pango.WrapMode.CHAR)
        g.pack_start(self.tel_lien, False, False, 0)
        self.tel_copier = Gtk.Button(label="Copier le lien")
        self.tel_copier.set_sensitive(False)
        self.tel_copier.connect("clicked", lambda *_: Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(
            getattr(self, "_tel_lien", ""), -1))
        g.pack_start(self.tel_copier, False, False, 0)
        p.pack1(g, False, False)
        # right: accounts, proxy, Bluetooth
        d = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        haut = Gtk.Box(spacing=6)
        bt = Gtk.Button(label="Actualiser")
        bt.connect("clicked", lambda *_: self.tel_actualiser())
        haut.pack_start(bt, False, False, 0)
        self.tel_demarrage = Gtk.Button(label="Demarrer le service")
        self.tel_demarrage.set_tooltip_text("Demarre osmo-inscription (port 8088, reseau local de confiance uniquement).")
        self.tel_demarrage.connect("clicked", self.tel_demarrer)
        haut.pack_start(self.tel_demarrage, False, False, 0)
        self._tel_demarrage_en_cours = False
        self.tel_heure = Gtk.Label(xalign=0)
        haut.pack_start(self.tel_heure, False, False, 0)
        d.pack_start(haut, False, False, 0)
        # number, pseudo, state markup, way out, on line
        self.tel_store = Gtk.ListStore(str, str, str, bool)
        vue = Gtk.TreeView(model=self.tel_store)
        for i, titre in ((2, ""), (0, "poste"), (1, "pseudo")):
            r = Gtk.CellRendererText()
            vue.append_column(Gtk.TreeViewColumn(titre, r, **({"markup": i} if i == 2 else {"text": i})))
        rt = Gtk.CellRendererToggle()
        rt.connect("toggled", self._tel_sortie)
        vue.append_column(Gtk.TreeViewColumn("sortie vers l exterieur", rt, active=3))
        sw = Gtk.ScrolledWindow()
        sw.add(vue)
        d.pack_start(sw, True, True, 0)
        self.tel_vue = vue
        vue.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        # the clean-up: selected phones, those that are off line, everything
        menage = Gtk.Box(spacing=6)
        for texte, quoi, aide in (
                ("Effacer la selection", "selection", "Retire les postes selectionnes (Ctrl ou Maj pour plusieurs)."),
                ("Effacer les hors ligne", "hors_ligne", "Retire tous les postes qui ne sont pas en ligne en ce moment."),
                ("Tout effacer", "tous", "Retire TOUS les postes : chaque telephone devra etre reinvite."),
                ("Effacer les invitations", "invitations", "Annule les invitations en attente, jamais utilisees.")):
            bm = Gtk.Button(label=texte)
            bm.set_tooltip_text(aide + " Les numeros redeviennent libres.")
            bm.connect("clicked", self._tel_effacer, quoi)
            menage.pack_start(bm, False, False, 0)
        d.pack_start(menage, False, False, 0)
        self.tel_invits = Gtk.Label(xalign=0, wrap=True)
        d.pack_start(self.tel_invits, False, False, 0)
        self.tel_proxy = Gtk.Label(xalign=0, wrap=True)
        d.pack_start(self.tel_proxy, False, False, 0)
        bas = Gtk.Box(spacing=6)
        self.tel_bt = Gtk.Label(xalign=0, wrap=True)
        bas.pack_start(self.tel_bt, True, True, 0)
        ba = Gtk.Button(label="Associer un telephone (Bluetooth)")
        ba.set_tooltip_text("Le noeud devient visible 3 min ; associez-le depuis les reglages Bluetooth du "
                            "telephone, ou depuis l onglet Proxy de l appli. La ligne se met en place seule.")
        ba.connect("clicked", lambda *_: self._tel_fil("/admin/bluetooth/associer", {}, lambda r: self.tel_actualiser()))
        bas.pack_start(ba, False, False, 0)
        d.pack_start(bas, False, False, 0)
        p.pack2(d, True, False)
        GLib.timeout_add_seconds(5, self._tel_tic, p)
        return p

    def _tel_tic(self, page):
        if self.onglets.get_nth_page(self.onglets.get_current_page()) is page:
            self.tel_actualiser()
        return True

    def tel_demarrer(self, *_):
        if self._tel_demarrage_en_cours:
            return False
        self._tel_demarrage_en_cours = True
        self.tel_demarrage.set_sensitive(False)
        self.tel_heure.set_text("Demarrage de osmo-inscription...")
        self.lancer([], argv=["systemctl", "start", "osmo-inscription.service"],
                    cwd=REPO, root=True, apres=self._tel_demarre)
        return False

    def _tel_demarre(self, rc):
        self._tel_demarrage_en_cours = False
        self.tel_demarrage.set_sensitive(True)
        if rc != 0:
            self.tel_heure.set_text("Demarrage refuse ou en echec (code %s) : journalctl -u osmo-inscription" % rc)
            self.ecrire("osmo-inscription : journalctl -u osmo-inscription -n 50 --no-pager\n")
        else:
            self.tel_actualiser()
        return False

    def tel_actualiser(self):
        if not self._tel_demarrage_en_cours:
            self._tel_fil("/admin/etat", None, self._tel_montrer)
        return False

    def _tel_montrer(self, e):
        if self._tel_demarrage_en_cours:
            return False
        if not e.get("ok"):
            self.tel_demarrage.show()
            self.tel_heure.set_text(e.get("error", "erreur"))
            return False
        self.tel_demarrage.hide()
        self.tel_heure.set_text("noeud %s - releve a %s" % (e.get("noeud") or "?", time.strftime("%H:%M:%S")))
        lignes = [[c["num"], c["pseudo"],
                   '<span foreground="%s">●</span>' % (style.VERT if c["en_ligne"] else style.GRIS),
                   c["sortie"]] for c in e.get("comptes", [])]
        if lignes != [list(r) for r in self.tel_store]:      # unchanged: the selection stays
            self.tel_store.clear()
            for li in lignes:
                self.tel_store.append(li)
        inv = e.get("invitations", [])
        self.tel_invits.set_text("Invitations en attente : " + (", ".join(
            "%s… (%s)" % (i["debut"], i["pseudo"] or "sans pseudo") for i in inv) or "aucune"))
        px = e.get("proxy", {})
        self.tel_proxy.set_text("Pret de SIM (SMS) : " + (
            "poste %s, vers %s, %d SMS en attente" % (px.get("user"), px.get("dest") or "?", px.get("attente", 0))
            if px.get("actif") else "aucun telephone ne prete sa SIM"))
        b = e.get("bluetooth", {})
        li = b.get("ligne")
        if b.get("fenetre"):
            txt = "le noeud « %s » attend un telephone (encore %d s)" % ((b.get("adaptateur") or {}).get("nom", "?"), b["fenetre"])
        elif li:
            nom = next((x["nom"] for x in b.get("appaires", []) if x["adresse"] == li["adresse"]), li["adresse"])
            txt = "%s, %s" % (nom, ("connecte, ligne libre" if li.get("etat") == "Free" else "en appel")
                              if li.get("connecte") else "hors de portee")
        else:
            txt = b.get("message") or "aucun telephone associe"
        self.tel_bt.set_text("Ligne Bluetooth (appels) : " + txt)
        return False

    def _tel_effacer(self, _b, quoi):
        m, chemins = self.tel_vue.get_selection().get_selected_rows()
        nums = [m[c][0] for c in chemins]
        corps, question = {
            "selection": ({"nums": nums}, "Effacer %s ?" % (", ".join(nums) or "(aucun poste selectionne)")),
            "hors_ligne": ({"hors_ligne": True}, "Effacer tous les postes hors ligne ?"),
            "tous": ({"tous": True}, "Effacer TOUS les postes du noeud ?"),
            "invitations": ({"invitations": True}, "Annuler les invitations en attente ?"),
        }[quoi]
        if quoi == "selection" and not nums:
            self.tel_heure.set_text("selectionnez d abord un ou plusieurs postes")
            return
        dlg = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
                                buttons=Gtk.ButtonsType.OK_CANCEL, text=question)
        dlg.format_secondary_text("Un poste efface ne peut plus se connecter : son telephone devra scanner une "
                                  "nouvelle invitation. Les numeros redeviennent libres.")
        ok = dlg.run() == Gtk.ResponseType.OK
        dlg.destroy()
        if ok:
            self._tel_fil("/admin/effacer", corps, self._tel_efface)

    def _tel_efface(self, r):
        self.tel_actualiser()
        if r.get("ok"):
            self.tel_heure.set_text("effaces : %s, %d invitation(s)" % (" ".join(r.get("postes", [])) or "aucun poste",
                                                                        r.get("invitations", 0)))
        else:
            self.tel_heure.set_text(r.get("error", "erreur"))
        return False

    def _tel_sortie(self, _r, chemin):
        it = self.tel_store.get_iter(chemin)
        num, oui = self.tel_store[it][0], not self.tel_store[it][3]
        self._tel_fil("/admin/sortie", {"num": num, "oui": oui}, lambda r: self.tel_actualiser())

    def tel_inviter(self):
        pseudo = self.tel_pseudo.get_text().strip()
        if not pseudo:
            self.tel_lien.set_text("Il faut un pseudo : pas d invitation sans nom.")
            return
        self._tel_fil("/admin/invitation", {"pseudo": pseudo}, self._tel_invite)

    def _tel_invite(self, r):
        if not r.get("ok"):
            self.tel_qr.clear()
            self.tel_copier.set_sensitive(False)
            self.tel_lien.set_text(r.get("error", "erreur"))
            return False
        self._tel_lien = r["lien"]
        self.tel_lien.set_text(r["lien"])
        self.tel_copier.set_sensitive(True)
        self.tel_pseudo.set_text("")
        try:        # the PNG goes through a pipe: the secret never lands in a file
            png = subprocess.run(["qrencode", "-o", "-", "-s", "7", "-m", "3", r["lien"]],
                                 capture_output=True, check=True, timeout=10).stdout
            ld = GdkPixbuf.PixbufLoader.new_with_type("png")
            ld.write(png)
            ld.close()
            self.tel_qr.set_from_pixbuf(ld.get_pixbuf())
        except (OSError, subprocess.SubprocessError, GLib.Error) as err:
            self.tel_qr.clear()
            self.tel_lien.set_text("%s\n(QR code impossible : %s - apt install qrencode)" % (r["lien"], err))
        self.tel_actualiser()
        return False

    def _onglet_infos(self):
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        b.set_border_width(6)
        haut = Gtk.Box(spacing=6)
        b.pack_start(haut, False, False, 0)
        bt = Gtk.Button(label="Actualiser")
        bt.connect("clicked", lambda *_: self.infos_actualiser())
        haut.pack_start(bt, False, False, 0)
        self.infos_heure = Gtk.Label(xalign=0)
        haut.pack_start(self.infos_heure, False, False, 0)
        self.infos_vue, sw = self._texte()
        b.pack_start(sw, True, True, 0)
        return b

    def infos_actualiser(self):
        threading.Thread(target=lambda: GLib.idle_add(self._infos_montrer, infos_texte()), daemon=True).start()
        return False

    def _infos_montrer(self, txt):
        self._remplir(self.infos_vue, txt, bas=False)
        self.infos_heure.set_text(time.strftime("releve a %H:%M:%S"))
        return False

    def tic_journaux(self):
        """Core and L23 tabs, only the one shown; files and journal read in a thread."""
        page = self.onglets.get_current_page()
        if page not in (1, 2) or getattr(self, "_jn_occupe", False):
            return True
        if page == 1:
            for row in self.core_store:
                row[0] = '<span foreground="%s">●</span>' % (style.tm("#50FA7B") if pid_proc(row[2]) else style.tm("#FF5555"))
            _nom, proc, _port = self._core_choisi()
            if not proc:
                return True

            def lire():
                txt, ou = lire_journal("osmo", proc, 300)
                GLib.idle_add(self._jn_core, proc, txt, ou, colorer(txt or ""))
        else:
            self.l23_lister(doux=True)          # the list follows what exists
            n = self._l23_n()
            if n == 1:
                p = pid_de("mobile")
                self.l23_etat.set_markup('<span foreground="%s">●</span> mobile%s  VTY %d' % (
                    style.tm("#50FA7B") if p else style.tm("#FF5555"), " (pid %d)" % p if p else "", port_mobile()))
            else:
                prog = self._l23_prog(n)[0]
                port = self._l23_port()
                self.l23_etat.set_markup('<span foreground="%s">●</span> MS %d : %s%s' % (
                    style.tm("#FF5555") if prog == "aucune" else style.tm("#50FA7B"), n,
                    "pas de couche 2/3" if prog == "aucune" else GLib.markup_escape_text(prog),
                    "  VTY %d" % port if port else ""))

            def lire(n=n):
                f = os.path.join(RUNDIR if n == 1 else "/tmp/c54x-pont%d" % n, "mobile.log")
                t = queue(f, ansi=True) or "(pas de %s)\n" % f
                GLib.idle_add(self._jn_l23, t, colorer(t), n)
        self._jn_occupe = True
        threading.Thread(target=lire, daemon=True).start()
        return True

    def _jn_core(self, proc, txt, ou, segs):
        self._jn_occupe = False
        if proc != self._core_choisi()[1]:
            return False
        self.core_titre.set_text("journal : " + ou)
        self._actualiser_journal(self.core_log, proc, txt or "", segs)
        return False

    def _jn_l23(self, txt, segs, n=1):
        self._jn_occupe = False
        if n != self._l23_n():
            return False                        # another instance was chosen meanwhile
        self._actualiser_journal(self.l23_log, "mobile" if n == 1 else "mobile-%d" % n, txt, segs)
        return False

    def _zone(self, f):
        z = Gtk.DrawingArea()
        z.connect("draw", lambda w, cr: f(cr, w.get_allocated_width(), w.get_allocated_height()))
        return z

    def _choix_sens(self):
        b = Gtk.Box(spacing=0)
        b.get_style_context().add_class("linked")
        r1 = Gtk.RadioButton.new_with_label(None, "Descendant")
        r2 = Gtk.RadioButton.new_with_label_from_widget(r1, "Montant")
        r1.set_tooltip_text("ce que la BTS emet vers le mobile (DL)")
        r2.set_tooltip_text("ce que le mobile emet vers la BTS (UL)")
        for r in (r1, r2):
            r.set_mode(False)               # drawn as two linked buttons, one pressed
            b.pack_start(r, False, False, 0)
        r1.connect("toggled", lambda r: r.get_active() and self._sens("DL"))
        r2.connect("toggled", lambda r: r.get_active() and self._sens("UL"))
        return b

    def _theme_changer(self, clair):
        """Keeps the mode and reopens the window in it, on the page shown."""
        try:
            style.theme_ecrire("clair" if clair else "sombre")
        except OSError as e:
            self.ecrire("mode %s : %s\n" % ("clair" if clair else "sombre", e))
            return
        argv, saute = [sys.executable, os.path.realpath(__file__)], False
        for a in sys.argv[1:]:                  # the same options, without the page asked at start
            if saute:
                saute = False
            elif a == "--onglet":
                saute = True
            elif not a.startswith("--onglet="):
                argv.append(a)
        try:
            page = self.onglets.get_nth_page(self.onglets.get_current_page())
            nom = self.onglets.get_tab_label_text(page) if page is not None else None
            if nom:
                argv += ["--onglet", nom]
        except Exception:      # the page is only a convenience
            pass
        env = dict(os.environ)
        env.pop("OSMO_GTK_THEME", None)     # the choice just written wins
        subprocess.Popen(argv, env=env, start_new_session=True)
        Gtk.main_quit()

    def _profil_relire(self):
        """The common profile as it is on the disk: the line, and the lists and box that read it
        (without running their commands again)."""
        self.e_profil.set_text(_cmd(["bash", BANC_ARGS, "profil"], timeout=5).strip())
        lu = dict(x.split("=", 1) for x in _cmd(["bash", BANC_ARGS, "lire"], timeout=5).split() if "=" in x)
        for c, h, v, defaut in ((self.c_ms, self._c_ms_h, lu.get("ms"), "osmocom"),
                                (self.c_voc, self._c_voc_h, lu.get("voc"), "rom")):
            c.handler_block(h)
            c.set_active_id(v if v else defaut)
            c.handler_unblock(h)
        self.c_asm.handler_block(self._c_asm_h)
        self.c_asm.set_active(lu.get("asm") == "oui")
        self.c_asm.handler_unblock(self._c_asm_h)
        self._reglages_dire()
        return False

    def _reglages_dire(self):
        """The settings button says what the next start will take."""
        a5 = self.c_a5.get_active()
        self.l_reglages.set_text("%s · %s · %s" % (
            {"magnetite": "Magnetite"}.get(self.c_ms.get_active_id(), "osmocom"),
            {"gapk": "gapk"}.get(self.c_voc.get_active_id(), "ROM"),
            self.A5_NOMS[a5].replace(" (en clair)", "") if a5 >= 0 else "A5/?")
            + (" · asm" if self.c_asm.get_active() else ""))

    def _sens(self, s):
        self.sens = s
        self.points.clear()
        self.yeux.clear()
        self.mesures.clear()
        self.dernier = None

    # ── the chain ──────────────────────────────────────────────────────────
    def ecrire(self, txt):
        self.journal_txt = (self.journal_txt + txt)[-400000:]
        lignes = [l for l in txt.splitlines() if l.strip()]
        if lignes:
            self.l_derniere.set_text(lignes[-1].strip())
        return False

    def lancer(self, args, brut=None, argv=None, ecrire=None, apres=None, cwd=None, root=True, env=None):
        """Runs a command, its output into ecrire, apres(rc) at the end. root: through the ONE root
        helper of the window (password asked once). Without argv: the chain (commande_chaine)."""
        ecrire = ecrire or self.ecrire
        if argv is None:
            argv, env0 = commande_chaine(args, brut)
            env = dict(env0, **(env or {}))
            ecrire("$ %s\n" % " ".join(argv))
        env = dict({"NO_COLOR": "1"}, **(env or {}))
        cwd = cwd or os.path.dirname(RUN_SH)

        def ligne(t):
            GLib.idle_add(ecrire, re.sub(r"\x1b\[[0-9;]*m", "", t))

        def fin(rc):
            GLib.idle_add(ecrire, "[fin, code %s]\n" % rc)
            if apres:
                GLib.idle_add(apres, rc)
            GLib.idle_add(self._root_etat)
        threading.Thread(target=executer, args=(self.racine, argv, env, cwd, ligne, fin, root), daemon=True).start()

    # ── THE 8 TIMESLOTS THAT LIGHT UP (they were a banner on the desktop
    # background: tools/osmo-topzone.py). Under the tabs, always visible:
    # one cell per timeslot of the cell, its channel type, ORANGE AND
    # BLINKING while it carries bursts - a TCH only with voice - plus the live
    # ARFCN / IMSI / A5. Data: timeslots.json, written by tools/osmo-ts-probe.py
    # (osmo-bsc config + VTY), started here when nobody runs it.
    def _ts_bande(self):
        b = Gtk.Box(spacing=4)
        b.get_style_context().add_class("osmo-pied")
        b.set_tooltip_text("les 8 timeslots de la cellule : son canal, allume quand il porte quelque chose")
        self.ts_cases = []
        for n in range(8):
            l = Gtk.Label()
            l.set_use_markup(True)
            b.pack_start(l, True, True, 0)
            self.ts_cases.append(l)
        self.ts_info = Gtk.Label(xalign=1)
        self.ts_info.set_use_markup(True)
        b.pack_end(self.ts_info, False, False, 6)
        self.ts_phase = False
        try:
            if subprocess.run(["pgrep", "-f", "osmo-ts-probe.py"], capture_output=True).returncode != 0:
                subprocess.Popen(["/usr/bin/python3", os.path.join(REPO, "tools", "osmo-ts-probe.py")], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            pass
        GLib.timeout_add(450, self._ts_tic)
        self._ts_tic()
        return b

    def _ts_tic(self):
        self.ts_phase = not self.ts_phase
        d = {}
        for f in ([os.path.join(os.environ["OSMO_FFT_DIR"], "timeslots.json")] if os.environ.get("OSMO_FFT_DIR") else []) + [
                "/run/osmo-fft/timeslots.json", "/tmp/timeslots.json"]:
            try:
                if time.time() - os.path.getmtime(f) < 30:
                    with open(f) as fh:
                        d = json.load(fh)
                    break
            except (OSError, ValueError):
                continue
        ts = {t.get("n"): t for t in d.get("ts", []) if isinstance(t, dict)}
        for n, l in enumerate(self.ts_cases):
            t = ts.get(n)
            if t is None:
                l.set_markup('<span background="%s" foreground="%s" font_family="monospace"> TS%d  -  </span>' % (
                    style.FOND_CASE, style.ENCRE_ETEINTE, n))
                continue
            typ = str(t.get("type", "?"))
            allume = bool(t.get("active")) and (bool(t.get("voice")) or not typ.startswith("TCH"))
            fond, encre = (style.tm("#ff8c1a") if self.ts_phase else style.tm("#b35a00"), style.tm("#000000")) if allume else (style.FOND_CASE, style.ENCRE_DOUCE)
            l.set_markup('<span background="%s" foreground="%s" font_family="monospace"> TS%d %s </span>' % (
                fond, encre, n, GLib.markup_escape_text(typ)))
        if ts:
            self.ts_info.set_markup(style.tm('<span foreground="#9aa7b8" size="small">%s · IMSI %s · A5/%s</span>') % tuple(
                GLib.markup_escape_text(str(d.get(k, "?"))) for k in ("arfcn", "imsi", "a5")))
        else:
            self.ts_info.set_markup(style.tm('<span foreground="#5a6478" size="small">pas de cellule (BSC arrete)</span>'))
        return True

    # ── THE OLD CONKY OF THE DESKTOP, AS A TAB. Same content and same source:
    # the machine (host, kernel, load, RAM, disk) then the sections of
    # tools/conky-osmo-status.sh (role, net, vue, services), whose Conky markup
    # (${colorN}, ${font}, ${alignr}...) is turned into Pango. Refreshed every
    # 5 s while the window lives; no conky needed.
    CONKY_COULEURS = {"": style.tm("#e8eef6"), "1": style.tm("#5ac8fa"), "2": style.tm("#3fe08a"), "3": style.tm("#ff5c6c"), "4": style.tm("#ffb347"),
                      "5": style.tm("#9aa7b8"), "6": style.tm("#b48cff"), "7": style.tm("#ffd166")}

    def _conky_pango(self, texte):
        out, ouvert = [], False
        for m in re.finditer(r"\$\{([^}]*)\}|([^$]+|\$)", texte):
            if m.group(2) is not None:
                out.append(GLib.markup_escape_text(m.group(2)))
                continue
            mot = m.group(1).split()
            if mot and mot[0].startswith("color") and mot[0][5:] in self.CONKY_COULEURS:
                if ouvert:
                    out.append("</span>")
                out.append('<span foreground="%s">' % self.CONKY_COULEURS[mot[0][5:]])
                ouvert = True
            elif mot and mot[0] in ("alignr", "alignc", "goto", "tab"):
                out.append("   ")
        if ouvert:
            out.append("</span>")
        return "".join(out)

    def _onglet_etat(self):
        sw = Gtk.ScrolledWindow()
        self.etat_l = Gtk.Label(xalign=0, yalign=0)
        self.etat_l.set_use_markup(True)
        self.etat_l.set_selectable(True)
        self.etat_l.set_margin_start(12)
        self.etat_l.set_margin_top(8)
        self.etat_l.set_margin_bottom(8)
        # the colours of this page are conky's, made for a DARK background: the page is an
        # instrument surface, as the logs and the plots (osmo_gtk_style.py)
        fond = Gtk.EventBox()
        fond.get_style_context().add_class("osmo-instrument")
        fond.add(self.etat_l)
        sw.add(fond)
        return sw

    def etat_lancer(self):
        def lire():
            def cmd(a):
                try:
                    return subprocess.run(a, capture_output=True, text=True, timeout=20).stdout.strip()
                except (OSError, subprocess.SubprocessError):
                    return ""
            st = os.path.join(REPO, "tools", "conky-osmo-status.sh")
            try:
                with open("/proc/loadavg") as fh:
                    charge = fh.read().split()[0]
                with open("/proc/meminfo") as fh:
                    mem = dict((l.split(":")[0], int(l.split()[1])) for l in fh if ":" in l)
                ram = "%.1f / %.1f Gio" % ((mem["MemTotal"] - mem["MemAvailable"]) / 1048576.0, mem["MemTotal"] / 1048576.0)
                dq = shutil.disk_usage("/")
                disque = "%.1f / %.1f Gio" % (dq.used / 2.0**30, dq.total / 2.0**30)
            except (OSError, KeyError, ValueError, IndexError):
                charge = ram = disque = "?"
            t = [style.tm('<span size="x-large" weight="bold" foreground="#5ac8fa">OSMO</span>'
                 '<span size="x-large" weight="bold" foreground="#b48cff">-OPERATOR</span>'),
                 style.tm('<span font_family="monospace" foreground="#9aa7b8">hote    </span><span foreground="#b48cff">%s</span>   %s') % (
                     GLib.markup_escape_text(os.uname().nodename), self._conky_pango(cmd(["bash", st, "role"]))),
                 style.tm('<span font_family="monospace" foreground="#9aa7b8">noyau   </span>%s   <span foreground="#9aa7b8">charge </span>'
                 '<span foreground="#ffb347">%s</span>') % (GLib.markup_escape_text(os.uname().release), charge),
                 style.tm('<span font_family="monospace" foreground="#9aa7b8">RAM     </span><span foreground="#3fe08a">%s</span>') % ram,
                 style.tm('<span font_family="monospace" foreground="#9aa7b8">Disque  </span><span foreground="#b48cff">%s</span>') % disque]
            for titre, section in (("Reseau", "net"), ("", "vue"), ("Services", "services")):
                t.append("")
                if titre:
                    t.append(style.tm('<span weight="bold" foreground="#5ac8fa">%s</span>') % titre)
                t.append('<span font_family="monospace">%s</span>' % self._conky_pango(cmd(["bash", st, section])))
            GLib.idle_add(self.etat_l.set_markup, "\n".join(t))
        threading.Thread(target=lire, daemon=True).start()
        if not getattr(self, "_etat_minuteur", False):
            self._etat_minuteur = True
            GLib.timeout_add_seconds(5, lambda: (self.etat_lancer(), True)[1])
        return False

    # ── osmo-egprs-web: the web console of the bench. The page "Trames"
    # (tools/osmo_gtk_trames.py) talks to its WebSocket and draws its frames, cells
    # and recorder in GTK; its other pages (spectra, configuration) open in the browser.
    WEB_URL = os.environ.get("OSMO_GTK_WEB_URL", "http://127.0.0.1:8080/")

    # ── Network Monitor (the phone application of the bench). It is a GTK 4 /
    # libadwaita program: a GTK 3 window cannot host it, so this tab starts
    # it (one instance) and says what it shares with the rest of osmo-gtk.
    NETMON = os.path.join(GSM_ROOT, "network_monitoring", "network-monitor.py")

    def _onglet_netmon(self):
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        b.set_border_width(12)
        l = Gtk.Label(xalign=0, wrap=True)
        l.set_markup("<b>Network Monitor</b> - l application telephone du banc (appels, SMS, services du noeud, trames, console VTY).\n"
                     "Elle s ouvre dans sa fenetre : c est un programme GTK 4, qu une fenetre GTK 3 ne peut pas contenir.\n"
                     "Ses trames viennent de la console web (page « Trames »), ses services et sa console VTY d osmo-reglages.")
        b.pack_start(l, False, False, 0)
        ligne = Gtk.Box(spacing=6)
        b.pack_start(ligne, False, False, 0)
        self.nm_proc = None
        self.nm_etat = Gtk.Label(xalign=0)

        def ouvrir(*_):
            if self.nm_proc is not None and self.nm_proc.poll() is None:
                self.nm_etat.set_text("deja ouvert")
                return
            if not os.path.isfile(self.NETMON):
                self.nm_etat.set_text("absent : %s" % self.NETMON)
                return
            try:
                self.nm_proc = subprocess.Popen(["/usr/bin/python3", self.NETMON], stdin=subprocess.DEVNULL,
                                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                self.nm_etat.set_text("ouvert")
            except OSError as e:
                self.nm_etat.set_text(str(e))
        bt = Gtk.Button(label="Ouvrir Network Monitor")
        bt.connect("clicked", ouvrir)
        ligne.pack_start(bt, False, False, 0)
        ligne.pack_start(self.nm_etat, False, False, 6)
        return b

    def _onglet_change(self, nb, page, _n):
        t = nb.get_tab_label_text(page)
        if t in self._vus:
            return
        self._vus.add(t)
        f = {"Kconfig": self.kc_charger, "Installation": self.install_lister, "Infos": self.infos_actualiser,
             "Telephones": self.tel_actualiser, "Mobile": self.mo_ouvrir, "L23": self.l23_lister,
             "Reseau": self.rs_actualiser, "Etat": self.etat_lancer, "Trames": self.trames.connecter, "FFT": self.fft.connecter}.get(t)
        if f:
            GLib.idle_add(f)

    # the root state, in the top bar
    def _root_etat(self):
        if os.geteuid() == 0:
            self.l_root.set_markup(style.tm('<span foreground="#50FA7B">● root</span>'))
            self.b_root.hide()
        elif self.racine.disponible():
            self.l_root.set_markup(style.tm('<span foreground="#50FA7B">● root (mot de passe donne)</span>'))
            self.b_root.hide()
        else:
            self.l_root.set_markup(style.tm('<span foreground="#FF5555">● pas root</span>'))
            self.b_root.show()
        return False

    def elever(self):
        """Asks for the root password now (once for the whole window)."""
        self.l_root.set_markup(style.tm('<span foreground="#F1FA8C">● mot de passe root...</span>'))
        threading.Thread(target=lambda: (self.racine.demarrer(), GLib.idle_add(self._root_etat)), daemon=True).start()
        return False

    def tic_etats(self):
        for n in ETAPES:
            p = pid_de(n)
            self.etats[n].set_markup('<span foreground="%s">●</span> %s' % (style.tm("#50FA7B") if p else style.tm("#FF5555"), n))
        snr = snr_du_banc()
        if snr is not None:
            self.s_snr.set_value(snr)
            self.l_bruit.set_text("(celui du banc : CALYPSO_BSP_SNR_DB=%g)" % snr)
        else:
            self.l_bruit.set_text("")
        return True

    # ── processing ─────────────────────────────────────────────────────────
    def _tic_cadence(self):
        self.tic()
        # the real rate, over the last second
        t = time.monotonic()
        self._cad_n += 1
        if t - self._cad_t >= 1.0:
            self.cadence_reelle = self._cad_n / (t - self._cad_t)
            self._cad_t, self._cad_n = t, 0
        # nothing is drawn outside the Air tab: no need to wake up 30 times a second
        visible = self.onglets.get_current_page() == 0
        GLib.timeout_add(self.periode if visible else CADENCE_LENTE_MS, self._tic_cadence)
        return False

    def _cadence(self, bouton):
        """The button of the Air tab: 30 images per second, or the slow rate (10)."""
        rapide = bouton.get_active()
        self.periode = CADENCE_RAPIDE_MS if rapide else CADENCE_LENTE_MS
        bouton.set_label("30 img/s" if rapide else "lent (10 img/s)")

    def tic(self):
        t = time.monotonic()
        with self.air.lock:
            t0, d0, u0 = self._cpt
            if t - t0 >= 1.0:
                self.debit = {"DL": (self.air.compte["DL"] - d0) / (t - t0), "UL": (self.air.compte["UL"] - u0) / (t - t0)}
                self._cpt = (t, self.air.compte["DL"], self.air.compte["UL"])
            lot = list(self.air.file[self.sens])
            self.air.file[self.sens].clear()
            autre = "UL" if self.sens == "DL" else "DL"
            lot_autre = list(self.air.file[autre])
            self.air.file[autre].clear()
        if self.onglets.get_current_page() != 0:
            return True                 # the air is only demodulated and drawn while it is looked at
        if not hasattr(self, "iq_sens"):
            self.iq_sens = {"DL": None, "UL": None}     # last burst of each direction, for the I/Q plot
        if not self.gel and lot_autre:
            # the other direction only feeds the I/Q plot (MS above, BTS below): its last burst
            snr = self.s_snr.get_value() if self.c_bruit.get_active() else None
            for fn, tn, bits in reversed(lot_autre[-8:]):
                r = recevoir(bits, snr, self.rng)
                r["fn"], r["tn"] = fn, tn
                if "const" in r or self.iq_sens[autre] is None:
                    self.iq_sens[autre] = r
                    if "const" in r:
                        break
        if not self.gel:
            snr = self.s_snr.get_value() if self.c_bruit.get_active() else None
            # as many bursts per second at both speeds
            for fn, tn, bits in lot[-max(2, int(RAFALES_PAR_S * self.periode / 1000)):]:
                r = recevoir(bits, snr, self.rng)
                r["fn"], r["tn"] = fn, tn
                if "const" in r:
                    self.points.extend(r["const"])
                    self.mesures.append((r["snr"], r["evm"]))
                    self.yeux.append(r["os"].real / max(1e-9, np.max(np.abs(r["os"].real))))
                    self.yeux_n = getattr(self, "yeux_n", 0) + 1
                    self.dernier = r
                elif self.dernier is None:
                    self.dernier = r
            if self.dernier is not None:
                self.iq_sens[self.sens] = self.dernier
            for z in (self.z_const, self.z_oeil, self.z_iq, self.z_corr):
                z.queue_draw()
        self.z_grille.queue_draw()
        d = self.dernier
        snr_m = np.mean([m[0] for m in self.mesures]) if self.mesures else float("nan")
        evm_m = np.mean([m[1] for m in self.mesures]) if self.mesures else float("nan")
        self.l_info.set_text("%s  fn %-7s tn %s  %s%s   SNR %5.1f dB  EVM %5.1f %%   DL %4.0f/s  UL %4.0f/s   %2.0f img/s" % (
            self.sens, d["fn"] if d else "-", d["tn"] if d else "-", d["type"] if d else "-",
            (" TSC%d" % d["tsc"]) if d and d["tsc"] is not None else "", snr_m, evm_m,
            self.debit["DL"], self.debit["UL"], self.cadence_reelle))
        return True

    # ── plots ──────────────────────────────────────────────────────────────
    def dessin_const(self, cr, w, h):
        cadre(cr, w, h, "constellation (derotee, / canal estime) - %s" % self.sens)
        c = min(w, h - 24) / 2 - 12
        cx, cy = w / 2, 24 + (h - 24) / 2
        e = c / 1.6
        cr.set_source_rgb(*GRILLE)
        cr.move_to(cx - c, cy); cr.line_to(cx + c, cy)
        cr.move_to(cx, cy - c); cr.line_to(cx, cy + c)
        cr.stroke()
        for x in (-1, 1):
            cr.arc(cx + x * e, cy, 3, 0, 2 * math.pi)
            cr.stroke()
        n = len(self.points)
        W, H = int(w), int(h)
        if not n or W < 8 or H < 8:
            return
        # 3500 points: written into ONE image with numpy (a rectangle + a fill
        # per point from Python is 20 ms). 2x2 pixels each, the newest brightest,
        # written last (so it wins where points overlap).
        import cairo
        pts = np.fromiter(self.points, complex, n)
        x = np.rint(cx + pts.real * e).astype(np.intp)
        y = np.rint(cy - pts.imag * e).astype(np.intp)
        ok = (x >= 1) & (x < W) & (y >= 1) & (y < H)
        a = (0.15 + 0.85 * np.arange(n) / max(1, n))[:, None]
        coul = np.where((pts.real >= 0)[:, None], style.tr((0.48, 0.98, 0.31)), style.tr((1.0, 0.65, 0.34)))    # B, G, R
        px = np.empty((n, 4), np.uint8)
        px[:, :3] = coul * a * 255                                    # premultiplied
        px[:, 3:] = a * 255
        img = np.zeros((H, W, 4), np.uint8)
        x, y, px = x[ok], y[ok], px[ok]
        for dx in (-1, 0):
            for dy in (-1, 0):
                img[y + dy, x + dx] = px
        surf = cairo.ImageSurface.create_for_data(img, cairo.FORMAT_ARGB32, W, H, W * 4)
        cr.set_source_surface(surf, 0, 0)
        cr.paint()
        surf.finish()

    def dessin_oeil(self, cr, w, h):
        cadre(cr, w, h, "diagramme de l'oeil (I, 2 symboles)")
        x0, y0, ww, hh = 10, 26, w - 20, h - 36
        cr.set_source_rgb(*GRILLE)
        cr.move_to(x0, y0 + hh / 2); cr.line_to(x0 + ww, y0 + hh / 2)
        cr.move_to(x0 + ww / 2, y0); cr.line_to(x0 + ww / 2, y0 + hh)
        cr.stroke()
        # A PHOSPHOR LAYER. Redrawing the 30 bursts kept (146 traces of 17
        # points each) at every image costs 0.6 s: the traces are drawn ONCE,
        # into a layer that stays, and each new burst fades the older ones a
        # little - as on an oscilloscope. An image then costs one paint, plus
        # the bursts that arrived since the last one.
        import cairo
        W, H = int(w), int(h)
        if W < 8 or H < 8:
            return
        vus = getattr(self, "yeux_n", len(self.yeux))
        c = getattr(self, "_oeil", None)
        if c is None or c["taille"] != (W, H):
            c = self._oeil = {"taille": (W, H), "surf": cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H), "vus": vus}
            nouveaux = list(self.yeux)                    # new size: everything again, once
        else:
            k = min(vus - c["vus"], len(self.yeux), OEIL_PAR_IMAGE)
            nouveaux = list(self.yeux)[-k:] if k > 0 else []
            c["vus"] = vus
        if nouveaux:
            L = 2 * OS
            lc = cairo.Context(c["surf"])
            lc.set_line_width(1)
            xs = [x0 + ww * j / L for j in range(L + 1)]
            for v in nouveaux:
                lc.set_operator(cairo.OPERATOR_DEST_OUT)
                lc.set_source_rgba(*style.tr((0, 0, 0, OEIL_FONDU)))
                lc.paint()
                lc.set_operator(cairo.OPERATOR_OVER)
                lc.set_source_rgba(*style.tr((1.0, 0.69, 0.0, 0.18)))
                ys = (y0 + hh / 2 - np.asarray(v) * hh * 0.45).tolist()
                debuts = list(range(OS // 2, len(ys) - L, 2 * OS))       # one symbol out of two
                # 6 strokes per burst: the traces of one stroke do not add up
                # where they cross, those of different strokes do
                for g in range(6):
                    for k in debuts[g::6]:
                        lc.move_to(xs[0], ys[k])
                        for j in range(1, L + 1):
                            lc.line_to(xs[j], ys[k + j])
                    lc.stroke()
        cr.set_source_surface(c["surf"], 0, 0)
        cr.paint()

    def dessin_iq(self, cr, w, h):
        """The two directions at once, both from the MIDDLE line: the MS (uplink)
        above, drawn upwards, the BTS (downlink) below, drawn downwards (mirror).
        A sample in [-1, 1] becomes a height in [0, 1] of its half: -1 on the middle
        line, +1 at the edge. Training sequence shaded in each half.
        ONE burst per direction is shown: it is drawn into a layer, renewed at most
        IQ_HZ times a second (nobody reads 30 different bursts a second, and 4700
        line segments per image is what the plot costs)."""
        import cairo
        W, H = int(w), int(h)
        if W < 8 or H < 8:
            return
        t = time.monotonic()
        c = getattr(self, "_iq", None)
        if c is None or c["taille"] != (W, H) or t - c["t"] >= 1.0 / IQ_HZ:
            if c is None or c["taille"] != (W, H):
                c = self._iq = {"taille": (W, H), "surf": cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)}
            c["t"] = t
            self._dessin_iq(cairo.Context(c["surf"]), w, h)
        cr.set_source_surface(c["surf"], 0, 0)
        cr.paint()

    def _dessin_iq(self, cr, w, h):
        cadre(cr, w, h, "I/Q des rafales (8 ech./symbole) : MS en haut, BTS en bas, depuis le milieu")
        x0, y0, ww, hh = 10, 26, w - 20, h - 36
        mid = y0 + hh / 2
        demi = hh / 2 - 4
        cr.set_source_rgba(*style.tr((1, 1, 1, 0.35)))
        cr.set_line_width(1)
        cr.move_to(x0, mid)
        cr.line_to(x0 + ww, mid)
        cr.stroke()
        cr.set_font_size(11)
        for sens, haut, nom in (("UL", True, "MS (montant)"), ("DL", False, "BTS (descendant)")):
            d = getattr(self, "iq_sens", {}).get(sens)
            sgn = -1 if haut else 1
            ty = y0 + 14 if haut else y0 + hh - 4
            cr.set_source_rgb(*style.tr((0.85, 0.85, 0.85)))
            cr.move_to(x0 + 4, ty)
            cr.show_text(nom + ("" if not d else "   fn %d tn %d %s" % (d["fn"], d["tn"], d["type"])))
            if not d:
                continue
            if d["tl"]:
                cr.set_source_rgba(*style.tr((1.0, 0.69, 0.0, 0.12)))
                cr.rectangle(x0 + ww * d["t0"] / 148, mid if not haut else mid - demi, ww * d["tl"] / 148, demi)
                cr.fill()
            v = d["os"]
            m = max(1e-9, float(np.max(np.abs(np.concatenate((v.real, v.imag))))))
            n = len(v)
            pas = max(1, n // max(1, int(ww)))           # no more points than pixels
            xs = (x0 + ww * np.arange(0, n, pas) / n).tolist()
            for comp, col in ((v.real, style.tr((0.31, 0.98, 0.48))), (v.imag, style.tr((0.34, 0.65, 1.0)))):
                cr.set_source_rgb(*col)
                cr.set_line_width(1.2)
                ys = (mid + sgn * demi * 0.95 * (comp[::pas] / m + 1) / 2).tolist()
                cr.move_to(xs[0], ys[0])
                for X, Y in zip(xs[1:], ys[1:]):
                    cr.line_to(X, Y)
                cr.stroke()

    def dessin_corr(self, cr, w, h):
        cadre(cr, w, h, "correlation sequence d'apprentissage (TOA)")
        d = self.dernier
        if not d or "corr" not in d:
            return
        c = d["corr"]
        x0, y0, ww, hh = 14, 26, w - 28, h - 46
        m = max(c) or 1
        bw = ww / len(c)
        for i, v in enumerate(c):
            cr.set_source_rgb(*(AMBRE if v == m else (0.36, 0.32, 0.19)))
            cr.rectangle(x0 + i * bw + 2, y0 + hh * (1 - v / m), bw - 4, hh * v / m)
            cr.fill()
            cr.set_source_rgb(*TEXTE)
            cr.set_font_size(10)
            cr.move_to(x0 + i * bw + bw / 2 - 5, y0 + hh + 14)
            cr.show_text("%+d" % (i - 6))
        cr.set_source_rgb(*AMBRE)
        cr.set_font_size(12)
        cr.move_to(w - 110, 34)
        cr.show_text("TOA %+d symb." % (c.index(m) - 6))

    def dessin_grille(self, cr, w, h):
        cadre(cr, w, h, "TDMA %s : 8 timeslots x 51 trames   FB jaune  SB cyan  NB couleur du TSC  AB rouge" % self.sens)
        x0, y0 = 40, 26
        cw, ch = (w - x0 - 10) / 51, (h - y0 - 8) / 8
        now = time.monotonic()
        with self.air.lock:
            gr = dict(self.air.grille[self.sens])
        cr.set_font_size(10)
        par_couleur = {}                 # one fill per colour, not one per cell
        for tn in range(8):
            cr.set_source_rgb(*TEXTE)
            cr.move_to(8, y0 + tn * ch + ch * 0.7)
            cr.show_text("TS%d" % tn)
            for m in range(51):
                e = gr.get((tn, m))
                coul = couleur(e[0], e[1]) if e and now - e[2] < 2.0 else style.tr((0.05, 0.22, 0.26))
                par_couleur.setdefault(coul, []).append((x0 + m * cw + 1, y0 + tn * ch + 1))
        for coul, cases in par_couleur.items():
            cr.set_source_rgb(*coul)
            for X, Y in cases:
                cr.rectangle(X, Y, cw - 2, ch - 2)
            cr.fill()


def main():
    ap = argparse.ArgumentParser(description="constellation : le banc (demarrage, air I/Q, coeur, mobile L23, installation)")
    ap.add_argument("--demo", action="store_true", help="rafales aleatoires, sans la chaine")
    ap.add_argument("--onglet", help="page ouverte, par son identifiant (Air, Core, L23, Journaux, Kconfig, Tests, Trames, FFT, Puces, Mobile, Reseau, "
                    "Telephones, Trunk SIP, Notebooks, Wiki, Infos, Installation, Etat, Network Monitor) ou par le nom affiche")
    a = ap.parse_args()
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    GLib.set_prgname("osmo-ms-pont.py")
    f = Fenetre(a.demo)
    # [2026-12-04] the window can be driven from outside: tools/osmo-gtk-presentation.py shows
    # its pages one by one on the instance that runs (osmo_gtk_pilote.py, a socket per process)
    try:
        import osmo_gtk_pilote
        f.pilote = osmo_gtk_pilote.Pilote(f)
    except (ImportError, OSError) as e:
        print("osmo-gtk : pas de pilotage de l exterieur (%s)" % e, file=sys.stderr)
    if a.onglet:
        # the identifier of the page or the name it shows; "Firmware" is the page Mobile (merged)
        i = f.onglets.trouver(a.onglet.lower().replace("firmware", "mobile"))
        if i >= 0:
            f.onglets.set_current_page(i)
    Gtk.main()


if __name__ == "__main__":
    main()
