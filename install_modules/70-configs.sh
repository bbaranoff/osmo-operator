# 70-configs - Osmocom configuration. `cp -n`: an existing configuration is NEVER
# overwritten (it may have been adapted to the machine), except with REINSTALL=1,
# which backs up /etc/osmocom first.
INST_REGISTER configs "Configuration (/etc/osmocom)"
INST_DEPS[configs]="prereqs"

inst_configs_done() { have_file /etc/osmocom/osmo-bsc.cfg; }
inst_configs_run() {
    mkdir -p /etc/osmocom /var/log/osmocom /var/run/smsc "${OSMOCOM_HOME:-$HOME/.osmocom}/bb" \
        || { inst_fail "impossible de creer les repertoires de configuration"; return $INST_RC_FAIL; }
    if [ "${REINSTALL:-0}" = 1 ]; then
        # Overwrite, but never without a copy: /etc/osmocom.<date> keeps the
        # previous state, as --regen does in start-native.sh.
        local sav="/etc/osmocom.$(date +%Y%m%d-%H%M%S)"
        cp -a /etc/osmocom "$sav" 2>/dev/null && inst_say "sauvegarde : $sav"
        cp -f "${OPERATOR_ROOT:-/opt/GSM/operator}"/configs/*.cfg /etc/osmocom/ 2>/dev/null
        [ -f "${OPERATOR_ROOT:-/opt/GSM/operator}/configs/mobile.cfg" ] && cp -f "${OPERATOR_ROOT:-/opt/GSM/operator}/configs/mobile.cfg" "${OSMOCOM_HOME:-$HOME/.osmocom}/bb/mobile.cfg"
        inst_say "configurations reecrites (--reinstall)"
    else
        cp -n "${OPERATOR_ROOT:-/opt/GSM/operator}"/configs/*.cfg /etc/osmocom/ 2>/dev/null
        [ -f "${OPERATOR_ROOT:-/opt/GSM/operator}/configs/mobile.cfg" ] && cp -n "${OPERATOR_ROOT:-/opt/GSM/operator}/configs/mobile.cfg" "${OSMOCOM_HOME:-$HOME/.osmocom}/bb/mobile.cfg"
        inst_say "configurations deposees (les fichiers existants ont ete conserves)"
    fi
    inst_ok
}
inst_configs_verify() {
    have_dir /etc/osmocom || { inst_fail "/etc/osmocom absent"; return $INST_RC_FAIL; }
    inst_ok
}
