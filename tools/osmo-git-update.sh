#!/bin/bash
# osmo-git-update.sh - pull our own repositories under $GSM_ROOT, rebuild what
# changed, repair the system libraries, and keep a numbered journal.
#
# Called by `update.sh --pull`; usable alone.
#
#   osmo-git-update.sh [GSM_ROOT]         default: /opt/GSM
#   OSMO_UPDATE_NO_BUILD=1                pull and journal only, compile nothing
#   OSMO_UPDATE_OWNER=<github account>    default: the owner of osmo-operator's origin
#   OSMO_UPDATE_DIR=<dir>                 default: $GSM_ROOT/update
#
# "Our" repositories: every git tree directly under $GSM_ROOT whose origin
# belongs to the same GitHub account as osmo-operator. The upstream trees
# (osmocom, pinned on a tag, carrying patches/) are never touched.
#
# A pull is fast-forward only, never forced: a tree that has diverged or holds
# local changes in the way is reported and left as it is.
#
# Journal: $GSM_ROOT/update/NNNN-YYYY-MM-DD_HHMM/ (NNNN increments), created
# only when at least one repository received commits:
#   RESUME.md        one line per repository (before -> after, commit count)
#   <repo>.md        the commit messages received by that repository
#   <repo>.build.log the output of its rebuild
#
# Exit code: 0 if nothing failed, 1 if a pull or a rebuild failed.
set -u
GSM_ROOT="${1:-${GSM_ROOT:-/opt/GSM}}"
REPO="${REPO:-$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)}"
UPD_DIR="${OSMO_UPDATE_DIR:-$GSM_ROOT/update}"
: "${GREEN:=}"; : "${YELLOW:=}"; : "${RED:=}"; : "${NC:=}"

dire()  { echo -e "  $*"; }
alerte(){ echo -e "  ${YELLOW}$*${NC}" >&2; }

# ── whose repositories ───────────────────────────────────────────────────────
proprio="${OSMO_UPDATE_OWNER:-}"
if [ -z "$proprio" ]; then
    url="$(git -C "$REPO" config --get remote.origin.url 2>/dev/null || true)"
    proprio="$(printf '%s' "$url" | sed -nE 's#^(https?://[^/]*github\.com/|git@github\.com:)([^/]+)/.*#\2#p')"
fi
[ -n "$proprio" ] || { alerte "compte GitHub introuvable (origin de $REPO) : OSMO_UPDATE_OWNER=<compte>"; exit 1; }

est_a_nous() {
    # the URL as written in the config, before any url.<x>.insteadOf rewriting
    git -C "$1" config --get remote.origin.url 2>/dev/null \
        | grep -qiE "github\.com[/:]$proprio/"
}

# ── the system libosmo*.so the first ISOs purged ─────────────────────────────
# iso_modules/81-cloture-systeme.sh removed EVERY system libosmo*.so* until
# 2026-12-04, also those /usr/local/lib does not replace: the packaged daemons
# then die on « libosmoabis.so.17: cannot open shared object file ». The
# packages are still registered: reinstalling them puts the files back.
reparer_libs_systeme() {
    [ "$(id -u)" -eq 0 ] || return 0
    command -v dpkg >/dev/null 2>&1 && command -v apt-get >/dev/null 2>&1 || return 0
    local p manque=""
    for p in $(dpkg-query -W -f '${db:Status-Abbrev} ${Package}\n' 'libosmo*' 2>/dev/null | awk '$1=="ii" {print $2}'); do
        dpkg -V "$p" 2>/dev/null | grep -q '^missing' && manque="$manque $p"
    done
    [ -n "$manque" ] || return 0
    dire "bibliotheques systeme incompletes :$(printf '%s' "$manque" | wc -w) paquet(s), reinstallation"
    if DEBIAN_FRONTEND=noninteractive apt-get install --reinstall -y --no-install-recommends $manque >/dev/null 2>&1; then
        ldconfig 2>/dev/null || true
        dire "${GREEN}bibliotheques systeme retablies${NC}"
    else
        alerte "reinstallation des paquets libosmo* en echec (reseau ? depot ?)"; return 1
    fi
}

# ── pull ─────────────────────────────────────────────────────────────────────
declare -a CHANGES=()          # the repositories that received commits
declare -A AVANT=() APRES=()
rc=0
for g in "$GSM_ROOT"/*/.git; do
    [ -e "$g" ] || continue
    t="${g%/.git}"; nom="${t##*/}"
    est_a_nous "$t" || continue
    br="$(git -C "$t" symbolic-ref -q --short HEAD 2>/dev/null || true)"
    [ -n "$br" ] || { alerte "$nom : HEAD detachee, laisse tel quel"; continue; }
    git -C "$t" rev-parse -q --verify '@{u}' >/dev/null 2>&1 \
        || { alerte "$nom : branche $br sans amont, laisse tel quel"; continue; }
    if ! timeout 120 git -C "$t" fetch --quiet 2>/dev/null; then
        alerte "$nom : fetch en echec (reseau ?)"; rc=1; continue
    fi
    set -- $(git -C "$t" rev-list --left-right --count 'HEAD...@{u}' 2>/dev/null)
    devant="${1:-0}"; derriere="${2:-0}"
    if [ "$derriere" = 0 ]; then
        [ "$devant" = 0 ] && dire "a jour : $nom" || dire "a jour : $nom ($devant commit(s) local(aux) non pousse(s))"
        continue
    fi
    if [ "$devant" != 0 ]; then
        alerte "$nom : diverge ($devant local, $derriere distant) - pas de fusion automatique"; rc=1; continue
    fi
    a="$(git -C "$t" rev-parse HEAD)"
    if git -C "$t" pull --ff-only --quiet 2>/dev/null; then
        AVANT[$nom]="$a"; APRES[$nom]="$(git -C "$t" rev-parse HEAD)"
        CHANGES+=("$nom")
        dire "${GREEN}mis a jour${NC} : $nom ($derriere commit(s))"
    else
        alerte "$nom : pull refuse (modifications locales sur un fichier qui change ?) - laisse tel quel"
        git -C "$t" status --short 2>/dev/null | head -5 | sed 's/^/        /' >&2
        rc=1
    fi
done

reparer_libs_systeme || rc=1

if [ "${#CHANGES[@]}" -eq 0 ]; then
    dire "aucun depot n a recu de commit : rien a recompiler, pas de journal"
    exit $rc
fi

# ── journal ──────────────────────────────────────────────────────────────────
mkdir -p "$UPD_DIR"
dernier="$(ls -1 "$UPD_DIR" 2>/dev/null | sed -nE 's/^([0-9]{4})-.*/\1/p' | sort -n | tail -1)"
num="$(printf '%04d' $(( 10#${dernier:-0} + 1 )))"
J="$UPD_DIR/$num-$(date +%Y-%m-%d_%H%M)"
mkdir -p "$J"
{
    echo "# Mise a jour $num - $(date '+%Y-%m-%d %H:%M')"
    echo
    echo "| depot | avant | apres | commits |"
    echo "|---|---|---|---|"
} > "$J/RESUME.md"
for nom in "${CHANGES[@]}"; do
    t="$GSM_ROOT/$nom"; a="${AVANT[$nom]}"; b="${APRES[$nom]}"
    n="$(git -C "$t" rev-list --count "$a..$b")"
    echo "| [$nom]($nom.md) | \`${a:0:7}\` | \`${b:0:7}\` | $n |" >> "$J/RESUME.md"
    {
        echo "# $nom - $n commit(s), ${a:0:7} -> ${b:0:7}"
        echo
        # the oldest first; subject, then the body of the message when there is one
        git -C "$t" log --reverse --date=format:'%Y-%m-%d %H:%M' \
            --format='## %h - %ad - %s%n%n%b' "$a..$b"
        echo "## Fichiers"
        echo
        echo '```'
        git -C "$t" diff --stat "$a" "$b" | tail -40
        echo '```'
    } > "$J/$nom.md"
done
dire "journal : $J"

# ── rebuild ──────────────────────────────────────────────────────────────────
a_change() { local x; for x in "${CHANGES[@]}"; do [ "$x" = "$1" ] && return 0; done; return 1; }

construire() {      # construire <name> <command...> : output in the journal
    local nom="$1"; shift
    dire "recompilation : $nom"
    if "$@" > "$J/$nom.build.log" 2>&1; then
        echo "- $nom : recompile" >> "$J/RESUME.md"
        dire "${GREEN}ok${NC} : $nom"
    else
        echo "- $nom : **ECHEC de la recompilation** ($nom.build.log)" >> "$J/RESUME.md"
        alerte "$nom : recompilation en echec (voir $J/$nom.build.log)"; rc=1
    fi
}

echo >> "$J/RESUME.md"
if [ "${OSMO_UPDATE_NO_BUILD:-0}" = 1 ]; then
    echo "- recompilation non demandee (OSMO_UPDATE_NO_BUILD=1)" >> "$J/RESUME.md"
else
    # qosmo first: c54x_exe and grgsm_exe compile ITS sources, so a qosmo that
    # moved rebuilds both, even when their own repository did not.
    if a_change qosmo && [ -x "$GSM_ROOT/qosmo/install.sh" ]; then
        construire qosmo "$GSM_ROOT/qosmo/install.sh" --reinstall --only build,install,bin,verify
    fi
    for nom in c54x_exe grgsm_exe; do
        if { a_change "$nom" || a_change qosmo; } && [ -x "$GSM_ROOT/$nom/install.sh" ]; then
            construire "$nom" "$GSM_ROOT/$nom/install.sh" --reinstall --only build,verify
        fi
    done
    if a_change osmo-egprs-web && command -v systemctl >/dev/null 2>&1 \
       && systemctl cat osmo-egprs-web >/dev/null 2>&1; then
        systemctl try-restart osmo-egprs-web 2>/dev/null || true
        echo "- osmo-egprs-web : service relance s il tournait" >> "$J/RESUME.md"
    fi
    # the Calypso firmware needs the ARM cross-toolchain and the TI environment:
    # it is not rebuilt here (tools/osmo-firmwares-install.sh).
    a_change firmware && echo "- firmware : sources a jour, non recompile (tools/osmo-firmwares-install.sh)" >> "$J/RESUME.md"
    # osmo-operator itself: nothing to compile, update.sh replays its catch-up
    # steps (osmo-gtk, launchers, units, patches) right after this script.
    a_change osmo-operator && echo "- osmo-operator : rattrapage rejoue par update.sh (osmo-gtk, lanceurs, unites, patches)" >> "$J/RESUME.md"
fi
exit $rc
