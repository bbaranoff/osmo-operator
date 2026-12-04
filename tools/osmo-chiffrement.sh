#!/bin/bash
# osmo-chiffrement.sh [a5 0 | a5 1 | a5 3 | ...] - the ciphering of the bench, in one place.
#
# Without argument: prints the current value (globals.conf, else osmo-msc.cfg).
# With one: writes ENCRYPTION in globals.conf (read by start.sh --regen), rewrites the
# "encryption a5 ..." line of osmo-msc.cfg and osmo-bsc.cfg (read at the next start without --regen)
# and, when the MSC and the BSC are running, applies it at once through their VTY - no restart.
#
# Used by the console (tools/osmo-ms-pont.py, list "Chiffrement" of the settings button, next to "Demarrer le banc").
# A5/0 is what the TI firmware (Magnetite) needs for a call: see doc/magnetite.md.
set -u
REPO="$(cd "$(dirname "$0")/.." && pwd)"
GLOBALS="$REPO/globals.conf"
CFG="${OSMO_CFG_DIR:-/etc/osmocom}"

courant() {
    local v=""
    [ -r "$GLOBALS" ] && v="$(sed -n 's/^ENCRYPTION="\{0,1\}\([^"#]*\)"\{0,1\}.*/\1/p' "$GLOBALS" | tail -1)"
    [ -z "$v" ] && [ -r "$CFG/osmo-msc.cfg" ] && v="$(sed -n 's/^ *encryption \(a5 .*\)$/\1/p' "$CFG/osmo-msc.cfg" | head -1)"
    echo "${v:-a5 1}" | sed 's/ *$//'
}

[ "$#" -eq 0 ] && { courant; exit 0; }
V="$*"
case "$V" in
    "a5 "[0-4]*) ;;
    *) echo "usage: $0 [a5 0 | a5 1 | a5 3 | a5 0 1 3]" >&2; exit 2 ;;
esac
echo "$V" | grep -Eq '^a5( [0-4])+$' || { echo "valeur refusee : $V" >&2; exit 2; }

if [ -w "$GLOBALS" ]; then
    if grep -q '^ENCRYPTION=' "$GLOBALS"; then
        sed -i "s|^ENCRYPTION=.*|ENCRYPTION=\"$V\"|" "$GLOBALS"
    else
        echo "ENCRYPTION=\"$V\"" >> "$GLOBALS"
    fi
    echo "globals.conf : ENCRYPTION=\"$V\""
fi
for f in osmo-msc.cfg osmo-bsc.cfg; do
    [ -w "$CFG/$f" ] || { echo "$f : non modifiable (droits ?)"; continue; }
    sed -i "s|^\( *\)encryption a5 .*|\1encryption $V|" "$CFG/$f"
    echo "$f : encryption $V"
done
# at once, when they run (VTY of the MSC 4254, of the BSC 4242)
for p in 4254 4242; do
    r="$( (printf 'enable\nconfigure terminal\nnetwork\nencryption %s\nend\nshow running-config\n' "$V"; sleep 1) \
          | nc -q1 127.0.0.1 "$p" 2>/dev/null | grep -a '^ encryption a5' | head -1)"
    n=MSC; [ "$p" = 4242 ] && n=BSC
    if [ -n "$r" ]; then echo "$n en marche :$r (applique a chaud)"; else echo "$n arrete : pris au prochain demarrage"; fi
done
