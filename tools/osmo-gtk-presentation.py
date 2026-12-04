#!/usr/bin/python3
# osmo-gtk-presentation.py - PRESENTS osmo-gtk ON THE INSTANCE THAT RUNS: its top bar, the menu of
# its settings, then every page of the column, one by one, in the order of the column, with a
# banner that says where one is (group, name, what the page is for, and a word of commentary).
#
#   osmo-gtk-presentation.py                 every page, 8 s each, on the newest osmo-gtk
#   osmo-gtk-presentation.py --pas 12        12 s a page
#   osmo-gtk-presentation.py Trames L23      only these pages (identifier or name shown)
#   osmo-gtk-presentation.py --boucle        again and again (Ctrl-C stops)
#   osmo-gtk-presentation.py --liste         the pages, without showing them
#   osmo-gtk-presentation.py --socket S      that instance (else the newest one)
#   osmo-gtk-presentation.py --attente 30    the longest wait for a page to load (20 s)
#
# EACH PAGE IS GIVEN THE TIME TO ANSWER before its time is counted: after the change of page the
# script asks the window whether the page has loaded (its first visit starts its readings in the
# background: versions, gen-start.sh, the list of the MS...), shows "chargement..." meanwhile,
# then lets the page live --pas seconds with its values in place. A page that is still loading
# after --attente seconds is shown anyway.
#
# It only moves what the window shows (tools/osmo_gtk_pilote.py): it starts, stops and changes
# nothing of the bench. At the end (or Ctrl-C) the window goes back to the page it was on, and the
# banner goes away. Run it as the user of the window, or as root.
import argparse
import glob
import os
import socket
import sys
import time

# a word more than the page's own summary, for the pages where there is something to look at
COMMENTAIRE = {
    "Air": "la constellation, le diagramme de l oeil, la correlation TOA, les rafales I/Q et la grille TDMA, en direct",
    "FFT": "le spectre de chaque sens, et leur difference",
    "Trames": "tshark en direct : une couleur par famille de protocole (legende sous la table), le decodage en bas",
    "Core": "les demons du reseau, leur VTY et leur journal",
    "Mobile": "c est ICI qu on lance et qu on eteint une MS ; le telephone affiche a gauche, ecran vivant et clavier",
    "L23": "la couche 2/3 de la MS affichee se change ici (Appliquer / Liberer) ; console VTY et journal",
    "Puces": "les puces du telephone emule",
    "Etat": "le schema de la chaine, chaque processus a son etat",
    "Infos": "versions des depots, machine, services",
    "Journaux": "tous les journaux du banc, au choix",
}


def instances():
    motifs = ["/run/user/*/osmo-gtk-*.sock", "/tmp/osmo-gtk-*/osmo-gtk-*.sock"]
    if os.environ.get("XDG_RUNTIME_DIR"):
        motifs.insert(0, os.path.join(os.environ["XDG_RUNTIME_DIR"], "osmo-gtk-*.sock"))
    vus = []
    for m in motifs:
        for c in glob.glob(m):
            pid = c.rsplit("-", 1)[-1].split(".")[0]
            if c not in vus and pid.isdigit() and os.path.exists("/proc/" + pid):
                vus.append(c)
    return sorted(vus, key=os.path.getmtime, reverse=True)


class Fenetre:
    def __init__(self, chemin):
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.connect(chemin)
        self.f = self.s.makefile("r", encoding="utf-8")

    def dire(self, cmd, multi=False):
        self.s.sendall((cmd.replace("\n", " ") + "\n").encode())
        if not multi:
            return self.f.readline().rstrip("\n")
        lignes = []
        while True:
            l = self.f.readline()
            if not l or l.rstrip("\n") == ".":
                return lignes
            lignes.append(l.rstrip("\n"))


def echapper(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main():
    ap = argparse.ArgumentParser(description="presente osmo-gtk, page par page, sur l instance qui tourne")
    ap.add_argument("pages", nargs="*", help="seulement ces pages (identifiant ou nom affiche)")
    ap.add_argument("--pas", type=float, default=8.0, help="secondes par page (8)")
    ap.add_argument("--boucle", action="store_true", help="recommence a la fin")
    ap.add_argument("--liste", action="store_true", help="la liste des pages, sans les montrer")
    ap.add_argument("--socket", help="l instance a piloter (sinon la plus recente)")
    ap.add_argument("--attente", type=float, default=20.0, help="attente maximale du chargement d une page (20 s)")
    a = ap.parse_args()

    chemin = a.socket or next(iter(instances()), None)
    if not chemin:
        sys.exit("pas d osmo-gtk pilotable en marche (il doit etre lance depuis ce commit : "
                 "osmo_gtk_pilote.py ; fermer et relancer osmo-gtk)")
    w = Fenetre(chemin)
    pages = [l.split("\t") for l in w.dire("liste", multi=True)]
    if a.liste:
        for p, g, n, r in pages:
            print("%-16s %-18s %-24s %s" % (p, g, n, r))
        return
    if a.pages:
        voulues = [x.lower() for x in a.pages]
        pages = [p for p in pages if p[0].lower() in voulues or p[2].lower() in voulues]
        if not pages:
            sys.exit("aucune de ces pages : %s (--liste les donne)" % " ".join(a.pages))
    depart = w.dire("courante")
    etapes = []
    if not a.pages:
        etapes.append((None, 0, "La barre du banc : <b>Demarrer le banc</b>, <b>Arreter</b>, le menu des reglages "
                       "(il dit ce qui est choisi), puis l etat de chaque processus de la chaine. Toujours visible."))
        etapes.append(("@reglages", 0, "Le menu des reglages : telephone du banc, vocodeur, chiffrement A5 ; "
                       "et les autres demarrages : pour Magnetite, la chaine seule, son arret."))
    for p, g, n, r in pages:
        texte = '<span foreground="#8b94a5">%s</span>  <b>%s</b> - %s' % (echapper(g.upper()), echapper(n), echapper(r))
        if p in COMMENTAIRE:
            texte += "<br/>" + echapper(COMMENTAIRE[p])
        etapes.append((p, 0, texte))
    print("osmo-gtk : %s, %d etapes, %.0f s chacune" % (chemin, len(etapes), a.pas))
    try:
        while True:
            for k, (p, _x, texte) in enumerate(etapes, 1):
                w.dire("reglages %d" % (p == "@reglages"))
                tete = '<span foreground="#ffb000" weight="bold">PRESENTATION %d/%d</span>   ' % (k, len(etapes))
                texte = texte.replace("<br/>", "  ·  ")
                attendu = 0.0
                if p and p != "@reglages":
                    r = w.dire("page " + p)
                    if r != "ok":
                        print("  %s : %s" % (p, r))
                        continue
                    # the page answers first: its values come in before its time is counted
                    w.dire("bandeau " + tete + texte + '  <span foreground="#F1FA8C">· chargement...</span>')
                    t0 = time.monotonic()
                    while time.monotonic() - t0 < a.attente:
                        time.sleep(0.4)
                        if w.dire("pret") == "oui":
                            break
                    attendu = time.monotonic() - t0
                    time.sleep(1.0)                 # the last values reach the screen
                w.dire("bandeau " + tete + texte)
                print("  %2d/%d  %-16s%s" % (k, len(etapes), p or "barre du banc",
                                             "  (chargee en %.1f s)" % attendu if attendu >= 1 else ""))
                time.sleep(a.pas)
            if not a.boucle:
                break
    except KeyboardInterrupt:
        print()
    finally:
        w.dire("reglages 0")
        w.dire("bandeau")
        if depart:
            w.dire("page " + depart)


if __name__ == "__main__":
    main()
