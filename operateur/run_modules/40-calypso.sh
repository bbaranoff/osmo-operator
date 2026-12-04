#!/bin/bash
# run_modules/40-calypso.sh - the emulated Calypso of the gr-gsm chain, DELEGATED to qosmo.
#
# [2026-12-04] The operator does not start QEMU any more: qosmo/run.sh does (qosmocon = QEMU
# -M calypso + romload of the firmware, its PTY, its gdb console). This module calls it with the
# operator's RUN_DIR/LOG_DIR/L1CTL socket, waits for the firmware, and stops it with the bench.
# In the DSP chain start.sh removes it (DSP_MODULES_RETIRES): c54x_exe/run.sh runs dspcon + qosmocon.

MOD_REGISTER calypso "Calypso émulé (qosmo/run.sh : qosmocon)"
MOD_REQUIRED[calypso]=1
MOD_DEPS[calypso]="prereqs"
MOD_TIMEOUT[calypso]=150

_calypso_env() {
    env RUN_DIR="$RUN_DIR" LOG_DIR="$LOG_DIR" L1CTL_SOCK_PATH="${L1CTL_SOCK_PATH:-/tmp/osmocom_l2}" \
        CALYPSO_NO_ATTACH=1 NO_COLOR=1 "$@"
}

mod_calypso_check() {
    [ -x "${QOSMO_RUN:-}" ] || { mod_hint "qosmo absent ? QOSMO_RUN=<qosmo>/run.sh (environnement/bench.env)"
                                 mod_fail "lanceur du Calypso introuvable : ${QOSMO_RUN:-<non défini>}"
                                 return $MOD_RC_FAIL; }
    mod_ok
}

mod_calypso_status() { have_proc "qemu-system-arm.*calypso" && [ -S "${L1CTL_SOCK_PATH:-/tmp/osmocom_l2}" ]; }

mod_calypso_start() {
    mod_say "lanceur  : $QOSMO_RUN"
    if ! _calypso_env bash "$QOSMO_RUN" --no-attach; then
        modb_tail "${LOG_DIR}/osmocon.log" 15
        mod_hint "bash $QOSMO_RUN --status ; journaux : ${LOG_DIR}/mod/{qemu,pty,osmocon}.log"
        mod_fail "qosmo/run.sh a échoué"
        return $MOD_RC_FAIL
    fi
    mod_ok
}

mod_calypso_stop() { _calypso_env bash "$QOSMO_RUN" --stop >/dev/null 2>&1; return 0; }
