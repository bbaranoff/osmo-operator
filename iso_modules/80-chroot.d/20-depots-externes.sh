# iso_modules/80-chroot.d/20-depots-externes.sh - depots tiers ajoutes AVANT l apt-get update unique : NodeSource, MongoDB.
# Execute DANS le chroot par iso_modules/80-chroot.sh : tous les fragments
# sont sources dans l ordre par UN SEUL bash (variables partagees : APT_OPTS,
# _S, NODE_VIA_APT, MONGO_VIA_APT...). Pas executable seul.
# Fin de fragment : `true`, sinon un dernier test faux arreterait tout (set -e).

# ── NodeSource: before the single apt-get update, nodejs in PKGS ───────────
# The dashboard needs node 22, which the distribution does not ship. The
# repository is added by hand (ASCII key in /etc/apt/keyrings, read as-is by
# apt >= 2.4) so nodejs joins the single install list. If the key download
# fails, the official setup script is used as a fallback further down.
NODE_VIA_APT=0
if ! command -v node >/dev/null 2>&1; then
    mkdir -p /etc/apt/keyrings
    _depot_nodesource() {
        osmo_cle nodesource.asc https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
            > /etc/apt/keyrings/nodesource.asc || return 1
        echo "deb [signed-by=/etc/apt/keyrings/nodesource.asc] https://deb.nodesource.com/node_22.x nodistro main" \
            > /etc/apt/sources.list.d/nodesource.list
    }
    composant depot-nodesource _depot_nodesource
    if [ "$COMPOSANT_RC" = 0 ]; then
        NODE_VIA_APT=1
    else
        echo "  repli sur setup_22.x apres l install"
        rm -f /etc/apt/keyrings/nodesource.asc /etc/apt/sources.list.d/nodesource.list
    fi
fi

# ── Osmocom OBS (osmocom:latest): the --fast stack, osmo-minioperator's way ─
# An ISO built from a --fast image (OSMO_BUILD_FAST=1) has no source-built
# Osmocom stack: the image installed it with apt from the OBS, and step 5 only
# carries the osmo-build-*.deb and /usr/local. Same repository and key as the
# Dockerfile and osmo-minioperator; the packages join PKGS (30-paquets.sh).
# Also when no osmo-msc/osmo-stp is present at all (image without the stack).
# osmocom:latest keeps one version per package: no pinning, the versions are
# recorded in /etc/osmocom/versions-obs.txt.
# [2026-12-04] ONE STACK, NEVER TWO. OSMO_BUILD_FAST=1 alone no longer brings the OBS packages:
# when the image injected at step 5 was NOT built --fast (reused image), its source-built stack is
# already in /usr/local (bin and lib), and the OBS daemons laid over it in /usr/bin - the ones the
# units start - loaded the older /usr/local libraries: v0.2-2-rc0, osmo-hlr 1.9.5 on
# « libosmoabis.so.17: cannot open shared object file », then, the library put back, on
# « Assert failed osmo_fsm_register(&ipa_keepalive_fsm) » (libosmoabis 15 and 17 in one process),
# osmo-msc / osmo-bsc / osmo-bts-trx / osmo-pcu on undefined libosmocore symbols. The test is what
# the rootfs holds: a stack there, it stays the only one.
OSMO_VIA_OBS=0
if [ "${OSMO_BUILD_FAST:-0}" = 1 ] && { command -v osmo-stp >/dev/null 2>&1 || command -v osmo-msc >/dev/null 2>&1; }; then
    echo "  OSMO_BUILD_FAST=1 mais l image porte deja une pile Osmocom compilee ($(command -v osmo-msc || command -v osmo-stp)) : paquets OBS non installes (une seule pile)"
fi
if ! command -v osmo-stp >/dev/null 2>&1 && ! command -v osmo-msc >/dev/null 2>&1; then
    _depot_osmocom() {
        install -d /usr/share/osmocom-keyring
        osmo_cle osmocom.asc https://obs.osmocom.org/projects/osmocom/public_key \
            > /usr/share/osmocom-keyring/osmocom.asc || return 1
        case "${ISO_ARCH:-amd64}" in amd64) ;; *) echo "  osmocom:latest : pas de paquets ${ISO_ARCH} pour xUbuntu ${ISO_SUITE:-noble}"; return 1 ;; esac
        # ONE source for this repository: apt refuses two with different
        # Signed-By (« Conflicting values set for option Signed-By »).
        # scripts/ttcn.sh had written osmocom-latest.list (key in
        # /etc/apt/keyrings) and pinned everything but eclipse-titan to -1:
        # here the stack comes from that repository, so both go.
        grep -rlsF 'osmocom:/latest' /etc/apt/sources.list.d/ | grep -vx /etc/apt/sources.list.d/osmocom.list | xargs -r rm -f
        rm -f /etc/apt/preferences.d/osmocom-latest-titan
        echo "deb [signed-by=/usr/share/osmocom-keyring/osmocom.asc] https://downloads.osmocom.org/packages/osmocom:/latest/xUbuntu_24.04/ ./" \
            > /etc/apt/sources.list.d/osmocom.list
    }
    composant depot-osmocom _depot_osmocom
    if [ "$COMPOSANT_RC" = 0 ]; then
        OSMO_VIA_OBS=1
    else
        rm -f /usr/share/osmocom-keyring/osmocom.asc /etc/apt/sources.list.d/osmocom.list
    fi
fi

# ── MongoDB (Open5GS HSS/PCRF subscriber store): before the apt update ─────
# mongodb-org is not in Ubuntu: repo.mongodb.org (noble/8.0), dearmored key in
# /usr/share/keyrings, same file as tools/osmo-lte-install.sh. Without the key
# (no network to mongodb.org) the repository is skipped and osmo-epc reports it
# on first start.
MONGO_VIA_APT=0
if [ "${ISO_ROLE:-operator}" != "interstp" ]; then
    _depot_mongodb() {
        osmo_cle mongodb-server-8.0.asc https://www.mongodb.org/static/pgp/server-8.0.asc \
            | gpg --dearmor --yes -o /usr/share/keyrings/mongodb-server-8.0.gpg 2>/dev/null || return 1
        echo "deb [ arch=amd64,arm64 signed-by=/usr/share/keyrings/mongodb-server-8.0.gpg ] https://repo.mongodb.org/apt/ubuntu noble/mongodb-org/8.0 multiverse" \
            > /etc/apt/sources.list.d/mongodb-org-8.0.list
    }
    composant depot-mongodb _depot_mongodb
    if [ "$COMPOSANT_RC" = 0 ]; then
        MONGO_VIA_APT=1
    else
        echo "  Open5GS sans base d abonnes (osmo-lte-install --deps plus tard)"
        rm -f /usr/share/keyrings/mongodb-server-8.0.gpg /etc/apt/sources.list.d/mongodb-org-8.0.list
    fi
fi

true
