#!/bin/bash
# =============================================================================
#  osmo-deb - one .deb per compiled folder, kept in cache, reinstalled at rebuild
# =============================================================================
#
#  PRINCIPLE. Everything compiled in the image (libosmocore, osmo-*, gapk,
#  QEMU, osmocom-bb, gr-gsm...) comes out as a .deb package, stored in
#      /var/cache/osmo-debs/osmo-build-<name>_<version>~<suite>_<arch>.deb
#  At the next rebuild, if the package is there, it is installed (dpkg -i)
#  instead of re-cloning and recompiling. The cache lives ON THE HOST
#  (/var/cache/osmo-debs): build.sh copies it into the context (.deb-cache/)
#  before `docker build`, and brings back the packages the image produced.
#
#  Three verbs:
#
#    osmo-deb install <name> <version>
#        Installs the cached .deb if it exists. Exits 0 in that case, 1
#        otherwise (= compilation needed). With OSMO_DEB_REFRESH=1, always
#        exits 1: the cache is ignored and will be rewritten (build.sh --no-cache).
#
#    osmo-deb pack <name> <version> <command...>
#        Runs <command> with DESTDIR=<staging> in the environment -
#        `make install`, `ninja install`, `cmake --install` all honour it -
#        builds the .deb from the staging, installs it in the root and stores
#        it in the cache. Typical usage:
#            ./configure && make -j && osmo-deb pack libosmocore 1.12.1 make install
#        THE SOURCE TREE GOES WITH IT: the current folder, when under
#        /opt/GSM, is added as is to the package (.git, compiled objects). At
#        a rebuild from the cache, /opt/GSM/<name> thus always exists - the
#        image and the ISO stay a workshop where one can reread, patch and
#        run `make` again. Without it, a full cache would give an image
#        WITHOUT any source. OSMO_DEB_SRC=/path names another tree; OSMO_DEB_NO_SRC=1 drops it.
#
#    osmo-deb snapshot <name> <version> <path...>
#        For what has no install step (a source tree used as is at runtime:
#        osmocom-bb, qosmo-grgsm, a venv): the .deb is built from files
#        ALREADY in place. Nothing is reinstalled.
#
#    osmo-deb list
#
#    osmo-deb gitver <url> [<commit>] [<suffix>...]
#        The version of a tree that FOLLOWS A BRANCH: prints `0.git.<commit>`
#        (7 hex digits), the commit given, else the head of <url> (git
#        ls-remote). Each <suffix> is appended (`.q<commit of qosmo>`: a tree
#        compiled AGAINST another one is rebuilt when that one moves).
#        [2026-12-04] Before, these packages were all `0.git`: a package left
#        in a cache (host, actions/cache, a pulled image) was reinstalled as
#        it was whatever the repository had become - the c54x_exe of 23
#        November published on 3 December. With the commit in the version, a
#        cached package of another commit simply is not the one asked for:
#        it is recompiled, on every build path. Without network and without
#        <commit>, prints `0.git` (the former behaviour) and says so.
#
#    osmo-deb checkout <version>
#        In the current git tree: checks out the commit a gitver version
#        names, so that what is compiled is what the package says.
#
#  The <version> is the caller's choice: the upstream version when pinned
#  (1.12.1), `osmo-deb gitver` when following a branch. The Ubuntu suite name
#  (noble, jammy) is added automatically: a package compiled on jammy is never
#  installed on a noble rootfs.
#  ONE VERSION PER PACKAGE IN THE CACHE: writing a package removes the other
#  versions of the same name (same suite, same architecture) - the cache is
#  installed by glob in several places, two versions there would be a draw.
#
#  Variables: OSMO_DEB_CACHE (default /var/cache/osmo-debs)
#             OSMO_DEB_REFRESH=1  ignores the cache, rebuilds and replaces
# =============================================================================
set -euo pipefail

CACHE="${OSMO_DEB_CACHE:-/var/cache/osmo-debs}"
REFRESH="${OSMO_DEB_REFRESH:-0}"
PREFIX="osmo-build-"
SRC_ROOT="${OSMO_DEB_SRC_ROOT:-/opt/GSM}"   # the source trees live there
ARCH="$(dpkg --print-architecture 2>/dev/null || echo amd64)"
SUITE="$(. /etc/os-release 2>/dev/null; echo "${VERSION_CODENAME:-unknown}")"
MAINT="osmo-operator <bastienbaranoff@gmail.com>"

log() { echo "[osmo-deb] $*" >&2; }
die() { log "ERREUR : $*"; exit 1; }

usage() { sed -n '2,66p' "$0" | sed 's/^#\{1,2\} \{0,1\}//'; exit "${1:-0}"; }

check_name() {
    [[ "$1" =~ ^[a-z0-9][a-z0-9.+-]*$ ]] || die "nom de paquet invalide : '$1' (minuscules, chiffres, . + -)"
    [[ "$2" =~ ^[0-9][A-Za-z0-9.+~-]*$ ]] || die "version invalide : '$2' (doit commencer par un chiffre)"
}

# THE VERSION WANTED, said to the assembly. Each stage of the Dockerfile starts from the same
# copy of the cache: a stage that never touches a package keeps whatever version the cache
# held, and the final stage merges every stage's cache before installing it by glob - the
# stale version next to the right one, and dpkg takes the last of the two. So what a stage
# installs or builds is written in <cache>/.voulu/<name> (the package's file name); the
# assembly removes every other version of that name before its dpkg -i.
voulu() { mkdir -p "$CACHE/.voulu" && basename "$2" > "$CACHE/.voulu/$1"; }

deb_path() { printf '%s/%s%s_%s~%s_%s.deb' "$CACHE" "$PREFIX" "$1" "$2" "$SUITE" "$ARCH"; }

# Builds the .deb from a staging ($1) for <name> ($2) <version> ($3).
make_deb() {
    local stage="$1" name="$2" ver="$3" deb size
    deb="$(deb_path "$name" "$ver")"
    mkdir -p "$CACHE" "$stage/DEBIAN"
    size="$(du -sk --exclude=DEBIAN "$stage" | cut -f1)"
    cat > "$stage/DEBIAN/control" <<CTL
Package: ${PREFIX}${name}
Version: ${ver}~${SUITE}
Architecture: ${ARCH}
Maintainer: ${MAINT}
Installed-Size: ${size}
Section: misc
Priority: optional
Description: osmo-operator - ${name} ${ver}, compile dans l image (${SUITE})
 Paquet produit par osmo-deb au build de l image osmocom-nitb. Il ne declare
 aucune dependance : les bibliotheques systeme viennent de la liste apt du
 Dockerfile, qui fait autorite.
CTL
    # zstd when dpkg supports it (jammy and noble), xz otherwise: on a 1.5 GB
    # QEMU tree the difference is several minutes.
    rm -f "$deb.tmp"
    if ! dpkg-deb --build --root-owner-group -Zzstd "$stage" "$deb.tmp" >/dev/null 2>&1; then
        dpkg-deb --build --root-owner-group -Zxz "$stage" "$deb.tmp" >/dev/null
    fi
    mv -f "$deb.tmp" "$deb"
    # one version per package: the others (another commit, the former `0.git`) go
    local vieux
    for vieux in "$CACHE/$PREFIX${name}_"*"~${SUITE}_${ARCH}.deb"; do
        [ -e "$vieux" ] && [ "$vieux" != "$deb" ] || continue
        rm -f "$vieux"; log "$name : $(basename "$vieux") retire du cache (autre version)"
    done
    voulu "$name" "$deb"
    log "$name $ver -> $deb ($(du -h "$deb" | cut -f1))"
}

cmd_install() {
    [ $# -eq 2 ] || usage 2
    check_name "$1" "$2"
    local deb; deb="$(deb_path "$1" "$2")"
    if [ "$REFRESH" = "1" ]; then
        log "$1 $2 : cache ignore (OSMO_DEB_REFRESH=1) -> compilation"; return 1
    fi
    if [ ! -s "$deb" ]; then
        local autre; autre="$(ls "$CACHE/$PREFIX$1_"*"~${SUITE}_${ARCH}.deb" 2>/dev/null | head -1 || true)"
        if [ -n "$autre" ]; then
            log "$1 $2 : le cache porte une AUTRE version ($(basename "$autre")) -> compilation"
        else
            log "$1 $2 : pas en cache ($(basename "$deb")) -> compilation"
        fi
        return 1
    fi
    log "$1 $2 : installe depuis le cache ($(basename "$deb"))"
    voulu "$1" "$deb"
    dpkg -i --force-overwrite "$deb" >/dev/null
    ldconfig 2>/dev/null || true
    return 0
}

cmd_pack() {
    [ $# -ge 3 ] || usage 2
    local name="$1" ver="$2"; shift 2
    check_name "$name" "$ver"
    local stage; stage="$(mktemp -d "${TMPDIR:-/tmp}/osmo-deb.XXXXXX")"
    chmod 755 "$stage"   # the package's « ./ » (see cmd_snapshot)
    DESTDIR="$stage" "$@"
    if [ -z "$(find "$stage" -mindepth 1 -maxdepth 1 ! -name DEBIAN 2>/dev/null)" ]; then
        rm -rf "$stage"
        die "$name : rien n a ete installe dans DESTDIR - la commande l ignore-t-elle ?"
    fi
    # The source tree (the current folder, under /opt/GSM) goes into the
    # package: the sources stay in /opt/GSM even when the cache spares the
    # cloning and compiling. See the header.
    local src="${OSMO_DEB_SRC:-$PWD}"
    if [ "${OSMO_DEB_NO_SRC:-0}" != "1" ] && [ -d "$src" ] \
       && case "$src" in "$SRC_ROOT"/?*) true ;; *) false ;; esac; then
        mkdir -p "$stage$(dirname "$src")"
        # `cp -an`: the install prefix may live UNDER the source tree (Open5GS:
        # /opt/LTE/open5gs/install), in which case it is ALREADY in the
        # staging. The copy completes around what is already there (-n: never
        # over what the install command just put in place).
        cp -an "$src" "$stage$(dirname "$src")/"
        log "$name : arbre de sources $src inclus dans le paquet"
    fi
    make_deb "$stage" "$name" "$ver"
    dpkg -i --force-overwrite "$(deb_path "$name" "$ver")" >/dev/null
    ldconfig 2>/dev/null || true
    rm -rf "$stage"
}

cmd_snapshot() {
    [ $# -ge 3 ] || usage 2
    local name="$1" ver="$2"; shift 2
    check_name "$name" "$ver"
    local stage p; stage="$(mktemp -d "${TMPDIR:-/tmp}/osmo-deb.XXXXXX")"
    # [2026-12-04] mktemp -d is 0700 and becomes the « ./ » of the package: extracted with
    # sudo, the tree was then closed to any other user (publish-fast-debs : « binaire
    # c54x_exe absent du paquet » while it was there).
    chmod 755 "$stage"
    for p in "$@"; do
        [ -e "$p" ] || { rm -rf "$stage"; die "$name : $p n existe pas"; }
        case "$p" in /*) ;; *) rm -rf "$stage"; die "$name : chemin absolu requis ($p)" ;; esac
        mkdir -p "$stage$(dirname "$p")"
        cp -a "$p" "$stage$(dirname "$p")/"
    done
    make_deb "$stage" "$name" "$ver"
    rm -rf "$stage"
}

# gitver <url> [<commit>] [<suffix>...] - see the header.
cmd_gitver() {
    [ $# -ge 1 ] || usage 2
    local url="$1" ref="${2:-}" v s; shift; [ $# -gt 0 ] && shift
    if [ -z "$ref" ]; then
        ref="$(GIT_TERMINAL_PROMPT=0 timeout 60 git ls-remote "$url" HEAD 2>/dev/null | cut -c1-40 | head -1 || true)"
    fi
    if [[ "$ref" =~ ^[0-9a-f]{7,40}$ ]]; then
        v="0.git.${ref:0:7}"
    else
        log "gitver $url : tete illisible (reseau ?) -> 0.git, le cache est pris tel quel"
        v="0.git"
    fi
    for s in "$@"; do [ -n "$s" ] && v="$v.$s"; done
    printf '%s\n' "$v"
}

# checkout <version> - the commit a gitver version names, in the current tree.
cmd_checkout() {
    [ $# -eq 1 ] || usage 2
    if [[ "$1" =~ ^0\.git\.([0-9a-f]{7})(\.|$) ]]; then
        git checkout -q "${BASH_REMATCH[1]}" \
            || die "checkout : le commit ${BASH_REMATCH[1]} n est pas dans $PWD"
        log "checkout : $PWD sur ${BASH_REMATCH[1]}"
    else
        log "checkout : version sans commit ($1) -> tete du clone"
    fi
}

cmd_list() {
    ls -1sh "$CACHE"/${PREFIX}*.deb 2>/dev/null || log "cache vide ($CACHE)"
}

case "${1:-}" in
    install)  shift; cmd_install "$@" ;;
    pack)     shift; cmd_pack "$@" ;;
    snapshot) shift; cmd_snapshot "$@" ;;
    list)     cmd_list ;;
    gitver)   shift; cmd_gitver "$@" ;;
    checkout) shift; cmd_checkout "$@" ;;
    -h|--help|help|'') usage 0 ;;
    *) die "verbe inconnu : $1 (install|pack|snapshot|list|gitver|checkout)" ;;
esac
