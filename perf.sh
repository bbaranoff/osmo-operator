#!/bin/bash
# Low-latency DSP bench defaults. start.sh sources this after reading the
# operator's environment and /etc/default/osmo-banc. Run it directly to
# start the DSP bench with this profile enabled.
if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    exec env OSMO_DSP_PERF=1 bash "$(dirname -- "${BASH_SOURCE[0]}")/start.sh" --dsp "$@"
fi

: "${PONT_DONE_TOT=1}"              # finish DSP phase B in parallel with the ARM
: "${PONT_DSP_SLICE=0}"             # let the C54x core choose its yield boundaries
: "${CALYPSO_PONT_EVENT_WAKE=1}"     # wake the lockstep timer on phase A / ARM EOI
: "${CALYPSO_REJEU_ENREG=0}"        # opt in to TCH replay capture when diagnosing
export PONT_DONE_TOT PONT_DSP_SLICE CALYPSO_PONT_EVENT_WAKE CALYPSO_REJEU_ENREG
