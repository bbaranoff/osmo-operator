#!/bin/bash
# packaging/osmo-deb-rentrer.sh <from> <cache> - bring the packages a build produced
# (osmo-build-*.deb of <from>) back into a .deb cache, ONE VERSION PER PACKAGE: what comes
# in replaces the other versions of the same name and architecture (another commit, the
# former 0.git). Without this a cache that follows moving trees keeps every qosmo it ever
# saw (760 MB each). Used by build.sh (host cache) and the workflows (actions/cache).
set -euo pipefail
[ $# -eq 2 ] || { echo "usage : $0 <dossier des paquets produits> <cache>" >&2; exit 2; }
de="$1"; cache="$2"; n=0
mkdir -p "$cache"
for f in "$de"/osmo-build-*.deb; do
    [ -e "$f" ] || continue
    b="$(basename "$f")"; nom="${b%%_*}"; arch="${b##*_}"
    find "$cache" -maxdepth 1 -name "${nom}_*_${arch}" ! -name "$b" -print -delete | sed 's/^/  retire du cache : /'
    cp -f "$f" "$cache/"
    n=$((n + 1))
done
echo "$n paquet(s) rentres dans $cache"
