#!/bin/bash
# osmo-fonds-menage.sh [--voir] [ROOT] - THE BACKGROUNDS OF THE BENCH, AND NO OTHER.
#
# For every account and every mode (the choice list of the settings is
# system-wide), only the beacon pictures stay on offer:
#   Clair            /usr/share/backgrounds/osmo-balise/jour.png
#   Sombre           /usr/share/backgrounds/osmo-balise/soir.png
#   Ondes            .../<empreinte>/demarre.png    beacon green, the waves
#   Lumiere rouge    .../<empreinte>/demarrage.png  beacon red, no waves
# (the last two exist once tools/osmo-balise-pose.sh has built the variants;
# osmo-balise switches between them by itself with the bench.)
# Everything else leaves /usr/share/backgrounds - the Ubuntu pictures, the
# gsm-lab-* ones (among them the one with the drawn TDMA frame and its
# timeslots) - EXCEPT a file a system default still names (dconf, schema
# overrides): removing it would leave a black desktop.
# Run by the ISO build (iso_modules/86-finitions.sh) and by update.sh.
#   --voir   only lists what would be removed
set -u
VOIR=0; [ "${1:-}" = --voir ] && { VOIR=1; shift; }
ROOT="${1:-/}"; ROOT="${ROOT%/}"
B="$ROOT/usr/share/backgrounds"
P="$ROOT/usr/share/gnome-background-properties"
[ -f "$B/osmo-balise/jour.png" ] || { echo "fonds : pas de balise dans $B/osmo-balise - rien n est retire"; exit 0; }
[ "$VOIR" = 1 ] || [ "$(id -u)" = 0 ] || { echo "fonds : root requis" >&2; exit 1; }

garder="$(grep -rhoE '/usr/share/backgrounds/[^"'"'"' <]+' "$ROOT/etc/dconf" "$ROOT"/usr/share/glib-2.0/schemas/*.override 2>/dev/null | sort -u)"
n=0
while IFS= read -r -d '' f; do
    rel="/usr/share/backgrounds/${f#"$B"/}"
    case "$rel" in /usr/share/backgrounds/osmo-balise/*) continue ;; esac
    grep -qxF "$rel" <<<"$garder" && continue
    if [ "$VOIR" = 1 ]; then echo "  retirerait $rel"; else unlink "$f"; fi
    n=$((n + 1))
done < <(find "$B" -mindepth 1 \( -type f -o -type l \) -print0)
[ "$VOIR" = 1 ] && { echo "fonds : $n image(s) seraient retiree(s)"; exit 0; }
find "$B" -mindepth 1 -type d -empty -delete 2>/dev/null

# the choice list of the settings: ours only
mkdir -p "$P"
find "$P" -maxdepth 1 -type f -name '*.xml' -delete
var="$(ls -d "$B"/osmo-balise/*/ 2>/dev/null | head -1)"; var="${var%/}"
entree() {   # entree NAME FILE (path inside ROOT)
    [ -f "$ROOT$2" ] || return 0
    printf '  <wallpaper deleted="false">\n    <name>%s</name>\n    <filename>%s</filename>\n    <filename-dark>%s</filename-dark>\n    <options>zoom</options>\n    <shade_type>solid</shade_type>\n    <pcolor>#0b1020</pcolor>\n    <scolor>#0b1020</scolor>\n  </wallpaper>\n' "$1" "$2" "$2"
}
{
    printf '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE wallpapers SYSTEM "gnome-wp-list.dtd">\n<wallpapers>\n'
    entree "Clair" /usr/share/backgrounds/osmo-balise/jour.png
    entree "Sombre" /usr/share/backgrounds/osmo-balise/soir.png
    if [ -n "$var" ]; then
        entree "Ondes" "${var#"$ROOT"}/demarre.png"
        entree "Lumiere rouge" "${var#"$ROOT"}/demarrage.png"
    fi
    printf '</wallpapers>\n'
} > "$P/osmo-fonds.xml"
echo "fonds : $n image(s) retiree(s), $(grep -c '<name>' "$P/osmo-fonds.xml") fond(s) proposes ($P/osmo-fonds.xml)"
