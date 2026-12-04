# osmo_gtk_style.py - the look of osmo-gtk (tools/osmo-ms-pont.py), in ONE place.
#
# The window had grown page by page: a light desktop theme around dark plots
# (teal), dark logs (blue-grey), a dark "Etat" (navy), photo banners on three
# pages only, state dots in three palettes. Here is the one palette and the one
# stylesheet every page takes its colours from.
#
#   installer()   to call once, before the first widget: the window is DARK (an
#                 instrument: its plots, logs and schematics are dark surfaces;
#                 the theme of the desktop keeps its accent colour) - or LIGHT.
#   CLAIR, theme_ecrire()
#                 [2026-12-04] the light mode: chosen in the settings of osmo-gtk (or
#                 OSMO_GTK_THEME=clair|sombre), kept in ~/.config/osmo-gtk/theme, read at start.
#   t(), tm(), tr()
#                 the colour translation of the light mode, ONE rule for every colour of every
#                 page: t("#rrggbb"), tm(any text or CSS: each colour in it), tr((r, g, b)).
#                 Identity in the dark mode.
#   VERT, ROUGE, JAUNE, GRIS, ENCRE, ENCRE_DOUCE, FOND_INSTRUMENT
#                 the colours of the Pango markups ("#rrggbb")
#   rgb()         the same for cairo: rgb(VERT) -> (r, g, b) in 0..1
#   PROTOS, famille(), couleur_couche()
#                 the colours of the frames, per protocol family (page Trames)
#   pastille()    the markup of a state: a coloured dot and its text
#   barre_outils() the row of controls on top of a page, always the same
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
import colorsys  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402

# ── the mode: dark (the instrument) or light ────────────────────────────────────
THEME_FICHIER = os.path.join(os.path.expanduser("~"), ".config", "osmo-gtk", "theme")


def _theme_lu():
    v = os.environ.get("OSMO_GTK_THEME", "").strip().lower()
    if not v:
        try:
            with open(THEME_FICHIER) as f:
                v = f.read().strip().lower()
        except OSError:
            v = ""
    return "clair" if v in ("clair", "light") else "sombre"


THEME = _theme_lu()
CLAIR = THEME == "clair"


def theme_ecrire(theme):
    """Keeps the mode for the next start of osmo-gtk (the colours are taken once, at start)."""
    os.makedirs(os.path.dirname(THEME_FICHIER), exist_ok=True)
    with open(THEME_FICHIER, "w") as f:
        f.write(theme + "\n")


# the light equivalents of the dark palette, chosen; any other colour follows the rule of t()
_CLAIRS = {
    "#16181d": "#ffffff", "#101216": "#eef0f3", "#1a1d23": "#f1f3f6", "#20242c": "#f6f8fa",
    "#262a33": "#d0d7de", "#2b303b": "#e8ebf0", "#343a46": "#8c959f", "#d7dce5": "#0d1117",
    "#e6e9ef": "#24292f", "#e8eef6": "#24292f", "#cdd6f4": "#24292f", "#bac2de": "#3d444d",
    "#8b94a5": "#3d444d", "#9aa7b8": "#3d444d", "#888888": "#424a53", "#586070": "#6e7781",
    "#ffb000": "#953800", "#50fa7b": "#116329", "#3fe08a": "#116329", "#ff5555": "#a40e26",
    "#f1fa8c": "#6c4f00", "#ffffff": "#0d1117",
}


_SORTIES = set(_CLAIRS.values())     # every colour t() gave: translating it again changes nothing


def t(c):
    """A colour of the dark palette in the light mode (identity in the dark mode). Light colours
    are inks on the dark surface: they are darkened (lightness 0.28, hue and saturation kept) to read
    on white; dark colours are surfaces and lines: their lightness is mirrored."""
    if not CLAIR or not isinstance(c, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", c):
        return c
    k = c.lower()
    if k in _SORTIES:               # already a colour of the light mode (rgb(ENCRE)...): kept
        return c
    if k in _CLAIRS:
        return _CLAIRS[k]
    r_, g, b = (int(k[i:i + 2], 16) / 255.0 for i in (1, 3, 5))
    h, l, s_ = colorsys.rgb_to_hls(r_, g, b)
    l = 0.28 if l >= 0.5 else max(1.0 - l, 0.86)
    r_, g, b = colorsys.hls_to_rgb(h, l, s_)
    sortie = "#%02x%02x%02x" % (round(r_ * 255), round(g * 255), round(b * 255))
    _SORTIES.add(sortie)
    return sortie


_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
_HEXB = re.compile(rb"#[0-9a-fA-F]{6}\b")


def tm(x):
    """Every colour of a text (Pango markup, CSS, str or bytes) through t()."""
    if not CLAIR:
        return x
    if isinstance(x, bytes):
        return _HEXB.sub(lambda m: t(m.group(0).decode()).encode(), x)
    return _HEX.sub(lambda m: t(m.group(0)), x)


def tr(c):
    """The same for a cairo colour (r, g, b[, a]) in 0..1."""
    if not CLAIR:
        return c
    r_, g, b = (int(x) / 255.0 for x in bytes.fromhex(t("#%02x%02x%02x" % tuple(round(v * 255) for v in c[:3]))[1:]))
    return (r_, g, b) + tuple(c[3:])


# ── the palette ──────────────────────────────────────────────────────────────
FOND_INSTRUMENT = "#16181d"     # plots, logs, consoles, schematics: one dark surface
FOND_CASE = "#262a33"           # a cell at rest on that surface (timeslot strip)
TRAIT = "#343a46"               # the lines and frames drawn on it
ENCRE = "#d7dce5"               # text on the instrument surface
ENCRE_DOUCE = "#8b94a5"         # secondary text
ENCRE_ETEINTE = "#586070"       # what is absent
AMBRE = "#ffb000"               # the titles of the plots, what is lit
VERT = "#50FA7B"                # it runs
ROUGE = "#FF5555"               # it is stopped, it failed
JAUNE = "#F1FA8C"               # it is pending
GRIS = ENCRE_DOUCE
if CLAIR:
    FOND_INSTRUMENT, FOND_CASE, TRAIT, ENCRE, ENCRE_DOUCE, ENCRE_ETEINTE, AMBRE, VERT, ROUGE, JAUNE = (
        t(c) for c in (FOND_INSTRUMENT, FOND_CASE, TRAIT, ENCRE, ENCRE_DOUCE, ENCRE_ETEINTE, AMBRE, VERT, ROUGE, JAUNE))
    GRIS = ENCRE_DOUCE

# ── the frames (page Trames): one colour per protocol family, on the instrument surface ──
# The same family has the same colour in the table and in the tshark decode tree.
PROTOS = (
    # family, colour, what it is (the legend under the table)
    ("SI",    "#6f8fb8", "System Information (balise)"),
    ("PAG",   "#8b94a5", "Paging"),
    ("RR",    "#89b4fa", "RR / LAPDm"),
    ("MM",    "#cba6f7", "MM"),
    ("CC",    "#a6e3a1", "CC (appel)"),
    ("SMS",   "#f9e2af", "SMS"),
    ("GPRS",  "#94e2d5", "GPRS (GMM, SM, LLC, BSSGP, NS)"),
    ("LTE",   "#74c7ec", "4G (MAC, RRC, NAS)"),
    ("SCTP",  "#7f849c", "SCTP"),
    ("SS7",   "#fab387", "SS7 (M3UA, SCCP, ISUP)"),
    ("BSSAP", "#f5c2e7", "BSSAP / DTAP (interface A)"),
    ("MAP",   "#f38ba8", "MAP / TCAP / GSUP"),
    ("VOIX",  "#b8e07a", "MGCP / SIP / RTP"),
    ("GSM",   ENCRE,     "autre"),
)
PROTOS = tuple((f, t(c), d) for f, c, d in PROTOS)
PROTO_COULEUR = {f: c for f, c, _ in PROTOS}


def famille(proto, info=""):
    """The family (a key of PROTO_COULEUR) of a frame: `proto` is the name the console gives
    (tshark's protocol column, or DTAP / LAPDm / GSMTAP / GSM_SMS / NAS-EPS...), `info` its
    Info column. GSMTAP and LAPDm say nothing by themselves: the message does."""
    p, i = proto.upper(), info.upper()
    if "LTE" in p or "NAS-EPS" in p or "S1AP" in p or "GTP" in p or "DIAMETER" in p:
        return "LTE"
    if "SMS" in p or "RP-DATA" in i or "CP-DATA" in i or "(SMS)" in i:
        return "SMS"
    if any(x in p for x in ("MAP", "TCAP", "GSUP", "CAMEL")):
        return "MAP"
    if any(x in p for x in ("BSSGP", "GMM", "LLC", "SNDCP", "RLC", "GPRS")) or p in ("NS", "SM") \
            or "(GMM)" in i or "(SM)" in i or "GPRS" in i:
        return "GPRS"
    if any(x in p for x in ("BSSAP", "BSSMAP", "RANAP", "RSL", "OML", "IPA")):
        return "BSSAP"
    if any(x in p for x in ("M3UA", "M2UA", "M2PA", "SUA", "SCCP", "MTP", "ISUP")):
        return "SS7"
    if "SCTP" in p:
        return "SCTP"
    if any(x in p for x in ("MGCP", "SIP", "SDP", "RTP", "RTCP")):
        return "VOIX"
    if "SYSTEM INFORMATION" in i:
        return "SI"
    if "PAGING" in i:
        return "PAG"
    if "(CC)" in i or p == "CC":
        return "CC"
    if "(MM)" in i or p == "MM":
        return "MM"
    if "(RR)" in i or "LAPDM" in p or p in ("RR", "DTAP"):
        return "RR"
    return "GSM"


# a layer of the tshark decode tree ("gsm_a.dtap", "m3ua", "sctp"...) -> its family
_COUCHES = (("frame", "SCTP"), ("eth", "SCTP"), ("sll", "SCTP"), ("ip", "SCTP"), ("udp", "SCTP"), ("tcp", "SCTP"),
            ("sctp", "SCTP"), ("m3ua", "SS7"), ("m2ua", "SS7"), ("sccp", "SS7"), ("mtp", "SS7"), ("isup", "SS7"),
            ("bssap", "BSSAP"), ("bssmap", "BSSAP"), ("gsm_a.bssmap", "BSSAP"), ("ranap", "BSSAP"),
            ("gsm_abis", "BSSAP"), ("ipa", "BSSAP"), ("gsm_map", "MAP"), ("tcap", "MAP"), ("gsup", "MAP"),
            ("gsm_sms", "SMS"), ("gsm_a.rp", "SMS"), ("bssgp", "GPRS"), ("gprs", "GPRS"), ("llc", "GPRS"),
            ("gsm_a.gm", "GPRS"), ("sndcp", "GPRS"), ("gsm_rlcmac", "GPRS"), ("mgcp", "VOIX"), ("sip", "VOIX"),
            ("sdp", "VOIX"), ("rtp", "VOIX"), ("mac-lte", "LTE"), ("lte", "LTE"), ("nas-eps", "LTE"),
            ("s1ap", "LTE"), ("gtp", "LTE"), ("gsm_a.ccch", "RR"), ("gsm_a.dtap", "RR"), ("gsm_a.sacch", "RR"),
            ("lapdm", "RR"), ("gsmtap", "RR"), ("gsm_a", "RR"))


def couleur_couche(nom):
    """The colour of a layer of the decode tree, by the longest prefix known."""
    n = str(nom).lower().split()[0] if str(nom).strip() else ""
    for prefixe, fam in sorted(_COUCHES, key=lambda x: -len(x[0])):
        if n.startswith(prefixe):
            return PROTO_COULEUR[fam]
    return ENCRE


CSS = ("""
/* the top bar: the bench (start, stop, settings), its chain, the root state */
.osmo-barre { padding: 6px 10px; border-bottom: 1px solid @borders; }
.osmo-barre button { min-height: 28px; }
.osmo-derniere { opacity: 0.6; font-size: 92%%; }
.osmo-pastilles { padding: 0 4px; }
.osmo-pastille { border-radius: 99px; padding: 2px 10px; background-color: alpha(@theme_fg_color, 0.07); font-size: 92%%; }
.osmo-reglages-titre { font-weight: bold; opacity: 0.6; font-size: 88%%; }

/* the column of pages */
.osmo-nav { background-color: shade(@theme_bg_color, 0.93); border-right: 1px solid @borders; }
.osmo-nav list { background-color: transparent; }
.osmo-nav row { padding: 4px 10px 4px 12px; border-radius: 6px; margin: 1px 6px; }
.osmo-nav row:selected { background-color: @theme_selected_bg_color; color: @theme_selected_fg_color; }
.osmo-nav-groupe { font-size: 78%%; font-weight: bold; opacity: 0.5; padding: 10px 18px 2px 18px; }

/* a page: its title line, then its content */
.osmo-page-tete { padding: 9px 14px 8px 14px; border-bottom: 1px solid @borders; }
.osmo-page-titre { font-size: 135%%; font-weight: bold; }
.osmo-page-resume { opacity: 0.6; }
.osmo-section > title { font-weight: bold; padding: 4px 2px; }
.osmo-section { border-top: 1px solid alpha(@theme_fg_color, 0.12); padding-top: 2px; }

/* the instrument surfaces: logs, consoles, command outputs */
textview.osmo-journal, textview.osmo-journal text { background-color: %(fond)s; color: %(encre)s; }
.osmo-instrument { background-color: %(fond)s; color: %(encre)s; }
.osmo-instrument viewport { background-color: %(fond)s; }

/* the banner of a presentation (osmo_gtk_pilote.py) */
.osmo-bandeau { background-color: %(fond)s; border-bottom: 2px solid %(ambre)s; }

/* the strip under the pages: the 8 timeslots of the cell */
.osmo-pied { padding: 3px 10px; border-top: 1px solid @borders; background-color: %(fond)s; }
""" % {"fond": FOND_INSTRUMENT, "encre": ENCRE, "ambre": AMBRE}).encode()

_fait = False


def installer():
    """The dark (or light: CLAIR) variant of the desktop theme and the stylesheet, once per process."""
    global _fait
    if _fait:
        return
    _fait = True
    reglages = Gtk.Settings.get_default()
    if reglages is not None:
        reglages.set_property("gtk-application-prefer-dark-theme", not CLAIR)
    ecran = Gdk.Screen.get_default()
    if ecran is None:
        return
    css = Gtk.CssProvider()
    css.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(ecran, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def rgb(c):
    """"#rrggbb" -> (r, g, b) for cairo (through t(): the light mode)."""
    c = t(c)
    return tuple(int(c[i:i + 2], 16) / 255.0 for i in (1, 3, 5))


def pastille(couleur, texte):
    """The markup of a state: a dot of `couleur`, then `texte` (escaped here)."""
    return '<span foreground="%s">●</span> %s' % (couleur, GLib.markup_escape_text(texte))


def barre_outils(*widgets, espace=6):
    """The row of controls on top of a page: same spacing everywhere."""
    b = Gtk.Box(spacing=espace)
    for w in widgets:
        b.pack_start(w, False, False, 0)
    return b


# ── THE WHEEL: one rule for every view that follows a growing text or table ───────────────
# [2026-12-04] While its scrollbar is at the bottom, a view FOLLOWS what arrives. A move of the
# user (wheel, keys, scrollbar) decides alone: up = the view stays where it is read, back to the
# very bottom = it follows again. Following is an intention kept on the view, never re-guessed
# from the position when new text lands: GTK sizes new lines in several passes, and a view seen
# a few pixels above the bottom used to be taken for a user scroll (or, the other way round, a
# refresh pinned the bottom and cancelled every wheel notch).
class Molette:
    """suivi = Molette(scrolled_window): .suivre (the intention), .bas() (to the end, when following),
    .rattacher(fn) called when the user comes back down (to show what was held)."""

    def __init__(self, sw, sur_change=None):
        self.sw = sw
        self.adj = sw.get_vadjustment()
        self.suivre = True
        self.geste = False
        self.sur_change = sur_change
        enfant = sw.get_child()
        for w in [x for x in (sw, enfant) if x is not None]:
            w.connect("scroll-event", self._geste)
            w.connect("key-press-event", self._geste)
        sb = sw.get_vscrollbar()
        sb.connect("button-press-event", self._geste)
        sb.connect("button-release-event", self._geste)
        self.adj.connect("value-changed", lambda *_: self.geste and self._decider())
        # the height grew (new lines, or the same ones sized later): stay at the bottom
        self.adj.connect("changed", lambda *_: self.suivre and self._pose())

    def en_bas(self):
        a = self.adj
        return a.get_upper() - a.get_page_size() - a.get_value() < 2

    def _geste(self, *_):
        self.geste = True
        GLib.idle_add(self._fin_geste, priority=GLib.PRIORITY_LOW)
        return False

    def _fin_geste(self):
        self._decider()
        self.geste = False
        return False

    def _decider(self):
        avant, self.suivre = self.suivre, self.en_bas()
        if self.suivre != avant and self.sur_change:
            self.sur_change(self.suivre)

    def _pose(self):
        self.adj.set_value(self.adj.get_upper() - self.adj.get_page_size())

    def bas(self):
        """To the end now and once GTK is idle (line heights known), only while following."""
        if self.suivre:
            self._pose()
            GLib.idle_add(lambda: (self.suivre and self._pose(), False)[1], priority=GLib.PRIORITY_LOW)

    def suivre_a(self, oui):
        """An explicit choice (a « Suivre » button): follow from the end, or stay."""
        self.suivre = bool(oui)
        if self.suivre:
            self.bas()


def molette(vue):
    """The Molette of a TextView/TreeView in its ScrolledWindow, made once."""
    m = getattr(vue, "_osmo_molette", None)
    if m is None:
        m = vue._osmo_molette = Molette(vue.get_parent())
    return m
