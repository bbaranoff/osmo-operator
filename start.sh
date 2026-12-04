#!/bin/bash
# =============================================================================
# start.sh - native launcher: prepares the Calypso environment, then runs run.sh
# (start-native.sh is a symlink to this file)
# =============================================================================
#
# Usage:
#   ./start.sh --configure          menu facon noyau (Kconfig) selon ce qui a ete
#                                   construit (/etc/osmocom/build.config) puis demarre
#   ./start.sh --config[=FICHIER]   demarre depuis la config du menu
#   ./start.sh [options]            native launcher (startup_scripts/*.sh)
#   ./start.sh --docker [options]   hands over to launch/start-docker.sh
#   ./start.sh --lora 1|2 [options] la VOIX de l'appel inter-nœuds en RF sur le
#                                   LoRa (trames GSM-HR brutes dans les trames du
#                                   RNode, --hr implicite), signalisation sur wg0
#                                   LORA_MODE=ip : l'ancien plan, RTP + SMS en IP
#                                   sur tnc0 (sans numéro : déduit de tnc0)
#   ./start.sh --lora 1 --lora-port=/dev/ttyUSB1   port série du RNode (Heltec V3)
#   ./start.sh --hr [options]       voix half-rate (TCH/H) ; sans --hr : full-rate
#   ./start.sh --sidecar            avec BTS#1 fake_trx et MS#2 (éteints par défaut ; jamais avec --lora)
#   ./start.sh --no-sidecar         le défaut : pas de BTS#1 fake_trx ni de MS#2
#   ./start.sh --no-isolation       sans l'isolation des cpus, faite par défaut (c54x_exe/isoler.sh on :
#                                   chaîne, qosmo, pont et cœur de réseau sur leurs cœurs réservés) ;
#                                   les nice restent (startup_scripts/13-isolation.sh)
#   OSMO_DSP_PERF=0 ./start.sh --dsp désactive les réglages automatiques de perf.sh
#   VAR=x ./start.sh                environment overrides always win
#
# This script starts no daemon itself. It:
#   1. loads the environment (environment/load.env);
#   2. detects the hardware / binaries;
#   3. chooses the mode (profile);
#   4. generates the mobile_*.cfg files;
#   5. exports the required variables;
#   6. executes run.sh (RUN_SH, resolved in startup_scripts/05-run-sh.sh).
#
# All GSM logic then lives in run.sh (and run_modules/).
#
# Configuration chain (do not break it):
#     VAR=x ./start.sh              <- the command line always wins
#       -> environment/load.env
#          -> paths / modes / domains
#     then exec run.sh with the chosen profile.
#
# Known limitation: there is no "must run inside Docker" guard, because the ISO
# has no Docker. Run by mistake on a host with Docker, it dies with "run.sh not
# found": the launchers there are ./launch/start-docker.sh or
# ./launch/start-nitb.sh, not this one.
# -----------------------------------------------------------------------------
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

# ── --configure / --config: the start menu (Kconfig, like the build's) ───────
# --configure      the menu (mconf of the kernel, tools/kconfig/linux), built
#                  from what was BUILT (/etc/osmocom/build.config, the build's
#                  .config embedded in the target) and what is THERE
#                  (kconfig/start/gen-start.sh); saved in $START_CONFIG
#                  (default /etc/osmocom/start.config), then offers to start.
# --config[=FILE]  start from the saved menu (tools/start-config.sh): its
#                  options first, the rest of the command line after them.
# Found anywhere on the line (osmo-banc.service: start.sh --no-attach
# $OSMO_BANC_ARGS); moved to the front, the other arguments kept in order.
# --ms-only X [--mobile | --ccch_scan | --bcch_scan | --cell_log | --ms-magnetite]
#             [--qemu | --faketrx | --virtphy] [--stop]
# the layer 1 under that MS: the emulated Calypso (default), a slot of the
# side-car fake_trx, or virtphy on the virtual cell.
# [2026-12-02] ONE MORE MS, AND NOTHING ELSE: MS X (2..5) on its own L1CTL
# socket /tmp/osmocom_l2_X, on the BTS and the ARFCN of the bench already
# running; --mobile (default) or a listener takes that socket. Nothing of the
# bench is restarted, and --stop only stops that MS (tools/osmo-ms-ajouter.sh).
# [2026-12-04] --ms-only X --ms-magnetite [--gapk | --vocoder-rom]: MS X is the TI firmware
# (FreeCalypso Magnetite, stack and interface in the firmware: no layer 2/3 program), on the
# bench already running - tools/osmo-firmware-seul.sh start magnetite, instance X. --gapk (the
# default here): the host codes the voice, the DSP only does the channel; --vocoder-rom: the
# DSP ROM. MAGNETITE_FLASH=<image> for another image of $GSM_ROOT/firmware/magnetite.
# ── [2026-12-04] THE COMMON PROFILE: /etc/default/osmo-banc (OSMO_BANC_ARGS) ─────
# One line of set-up options for every start of the bench: the red phone, « Demarrer le banc »
# of osmo-gtk (its settings menu shows, writes and resets it), launch.sh, and this script.
#   start.sh --regen-profil OPTION...   writes OPTION... as the profile (none: the default bench),
#                                       regenerates the configs (--regen) and starts with it
#   start.sh [--no-attach --dry-run...] no set-up option: the profile's options are taken
#   OSMO_BANC_UNE_FOIS="OPTION..."      launch.sh --service OPTION... (the right-click actions):
#                                       these options for THIS start only, the profile untouched
# osmo-banc.service passes the profile itself (start.sh --no-attach $OSMO_BANC_ARGS): with
# OSMO_BANC_ARGS in the environment, it is not added a second time.
_banc_execution() {   # options of THIS run (how), not of the bench (what)
    case "$1" in --no-attach|--dry-run|--verbose|--force|--check-paths|--regen|--menu) return 0 ;; esac
    return 1
}
_ecrire_profil=0; _reste=()
for _a in "$@"; do
    if [ "$_a" = --regen-profil ]; then _ecrire_profil=1; else _reste+=("$_a"); fi
done
if [ "$_ecrire_profil" = 1 ]; then
    _prof=()
    for _a in ${_reste[@]+"${_reste[@]}"}; do _banc_execution "$_a" || _prof+=("$_a"); done
    bash "$HERE/tools/osmo-banc-args.sh" ecrire ${_prof[@]+"${_prof[@]}"} || exit 1
    set -- --regen ${_reste[@]+"${_reste[@]}"}
elif [ -n "${OSMO_BANC_UNE_FOIS:-}" ]; then
    _une="$OSMO_BANC_UNE_FOIS"; unset OSMO_BANC_UNE_FOIS
    command -v systemctl >/dev/null 2>&1 && systemctl unset-environment OSMO_BANC_UNE_FOIS 2>/dev/null
    _ex=()
    for _a in "$@"; do _banc_execution "$_a" && _ex+=("$_a"); done
    echo "[start.sh] demarrage une fois : $_une (le profil commun n est pas touche)"
    # shellcheck disable=SC2086  # the words of the line, as the unit's $OSMO_BANC_ARGS
    set -- ${_ex[@]+"${_ex[@]}"} $_une
elif [ -z "${OSMO_BANC_ARGS+x}" ]; then
    _monte=0
    for _a in "$@"; do _banc_execution "$_a" || _monte=1; done
    if [ "$_monte" = 0 ]; then
        _p="$(bash "$HERE/tools/osmo-banc-args.sh" profil 2>/dev/null)"
        if [ -n "$_p" ]; then
            echo "[start.sh] profil commun (${OSMO_BANC_DEFAULT:-/etc/default/osmo-banc}) : $_p"
            # shellcheck disable=SC2086
            set -- "$@" $_p
        fi
    fi
fi
unset _ecrire_profil _reste _prof _une _ex _monte _p

_mso=""; _msapp=mobile; _msstop=0; _prev=""; _msl1=qemu; _msvoc=gapk
for _a in "$@"; do
    case "$_a" in
        --ms-only=*) _mso="${_a#*=}" ;;
        --mobile|--ccch_scan|--bcch_scan|--cell_log|--ms-magnetite) _msapp="${_a#--}" ;;
        --gapk|--vocodeur-hote) _msvoc=gapk ;;
        --vocoder-rom|--vocodeur-rom) _msvoc=rom ;;
        --qemu|--faketrx|--virtphy) _msl1="${_a#--}" ;;
        --stop) _msstop=1 ;;
    esac
    [ "$_prev" = --ms-only ] && _mso="$_a"
    _prev="$_a"
done
if [ "$_prev" = --ms-only ] && [ -z "$_mso" ]; then
    echo "[start.sh] --ms-only X : X de 2 a 5 (ex. : start.sh --ms-only 3 --ccch_scan)" >&2; exit 2
fi
if [ -n "$_mso" ]; then
    if [ "$_msstop" = 1 ]; then
        # a lone firmware (Magnetite, rssi...) is stopped by the script that started it
        if [ -e "/tmp/c54x-pont$_mso/firmware-seul" ]; then
            exec env OSMO_FW_INSTANCE="$_mso" bash "$HERE/tools/osmo-firmware-seul.sh" stop
        fi
        exec bash "$HERE/tools/osmo-ms-ajouter.sh" arreter "$_mso"
    fi
    if [ "$_msapp" = ms-magnetite ]; then
        _img="$(basename "${MAGNETITE_FLASH:-c139-flash.img}")"
        echo "[start.sh] --ms-only $_mso --ms-magnetite : Magnetite ($_img) en instance $_mso, vocodeur $_msvoc"
        exec env OSMO_FW_INSTANCE="$_mso" OSMO_FW_VOCODEUR="$_msvoc" bash "$HERE/tools/osmo-firmware-seul.sh" start magnetite "$_img"
    fi
    exec bash "$HERE/tools/osmo-ms-ajouter.sh" lancer "$_mso" "$_msapp" "$_msl1"
fi
unset _mso _msapp _msstop _prev _msl1 _msvoc
_pre=(); _cfgarg=""
for _a in "$@"; do
    case "$_a" in --configure|--config|--config=*) [ -z "$_cfgarg" ] && _cfgarg="$_a" || _pre+=("$_a") ;; *) _pre+=("$_a") ;; esac
done
[ -n "$_cfgarg" ] && set -- "$_cfgarg" "${_pre[@]+"${_pre[@]}"}"
unset _pre _cfgarg _a
case "${1:-}" in
    --configure)
        shift
        _sc="$(bash "$HERE/tools/start-config.sh" --path)"
        mkdir -p "$(dirname "$_sc")" 2>/dev/null
        bash "$HERE/kconfig/start/gen-start.sh" || exit 1
        if make -s -C "$HERE/tools/kconfig/linux" >/dev/null 2>&1; then
            srctree="$HERE" KCONFIG_CONFIG="$_sc" MENUCONFIG_COLOR="${MENUCONFIG_COLOR:-osmo}" \
            KCONFIG_AUTOCONFIG=kconfig/start/generated/auto.conf KCONFIG_AUTOHEADER=kconfig/start/generated/autoconf.h \
            KCONFIG_RUSTCCFG=kconfig/start/generated/rustc_cfg \
                "$HERE/tools/kconfig/linux/build/mconf" kconfig/start/Kconfig || exit 1
        else
            echo "[start.sh] mconf non compile (gcc, libncurses-dev) : menu kconfiglib" >&2
            srctree="$HERE" KCONFIG_CONFIG="$_sc" MENUCONFIG_STYLE="$(cat "$HERE/tools/kconfig/style" 2>/dev/null)" \
                python3 "$HERE/tools/kconfig/menuconfig.py" kconfig/start/Kconfig || exit 1
        fi
        [ -f "$_sc" ] || exit 0
        echo; echo "[start.sh] configuration : $_sc"
        echo "[start.sh] commande      : $(bash "$HERE/tools/start-config.sh" --print "$_sc")"
        read -r -p "Demarrer le banc maintenant ? [o/N] " _r
        # --configure is the only start allowed to rewrite the configurations:
        # globals.conf from the menu's parameters now, the others at the start.
        python3 "$HERE/tools/osmo-db.py" globals-depuis-config "$_sc" || exit 1
        case "$_r" in o|O|y|Y|oui) exec env OSMO_CONFIGURE=1 bash "$0" --config="$_sc" "$@" ;; esac
        exit 0 ;;
    --config|--config=*)
        _sc="${1#--config}"; _sc="${_sc#=}"; shift
        [ -n "$_sc" ] || _sc="$(bash "$HERE/tools/start-config.sh" --path)"
        mapfile -d '' _sca < <(bash "$HERE/tools/start-config.sh" --args "$_sc") || exit 1
        [ "${#_sca[@]}" -gt 0 ] || exit 1
        _env=(); _i=0
        while [ "$_i" -lt "${#_sca[@]}" ] && [ "${_sca[$_i]}" != -- ]; do _env+=("${_sca[$_i]}"); _i=$((_i+1)); done
        _opt=("${_sca[@]:$((_i+1))}")
        echo "[start.sh] --config $_sc : ${_env[*]} ${_opt[*]}"
        exec env "${_env[@]}" bash "$0" "${_opt[@]}" "$@" ;;
esac

# ── --docker: the bench in containers, through launch/start-docker.sh ────────
# `./start.sh --docker [args]` hands over to start-docker.sh with the other
# arguments untouched; the rest of this script (startup_scripts/) is the
# NATIVE launcher and is not read.
_args=(); _docker=0; _lora=0; _lora_node=""; _lora_port=""; _hr=0; _hrx_extra=()
# [2026-12-02] THE SIDE-CAR IS OFF BY DEFAULT (BTS#1 fake_trx, MS#2, GPRS
# modem): --sidecar (or OSMO_SIDECAR=1, or FLOTTE_FAKETRX > 0, whose mobiles
# live on it) brings it back; --no-sidecar is kept and now says the default.
_no_sidecar=1
{ [ "${OSMO_SIDECAR:-0}" = 1 ] || [ "${FLOTTE_FAKETRX:-0}" -gt 0 ] 2>/dev/null; } && _no_sidecar=0
while [ $# -gt 0 ]; do
    case "$1" in
        --docker) _docker=1 ;;
        --hr)     _hr=1 ;;                      # voix half-rate (TCH/H), voir plus bas
        --sidecar)    _no_sidecar=0 ;;          # BTS#1 fake_trx + MS#2 + modem GPRS, a la demande
        --no-sidecar) _no_sidecar=1 ;;          # pas de BTS#1 / MS#2 (startup_scripts/05-run-sh.sh)
        --lora=*) _lora=1; _lora_node="${1#*=}" ;;
        --lora-port=*) _lora_port="${1#*=}" ;;      # port serie du RNode (sinon auto)
        --lora)   _lora=1                       # --lora [1|2]
                  case "${2:-}" in ""|-*) ;; *) _lora_node="$2"; shift ;; esac ;;
        *)        _args+=("$1") ;;
    esac
    shift
done
# startup_scripts/01-defauts-options.sh relit "$@" et refuse les options
# inconnues : on ne lui passe que ce qui ne nous est pas destiné.
set -- "${_args[@]+"${_args[@]}"}"

# ── --lora [1|2]: aiguilleur payload LoRa ───────────────────────────────────
# Nœud 1 : local 10.99.0.1 / 10.200.0.1, pair .2 ; nœud 2 : l'inverse.
# Payload (RTP appel, relais SMS) -> tnc0 vers le pair LoRa, signalisation
# (SS7/SIP) -> wg0, avec --wan --node N --hub-ip 10.99.0.1 ajoutés au lanceur
# (LORA_HUB_IP pour un autre hub). Sans numéro, nœud déduit de tnc0.
# Le LIEN lui-même (tnc0 depuis le RNode Heltec V3, tncattach) est monté ici
# s'il ne l'est pas déjà : network/setup-lora-link.sh. Sans --lora, on retire
# l'aiguilleur si un --lora précédent l'a laissé ; tnc0 reste (lien radio).
_sudo=""; [ "$(id -u)" = 0 ] || _sudo="sudo"
# --lora : pas de side-car (BTS#1 fake_trx, MS#2, modem GPRS). Le second jeu
# radio ne sert à rien sur un banc LoRa et coûte du CPU : avec lui le pont DSP
# notait « horloge lente (x1.6) » et le MS#1 perdait la cellule.
[ "$_lora" = 1 ] && _no_sidecar=1
if [ "$_no_sidecar" = 1 ]; then
    export NO_SIDECAR=1
    echo "[start.sh] side-car éteint (défaut) : sans BTS#1 fake_trx, MS#2 ni modem GPRS ; --sidecar pour les avoir"
fi
if [ "$_lora" = 1 ]; then
    _tnc_ip="$(ip -4 -o addr show tnc0 2>/dev/null | awk '{print $4}' | cut -d/ -f1)"
    if [ -z "$_lora_node" ]; then
        case "$_tnc_ip" in 10.200.0.1) _lora_node=1 ;; 10.200.0.2) _lora_node=2 ;; esac
    fi
    case "$_lora_node" in
        1) _peer=2 ;;
        2) _peer=1 ;;
        *) echo "[start.sh] --lora : nœud inconnu '${_lora_node}' (tnc0=${_tnc_ip:-absente}) — utilise --lora 1 ou --lora 2" >&2
           exit 2 ;;
    esac
    if [ -n "$_tnc_ip" ] && [ "$_tnc_ip" != "10.200.0.$_lora_node" ]; then
        echo "[start.sh] attention : --lora $_lora_node mais tnc0 = $_tnc_ip (attendu 10.200.0.$_lora_node)" >&2
    fi
    _lora_mode="${LORA_MODE:-voice}"
    if [ "$_lora_mode" = ip ]; then
        # Lien radio : tnc0 depuis le RNode s'il n'est pas là. Sans lien, inutile
        # d'aller plus loin : l'aiguilleur n'aurait pas d'interface où router.
        if [ -z "$_tnc_ip" ]; then
            $_sudo env LORA_PORT="$_lora_port" bash "$HERE/network/setup-lora-link.sh" up --node "$_lora_node" || {
                echo "[start.sh] --lora : pas de lien radio (tnc0). Module branché ? network/setup-lora-link.sh --info" >&2
                exit 2; }
        fi
    else
        # Voix en RF : le transcodeur HR (--hr implicite) met les trames HR brutes
        # du MGW, codées par le vocodeur ROM du téléphone, dans les trames KISS du
        # RNode (tools/osmo-lora-voice.py) ; il tient le port série, tnc0 n'a pas
        # sa place (même port). Rien n'est aiguillé en IP : la signalisation reste
        # sur wg0, la jambe trunk d'Asterisk ne porte pas de média.
        if [ -n "$_tnc_ip" ] || pgrep -x tncattach >/dev/null; then
            echo "[start.sh] --lora (voix en RF) : tnc0 retirée, le transcodeur prend le port série (LORA_MODE=ip pour l'ancien plan)"
            $_sudo bash "$HERE/network/setup-lora-link.sh" --off >/dev/null || true
        fi
        _lv_port="$_lora_port"
        [ -n "$_lv_port" ] || _lv_port="$(ls /dev/serial/by-id/*CP210* /dev/serial/by-id/*CH9102* /dev/serial/by-id/*CH340* /dev/ttyUSB0 2>/dev/null | head -1)"
        [ -n "$_lv_port" ] && _lv_port="$(readlink -f "$_lv_port")"
        if [ -c "${_lv_port:-/nonexistent}" ]; then
            # Full-rate par défaut (TCH/F, le mode éprouvé du banc) : seules les
            # trames qui portent de la parole partent (VAD), et un sémaphore
            # fait parler un seul côté à la fois, le nœud 1 prioritaire. --hr :
            # trames HR, les deux côtés tiennent ensemble dans le lien.
            _hrx_extra=(--lora "$_lv_port" --ptt "${LORA_PTT:-manual}")
            [ "$_lora_node" = 1 ] && _hrx_extra+=(--priority)
            echo "[start.sh] --lora $_lora_node : voix inter-nœuds en RF, RNode $_lv_port ($([ "$_hr" = 1 ] && echo "GSM-HR" || echo "GSM-FR") du vocodeur ROM, talkie $([ "${LORA_PTT:-manual}" = manual ] && echo "MANUEL : take / release dans le VTY du mobile" || echo "auto (VOX)")$([ "$_lora_node" = 1 ] && echo ', prioritaire')) ; signalisation -> 10.99.0.$_peer (wg0)"
        else
            echo "[start.sh] --lora : aucun port série de RNode (--lora-port=/dev/ttyUSBn) : l'appel inter-nœuds sera muet" >&2
        fi
        unset _lv_port
    fi
    # Identité SS7/WAN toujours sur wg0, jamais sur le lien radio : plan WAN
    # (PC 1.<nœud><op>.x), nœud imposé, hub inter-STP sur le nœud 1 (wg0).
    # Une option donnée explicitement sur la ligne de commande garde la main.
    _has_wan=0; _has_node=0; _has_hub=0; _has_table=0
    for _a in "$@"; do
        case "$_a" in
            --wan|--wan=*|--wan-nodes|--wan-nodes=*) _has_wan=1 ;;
            --node|--node=*)             _has_node=1 ;;
            --hub-ip|--hub-ip=*)         _has_hub=1 ;;
        esac
        case "$_a" in --wan=*|--wan-nodes|--wan-nodes=*) _has_table=1 ;; esac
    done
    # La table WAN du plan LoRa est connue d'avance (nœud 1 = 10.99.0.1, nœud 2
    # = 10.99.0.2) : on la donne, au lieu de laisser wan_self_refresh ne
    # réécrire que notre ligne dans /etc/osmo-wan.conf. Une table périmée sur
    # la machine (un run précédent comme autre nœud) y laissait l'autre nœud à
    # NOTRE adresse : « noeuds 1 et 2 partagent l'IP 10.99.0.2 ».
    # LORA_WAN_NODES pour un autre plan ; --wan FICHIER / --wan-nodes gardent la main.
    [ "$_has_table" = 1 ] || set -- "$@" --wan-nodes "${LORA_WAN_NODES:-1:10.99.0.1:11 2:10.99.0.2:22}"
    [ "$_has_wan" = 1 ]  || set -- "$@" --wan
    [ "$_has_node" = 1 ] || set -- "$@" --node "$_lora_node"
    [ "$_has_hub" = 1 ]  || set -- "$@" --hub-ip "${LORA_HUB_IP:-10.99.0.1}"
    unset _has_wan _has_node _has_hub _has_table _a
    echo "[start.sh]   options lanceur : $*"
    if [ "$_lora_mode" = ip ]; then
        echo "[start.sh] --lora $_lora_node : payload -> 10.200.0.$_peer (tnc0), signalisation -> 10.99.0.$_peer (wg0)"
        $_sudo env WAN_PEER="10.99.0.$_peer" LORA_PEER="10.200.0.$_peer" \
            bash "$HERE/network/setup-lora-payload.sh" up || echo "[start.sh] aiguilleur LoRa: echec (voir ci-dessus)"
    elif ip rule show 2>/dev/null | grep -q 'fwmark 0x10'; then
        $_sudo bash "$HERE/network/setup-lora-payload.sh" --off
    fi
    unset _tnc_ip _peer
elif ip rule show 2>/dev/null | grep -q 'fwmark 0x10'; then
    $_sudo bash "$HERE/network/setup-lora-payload.sh" --off
fi


# ── --hr: voix half-rate (TCH/H, GSM-HR) ─────────────────────────────────────
# Canaux voix du BSC en TCH/H + codec-support fr hr, mobiles en half-speed
# prefer (network/setup-lora-codec.sh). Sans --hr : full-rate d'origine,
# réimposé à chaque lancement (idempotent) : ni un --hr précédent, ni un
# gabarit tiré en TCH/H par un git pull ne doivent survivre.
#
# Asterisk ne connaît pas le GSM-HR : en --hr la jambe SIP passe par le
# transcodeur HR <-> FR (tools/osmo-hr-transcodeur.py, 127.0.0.1:5062, osmo-gapk
# compilé avec --enable-gsmhr), que setup-lora-codec.sh --on intercale entre
# osmo-sip-connector et Asterisk. Il est relancé à chaque start.sh --hr et
# arrêté sans --hr (jambe directe).
# The codec of the CONFIGURATIONS (osmo-bsc.cfg channels, mobile half-speed,
# SIP leg of osmo-sip-connector/pjsip) is only rewritten by start.sh
# --configure (OSMO_CONFIGURE=1). A plain start keeps the files and says when
# they do not match the requested codec; the transcoder (a process) is still
# started or stopped below.
_codec_conf() {   # --on | --off | --fr-via-transcodeur
    if [ "${OSMO_CONFIGURE:-0}" = 1 ]; then
        $_sudo bash "$HERE/network/setup-lora-codec.sh" "$1"; return
    fi
    local hr_cfg=0
    grep -qE '^[[:space:]]*codec-support fr hr' "${OSMOCOM_CFG:-/etc/osmocom}/osmo-bsc.cfg" 2>/dev/null && hr_cfg=1
    case "$1" in
        --on)  [ "$hr_cfg" = 1 ] || echo "[start.sh] --hr demande mais osmo-bsc.cfg est en full-rate : start.sh --configure (avec HR) pour reecrire les configs" ;;
        --fr-via-transcodeur)
               grep -qE '^[[:space:]]*remote [^ ]+ 5062$' "${OSMOCOM_CFG:-/etc/osmocom}/osmo-sip-connector.cfg" 2>/dev/null \
                   || echo "[start.sh] --lora : la jambe SIP ne passe pas par le transcodeur (5062) : start.sh --configure (LoRa) pour reecrire les configs" ;;
        --off) [ "$hr_cfg" = 0 ] || echo "[start.sh] osmo-bsc.cfg est en half-rate (configure avec --hr) : conserve ; start.sh --configure pour revenir en full-rate" ;;
    esac
    return 0
}
_hrx_pid=/run/osmo-hr-transcodeur.pid
if [ -s "$_hrx_pid" ] && grep -qs osmo-hr-transcodeur "/proc/$(cat "$_hrx_pid")/cmdline"; then
    $_sudo kill "$(cat "$_hrx_pid")" 2>/dev/null || true
fi
$_sudo rm -f "$_hrx_pid"
if [ "$_hr" = 1 ] || [ "${#_hrx_extra[@]}" -gt 0 ]; then
    if [ "$_hr" = 1 ]; then
        echo "[start.sh] --hr : voix half-rate (TCH/H), transcodeur HR <-> FR vers Asterisk"
        _codec_conf --on || echo "[start.sh] codec --on : echec (voir ci-dessus)"
    else
        # --lora sans --hr : full-rate, mais la jambe SIP DOIT passer par le
        # transcodeur (5062), sinon l'INVITE va droit d'Asterisk a osmo-sip-connector
        # et la voix part en RTP sur wg0, pas sur l'air. En 5062 il ne transcode
        # rien : les appels locaux sont intacts, les appels inter-noeuds vont au LoRa.
        _codec_conf --fr-via-transcodeur || echo "[start.sh] codec --fr-via-transcodeur : echec (voir ci-dessus)"
    fi
    _hrx_extra+=(--codec "$([ "$_hr" = 1 ] && echo hr || echo fr)")
    $_sudo mkdir -p /var/log/osmocom
    # ${_hrx_extra[@]} : --lora PORT avec start.sh --lora (voix inter-nœuds en RF).
    # /root/.env : le python qui a pyserial (rns) ; sinon le python du système.
    _py=/root/.env/bin/python3; [ -x "$_py" ] || _py=python3
    $_sudo sh -c 'p="$1"; s="$2"; pid="$3"; shift 3; nohup "$p" "$s" "$@" >> /var/log/osmocom/hr-transcodeur.log 2>&1 < /dev/null & echo $! > "$pid"' \
        sh "$_py" "$HERE/tools/osmo-hr-transcodeur.py" "$_hrx_pid" "${_hrx_extra[@]+"${_hrx_extra[@]}"}"
    unset _py
else
    _codec_conf --off || echo "[start.sh] codec --off : echec (voir ci-dessus)"
fi
unset _sudo _hrx_pid

if [ "$_docker" = 1 ]; then
    exec bash "$HERE/launch/start-docker.sh" "${_args[@]+"${_args[@]}"}"
fi
unset _args _docker _lora _lora_node _hr

# ── Native launcher: startup_scripts/*.sh, sourced in order (same shell, same variables) ──
for _f in "$HERE"/startup_scripts/*.sh; do
    . "$_f"
done
unset _f
