#!/usr/bin/env python3
# The TEMPLATES of the web page (web/, served by tools/osmo-reglages.py):
#
#   globals.conf.example          network settings of globals.conf + LAUNCHER variables
#                                 (start.sh, startup_scripts/*.sh): global to the chain
#   instances/instance.env.example  DSP BENCH variables (c54x_exe/run.sh): ONE VALUE PER
#                                 Calypso INSTANCE (1 = BTS/TRX or MS on the bridge,
#                                 2 = QEMU MS over the air, 3 = TRX TS1), written by the
#                                 page in instances/instance-N.env and read by run.sh
#   python3 tools/globals-complet.py            # (re)generates both templates
#   python3 tools/globals-complet.py --voir     # prints them without writing anything
#
# Each variable carries its default as a comment (file:line) and, when the scripts
# compare it to fixed values (0/1, dsp/grgsm, ...), a "choix : a | b | c" line: the page
# turns it into a drop-down menu. EMPTY value = script default. globals.conf is sourced
# with `set -a` after option parsing (03-affichage.sh): a variable already set and
# non-empty (command line) keeps its value; the page writes launcher variables left
# empty as comments (exported empty, they would break the launch).
# Excluded: the launcher internal state (C_*, *_CHOISI, computed paths), variables
# read without a colon (${VAR-x}: empty and absent differ). For run.sh, only the
# variables it renormalises itself (VAR="${VAR:-x}", export included): an empty value
# never reaches the C.

import argparse, glob, os, re, shutil, time

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# [2026-12-06] globals.conf (and its .example) live in the operator repository, next to generate_configs.sh
OPERATOR = os.environ.get("OPERATOR_ROOT") or os.path.join(os.environ.get("GSM_ROOT", "/opt/GSM"), "operator")
GLOBALS = os.path.join(OPERATOR, "globals.conf")
EXEMPLE = GLOBALS + ".example"
INSTANCES = os.path.join(RACINE, "instances")
EXEMPLE_INST = os.path.join(INSTANCES, "instance.env.example")
RUN_DSP = "/opt/GSM/c54x_exe/run.sh"
DEBUT = "# >>> VARIABLES DU LANCEUR : bloc genere par tools/globals-complet.py (ne pas editer les marqueurs) >>>"
FIN = "# <<< FIN DES VARIABLES DU LANCEUR <<<"

INTERNES = {"RUNTIME_ENV", "OQC_ROOT", "NITB_TREE", "RAND", "NODE_ID_SRC", "GEN_CONF_OUT", "SAP_FILE",
            "SOFTSIM_KI", "HUB_IP", "NO_COLOR", "RUN_SH", "HERE", "RUNDIR", "INSTANCE", "CALYPSO_NS"}
# choices by hand (the scripts do not compare all of them to fixed values)
CHOIX = {
    "BAND": "GSM900 | DCS1800 | PCS1900 | GSM850",
    "ENCRYPTION": "a5 0 | a5 1 | a5 3 | a5 0 1 | a5 0 1 3",
    "SIM_ALGO": "comp128 | comp128v2 | comp128v3 | xor | milenage",
    "CALYPSO_PROFILE": "faketrx-qemu | faketrx | qemu | noproc",
    "MODE": "dsp | grgsm",
    "OSMO_TRX_TS": "1 | 2 | 2/1",
    "SAP_TYPE": "auto | pcsc | softsim",
}
DEFAUT = re.compile(r'\$\{([A-Z][A-Z0-9_]*):([-=])')
RENORMALISE = re.compile(r'^\s*(?:export\s+)?([A-Z][A-Z0-9_]*)="?\$\{\1:-')


def defaut_apres(ligne, i):
    """The default text of a ${VAR:-...} from index i, with balanced braces."""
    prof, j = 1, i
    while j < len(ligne) and prof:
        if ligne[j] == "{":
            prof += 1
        elif ligne[j] == "}":
            prof -= 1
        j += 1
    return ligne[i:j - 1]


def extraire(fichier, seulement_renormalisees=False):
    vus = {}
    for n, l in enumerate(open(fichier, encoding="utf-8", errors="replace").read().split("\n"), 1):
        if l.lstrip().startswith("#"):
            continue
        m_r = RENORMALISE.match(l)
        if seulement_renormalisees and not m_r:
            continue
        for m in DEFAUT.finditer(l):
            v = m.group(1)
            if seulement_renormalisees and v != m_r.group(1):
                continue
            if v not in vus:
                vus[v] = (defaut_apres(l, m.end()), n)
    return vus


def sans_deux_points(fichiers):
    r = set()
    for f in fichiers:
        r |= set(re.findall(r'\$\{([A-Z][A-Z0-9_]*)[-=]', open(f, encoding="utf-8", errors="replace").read()))
    return r


def choix_auto(textes):
    """The fixed values the scripts compare each variable to: [ "$VAR" = 1 ], != "off"..."""
    comp = {}
    pat = re.compile(r'\$\{?([A-Z][A-Z0-9_]*)(?::-[^}]*)?\}?"?\s*(?:=|==|!=)\s*"?([A-Za-z0-9_./-]+)"?')
    for t in textes:
        for l in t.split("\n"):
            if l.lstrip().startswith("#"):
                continue
            for m in pat.finditer(l):
                comp.setdefault(m.group(1), []).append(m.group(2))
    return comp


def choix_de(var, defaut, comp):
    if var in CHOIX:
        return CHOIX[var]
    vals = []
    for v in comp.get(var, []):
        if v not in vals:
            vals.append(v)
    if defaut in ("0", "1") and all(v in ("0", "1") for v in vals):
        return "0 | 1"
    if len(vals) >= 2 and all(len(v) <= 24 for v in vals):
        if defaut and defaut not in vals and re.match(r'^[A-Za-z0-9_./-]+$', defaut):
            vals.insert(0, defaut)
        return " | ".join(vals)
    return ""


def titre(nom):
    return "# ── %s %s" % (nom, "─" * max(3, 58 - len(nom)))


def bloc_variables(sources, exclues, comp, ligne_var):
    deja, lignes, n = set(), [], 0
    for f, renorm in sources:
        vars_f = extraire(f, renorm)
        garde = [(v, d, l) for v, (d, l) in vars_f.items()
                 if v not in exclues and v not in deja and not v.startswith("C_") and not v.endswith("_CHOISI")]
        if not garde:
            continue
        nom = os.path.relpath(f, RACINE) if f.startswith(RACINE) else f
        lignes += ["", titre(nom), ""]
        for v, d, l in garde:
            deja.add(v)
            d = d.replace("\n", " ")
            lignes.append("# defaut : %s   (%s:%d)" % (d if d else "(vide)", os.path.basename(f), l))
            c = choix_de(v, d, comp)
            if c:
                lignes.append("# choix : %s" % c)
            lignes.append(ligne_var(v))
            n += 1
    return lignes, n


def tete_globals():
    texte = open(GLOBALS, encoding="utf-8").read()
    if DEBUT in texte and FIN in texte:
        tete, reste = texte.split(DEBUT, 1)
        queue = reste.split(FIN, 1)[1]
    else:
        tete, queue = texte, ""
            # does the template carry the network settings EMPTY of value? No: the lines are
            # kept as they are, the choices are added by hand; the page reads globals.conf.
    sortie = []
    for l in tete.rstrip("\n").split("\n"):
        m = re.match(r"^([A-Z_][A-Z0-9_]*)=", l)
        if m and m.group(1) in CHOIX and (not sortie or not sortie[-1].startswith("# choix :")):
            sortie.append("# choix : " + CHOIX[m.group(1)])
        sortie.append(l)
    declarees = set(re.findall(r"^([A-Z_][A-Z0-9_]*)=", tete + queue, re.M))
    return "\n".join(sortie), queue.strip("\n"), declarees


def generer():
    modules = [os.path.join(RACINE, "start.sh")] + sorted(glob.glob(os.path.join(RACINE, "startup_scripts", "*.sh")))
    textes = [open(f, encoding="utf-8", errors="replace").read() for f in modules + [RUN_DSP] if os.path.exists(f)]
    comp = choix_auto(textes)
    tete, queue, declarees = tete_globals()
    exclues = sans_deux_points(modules + [RUN_DSP]) | INTERNES | declarees
    lignes, n = bloc_variables([(m, False) for m in modules], exclues, comp, lambda v: '%s=""' % v)
    corps = [DEBUT, "#", "#  Valeur VIDE = defaut du script (en commentaire). Regenerer : python3 tools/globals-complet.py", "#"] + lignes + ["", FIN]
    globals_txt = tete + "\n\n" + "\n".join(corps) + ("\n\n" + queue if queue else "") + "\n"

    inst_tete = [
        "# instances/instance.env.example — patron des reglages PAR INSTANCE Calypso (c54x_exe/run.sh).",
        "# Genere par tools/globals-complet.py ; la page web (tools/osmo-reglages.py) ecrit instance-N.env :",
        "#   1 = la radio de la BTS (TRX Calypso, --bts) ou le mobile sur le pont (--bts-classique)",
        "#   2 = le mobile QEMU par l air (--bts --ms, --ms-magnetite)",
        "#   3 = le 2e TRX Calypso, TS1 (--ts 2)",
        "# run.sh lit instances/instance-$INSTANCE.env au demarrage, sous la forme : \"${VAR:=valeur}\" :",
        "# l environnement (start-native.sh, ligne de commande) garde la priorite, la valeur du fichier vient",
        "# ensuite, puis le defaut de run.sh. Valeur VIDE = defaut.",
    ]
    lignes_i, n_i = bloc_variables([(RUN_DSP, True)], sans_deux_points([RUN_DSP]) | INTERNES, comp, lambda v: '%s=""' % v)
    inst_txt = "\n".join(inst_tete + lignes_i) + "\n"
    return globals_txt, n, inst_txt, n_i


if __name__ == "__main__":
    a = argparse.ArgumentParser(description="patrons de la page de reglages")
    a.add_argument("--voir", action="store_true")
    o = a.parse_args()
    g, n, i, n_i = generer()
    if o.voir:
        print(g)
        print(i)
    else:
        for chemin, texte in ((EXEMPLE, g), (EXEMPLE_INST, i)):
            os.makedirs(os.path.dirname(chemin), exist_ok=True)
            if os.path.exists(chemin):
                shutil.copy2(chemin, chemin + ".bak-" + time.strftime("%Y%m%d-%H%M%S"))
            open(chemin, "w", encoding="utf-8").write(texte)
        print("globals.conf.example : %d variables du lanceur ; instances/instance.env.example : %d variables de run.sh" % (n, n_i))
