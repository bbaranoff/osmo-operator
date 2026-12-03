#!/bin/bash
# =============================================================================
# split-grgsm-venv.sh - THE BENCH'S GNU Radio, gr-osmosdr AND gr-gsm AS THREE
# .deb, cut out of the venv package WITHOUT recompiling anything.
#
# The Dockerfile (stage grgsm-venv, scripts/build_gnuradio.sh) builds the three
# into one venv, /root/.env, and osmo-deb snapshots it whole:
#     osmo-build-grgsm-venv_1.git~<suite>_<arch>.deb
# These are OUR builds (GNU Radio 3.10 against numpy<2, gr-gsm with
# patches/grgsm-receiver-publish-bsic-fn.patch): Ubuntu's gnuradio / gr-osmosdr
# / gr-gsm packages are NOT them. This script sorts the files of that package
# into three, by the paths each project installs:
#
#     osmo-build-gnuradio_<ver>~<suite>_<arch>.deb     the venv itself, GNU
#                                 Radio, numpy, matplotlib, PyQt... (all the rest)
#     osmo-build-gr-osmosdr_<ver>~<suite>_<arch>.deb   Depends: osmo-build-gnuradio
#     osmo-build-gr-gsm_<ver>+bsic~<suite>_<arch>.deb  Depends: the two above
#
# Versions come from the shared libraries of the venv (libgnuradio-runtime,
# libgnuradio-osmosdr, libgnuradio-gsm). Installed together they lay down
# exactly the files of the venv package (checked below), which they Replace.
#
#   packaging/split-grgsm-venv.sh <osmo-build-grgsm-venv_*.deb> <output dir>
# =============================================================================
set -euo pipefail
src="${1:?usage: $0 <osmo-build-grgsm-venv_*.deb> <dossier de sortie>}"
out="$(realpath -m "${2:?dossier de sortie}")"
[ -s "$src" ] || { echo "absent : $src" >&2; exit 1; }
mkdir -p "$out"

arch="$(dpkg-deb -f "$src" Architecture)"
suite="$(dpkg-deb -f "$src" Version | sed -n 's/.*~//p')"; suite="${suite:-noble}"
T="$(mktemp -d /var/tmp/split-grgsm.XXXXXX)"; trap 'rm -rf "$T"' EXIT
dpkg-deb -x "$src" "$T/all"
V="$T/all/root/.env"
[ -d "$V" ] || { echo "$src : pas de /root/.env" >&2; exit 1; }

# Which project a path belongs to (path relative to the package root).
classe() {
    case "$1" in
        root/.env/include/osmosdr|root/.env/include/osmosdr/*) echo osmosdr ;;
        root/.env/lib/libgnuradio-osmosdr*|root/.env/lib/cmake/osmosdr|root/.env/lib/cmake/osmosdr/*) echo osmosdr ;;
        root/.env/lib/pkgconfig/gnuradio-osmosdr.pc) echo osmosdr ;;
        root/.env/lib/python3*/site-packages/osmosdr|root/.env/lib/python3*/site-packages/osmosdr/*) echo osmosdr ;;
        root/.env/share/doc/gr-osmosdr|root/.env/share/doc/gr-osmosdr/*) echo osmosdr ;;
        root/.env/share/gnuradio/grc/blocks/osmosdr_*|root/.env/share/gnuradio/grc/blocks/rtlsdr_*) echo osmosdr ;;
        root/.env/bin/osmocom_*) echo osmosdr ;;
        root/.env/include/gsm|root/.env/include/gsm/*) echo gsm ;;
        root/.env/lib/libgnuradio-gsm*|root/.env/lib/cmake/gnuradio-gsm|root/.env/lib/cmake/gnuradio-gsm/*) echo gsm ;;
        root/.env/lib/cmake/gsm|root/.env/lib/cmake/gsm/*|root/.env/lib/pkgconfig/gnuradio-gsm.pc) echo gsm ;;
        root/.env/lib/python3*/site-packages/gnuradio/gsm|root/.env/lib/python3*/site-packages/gnuradio/gsm/*) echo gsm ;;
        root/.env/share/doc/gr-gsm|root/.env/share/doc/gr-gsm/*) echo gsm ;;
        root/.env/share/gnuradio/grc/blocks/gsm_*|root/.env/share/gnuradio/grc/blocks/gsm.tree.yml) echo gsm ;;
        root/.env/bin/grgsm_*) echo gsm ;;
        *) echo gnuradio ;;
    esac
}

mkdir -p "$T/gnuradio" "$T/osmosdr" "$T/gsm"
# Files and links only: directories are created on the way (a directory shared
# by two projects then exists in both packages, as dpkg allows).
( cd "$T/all" && find . -mindepth 1 \( -type f -o -type l \) -printf '%P\n' ) > "$T/files"
while IFS= read -r f; do
    c="$(classe "$f")"
    mkdir -p "$T/$c/$(dirname "$f")"
    mv "$T/all/$f" "$T/$c/$f"
done < "$T/files"
# Empty directories of the venv (some Python packages need theirs): gnuradio's.
( cd "$T/all" && find . -mindepth 1 -type d -empty -printf '%P\n' ) | while IFS= read -r d; do
    mkdir -p "$T/gnuradio/$d"
done

sover() {   # sover <lib base> : libgnuradio-X.so.1.2.3 -> 1.2.3 (longest)
    ls "$T"/*/root/.env/lib/"$1".so.[0-9]* 2>/dev/null | sed "s|.*/$1\.so\.||" | grep -E '^[0-9]' \
        | awk '{ print length($0), $0 }' | sort -rn | head -1 | cut -d' ' -f2-
}
v_gr="$(sover libgnuradio-runtime)";  v_gr="${v_gr:-3.10}"
v_sdr="$(sover libgnuradio-osmosdr)"; v_sdr="${v_sdr:-0.2.0}"
v_gsm="$(sover libgnuradio-gsm)";     v_gsm="${v_gsm:-1.0.0git}+bsic"

paquet() {   # paquet <dir> <name> <version> <depends> <description>
    local d="$T/$1" name="$2" ver="$3~$suite" dep="$4"
    [ -n "$(find "$d" -type f -print -quit)" ] || { echo "aucun fichier pour $name : le tri ne reconnait plus ce paquet" >&2; exit 1; }
    install -d "$d/DEBIAN"
    {
        echo "Package: $name"
        echo "Version: $ver"
        echo "Architecture: $arch"
        echo "Maintainer: osmo-operator <osmo-operator@localhost>"
        echo "Installed-Size: $(du -sk --exclude=DEBIAN "$d" | cut -f1)"
        [ -z "$dep" ] || echo "Depends: $dep"
        echo "Replaces: osmo-build-grgsm-venv"
        echo "Section: misc"
        echo "Priority: optional"
        echo "Description: osmo-operator - $5"
        echo " Build du banc, dans le venv /root/.env (scripts/build_gnuradio.sh), decoupe"
        echo " de osmo-build-grgsm-venv par packaging/split-grgsm-venv.sh. Ce n est PAS le"
        echo " paquet Ubuntu du meme projet. Les bibliotheques systeme viennent de la"
        echo " liste apt du Dockerfile, qui fait autorite."
    } > "$d/DEBIAN/control"
    dpkg-deb --build --root-owner-group -Zzstd "$d" "$out/${name}_${ver}_${arch}.deb" >/dev/null
    echo "$out/${name}_${ver}_${arch}.deb ($(find "$d" -path "$d/DEBIAN" -prune -o \( -type f -o -type l \) -print | wc -l) fichiers, $(du -h "$out/${name}_${ver}_${arch}.deb" | cut -f1))"
}
paquet gnuradio osmo-build-gnuradio   "$v_gr"  ""                                              "GNU Radio $v_gr (venv /root/.env)"
paquet osmosdr  osmo-build-gr-osmosdr "$v_sdr" "osmo-build-gnuradio"                          "gr-osmosdr $v_sdr"
paquet gsm      osmo-build-gr-gsm     "$v_gsm" "osmo-build-gnuradio, osmo-build-gr-osmosdr"   "gr-gsm $v_gsm (patch BSIC/FN du banc)"

# The three together = the venv package, file for file.
n_src="$(wc -l < "$T/files")"
n_out="$(for d in "$out"/osmo-build-gnuradio_*"_$arch.deb" "$out"/osmo-build-gr-osmosdr_*"_$arch.deb" "$out"/osmo-build-gr-gsm_*"_$arch.deb"; do
            dpkg-deb --fsys-tarfile "$d" | tar t | grep -vc '/$' || true
         done | paste -sd+ | bc)"
[ "$n_src" = "$n_out" ] || { echo "decoupage incomplet : $n_src fichiers dans le venv, $n_out dans les trois paquets" >&2; exit 1; }
echo "decoupage complet : $n_src fichiers repartis dans les trois paquets"
