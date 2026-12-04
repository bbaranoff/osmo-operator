# osmo_gtk_pilote.py - an osmo-gtk that runs can be DRIVEN from outside (presentation, tests).
#
# Each window listens on a local socket, one per process:
#     $XDG_RUNTIME_DIR/osmo-gtk-<pid>.sock   (else /tmp/osmo-gtk-<uid>/osmo-gtk-<pid>.sock)
# mode 0600: its user and root only. One command per line, one answer per command:
#     liste                 the pages in the order of the column, one per line:
#                           identifier <TAB> group <TAB> name shown <TAB> what it is for
#                           then a line "."
#     page <identifier>     shows that page (identifier or name shown, any case)  -> ok | erreur ...
#     reglages 1|0          opens / closes the menu of the settings of the top bar -> ok
#     bandeau <texte>       a banner on top of the window, Pango markup allowed;
#                           "bandeau" alone takes it away                          -> ok
#     courante              the identifier of the page shown                       -> <identifier>
#     pret                  has the page shown finished loading?                   -> oui | non <why>
#                           A page loads at its first visit, in threads (Configuration runs
#                           gen-start.sh, Machine et services reads the versions...): "non" as long
#                           as a thread started since the last "page" runs. The long-lived ones
#                           (a Thread subclass: the websocket of Trames, the air) do not count.
# The client is tools/osmo-gtk-presentation.py. Nothing here starts, stops or changes the bench:
# the commands only move what the window shows.
import os
import socket
import threading
import time

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

import osmo_gtk_nav  # noqa: E402


def dossier():
    d = os.environ.get("XDG_RUNTIME_DIR")
    if d and os.path.isdir(d) and os.access(d, os.W_OK):
        return d
    d = "/tmp/osmo-gtk-%d" % os.getuid()
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


class Pilote:
    def __init__(self, fenetre):
        self.f = fenetre
        self.chemin = os.path.join(dossier(), "osmo-gtk-%d.sock" % os.getpid())
        self._avant = set()             # the threads that ran when the page was asked for
        self._t_page = 0.0
        # the banner, hidden until a "bandeau" command
        self.bandeau = Gtk.Label(xalign=0)
        self.bandeau.set_line_wrap(True)
        for cote in ("start", "end"):
            getattr(self.bandeau, "set_margin_" + cote)(14)
        for cote in ("top", "bottom"):
            getattr(self.bandeau, "set_margin_" + cote)(7)
        self.boite = Gtk.EventBox()
        self.boite.get_style_context().add_class("osmo-bandeau")
        self.boite.add(self.bandeau)
        self.boite.set_no_show_all(True)
        racine = fenetre.get_child()
        racine.pack_start(self.boite, False, False, 0)
        racine.reorder_child(self.boite, 0)
        try:
            os.unlink(self.chemin)
        except FileNotFoundError:
            pass
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.bind(self.chemin)
        os.chmod(self.chemin, 0o600)
        self.s.listen(4)
        self.s.setblocking(False)
        GLib.io_add_watch(self.s.fileno(), GLib.IO_IN, self._accepter)
        fenetre.connect("destroy", lambda *_: self.fermer())

    def fermer(self):
        try:
            self.s.close()
            os.unlink(self.chemin)
        except OSError:
            pass

    def _accepter(self, *_):
        try:
            c, _a = self.s.accept()
        except OSError:
            return True
        c.setblocking(False)
        tampon = [b""]

        def lire(*_):
            try:
                d = c.recv(4096)
            except BlockingIOError:
                return True
            except OSError:
                d = b""
            if not d:
                c.close()
                return False
            tampon[0] += d
            while b"\n" in tampon[0]:
                ligne, tampon[0] = tampon[0].split(b"\n", 1)
                r = self.commande(ligne.decode("utf-8", "replace").strip())
                try:
                    c.setblocking(True)
                    c.sendall((r + "\n").encode())
                    c.setblocking(False)
                except OSError:
                    c.close()
                    return False
            return True
        GLib.io_add_watch(c.fileno(), GLib.IO_IN | GLib.IO_HUP, lire)
        return True

    def commande(self, ligne):
        verbe, _, arg = ligne.partition(" ")
        o = self.f.onglets
        if verbe == "liste":
            lignes = []
            for groupe, pages in osmo_gtk_nav.GROUPES:
                for p in pages:
                    if o.trouver(p) >= 0:
                        lignes.append("\t".join((p, groupe, o.nom(p), osmo_gtk_nav.RESUMES.get(p, ""))))
            return "\n".join(lignes + ["."])
        if verbe == "page":
            i = o.trouver(arg)
            if i < 0:
                return "erreur : pas de page « %s »" % arg
            self._avant = set(threading.enumerate())
            self._t_page = time.monotonic()
            o.set_current_page(i)
            self.f.present()
            return "ok"
        if verbe == "pret":
            # the page's first-visit loader is started from an idle callback: give it that turn
            if time.monotonic() - self._t_page < 0.5:
                return "non : la page vient d etre demandee"
            encore = [t.name for t in threading.enumerate()
                      if t not in self._avant and t.is_alive() and type(t) is threading.Thread]
            return "non : %d chargement(s) en cours" % len(encore) if encore else "oui"
        if verbe == "courante":
            return o.get_tab_label_text(o.get_nth_page(o.get_current_page())) or ""
        if verbe == "reglages":
            b = getattr(self.f, "b_reglages", None)
            if b is None:
                return "erreur : pas de menu des reglages"
            b.set_active(arg.strip() in ("1", "oui", "on"))
            return "ok"
        if verbe == "bandeau":
            if arg.strip():
                try:
                    self.bandeau.set_markup(arg)
                except GLib.Error:
                    self.bandeau.set_text(arg)
                self.boite.set_no_show_all(False)
                self.boite.show_all()
            else:
                self.boite.hide()
            return "ok"
        return "erreur : commande inconnue « %s » (liste, page, pret, courante, reglages, bandeau)" % verbe
