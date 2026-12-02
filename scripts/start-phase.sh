# scripts/start-phase.sh - sourced by start_core.sh, start_ran.sh, start_ms.sh
# (PHASE and HERE set). One phase of start.sh (OSMO_PHASE, see
# startup_scripts/14-demarrage.sh), and the stop of that perimeter only.
BANC_DSP="${BANC_DSP:-/opt/GSM/c54x_exe/run.sh}"
[ "$(id -u)" = 0 ] || exec sudo -E "$0" "$@"

_vivant() {   # _vivant N : the DSP of instance N runs
    local d="/tmp/c54x-pont$([ "$1" = 1 ] || echo "$1")" p
    p="$(cat "$d/dsp.pid" 2>/dev/null)"; [ -n "$p" ] && kill -0 "$p" 2>/dev/null
}
# instance 1 is the RADIO of the BTS (--bts) and not the mobile of the classic bench
_radio() { [ -s /tmp/c54x-pont/transceiver.log ] || grep -aq 'BTS MODE' /tmp/c54x-pont/osmocon.log 2>/dev/null; }
_dit() { printf '  %s\n' "$*"; }

case "${1:-}" in
    --stop)
        case "$PHASE" in
            core)   # the daemons of the network; the Calypso chain is not touched
                OSMO_PHASE=core exec "$HERE/start.sh" --stop ;;
            ran)
                if _vivant 1 && _radio; then
                    # c54x_exe/run.sh --stop of instance 1 also takes down what hangs
                    # on that radio (the mobile, instance 2, and the second radio)
                    MODE=dsp OSMO_TRX=1 bash "$BANC_DSP" --stop
                    _dit "radio arretee (le mobile qui en dependait aussi) ; le coeur tourne toujours"
                elif _vivant 1; then
                    _dit "BTS classique : la radio (osmo-bts-trx) fait partie du coeur - start_core.sh --stop. Rien d arrete."
                else
                    _dit "pas de radio en marche"
                fi ;;
            ms)
                if _vivant 2; then
                    INSTANCE=2 AIR=1 OSMO_TRX=0 MODE=dsp bash "$BANC_DSP" --stop
                    _dit "mobile arrete (instance 2) ; la radio et le coeur tournent toujours"
                elif _vivant 1 && ! _radio; then
                    MODE=dsp bash "$BANC_DSP" --stop
                    _dit "mobile et pont arretes (instance 1) ; le coeur et sa BTS tournent toujours"
                else
                    _dit "pas de mobile en marche"
                fi ;;
        esac
        exit 0 ;;
    --status)
        case "$PHASE" in
            core) for u in osmo-hlr osmo-msc osmo-bsc osmo-stp osmo-mgw osmo-sgsn osmo-ggsn; do
                      pgrep -x "$u" >/dev/null && _dit "$u : en marche" || _dit "$u : arrete"
                  done ;;
            ran)  _vivant 1 && _radio && _dit "radio (Calypso TRX, instance 1) : en marche" || _dit "radio Calypso : arretee" ;;
            ms)   if _vivant 2; then _dit "mobile (instance 2) : en marche"
                  elif _vivant 1 && ! _radio; then _dit "mobile (instance 1, BTS classique) : en marche"
                  else _dit "mobile : arrete"; fi ;;
        esac
        exit 0 ;;
esac

# THE SAME OPTIONS FOR THE THREE: the ones given, else those of the bench
# (OSMO_BANC_ARGS of /etc/default/osmo-banc), else --bts - the mode where the
# radio and the mobile are two Calypsos, hence two phases.
if [ $# -eq 0 ]; then
    _a="$(sed -n 's/^OSMO_BANC_ARGS=//p' /etc/default/osmo-banc 2>/dev/null | tail -1 | sed 's/^"\(.*\)"$/\1/')"
    # shellcheck disable=SC2086
    set -- ${_a:---bts}
fi
OSMO_PHASE="$PHASE" exec "$HERE/start.sh" --no-attach "$@"
