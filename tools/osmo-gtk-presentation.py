#!/usr/bin/env python3
# [2026-12-11] RELAY. The osmo-gtk windows live in the osmo-gtk repository, branch osmo-operator,
# cloned at /opt/GSM/osmo-gtk by this repository's Dockerfile and update.sh (osmo_cloner_gtk).
# This file only runs the same-named file of that checkout, so the .desktop files, aliases and
# scripts that call /opt/GSM/osmo-operator/tools/<this file> keep working with one source.
# OSMO_GTK_ROOT: another checkout.
import os
import sys

nom = os.path.basename(os.path.realpath(__file__))
gtk = os.environ.get("OSMO_GTK_ROOT") or os.path.join(os.environ.get("GSM_ROOT", "/opt/GSM"), "osmo-gtk")
cible = os.path.join(gtk, "tools", nom)
if not os.path.isfile(cible):
    sys.stderr.write("%s : %s absent. osmo-gtk se clone avec :\n"
                     "  sudo git clone -b osmo-operator https://github.com/bbaranoff/osmo-gtk %s\n"
                     "(ou sudo ./update.sh)\n" % (nom, cible, gtk))
    sys.exit(1)
os.execv(sys.executable, [sys.executable, cible] + sys.argv[1:])
