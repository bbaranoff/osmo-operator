# pont/demux.py - THE DEMULTIPLEXER at the input of the bridge: eight lanes, one per timeslot.
#
# What enters the bridge is a multiplex. The BTS sends ONE TRXD stream where the eight timeslots of
# the carrier follow each other; the uplink comes from several transmitters (the bench mobile, the
# instances of the air, pont/air.py) that all aim at the same carrier. The demultiplexer sorts
# both, burst by burst, onto the lane of their timeslot (TS0..TS7):
#
#   DOWNLINK  Trx.run_data -> descendant(tn, fn, paquet, bits) -> the outputs plugged on lane tn.
#             An output is a callable f(tn, fn, paquet, bits); brancher() plugs it on the lanes it
#             wants (all eight by default). The bridge plugs: "bsp" (the BSP of the bench mobile),
#             "copies" (PONT_DSP_COPIES), "graine" (the air), then on each lane the functions of
#             the bridge its channel needs (Downlink.raccorder: sch, signalisation, tch).
#   UPLINK    Trx.send_ul -> montant(tn, fn, source) -> True if the burst may leave to the BTS.
#             A lane carries ONE burst per frame: when two sources aim at the same (tn, fn), the
#             first one holds the frame and the other burst is dropped (and counted) instead of
#             reaching the BTS on top of it. PONT_DEMUX_ARBITRE=0: counted, not dropped.
#             source: 1 the bench mobile, N the instance N of the air, 0 an air that does not say.
#
# Each lane keeps its counts (resume(), one line of the STATS of the bridge).
import collections
import logging
import os
import threading

log = logging.getLogger("pont")

VOIES = 8
MEMOIRE = 256                     # frames of a lane whose holder is remembered
ARBITRE = os.environ.get("PONT_DEMUX_ARBITRE", "1") != "0"


def lire_voies(texte, defaut=0xFF):
    """"0 2-4" or "0,2,3,4" -> the mask of those lanes (bit tn); `defaut` for an empty text."""
    masque = 0
    for mot in (texte or "").replace(",", " ").split():
        a, _, b = mot.partition("-")
        try:
            a = int(a)
            b = int(b) if b else a
        except ValueError:
            continue
        for tn in range(max(a, 0), min(b, VOIES - 1) + 1):
            masque |= 1 << tn
    return masque if masque else defaut


class Voie:
    """One timeslot of the carrier."""
    __slots__ = ("tn", "canal", "sorties", "noms", "dl", "fn_dl", "ul", "fn_ul", "sources",
                 "collisions", "tenu", "file")

    def __init__(self, tn, canal=""):
        self.tn = tn
        self.canal = canal            # phys_chan_config of the BSC ("" : not configured)
        self.sorties = ()             # the outputs, a tuple replaced as a whole (read without a lock)
        self.noms = ()
        self.dl = self.ul = self.collisions = 0
        self.fn_dl = self.fn_ul = None
        self.sources = {}             # source -> uplink bursts let through
        self.tenu = {}                # fn -> the source that holds this frame
        self.file = collections.deque()


class Demultiplexeur:
    def __init__(self, timeslots=None):
        timeslots = timeslots or {}
        self.voies = [Voie(tn, timeslots.get(tn, "")) for tn in range(VOIES)]
        self.verrou = threading.Lock()
        self.arbitre = ARBITRE

    def nommer(self, timeslots):
        for v in self.voies:
            v.canal = timeslots.get(v.tn, "")

    # -- the outputs ------------------------------------------------------------------------
    def brancher(self, nom, sortie, voies=0xFF):
        """Plugs `sortie` (f(tn, fn, paquet, bits)) on the lanes of the mask `voies`, in place of
        the output of the same name if there is one (it keeps its rank); off the other lanes."""
        with self.verrou:
            for v in self.voies:
                paires = list(zip(v.noms, v.sorties))
                rang = next((k for k, (n, _) in enumerate(paires) if n == nom), None)
                if rang is not None:
                    del paires[rang]
                if (voies >> v.tn) & 1:
                    paires.insert(len(paires) if rang is None else rang, (nom, sortie))
                v.noms = tuple(n for n, _ in paires)
                v.sorties = tuple(f for _, f in paires)

    def debrancher(self, nom):
        self.brancher(nom, None, 0)

    # -- downlink ---------------------------------------------------------------------------
    def descendant(self, tn, fn, paquet, bits):
        """A burst of the BTS, to every output of its lane, in the order they were plugged."""
        v = self.voies[tn & 7]
        v.dl += 1
        v.fn_dl = fn
        for sortie in v.sorties:
            sortie(tn, fn, paquet, bits)

    # -- uplink -----------------------------------------------------------------------------
    def montant(self, tn, fn, source):
        """True if `source` may put a burst in frame fn of lane tn."""
        v = self.voies[tn & 7]
        with self.verrou:
            tenant = v.tenu.get(fn)
            if tenant is None:
                v.tenu[fn] = source
                v.file.append(fn)
                if len(v.file) > MEMOIRE:
                    v.tenu.pop(v.file.popleft(), None)
            elif tenant != source:
                v.collisions += 1
                n = v.collisions
                if n <= 5 or n % 1000 == 0:
                    log.info("demux : TS%d fn=%u : collision montante, %s arrive sur la trame tenue par %s (%d sur cette voie)%s",
                             v.tn, fn, self.nom_source(source), self.nom_source(tenant), n,
                             "" if self.arbitre else ", laissee passer (PONT_DEMUX_ARBITRE=0)")
                if self.arbitre:
                    return False
            v.ul += 1
            v.fn_ul = fn
            v.sources[source] = v.sources.get(source, 0) + 1
        return True

    @staticmethod
    def nom_source(source):
        return "mobile du banc" if source == 1 else "air" if source == 0 else "instance %d" % source

    # -- the counts -------------------------------------------------------------------------
    def plan(self):
        """One line per lane, for the log at start."""
        return ["TS%d %-12s -> %s" % (v.tn, v.canal or "-", " ".join(v.noms) or "aucune sortie") for v in self.voies]

    def resume(self):
        mots = []
        for v in self.voies:
            if not (v.dl or v.ul or v.collisions):
                continue
            mot = "TS%d DL %d UL %d" % (v.tn, v.dl, v.ul)
            if v.sources:
                mot += " (%s)" % " ".join("%d:%d" % kv for kv in sorted(v.sources.items()))
            if v.collisions:
                mot += " collisions %d" % v.collisions
            mots.append(mot)
        return " | ".join(mots) or "rien"
