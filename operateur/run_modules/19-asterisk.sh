: "${MODDIR:=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}"
. "$MODDIR/_lib/core.sh"

MOD_REGISTER asterisk "Cœur — Asterisk (PBX SIP)"
MOD_REQUIRED[asterisk]=0
MOD_CONFIG[asterisk]="pjsip.conf extensions.conf rtp.conf modules.conf manager-osmo.conf annuaire.conf dongle.conf bluetooth-chan-mobile.conf"   # posed by run.sh before the check (lib/gabarits.sh gab_poser)
MOD_JOURNAL[asterisk]="asterisk"
MOD_TIMEOUT[asterisk]=45
MOD_ENABLED_IF[asterisk]='[ "${NO_OSMO_START:-0}" != 1 ] && [ "${CORE_VOICE:-1}" = 1 ]'

: "${ASTERISK_UNIT:=asterisk}"
: "${ASTERISK_CFG:=/etc/asterisk/asterisk.conf}"

_ast_cli() { asterisk -rx "$1" 2>/dev/null; }
_ast_ready() { _ast_cli "core show uptime" | grep -qi 'uptime'; }

mod_asterisk_check() {
    command -v asterisk >/dev/null 2>&1 || {
        mod_hint "installez asterisk, ou désactivez la voix : CORE_VOICE=0"
        mod_fail "binaire asterisk introuvable"; return $MOD_RC_FAIL; }
    [ -r "$ASTERISK_CFG" ] || {
        mod_fail "configuration illisible : $ASTERISK_CFG"; return $MOD_RC_FAIL; }
    mod_ok
}

mod_asterisk_status() { _ast_ready; }

# The templates overwrite pjsip/extensions/rtp: without the WAN in those files, no call to another
# node (503 on the SIP side). The mesh is replayed after them when THIS run posed them (gab_pose)
# and the WAN table has several nodes. (Was in 08-gabarits until 2026-12-04.)
_ast_wan_rejoue() {
    local t="${WAN_CONF_FILE:-/etc/osmo-wan.conf}" sh="${WAN_MESH_SH:-/opt/GSM/osmo-operator/network/setup-wan-mesh.sh}" n
    gab_pose pjsip.conf || gab_pose extensions.conf || return 0
    [ -r "$t" ] && [ -r "$sh" ] || return 0
    n="$(sed -n 's/^WAN_NODE_COUNT=//p' "$t" | tail -1)"
    [ "${n:-1}" -ge 2 ] 2>/dev/null || return 0
    if WAN_AUTO=1 bash "$sh" --native --config "$t" --no-restart </dev/null >/dev/null 2>&1; then
        mod_say "WAN rejoue apres les gabarits (table $t, $n noeuds)"
    else
        mod_say "WAN NON rejoue apres les gabarits (voir $sh)"
    fi
}

# [2026-12-19] THE NODES JOINED BY CODE (wireguard module: osmo-agreger on a node, osmo-agregation on the hub)
# live in their own files, included at the end of extensions.conf / pjsip.conf. The templates above rewrite
# those two files: the include lines are put back when their file is there.
_ast_agregation() {
    local d="${AST_ETC:-/etc/asterisk}" f princ
    for f in extensions_relais.conf extensions_agregation.conf pjsip_agregation.conf; do
        [ -r "$d/$f" ] || continue
        case "$f" in pjsip_*) princ="$d/pjsip.conf" ;; *) princ="$d/extensions.conf" ;; esac
        [ -w "$princ" ] || continue
        grep -q "#include \"$f\"" "$princ" && continue
        printf '\n; WAN : noeuds agreges par code (module wireguard)\n#include "%s"\n' "$f" >> "$princ"
        mod_say "WAN : $f inclus dans $(basename "$princ")"
    done
    return 0
}

mod_asterisk_start() {
    _ast_wan_rejoue
    _ast_agregation
    if _ast_ready; then mod_say "déjà actif — on ne relance pas"; mod_ok; return 0; fi

    local bin pf log
    bin="$(command -v asterisk)"
    pf="$(core_pidfile "$ASTERISK_UNIT")"
    log="${LOG_DIR}/${ASTERISK_UNIT}.log"
    mkdir -p "$RUN_DIR" "$LOG_DIR" 2>/dev/null || true

    mod_say "lancement direct : $bin -f -U asterisk"
    setsid "$bin" -f -U asterisk >>"$log" 2>&1 </dev/null &
    printf '%s\n' "$!" > "$pf"

    sleep 1
    if ! kill -0 "$(cat "$pf" 2>/dev/null)" 2>/dev/null; then
        mod_hint "tail -30 $log"
        mod_fail "asterisk est mort dans la seconde qui a suivi le lancement"
        return $MOD_RC_FAIL
    fi
    mod_ok
}

mod_asterisk_wait() {
    if ! wait_until "${MOD_TIMEOUT[asterisk]}" "console Asterisk" _ast_ready; then
        mod_hint "asterisk -rx 'core show uptime' ; journalctl -u $ASTERISK_UNIT -n 40"
        return $MOD_RC_FAIL
    fi
    local pf; pf="$(core_pidfile "$ASTERISK_UNIT")"
    if [ -f "$pf" ] && ! kill -0 "$(cat "$pf" 2>/dev/null)" 2>/dev/null; then
        mod_hint "tail -50 ${LOG_DIR}/${ASTERISK_UNIT}.log"
        mod_fail "le PID lancé n'existe plus : Asterisk est mort ou a été remplacé"
        return $MOD_RC_FAIL
    fi
    mod_ok
}

mod_asterisk_stop() {
    _ast_cli "core stop now" >/dev/null 2>&1
    core_svc_stop "$ASTERISK_UNIT" ""
}
