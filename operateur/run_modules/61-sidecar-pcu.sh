: "${MODDIR:=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}"
. "$MODDIR/_lib/core.sh"
. "$MODDIR/_lib/radio.sh"
. "$MODDIR/_lib/modem.sh"

MOD_REGISTER sidecar-pcu "Second OsmoPCU (BTS#1, GPRS du modem)"
MOD_REQUIRED[sidecar-pcu]=0
MOD_DEPS[sidecar-pcu]="sgsn sidecar-bts"
MOD_TIMEOUT[sidecar-pcu]=30
MOD_ENABLED_IF[sidecar-pcu]='[ "${NO_OSMO_START:-0}" != 1 ] && [ "${CORE_GPRS:-1}" = 1 ] && [ "${MODEM_GPRS:-1}" = 1 ]'

# One osmo-pcu serves only ONE BTS socket. The first one (18-pcu.sh) is on
# /tmp/pcu_bts, the main BTS's; this one takes /tmp/pcu_bts2, the socket that
# BTS#1 declares (osmo-bts-trx-bts1.cfg). Its config is derived from the first
# one's: same policy, other socket, other log, VTY on 127.0.0.2.
_scpcu_gen_cfg() {
    local src; src="$(core_cfg osmo-pcu)"
    [ -r "$src" ] || return 1
    {
        sed -e "s|^log file .*|log file /var/log/osmocom/${SC_PCU_UNIT}.log|" \
            -e "/^ *pcu-socket /d" "$src"
        printf ' pcu-socket %s\n' "$SC_PCU_SOCKET"
        printf 'line vty\n no login\n bind %s\n' "$SC_PCU_VTY_HOST"
    } > "$SC_PCU_CFG.tmp" && mv -f "$SC_PCU_CFG.tmp" "$SC_PCU_CFG"
}

mod_sidecar_pcu_check() {
    core_bin osmo-pcu >/dev/null || { mod_fail "binaire osmo-pcu introuvable"; return $MOD_RC_FAIL; }
    [ -r "$(core_cfg osmo-pcu)" ] || { mod_fail "configuration du premier PCU illisible : $(core_cfg osmo-pcu)"; return $MOD_RC_FAIL; }
    mod_ok
}

mod_sidecar_pcu_status() { core_alive "$SC_PCU_UNIT"; }

mod_sidecar_pcu_start() {
    _scpcu_gen_cfg || { mod_fail "generation de $SC_PCU_CFG impossible"; return $MOD_RC_FAIL; }
    # The "pcu" block must end with pcu-socket: sed removed it if present, and
    # it is rewritten at the end of the pcu block (last node of the source file).
    grep -q "^ pcu-socket $SC_PCU_SOCKET" "$SC_PCU_CFG" || {
        mod_fail "pcu-socket absent de $SC_PCU_CFG"; return $MOD_RC_FAIL; }
    mod_say "osmo-pcu -c $SC_PCU_CFG (socket $SC_PCU_SOCKET, VTY $SC_PCU_VTY_HOST:$SC_PCU_VTY_PORT, nsei $SC_GPRS_NSEI)"
    core_svc_start "$SC_PCU_UNIT" "$(core_bin osmo-pcu)" -c "$SC_PCU_CFG" \
        || { mod_fail "lancement de $SC_PCU_UNIT impossible"; return $MOD_RC_FAIL; }
    # [2026-12-04] no chmod 777 on the PCU socket: osmo-pcu and osmo-bts-trx both run as root
    # (systemd User=root); a world-writable socket only let any local user talk to the PCU.
    mod_ok
}

mod_sidecar_pcu_wait() {
    wait_until 5 "processus $SC_PCU_UNIT" core_alive "$SC_PCU_UNIT" || {
        modb_tail "$LOG_DIR/$SC_PCU_UNIT.log" 20
        mod_fail "le second osmo-pcu s'est arrete aussitot lance"; return $MOD_RC_FAIL; }
    wait_until "${MOD_TIMEOUT[sidecar-pcu]}" "liaison PCU <-> BTS#1 ($SC_PCU_SOCKET)" \
        grep -aq "PCU socket $SC_PCU_SOCKET has been connected" "/var/log/osmocom/${SC_PCU_UNIT}.log" || {
        modb_tail "/var/log/osmocom/${SC_PCU_UNIT}.log" 15
        mod_hint "le BTS#1 cree $SC_PCU_SOCKET (osmo-bts-trx-bts1.cfg : pcu-socket) ; bts 1 en « gprs mode egprs » ?"
        mod_fail "le PCU ne s'est pas raccorde au BTS#1"; return $MOD_RC_FAIL; }
    mod_say "pret - Gb : nsei $SC_GPRS_NSEI, bvci $SC_GPRS_BVCI, udp $SC_GPRS_NS_PORT -> $SC_SGSN_IP:$SC_SGSN_PORT"
    mod_ok
}

# By pid only: "osmo-pcu -c" as a pattern would also kill the first PCU.
mod_sidecar_pcu_stop() { core_svc_stop "$SC_PCU_UNIT" "osmo-pcu -c $SC_PCU_CFG"; }
