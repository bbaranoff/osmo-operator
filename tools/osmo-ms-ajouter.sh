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
#   osmo-ms-ajouter.sh ajouter [--sans-ecran] [--firmware FW] [--bts 0|1]
#                                               the next free phone, its window
#   osmo-ms-ajouter.sh retirer N | tous         switch phone N off (or all of them)
#   osmo-ms-ajouter.sh liste                    N <TAB> IMSI <TAB> MSISDN <TAB> etat
#   osmo-ms-ajouter.sh ecran N                  its window (osmo-c123-gtk)
#   osmo-ms-ajouter.sh lancer X [APP]           MS X (2..6) on ITS socket
#                                               /tmp/osmocom_l2_X, same BTS, same
#                                               ARFCN; APP = mobile (default) |
#                                               ccch_scan | bcch_scan | cell_log
#                                               (start.sh --ms-only X --APP)
#                                               [L1] = qemu (default) | faketrx
#                                               | virtphy : the layer 1 under it
#                                               (start.sh --ms-only X --APP --L1)
#                                               [VOC] = rom (default) | gapk : the
#                                               vocoder of a QEMU mobile (DSP ROM, or
#                                               gapk on the host)
#                                               [FW] = the layer1 firmware of a QEMU
#                                               MS: MODEL/layer1.highram*.elf under
#                                               $GSM_ROOT/firmware/board (or a path);
#                                               none = the one of c54x_exe/run.sh
#   osmo-ms-ajouter.sh arreter X                stop MS X only
#   osmo-ms-ajouter.sh l1 N                     qemu | faketrx | virtphy | arret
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
# IMSI, Ki, VTY port, ARFCN of each BTS and the writing of the mobile configs: lib/ms-cfg.sh
# shellcheck source=/opt/GSM/operator/lib/ms-cfg.sh
. "${OPERATOR_ROOT:-${GSM_ROOT:-/opt/GSM}/operator}/lib/ms-cfg.sh"
export MS_OP_ID="$OP"
imsi()   { ms_imsi "$1"; }
msisdn() { printf '%d' $(( $(node) * 100000 + OP * 100 + $1 )); }
# THE mobile.cfg OF MS X, WRITTEN HERE: /run/osmo-ms/mobile-X.cfg, the template
# with everything that must differ from one MS to the next, numbered by X:
#   layer2-socket /tmp/osmocom_l2_X   sap-socket /tmp/osmocom_sap_X   /tmp/ms_data_X
#   IMSI ...00000X and its Ki (not for X = 2 with « sim2 »: the bench's own SIM)
#   audio: the plain ALSA speaker and microphone (alsa-output-dev default,
#   alsa-input-dev default) - not the bench's gsm_out / gsm_in, which belong
#   to its first mobile (OSMO_MS_ALSA_OUT / OSMO_MS_ALSA_IN for other devices)
# The VTY port is left to c54x_exe/run.sh, which adds 100 * (X - 1) to the
# template's: set here too it would be added twice.
cfg_ms() {   # cfg_ms X [sim-du-banc] -> path of the file
    local x="$1" f="/run/osmo-ms/mobile-$1.cfg"
    install -d -m755 /run/osmo-ms
    local sim=("imsi=$(ms_imsi "$x")" "ki=$(ms_ki "$x")")
    [ "${2:-}" = sim-du-banc ] && sim=()
    ms_cfg_copier "$GABARIT" "$f" "l2=/tmp/osmocom_l2_$x" "sap=/tmp/osmocom_sap_$x" "data=/tmp/ms_data_$x" \
        "alsa_out=${OSMO_MS_ALSA_OUT:-default}" "alsa_in=${OSMO_MS_ALSA_IN:-default}" "${sim[@]}" >&2 || return 1
    echo "$f"
}

# THE FIRMWARE OF A QEMU MS (lancer X APP qemu VOC FW, ajouter --firmware FW): any layer1 that
# osmocon can romload (*.highram*.elf with its .bin), of any board of $BOARDS. Only a layer1
# serves L1CTL: another application has no layer 2/3 to carry (tools/osmo-firmware-seul.sh runs
# those alone). The screen and the keypad wiring of the board go with it, as for a lone firmware.
# The mark $RUNDIR/firmware-ms ("model file") tells the Mobile tab what was loaded.
BOARDS="${FIRMWARE_BOARDS:-${GSM_ROOT:-/opt/GSM}/firmware/board}"
FW_ENV=(); FW_ELF=""; FW_NOM=""
firmware() {   # firmware [MODEL/FILE.elf | /path/FILE.elf] -> FW_ENV, FW_ELF, FW_NOM
    local f="${1:-}" m
    FW_ENV=(); FW_ELF=""; FW_NOM=""
    [ -n "$f" ] || return 0
    case "$f" in /*) ;; *) f="$BOARDS/$f" ;; esac
    case "${f##*/}" in
        layer1.highram.elf|layer1.highram.*.elf) ;;
        layer1.*) _err "firmware ${f##*/} : le banc ne charge que les .highram (romload du Calypso)"; return 1 ;;
        *) _err "firmware ${f##*/} : pas un layer1, il ne parle pas L1CTL (le lancer seul : tools/osmo-firmware-seul.sh)"; return 1 ;;
    esac
    [ -r "$f" ] || { _err "firmware absent : $f"; return 1; }
    [ -r "${f%.elf}.bin" ] || { _err "image ${f%.elf}.bin absente a cote du .elf (osmocon charge le .bin)"; return 1; }
    m="$(basename "$(dirname "$f")")"
    FW_ELF="$f"; FW_NOM="$m ${f##*/}"
    FW_ENV=("FIRMWARE_ELF=$f" "FIRMWARE_BIN=${f%.elf}.bin")
    case "$m" in                                  # the panel of the board (qosmo calypso_uwire.c)
        compal_e86)    FW_ENV+=("CALYPSO_LCD=c139") ;;
        compal_e99)    FW_ENV+=("CALYPSO_LCD=ssd1783") ;;
        se_j100)       FW_ENV+=("CALYPSO_LCD=ssd1963") ;;
        pirelli_dpl10) FW_ENV+=("CALYPSO_LCD=s6b33b1x" "CALYPSO_CLAVIER=pirelli") ;;
        se_k2xx)       FW_ENV+=("CALYPSO_LCD=k2xx" "CALYPSO_CLAVIER=se_k2xx") ;;
    esac
}
elf_de() {   # elf_de X : the ELF the QEMU of instance X was given (-kernel)
    local p; p="$(cat "/tmp/c54x-pont$1/qemu.pid" 2>/dev/null)"
    [ -n "$p" ] && tr '\0' '\n' < "/proc/$p/cmdline" 2>/dev/null | grep -A1 -x -e -kernel | tail -n 1
}
marquer() {  # marquer X : what was loaded there, for the Mobile tab
    rm -f "/tmp/c54x-pont$1/firmware-seul" "/tmp/c54x-pont$1/firmware-ms"
    [ -z "$FW_NOM" ] || echo "$FW_NOM" > "/tmp/c54x-pont$1/firmware-ms"
}

# THE LAYER 1 UNDER MS X, ONE CHOICE PER MS (lancer X APP L1). Whatever it is,
# it serves L1CTL on the SAME socket /tmp/osmocom_l2_X, so the layer 2/3 on
# top is launched and swapped the same way:
#   qemu     the emulated Calypso, instance X (DSP, QEMU, layer1 firmware,
#            osmocon) and its air.py to the Calypso radio: the bench's cell,
#            needs --bts. c54x_exe/run.sh does it.
#   faketrx  trxcon on a slot of the side-car fake_trx: the cell of BTS#1
#            (ARFCN PLAN_ARFCN_BTS1). fake_trx only has the slots it was
#            STARTED with: the bench must run with --sidecar and
#            FLOTTE_FAKETRX >= X-1 (slot X-1, port 6900 + 10*(X-2)); the fleet
#            mobile of scripts/ms-flotte.sh sitting on that slot is replaced.
#   virtphy  virtphy on the virtual cell (osmo-bts-virtual, BTS 2 of the BSC,
#            Um as GSMTAP multicast on lo: scripts/egprs-dsp.sh), started here
#            if it does not run. Needs nothing of the radio chain.
# faketrx / virtphy run as transient units osmo-ms-l1-X and osmo-ms-l23-X
# (journalctl -u), and /run/osmo-ms/ms-X.env remembers L1= and APP=.
l1_de() {   # l1_de X : faketrx | virtphy while its unit runs, else nothing (= qemu)
    local v; v="$(sed -n 's/^L1=//p' "/run/osmo-ms/ms-$1.env" 2>/dev/null)"
    case "$v" in faketrx|virtphy) systemctl is-active --quiet "osmo-ms-l1-$1" && echo "$v" ;; esac
}
unite() {   # unite NAME cmd... : (re)start a transient unit
    local u="$1"; shift
    systemctl stop "$u" >/dev/null 2>&1; systemctl reset-failed "$u" >/dev/null 2>&1
    systemd-run --quiet --unit="$u" --collect -p KillMode=control-group -p SyslogIdentifier="$u" "$@" \
        || { _err "systemd-run $u"; return 1; }
}
noter() { install -d -m755 /run/osmo-ms; printf 'L1=%s\nAPP=%s\n' "$2" "$3" > "/run/osmo-ms/ms-$1.env"; }
arfcn_de() {   # the ARFCN of the cell a layer 1 hears
    case "$1" in
        faketrx) ms_bts_arfcn 1 2>/dev/null ;;
        virtphy) awk '/^ bts 2$/{b=1} b && $1=="arfcn"{print $2; exit}' /etc/osmocom/osmo-bsc.cfg 2>/dev/null ;;
        *)       ms_bts_arfcn 2>/dev/null ;;
    esac
}
l1_lancer() {   # l1_lancer X faketrx|virtphy : the layer 1, its socket up
    local x="$1" l1="$2" sock="/tmp/osmocom_l2_$1" k port i
    rm -f "$sock"
    if [ "$l1" = faketrx ]; then
        k=$((x - 1)); port=$(( ${FLOTTE_FAKETRX_PORT0:-6900} + 10 * (k - 1) ))
        pgrep -f 'trx_toolkit/fake_trx.py' >/dev/null \
            || { _err "fake_trx ne tourne pas : demarrer le banc avec --sidecar (il est eteint par defaut)"; return 1; }
        pgrep -af 'trx_toolkit/fake_trx.py' | grep -q -- ":$port\\b" \
            || { _err "fake_trx n a pas d emplacement pour la MS $x (port $port) : demarrer le banc avec --sidecar et FLOTTE_FAKETRX=$k au moins"; return 1; }
        systemctl stop "osmo-flotte-mobile-faketrx-$k" "osmo-flotte-trxcon-$k" >/dev/null 2>&1
        unite "osmo-ms-l1-$x" "$(command -v trxcon || echo /usr/local/bin/trxcon)" -i 127.0.0.1 -b 127.0.0.1 -p "$port" -s "$sock" -C 1 -F 100 || return 1
    else
        bash "${C54X_ROOT:-/opt/GSM/c54x_exe}/scripts/egprs-dsp.sh" check >/dev/null 2>&1 || true
        grep -q '^ bts 2$' /etc/osmocom/osmo-bsc.cfg 2>/dev/null \
            || { _err "pas de cellule virtuelle (BTS 2 absente de osmo-bsc.cfg : scripts/egprs-dsp.sh check)"; return 1; }
        systemctl is-active --quiet osmo-bts-virtual-gprs \
            || unite osmo-bts-virtual-gprs osmo-bts-virtual -c /etc/osmocom/osmo-bts-virtual-gprs.cfg || return 1
        unite "osmo-ms-l1-$x" "$(command -v virtphy || echo /usr/local/bin/virtphy)" -s "$sock" -D lo || return 1
    fi
    for i in 1 2 3 4 5 6 7 8 9 10; do [ -S "$sock" ] && break; sleep 1; done
    [ -S "$sock" ] || { _err "MS $x : la couche 1 $l1 n a pas ouvert $sock (journalctl -u osmo-ms-l1-$x)"; return 1; }
    noter "$x" "$l1" aucune
    _ok "MS $x : couche 1 $l1 sur $sock"
}
l23_hors_qemu() {   # l23_hors_qemu X APP : the layer 2/3 over a faketrx / virtphy layer 1
    local x="$1" app="$2" l1 sock="/tmp/osmocom_l2_$1" bin cfg a
    l1="$(l1_de "$x")"; a="$(arfcn_de "$l1")"
    bin="$(command -v "$app" || echo "/usr/local/bin/$app")"
    [ -x "$bin" ] || { _err "$app absent ($bin)"; return 1; }
    case "$app" in
        mobile)   # its own SIM, its sockets, its VTY port; no « stick »: not the bench's ARFCN
            cfg="$(cfg_ms "$x")"
            ms_cfg_ecrire "$cfg" stick=aucun "vty=$(ms_vty "$x")" || return 1
            bash "$REPO/tools/osmo-sim.sh" hlr --creer --imsi "$(imsi "$x")" --ms "$x" --op "$OP" 2>&1 | sed 's/^/    /' || true
            unite "osmo-ms-l23-$x" "$bin" -c "$cfg" ;;
        ccch_scan) "$bin" -h 2>&1 | grep -q -- '--arfcn' || a=""     # a build without the option would refuse -a
                   unite "osmo-ms-l23-$x" "$bin" -s "$sock" -i 127.0.0.1 ${a:+-a "$a"} ;;
        bcch_scan) unite "osmo-ms-l23-$x" "$bin" -s "$sock" -i 127.0.0.1 ${a:+-a "$a"} -v "$(ms_vty "$x")" ;;
        cell_log)  unite "osmo-ms-l23-$x" "$bin" -s "$sock" -i 127.0.0.1 -l "/run/osmo-ms/cell_log-$x.txt" -n ;;
    esac || return 1
    sleep 2
    systemctl is-active --quiet "osmo-ms-l23-$x" || { _err "MS $x : $app s est arrete (journalctl -u osmo-ms-l23-$x)"; return 1; }
    noter "$x" "$l1" "$app"
    _ok "MS $x : $app sur $sock (couche 1 $l1${a:+, ARFCN $a}) - journal : journalctl -u osmo-ms-l23-$x"
}

# instance 1 is the RADIO of the BTS (--bts), not the mobile of the classic bench
radio() { [ -s /tmp/c54x-pont/transceiver.log ] || grep -aq 'BTS MODE' /tmp/c54x-pont/osmocon.log 2>/dev/null; }
cellule() {  # the cell must be on the air: instance 1 alive
    vivant 1 || [ -S /tmp/calypso_dsp.sock ] || pgrep -f 'c54x_exe' >/dev/null 2>&1
}

ajouter() {
    local ecran=1 n="" i cfg fw=""
    [ "$(id -u)" = 0 ] || exec sudo -E "$0" ajouter "$@"
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --sans-ecran) ecran=0 ;;
            --firmware)   fw="${2:-}"; shift ;;
            --bts)        case "${2:-}" in 0|1) export MS_BTS="$2" ;; *) _err "--bts 0 (BTS principale) ou 1 (side-car)"; exit 1 ;; esac; shift ;;
            *) _err "ajouter : option inconnue $1 (--sans-ecran | --firmware MODELE/FICHIER.elf | --bts 0|1)"; exit 1 ;;
        esac
        shift
    done
    firmware "$fw" || exit 1
    [ -r "$RUN" ] && [ -r "$GABARIT" ] || { _err "banc Calypso absent ($RUN, $GABARIT)"; exit 1; }
    cellule || { _err "le banc ne tourne pas : pas de cellule a rejoindre. Lancer le banc 2G d abord."; exit 1; }
    radio || { _err "BTS classique (pas de Calypso radio) : un telephone de plus n entendrait rien. Demarrer le banc avec --bts (start_ran.sh)."; exit 1; }
    for i in $(seq "$PREMIER" "$DERNIER"); do vivant "$i" || { n="$i"; break; }; done
    [ -n "$n" ] || { _err "tous les telephones ($PREMIER a $DERNIER) sont deja allumes"; exit 1; }
    # its SIM: the template with ITS identity (test-sim: imsi, ki)
    cfg="$(cfg_ms "$n")"
    grep -q "imsi $(imsi "$n")" "$cfg" || { _err "gabarit inattendu ($GABARIT) : pas de ligne « imsi » a remplacer"; exit 1; }
    # its subscriber (nothing if the HLR already knows it)
    bash "$REPO/tools/osmo-sim.sh" hlr --creer --imsi "$(imsi "$n")" --ms "$n" --op "$OP" 2>&1 | sed 's/^/    /'
        [ "${PIPESTATUS[0]}" = 0 ] \
        || _say "abonne non cree ou clef (Ki) non mise dans le HLR : le telephone s allumera mais sera refuse par le reseau"
    _say "telephone $n : IMSI $(imsi "$n"), numero $(msisdn "$n")${FW_NOM:+, firmware $FW_NOM} - demarrage..."
    rm -f "/tmp/c54x-pont$n/firmware-seul"    # a phone of the Mobile tab, not a lone firmware (run.sh --stop)
    env ${FW_ENV[@]+"${FW_ENV[@]}"} INSTANCE="$n" MODE=dsp AIR=1 OSMO_TRX=0 MOBILE_CFG="$cfg" FIRMWARE_APP= bash "$RUN" \
        || { _err "le telephone $n n a pas demarre (journaux : /tmp/c54x-pont$n)"; exit 1; }
    marquer "$n"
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
    rm -f "/tmp/c54x-pont$n/firmware-ms"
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
# THE VOCODER OF A QEMU MS (4th argument of lancer, 3rd of changer): rom = the DSP ROM vocodes
# through the modelled voice port (run.sh's default profile); gapk = the host vocodes, the mobile
# keeps its `io-handler gapk` block and the voice port stays closed. Only the mobile speaks.
vocodeur_env() {   # vocodeur_env rom|gapk -> VAR=value words for run.sh
    case "${1:-rom}" in
        gapk) echo "BANC_VOCODEUR=hote CALYPSO_VSP=0 PONT_UL_RAW_TCH=0" ;;
        rom)  echo "BANC_VOCODEUR=rom" ;;
        *)    return 1 ;;
    esac
}

lancer() {
    local x="${1:-}" app="${2:-mobile}" cfg="" role voc="${4:-rom}"
    vocodeur_env "$voc" >/dev/null || { _err "vocodeur inconnu : $voc (rom | gapk)"; exit 1; }
    [ "$(id -u)" = 0 ] || exec sudo -E "$0" lancer "$@"
    [[ "$x" =~ ^[2-6]$ ]] || { _err "MS X : X de 2 a 6 (1 est la radio du banc, sur /tmp/osmocom_l2) - recu : ${x:-rien}"; exit 1; }
    case "$app" in mobile|ccch_scan|bcch_scan|cell_log) ;; *) _err "programme inconnu : $app (mobile | ccch_scan | bcch_scan | cell_log)"; exit 1 ;; esac
    local l1="${3:-qemu}" cur
    case "$l1" in qemu|faketrx|virtphy) ;; *) _err "couche 1 inconnue : $l1 (qemu | faketrx | virtphy)"; exit 1 ;; esac
    [ "$l1" = qemu ] || [ -z "${5:-}" ] || _say "MS $x : firmware ${5} ignore, la couche 1 $l1 n est pas un Calypso"
    if [ "$l1" = qemu ]; then firmware "${5:-}" || exit 1; fi
    cur="$(l1_de "$x")"; cur="${cur:-qemu}"
    # already running: same layer 1 = only the program changes; another one = the MS is redone
    if [ "$cur" != qemu ] || { vivant "$x" && ! grep -aq 'BTS MODE' "/tmp/c54x-pont$x/osmocon.log" 2>/dev/null; }; then
        # same layer 1 and, for a Calypso, same firmware as the one asked: only the program changes
        if [ "$cur" = "$l1" ] && { [ -z "$FW_ELF" ] || [ "$(readlink -f "$(elf_de "$x")" 2>/dev/null)" = "$(readlink -f "$FW_ELF")" ]; }; then
            changer "$x" "$app" "$voc"; return
        fi
        if [ "$cur" = "$l1" ]; then _say "MS $x : autre firmware ($FW_NOM), la chaine est refaite"
        else _say "MS $x : couche 1 $cur -> $l1"; fi
        arreter "$x" >/dev/null
    fi
    if [ "$l1" != qemu ]; then
        l1_lancer "$x" "$l1" || exit 1
        l23_hors_qemu "$x" "$app" || exit 1
        return 0
    fi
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
        bash "$REPO/tools/osmo-sim.sh" hlr --creer --imsi "$(imsi "$x")" --ms "$x" --op "$OP" 2>&1 | sed 's/^/    /'
            [ "${PIPESTATUS[0]}" = 0 ] \
            || _say "abonne non cree ou clef (Ki) non mise dans le HLR : le mobile sera refuse par le reseau"
    fi
    # WHICH AIR. --bts: the radio is the Calypso of instance 1, air.py links
    # MS X to it, both ways. CLASSIC BTS (osmo-bts-trx + bridge): instance 1 is
    # the bench's MOBILE, there is no radio ring to listen to; the bridge only
    # copies its DOWNLINK to the BSP of instance 4 (PONT_DSP_COPIES, udp 6762).
    # So there: X = 4 and a listener, nothing else (tried on 2 December: MS 3
    # started, its air relayed 0 burst, bcch_scan stayed at arfcn=-1).
    # [2026-12-03] THE BRIDGE NOW HAS ITS OWN AIR (pont/air.py --graine, child of pont_dsp.py): it
    # serves the instances 2 to 6, downlink and uplink, whatever runs in them. With it alive any
    # X works under a classic BTS, without an air of its own. And off the bench's cores, without
    # real time, as a lone firmware (osmo-firmware-seul.sh): QEMU on the last core-network cpu,
    # the DSP on the first. OSMO_MS_CPUS / OSMO_MS_CPU_DSP to choose (a lone firmware already on
    # that pair leaves no time for a second instance: it then runs late and misses the cell).
    local air=1 isol=()
    if ! radio && pgrep -f 'pont/air\.py --graine' >/dev/null 2>&1; then
        air=0
        _say "BTS classique : MS $x servie par l air du pont (pont/air.py --graine)"
        if [ -r /run/c54x-isol.env ]; then
            local cn qcpu dcpu
            cn="$(. /run/c54x-isol.env; echo "${ISOL_CPUS_CN:-}")"
            qcpu="${OSMO_MS_CPUS:-${cn##*,}}"; dcpu="${OSMO_MS_CPU_DSP-${cn%%,*}}"
            [ -n "$qcpu" ] && isol=("RT_CPUS=$qcpu" "RT_FIFO=" "RT_CPUS_PONT=$qcpu")
            [ -n "$qcpu" ] && [ -n "$dcpu" ] && [ "$dcpu" != "$qcpu" ] && isol+=("RT_CPUS_DSP=$dcpu")
            [ -n "$qcpu" ] && _say "MS $x : QEMU sur le cpu $qcpu, DSP sur le cpu ${dcpu:-$qcpu}, sans temps reel"
        fi
    elif ! radio; then
        if [ "$x" = 4 ] && [ "$app" != mobile ]; then
            air=0
            _say "BTS classique : MS 4 en ecoute seule (descendant copie par le pont)"
        else
            _err "BTS classique (pas de Calypso radio) : seule « --ms-only 4 » avec --ccch_scan, --bcch_scan ou --cell_log entend la cellule."
            _err "Pour d autres MS et pour --mobile : demarrer le banc avec --bts (start_ran.sh)."
            exit 1
        fi
    fi
    _say "MS $x : $app sur /tmp/osmocom_l2_$x, meme BTS, meme ARFCN${FW_NOM:+, firmware $FW_NOM} - demarrage..."
    rm -f "/tmp/c54x-pont$x/firmware-seul"    # a phone of the Mobile tab, not a lone firmware (run.sh --stop)
    [ "$app" = mobile ] && _say "MS $x : vocodeur $voc"
    env -u RT_CPUS_DSP -u RT_CPUS_QEMU $(vocodeur_env "$voc") ${FW_ENV[@]+"${FW_ENV[@]}"} INSTANCE="$x" MODE=dsp AIR="$air" OSMO_TRX=0 FIRMWARE_APP= CALYPSO_L2_CLIENT="$app" L2_SOCK="/tmp/osmocom_l2_$x" \
        ${isol[@]+"${isol[@]}"} ${cfg:+MOBILE_CFG="$cfg"} bash "$RUN" \
        || { _err "MS $x n a pas demarre (journaux : /tmp/c54x-pont$x)"; exit 1; }
    marquer "$x"
    _ok "MS $x : $app en marche sur /tmp/osmocom_l2_$x (journal /tmp/c54x-pont$x/mobile.log)"
}

arreter() {
    local x="${1:-}"
    [ "$(id -u)" = 0 ] || exec sudo -E "$0" arreter "$@"
    [[ "$x" =~ ^[2-6]$ ]] || { _err "arreter X : X de 2 a 6"; exit 1; }
    INSTANCE="$x" MODE=dsp AIR=1 OSMO_TRX=0 L2_SOCK="/tmp/osmocom_l2_$x" bash "$RUN" --stop >/dev/null 2>&1
    case "$(sed -n 's/^L1=//p' "/run/osmo-ms/ms-$x.env" 2>/dev/null)" in
        faketrx|virtphy) systemctl stop "osmo-ms-l23-$x" "osmo-ms-l1-$x" >/dev/null 2>&1; rm -f "/tmp/osmocom_l2_$x" ;;
    esac
    rm -f "/run/osmo-ms/mobile-$x.cfg" "/run/osmo-ms/ms-$x.env" "/tmp/c54x-pont$x/firmware-ms" "/tmp/c54x-pont$x/firmware-seul"
    _ok "MS $x arretee ; la radio, le coeur et les autres MS tournent toujours"
}

# THE LAYER 2/3 OF AN INSTANCE, SWAPPED LIVE. The chain (DSP, QEMU, layer1,
# osmocon) keeps running and keeps its socket; only the program holding the
# socket is replaced - one client at a time, they would fight over it. Needs a
# layer1 firmware on that instance (a lone rssi or hello_world speaks no L1CTL).
l23() {   # what holds the socket of instance N
    case "$(l1_de "$1")" in faketrx|virtphy)
        if systemctl is-active --quiet "osmo-ms-l23-$1"; then sed -n 's/^APP=//p' "/run/osmo-ms/ms-$1.env"; else echo aucune; fi
        return ;;
    esac
    local d="/tmp/c54x-pont$([ "$1" = 1 ] || echo "$1")" p
    p="$(cat "$d/mobile.pid" 2>/dev/null)"
    if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then
        basename "$(tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null | awk '{for(i=1;i<=NF;i++) if ($i !~ /^(stdbuf|-oL|-eL|chrt|taskset|-f|-c|[0-9]+)$/) {print $i; exit}}')" 2>/dev/null || echo inconnu
    else
        echo aucune
    fi
}

changer() {
    local n="${1:-}" app="${2:-}" d p cfg="" voc="${3:-rom}"
    vocodeur_env "$voc" >/dev/null || { _err "vocodeur inconnu : $voc (rom | gapk)"; exit 1; }
    [ "$(id -u)" = 0 ] || exec sudo -E "$0" changer "$@"
    [[ "$n" =~ ^[0-9]+$ ]] && [ "$n" -ge 2 ] && [ "$n" -le 16 ] || { _err "changer N APP : N de 2 a 16"; exit 1; }
    case "$app" in mobile|ccch_scan|bcch_scan|cell_log|aucune) ;; *) _err "programme inconnu : ${app:-rien} (mobile | ccch_scan | bcch_scan | cell_log | aucune)"; exit 1 ;; esac
    case "$(l1_de "$n")" in faketrx|virtphy)     # not a Calypso chain: its two units
        systemctl stop "osmo-ms-l23-$n" >/dev/null 2>&1
        if [ "$app" = aucune ]; then
            noter "$n" "$(l1_de "$n")" aucune
            _ok "MS $n : plus de couche 2/3 (le socket est libre)"; return 0
        fi
        l23_hors_qemu "$n" "$app" || exit 1
        return 0 ;;
    esac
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
    env $(vocodeur_env "$voc") INSTANCE="$n" MODE=dsp OSMO_TRX=0 FIRMWARE_APP= CALYPSO_L2_CLIENT="$app" L2_SOCK="/tmp/osmocom_l2_$n" \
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
        sudo -u "$u" env DISPLAY="$DISPLAY" XAUTHORITY="${XAUTHORITY:-}" setsid /usr/bin/python3 "${OSMO_GTK_ROOT:-${GSM_ROOT:-/opt/GSM}/osmo-gtk}/tools/osmo-c123-gtk.py" --instance "$n" >/dev/null 2>&1 &
    else
        setsid /usr/bin/python3 "${OSMO_GTK_ROOT:-${GSM_ROOT:-/opt/GSM}/osmo-gtk}/tools/osmo-c123-gtk.py" --instance "$n" >/dev/null 2>&1 &
    fi
}

case "${1:-}" in
    ajouter) shift; ajouter "$@" ;;
    retirer) shift; retirer "$@" ;;
    liste)   liste ;;
    lancer)  shift; lancer "$@" ;;
    l1)      [[ "${2:-}" =~ ^[0-9]+$ ]] || { _err "l1 N"; exit 1; }
             v="$(l1_de "$2")"
             if [ -n "$v" ]; then echo "$v"; elif vivant "$2"; then echo qemu; else echo arret; fi ;;
    arreter) shift; arreter "$@" ;;
    changer) shift; changer "$@" ;;
    cfg)     [[ "${2:-}" =~ ^[0-9]+$ ]] || { _err "cfg X"; exit 1; }
             [ "$(id -u)" = 0 ] || exec sudo -E "$0" cfg "$2"
             f="$(cfg_ms "$2" "$([ "$2" = 2 ] && echo sim-du-banc)")"; echo "$f"
             grep -nE 'layer2-socket|sap-socket|ms_data|^ *imsi |bind 127' "$f" ;;
    l23)     [[ "${2:-}" =~ ^[0-9]+$ ]] || { _err "l23 N"; exit 1; }; l23 "$2" ;;
    ecran)   [[ "${2:-}" =~ ^[0-9]+$ ]] || { _err "ecran N"; exit 1; }; ecran "$2" ;;
    *) sed -n '11,28p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
