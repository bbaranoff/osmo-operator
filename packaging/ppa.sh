#!/bin/bash
# =============================================================================
#  packaging/ppa.sh - the split repositories, as source packages for a Launchpad PPA
# =============================================================================
#
#  Each of the ten repositories (operator, pbx, no_rf, interface, osmo-gtk, pmos, scripts,
#  configs, calamares, addition) carries its debian/ (arch all, installed into
#  /opt/GSM/<name>). Launchpad takes SOURCE packages only and builds them itself:
#  this script makes them, signed, and uploads them.
#
#      ./ppa.sh                         builds the ten source packages into packaging/ppa/
#                                       (unsigned: a dry run, nothing leaves the machine)
#      ./ppa.sh --key <GPG id>          signs them with your Launchpad key
#      ./ppa.sh --key <id> --upload ppa:<you>/<ppa>     and uploads them (dput)
#      ./ppa.sh --only no_rf,interface  some of them
#      ./ppa.sh --series noble --rev 2  another series / a re-upload of the same commit
#
#  Version: 0.1+git<date>.<commit>~<series><rev> - from git, debian/changelog is rewritten
#  in the copy that is built (the repository is not touched). An upload of a version
#  Launchpad already has is refused: --rev 2.
#
#  Once, before the first upload (see README « PPA »): a Launchpad account, your GPG key
#  registered there, the PPA created. Tools: dpkg-dev, debhelper, dput, gnupg (devscripts
#  for debsign is not needed: dpkg-buildpackage signs).
# -----------------------------------------------------------------------------
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GSM="${GSM_ROOT:-/opt/GSM}"
REPOS="operator pbx no_rf interface osmo-gtk pmos scripts configs calamares addition"
OUT="$HERE/ppa"; KEY=""; PPA=""; ONLY=""; SERIES=noble; REV=1
while [ $# -gt 0 ]; do
    case "$1" in
        --key)    KEY="${2:?}"; shift ;;
        --upload) PPA="${2:?}"; shift ;;
        --only)   ONLY="${2:?}"; shift ;;
        --series) SERIES="${2:?}"; shift ;;
        --rev)    REV="${2:?}"; shift ;;
        --out)    OUT="${2:?}"; shift ;;
        -h|--help) sed -n '2,25p' "$0" | sed 's/^#\{1,2\} \{0,1\}//'; exit 0 ;;
        *) echo "option inconnue : $1 (--help)" >&2; exit 2 ;;
    esac
    shift
done
[ -n "$PPA" ] && [ -z "$KEY" ] && { echo "ppa.sh : --upload demande --key (Launchpad refuse un envoi non signé)" >&2; exit 2; }
case "$PPA" in ''|ppa:*/*) ;; *) echo "ppa.sh : --upload ppa:<identifiant>/<nom du ppa>" >&2; exit 2 ;; esac
for t in dpkg-buildpackage dh git; do command -v "$t" >/dev/null || { echo "outil manquant : $t (apt install dpkg-dev debhelper git)" >&2; exit 1; }; done
[ -z "$PPA" ] || command -v dput >/dev/null || { echo "outil manquant : dput (apt install dput)" >&2; exit 1; }
[ -n "$ONLY" ] && REPOS="${ONLY//,/ }"
mkdir -p "$OUT"
WORK="$(mktemp -d "${TMPDIR:-/var/tmp}/osmo-ppa.XXXXXX")"
trap 'rm -r "$WORK"' EXIT

faits=()
for r in $REPOS; do
    src="$GSM/$r"
    [ -f "$src/debian/control" ] || { echo "ppa.sh : $src/debian/control absent" >&2; exit 1; }
    pkg="$(sed -n 's/^Source: //p' "$src/debian/control")"
    maint="$(sed -n 's/^Maintainer: //p' "$src/debian/control")"
    [ -z "$(git -C "$src" status --porcelain)" ] || echo "ppa.sh : ATTENTION $r a des changements non commités : ils partent dans le paquet"
    sha="$(git -C "$src" rev-parse --short HEAD)"
    jour="$(git -C "$src" log -1 --format=%cd --date=format:%Y%m%d)"
    ver="0.1+git${jour}.${sha}~${SERIES}${REV}"
    d="$WORK/$r/$pkg-$ver"
    mkdir -p "$d"
    tar -C "$src" --exclude=./.git --exclude=./dist -cf - . | tar -C "$d" -xf -
    cat > "$d/debian/changelog" <<EOF
$pkg ($ver) $SERIES; urgency=medium

  * $r at $sha: $(git -C "$src" log -1 --format=%s | cut -c1-70)

 -- $maint  $(date -R)
EOF
    if [ -n "$KEY" ]; then sig=(-k"$KEY"); else sig=(-us -uc); fi
    ( cd "$d" && dpkg-buildpackage -S -sa -d "${sig[@]}" > "$WORK/$r.log" 2>&1 ) \
        || { echo "ppa.sh : $r : la construction du paquet source a échoué" >&2; tail -15 "$WORK/$r.log" >&2; exit 1; }
    cp "$WORK/$r"/"${pkg}_${ver}"* "$OUT"/
    faits+=("$OUT/${pkg}_${ver}_source.changes")
    printf '  %-22s %s\n' "$pkg" "$ver"
done

if [ -z "$PPA" ]; then
    echo "paquets source dans $OUT ($([ -n "$KEY" ] && echo "signés $KEY" || echo "NON signés : --key <id GPG>"))"
    echo "envoi : $0 --key <id GPG> --upload ppa:<identifiant>/<ppa>"
    exit 0
fi
for c in "${faits[@]}"; do dput "$PPA" "$c"; done
echo "envoyés à $PPA : Launchpad compile, suivi sur https://launchpad.net/~$(echo "${PPA#ppa:}" | sed "s|/|/+archive/ubuntu/|")";
