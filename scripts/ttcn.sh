#!/bin/bash
# =============================================================================
# scripts/ttcn.sh - Osmocom TTCN-3 test suites (osmo-ttcn3-hacks) + Eclipse TITAN
# =============================================================================
#
# Usage:
#   scripts/ttcn.sh [--root DIR] [action ...]
#
# Actions (default: titan sources):
#   titan            eclipse-titan (>= 9.0.0 required by osmo-ttcn3-hacks, Ubuntu
#                    noble only ships 8.2.0) from the Osmocom OBS repository
#                    osmocom:latest, PINNED so that only eclipse-titan comes from
#                    it: the bench Osmocom stack (built from /opt/GSM) stays
#                    untouched. Also the build dependencies of the suites.
#   sources          clone osmo-ttcn3-hacks into $GSM_ROOT and fetch its TITAN
#                    protocol modules / test ports (make deps, pinned commits).
#   build [SUITE..]  compile the suites (make <suite>), default $TTCN_SUITES.
#   run   [SUITE..]  run the suites against THE BENCH BINARIES ($TTCN_BIN,
#                    /usr/bin/osmo-*), not osmo-dev builds: the suite is
#                    compiled with TITAN (make <suite>), then for each of its
#                    testenv*.cfg the IUT is started from $TTCN_BIN with the
#                    config of the suite (copy=, prepare=), the suite runs
#                    (start-testsuite.sh, compared with expected-results.xml)
#                    and the IUT is stopped. Output in $TTCN_OUT/<suite>/<cfg>/,
#                    verdicts in $TTCN_OUT/verdicts.txt. STOP THE BENCH FIRST:
#                    the suites bind the same ports (GSUP 4222, M3UA 2905, VTY).
#   pack  [ZIP]      zip $TTCN_OUT (default $TTCN_ZIP).
#
#   --root DIR       work on a rootfs (ISO build, iso_modules/80-ttcn.sh):
#                    titan is installed through chroot DIR, sources are cloned
#                    into DIR$GSM_ROOT from the host. build/run are refused.
#
# Environment:
#   GSM_ROOT=/opt/GSM   TTCN3_HACKS_REF=ba22c480 (OsmoCNI 202512, see below)
#   TTCN_SUITES="hlr stp mgw sip"   TTCN_OUT=/var/tmp/ttcn-<date>
#   TTCN_ZIP=/home/nirvana/ttcn.zip TTCN_BIN=/usr/bin (IUT binaries)
#   TTCN_CFG=<glob> (which testenv*.cfg: default osmo* if any, else all)
#   TTCN_IPL4_PORT=0 (IPL4asp default local port; its own default 9999 clashes)
#   TTCN_LIBERER="open5gs-webui" (units holding a suite port: stopped, restarted)
# -----------------------------------------------------------------------------
set -uo pipefail

GSM_ROOT="${GSM_ROOT:-/opt/GSM}"
TTCN3_HACKS_URL="${TTCN3_HACKS_URL:-https://gitea.osmocom.org/ttcn3/osmo-ttcn3-hacks}"
# The suites must match the IUT versions, not master: the bench binaries are the
# OsmoCNI 202512 release round (osmo-hlr 1.9.2, osmo-mgw 1.15.0, libosmo-sigtran
# 2.2.1, osmo-sip-connector 1.7.2, all tagged 2025-12-03/04). ba22c480
# (2025-12-04) is the last osmo-ttcn3-hacks commit of that round ("Adapt
# testsuite to new OsmoCNI 202512 release"). Against master, tests added later
# fail on features the release does not have (e.g. 3eb57236, 2026-08-03:
# "timer xua beat 0" -> "VTY: Unknown Command"). TTCN3_HACKS_REF=master to
# test against master anyway.
TTCN3_HACKS_REF="${TTCN3_HACKS_REF:-ba22c480}"
TTCN_SUITES="${TTCN_SUITES:-hlr stp mgw sip}"
TTCN_OUT="${TTCN_OUT:-/var/tmp/ttcn-$(date +%Y%m%d-%H%M%S)}"
TTCN_ZIP="${TTCN_ZIP:-/home/nirvana/ttcn.zip}"
TTCN_BIN="${TTCN_BIN:-/usr/bin}"
TTCN_CFG="${TTCN_CFG:-}"
TTCN_IPL4_PORT="${TTCN_IPL4_PORT:-0}"
TTCN_LIBERER="${TTCN_LIBERER:-}"; TTCN_RELANCER=""
OBS_BASE="https://downloads.osmocom.org/packages/osmocom:/latest"

ROOT=""
say()  { echo "[ttcn] $*"; }
die()  { echo "[ttcn] ERREUR: $*" >&2; exit 1; }
inroot() { if [ -n "$ROOT" ]; then chroot "$ROOT" "$@"; else "$@"; fi; }

# Build/run dependencies of the suites (TITAN pulls libpcap/libsctp/libssl/libxml2
# itself) and the programs testenv checks for (_testenv/testenv/requirements.py).
TTCN_PKGS="eclipse-titan build-essential autoconf automake libtool pkg-config
git wget rsync file ccache bridge-utils wireshark-common libcap2-bin zip
libusb-1.0-0-dev libjansson-dev libgnutls28-dev libtalloc-dev libmnl-dev
libpcsclite-dev libsqlite3-dev libortp-dev libsofia-sip-ua-glib-dev
libc-ares-dev libdbi-dev libdbd-sqlite3 libnl-route-3-dev python3 tcpdump"

act_titan() {
    local osrel="$ROOT/etc/os-release" id ver repo
    id="$(. "$osrel"; echo "$ID")"; ver="$(. "$osrel"; echo "$VERSION_ID")"
    case "$id" in
        ubuntu) repo="xUbuntu_$ver" ;;
        debian) repo="Debian_$ver" ;;
        *) die "distribution $id non geree par osmocom:latest" ;;
    esac
    say "depot osmocom:latest ($repo), epingle sur eclipse-titan seul"
    install -d "$ROOT/etc/apt/keyrings" "$ROOT/etc/apt/sources.list.d" "$ROOT/etc/apt/preferences.d"
    # The repository may already be there (osmocom.list: the --fast stack,
    # Dockerfile / 20-depots-externes.sh): a second source with another
    # Signed-By breaks every apt-get update, so it is reused as is.
    local obs_ok=0
    grep -rlsF "osmocom:/latest" "$ROOT/etc/apt/sources.list.d/" | grep -qv '/osmocom-latest\.list$' && obs_ok=1
    if [ "$obs_ok" = 1 ]; then
        rm -f "$ROOT/etc/apt/sources.list.d/osmocom-latest.list" "$ROOT/etc/apt/keyrings/osmocom-latest.asc"
        say "depot osmocom:latest deja declare (pile Osmocom OBS) : repris tel quel"
    else
        curl -fsSL --retry 3 "$OBS_BASE/$repo/Release.key" -o "$ROOT/etc/apt/keyrings/osmocom-latest.asc" \
            || die "cle $OBS_BASE/$repo/Release.key injoignable"
        echo "deb [signed-by=/etc/apt/keyrings/osmocom-latest.asc] $OBS_BASE/$repo/ ./" \
            > "$ROOT/etc/apt/sources.list.d/osmocom-latest.list"
    fi
    # Everything from downloads.osmocom.org is refused (-1) except eclipse-titan:
    # the osmocom:latest libosmo*/osmo-* packages would replace the bench builds.
    # Not when the stack IS from osmocom:latest (--fast): it must stay upgradable.
    if [ "$obs_ok" = 1 ]; then rm -f "$ROOT/etc/apt/preferences.d/osmocom-latest-titan"; else
    cat > "$ROOT/etc/apt/preferences.d/osmocom-latest-titan" <<'EOF'
# scripts/ttcn.sh: only eclipse-titan comes from osmocom:latest
Package: *
Pin: origin downloads.osmocom.org
Pin-Priority: -1

Package: eclipse-titan
Pin: origin downloads.osmocom.org
Pin-Priority: 1001
EOF
    fi
    inroot env DEBIAN_FRONTEND=noninteractive apt-get update -qq || die "apt-get update"
    # shellcheck disable=SC2086
    inroot env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        -o Dpkg::Options::=--force-confold $TTCN_PKGS || die "installation eclipse-titan / dependances"
    say "$(inroot ttcn3_compiler -v 2>&1 | grep -m1 -i 'version' || echo 'ttcn3_compiler installe')"
}

act_sources() {
    local d="$ROOT$GSM_ROOT/osmo-ttcn3-hacks"
    command -v git >/dev/null && command -v make >/dev/null || die "git et make requis"
    if [ -d "$d/.git" ]; then
        say "osmo-ttcn3-hacks deja present ($d)"
    else
        say "clonage $TTCN3_HACKS_URL -> $d"
        git clone "$TTCN3_HACKS_URL" "$d" || die "clonage osmo-ttcn3-hacks"
    fi
    if [ -n "$TTCN3_HACKS_REF" ]; then
        local G="git -c safe.directory=* -C $d" avant apres
        avant="$($G rev-parse HEAD)"
        $G rev-parse -q --verify "$TTCN3_HACKS_REF^{commit}" >/dev/null || $G fetch -q origin \
            || die "fetch osmo-ttcn3-hacks"
        $G checkout -q "$TTCN3_HACKS_REF" || die "checkout $TTCN3_HACKS_REF"
        apres="$($G rev-parse HEAD)"
        say "osmo-ttcn3-hacks : $($G log -1 --format='%h %cs %s')"
        # _build/ holds generated links and objects of the previous ref.
        [ "$avant" = "$apres" ] || { say "reference changee : _build/ efface"; rm -rf "$d/_build"; }
    fi
    # deps/: ~45 eclipse-titan protocol modules and test ports, each at the
    # commit pinned in deps/Makefile. Plain git clones: runs on the host.
    # gitlab.eclipse.org rate-limits (HTTP 429 « You have reached the limit
    # of requests ») when ~45 clones arrive at once: few parallel jobs, a
    # retry after a pause, and a HOST cache of the clones (an ISO build
    # starts from an empty rootfs; with the cache, only a changed pin
    # touches the network - deps/Makefile skips a repo already at its commit).
    local cache="${TTCN_DEPS_CACHE:-/var/cache/osmo-ttcn-deps}" r n essai=1
    deps_depuis_cache "$cache" "$d/deps"
    say "make deps (modules de protocole et ports de test TITAN)"
    until GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
            make -C "$d/deps" -j"${TTCN_DEPS_JOBS:-3}" >/dev/null; do
        deps_vers_cache "$d/deps" "$cache"
        [ "$essai" -lt "${TTCN_DEPS_ESSAIS:-4}" ] || die "make deps (gitlab.eclipse.org limite les requetes ? relancer plus tard : $0 sources)"
        n=$(( essai * 90 ))
        say "make deps : echec (essai $essai) - nouvel essai dans ${n} s"
        sleep "$n"
        essai=$(( essai + 1 ))
    done
    deps_vers_cache "$d/deps" "$cache"
    say "sources TTCN-3 pretes : $d"
}

# deps_ok DIR: a complete clone of its own (an interrupted clone has no valid
# HEAD; without .git, git would answer for osmo-ttcn3-hacks above it).
deps_ok() { [ -e "$1/.git" ] && git -c safe.directory='*' -C "$1" rev-parse -q --verify HEAD >/dev/null 2>&1; }

# deps_depuis_cache CACHE DEPS: seed deps/ with the cached clones it lacks;
# a broken clone left by a failed run is replaced.
deps_depuis_cache() {
    local cache="$1" deps="$2" r b n=0
    [ -d "$cache" ] || return 0
    for r in "$cache"/*/; do
        r="${r%/}"; b="$(basename "$r")"
        deps_ok "$r" || continue
        if [ -e "$deps/$b" ]; then
            deps_ok "$deps/$b" && continue
            rm -rf "${deps:?}/$b"
        fi
        cp -a "$r" "$deps/$b" && n=$(( n + 1 ))
    done
    [ "$n" = 0 ] || say "deps : $n depot(s) repris du cache $cache"
}

# deps_vers_cache DEPS CACHE: keep every complete clone for the next build.
deps_vers_cache() {
    local deps="$1" cache="$2" r b
    mkdir -p "$cache" 2>/dev/null || return 0
    for r in "$deps"/*/; do
        r="${r%/}"; b="$(basename "$r")"
        deps_ok "$r" || continue
        [ "$(git -c safe.directory='*' -C "$r" rev-parse HEAD)" = \
          "$(git -c safe.directory='*' -C "$cache/$b" rev-parse HEAD 2>/dev/null)" ] && continue
        rm -rf "${cache:?}/$b"
        cp -a "$r" "$cache/$b"
    done
}

act_build() {
    [ -z "$ROOT" ] || die "build refuse avec --root"
    local d="$GSM_ROOT/osmo-ttcn3-hacks" s rc=0
    # shellcheck disable=SC2086
    [ $# -gt 0 ] || set -- $TTCN_SUITES
    for s in "$@"; do
        say "compilation $s"
        make -C "$d" "$s" || { say "ECHEC compilation $s"; rc=1; }
    done
    return $rc
}

# Verdicts of one suite, from the JUnit XML written by start-testsuite.sh,
# each one compared with the Osmocom expected-results.xml of the suite:
#   attendu    same verdict as Osmocom CI (a known failure is "FAIL attendu")
#   INATTENDU  pass upstream, fail here: the finding
#   nouveau    test absent from expected-results.xml
# A suite with no JUnit at all is "NOT RUN": never shown as 0 fail.
# Last line: "#STATUS ok|ko" (ko = NOT RUN or an unexpected fail/error).
verdicts() {
    python3 - "$@" <<'PY'
import sys, glob, os, xml.etree.ElementTree as ET
out, suite, expected = sys.argv[1], sys.argv[2], sys.argv[3]

def verdict(tc):
    if tc.find("failure") is not None: return "fail"
    if tc.find("error") is not None: return "error"
    if tc.find("skipped") is not None: return "skip"
    return "pass"

exp = {}
try:
    for tc in ET.parse(expected).getroot().iter("testcase"):
        exp[tc.get("name")] = verdict(tc)
except (OSError, ET.ParseError):
    pass

rows, tot = [], {"pass": 0, "fail": 0, "error": 0, "skip": 0}
unexpected = 0
for f in sorted(glob.glob(os.path.join(out, "**", "junit-xml-*.log"), recursive=True)):
    try:
        root = ET.parse(f).getroot()
    except ET.ParseError:
        continue
    for tc in root.iter("testcase"):
        v, name = verdict(tc), tc.get("name", "")
        tot[v] += 1
        e = exp.get(name)
        if e is None:
            tag = "nouveau"
        elif e == v or (v == "pass"):
            tag = "attendu" if e == v else "mieux (%s en amont)" % e
        else:
            tag = "INATTENDU (%s en amont)" % e
        if v in ("fail", "error") and not tag.startswith("attendu"):
            unexpected += 1
        why = ""
        fe = tc.find("failure") if tc.find("failure") is not None else tc.find("error")
        if v in ("fail", "error") and fe is not None and fe.text:
            why = "  -- " + fe.text.strip().splitlines()[0][:140]
        rows.append("%-6s %-24s %s.%s%s" % (v.upper(), tag, tc.get("classname", ""), name, why))

notrun = []
for m in sorted(glob.glob(os.path.join(out, "*", "NOT_RUN"))):
    cfg = os.path.basename(os.path.dirname(m))
    for l in open(m, errors="replace").read().splitlines():
        notrun.append("NOTRUN config %-10s %s" % (cfg, l))

n = sum(tot.values())
if n == 0:
    print("== %s : NOT RUN (aucun resultat JUnit : la suite n a pas demarre, voir les journaux)" % suite)
    print("#STATUS ko")
    sys.exit(0)
print("== %s : %d pass, %d fail, %d error, %d skip  -> %d inattendu(s) / %d connus d Osmocom%s"
      % (suite, tot["pass"], tot["fail"], tot["error"], tot["skip"], unexpected,
         tot["fail"] + tot["error"] - unexpected,
         ("  + %d config(s) NOT RUN" % len({l.split()[2] for l in notrun})) if notrun else ""))
if notrun:
    print("\n".join(notrun))
print("\n".join(rows))
print("#STATUS %s" % ("ko" if unexpected or notrun else "ok"))
PY
}

# verdicts.txt: rebuilt from every suite present in $TTCN_OUT, so that
# re-running one suite (run stp) keeps the others. Returns 1 if any is ko.
verdicts_all() {
    local d="$GSM_ROOT/osmo-ttcn3-hacks" s v rc=0
    : > "$TTCN_OUT/verdicts.txt"
    {
        echo "# osmo-ttcn3-hacks $(git -c safe.directory='*' -C "$d" log -1 --format='%h (%cs)' 2>/dev/null)," \
             "TITAN $(ttcn3_compiler -v 2>&1 | sed -n 's/.*Version: *//p' | head -1), IUT = $TTCN_BIN, $(date -R)"
        if [ -s "$TTCN_OUT/iut-versions.txt" ]; then
            sort -u "$TTCN_OUT/iut-versions.txt" | while IFS=$'\t' read -r b v; do
                printf '#   IUT %-20s %s\n' "$b" "$v"
            done
            echo "#   compiles par : $(dpkg-query -W -f='${Package} ${Version}  ' 'osmo-build-*' 2>/dev/null \
                | tr -s ' ' '\n' | paste - - | grep -E 'hlr|mgw|sigtran|sip-connector' | tr '\t\n' '=' | sed 's/=$//; s/=osmo/  osmo/g')"
        fi
        for s in $(cd "$TTCN_OUT" && find . -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | sort); do
            [ -d "$d/$s" ] || continue
            v="$(verdicts "$TTCN_OUT/$s" "$s" "$d/$s/expected-results.xml")"
            printf '%s\n' "$v" | grep -v '^#STATUS'
            printf '%s\n' "$v" | grep -q '^#STATUS ko' && echo "#KO $s"
            echo
        done
        echo "# journaux TITAN, IUT-<nom>.log et pcaps (un par test) :"
        echo "#   $TTCN_OUT/<suite>/<config>/testsuite/"
        echo "#   pcaps : $(find "$TTCN_OUT" \( -name '*.pcap.gz' -o -name '*.pcapng' \) | wc -l) fichier(s) (<Suite>.<TC>.pcap.gz)"
    } > "$TTCN_OUT/verdicts.txt"
    if grep -q '^#KO ' "$TTCN_OUT/verdicts.txt"; then
        sed -i "1a # BILAN : KO ($(grep '^#KO ' "$TTCN_OUT/verdicts.txt" | cut -d' ' -f2 | tr '\n' ' '))" "$TTCN_OUT/verdicts.txt"
        rc=1
    else
        sed -i '1a # BILAN : OK (aucun echec inattendu, toutes les suites ont tourne)' "$TTCN_OUT/verdicts.txt"
    fi
    return $rc
}

# testenv*.cfg -> shell lines: "T <program> <config> <copy...>" for the
# testsuite, then "C <name>|<program>|<copy>|<prepare>|<vty_port>" per component.
cfg_parse() {
    python3 - "$1" <<'PY'
import sys, configparser
c = configparser.ConfigParser(interpolation=None)
c.read(sys.argv[1])
t = c["testsuite"]
print("T|%s|%s|%s" % (t["program"], t["config"], t.get("copy", "")))
for n in c.sections():
    if n == "testsuite":
        continue
    k = c[n]
    for unsup in ("setup", "clean"):
        if unsup in k:
            print("W|%s: %s= ignore" % (n, unsup))
    print("C|%s|%s|%s|%s|%s" % (n, k["program"], k.get("copy", ""), k.get("prepare", ""), k.get("vty_port", "")))
PY
}

wait_port() {   # wait_port PORT SECONDS
    local i
    for i in $(seq 1 $(( $2 * 2 ))); do
        ss -ltn "sport = :$1" 2>/dev/null | grep -q LISTEN && return 0
        sleep 0.5
    done
    return 1
}

# One testenv*.cfg of one suite, against the bench binaries.
run_cfg() {
    local d="$1" s="$2" f="$3" name td line kind a b c e g pids=() rc=0
    name="$(basename "$f" .cfg)"; name="${name#testenv}"; name="${name#_}"; name="${name:-default}"
    td="$TTCN_OUT/$s/$name"
    rm -rf "$td"; mkdir -p "$td/testsuite"
    # Common.cfg sets TTCN3_HACKS_PATH := ".." in [DEFINE]: from <td>/testsuite
    # that is <td>, where ttcn3-tcpdump-start.sh does not exist (exit 127, no
    # pcap). Pointed at the checkout, as testenv does.
    sed "s#^TTCN3_HACKS_PATH := .*#TTCN3_HACKS_PATH := \"$d\"#" "$d/Common.cfg" > "$td/Common.cfg"
    local tprog tcfg tcopy
    while IFS='|' read -r kind a b c e g; do
        case "$kind" in
            W) say "  attention : $a" ;;
            T) tprog="$a"; tcfg="$b"; tcopy="$c"
               # The suite config includes <Suite>.default (and sometimes other
               # *.cfg/*.default of its directory): copy them all, as testenv.
               # shellcheck disable=SC2086
               ( cd "$d/$s" && cp -a "$tcfg" $tcopy ./*.default "$td/testsuite/" 2>/dev/null ) ;;
            C) if [ -n "$g" ] && ss -ltn "sport = :$g" 2>/dev/null | grep -q LISTEN; then
                   say "  $a : port VTY $g deja pris : $(ss -ltnpH "sport = :$g" | grep -o 'users:.*')"
                   say "  arreter le banc (./start.sh --stop) ou le processus ci-dessus"; rc=1
                   echo "$a : port VTY $g deja pris" >> "$td/NOT_RUN"; continue
               fi
               mkdir -p "$td/$a"
               # shellcheck disable=SC2086
               [ -n "$c" ] && ( cd "$d/$s" && cp -a $c "$td/$a/" )
               ( cd "$td/$a" && PATH="$TTCN_BIN:$PATH" && { [ -z "$e" ] || bash -c "$e"; } ) \
                   || say "  $a : prepare echoue ($e)"
               say "  IUT $a : $TTCN_BIN/${b%% *} (${b#* }) : $("$TTCN_BIN/${b%% *}" --version 2>&1 | head -1)"
               printf '%s\t%s\n' "${b%% *}" "$("$TTCN_BIN/${b%% *}" --version 2>&1 | head -1)" >> "$TTCN_OUT/iut-versions.txt"
               ( cd "$td/$a" && PATH="$TTCN_BIN:$PATH" exec setsid bash -c "exec $b" ) \
                   > "$td/$a/$a.log" 2>&1 &
               pids+=($!)
               if [ -n "$g" ] && ! wait_port "$g" 15; then
                   say "  $a : VTY $g muet apres 15 s (voir $td/$a/$a.log)"; rc=1
                   # The reason, from the IUT log (config line refused, bind...).
                   printf '%s : VTY %s muet ; %s\n' "$a" "$g" \
                       "$(sed 's/\x1b\[[0-9;]*m//g' "$td/$a/$a.log" | grep -A1 -m1 -E 'Error occurred during reading|Address already in use|There is no such command' \
                          | tr -s ' \t\n' ' ' | cut -c1-160)" >> "$td/NOT_RUN"
               fi ;;
        esac
    done < <(cfg_parse "$f")
    if [ "$rc" = 0 ]; then
        # IPL4asp binds client sockets without a local port to 0.0.0.0:9999 by
        # default, taken here by open5gs-webui: "bind failed: Address already in
        # use" and every test fails before reaching the IUT. Ephemeral port.
        printf '\n# scripts/ttcn.sh\n[TESTPORT_PARAMETERS]\n*.*.defaultListeningPort := "%s"\n' \
            "$TTCN_IPL4_PORT" >> "$td/testsuite/$tcfg"
        say "  suite $tprog ($tcfg)"
        # Common.cfg: TCPDUMP_START/STOP from $TTCN3_HACKS_PATH, one pcap per test
        # in $TTCN3_PCAP_PATH.
        ( cd "$td/testsuite" && TTCN3_HACKS_PATH="$d" TTCN3_PCAP_PATH="$td/testsuite" \
              "$d/start-testsuite.sh" "$d/_build/$s/$tprog" "$tcfg" ) \
            > "$td/testsuite/console.log" 2>&1 || rc=1
        compgen -G "$td/testsuite/junit-xml-*.log" >/dev/null \
            || echo "suite sans resultat JUnit (voir testsuite/console.log)" >> "$td/NOT_RUN"
    fi
    local p
    for p in "${pids[@]+"${pids[@]}"}"; do kill -TERM -- "-$p" 2>/dev/null || kill "$p" 2>/dev/null; done
    sleep 1
    for p in "${pids[@]+"${pids[@]}"}"; do kill -KILL -- "-$p" 2>/dev/null; done
    wait 2>/dev/null
    # The IUT log next to the TITAN logs of the run (same directory, IUT-<name>.log).
    local comp
    for comp in "$td"/*/; do
        comp="$(basename "$comp")"; [ "$comp" = testsuite ] && continue
        [ -f "$td/$comp/$comp.log" ] && cp -a "$td/$comp/$comp.log" "$td/testsuite/IUT-$comp.log"
    done
    return $rc
}

# Before the campaign: the bench must be stopped and the ports of the selected
# suites free. Ports: the vty_port of every testenv*.cfg, plus the IUT service
# ports the suites connect to (GSUP 4222, MGCP 2427, M3UA 2905, IPA 5000, SIP
# 5060, MNCC socket). Refuses with the holder of each port.
precheck() {
    local d="$1"; shift
    # 9998, 9999: local ports of stp clients, set in the suites themselves
    # (STP_Tests_M3UA_TCP.cfg, STP_Tests_IPA_M3UA.cfg, STP_Tests_IPA.ttcn:430), not changeable.
    local s f ports="4222 2427 2905 5000 5060 9998 9999" busy="" p who
    for s in "$@"; do
        for f in "$d/$s"/testenv*.cfg; do
            [ -f "$f" ] && ports="$ports $(sed -n 's/^vty_port=//p' "$f")"
        done
    done
    if pgrep -f 'qosmo/run.sh|operateur/run.sh|osmo-bsc -c|osmo-msc -c|osmo-bts-trx|/etc/osmocom/osmo-(hlr|mgw|stp|sip-connector)\.cfg' >/dev/null; then
        say "le banc tourne encore :"
        pgrep -af 'qosmo/run.sh|operateur/run.sh|osmo-bsc -c|osmo-msc -c|osmo-bts-trx|/etc/osmocom/osmo-(hlr|mgw|stp|sip-connector)\.cfg' \
            | sed 's/^/[ttcn]   /' | cut -c1-140
        busy=1
    fi
    for p in $(echo "$ports" | tr ' ' '\n' | sort -un); do
        who="$( { ss -ltnpH "sport = :$p"; ss -lunpH "sport = :$p"; ss -lnpH -A sctp "sport = :$p"; } 2>/dev/null \
                | grep -o 'users:.*' | head -1)"
        [ -n "$who" ] && { say "port $p pris : $who"; busy=1; }
    done
    [ -z "$busy" ] || die "campagne refusee : arreter le banc (sudo ./start.sh --stop) et les processus ci-dessus (un service : TTCN_LIBERER=<unite>, ex. open5gs-webui)"
}

# TTCN_LIBERER="unit ...": systemd units stopped for the campaign (they hold a
# suite port, e.g. open5gs-webui on 9999) and started again on exit.
liberer() {
    local u
    for u in $TTCN_LIBERER; do
        systemctl is-active -q "$u" || continue
        say "arret temporaire de $u (relance en fin de campagne)"
        systemctl stop "$u" && TTCN_RELANCER="$TTCN_RELANCER $u"
    done
    # shellcheck disable=SC2064
    trap 'for u in $TTCN_RELANCER; do say "relance de $u"; systemctl start "$u"; done' EXIT
}

act_run() {
    [ -z "$ROOT" ] || die "run refuse avec --root"
    local d="$GSM_ROOT/osmo-ttcn3-hacks" s f rc=0 cfgs
    command -v ttcn3_compiler >/dev/null || die "eclipse-titan absent : scripts/ttcn.sh titan"
    mkdir -p "$TTCN_OUT"
    # shellcheck disable=SC2086
    [ $# -gt 0 ] || set -- $TTCN_SUITES
    [ -z "${TTCN_LIBERER:-}" ] || liberer
    [ "${TTCN_NO_PRECHECK:-0}" = 1 ] || precheck "$d" "$@"
    : > "$TTCN_OUT/iut-versions.txt.new"
    [ -f "$TTCN_OUT/iut-versions.txt" ] && cp "$TTCN_OUT/iut-versions.txt" "$TTCN_OUT/iut-versions.txt.new"
    mv "$TTCN_OUT/iut-versions.txt.new" "$TTCN_OUT/iut-versions.txt"
    for s in "$@"; do
        [ -d "$d/$s" ] || { say "$s : suite inconnue"; rc=1; continue; }
        rm -rf "${TTCN_OUT:?}/$s"; mkdir -p "$TTCN_OUT/$s"
        say "== $s : compilation TITAN (make $s)"
        make -C "$d" "$s" > "$TTCN_OUT/$s/build.log" 2>&1 \
            || { say "$s : compilation echouee (voir $s/build.log)"; rc=1; continue; }
        # Several testenv*.cfg: the Osmocom ones if named so (hlr: osmo, not
        # pyhss), otherwise all of them (stp: ipa, m3ua, tcap...).
        if [ -n "$TTCN_CFG" ]; then cfgs=("$d/$s"/testenv_$TTCN_CFG.cfg)
        elif compgen -G "$d/$s/testenv_osmo*.cfg" >/dev/null; then cfgs=("$d/$s"/testenv_osmo*.cfg)
        else cfgs=("$d/$s"/testenv*.cfg)
        fi
        for f in "${cfgs[@]}"; do
            [ -f "$f" ] || continue
            say "-- $s / $(basename "$f")"
            run_cfg "$d" "$s" "$f" || rc=1
        done
        verdicts "$TTCN_OUT/$s" "$s" "$d/$s/expected-results.xml" | grep -v '^#STATUS'
    done
    verdicts_all || rc=1
    say "$(sed -n 2p "$TTCN_OUT/verdicts.txt")"
    say "verdicts : $TTCN_OUT/verdicts.txt"
    return $rc
}

act_pack() {
    local zip="${1:-$TTCN_ZIP}"
    [ -d "$TTCN_OUT" ] || die "$TTCN_OUT absent (lancer run d abord, ou TTCN_OUT=...)"
    rm -f "$zip"
    ( cd "$(dirname "$TTCN_OUT")" && zip -qr "$zip" "$(basename "$TTCN_OUT")" ) || die "zip $zip"
    say "archive : $zip ($(du -h "$zip" | cut -f1))"
}

while [ $# -gt 0 ]; do
    case "$1" in
        --root)   ROOT="${2:?--root DIR}"; shift ;;
        --root=*) ROOT="${1#*=}" ;;
        -h|--help) sed -n '2,36p' "$0"; exit 0 ;;
        *) break ;;
    esac
    shift
done
[ -z "$ROOT" ] || [ -d "$ROOT/etc" ] || die "--root $ROOT : pas un rootfs"
[ "$(id -u)" = 0 ] || die "a lancer en root (apt, chroot, setcap de testenv)"
[ $# -gt 0 ] || set -- titan sources

rc=0
while [ $# -gt 0 ]; do
    a="$1"; shift
    args=()
    while [ $# -gt 0 ]; do
        case "$1" in titan|sources|build|run|pack) break ;; esac
        args+=("$1"); shift
    done
    case "$a" in
        titan)   act_titan ;;
        sources) act_sources ;;
        build)   act_build "${args[@]+"${args[@]}"}" ;;
        run)     act_run "${args[@]+"${args[@]}"}" ;;
        pack)    act_pack "${args[@]+"${args[@]}"}" ;;
        *) die "action inconnue : $a (titan|sources|build|run|pack)" ;;
    esac || rc=1
done
exit $rc
