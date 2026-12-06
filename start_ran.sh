#!/bin/bash
# =============================================================================
# start_ran.sh - THE RADIO ALONE: the emulated Calypso that is the radio of the BTS (instance 1).
#
# start.sh cut in three, each with its own perimeter - and its own stop:
#   start_core.sh   the core network                (phase 1 of start.sh)
#   start_ran.sh    the radio: the Calypso of the BTS (phase 2, --bts)
#   start_ms.sh     the mobile                        (phase 3)
#   add_ms.sh       one more mobile on the air        (tools/osmo-ms-ajouter.sh)
# In that order; each one leaves what is BELOW it running, at start as at
# stop: the mobile stopped, the radio and the core go on; the radio stopped,
# the core goes on. start.sh itself is unchanged: the three, one after the other.
#
#   ./start_ran.sh [options de start.sh]   same options for the three (--bts by default)
#   ./start_ran.sh --stop                  stops THIS perimeter only
#   ./start_ran.sh --status
# =============================================================================
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
PHASE=ran
. "${OPERATOR_ROOT:-/opt/GSM/operator}/scripts/start-phase.sh"
