# osmo_gtk_trames.py - the page "Trames" of osmo-gtk (tools/osmo-ms-pont.py):
# what the web console (osmo-egprs-web) shows, in GTK widgets.
#
# The former tab "Console web" put the web page as it is inside the window
# (WebKit): a second interface in the first one, with its own menus, its own
# VTY, its own colours. This page keeps the ENGINE of the console - its capture
# (tshark on GSMTAP udp/4729 and SCTP), its dissection on demand, its view of the
# cells, its IQ recorder - and draws it with the widgets of the window:
#
#   - the frames, live, in a table one can filter (text, direction, protocol);
#   - the frame selected: its decoding as a tree, and its bytes;
#   - "Cellules et mobiles": the BTS and the subscribers the console polls;
#   - "Enregistrer l IQ": the slice recorder (the commands to decode it);
#   - "Pages du navigateur": spectra, FFT, configuration - what has no GTK twin.
# The VTY consoles of the web page are not copied: the tab Core has them.
#
# It talks to the server of the console over ITS WebSocket (ws://127.0.0.1:8080/,
# OSMO_GTK_WEB_URL), the same messages as web/index.html: tshark_start/stop,
# packet, packet_dissect_request, packet_hex_request, record_start/stop, poll.
# The WebSocket client below is the standard library only (RFC 6455, text
# frames), so that the page needs no more package than the window.
import base64
import collections
import json
import os
import socket
import struct
import subprocess
import threading
import time
import urllib.parse

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

import osmo_gtk_style as style  # noqa: E402

try:
    from osmo_gtk_nav import section
except ImportError:                                # the module alone (tests)
    def section(titre, contenu, **_kw):
        e = Gtk.Expander(label=titre)
        e.add(contenu)
        return e

MAX_TRAMES = 4000               # rows kept in the table (the oldest go)
PAGES_WEB = (("Spectres", "spectres.html"), ("FFT", "fft.html"), ("FFT (difference)", "fft_diff.html"),
             ("Configuration", "conf.html"), ("Infos", "info.html"), ("Tutoriel", "tutorial.html"),
             ("La console complete", ""))
COULEURS = {"UL": style.tm("#e5a50a"), "DL": style.tm("#3584e4")}


class ClientWs(threading.Thread):
    """The WebSocket of the console: one thread, text frames, reconnects by itself.
    `recu(dict)` and `etat(bool, texte)` are called in the GTK thread."""

    def __init__(self, url, recu, etat):
        super().__init__(daemon=True)
        u = urllib.parse.urlparse(url)
        self.hote, self.port = u.hostname or "127.0.0.1", u.port or 80
        self.recu, self.etat = recu, etat
        self.sock = None
        self.verrou = threading.Lock()
        self.vivant = True

    def envoyer(self, d):
        s = self.sock
        if s is None:
            return False
        charge = json.dumps(d).encode()
        n = len(charge)
        tete = bytes([0x81])                        # FIN + text
        if n < 126:
            tete += bytes([0x80 | n])
        elif n < 65536:
            tete += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            tete += bytes([0x80 | 127]) + struct.pack(">Q", n)
        masque = os.urandom(4)
        corps = bytes(b ^ masque[i & 3] for i, b in enumerate(charge))
        try:
            with self.verrou:
                s.sendall(tete + masque + corps)
            return True
        except OSError:
            return False

    def fermer(self):
        self.vivant = False
        s = self.sock
        if s is not None:
            try:
                s.close()
            except OSError:
                pass

    def _lire(self, s, n):
        b = b""
        while len(b) < n:
            c = s.recv(n - len(b))
            if not c:
                raise OSError("connexion fermee")
            b += c
        return b

    def _session(self):
        s = socket.create_connection((self.hote, self.port), timeout=5)
        cle = base64.b64encode(os.urandom(16)).decode()
        s.sendall(("GET / HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                   "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (self.hote, self.port, cle)).encode())
        tete = b""
        while b"\r\n\r\n" not in tete:
            c = s.recv(1)
            if not c:
                raise OSError("pas de reponse")
            tete += c
            if len(tete) > 8192:
                raise OSError("reponse trop longue")
        if b" 101 " not in tete.split(b"\r\n", 1)[0]:
            raise OSError(tete.split(b"\r\n", 1)[0].decode("latin1"))
        s.settimeout(None)
        self.sock = s
        GLib.idle_add(self.etat, True, "%s:%d" % (self.hote, self.port))
        morceaux = b""
        while self.vivant:
            b0, b1 = self._lire(s, 2)
            n = b1 & 0x7f
            if n == 126:
                n = struct.unpack(">H", self._lire(s, 2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._lire(s, 8))[0]
            masque = self._lire(s, 4) if b1 & 0x80 else None
            charge = self._lire(s, n)
            if masque:
                charge = bytes(b ^ masque[i & 3] for i, b in enumerate(charge))
            op = b0 & 0x0f
            if op == 0x8:                               # close
                return
            if op == 0x9:                               # ping -> pong
                with self.verrou:
                    s.sendall(bytes([0x8a, 0x80 | len(charge)]) + b"\0\0\0\0" + charge if len(charge) < 126
                              else bytes([0x8a, 0x80]) + b"\0\0\0\0")
                continue
            if op in (0x1, 0x0):
                morceaux += charge
                if b0 & 0x80:
                    try:
                        d = json.loads(morceaux.decode("utf-8", "replace"))
                    except ValueError:
                        d = None
                    morceaux = b""
                    if isinstance(d, dict):
                        GLib.idle_add(self.recu, d)

    def run(self):
        while self.vivant:
            try:
                self._session()
                raison = "deconnecte"
            except OSError as e:
                raison = str(e)
            self.sock = None
            if self.vivant:
                GLib.idle_add(self.etat, False, raison)
                time.sleep(3)


class PageTrames(Gtk.Box):
    def __init__(self, url, lancer_service=None):
        """`url`: http://hote:port/ of the console. `lancer_service(apres)`: starts
        osmo-egprs-web as root through the window, then calls apres()."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.set_border_width(6)
        self.url = url if url.endswith("/") else url + "/"
        self.lancer_service = lancer_service
        self.ws = None
        self.capture = False
        self.voulue = True                          # the capture runs unless the user stops it
        self.attente = collections.deque()          # frames received, not yet in the table
        self.trames = {}                            # frameNum -> packet (for the detail)
        self.choisie = None
        self.protos = set()
        self.rec = False

        # ── the bar ──────────────────────────────────────────────────────────
        barre = Gtk.Box(spacing=6)
        self.pack_start(barre, False, False, 0)
        self.b_cap = Gtk.Button(label="Capturer")
        self.b_cap.set_tooltip_text("demarre / arrete la capture de la console (tshark : GSMTAP udp/4729, SCTP)")
        self.b_cap.connect("clicked", self._basculer)
        barre.pack_start(self.b_cap, False, False, 0)
        self.b_suivre = Gtk.ToggleButton(label="Suivre")
        self.b_suivre.set_active(True)
        self.b_suivre.set_tooltip_text("la table reste sur la derniere trame")
        barre.pack_start(self.b_suivre, False, False, 0)
        b = Gtk.Button(label="Vider")
        b.connect("clicked", self._vider)
        barre.pack_start(b, False, False, 0)
        self.f_texte = Gtk.SearchEntry()
        self.f_texte.set_placeholder_text("Filtrer : protocole, canal, message...")
        self.f_texte.set_size_request(260, -1)
        self.f_texte.connect("search-changed", lambda *_: self.filtre.refilter())
        barre.pack_start(self.f_texte, False, False, 6)
        self.f_sens = Gtk.ComboBoxText()
        for t in ("UL + DL", "UL", "DL"):
            self.f_sens.append_text(t)
        self.f_sens.set_active(0)
        self.f_sens.connect("changed", lambda *_: self.filtre.refilter())
        barre.pack_start(self.f_sens, False, False, 0)
        self.f_proto = Gtk.ComboBoxText()
        self.f_proto.append_text("tous les protocoles")
        self.f_proto.set_active(0)
        self.f_proto.connect("changed", lambda *_: self.filtre.refilter())
        barre.pack_start(self.f_proto, False, False, 0)
        self.l_a5 = Gtk.Label()
        self.l_a5.set_use_markup(True)
        barre.pack_end(self.l_a5, False, False, 4)
        self.l_etat = Gtk.Label(xalign=1)
        self.l_etat.set_use_markup(True)
        barre.pack_end(self.l_etat, False, False, 4)

        # the console does not answer: say it, and offer to start it
        self.info = Gtk.InfoBar()
        self.info.set_message_type(Gtk.MessageType.WARNING)
        self.l_info = Gtk.Label(xalign=0)
        self.info.get_content_area().add(self.l_info)
        if lancer_service:
            self.info.add_button("Demarrer la console", 1)
            self.info.connect("response", lambda *_: self.lancer_service(self.connecter))
        self.info.set_no_show_all(True)
        self.pack_start(self.info, False, False, 0)

        # ── the frames, and the frame selected ───────────────────────────────
        # [2026-12-04] THE FRAMES IN COLOURS, PER PROTOCOL FAMILY (osmo_gtk_style.PROTOS): the
        # beacon (System Information) and the paging stay dim, RR / MM / CC / SMS / GPRS each have
        # their colour, and so do SCTP, SS7 (M3UA, SCCP), BSSAP, MAP / GSUP, MGCP / SIP. The
        # protocol, the channel and the message of a row take it; the legend is under the table.
        # n, time, dir, operator, protocol, channel, arfcn, ts, fn, info, colour of the direction,
        # frameNum, colour of the family
        self.modele = Gtk.ListStore(int, str, str, str, str, str, str, str, str, str, str, int, str)
        self.filtre = self.modele.filter_new()
        self.filtre.set_visible_func(self._visible)
        self.vue = Gtk.TreeView(model=self.filtre)
        self.vue.set_enable_search(False)
        self.vue.set_fixed_height_mode(True)
        mono = Pango.FontDescription("monospace 9")
        for i, (titre, larg) in enumerate((("N", 60), ("Heure", 96), ("Sens", 48), ("Op", 52), ("Protocole", 110),
                                           ("Canal", 84), ("ARFCN", 56), ("TS", 34), ("FN", 76), ("Message", 400))):
            r = Gtk.CellRendererText()
            r.set_property("font-desc", mono)
            c = Gtk.TreeViewColumn(titre, r, text=i)
            if i == 2:
                c.add_attribute(r, "foreground", 10)
            elif i in (4, 5, 9):
                c.add_attribute(r, "foreground", 12)
            c.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            c.set_fixed_width(larg)
            c.set_resizable(True)
            if i == 9:
                c.set_expand(True)
            self.vue.append_column(c)
        self.vue.get_selection().connect("changed", self._selection)
        sw = Gtk.ScrolledWindow()
        sw.add(self.vue)
        self.sw_trames = sw
        # [2026-12-04] the wheel and « Suivre » are one (style.Molette): the wheel up unticks it (the table
        # stays where it is read), the wheel back to the very bottom ticks it again, as a click on a frame
        # unticks it. Before, each batch of frames (several a second) pinned the bottom and cancelled
        # every wheel notch.
        self.molette = style.Molette(sw, sur_change=lambda oui: self.b_suivre.set_active(oui))
        self.b_suivre.connect("toggled", lambda b: self.molette.suivre_a(b.get_active()))

        # the tshark decode of the frame selected: each layer in the colour of its family, bold;
        # the fields under it, their name dimmed and their value plain
        self.arbre = Gtk.TreeStore(str, str, str, int)      # name, value, colour of the name, weight
        va = Gtk.TreeView(model=self.arbre)
        va.set_headers_visible(False)
        for i in range(2):
            r = Gtk.CellRendererText()
            r.set_property("font-desc", mono)
            if i == 1:
                r.set_property("ellipsize", Pango.EllipsizeMode.END)
            c = Gtk.TreeViewColumn("", r, text=i)
            if i == 0:
                c.add_attribute(r, "foreground", 2)
                c.add_attribute(r, "weight", 3)
            c.set_resizable(True)
            c.set_expand(i == 1)
            va.append_column(c)
        self.v_arbre = va
        sa = Gtk.ScrolledWindow()
        sa.add(va)
        self.hexa = Gtk.TextView()
        self.hexa.set_editable(False)
        self.hexa.set_monospace(True)
        self.hexa.get_style_context().add_class("osmo-journal")
        sh = Gtk.ScrolledWindow()
        sh.add(self.hexa)
        self.detail = Gtk.Notebook()
        self.detail.append_page(sa, Gtk.Label(label="Decodage"))
        self.detail.append_page(sh, Gtk.Label(label="Octets"))
        self.l_detail = Gtk.Label(xalign=0)
        self.l_detail.set_ellipsize(Pango.EllipsizeMode.END)
        self.l_detail.set_markup("<i>une trame de la table : son decodage ici</i>")
        legende = Gtk.Label(xalign=0)
        legende.set_line_wrap(True)
        legende.set_markup('<span size="small">' + "   ".join(
            '<span foreground="%s">■</span> %s' % (c, GLib.markup_escape_text(t)) for _f, c, t in style.PROTOS[:-1])
            + "</span>")
        legende.set_tooltip_text("la couleur d une trame dans la table et de ses couches dans le decodage tshark")
        bd = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        bd.pack_start(legende, False, False, 0)
        bd.pack_start(self.l_detail, False, False, 0)
        bd.pack_start(self.detail, True, True, 0)

        vert = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        vert.pack1(sw, True, False)
        vert.pack2(bd, True, False)
        vert.set_position(330)

        # ── the side: cells, recorder, browser pages (each one folds) ────────
        cote = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        cote.set_size_request(290, -1)
        self.l_cellules = Gtk.Label(xalign=0, yalign=0)
        self.l_cellules.set_use_markup(True)
        self.l_cellules.set_selectable(True)
        self.l_cellules.set_line_wrap(True)
        self.l_cellules.set_markup("<i>en attente de la console</i>")
        bc = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        bc.pack_start(self.l_cellules, False, False, 0)
        b = Gtk.Button(label="Actualiser")
        b.set_halign(Gtk.Align.START)
        b.connect("clicked", lambda *_: self.ws and self.ws.envoyer({"type": "poll"}))
        bc.pack_start(b, False, False, 0)
        cote.pack_start(section("Cellules et mobiles", bc, cle="trames-cellules"), False, False, 0)

        br = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        lr = Gtk.Box(spacing=6)
        self.b_rec = Gtk.Button(label="Enregistrer")
        self.b_rec.set_tooltip_text("une tranche de l IQ du banc (SDCCH, BCCH_SDCCH4, timeslot 0), avec les commandes pour la decoder")
        self.b_rec.connect("clicked", self._rec)
        lr.pack_start(self.b_rec, False, False, 0)
        self.e_kc = Gtk.Entry()
        self.e_kc.set_placeholder_text("Kc (vide : celui capte)")
        lr.pack_start(self.e_kc, True, True, 0)
        br.pack_start(lr, False, False, 0)
        self.l_rec = Gtk.Label(xalign=0)
        br.pack_start(self.l_rec, False, False, 0)
        self.t_rec = Gtk.TextView()
        self.t_rec.set_editable(False)
        self.t_rec.set_monospace(True)
        self.t_rec.set_wrap_mode(Gtk.WrapMode.CHAR)
        sr = Gtk.ScrolledWindow()
        sr.set_min_content_height(150)
        sr.add(self.t_rec)
        br.pack_start(sr, True, True, 0)
        cote.pack_start(section("Enregistrer l IQ", br, ouvert=False, cle="trames-rec"), False, False, 0)

        bp = Gtk.FlowBox()
        bp.set_selection_mode(Gtk.SelectionMode.NONE)
        bp.set_max_children_per_line(2)
        for nom, page in PAGES_WEB:
            b = Gtk.Button(label=nom)
            b.set_tooltip_text(self.url + page)
            b.connect("clicked", lambda _b, p=page: subprocess.Popen(["xdg-open", self.url + p],
                      stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            bp.add(b)
        cote.pack_start(section("Pages du navigateur", bp, ouvert=False, cle="trames-pages",
                                resume="spectres, FFT, configuration : sans equivalent GTK, elles s ouvrent dans le navigateur"),
                        False, False, 0)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.add(cote)

        horiz = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        horiz.pack1(vert, True, False)
        horiz.pack2(sc, False, False)
        self.pack_start(horiz, True, True, 0)
        self.horiz = horiz
        self.connect("size-allocate", self._premiere_taille)
        self._taille_faite = False
        self._etat(False, "pas encore connecte")
        GLib.timeout_add(200, self._vider_attente)

    def _premiere_taille(self, _w, alloc):
        if not self._taille_faite and alloc.width > 600:
            self._taille_faite = True
            self.horiz.set_position(alloc.width - 310)

    # ── the link ─────────────────────────────────────────────────────────────
    def connecter(self, *_):
        """Called at the first visit of the page (and after the service start)."""
        if self.ws is None:
            self.ws = ClientWs(self.url, self._recu, self._etat)
            self.ws.start()
        return False

    def _etat(self, ok, texte):
        if ok:
            self.info.hide()
            self.l_etat.set_markup(style.tm('<span foreground="#50FA7B">● console %s</span>') % GLib.markup_escape_text(texte))
        else:
            self.capture = False
            self.b_cap.set_label("Capturer")
            self.l_etat.set_markup(style.tm('<span foreground="#FF5555">● console absente</span>'))
            self.l_info.set_text("La console web (osmo-egprs-web, %s) ne repond pas : %s. "
                                 "Cette page lit ses trames." % (self.url, texte))
            self.info.show_all()
        self.b_cap.set_sensitive(ok)
        self.b_rec.set_sensitive(ok)
        return False

    def _recu(self, m):
        t, d = m.get("type"), m.get("data") or {}
        if t == "packet":
            self.attente.append(d)
        elif t in ("init", "state"):
            self._cellules(d.get("operators") or {})
            if t == "init":
                # the capture belongs to THIS connection (one tshark per client of the
                # console; "tsharkActive" only says that somebody captures): start ours,
                # unless the user stopped it before a reconnection
                if self.voulue and self.ws:
                    self.ws.envoyer({"type": "tshark_start"})
                self._capture(self.voulue)
            if d.get("a5"):
                self._a5(d["a5"])
        elif t == "tshark_stopped":
            self._capture(False)
        elif t == "tshark_error":
            self._capture(False)
            self.l_detail.set_text("capture : %s" % d.get("msg", "erreur"))
        elif t == "packet_dissect":
            self._dissection(d)
        elif t == "packet_hex":
            if self.choisie == d.get("frameNum"):
                self.hexa.get_buffer().set_text(d.get("hex") or "")
        elif t == "rec_status":
            self._rec_etat(d)
        elif t == "rec_result":
            self._rec_resultat(d)
        elif t == "rec_error":
            self._rec_etat({"running": False})
            self.l_rec.set_text("erreur : %s" % d.get("msg", "?"))
        return False

    # ── capture and table ────────────────────────────────────────────────────
    def _capture(self, on):
        self.capture = on
        self.b_cap.set_label("Arreter la capture" if on else "Capturer")

    def _basculer(self, *_):
        if self.ws:
            self.voulue = not self.capture
            self.ws.envoyer({"type": "tshark_start" if self.voulue else "tshark_stop"})
            self._capture(self.voulue)

    def _vider(self, *_):
        self.attente.clear()
        self.modele.clear()
        self.trames.clear()
        self.choisie = None
        self.arbre.clear()
        self.hexa.get_buffer().set_text("")

    def _visible(self, modele, it, _d):
        sens = self.f_sens.get_active_text()
        if sens in ("UL", "DL") and modele[it][2] != sens:
            return False
        proto = self.f_proto.get_active_text()
        if self.f_proto.get_active() > 0 and modele[it][4] != proto:
            return False
        t = self.f_texte.get_text().strip().lower()
        if t:
            ligne = " ".join(str(modele[it][i]) for i in (3, 4, 5, 6, 9)).lower()
            return all(mot in ligne for mot in t.split())
        return True

    def _vider_attente(self):
        if not self.attente:
            return True
        n = 0
        while self.attente and n < 400:
            p = self.attente.popleft()
            n += 1
            num = int(p.get("frameNum") or 0)
            self.trames[num] = p
            proto = str(p.get("protocol") or "")
            if proto and proto not in self.protos:
                self.protos.add(proto)
                self.f_proto.append_text(proto)
            sens = str(p.get("direction") or "")
            op = str(p.get("opLabel") or "")
            if "NaN" in op or op == "\u2014":           # a frame without ARFCN (the console computes NaN)
                op = ""
            ts = float(p.get("ts") or 0)
            heure = time.strftime("%H:%M:%S", time.localtime(ts)) + ".%03d" % int((ts % 1) * 1000) if ts else ""
            # the names the console gives to the message (LAPDm frame, RR / CC message) in
            # front of tshark's Info column; its "RR 0x1a" for a type it has no name for is left out
            noms = [str(x) for x in (p.get("l2"), p.get("rr"), p.get("cc")) if x and " 0x" not in str(x)]
            info = "  ".join(noms + [str(p.get("info") or "")]).strip()
            self.modele.append([num, heure, sens, op, proto, str(p.get("channel") or p.get("sctpPorts") or ""),
                                str(p.get("arfcn") or ""), str(p.get("timeslot") or ""), str(p.get("fn") or p.get("sfn") or ""),
                                info, COULEURS.get(sens, style.GRIS), num,
                                style.PROTO_COULEUR[style.famille(proto, info)]])
        trop = len(self.modele) - MAX_TRAMES
        while trop > 0:
            it = self.modele.get_iter_first()
            self.trames.pop(self.modele[it][11], None)
            self.modele.remove(it)
            trop -= 1
        self.molette.bas()
        return True

    # ── the frame selected ───────────────────────────────────────────────────
    def _selection(self, sel):
        modele, it = sel.get_selected()
        if it is None:
            return
        num = modele[it][11]
        if num == self.choisie:
            return
        self.choisie = num
        self.b_suivre.set_active(False)
        self.l_detail.set_markup("trame <b>%d</b>  %s  %s" % (num, GLib.markup_escape_text(modele[it][4]),
                                                               GLib.markup_escape_text(modele[it][9])))
        self.arbre.clear()
        self.arbre.append(None, ["decodage demande a la console (tshark)...", "", style.ENCRE_DOUCE, 400])
        self.hexa.get_buffer().set_text("")
        if self.ws:
            self.ws.envoyer({"type": "packet_dissect_request", "frameNum": num})
            self.ws.envoyer({"type": "packet_hex_request", "frameNum": num})

    def _dissection(self, d):
        if d.get("frameNum") != self.choisie:
            return
        self.arbre.clear()
        couches = d.get("layers")
        if not couches:
            self.arbre.append(None, ["pas de decodage pour cette trame (elle n est plus dans la capture)", "",
                                     style.ENCRE_DOUCE, 400])
            return
        self._arbre(None, couches, 0)
        # the layers closed, the last one (the message) open
        racines = self.arbre.iter_n_children(None)
        if racines:
            self.v_arbre.expand_row(self.arbre.get_path(self.arbre.iter_nth_child(None, racines - 1)), False)

    def _arbre(self, parent, v, prof):
        if prof > 12:
            return

        def ligne(nom, valeur):
            # a layer (first level): the colour of its protocol family, bold; a field: dimmed
            if parent is None:
                return [nom, valeur, style.couleur_couche(nom), 700]
            return [nom, valeur, style.tm("#a9b1c0"), 400]
        if isinstance(v, dict):
            for k, x in v.items():
                if isinstance(x, (dict, list)):
                    self._arbre(self.arbre.append(parent, ligne(str(k), "")), x, prof + 1)
                else:
                    self.arbre.append(parent, ligne(str(k), "" if x is None else str(x)))
        elif isinstance(v, list):
            for i, x in enumerate(v):
                if isinstance(x, (dict, list)):
                    self._arbre(self.arbre.append(parent, ligne("[%d]" % i, "")), x, prof + 1)
                else:
                    self.arbre.append(parent, ligne("[%d]" % i, str(x)))

    # ── the side ─────────────────────────────────────────────────────────────
    def _cellules(self, ops):
        t = []
        for oid in sorted(ops, key=lambda x: int(x) if str(x).isdigit() else 0):
            op = ops[oid] or {}
            comp = op.get("components") or {}
            bts = comp.get("btsList") or ([comp["bts"]] if comp.get("bts") else [])
            t.append('<b>Operateur %s</b>  %s   relais SMS %s' % (
                GLib.markup_escape_text(str(oid)),
                style.tm('<span foreground="#50FA7B">en ligne</span>') if op.get("online") else style.tm('<span foreground="#FF5555">hors ligne</span>'),
                "actif" if op.get("smsRelayUp") else "arrete"))
            for b in bts:
                t.append('<tt>  BTS %s  %-8s ARFCN %-4s CI %s LAC %s BSIC %s</tt>' % tuple(
                    GLib.markup_escape_text(str(b.get(k, "?"))) for k in ("nr", "band", "arfcn", "ci", "lac", "bsic")))
            mob = op.get("mobiles") or []
            t.append("  %d abonne(s) vu(s) par le MSC" % len(mob))
            for m in mob:
                t.append("<tt>    %s</tt>" % GLib.markup_escape_text(str(m.get("raw") or m.get("imsi") or "")))
        self.l_cellules.set_markup("\n".join(t) if t else "<i>aucun operateur en ligne</i>")

    def _a5(self, a):
        mode = str(a.get("mode") or "").replace(" ", "").lower()
        algo = int(a.get("algo") or 0)
        if mode == "a51" or algo >= 1:
            self.l_a5.set_markup(style.tm('<span foreground="#e5a50a">chiffre A5/%d%s</span>') % (algo if algo >= 1 else 1,
                                 " (cle vue)" if a.get("active") else ""))
        else:
            self.l_a5.set_markup(style.tm('<span foreground="#888888">en clair (A5/0)</span>'))
        if a.get("lastKc"):
            self.e_kc.set_placeholder_text("Kc capte : %s" % a["lastKc"])

    def _rec(self, *_):
        if not self.ws:
            return
        if self.rec:
            self.ws.envoyer({"type": "record_stop"})
        else:
            self.ws.envoyer({"type": "record_start", "source": "sdcch", "m": "BCCH_SDCCH4", "t": 0,
                             "kc": self.e_kc.get_text().strip()})

    def _rec_etat(self, d):
        self.rec = bool(d.get("running"))
        self.b_rec.set_label("Arreter" if self.rec else "Enregistrer")
        if self.rec:
            self.l_rec.set_text("en cours : %.1f Mo, %s s" % ((d.get("bytes") or 0) / 1e6, d.get("seconds") or 0))

    def _rec_resultat(self, d):
        self._rec_etat({"running": False})
        self.l_rec.set_text("tranche : %.1f Mo, %s s%s" % ((d.get("bytes") or 0) / 1e6, d.get("seconds") or 0,
                                                            ("  -  " + d["note"]) if d.get("note") else ""))
        blocs = [("source", d.get("srcFile")), ("Kc", d.get("kc") if d.get("kcPresent") else "absent"),
                 ("1. extraire (depuis l hote)", d.get("ddCmd")), ("", d.get("cpCmd")),
                 ("2. decoder, dechiffre", d.get("cmdDeciphered")), ("2. decoder, chiffre", d.get("cmdCiphered")),
                 ("montant : extraire", d.get("ddCmdUl")), ("montant : decoder", d.get("cmdUlDeciphered"))]
        self.t_rec.get_buffer().set_text("\n\n".join(("# %s\n%s" % (k, v)) if k else str(v) for k, v in blocs if v))
