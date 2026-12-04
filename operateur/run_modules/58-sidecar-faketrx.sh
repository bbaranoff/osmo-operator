. "$(dirname "${BASH_SOURCE[0]}")/_lib/radio.sh"
. "$(dirname "${BASH_SOURCE[0]}")/_lib/modem.sh"

MOD_REGISTER sidecar-faketrx "Transceiver simulé du BTS#1"
MOD_REQUIRED[sidecar-faketrx]=1
MOD_DEPS[sidecar-faketrx]="sidecar-cfg"
MOD_TIMEOUT[sidecar-faketrx]=20

: "${FAKETRX_PY:=${OSMOCOM_BB:-${GSM_ROOT}/osmocom-bb}/src/target/trx_toolkit/fake_trx.py}"
: "${FAKETRX_PYTHON:=python3}"

mod_sidecar_faketrx_check() {
    command -v "$FAKETRX_PYTHON" >/dev/null 2>&1 || {
        mod_fail "interpréteur introuvable : $FAKETRX_PYTHON"; return $MOD_RC_FAIL; }
    [ -r "$FAKETRX_PY" ] || {
        mod_hint "posez FAKETRX_PY (trx_toolkit/fake_trx.py d'osmocom-bb)"
        mod_fail "fake_trx.py illisible : $FAKETRX_PY"; return $MOD_RC_FAIL; }
    local p ports="$SC_TRX_PORT $SC_BB_PORT"
    modem_enabled && ports="$ports $MODEM_BB_PORT"
    for p in $ports; do
        if radio_udp_bound "$p" && ! radio_alive sidecar-faketrx; then
            mod_hint "ss -uanp | grep :$p — arrêtez le tenant, ou décalez SC_TRX_PORT/SC_BB_PORT"
            mod_fail "port UDP $p déjà pris par un autre processus"; return $MOD_RC_FAIL
        fi
    done
    mod_ok
}

mod_sidecar_faketrx_status() { radio_alive sidecar-faketrx; }

mod_sidecar_faketrx_start() {
    radio_dirs
    local log; log="$(radio_log sidecar-faketrx)"
    mod_say "fake_trx -P $SC_TRX_PORT (BTS#1) -p $SC_BB_PORT (bande de base)"
    # Second MS on the same BTS#1: the GPRS modem. fake_trx multiplexes itself
    # (--trx NAME@ADDR:PORT, independent transceiver); the modem's trxcon on that port.
    local -a extra=()
    if modem_enabled; then
        extra=(--trx "MODEM@${TRX_BB_IP}:${MODEM_BB_PORT}")
        mod_say "second MS (modem GPRS) : --trx ${TRX_BB_IP}:${MODEM_BB_PORT}"
    fi
    # More MS (osmo-operator scripts/ms-flotte.sh, start.sh FLOTTE_FAKETRX=N):
    # the FIRST MS of fake_trx is implicit (-p, MS#2); each extra one is its own
    # --trx, trxcon + mobile started by ms-flotte.sh once the stack is up.
    local _k
    for _k in $(seq 1 "${FLOTTE_FAKETRX:-0}"); do
        extra+=(--trx "FLOTTE$_k@${TRX_BB_IP}:$(( ${FLOTTE_FAKETRX_PORT0:-6900} + 10 * (_k - 1) ))")
    done
    [ "${FLOTTE_FAKETRX:-0}" -gt 0 ] && mod_say "MS supplementaires (flotte) : ${FLOTTE_FAKETRX} x --trx a partir de ${FLOTTE_FAKETRX_PORT0:-6900}"
    mod_say "journal  : $log"
    setsid stdbuf -oL -eL "$FAKETRX_PYTHON" "$FAKETRX_PY" \
        -b "$TRX_BIND_IP" -R "$TRX_BTS_IP" -r "$TRX_BB_IP" \
        -P "$SC_TRX_PORT" -p "$SC_BB_PORT" "${extra[@]}" >>"$log" 2>&1 </dev/null &
    radio_save_pid sidecar-faketrx $!
    mod_ok
}

mod_sidecar_faketrx_wait() {
    local log; log="$(radio_log sidecar-faketrx)"
    wait_until "${MOD_TIMEOUT[sidecar-faketrx]}" "port UDP $SC_TRX_PORT (côté BTS#1)" \
        radio_udp_bound "$SC_TRX_PORT" || {
        modb_tail "$log" 20
        mod_hint "fake_trx a-t-il démarré ? $log"
        mod_fail "port $SC_TRX_PORT jamais lié"; return $MOD_RC_FAIL; }
    wait_until 10 "port UDP $SC_BB_PORT (côté bande de base)" \
        radio_udp_bound "$SC_BB_PORT" || {
        mod_fail "côté BTS lié mais pas le côté bande de base ($SC_BB_PORT)"
        return $MOD_RC_FAIL; }
    mod_ok
}

mod_sidecar_faketrx_stop() { radio_kill sidecar-faketrx; return 0; }
