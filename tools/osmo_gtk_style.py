# osmo_gtk_style.py - the look of osmo-gtk (tools/osmo-ms-pont.py), in ONE place.
#
# The window had grown page by page: a light desktop theme around dark plots
# (teal), dark logs (blue-grey), a dark "Etat" (navy), photo banners on three
# pages only, state dots in three palettes. Here is the one palette and the one
# stylesheet every page takes its colours from.
#
#   installer()   to call once, before the first widget: the window is DARK (an
#                 instrument: its plots, logs and schematics are dark surfaces;
#                 the theme of the desktop keeps its accent colour).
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
    """The dark variant of the desktop theme and the stylesheet, once per process."""
    global _fait
    if _fait:
        return
    _fait = True
    reglages = Gtk.Settings.get_default()
    if reglages is not None:
        reglages.set_property("gtk-application-prefer-dark-theme", True)
    ecran = Gdk.Screen.get_default()
    if ecran is None:
        return
    css = Gtk.CssProvider()
    css.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(ecran, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def rgb(c):
    """"#rrggbb" -> (r, g, b) for cairo."""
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
