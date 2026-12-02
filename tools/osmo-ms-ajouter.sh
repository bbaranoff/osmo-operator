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
cellule() {  # the cell must be on the air: instance 1 alive
    vivant 1 || [ -S /tmp/calypso_dsp.sock ] || pgrep -f 'c54x_exe' >/dev/null 2>&1
}

ajouter() {
    local ecran=1 n="" i cfg
    [ "${1:-}" = --sans-ecran ] && ecran=0
    [ "$(id -u)" = 0 ] || exec sudo -E "$0" ajouter "$@"
    [ -r "$RUN" ] && [ -r "$GABARIT" ] || { _err "banc Calypso absent ($RUN, $GABARIT)"; exit 1; }
    cellule || { _err "le banc ne tourne pas : pas de cellule a rejoindre. Lancer le banc 2G d abord."; exit 1; }
    for i in $(seq "$PREMIER" "$DERNIER"); do vivant "$i" || { n="$i"; break; }; done
    [ -n "$n" ] || { _err "tous les telephones ($PREMIER a $DERNIER) sont deja allumes"; exit 1; }
    # its SIM: the template with ITS identity (test-sim: imsi, ki)
    install -d -m755 /run/osmo-ms
    cfg="/run/osmo-ms/mobile-$n.cfg"
    sed -e "s|^\([[:space:]]*\)imsi [0-9]*\$|\1imsi $(imsi "$n")|" \
        -e "s|^\([[:space:]]*\)ki comp128 .*\$|\1ki comp128 $(ki "$n")|" "$GABARIT" > "$cfg"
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
    ecran)   [[ "${2:-}" =~ ^[0-9]+$ ]] || { _err "ecran N"; exit 1; }; ecran "$2" ;;
    *) sed -n '11,14p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
