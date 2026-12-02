#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""env-dependances.py - THE ENVIRONMENT VARIABLES OF THE BENCH, IN ONE SQLITE.

Reads the shell scripts of the three repositories - osmo-operator, qosmo,
c54x_exe - and writes who DEFINES each variable, who READS it, who EXPORTS it,
and which variable is computed FROM which other (its default or its value
names it). The base for separating the environment of each repository
(doc/notes.md): a variable defined in one and read in another is a coupling.

    tools/env-dependances.py [--out doc/env-dependances.sqlite] [--gsm /opt/GSM]

Tables:
  variable(nom, depot_proprietaire, nb_depots, definie, lue, exportee)
        depot_proprietaire: the repository that defines it most (else the one
        that reads it most); nb_depots: how many repositories touch it
  usage(nom, depot, fichier, ligne, genre, texte)
        genre: definition | defaut | export | lecture
  dependance(nom, depend_de, depot, fichier, ligne)
        nom is given a value in which depend_de appears
  couplage (view): the variables that cross a repository border
Static reading, line by line: no shell is executed; a variable built by eval
or read through ${!name} is not seen.
"""
import argparse
import os
import re
import sqlite3
import sys

NOM = r"[A-Z][A-Z0-9_]{2,}"
DEF = re.compile(r"(?:^|[;\s(])(?:export\s+|local\s+|declare\s+(?:-\w+\s+)*)?(%s)=(.*)" % NOM)
DEFAUT = re.compile(r"\$\{(%s):[-=]([^}]*)\}" % NOM)
EXPORT = re.compile(r"\bexport\s+((?:%s(?:=\S*)?\s*)+)" % NOM)
LECT = re.compile(r"\$\{?(%s)\b" % NOM)
IGNORE = {"PATH", "HOME", "USER", "PWD", "SHELL", "LANG", "TERM", "IFS", "EOF", "BASH_SOURCE", "BASH_REMATCH",
          "DISPLAY", "XAUTHORITY", "SUDO_USER", "SUDO_UID", "SUDO_GID", "XDG_RUNTIME_DIR", "LC_ALL", "TMPDIR",
          "RANDOM", "SECONDS", "LINENO", "FUNCNAME", "PIPESTATUS", "OPTARG", "OPTIND", "HOSTNAME", "UID", "EUID"}


def fichiers(racine):
    for d, sous, noms in os.walk(racine):
        sous[:] = [s for s in sous if s not in (".git", "node_modules", "build", "__pycache__", ".deb-cache", ".cache")]
        for n in noms:
            ch = os.path.join(d, n)
            if n.endswith((".sh", ".env", ".service")) or n in ("osmo-banc",):
                yield ch
            elif "." not in n and os.access(ch, os.X_OK):
                try:
                    with open(ch, "rb") as f:
                        if f.read(64).startswith(b"#!") and b"sh" in open(ch, "rb").readline():
                            yield ch
                except OSError:
                    pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gsm", default="/opt/GSM")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                                  "doc", "env-dependances.sqlite"))
    a = ap.parse_args()
    depots = {"osmo-operator": os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
              "qosmo": os.path.join(a.gsm, "qosmo"), "c54x_exe": os.path.join(a.gsm, "c54x_exe")}
    if os.path.exists(a.out):
        os.remove(a.out)
    db = sqlite3.connect(a.out)
    db.executescript("""
        create table usage(nom text, depot text, fichier text, ligne int, genre text, texte text);
        create table dependance(nom text, depend_de text, depot text, fichier text, ligne int);
        create index usage_nom on usage(nom); create index dep_nom on dependance(nom);
    """)
    for depot, racine in depots.items():
        if not os.path.isdir(racine):
            print("absent : %s (%s)" % (depot, racine), file=sys.stderr)
            continue
        for ch in sorted(fichiers(racine)):
            rel = os.path.relpath(ch, racine)
            try:
                with open(ch, encoding="utf-8", errors="replace") as f:
                    lignes = f.readlines()
            except OSError:
                continue
            for i, l in enumerate(lignes, 1):
                code = l.split(" #", 1)[0] if not l.lstrip().startswith("#") else ""
                if not code.strip():
                    continue
                t = code.strip()[:200]
                definies = set()
                for m in DEF.finditer(code):
                    nom, val = m.group(1), m.group(2)
                    if nom in IGNORE:
                        continue
                    definies.add(nom)
                    db.execute("insert into usage values(?,?,?,?,?,?)", (nom, depot, rel, i, "definition", t))
                    for d in set(LECT.findall(val)) - {nom} - IGNORE:
                        db.execute("insert into dependance values(?,?,?,?,?)", (nom, d, depot, rel, i))
                for m in DEFAUT.finditer(code):
                    nom, val = m.group(1), m.group(2)
                    if nom in IGNORE:
                        continue
                    db.execute("insert into usage values(?,?,?,?,?,?)", (nom, depot, rel, i, "defaut", t))
                    for d in set(LECT.findall(val)) - {nom} - IGNORE:
                        db.execute("insert into dependance values(?,?,?,?,?)", (nom, d, depot, rel, i))
                for m in EXPORT.finditer(code):
                    for mot in m.group(1).split():
                        nom = mot.split("=", 1)[0]
                        if re.fullmatch(NOM, nom) and nom not in IGNORE:
                            db.execute("insert into usage values(?,?,?,?,?,?)", (nom, depot, rel, i, "export", t))
                for nom in set(LECT.findall(code)) - definies - IGNORE:
                    db.execute("insert into usage values(?,?,?,?,?,?)", (nom, depot, rel, i, "lecture", t))
    db.executescript("""
        create table variable as
        select nom,
               (select depot from usage u2 where u2.nom = u.nom
                 group by depot order by sum(genre in ('definition','defaut')) desc, count(*) desc limit 1) as depot_proprietaire,
               count(distinct depot) as nb_depots,
               sum(genre in ('definition','defaut')) as definie,
               sum(genre = 'lecture') as lue,
               sum(genre = 'export') as exportee
          from usage u group by nom;
        create view couplage as
        select v.nom, v.depot_proprietaire, group_concat(distinct u.depot) as depots, v.definie, v.lue, v.exportee
          from variable v join usage u on u.nom = v.nom where v.nb_depots > 1 group by v.nom order by v.nom;
        create view dependance_entre_depots as
        select d.nom, v1.depot_proprietaire as depot_nom, d.depend_de, v2.depot_proprietaire as depot_source, d.fichier, d.ligne
          from dependance d join variable v1 on v1.nom = d.nom join variable v2 on v2.nom = d.depend_de
         where v1.depot_proprietaire <> v2.depot_proprietaire;
    """)
    db.commit()
    c = db.cursor()
    print("%s : %d variables, %d usages, %d dependances, %d variables partagees entre depots" % (
        a.out, c.execute("select count(*) from variable").fetchone()[0], c.execute("select count(*) from usage").fetchone()[0],
        c.execute("select count(*) from dependance").fetchone()[0], c.execute("select count(*) from couplage").fetchone()[0]))
    for depot, n in c.execute("select depot_proprietaire, count(*) from variable group by 1 order by 2 desc"):
        print("  %-14s %d variables" % (depot, n))
    db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
