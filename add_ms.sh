#!/bin/bash
# =============================================================================
# add_ms.sh - ONE MORE MOBILE ON THE NETWORK (after start_core.sh, start_ran.sh
# and, if wanted, start_ms.sh): one more emulated C123 with its own SIM, on the
# air of the bench. tools/osmo-ms-ajouter.sh does the work.
#
#   ./add_ms.sh               switch one more phone on (its window opens)
#   ./add_ms.sh --stop [N]    switch phone N off - all the added ones without N
#   ./add_ms.sh --status      the added phones: N, IMSI, number
# Its stop only takes the added phones: the mobile of the bench, the radio and
# the core go on.
# =============================================================================
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
T="$HERE/tools/osmo-ms-ajouter.sh"
case "${1:-}" in
    --stop)   exec bash "$T" retirer "${2:-tous}" ;;
    --status) exec bash "$T" liste ;;
    ""|--sans-ecran) exec bash "$T" ajouter "$@" ;;
    *) sed -n '7,9p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
