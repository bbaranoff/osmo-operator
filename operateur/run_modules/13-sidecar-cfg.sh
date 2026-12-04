. "$(dirname "${BASH_SOURCE[0]}")/_lib/radio.sh"
. "$(dirname "${BASH_SOURCE[0]}")/_lib/modem.sh"

MOD_REGISTER sidecar-cfg "Configurations du BTS#1 (side-car)"
MOD_REQUIRED[sidecar-cfg]=1
MOD_DEPS[sidecar-cfg]="config"
MOD_TIMEOUT[sidecar-cfg]=10
MOD_CONFIG[sidecar-cfg]="osmo-bts-trx-bts1.cfg"

: "${BSC_CFG:=${OSMOCOM_CFG:-/etc/osmocom}/osmo-bsc.cfg}"

_sc_bsc_declare() { grep -qE "^[[:space:]]*ipa unit-id ${SC_UNIT_ID} 0" "$BSC_CFG" 2>/dev/null; }

mod_sidecar_cfg_check() {
    [ -r "$BSC_CFG" ] || {
        mod_hint "posez BSC_CFG, ou déployez /etc/osmocom/osmo-bsc.cfg"
        mod_fail "configuration BSC illisible : $BSC_CFG"; return $MOD_RC_FAIL; }
    mod_ok
}

mod_sidecar_cfg_status() {
    _sc_bsc_declare && [ -r "$SC_BTS_CFG" ] && [ -r "$SC_MOBILE_CFG" ]
}

# The Gb of BTS#1: same block as the main BTS (nsei 10, bvci 12, udp 23001),
# with its own identifiers (_lib/modem.sh) so that the SGSN sees a second NSE.
# Without it, "gprs mode none": no PDCH served, the second PCU has nothing.
mod_sidecar_cfg_start() {
    # [2026-12-04] osmo-bsc.cfg is the BSC module's: the « bts 1 » block comes from its template
    # (configs/osmo-bsc.cfg, __ARFCN_BTS1__, __IPA_UNIT_ID_BTS1__). Checked here, no longer inserted.
    _sc_bsc_declare || {
        mod_hint "start.sh --configure (ou --regen) regenere osmo-bsc.cfg avec sa bts 1"
        mod_fail "aucune « bts 1 » (ipa unit-id $SC_UNIT_ID) dans $BSC_CFG"; return $MOD_RC_FAIL; }
    mod_say "bts 1 (unit-id $SC_UNIT_ID) declaree dans $BSC_CFG"

    [ -r "$SC_BTS_CFG" ] || {
        mod_hint "attendu : $SC_BTS_CFG (VTY $SC_BTS_VTY_PORT, base-port remote $SC_TRX_PORT)"
        mod_fail "configuration du BTS#1 absente"; return $MOD_RC_FAIL; }
    local port; port="$(radio_cfg_val "$SC_BTS_CFG" "osmotrx base-port remote")"
    [ "${port:-$SC_TRX_PORT}" = "$SC_TRX_PORT" ] && mod_say "BTS#1 : $SC_BTS_CFG (TRXD $SC_TRX_PORT)" \
        || mod_say "⚠ $SC_BTS_CFG annonce base-port remote $port, le side-car attend $SC_TRX_PORT"

    if [ ! -r "$SC_MOBILE_CFG" ]; then
        mod_hint "attendu : $SC_MOBILE_CFG (layer2-socket $SC_L2_SOCK, VTY $SC_MOBILE_VTY_PORT)"
        mod_fail "configuration du MS#2 absente"; return $MOD_RC_FAIL
    fi
    local imsi; imsi="$(awk '$1=="imsi"{print $2; exit}' "$SC_MOBILE_CFG" 2>/dev/null)"
    mod_say "MS#2 : $SC_MOBILE_CFG (imsi ${imsi:-?}, socket $SC_L2_SOCK)"
    mod_ok
}

mod_sidecar_cfg_stop() { return 0; }
