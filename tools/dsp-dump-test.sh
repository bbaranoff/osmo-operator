#!/bin/bash
# dsp-dump-test.sh - THE FULL DSP DUMP, IN THE EMULATION, AGAINST THE REAL ROM.
#
# Starts the osmocom-bb firmware compal_dsp_dump on a lone instance (7 by default, not the one of
# the Firmware page), waits for the last line of PROM3 (about four minutes), compares every word
# with the dump made on a real phone (tools/dsp-dump-diff.py) and stops the instance.
#
#   tools/dsp-dump-test.sh [--garder]      --garder : leave the instance running at the end
#
# Exit status: the one of dsp-dump-diff.py (0 = every ROM word read is the real one; a few words
# "absents" are lines of the console cut by osmocon's own messages, not wrong reads).
# The text of the dump is kept in /tmp/c54x-pont<N>/dsp-dump.txt.
set -u
ICI="$(cd "$(dirname "$0")" && pwd)"
export OSMO_FW_INSTANCE="${DSP_DUMP_INSTANCE:-7}"
J="/tmp/c54x-pont$OSMO_FW_INSTANCE/osmocon.log"
"$ICI/osmo-firmware-seul.sh" start compal_e88 compal_dsp_dump.highram.elf 2>&1 | tail -1
echo "dump en cours (environ 4 minutes) : $J"
n=0; vu=""
until grep -a -q '39ff0 :' "$J" 2>/dev/null; do
    sleep 5; n=$((n + 1))
    [ "$n" -gt 180 ] && { echo "pas de fin de dump apres 15 minutes"; break; }
    s="$(grep -a -o 'DSP dump: [A-Za-z0-9]*' "$J" 2>/dev/null | tail -1)"
    [ -n "$s" ] && [ "$s" != "$vu" ] && { echo "  $s"; vu="$s"; }
done
sleep 3
T="/tmp/c54x-pont$OSMO_FW_INSTANCE/dsp-dump.txt"
R="$("$ICI/dsp-dump-diff.py" "$J" --texte "$T")"; rc=$?
# THE WHOLE DUMP first (registers, DROM, PDROM, PROM0..3: 8 200 lines), the verdict last, where the
# window stops. DSP_DUMP_COURT=1: the verdict only.
[ "${DSP_DUMP_COURT:-0}" = 1 ] || grep -a -E '^(DSP |[0-9a-f]{5} : )' "$T"
echo; echo "== comparaison avec la vraie ROM (c54x_exe/rom/calypso_dsp.txt) =="
echo "$R"
echo "texte du dump : /tmp/c54x-pont$OSMO_FW_INSTANCE/dsp-dump.txt"
[ "${1:-}" = --garder ] || "$ICI/osmo-firmware-seul.sh" stop 2>&1 | tail -1
exit $rc
