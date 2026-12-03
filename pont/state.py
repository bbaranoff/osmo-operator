import logging
import os
import struct
import threading
import time

from . import gsm

log = logging.getLogger("pont")

DCCH_CFG = "/dev/shm/calypso_dcch_cfg"
TCH_CFG = "/dev/shm/calypso_tch_cfg"
DCCH_TTL = 0.1
DCCH_RELEASED = 0xFF


def ecrire_dcch(kind, ss, chan_nr, chemin=None):
    """calypso_dcch_cfg written by the bridge, in the QEMU tap format (calypso_dcch_tap.c):
    seq(4) kind(1) ss(1) tn(1) chan_nr(1), 16 bytes. The TI firmware (Magnetite) has no tap:
    without this announcement, montant.c never arms an SDCCH outside TS0 (SDCCH/8 on TS1).
    seq restarts above the one in the file."""
    chemin = chemin or DCCH_CFG      # an annex instance: /dev/shm/calypsoN/calypso_dcch_cfg
    seq = 0
    try:
        with open(chemin, "rb") as f:
            b = f.read(4)
            if len(b) == 4:
                seq = struct.unpack("<I", b)[0]
    except OSError:
        pass
    b = struct.pack("<IBBBB", (seq + 1) & 0xFFFFFFFF, kind & 0xFF, ss & 7, chan_nr & 7, chan_nr & 0xFF) + bytes(8)
    # IN PLACE, no os.replace: montant.c and pont/state.py keep the file open (pread on their fd),
    # a new inode would never be read again.
    fd = os.open(chemin, os.O_WRONLY | os.O_CREAT, 0o666)
    try:
        os.pwrite(fd, b, 0)
    finally:
        os.close(fd)


class Dedicated:
    def __init__(self):
        self._fd = None
        self._next = 0.0
        self._value = None
        self._seq = 0

    def read(self):
        now = time.monotonic()
        if now < self._next:
            return self._value
        self._next = now + DCCH_TTL
        try:
            if self._fd is None:
                self._fd = os.open(DCCH_CFG, os.O_RDONLY)
            b = os.pread(self._fd, 16, 0)
        except OSError:
            if self._fd is not None:
                os.close(self._fd)
                self._fd = None
            return self._value
        if len(b) < 8:
            return self._value
        seq = struct.unpack_from("<I", b, 0)[0]
        if not seq or seq == self._seq:
            return self._value
        self._seq = seq
        self._value = None if b[4] == DCCH_RELEASED else (b[4] & 1, b[5] & 7, b[6] & 7)
        return self._value

    def refresh(self):
        """Force the next read: the file may just have changed."""
        self._next = 0.0

    def plan(self):
        v = self.read()
        if v is None:
            return None
        kind, ss, tn = v
        return (gsm.PLAN_SDCCH8 if kind else gsm.PLAN_SDCCH4), ss, tn


class Tch:
    def __init__(self, stats):
        self.stats = stats
        self.lock = threading.Lock()
        self.tn = None
        self.tsc = 0
        # TCH/H: half=True and the subchannel ss; mode = Channel Mode of the
        # ASSIGNMENT COMMAND (gsm.CHAN_MODE_SIGN = signalling only), None if absent.
        self.half = False
        self.ss = 0
        self.mode = None
        self.open = False
        self.seq = 0
        self.on_close = []
        self.release_seen = None
        # time of the proof (prove): dsp/uplink.py only withdraws the TCH announcement on an
        # uplink SDCCH block after a grace delay, see TCH_ABANDON_GRACE.
        self.open_since = None

    def open_age(self):
        """Seconds since the mobile proved the TCH, None if it is not open."""
        with self.lock:
            return None if self.open_since is None else time.monotonic() - self.open_since

    def arm(self, tn, tsc, arfcn, half=False, ss=0, mode=None):
        with self.lock:
            self.seq += 1
            self.tn = tn
            self.tsc = tsc
            self.half, self.ss, self.mode = bool(half), ss & 1, mode
            self.open = False
            self._write_cfg(tn, tsc, arfcn, self.seq)
        log.info("ASSIGNMENT COMMAND : %s TN=%d TSC=%d ARFCN=%d arme, en attente du mobile",
                 self.nom(), tn, tsc, arfcn)

    def nom(self):
        return ("TCH/H(%d)" % self.ss) if self.half else "TCH/F"

    def suivre_firmware(self, kind_half, ss):
        """The firmware's own view (DSP tap, kind 3 = TCH/H) wins over the decoded
        ASSIGNMENT COMMAND: it is the channel it really transmits on."""
        with self.lock:
            if self.tn is None or (self.half, self.ss) == (bool(kind_half), ss & 1):
                return
            self.half, self.ss = bool(kind_half), ss & 1
        log.info("TCH : le firmware est en %s, le pont suit", self.nom())

    def prove(self, source):
        with self.lock:
            if self.tn is None or self.open:
                return
            self.open = True
            self.open_since = time.monotonic()
            tn = self.tn
        log.info("le mobile est sur le TCH TN=%d (%s) : montant TCH ouvert", tn, source)

    def release_requested(self, reason):
        with self.lock:
            if self.release_seen is not None:
                return
            self.release_seen = time.monotonic()
            tn = self.tn
        if tn is None:
            log.info("%s : en attente de la liberation du canal par le mobile", reason)
        else:
            log.info("%s : TCH TN=%d maintenu jusqu'a la liberation par le mobile", reason, tn)

    def release_overdue(self, delay):
        with self.lock:
            return self.release_seen is not None and time.monotonic() - self.release_seen > delay

    def close(self, reason):
        with self.lock:
            self.release_seen = None
            if self.tn is None:
                return
            tn = self.tn
            self.tn = None
            self.open = False
            self.open_since = None
            self._write_cfg(0, 0, 0, 0)
        log.info("TCH TN=%d ferme (%s)", tn, reason)
        for cb in self.on_close:
            cb()

    def active_tn(self):
        return self.tn

    def is_open(self):
        return self.open and self.tn is not None

    @staticmethod
    def _write_cfg(tn, tsc, arfcn, seq):
        buf = bytearray(16)
        buf[4] = tn & 0xff
        buf[5] = tsc & 0xff
        buf[6:8] = int(arfcn).to_bytes(2, "little")
        buf[0:4] = int(seq).to_bytes(4, "little")
        fd = os.open(TCH_CFG, os.O_CREAT | os.O_WRONLY, 0o644)
        try:
            os.pwrite(fd, bytes(buf), 0)
        finally:
            os.close(fd)
