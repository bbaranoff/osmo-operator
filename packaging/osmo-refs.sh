#!/bin/bash
# =============================================================================
#  packaging/osmo-refs.sh - the head commit of the trees the image follows
# =============================================================================
#  qosmo, c54x_exe, grgsm_exe and the Calypso firmware follow a branch. Their
#  packages carry the commit in their version (osmo-deb gitver): this script
#  reads those heads ONCE, before the build, for everything that must change
#  when one of them moves -
#    - the build arguments of the Dockerfile (QOSMO_REF, C54X_REF,
#      GRGSM_EXE_REF, FIRMWARE_REF): the package asked for is the one of that
#      commit, and the layer is rebuilt even when docker has it in cache;
#    - the keys of the caches and of the images published by the workflows.
#  One place for the list of repositories, so that build.sh, build-iso.sh and
#  the workflows cannot disagree.
#
#      osmo-refs.sh              QOSMO_REF=552e932  (one per line, 7 digits)
#      osmo-refs.sh --build-args --build-arg QOSMO_REF=552e932 --build-arg ...
#      osmo-refs.sh --key        552e932-dcaf41a-41ce24f-0a1b2c3  (for a cache key)
#      osmo-refs.sh --strict     exits 1 when a head cannot be read
#
#  A head that cannot be read (no network) is left EMPTY: the Dockerfile then
#  asks the repository itself, and without network takes the cache as it is.
# =============================================================================
set -uo pipefail

REPOS="QOSMO_REF|https://github.com/bbaranoff/qosmO
C54X_REF|https://github.com/bbaranoff/c54x_exe
GRGSM_EXE_REF|https://github.com/bbaranoff/grgsm_exE
FIRMWARE_REF|https://github.com/bbaranoff/firmware"

MODE=lines; STRICT=0
for a in "$@"; do
    case "$a" in
        --build-args) MODE=args ;;
        --key)        MODE=key ;;
        --strict)     STRICT=1 ;;
        -h|--help)    sed -n '2,24p' "$0" | sed 's/^#\{1,2\} \{0,1\}//'; exit 0 ;;
        *) echo "option inconnue : $a" >&2; exit 2 ;;
    esac
done

out=(); key=""; rc=0
while IFS='|' read -r var url; do
    [ -n "$var" ] || continue
    # an explicit value in the environment wins (a build pinned on a commit)
    ref="${!var:-}"
    if [ -z "$ref" ]; then
        ref="$(GIT_TERMINAL_PROMPT=0 timeout 60 git ls-remote "$url" HEAD 2>/dev/null | cut -c1-7 | head -1)"
    fi
    ref="${ref:0:7}"
    if ! [[ "$ref" =~ ^[0-9a-f]{7}$ ]]; then
        echo "osmo-refs : tete illisible pour $url (reseau ?)" >&2
        ref=""; rc=1
    fi
    case "$MODE" in
        lines) out+=("$var=$ref") ;;
        args)  out+=(--build-arg "$var=$ref") ;;
    esac
    key="${key:+$key-}${ref:-0000000}"
done <<EOF
$REPOS
EOF

case "$MODE" in
    lines) printf '%s\n' "${out[@]}" ;;
    args)  printf '%s ' "${out[@]}"; echo ;;
    key)   echo "$key" ;;
esac
[ "$STRICT" = 1 ] && exit $rc
exit 0
