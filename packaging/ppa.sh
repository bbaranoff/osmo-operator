#!/bin/bash
# packaging/ppa.sh - the PPA lives in its own repository now: osmo-ppa
# (https://github.com/bbaranoff/osmo-ppa: ppa.sh, the workflow that sends to Launchpad, the README).
# This runs it from the neighbouring clone, with the same arguments.
P="${OSMO_PPA_ROOT:-${GSM_ROOT:-/opt/GSM}/osmo-ppa}/ppa.sh"
[ -x "$P" ] || { echo "ppa.sh : dépôt osmo-ppa absent ($P) : git clone https://github.com/bbaranoff/osmo-ppa ${GSM_ROOT:-/opt/GSM}/osmo-ppa" >&2; exit 1; }
exec "$P" "$@"
