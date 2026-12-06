# 05-run-sh.sh - part of start.sh (run.sh resolution, DSP bench, audio)
# Sourced by start.sh in the main shell: same order, same variables.
: "${MS_COUNT:=2}"
: "${HOST_IP:=127.0.0.1}"
mkdir -p "$RUN_DIR" "$LOG_DIR" /root/.osmocom/bb 2>/dev/null || true
# The live logs of a run stay on the tmpfs (inotify for tmux, and up to
# 800 MB/h: see environment/paths.env) - /opt/log, where all our logs are,
# gets a link to them.
if [ -d /opt/log ] && [ "$LOG_DIR" != /opt/log ]; then ln -sfn "$LOG_DIR" /opt/log/banc 2>/dev/null || true; fi
# --- 2. path / binary detection -----------------------------------------------
say_begin "Resolution des lanceurs"
# RUN_SH (explicit, else operator/operateur/run.sh) brings up the OPERATOR: core,
# BTS, side-car, tmux. The Calypso chain is never in its plan when start.sh runs it:
#   DSP chain     DSP_MODULES_RETIRES (calypso, l2), then c54x_exe/run.sh --dsp, --qosmo, --norf
#                 (14-demarrage.sh, phases 3 to 5)
#   gr-gsm chain  calypso, l2, gsmtap skipped, then qosmo/run.sh and « --only l2,gsmtap »
#                 (15-fin.sh, phases 4 and 5)
# BANC_DSP=<path> to designate another one; BANC_DSP=none disables it.
DSP_BANC=0
DSP_MODULES_RETIRES="calypso,l2"
# --no-sidecar (NO_SIDECAR=1, implied by --lora): no BTS#1 fake_trx, no MS#2,
# no GPRS modem on it. On a LoRa bench the second radio set only costs CPU:
# with it the DSP bridge logged "horloge lente (x1.6)" and MS#1 lost the cell.
SIDECAR_MODULES="sidecar-cfg,sidecar-faketrx,sidecar-bts,sidecar-pcu,sidecar-trxcon,sidecar-mobile,modem-trxcon,modem-gprs"
[ "${NO_SIDECAR:-0}" = 1 ] && DSP_MODULES_RETIRES="$DSP_MODULES_RETIRES,$SIDECAR_MODULES"
# RUN_SKIP (start.sh --config: the run.sh modules unchecked in the menu).
[ -n "${RUN_SKIP:-}" ] && DSP_MODULES_RETIRES="$DSP_MODULES_RETIRES,$RUN_SKIP"
: "${BANC_DSP:=$GSM_ROOT/c54x_exe/run.sh}"
# Multithreading (default; --no-multithreading turns it off): c54x_exe --plan
# runs its jobs one process per CPU core (src/multi.c). Off = COEURS=1, read by
# c54x_exe --plan and balayage.sh. An explicit COEURS still wins.
if [ "${MULTITHREADING:-1}" = 1 ]; then
    : "${COEURS:=0}"
else
    : "${COEURS:=1}"
fi
export COEURS
if [ "${DSP_MODE:-0}" = 1 ] && [ "$BANC_DSP" != none ] && [ -x "$BANC_DSP" ]; then
    DSP_BANC=1
elif [ "${DSP_MODE:-0}" = 1 ] && [ "$BANC_DSP" != none ]; then
    # The default is the DSP, but without its bench: say so, and the gr-gsm
    # chain takes over (CALYPSO_BRIDGE stays `pont`).
    printf '  %s!%s banc DSP absent (%s) - couche 1 gr-gsm a la place\n' "${C_KO:-}" "${C_Z:-}" "$BANC_DSP" >&2
fi
if [ "$DSP_BANC" = 1 ]; then
    : "${CALYPSO_BRIDGE:=none}"
fi
: "${CALYPSO_BRIDGE:=pont}"
# [2026-12-04] THREE LAUNCHERS, one per repository, each for its own part:
#   RUN_SH     operator/operateur/run.sh        the operator (core network, BTS, side-car, tmux)
#   QOSMO_RUN  qosmo/run.sh                     qosmocon: QEMU -M calypso + firmware (gr-gsm chain)
#   BANC_DSP   c54x_exe/run.sh                  --dsp (dspcon) --qosmo (qosmocon + mobile) --norf
# RUN_ROOT stays the qosmo tree (its build/: qemu-system-arm, qosmocon).
: "${RUN_SH:=$OPERATOR_ROOT/operateur/run.sh}"   # [2026-12-06] the operator repository
: "${QOSMO_RUN:=${OQC_ROOT:-$GSM_ROOT/${CALYPSO_FORK:-qosmo}}/run.sh}"
export QOSMO_RUN
for _l in "$RUN_SH" "$QOSMO_RUN"; do
    if [ ! -x "$_l" ]; then
        say_end "FAIL" "$C_KO" "Resolution des lanceurs" "$_l introuvable ou non executable"
        exit 1
    fi
done
unset _l
say_end " OK " "$C_OK" "Resolution des lanceurs" "operateur $RUN_SH ; qosmo $QOSMO_RUN ; dsp $BANC_DSP"
RUN_ROOT="$(dirname "$QOSMO_RUN")"

# ── THE DSP BENCH: ITS VOCABULARY ──────────────────────────────────────────
# c54x_exe/run.sh only takes --stop | --status | --logs | --step N, nothing
# else: passing it --profile makes it exit on "option inconnue".
# The core network, the BTS and the side-car stay brought up by the fork's
# plan; this bench only provides the Calypso chain (its five steps).
# STOPPING DOES NOT REQUIRE --dsp. DSP_BANC is 0 when --dsp is not typed
# again, but c54x_exe, QEMU, osmocon, the mobile and pont.py would still hold
# the ports 5700-5702 and /tmp/calypso_dsp.sock. So the bench is stopped as
# soon as it exists; its --stop does no harm when it is not running.
#
# ⚠️ EXPLICIT MODE=dsp ON EVERY CALL. start-native exports its own MODE (the
# profile: "faketrx-qemu"), and c54x_exe/run.sh reads the SAME variable to
# choose dsp|grgsm. Without it, it exits on
#     [run] ECHEC : MODE=faketrx-qemu inconnu (dsp|grgsm)
# and the bench is not stopped - silently, since the caller ignores its
# return code. Two scripts, two meanings for the same name: the bench's one
# is not renamed (run_real.sh and habits use it), the value is set each time.
# PulseAudio lightened at every start: speech-dispatcher stopped, speex
# canceller instead of webrtc, osmo_rec in 8 kHz mono (lib/audio.sh,
# alleger_audio). audio-chain.sh is idempotent; AUDIO_ALLEGER=0 to leave
# everything alone, AUDIO_AEC_METHOD=webrtc to keep the webrtc canceller.
audio_start() {
    [ -f "$OPERATOR_ROOT/scripts/audio-chain.sh" ] || return 0
    say_begin "Audio (PulseAudio allege)"
    if bash "$OPERATOR_ROOT/scripts/audio-chain.sh" 5 >/opt/log/osmo-audio-chain.log 2>&1; then
        say_end " OK " "$C_OK" "Audio (PulseAudio allege)" "journal /opt/log/osmo-audio-chain.log"
    else
        say_end " !! " "$C_KO" "Audio (PulseAudio allege)" "voir /opt/log/osmo-audio-chain.log"
    fi
}

