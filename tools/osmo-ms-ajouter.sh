#!/bin/bash
# =============================================================================
# osmo-ms-ajouter.sh - ONE MORE PHONE ON THE NETWORK, like switching one on.
#
# The bench runs (the cell: Calypso instance 1 as the BTS radio, start-native
# --bts). Each call of « ajouter » brings up ONE more emulated C123 next to
# it - its own DSP, QEMU, layer1, osmocom-bb mobile - with ITS OWN SIM, and
# its own air (pont/air.py) between it and the cell: it hears the BCCH on the
# bench's ARFCN, registers, and can call and be called like the first one.
#
#   osmo-ms-ajouter.sh ajouter [--sans-ecran]   the next free phone, its window
#   osmo-ms-ajouter.sh retirer N | tous         switch phone N off (or all of them)
#   osmo-ms-ajouter.sh liste                    N <TAB> IMSI <TAB> MSISDN <TAB> etat
#   osmo-ms-ajouter.sh ecran N                  its window (osmo-c123-gtk)
#   osmo-ms-ajouter.sh lancer X [APP]           MS X (2..5) on ITS socket
#                                               /tmp/osmocom_l2_X, same BTS, same
#                                               ARFCN; APP = mobile (default) |
#                                               ccch_scan | bcch_scan | cell_log
#                                               (start.sh --ms-only X --APP)
#   osmo-ms-ajouter.sh arreter X                stop MS X only
#   osmo-ms-ajouter.sh changer N APP            swap the layer-2/3 program of
#                                               instance N while its chain
#                                               runs (APP as above, or aucune)
#   osmo-ms-ajouter.sh l23 N                    which one runs on instance N
#
# WHO IS WHO. Instances 1-4 belong to the bench (1 the radio, 2 its mobile,
# 3 the second radio, 4 the lone firmware: osmo-firmware-seul, banc-rssi).
# The phones added here are instances 5 and up; phone N is the MS number N of
# the identity plan (tools/osmo-sim.sh): IMSI 001 01 0001 00000N, Ki
# ...dd <N> 01, MSISDN node*100000 + 100 + N - never the identity of another.
# Its subscriber is created in the HLR if it is not there yet.
#
# What it does NOT do: c54x_exe/run.sh is used as it is (INSTANCE=N AIR=1,
# what banc-mobile does for instance 2), nothing of the bench is restarted.
# =============================================================================
set -u
RUN="${OSMO_RUN_SH:-/opt/GSM/c54x_exe/run.sh}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
GABARIT="${OSMO_MS_GABARIT:-/opt/GSM/c54x_exe/mobile_pont.cfg}"
PREMIER="${OSMO_MS_PREMIER:-5}"
DERNIER="${OSMO_MS_DERNIER:-12}"
OP="${OSMO_MS_OP:-1}"

RED='\033[0;31m'; GREEN='\033[0;32m'; CYAN='\033[0;36m'; NC='\033[0m'
_ok()  { echo -e "  ${GREEN}✓${NC} $*"; }
_say() { echo -e "  ${CYAN}→${NC} $*"; }
_err() { echo -e "  ${RED}✗${NC} $*" >&2; }

vivant() {   # vivant N : its DSP runs
    local p; p="$(cat "/tmp/c54x-pont$1/dsp.pid" 2>/dev/null)"
    [ -n "$p" ] && kill -0 "$p" 2>/dev/null
}
node()   {   # as tools/osmo-sim.sh plan_node
    local n="${OSMO_WAN_NODE:-${WAN_NODE_ID:-}}"
    [ -n "$n" ] || n="$(sed -n 's/^PLAN_NODE=//p' /etc/osmocom/radio-plan.env 2>/dev/null | tail -1)"
    case "$n" in [1-9]) ;; *) n=1 ;; esac
    echo "$n"
}
imsi()   { printf '00101%04d%06d' "$OP" "$1"; }
ki()     { printf '00 11 22 33 44 55 66 77 88 99 aa bb cc dd %02x %02x' "$1" "$OP"; }
msisdn() { printf '%d' $(( $(node) * 100000 + OP * 100 + $1 )); }
# THE mobile.cfg OF MS X, WRITTEN HERE: /run/osmo-ms/mobile-X.cfg, the template
# with everything that must differ from one MS to the next, numbered by X:
#   layer2-socket /tmp/osmocom_l2_X   sap-socket /tmp/osmocom_sap_X   /tmp/ms_data_X
#   IMSI ...00000X and its Ki (not for X = 2 with « sim2 »: the bench's own SIM)
# The VTY port is left to c54x_exe/run.sh, which adds 100 * (X - 1) to the
# template's: set here too it would be added twice.
cfg_ms() {   # cfg_ms X [sim-du-banc] -> path of the file
    local x="$1" f="/run/osmo-ms/mobile-$1.cfg"
    install -d -m755 /run/osmo-ms
    sed -e "s#/tmp/osmocom_l2\\b#/tmp/osmocom_l2_$x#" -e "s#/tmp/osmocom_sap\\b#/tmp/osmocom_sap_$x#" \
        -e "s#/tmp/ms_data\\b#/tmp/ms_data_$x#" "$GABARIT" > "$f"
    if [ "${2:-}" != sim-du-banc ]; then
        sed -i -e "s|^\([[:space:]]*\)imsi [0-9]*\$|\1imsi $(imsi "$x")|" \
               -e "s|^\([[:space:]]*\)ki comp128 .*\$|\1ki comp128 $(ki "$x")|" "$f"
    fi
    echo "$f"
}

# instance 1 is the RADIO of the BTS (--bts), not the mobile of the classic bench
radio() { [ -s /tmp/c54x-pont/transceiver.log ] || grep -aq 'BTS MODE' /tmp/c54x-pont/osmocon.log 2>/dev/null; }
cellule() {  # the cell must be on the air: instance 1 alive
    vivant 1 || [ -S /tmp/calypso_dsp.sock ] || pgrep -f 'c54x_exe' >/dev/null 2>&1
}

ajouter() {
    local ecran=1 n="" i cfg
    [ "${1:-}" = --sans-ecran ] && ecran=0
    [ "$(id -u)" = 0 ] || exec sudo -E "$0" ajouter "$@"
    [ -r "$RUN" ] && [ -r "$GABARIT" ] || { _err "banc Calypso absent ($RUN, $GABARIT)"; exit 1; }
    cellule || { _err "le banc ne tourne pas : pas de cellule a rejoindre. Lancer le banc 2G d abord."; exit 1; }
    radio || { _err "BTS classique (pas de Calypso radio) : un telephone de plus n entendrait rien. Demarrer le banc avec --bts (start_ran.sh)."; exit 1; }
    for i in $(seq "$PREMIER" "$DERNIER"); do vivant "$i" || { n="$i"; break; }; done
    [ -n "$n" ] || { _err "tous les telephones ($PREMIER a $DERNIER) sont deja allumes"; exit 1; }
    # its SIM: the template with ITS identity (test-sim: imsi, ki)
    cfg="$(cfg_ms "$n")"
    grep -q "imsi $(imsi "$n")" "$cfg" || { _err "gabarit inattendu ($GABARIT) : pas de ligne « imsi » a remplacer"; exit 1; }
    # its subscriber (nothing if the HLR already knows it)
    bash "$REPO/tools/osmo-sim.sh" hlr --creer --imsi "$(imsi "$n")" --ms "$n" --op "$OP" 2>&1 | sed 's/^/    /' \
        || _say "abonne non cree dans le HLR : le telephone s allumera mais sera refuse par le reseau"
    _say "telephone $n : IMSI $(imsi "$n"), numero $(msisdn "$n") - demarrage..."
    INSTANCE="$n" MODE=dsp AIR=1 OSMO_TRX=0 MOBILE_CFG="$cfg" FIRMWARE_APP= bash "$RUN" \
        || { _err "le telephone $n n a pas demarre (journaux : /tmp/c54x-pont$n)"; exit 1; }
    _ok "telephone $n allume : numero $(msisdn "$n") (journaux /tmp/c54x-pont$n, mobile.log)"
    [ "$ecran" = 1 ] && ecran "$n"
    return 0
}

retirer() {
    local n="${1:-}" i
    [ "$(id -u)" = 0 ] || exec sudo -E "$0" retirer "$@"
    if [ "$n" = tous ]; then
        for i in $(seq "$PREMIER" "$DERNIER"); do [ -d "/tmp/c54x-pont$i" ] && retirer "$i"; done
        return 0
    fi
    [[ "$n" =~ ^[0-9]+$ ]] && [ "$n" -ge "$PREMIER" ] && [ "$n" -le "$DERNIER" ] \
        || { _err "telephone inconnu : ${n:-rien} ($PREMIER a $DERNIER ; les instances 1 a 4 sont celles du banc)"; exit 1; }
    INSTANCE="$n" MODE=dsp AIR=1 OSMO_TRX=0 bash "$RUN" --stop >/dev/null 2>&1
    pkill -f "osmo-c123-gtk.py --instance $n\$" 2>/dev/null
    rm -f "/run/osmo-ms/mobile-$n.cfg"
    _ok "telephone $n eteint"
}

# MS X ON ITS OWN SOCKET (start.sh --ms-only X --mobile | --ccch_scan | ...).
# X is the Calypso instance: its chain (DSP, QEMU, layer1, osmocon) serves
# L1CTL on /tmp/osmocom_l2_X, its air.py links it to the radio of the bench,
# and ONE layer-2/3 program takes the socket: the mobile, or a listener.
#   X = 2  the place of the bench's own mobile (start.sh --ms): its SIM
#   X = 3  the place of the second radio (--ts 2), X = 4 of the lone firmware:
#          refused while that one runs
#   X = 5  free
# The mobile of X >= 3 gets the SIM of MS number X (IMSI ...00000X).
lancer() {
    local x="${1:-}" app="${2:-mobile}" cfg="" role
    [ "$(id -u)" = 0 ] || exec sudo -E "$0" lancer "$@"
    [[ "$x" =~ ^[2-5]$ ]] || { _err "MS X : X de 2 a 5 (1 est la radio du banc, sur /tmp/osmocom_l2) - recu : ${x:-rien}"; exit 1; }
    case "$app" in mobile|ccch_scan|bcch_scan|cell_log) ;; *) _err "programme inconnu : $app (mobile | ccch_scan | bcch_scan | cell_log)"; exit 1 ;; esac
    [ -r "$RUN" ] || { _err "banc Calypso absent ($RUN)"; exit 1; }
    cellule || { _err "le banc ne tourne pas : pas de cellule a ecouter. Lancer le banc 2G d abord."; exit 1; }
    if vivant "$x"; then
        role="$(grep -aq 'BTS MODE' "/tmp/c54x-pont$x/osmocon.log" 2>/dev/null && echo "une radio de la BTS" || echo "deja en marche")"
        _err "l instance $x est $role : « $0 arreter $x » d abord (ou un autre X)"; exit 1
    fi
    if [ "$app" = mobile ] && [ "$x" = 2 ]; then
        cfg="$(cfg_ms 2 sim-du-banc)"
    elif [ "$app" = mobile ]; then
        cfg="$(cfg_ms "$x")"
        bash "$REPO/tools/osmo-sim.sh" hlr --creer --imsi "$(imsi "$x")" --ms "$x" --op "$OP" 2>&1 | sed 's/^/    /' \
            || _say "abonne non cree dans le HLR : le mobile sera refuse par le reseau"
    fi
    # WHICH AIR. --bts: the radio is the Calypso of instance 1, air.py links
    # MS X to it, both ways. CLASSIC BTS (osmo-bts-trx + bridge): instance 1 is
    # the bench's MOBILE, there is no radio ring to listen to; the bridge only
    # copies its DOWNLINK to the BSP of instance 4 (PONT_DSP_COPIES, udp 6762).
    # So there: X = 4 and a listener, nothing else (tried on 2 December: MS 3
    # started, its air relayed 0 burst, bcch_scan stayed at arfcn=-1).
    local air=1
    if ! radio; then
        if [ "$x" = 4 ] && [ "$app" != mobile ]; then
            air=0
            _say "BTS classique : MS 4 en ecoute seule (descendant copie par le pont)"
        else
            _err "BTS classique (pas de Calypso radio) : seule « --ms-only 4 » avec --ccch_scan, --bcch_scan ou --cell_log entend la cellule."
            _err "Pour d autres MS et pour --mobile : demarrer le banc avec --bts (start_ran.sh)."
            exit 1
        fi
    fi
    _say "MS $x : $app sur /tmp/osmocom_l2_$x, meme BTS, meme ARFCN - demarrage..."
    INSTANCE="$x" MODE=dsp AIR="$air" OSMO_TRX=0 FIRMWARE_APP= CALYPSO_L2_CLIENT="$app" L2_SOCK="/tmp/osmocom_l2_$x" \
        ${cfg:+MOBILE_CFG="$cfg"} bash "$RUN" \
        || { _err "MS $x n a pas demarre (journaux : /tmp/c54x-pont$x)"; exit 1; }
    _ok "MS $x : $app en marche sur /tmp/osmocom_l2_$x (journal /tmp/c54x-pont$x/mobile.log)"
}

arreter() {
    local x="${1:-}"
    [ "$(id -u)" = 0 ] || exec sudo -E "$0" arreter "$@"
    [[ "$x" =~ ^[2-5]$ ]] || { _err "arreter X : X de 2 a 5"; exit 1; }
    INSTANCE="$x" MODE=dsp AIR=1 OSMO_TRX=0 L2_SOCK="/tmp/osmocom_l2_$x" bash "$RUN" --stop >/dev/null 2>&1
    rm -f "/run/osmo-ms/mobile-$x.cfg"
    _ok "MS $x arretee ; la radio, le coeur et les autres MS tournent toujours"
}

# THE LAYER 2/3 OF AN INSTANCE, SWAPPED LIVE. The chain (DSP, QEMU, layer1,
# osmocon) keeps running and keeps its socket; only the program holding the
# socket is replaced - one client at a time, they would fight over it. Needs a
# layer1 firmware on that instance (a lone rssi or hello_world speaks no L1CTL).
l23() {   # what holds the socket of instance N
    local d="/tmp/c54x-pont$([ "$1" = 1 ] || echo "$1")" p
    p="$(cat "$d/mobile.pid" 2>/dev/null)"
    if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then
        basename "$(tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null | awk '{for(i=1;i<=NF;i++) if ($i !~ /^(stdbuf|-oL|-eL|chrt|taskset|-f|-c|[0-9]+)$/) {print $i; exit}}')" 2>/dev/null || echo inconnu
    else
        echo aucune
    fi
}

changer() {
    local n="${1:-}" app="${2:-}" d p cfg=""
    [ "$(id -u)" = 0 ] || exec sudo -E "$0" changer "$@"
    [[ "$n" =~ ^[0-9]+$ ]] && [ "$n" -ge 2 ] && [ "$n" -le 16 ] || { _err "changer N APP : N de 2 a 16"; exit 1; }
    case "$app" in mobile|ccch_scan|bcch_scan|cell_log|aucune) ;; *) _err "programme inconnu : ${app:-rien} (mobile | ccch_scan | bcch_scan | cell_log | aucune)"; exit 1 ;; esac
    vivant "$n" || { _err "l instance $n ne tourne pas"; exit 1; }
    d="/tmp/c54x-pont$n"
    grep -aq 'BTS MODE' "$d/osmocon.log" 2>/dev/null && { _err "l instance $n est une radio de la BTS : pas de couche 2/3 a y mettre"; exit 1; }
    [ -S "/tmp/osmocom_l2_$n" ] || { _err "pas de socket /tmp/osmocom_l2_$n : ce firmware ne parle pas L1CTL (il faut un layer1)"; exit 1; }
    p="$(cat "$d/mobile.pid" 2>/dev/null)"
    if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then
        kill "$p" 2>/dev/null; sleep 1; kill -9 "$p" 2>/dev/null
        _say "instance $n : couche 2/3 precedente arretee"
    fi
    rm -f "$d/mobile.pid"
    [ "$app" = aucune ] && { _ok "instance $n : plus de couche 2/3 (le socket est libre)"; return 0; }
    if [ "$app" = mobile ]; then
        cfg="/run/osmo-ms/mobile-$n.cfg"
        if [ ! -s "$cfg" ] && [ "$n" = 2 ]; then
            cfg="$(cfg_ms 2 sim-du-banc)"
        elif [ ! -s "$cfg" ]; then
            cfg="$(cfg_ms "$n")"
            bash "$REPO/tools/osmo-sim.sh" hlr --creer --imsi "$(imsi "$n")" --ms "$n" --op "$OP" 2>&1 | sed 's/^/    /' || true
        fi
        [ -s "$cfg" ] || cfg=""
    fi
    INSTANCE="$n" MODE=dsp OSMO_TRX=0 FIRMWARE_APP= CALYPSO_L2_CLIENT="$app" L2_SOCK="/tmp/osmocom_l2_$n" \
        ${cfg:+MOBILE_CFG="$cfg"} bash "$RUN" --step 4 \
        || { _err "instance $n : $app n a pas demarre (voir $d/mobile.log)"; exit 1; }
    _ok "instance $n : $app tient maintenant /tmp/osmocom_l2_$n"
}

liste() {
    local i
    for i in $(seq "$PREMIER" "$DERNIER"); do
        vivant "$i" && printf '%s\t%s\t%s\t%s\n' "$i" "$(imsi "$i")" "$(msisdn "$i")" allume
    done
    return 0
}

ecran() {   # the window, as the user of the desktop when started through sudo
    local n="$1" u="${SUDO_USER:-}"
    [ -n "${DISPLAY:-}" ] || { _say "pas d ecran ici : osmo-c123-gtk.py --instance $n"; return 0; }
    if [ -n "$u" ] && [ "$u" != root ]; then
        sudo -u "$u" env DISPLAY="$DISPLAY" XAUTHORITY="${XAUTHORITY:-}" setsid /usr/bin/python3 "$REPO/tools/osmo-c123-gtk.py" --instance "$n" >/dev/null 2>&1 &
    else
        setsid /usr/bin/python3 "$REPO/tools/osmo-c123-gtk.py" --instance "$n" >/dev/null 2>&1 &
    fi
}

case "${1:-}" in
    ajouter) shift; ajouter "$@" ;;
    retirer) shift; retirer "$@" ;;
    liste)   liste ;;
    lancer)  shift; lancer "$@" ;;
    arreter) shift; arreter "$@" ;;
    changer) shift; changer "$@" ;;
    cfg)     [[ "${2:-}" =~ ^[0-9]+$ ]] || { _err "cfg X"; exit 1; }
             [ "$(id -u)" = 0 ] || exec sudo -E "$0" cfg "$2"
             f="$(cfg_ms "$2" "$([ "$2" = 2 ] && echo sim-du-banc)")"; echo "$f"
             grep -nE 'layer2-socket|sap-socket|ms_data|^ *imsi |bind 127' "$f" ;;
    l23)     [[ "${2:-}" =~ ^[0-9]+$ ]] || { _err "l23 N"; exit 1; }; l23 "$2" ;;
    ecran)   [[ "${2:-}" =~ ^[0-9]+$ ]] || { _err "ecran N"; exit 1; }; ecran "$2" ;;
    *) sed -n '11,24p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
