# osmo_gtk_nav.py - the navigation of osmo-gtk (tools/osmo-ms-pont.py).
#
# The window had 18 tabs in one flat row: one had to read them all to find a
# page. Here the pages sit in a LEFT COLUMN, sorted in a few groups that fold
# (banc, reseau, telephones, observer, construire, documentation), with a search
# field on top; the page itself gets a title line that says what it is for.
#
#   NavOnglets      the column + the pages. It answers the few Gtk.Notebook calls
#                   the window makes (append_page, get_nth_page, get_current_page,
#                   set_current_page, get_tab_label_text, get_n_pages, the signal
#                   "switch-page"), so the rest of the window does not change.
#   section()       a block of a page under a title that folds (Gtk.Expander):
#                   the "encarts" of a page, instead of frames one cannot close.
#
# The state of the folds (groups and sections) is kept between two runs in
# ~/.config/osmo-gtk/nav.json.
import json
import os

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, GObject, Gtk, Pango  # noqa: E402

# group -> pages, in the order of the column. A page that is in no group goes
# to "Autres" (a tab added to the window and forgotten here still shows).
GROUPES = (
    ("Banc", ("Air", "Etat", "Infos")),
    ("Reseau", ("Core", "Reseau", "Trunk SIP")),
    ("Telephones", ("L23", "Mobile", "Firmware", "Telephones", "Network Monitor")),
    ("Observer", ("Trames", "FFT", "Puces", "Journaux")),
    ("Construire", ("Kconfig", "Installation", "Tests")),
    ("Documentation", ("Notebooks", "Wiki")),
)
# what the page is for, under its title and in the tooltip of its line
RESUMES = {
    "Air": "l air du banc : constellation, oeil, I/Q, grille TDMA",
    "Etat": "la machine et les services, d un coup d oeil",
    "Infos": "machine, chaine, services, ports, plan radio, versions",
    "Core": "les demons du coeur de reseau : etat, console VTY, journal",
    "Reseau": "le tunnel WAN (WireGuard) et la voix par LoRa entre les noeuds",
    "Trunk SIP": "le trunk SIP vers l exterieur",
    "L23": "la couche 2/3 du mobile emule : demarrer, VTY, journal",
    "Mobile": "un telephone de plus sur le reseau",
    "Firmware": "un firmware seul sur un Calypso de plus, et FreeCalypso Magnetite",
    "Telephones": "Network Monitor : invitation, QR code, comptes, ligne Bluetooth",
    "Network Monitor": "l application telephone du banc (sa propre fenetre)",
    "Trames": "les trames du reseau en direct (GSMTAP, SCTP), leur decodage, l etat des cellules",
    "Journaux": "les journaux de la chaine, des demons et de la fenetre",
    "Puces": "le schema du telephone : chaque puce, ses registres et leurs adresses, les electrons en direct",
    "FFT": "les spectres et waterfalls de l IQ du banc : air reconstruit (MS, BTS), entree du DSP, ecart",
    "Kconfig": "la configuration du demarrage et du noyau",
    "Installation": "les etapes de install.sh et leur etat sur cette machine",
    "Tests": "rejeu DSP, ROM, TOA, banc-max, pytest, TTCN-3",
    "Notebooks": "les carnets du wiki, executables cellule par cellule",
    "Wiki": "README, wiki, documentation de c54x_exe",
}
ETAT = os.path.join(GLib.get_user_config_dir(), "osmo-gtk", "nav.json")

CSS = b"""
.osmo-nav { background-color: @theme_bg_color; border-right: 1px solid alpha(@theme_fg_color, 0.15); }
.osmo-nav list { background-color: transparent; }
.osmo-nav row { padding: 3px 8px 3px 18px; border-radius: 6px; margin: 1px 4px; }
.osmo-nav row:selected { background-color: @theme_selected_bg_color; color: @theme_selected_fg_color; }
.osmo-nav expander title { font-weight: bold; padding: 4px 4px; opacity: 0.75; }
.osmo-page-titre { font-size: 130%; font-weight: bold; }
.osmo-page-resume { opacity: 0.65; }
.osmo-section > title { font-weight: bold; padding: 4px 2px; }
.osmo-section { border-top: 1px solid alpha(@theme_fg_color, 0.12); padding-top: 2px; }
"""


def _lire_etat():
    try:
        with open(ETAT) as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


_etat = _lire_etat()


def _garder(cle, valeur):
    if _etat.get(cle) == valeur:
        return
    _etat[cle] = valeur
    try:
        os.makedirs(os.path.dirname(ETAT), exist_ok=True)
        with open(ETAT + ".part", "w") as fh:
            json.dump(_etat, fh, indent=1, sort_keys=True)
        os.replace(ETAT + ".part", ETAT)
    except OSError:
        pass


def section(titre, contenu, ouvert=True, cle=None, resume=None):
    """`contenu` under a title that folds. `cle` names it in nav.json (default: the
    title), so that it comes back as the user left it; `resume` is a tooltip."""
    cle = "section:" + (cle or titre)
    e = Gtk.Expander(label=titre)
    e.get_style_context().add_class("osmo-section")
    e.set_expanded(bool(_etat.get(cle, ouvert)))
    if resume:
        e.set_tooltip_text(resume)
    contenu.set_margin_start(10)
    contenu.set_margin_top(4)
    contenu.set_margin_bottom(6)
    e.add(contenu)
    e.connect("notify::expanded", lambda w, _p: _garder(cle, w.get_expanded()))
    return e


class SectionRepliable(Gtk.Expander):
    """A Gtk.Frame that folds: same call (label, then .add(child)), for the framed blocks
    of the pages. Its state is kept in nav.json under its title."""

    def __init__(self, titre, ouvert=True, cle=None):
        titre = titre.strip()
        super().__init__(label=titre)
        cle = "section:" + (cle or titre)
        self.get_style_context().add_class("osmo-section")
        self.set_expanded(bool(_etat.get(cle, ouvert)))
        self.connect("notify::expanded", lambda w, _p: _garder(cle, w.get_expanded()))

    def add(self, enfant):
        enfant.set_margin_start(10)
        enfant.set_margin_bottom(6)
        Gtk.Expander.add(self, enfant)


class NavOnglets(Gtk.Box):
    """The column of pages and the pages, with the Gtk.Notebook calls of the window."""
    __gsignals__ = {"switch-page": (GObject.SignalFlags.RUN_LAST, None, (Gtk.Widget, int))}

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self._pages = []            # [page, title, row] in append order (= Notebook index)
        self._courant = -1
        self._listes = {}           # group -> (expander, listbox)
        self._muet = False

        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        col.get_style_context().add_class("osmo-nav")
        col.set_size_request(178, -1)
        self.cherche = Gtk.SearchEntry()
        self.cherche.set_placeholder_text("Chercher une page")
        self.cherche.set_margin_start(6)
        self.cherche.set_margin_end(6)
        self.cherche.set_margin_top(6)
        self.cherche.set_margin_bottom(4)
        self.cherche.connect("search-changed", self._filtrer)
        self.cherche.connect("activate", self._premier)
        col.pack_start(self.cherche, False, False, 0)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._groupes = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        sw.add(self._groupes)
        col.pack_start(sw, True, True, 0)
        for g, _p in GROUPES + (("Autres", ()),):
            self._groupe(g)
        self.pack_start(col, False, False, 0)

        droite = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        tete = Gtk.Box(spacing=10)
        tete.set_margin_start(10)
        tete.set_margin_top(4)
        tete.set_margin_bottom(4)
        self.l_titre = Gtk.Label(xalign=0)
        self.l_titre.get_style_context().add_class("osmo-page-titre")
        self.l_resume = Gtk.Label(xalign=0)
        self.l_resume.set_ellipsize(Pango.EllipsizeMode.END)
        self.l_resume.get_style_context().add_class("osmo-page-resume")
        tete.pack_start(self.l_titre, False, False, 0)
        tete.pack_start(self.l_resume, True, True, 0)
        droite.pack_start(tete, False, False, 0)
        self.pile = Gtk.Stack()
        self.pile.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.pile.set_transition_duration(90)
        droite.pack_start(self.pile, True, True, 0)
        self.pack_start(droite, True, True, 0)

    # ── the column ─────────────────────────────────────────────────────────
    def _groupe(self, nom):
        e = Gtk.Expander(label=nom)
        e.set_expanded(bool(_etat.get("groupe:" + nom, True)))
        e.connect("notify::expanded", lambda w, _p: self._muet or _garder("groupe:" + nom, w.get_expanded()))
        lb = Gtk.ListBox()
        lb.set_selection_mode(Gtk.SelectionMode.SINGLE)
        lb.connect("row-selected", self._choisi)
        e.add(lb)
        e.set_no_show_all(True)         # shown when its first page arrives
        self._groupes.pack_start(e, False, False, 0)
        self._listes[nom] = (e, lb)

    @staticmethod
    def _groupe_de(titre):
        for g, pages in GROUPES:
            if titre in pages:
                return g, pages.index(titre)
        return "Autres", 1000

    def _choisi(self, lb, row):
        if row is None or self._muet:
            return
        self.set_current_page(row.osmo_index)

    def _filtrer(self, *_):
        t = self.cherche.get_text().strip().lower()
        self._muet = True
        for nom, (e, lb) in self._listes.items():
            vus = 0
            for row in lb.get_children():
                titre = self._pages[row.osmo_index][1]
                ok = not t or t in titre.lower() or t in RESUMES.get(titre, "").lower()
                row.set_visible(ok)
                vus += ok
            if lb.get_children():
                e.set_visible(vus > 0)
                e.set_expanded(True if t else bool(_etat.get("groupe:" + nom, True)))
        self._muet = False

    def _premier(self, *_):
        """Enter in the search field: the first page that matches."""
        for _g, (e, lb) in self._listes.items():
            for row in lb.get_children():
                if e.get_visible() and row.get_visible():
                    self.set_current_page(row.osmo_index)
                    self.cherche.set_text("")
                    return

    # ── the Gtk.Notebook calls of the window ───────────────────────────────
    def append_page(self, page, etiquette=None):
        titre = etiquette.get_text() if isinstance(etiquette, Gtk.Label) else str(etiquette or len(self._pages))
        i = len(self._pages)
        groupe, rang = self._groupe_de(titre)
        row = Gtk.ListBoxRow()
        row.osmo_index, row.osmo_rang = i, rang
        l = Gtk.Label(label=titre, xalign=0)
        row.add(l)
        row.set_tooltip_text(RESUMES.get(titre, titre))
        e, lb = self._listes[groupe]
        lb.set_sort_func(lambda a, b: a.osmo_rang - b.osmo_rang)
        lb.add(row)
        row.show_all()
        e.set_no_show_all(False)
        e.show_all()
        self._pages.append([page, titre, row])
        self.pile.add_named(page, "p%d" % i)
        if self._courant < 0:
            GLib.idle_add(lambda: self._courant < 0 and self.set_current_page(0) and False)
        return i

    def get_n_pages(self):
        return len(self._pages)

    def get_nth_page(self, i):
        return self._pages[i][0] if 0 <= i < len(self._pages) else None

    def get_current_page(self):
        return max(self._courant, 0)

    def get_tab_label_text(self, page):
        for p, titre, _r in self._pages:
            if p is page:
                return titre
        return None

    def page_num(self, page):
        for i, (p, _t, _r) in enumerate(self._pages):
            if p is page:
                return i
        return -1

    def set_current_page(self, i):
        if not 0 <= i < len(self._pages):
            return
        page, titre, row = self._pages[i]
        change = i != self._courant
        self._courant = i
        page.show()
        self.pile.set_visible_child(page)
        self.l_titre.set_text(titre)
        self.l_resume.set_text(RESUMES.get(titre, ""))
        self._muet = True
        for _g, (e, lb) in self._listes.items():
            if row.get_parent() is lb:
                e.set_expanded(True)
                lb.select_row(row)
            else:
                lb.unselect_all()
        self._muet = False
        if change:
            self.emit("switch-page", page, i)
