# 15-fin.sh - part of start.sh: the gr-gsm chain, phases 2 to 5 (the DSP chain ends in 14-demarrage.sh)
# Sourced by start.sh in the main shell: same order, same variables.
#
#   2 OPERATEUR  operateur/run.sh without the Calypso (calypso, l2, gsmtap)
#   3 DSP        none: the gr-gsm layer 1 is in QEMU (shunt)
#   4 QOSMO      qosmo/run.sh: qosmocon = QEMU -M calypso + firmware; then the mobile (operateur l2, gsmtap)
#   5 NORF       norf pont --grgsm: the bridge osmo-bts-trx <-> gr-gsm L1 (PONT_GRGSM, 09-mobile-cfg-tmux.sh)
# then the tmux session of the operator.
_skip="calypso,l2,gsmtap"
[ "${NO_SIDECAR:-0}" = 1 ] && _skip="$_skip,$SIDECAR_MODULES"
[ -n "${RUN_SKIP:-}" ] && _skip="$_skip,$RUN_SKIP"
_op_args=("${RUN_ARGS[@]}" --skip "$_skip" --no-attach)   # run.sh keeps the LAST --skip
_l2_args=(--profile "$CALYPSO_PROFILE" --only l2,gsmtap --no-attach)
[ "$DRY" -eq 1 ] && _l2_args+=(--dry-run)
if [ $DRY -eq 1 ]; then
    say_begin "Phases 2 a 5"
    say_end " -- " "$C_DIM" "Phases 2 a 5" "dry-run"
    printf '  2 OPERATEUR  CALYPSO_PROFILE=%s bash %s %s\n' "$CALYPSO_PROFILE" "$RUN_SH" "${_op_args[*]}"
    printf '  3 DSP        (gr-gsm : pas de DSP)\n'
    printf '  4 QOSMO      bash %s ; bash %s %s\n' "$QOSMO_RUN" "$RUN_SH" "${_l2_args[*]}"
    printf '  5 NORF       norf pont --grgsm   (%s)\n' "${PONT_GRGSM:-pas de pont}"
    exit 0
fi

phase_banc 2 "OPERATEUR" "STP HLR MGW MSC BSC GGSN SGSN PCU Asterisk SMSC, BTS ($RUN_SH)"
audio_start
env CALYPSO_PROFILE="$CALYPSO_PROFILE" bash "$RUN_SH" "${_op_args[@]}" || exit 1
banc_apres_lancement

phase_banc 3 "DSP" "aucun : chaine gr-gsm, la couche 1 est dans QEMU"

phase_banc 4 "QOSMO" "qosmocon : QEMU -M calypso + firmware ($QOSMO_RUN), puis le mobile"
env RUN_DIR="$RUN_DIR" LOG_DIR="$LOG_DIR" QEMU_ICOUNT="${QEMU_ICOUNT:-}" QEMU_ASM="$([ "${ASSEMBLY_LOGS:-0}" = 1 ] && echo 1)" \
    bash "$QOSMO_RUN" || exit 1
env CALYPSO_PROFILE="$CALYPSO_PROFILE" bash "$RUN_SH" "${_l2_args[@]}" || exit 1

phase_banc 5 "NORF" "norf pont --grgsm : osmo-bts-trx <-> couche 1 gr-gsm"
if [ -n "${PONT_GRGSM:-}" ]; then
    pkill -f "$PONT_GRGSM" 2>/dev/null; sleep 1
    ( exec setsid env PONT_PY="$PONT_GRGSM" PYTHONUNBUFFERED=1 "$NO_RF_ROOT/pont/norf.py" pont --grgsm ) >/dev/shm/pont.log 2>&1 &
    disown $! 2>/dev/null || true
    say_begin "Pont gr-gsm"
    say_end " OK " "$C_OK" "Pont gr-gsm" "pid $! ; journal /dev/shm/pont.log"
else
    printf '  pas de pont (CALYPSO_BRIDGE=%s)\n' "${CALYPSO_BRIDGE:-}"
fi
unset _skip _op_args _l2_args

_sess="${TMUX_SESSION:-calypso}"
if [ -t 1 ] && [ "${CALYPSO_NO_ATTACH:-0}" != 1 ] && [ -z "${TMUX:-}" ] && tmux has-session -t "$_sess" 2>/dev/null; then
    printf '\n  connexion a la session %s…  (Ctrl-b d pour detacher)\n\n' "$_sess"
    exec tmux attach -t "$_sess"
fi
exit 0
