#!/bin/bash
# =============================================================================
# start_ms.sh - THE MOBILE ALONE: the emulated phone (DSP, layer1, osmocom-bb mobile).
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
#   ./start_ms.sh [options de start.sh]   same options for the three (--bts by default)
#   ./start_ms.sh --stop                  stops THIS perimeter only
#   ./start_ms.sh --status
# =============================================================================
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
PHASE=ms
. "${OPERATOR_ROOT:-/opt/GSM/operator}/scripts/start-phase.sh"
