#!/usr/bin/env python3
"""The page « FFT » of osmo-gtk: the spectra of the bench, drawn in GTK.

The spectra are computed by the console of the bench (osmo-egprs-web, Welch PSD of the IQ
streams: GET /psd?src=<id>, the sources listed by GET /api/fft/sources); this page asks for
them while it is shown and draws, for each source ticked, the curve and its waterfall, plus
the difference BTS - MS. Nothing is polled when the page is hidden.
"""
import json
import threading
import urllib.request

import cairo
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402
import osmo_gtk_style as style  # noqa: E402  (the light mode: style.tr)

PERIODE_MS = 200
LIGNES = 220            # height of a waterfall, in spectra


def _palette(nom):
    """256 (r, g, b) colours, from the weakest to the strongest."""
    points = {
        "turbo": [(0.19, 0.07, 0.23), (0.27, 0.45, 0.91), (0.10, 0.84, 0.80), (0.64, 0.99, 0.24),
                  (0.98, 0.73, 0.22), (0.93, 0.30, 0.07), (0.48, 0.02, 0.01)],
        "inferno": [(0.0, 0.0, 0.02), (0.26, 0.04, 0.41), (0.58, 0.15, 0.40), (0.87, 0.32, 0.23),
                    (0.99, 0.65, 0.04), (0.99, 1.0, 0.64)],
        "viridis": [(0.27, 0.0, 0.33), (0.23, 0.32, 0.55), (0.13, 0.57, 0.55), (0.37, 0.79, 0.38), (0.99, 0.91, 0.14)],
        "gris": [(0, 0, 0), (1, 1, 1)],
    }[nom]
    out = []
    for i in range(256):
        t = i / 255 * (len(points) - 1)
        k = min(int(t), len(points) - 2)
        f = t - k
        out.append(tuple(int(255 * (points[k][j] * (1 - f) + points[k + 1][j] * f)) for j in range(3)))
    return out


class Spectre(Gtk.DrawingArea):
    """One source: the curve on top, the waterfall under it."""

    def __init__(self, titre):
        super().__init__()
        self.titre, self.note = titre, "en attente"
        self.psd, self.bas, self.haut = None, 0.0, 1.0
        self.rate, self.arfcn = None, None
        self.eau, self.eau_w = None, 0
        self.set_size_request(320, 300)
        self.connect("draw", self._dessiner)

    def vider(self):
        self.psd, self.eau = None, None
        self.queue_draw()

    def poser(self, psd, bas, haut, pal, rate=None, arfcn=None, note=""):
        """A new spectrum (dB per bin), shown between `bas` and `haut` dB."""
        self.psd, self.bas, self.haut, self.note = psd, bas, haut, note
        self.rate, self.arfcn = rate or self.rate, arfcn or self.arfcn
        n = len(psd)
        if self.eau is None or self.eau_w != n:
            self.eau = cairo.ImageSurface(cairo.FORMAT_RGB24, n, LIGNES)
            self.eau_w = n
        d, pas = self.eau.get_data(), self.eau.get_stride()
        d[pas:] = bytes(d[:pas * (LIGNES - 1)])          # the newest line on top
        e = (haut - bas) or 1.0
        ligne = bytearray(pas)
        for x, v in enumerate(psd):
            r, g, b = pal[max(0, min(255, int(255 * (v - bas) / e)))]
            ligne[4 * x:4 * x + 3] = bytes((b, g, r))
        d[:pas] = bytes(ligne)
        self.eau.mark_dirty()
        self.queue_draw()

    def _dessiner(self, _w, cr):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        cr.set_source_rgb(*style.tr((0.07, 0.08, 0.10)))
        cr.paint()
        hc = int(h * 0.42)                              # the curve
        cr.set_source_rgb(*style.tr((0.2, 0.22, 0.26)))
        cr.set_line_width(1)
        for i in range(1, 4):
            cr.move_to(0, hc * i / 4 + 0.5)
            cr.line_to(w, hc * i / 4 + 0.5)
        cr.move_to(w / 2 + 0.5, 0)
        cr.line_to(w / 2 + 0.5, hc)
        cr.stroke()
        if self.psd:
            n, e = len(self.psd), (self.haut - self.bas) or 1.0
            cr.set_source_rgb(*style.tr((0.35, 0.85, 1.0)))
            cr.set_line_width(1.2)
            for x in range(w):
                a, b = x * n // w, max(x * n // w + 1, (x + 1) * n // w)
                v = max(self.psd[a:b])
                y = hc - 2 - (hc - 18) * max(0.0, min(1.0, (v - self.bas) / e))
                cr.line_to(x, y)
            cr.stroke()
            cr.save()
            cr.translate(0, hc + 2)
            cr.scale(w / self.eau_w, (h - hc - 2) / LIGNES)
            cr.set_source_surface(self.eau, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_BILINEAR)
            cr.paint()
            cr.restore()
        cr.set_source_rgb(*style.tr((0.92, 0.92, 0.95)))
        cr.set_font_size(12)
        cr.move_to(6, 14)
        cr.show_text(self.titre)
        cr.set_source_rgb(*style.tr((0.65, 0.68, 0.72)))
        cr.set_font_size(10.5)
        bas = []
        if self.arfcn:
            bas.append("ARFCN %s" % self.arfcn)
        if self.rate:
            bas.append("± %.0f kHz" % (self.rate / 2e3))
        if self.psd:
            bas.append("%.0f a %.0f dB" % (self.bas, self.haut))
        if self.note:
            bas.append(self.note)
        cr.move_to(6, 28)
        cr.show_text("  ·  ".join(bas))


class PageFft(Gtk.Box):
    def __init__(self, url, lancer_service=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.set_border_width(8)
        self.url = url.rstrip("/")
        self.lancer_service = lancer_service
        self.actif, self.occupe, self.minuterie = False, False, None
        self.sources, self.vues, self.coches = [], {}, {}
        self.dernier = {}

        barre = Gtk.Box(spacing=8)
        self.pack_start(barre, False, False, 0)
        self.b_pause = Gtk.ToggleButton(label="Pause")
        barre.pack_start(self.b_pause, False, False, 0)
        b = Gtk.Button(label="Vider")
        b.connect("clicked", lambda *_: [v.vider() for v in self.vues.values()])
        barre.pack_start(b, False, False, 0)
        barre.pack_start(Gtk.Label(label="Palette"), False, False, 0)
        self.c_pal = Gtk.ComboBoxText()
        for p in ("turbo", "inferno", "viridis", "gris"):
            self.c_pal.append(p, p)
        self.c_pal.set_active_id("turbo")
        self.c_pal.connect("changed", self._palette_change)
        barre.pack_start(self.c_pal, False, False, 0)
        barre.pack_start(Gtk.Label(label="Dynamique (dB)"), False, False, 0)
        self.s_dr = Gtk.SpinButton.new_with_range(10, 100, 5)
        self.s_dr.set_value(60)
        barre.pack_start(self.s_dr, False, False, 0)
        self.c_ecart = Gtk.CheckButton(label="Ecart BTS - MS")
        self.c_ecart.set_tooltip_text("la difference des deux spectres de l air reconstruit, bin par bin : "
                                      "plate = canal transparent, des pics = les deux sens divergent")
        self.c_ecart.connect("toggled", lambda *_: self._reposer())
        barre.pack_start(self.c_ecart, False, False, 0)
        self.l_etat = Gtk.Label(xalign=1)
        self.l_etat.get_style_context().add_class("dim-label")
        barre.pack_end(self.l_etat, True, True, 0)

        self.b_sources = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6)
        self.pack_start(self.b_sources, False, False, 0)

        self.info = Gtk.InfoBar(no_show_all=True)
        self.info.set_message_type(Gtk.MessageType.WARNING)
        self.l_info = Gtk.Label(xalign=0, wrap=True)
        self.info.get_content_area().add(self.l_info)
        if lancer_service:
            self.info.add_button("Demarrer la console", 1)
            self.info.connect("response", lambda *_: self.lancer_service(self.connecter))
        self.pack_start(self.info, False, False, 0)

        self.grille = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                                  min_children_per_line=1, max_children_per_line=3)
        d = Gtk.ScrolledWindow()
        d.add(self.grille)
        self.pack_start(d, True, True, 0)
        self.pal = _palette("turbo")
        self.connect("unmap", lambda *_: self.deconnecter())

    # ── life of the page ────────────────────────────────────────────────────
    def connecter(self, *_):
        self.actif = True
        if not self.sources:
            self._demander("/api/fft/sources", self._sources_recues)
        if self.minuterie is None:
            self.minuterie = GLib.timeout_add(PERIODE_MS, self._tic)

    def deconnecter(self):
        self.actif = False
        if self.minuterie is not None:
            GLib.source_remove(self.minuterie)
            self.minuterie = None

    def _palette_change(self, *_):
        self.pal = _palette(self.c_pal.get_active_id() or "turbo")

    def _demander(self, chemin, suite):
        def fil():
            try:
                with urllib.request.urlopen(self.url + chemin, timeout=4) as r:
                    d = json.loads(r.read().decode("utf-8", "replace"))
            except Exception as e:      # the console is down, or answers something else
                d = {"_panne": str(e)}
            GLib.idle_add(suite, d)
        threading.Thread(target=fil, daemon=True).start()

    def _sources_recues(self, d):
        if "_panne" in d:
            self.l_info.set_text("La console du banc ne repond pas (%s) : c est elle qui calcule les spectres." % d["_panne"])
            self.info.show_all()
            self.info.show()
            return False
        self.info.hide()
        self.sources = d.get("sources", [])
        niveaux = d.get("niveaux", {})
        for s in self.sources:
            n = niveaux.get(str(s.get("niveau")), {}).get("titre", "")
            c = Gtk.CheckButton(label=s.get("label", s["id"]))
            c.set_tooltip_text("%s\n%s\nproduit par : %s\n%s" % (n, s.get("aide", ""), s.get("producteur", "?"), s.get("chemin", "")))
            c.set_active(s["id"] in ("ms", "bts"))
            c.connect("toggled", lambda *_: self._reposer())
            self.coches[s["id"]] = c
            self.b_sources.add(c)
        self.b_sources.show_all()
        self._reposer()
        return False

    def _reposer(self):
        """The panels shown: one per ticked source, then the difference."""
        voulus = [(s["id"], s.get("label", s["id"])) for s in self.sources if self.coches[s["id"]].get_active()]
        if self.c_ecart.get_active():
            voulus.append(("_ecart", "Ecart BTS - MS (dB)"))
        for k in list(self.vues):
            if k not in dict(voulus):
                self.grille.remove(self.vues.pop(k).get_parent())
        for k, titre in voulus:
            if k not in self.vues:
                self.vues[k] = Spectre(titre)
                self.grille.add(self.vues[k])
        self.grille.show_all()

    def _tic(self):
        if not self.actif:
            self.minuterie = None
            return False
        if self.b_pause.get_active() or self.occupe:
            return True
        if not self.sources:
            self.occupe = True
            self._demander("/api/fft/sources", lambda d: (setattr(self, "occupe", False), self._sources_recues(d))[1])
            return True
        ids = [k for k in self.vues if k != "_ecart"]
        if "_ecart" in self.vues:
            ids += [k for k in ("ms", "bts") if k not in ids]
        if not ids:
            return True
        self.occupe = True

        def fil():
            res = {}
            for k in ids:
                try:
                    with urllib.request.urlopen("%s/psd?src=%s" % (self.url, k), timeout=4) as r:
                        res[k] = json.loads(r.read().decode("utf-8", "replace"))
                except Exception as e:
                    res[k] = {"error": "console injoignable : %s" % e}
            GLib.idle_add(self._psd_recues, res)
        threading.Thread(target=fil, daemon=True).start()
        return True

    def _psd_recues(self, res):
        self.occupe = False
        dr = self.s_dr.get_value()
        vivants = 0
        for k, j in res.items():
            psd = j.get("psd") if isinstance(j, dict) else None
            v = self.vues.get(k)
            if not psd:
                self.dernier.pop(k, None)
                if v:
                    v.note = (j.get("error") or "pas de signal")[:110]
                    v.queue_draw()
                continue
            vivants += 1
            self.dernier[k] = psd
            if v:
                haut = max(psd)
                v.poser(psd, haut - dr, haut, self.pal, j.get("rate"), j.get("arfcn"), "")
        v = self.vues.get("_ecart")
        if v:
            a, b = self.dernier.get("bts"), self.dernier.get("ms")
            if a and b and len(a) == len(b):
                v.poser([x - y for x, y in zip(a, b)], -dr / 2, dr / 2, self.pal, note="0 dB au milieu")
            else:
                v.note = "il faut les deux sens (MS et BTS) vivants"
                v.queue_draw()
        self.l_etat.set_text("%d source(s) vivante(s) sur %d" % (vivants, len(res)) if res else "")
        return False
