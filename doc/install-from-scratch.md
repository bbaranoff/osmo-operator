# Installation depuis zero (generee depuis le Dockerfile)

> Fichier genere par `tools/dockerfile-to-install-md.sh` le 2026-12-09 depuis `Dockerfile`. Ne pas editer a la main : corriger le Dockerfile ou le script, puis regenerer.

## Comment lire cette page

Le Dockerfile d'osmo-operator est la description complete et testee de l'installation. Cette page le rejoue
etape par etape sur une machine nue (Ubuntu 24.04, en root), sans Docker :

- chaque `FROM ... AS <nom>` du Dockerfile est un chapitre ; sur une seule machine les etapes se suivent
  simplement, les `COPY --from=<etape>` ne sont plus necessaires (tout est deja en place) ;
- chaque `RUN` est un bloc bash a coller tel quel dans un shell root, dans l'ordre ;
- chaque `ARG`/`ENV` devient un `export` a poser avant les blocs qui suivent (les `ARG` ne traversent pas
  un `FROM` dans Docker, ici on les garde dans le shell) ;
- chaque `COPY` devient un `cp` depuis une copie du depot osmo-operator (`$REPO`, par defaut `/opt/GSM/osmo-operator`).

Le cache de paquets `.deb` (`osmo-deb install <nom> <version>`) est une optimisation du build Docker :
sans cache, la commande echoue et la branche `if ! osmo-deb install ...; then ... fi` compile depuis les
sources, ce qui est exactement ce qu'on veut sur une machine nue. `osmo-deb pack` emballe ensuite le
resultat (`make install`) ; sans `/var/cache/osmo-debs` il se contente d'installer.

```bash
export REPO=/opt/GSM/osmo-operator      # copie du depot (git clone https://github.com/bbaranoff/osmo-operator)
export ROOT=/opt/GSM
mkdir -p "$ROOT"
```

## Sommaire

1. [base](#etape-1--base) (a partir de `ubuntu:24.04`)
2. [osmo-core](#etape-2--osmo-core) (a partir de `base`)
3. [bb](#etape-3--bb) (a partir de `osmo-core`)
4. [qemu](#etape-4--qemu) (a partir de `base`)
5. [l1](#etape-5--l1) (a partir de `qemu`)
6. [grgsm-venv](#etape-6--grgsm-venv) (a partir de `osmo-core`)
7. [node](#etape-7--node) (a partir de `base`)
8. [lte](#etape-8--lte) (a partir de `base`)
9. [grgsm-1](#etape-9--grgsm-1) (a partir de `grgsm-venv`)
10. [grgsm-0](#etape-10--grgsm-0) (a partir de `base`)
11. [lte-1](#etape-11--lte-1) (a partir de `lte`)
12. [lte-0](#etape-12--lte-0) (a partir de `base`)
13. [web-1](#etape-13--web-1) (a partir de `node`)
14. [web-0](#etape-14--web-0) (a partir de `base`)
15. [grgsm-sel](#etape-15--grgsm-sel) (a partir de `grgsm-${OSMO_WITH_GNURADIO}`)
16. [lte-sel](#etape-16--lte-sel) (a partir de `lte-${OSMO_STAGE_LTE}`)
17. [web-sel](#etape-17--web-sel) (a partir de `web-${OSMO_WITH_NODE}`)
18. [osmocom-nitb](#etape-18--osmocom-nitb) (a partir de `base`)
19. [debs](#etape-19--debs) (a partir de `scratch`)

Dockerfile - osmocom-nitb base image (stable layer)

Everything long and rarely changed lives here: the full apt package list (one list, no apt in Dockerfile.run), the Osmocom stack built from source, osmocom-bb + the Calypso firmware, QEMU and its IPC device, gr-gsm/GNU Radio, the Node runtime and the web dashboard, the PulseAudio config, the systemd units, the directories and the prompt. Roughly 11 GB and 40 min to build; rebuilt only when a dependency changes.

Base ubuntu:24.04 (noble): python 3.12, gcc 13 default, *t64-renamed libraries (libasound2t64, libgnutls30t64...). The ISO (build-iso.sh) starts from the SAME noble: /root/.env and the /usr/local .so files are copied as-is into the rootfs and must find the same glibc and python. Changing the base here changes it there too.

.deb cache (packaging/osmo-deb.sh): each directory built below is emitted as a .deb in /var/cache/osmo-debs (COPY from .deb-cache/, which build.sh keeps in sync with /var/cache/osmo-debs on the host). On rebuild, `osmo-deb install` lays the package down and skips the clone + compilation; `osmo-deb pack` and `osmo-deb snapshot` build the package the first time. build.sh --no-cache sets OSMO_DEB_REFRESH=1: everything is recompiled and the cache rewritten. Sources stay in /opt/GSM: `osmo-deb pack` embeds the current tree (/opt/GSM/<name>, .git included) in the package, so a cache rebuild yields the same image with its source trees, not an image where only /usr/local survives.

Daily iteration happens in Dockerfile.run, which starts from this image (`FROM osmocom-nitb`) and only refreshes the scripts, configs, bridge and the qosmo / osmo-operator git trees.

This image is self-contained: it has its own ENTRYPOINT and start-nitb.sh runs it standalone. Do not remove its config/script COPYs because Dockerfile.run redoes them: the overlap is intentional on both sides.

The build is a graph, not a chain - BuildKit stages

Four of the five long compilations have no dependency between them (the Osmocom stack, QEMU/qosmo, the GNU Radio venv, the 4G srsRAN + Open5GS), so they build in parallel:

```text
                 base   (apt, apt-fast, osmo-deb, configs)
                   |
        +----------+--------+---------+
        |          |        |         |
    osmo-core    qemu      lte      node          <- in parallel
        |          |
   +----+-----+    |
   |    |     |    |
  bb  grgsm-  +----+
   |  venv    |
   |    |    l1     (bb: osmocom-bb — l1: c54x_exe + grgsm_exe)
   |    |     |
   +----+-----+
        |
    osmocom-nitb      (assembly: dpkg -i, then configs)
          |
        debs          (FROM scratch: the .deb cache for CI)
```

What makes the split possible: packaging/osmo-deb.sh. Each block is emitted as a .deb that contains BOTH the installed files AND the /opt/GSM source tree (cmd_pack). A parallel stage therefore exports its .deb files, and the assembly lays them back with `dpkg -i`.

Three stages are NOT parallel to osmo-core, by design - all three link to libosmocore one way or another:

```text
  - osmocom-bb : `make nofirmware` links mobile/trxcon to libosmocore;
  - c54x_exe   : its Makefile runs `pkg-config --libs libosmocoding libosmocore`;
  - gr-gsm     : its CMakeLists looks for libosmocore/libosmocoding/libosmogsm.
```

They do run in parallel WITH EACH OTHER once osmo-core is finished.

Invariant: --target osmocom-nitb (build.sh, compose.yaml) is MANDATORY, since `debs` is always the last stage of the file.

Optional groups (build.sh --without=..., the menu, docker-bake.hcl)

1 = built, 0 = left out (tools/features.conf, make menuconfig, build.sh --without=...). A stage left out is not built at all: it is selected through `FROM <stage>-${OSMO_WITH_X}` and BuildKit never reaches the unselected one; inside a stage, a component left out is an `exit 0` RUN. Its .debs (taken from the host cache) are not installed.

```text
  GRGSM_EXE    grgsm_exe, the gr-gsm layer 1 outside QEMU (stage l1)
  GNURADIO     GNU Radio + gr-osmosdr + gr-gsm (/root/.env, stage grgsm-venv)
               - lib: build.sh sets it to GRGSM_EXE
  LTE          4G: srsRAN ZeroMQ + Open5GS, osmo-lte / osmo-epc (stage lte)
  PMBOOTSTRAP  postmarketOS phone: patched pmbootstrap (stage lte)
  EGPRS_WEB    the osmo-egprs-web dashboard (stage node)
  NODE         Node 22 - lib: build.sh sets it to EGPRS_WEB
  TNCATTACH    LoRa link: the RNode as tnc0
  RNS          Reticulum (rns, rnodeconf) in /root/.env
```

OSMO_STAGE_LTE = LTE || PMBOOTSTRAP (computed by build.sh / docker-bake.hcl). Global ARGs (before the first FROM): they are only visible in FROM lines and must be redeclared inside a stage to be used there.

```bash
export OSMO_WITH_GRGSM_EXE=1
```

```bash
export OSMO_WITH_GNURADIO=1
```

```bash
export OSMO_WITH_LTE=1
```

```bash
export OSMO_WITH_PMBOOTSTRAP=1
```

```bash
export OSMO_WITH_EGPRS_WEB=1
```

```bash
export OSMO_WITH_NODE=1
```

```bash
export OSMO_WITH_TNCATTACH=1
```

```bash
export OSMO_WITH_RNS=1
```

```bash
export OSMO_STAGE_LTE=1
```

```text
  GAPK         osmo-gapk +hr (vocoder on the host: --gapk, --hr transcoder)
  SMSC         gsup-smsc-proto (proto-SMSC over GSUP)
  SMS_CODING_UTILS  sms-coding-utils (SMS PDU tools, FreeCalypso)
  TRANSCEIVER  osmocom-bb transceiver (the Calypso TRX of start.sh --bts)
  BURST_IND    osmocom-bb burst_ind: ccch_scan, bcch_scan, cell_log
  LIBOSMO_DSP  lib: set by build.sh when TRANSCEIVER or BURST_IND is on
```

```bash
export OSMO_WITH_GAPK=1
```

```bash
export OSMO_WITH_SMSC=1
```

```bash
export OSMO_WITH_SMS_CODING_UTILS=1
```

```bash
export OSMO_WITH_TRANSCEIVER=1
```

```bash
export OSMO_WITH_BURST_IND=1
```

```bash
export OSMO_WITH_LIBOSMO_DSP=1
```


## Etape 1 : base

_Dans Docker : `FROM ubuntu:24.04`. Sur une machine, on continue dans le meme systeme._

ROOT: where the sources live in the image. Fixed path; nothing to make portable inside a container.

```bash
export DEBIAN_FRONTEND=noninteractive
```

```bash
export ROOT=/opt/GSM
```

OSMO_IMAGE=1 marks "image of this repo, its network is set up by start-docker.sh / compose": network/osmo-ip-plan.sh then touches no address. A plain ubuntu:24.04 container lacks it and addresses itself like a native.

```bash
export container=docker
export OSMO_IMAGE=1
export PKG_CONFIG_PATH=/usr/local/lib/pkgconfig
export LD_LIBRARY_PATH=/usr/local/lib
export GIT_TERMINAL_PROMPT=0
```

#### ── apt-fast: parallel apt downloads

This image installs several hundred packages; apt fetches them one by one, apt-fast parallelises the downloads via aria2 (the gain is on the download, not on dpkg - installation stays sequential).

One installer for all environments: packaging/apt-fast-install.sh (this image, Dockerfile.stp, the ISO chroot, the host via build.sh). It also writes /etc/apt/apt.conf.d/90osmo-operator with the shared download settings. Built-in fallback: without GitHub, apt-fast calls apt-get and the build continues, more slowly.

Build apt cache: every apt step in this file mounts /var/cache/apt/archives as a BuildKit cache (id osmo-apt-archives, shared with Dockerfile.stp), so a rebuild re-downloads only what changed. apt-fast-install removes docker-clean and sets Keep-Downloaded-Packages, otherwise apt would delete freshly installed packages. Requires BuildKit (docker compose or docker-buildx, which build.sh installs); the legacy builder does not understand --mount.

```bash
mkdir -p "$(dirname /usr/local/sbin/apt-fast-install)" && cp -r "$REPO"/packaging/apt-fast-install.sh /usr/local/sbin/apt-fast-install
```

Ubuntu mirror measured by build.sh (packaging/apt-mirror.sh): empty = the base image sources (archive.ubuntu.com), which may be unusably slow from the host without apt saying so.

```bash
export OSMO_UBUNTU_MIRROR=""
```

```bash
export DEBIAN_FRONTEND=noninteractive
```

#### 1. System dependencies - ALL of them here. One list, one place to evolve it;

```text
   the runtime image (Dockerfile.run) needs no apt.
```

tshark pulls wireshark-common, which asks a debconf question (non-root capture) that would block a non-interactive build: answered in advance.

External coupling: install_modules/10-deps.sh EXTRACTS this list from the Dockerfile (the list is authoritative here) and must accept both `apt-get` and `apt-fast`. Do not revert this list to apt-get to work around that extractor.

```bash
echo 'wireshark-common wireshark-common/install-setuid boolean true' | debconf-set-selections
```

deb-src BEFORE the single `apt-fast update`: the gnuradio build-dep (gr-gsm, end of the block below) reads the Sources indexes. Noble writes its sources in deb822 (ubuntu.sources, "Types: deb"); the old /etc/apt/sources.list (jammy) is still handled in case the base changes (gnuradio is in universe: all components).

```bash
if [ -f /etc/apt/sources.list.d/ubuntu.sources ]; then \
        sed -i 's/^Types: deb$/Types: deb deb-src/' /etc/apt/sources.list.d/ubuntu.sources; \
    else \
        sed -nE 's|^deb (http\S+) (\S+) .*|deb-src \1 \2 main restricted universe multiverse|p' \
            /etc/apt/sources.list | sort -u > /etc/apt/sources.list.d/deb-src.list; \
    fi
```

THE apt step of this image: apt-fast-install, then the MongoDB repository (key in armored form: apt reads it through signed-by, no gpg needed), then ONE `apt-fast install` for the Osmocom stack AND the 4G stack (was osmo-lte-install --deps, in the lte and osmocom-nitb stages). curl comes from apt-fast-install.

```bash
chmod 755 /usr/local/sbin/apt-fast-install && apt-fast-install \
    && curl -fsSL --retry 3 -o /usr/share/keyrings/mongodb-server-8.0.asc https://www.mongodb.org/static/pgp/server-8.0.asc \
    && echo "deb [arch=amd64,arm64 signed-by=/usr/share/keyrings/mongodb-server-8.0.asc] https://repo.mongodb.org/apt/ubuntu noble/mongodb-org/8.0 multiverse" > /etc/apt/sources.list.d/mongodb-org-8.0.list \
    && apt-fast update && apt-fast install -y --no-install-recommends \
    # Build tools
    build-essential git gcc g++ make cmake autoconf automake libtool pkg-config wget curl \
    # Osmocom core & network dependencies
    libtalloc-dev libpcsclite-dev libsctp-dev libmnl-dev liburing-dev asterisk-moh* \
    libdbi-dev libdbd-sqlite3 libsqlite3-dev sqlite3 libc-ares-dev libgnutls28-dev \
    # Audio, radio & SIP
    libortp-dev libfftw3-dev libusb-1.0-0-dev libsofia-sip-ua-dev libsofia-sip-ua-glib-dev \
    # Python & system tools
    python3 python3-dev python3-scapy ca-certificates tmux systemd systemd-sysv \
    # Debug: gdb-multiarch to attach to the QEMU gdb-stub (ARM Calypso)
    gdb-multiarch \
    # ALSA: required by osmo-gapk for hardware audio I/O
    # (libasound2t64: noble name for libasound2, time_t 64-bit transition)
    libasound2-dev libasound2t64 alsa-utils \
    # libgsm: native GSM-FR codec (speeds up gapk in gsmfr mode)
    libgsm1-dev libgsm1 \
    # wireguard-tools: the wg0 signalling link of --wan / --lora (wiki/WAN.md)
    iptables iproute2 wireguard-tools asterisk ffmpeg \
    # build-iso sync: psmisc (pkill/killall, cleanup) + pulseaudio (gapk/parec audio chain)
    psmisc pulseaudio pulseaudio-utils binutils-arm-none-eabi \
    # Alternative toolchains: osmocom-bb jolly/testing and fixeria/burst_ind only
    # compile with gcc-9; gcc-11 is the default compiler for the rest (gcc-13 is
    # noble's and builds the Osmocom stack at the top of this file). These
    # packages are required by the update-alternatives calls below.
    gcc-9 g++-9 gcc-11 g++-11 \
    # log4cpp: used by gnuradio (gr-gsm)
    liblog4cpp5-dev \
    # QEMU Calypso (bbaranoff/qosmO): venv + numpy/scipy for the DSP tooling,
    # glib/pixman/slirp for the arm-softmmu target, ninja for meson, socat for
    # the scripts/run.sh PTYs.
    python3-venv python3-pip python3-numpy python3-scipy python3-pytest bash-completion \
    libglib2.0-dev libpixman-1-dev libslirp-dev socat ninja-build \
    # Container operation tooling:
    #   telnet   -> VTY fallback (run_modules/21-abonnes-hlr.sh) + dashboard transport
    #   whiptail -> menus of tools/vty-menu.sh and start-docker.sh
    #   xz-utils -> `tar -xJf` of the Node 22 tarball (dashboard block, end of file)
    #   libasound2-plugins -> ALSA->PulseAudio plugin, REQUIRED by configs/asound.conf
    #        (`type pulse` on gsm_out, gsm_in AND pcm.!default): without it any
    #        ALSA open (gapk, mobile) fails and audio is dead on both sides
    #   tshark/tcpdump/libcap2-bin -> capture; libcap2-bin provides the setcap below
    telnet nano whiptail xz-utils libasound2-plugins \
    tcpdump tshark libcap2-bin \
    # 4G (srsRAN ZeroMQ + srsGUI, Open5GS, MongoDB): the list of
    # tools/osmo-lte-install.sh (lte_deps), now installed here. Non-4G packages
    # already above are not repeated.
    libzmq5 libzmq3-dev libboost-program-options-dev libmbedtls-dev libconfig++-dev \
    lksctp-tools qtbase5-dev libqt5opengl5-dev libqwt-qt5-dev libboost-system-dev \
    libboost-thread-dev libboost-test-dev libgcrypt20-dev libidn-dev libmongoc-dev \
    libbson-dev libyaml-dev libnghttp2-dev libmicrohttpd-dev libcurl4-gnutls-dev \
    libtins-dev meson flex bison libssl-dev \
    mongodb-org mongodb-mongosh mongodb-database-tools \
    # GNU Radio 3.10 deps (gr-gsm, venv /root/.env below): same apt resolution as
    # the rest, no second RUN apt. (The && closes the list for the
    # install_modules/10-deps.sh extractor.)
    && apt-fast build-dep -y gnuradio \
    && rm -rf /var/lib/apt/lists/*
```

Non-root capture for the dashboard and tcpdump. Position is MANDATORY: dumpcap only exists once wireshark-common is installed (pulled by tshark, above).

```bash
setcap cap_net_raw,cap_net_admin+eip "$(command -v dumpcap)"
```

mongod starts at boot (was enabled by lte_deps); non-fatal, as before.

```bash
systemctl enable mongod >/dev/null 2>&1 || true
```

#### ── The .deb cache: the tool, then the already-built packages

.deb-cache/ is the build-context mirror of /var/cache/osmo-debs on the host (build.sh copies it in before, and brings new packages back after). Empty on the first build: everything compiles and is cached. Populated afterwards: each step below lays down its package and compiles nothing. OSMO_DEB_REFRESH=1 (build.sh --no-cache): the cache is ignored and rewritten.

```bash
export OSMO_DEB_REFRESH=0
```

```bash
mkdir -p "$(dirname /usr/local/sbin/osmo-deb)" && cp -r "$REPO"/packaging/osmo-deb.sh /usr/local/sbin/osmo-deb
```

FreeCalypso downloads (sms-coding-utils, the DSP ROM dump): tools/freecalypso-fetch.sh, official origins only, SHA256 checked, through the host cache .cache/freecalypso bind-mounted into the RUN steps that need it (never copied into the image).

```bash
mkdir -p "$(dirname /usr/local/sbin/freecalypso-fetch)" && cp -r "$REPO"/tools/freecalypso-fetch.sh /usr/local/sbin/freecalypso-fetch
```

```bash
mkdir -p "$(dirname /usr/local/share/osmo-obs-packages.list)" && cp -r "$REPO"/packaging/osmo-obs-packages.list /usr/local/share/osmo-obs-packages.list
```

```bash
mkdir -p /var/cache/osmo-debs/ && cp -r "$REPO"/.deb-cache/ /var/cache/osmo-debs/
```

```bash
chmod 755 /usr/local/sbin/osmo-deb && osmo-deb list || true
```

#### ── --fast (build.sh --fast, OSMO_FAST=1)

Nothing compiled for what has a package:

```text
  - the Osmocom network stack and its libraries: the official Osmocom binary
    repository (OBS, osmocom:latest), as osmo-minioperator does, instead of
    the osmo-core loop and the patched osmo-trx build (+ipc: NOT in the
    OBS packages, so the osmo-trx IPC/RACH patches are absent);
  - qosmo, c54x_exe (without the ROM), grgsm_exe, gnuradio + gr-gsm
    (grgsm-venv), the Calypso firmware: our .debs, from the osmo-operator
    release that build.sh --fast downloads into the .deb cache (SHA-256
    checked); `osmo-deb install` below then finds them.
```

The rest (osmocom-bb, gapk, LTE, node...) follows the usual path, against the OBS libraries. The source-built stack packages are taken OUT of the .deb cache, otherwise the final glob would lay them over the OBS ones. amd64 only.

```bash
export OSMO_FAST=0
```

```bash
export OSMO_OBS=https://downloads.osmocom.org/packages/osmocom:/latest/xUbuntu_24.04
```

```bash
export OSMO_ASC_URL=https://obs.osmocom.org/projects/osmocom/public_key
```

```bash
set -e; cd /var/cache/osmo-debs; \
    if [ "$OSMO_FAST" = 1 ]; then \
      for n in libosmocore libosmo-netif libosmo-abis libosmo-asn1-tcap libosmo-sigtran libsmpp34 libgtpnl osmo-hlr osmo-mgw osmo-ggsn osmo-sgsn osmo-msc osmo-bsc osmo-trx osmo-bts osmo-pcu osmo-sip-connector libosmo-gprs; do rm -f osmo-build-${n}_*.deb; done; \
      # gnuradio / gr-osmosdr / gr-gsm in three packages (release): the whole
      # venv package of a previous local build must not be laid over them.
      if ls osmo-build-gr-gsm_*.deb >/dev/null 2>&1; then rm -f osmo-build-grgsm-venv_*.deb; fi; \
      install -d /usr/share/osmocom-keyring; \
      curl -fsSL --retry 3 "$OSMO_ASC_URL" -o /usr/share/osmocom-keyring/osmocom.asc; \
      echo "deb [signed-by=/usr/share/osmocom-keyring/osmocom.asc] $OSMO_OBS/ ./" \
        > /etc/apt/sources.list.d/osmocom.list; \
      apt-fast update; \
      # FROZEN .debs first: build.sh --fast downloads the OBS packages of the
      # debs-HHJJAAAA release (publish-fast-debs.yml, SHA-256 checked) into
      # fast/obs/. osmocom:latest keeps one version per package: without them
      # the stack would be whatever the OBS serves today (live, as below).
      if ls fast/obs/*.deb >/dev/null 2>&1; then \
        echo "pile Osmocom : $(ls fast/obs/*.deb | wc -l) .deb OBS figes (release)"; \
        apt-get install -y --no-install-recommends ./fast/obs/*.deb; \
      else \
        echo "pile Osmocom : osmocom:latest en direct (pas de .deb figes)"; \
        apt-fast install -y --no-install-recommends $(sed 's/#.*//' /usr/local/share/osmo-obs-packages.list); \
      fi; \
      # The OBS packages enable their units: the bench starts its daemons itself.
      for u in /usr/lib/systemd/system/osmo-*.service; do \
        [ -e "$u" ] && systemctl disable "$(basename "$u")" >/dev/null 2>&1 || true; \
      done; \
      # osmocom:latest keeps one version per package (no pinning, as in
      # osmo-minioperator): the versions of this image are recorded, with the
      # SHA-256 of each .deb as the repository index gives it.
      install -d /etc/osmocom; \
      obs="$(/usr/lib/apt/apt-helper cat-file /var/lib/apt/lists/*osmocom*_Packages* 2>/dev/null | awk '/^Package:/{print $2}' | sort -u)"; \
      dpkg-query -W -f '${db:Status-Abbrev} ${Package} ${Version}\n' $obs 2>/dev/null | awk '$1=="ii" {print $2, $3}' | while read -r p v; do \
        s="$(apt-cache show "$p=$v" 2>/dev/null | sed -n 's/^SHA256: //p' | head -1)"; \
        [ -n "$s" ] || s="$(sha256sum fast/obs/"${p}"_*.deb 2>/dev/null | cut -d' ' -f1 | head -1)"; \
        echo "$p $v $s"; \
      done | sort > /etc/osmocom/versions-obs.txt; \
      cat /etc/osmocom/versions-obs.txt; \
      ldconfig; \
    fi
```

git: large postBuffer for big clones. GIT_TERMINAL_PROMPT=0 (ENV, above) makes a clone that wants a login fail fast rather than hang with no terminal.

```bash
git config --global http.postBuffer 524288000
```

_Metadonnee Docker, sans equivalent sur une machine : `SHELL ["/bin/bash", "-c"]`._

```bash
mkdir -p /etc/asterisk/ && cp -r "$REPO"/configs/*conf /etc/asterisk/
```

asound.conf must ALSO be at the root. The COPY above puts it in /etc/asterisk/, which ALSA never reads: ALSA reads /etc/asound.conf (or ~/.asoundrc). Without this second copy, `aplay -D gsm_out` returns "Unknown PCM gsm_out" and the container mobile is silent. start-docker.sh mounts the host copy (-v ...:/etc/asound.conf), but a container started otherwise (plain docker run, diagnostics) has none.

```bash
mkdir -p "$(dirname /etc/asound.conf)" && cp -r "$REPO"/configs/asound.conf /etc/asound.conf
```

```bash
cd ${ROOT}
```

#### 2. Create the osmocom user

--fast: the OBS packages already created the group and the user.

```bash
{ getent group osmocom >/dev/null || groupadd osmocom; } && \
    { id -u osmocom >/dev/null 2>&1 || useradd -r -g osmocom -s /sbin/nologin -d /var/lib/osmocom osmocom; } && \
    mkdir -p /var/lib/osmocom && chown osmocom:osmocom /var/lib/osmocom
```


## Etape 2 : osmo-core

STAGE osmo-core — the Osmocom stack: 17 repos, 4 patches, gapk, SMSC, libosmo-dsp

_Dans Docker : `FROM base`. Sur une machine, on continue dans le meme systeme._

ARG does not cross a FROM: stages that call osmo-deb or use ${ROOT} must redeclare them, otherwise ROOT is empty and OSMO_DEB_REFRESH=1 (build.sh --no-cache) does not reach this far.

```bash
export ROOT=/opt/GSM
```

```bash
export OSMO_DEB_REFRESH=0
```

```bash
export OSMO_FAST=0
```

#### 3. Build the Osmocom stack (order matters). --fast: OBS packages (stage base).

```bash
if [ "$OSMO_FAST" = 1 ]; then echo "--fast : pile Osmocom en paquets OBS, rien a compiler"; exit 0; fi; \
    for repo in \
    libosmocore:1.12.1 \
    libosmo-netif:1.7.0 \
    libosmo-abis:2.1.0 \
    libosmo-asn1-tcap:0.2.1 \
    libosmo-sigtran:2.2.1 \
    libsmpp34:1.14.5 \
    libgtpnl:1.3.3 \
    osmo-hlr:1.9.2 \
    osmo-mgw:1.15.0 \
    osmo-ggsn:1.14.0 \
    osmo-sgsn:1.13.1 \
    osmo-msc:1.15.0 \
    osmo-bsc:1.14.0 \
    osmo-trx:1.7.2 \
    osmo-bts:1.10.0 \
    osmo-pcu:1.5.2 \
    osmo-sip-connector:1.7.2 \
    libosmo-gprs:0.2.1; \
    do \
    name=$(echo $repo | cut -d: -f1) && \
    version=$(echo $repo | cut -d: -f2) && \
    \
    if [ "$name" = "libosmo-asn1-tcap" ]; then \
        GIT_URL="https://gitea.osmocom.org/ss7-in-c/$name"; \
    elif [[ "$name" =~ ^libosmo ]]; then \
        GIT_URL="https://gitea.osmocom.org/osmocom/$name"; \
    else \
        GIT_URL="https://gitea.osmocom.org/cellular-infrastructure/$name"; \
    fi && \
    \
    # Package version: the git tag, plus a suffix when the build options change
    # what the package contains, so that a cached .deb built without them is
    # never reused. libosmo-sigtran +tcap: --enable-tcap-loadsharing.
    pkgver="$version" && \
    if [ "$name" = "libosmo-sigtran" ]; then pkgver="${version}+tcap"; fi && \
    \
    # Cached package first: if present, neither clone nor compile.
    if osmo-deb install "$name" "$pkgver"; then continue; fi && \
    \
    cd ${ROOT} && \
    git clone "$GIT_URL" && cd "$name" && \
    git checkout "$version" && \
    \
    autoreconf -fi && \
    EXTRA_FLAGS="" && \
    if [ "$name" = "libosmo-abis" ]; then EXTRA_FLAGS="--disable-dahdi"; fi && \
    # TCAP-based routing/loadsharing in the STP ("tcap-routing" in an AS):
    # off by default upstream, needed by the osmo-stp TTCN-3 suite (STP_Tests_TCAP,
    # scripts/ttcn.sh) and by TCAP-aware SS7 routing. Requires libosmo-asn1-tcap.
    if [ "$name" = "libosmo-sigtran" ]; then EXTRA_FLAGS="--enable-tcap-loadsharing"; fi && \
    if [ "$name" = "osmo-msc" ]; then EXTRA_FLAGS="--enable-smpp"; fi && \
    if [ "$name" = "osmo-mgw" ]; then EXTRA_FLAGS="--enable-alsa"; fi && \
    if [ "$name" = "osmo-trx" ]; then EXTRA_FLAGS="--with-ipc"; fi && \
    if [ "$name" = "osmo-bts" ]; then EXTRA_FLAGS="--enable-virtual --enable-trx"; fi && \
    if [ "$name" = "osmo-ggsn" ]; then EXTRA_FLAGS="--enable-gtp-linux"; fi && \
    \
    ./configure $EXTRA_FLAGS && \
    make -j$(nproc) && \
    # make install under DESTDIR -> .deb in the cache -> dpkg -i into the root
    osmo-deb pack "$name" "$pkgver" make install && \
    ldconfig \
    || { echo "ECHEC build osmocom: $name"; exit 1; }; \
    done
```

#### ── osmo-trx IPC patch: align ts_initial on the TDMA frame boundary

The IPC device (calypso-ipc-device) commits RX buffers at timestamps that are multiples of 2500 (CALYPSO_SHM_BUFSIZE). The patch rounds ts_initial to the frame boundary (8*625=5000 @ 4 SPS) so device-TN0 maps to osmo-TN0 and the UL RACH hits the TS0/RACH slot. Maintained in patches/.

#### ── osmo-trx RACH UL patch: per-RA modulation table

The mobile's real RA (d_rach@0x0474, fed via /dev/shm/calypso_rach by QEMU) varies per burst. sigProcLib pre-generates osmo-trx's exact Laurent modulation for each RA 0x00..0x0f (-> /root/rach_ref_RA<nn>.cs16) and the device selects the reference for the real RA. Also adds the RACH-DET logs (Transceiver.cpp) and the libosmocoding link in COMMON_LDADD (Makefile.am, required for gsm0503_rach_ext_encode). Touches Makefile.am -> autoreconf+configure needed.

```bash
mkdir -p "$(dirname /tmp/osmo-trx-ipc-ts-frame-align.patch)" && cp -r "$REPO"/patches/osmo-trx-ipc-ts-frame-align.patch /tmp/osmo-trx-ipc-ts-frame-align.patch
```

```bash
mkdir -p "$(dirname /tmp/osmo-trx-rach-per-ra-table.patch)" && cp -r "$REPO"/patches/osmo-trx-rach-per-ra-table.patch /tmp/osmo-trx-rach-per-ra-table.patch
```

Same package name as in the loop (osmo-trx), version 1.7.2+ipc: dpkg does an upgrade. If the loop was served from the cache the source tree does not exist, so it is re-cloned before applying the patches.

```bash
if [ "$OSMO_FAST" = 1 ]; then echo "--fast : osmo-trx OBS, sans patch"; \
    elif ! osmo-deb install osmo-trx 1.7.2+ipc; then \
      { [ -d ${ROOT}/osmo-trx ] || { cd ${ROOT} \
          && git clone https://gitea.osmocom.org/cellular-infrastructure/osmo-trx \
          && git -C osmo-trx checkout 1.7.2; }; } \
      && git -C ${ROOT}/osmo-trx apply /tmp/osmo-trx-ipc-ts-frame-align.patch \
      && git -C ${ROOT}/osmo-trx apply /tmp/osmo-trx-rach-per-ra-table.patch \
      && cd ${ROOT}/osmo-trx \
      && autoreconf -fi \
      && ./configure --with-ipc \
      && make -j$(nproc) \
      && osmo-deb pack osmo-trx 1.7.2+ipc make install \
      && ldconfig; \
    fi
```

#### ── osmo-bts: built unpatched from the 1.10.0 tag

```bash
if [ "$OSMO_FAST" = 1 ]; then echo "--fast : osmo-bts OBS"; \
    elif ! osmo-deb install osmo-bts 1.10.0; then \
      { [ -d ${ROOT}/osmo-bts ] || { cd ${ROOT} \
          && git clone https://gitea.osmocom.org/cellular-infrastructure/osmo-bts \
          && git -C osmo-bts checkout 1.10.0; }; } \
      && cd ${ROOT}/osmo-bts \
      && autoreconf -fi \
      && ./configure --enable-virtual --enable-trx \
      && make -j$(nproc) \
      && osmo-deb pack osmo-bts 1.10.0 make install \
      && ldconfig; \
    fi
```

#### ── osmo-hlr: built unpatched from the 1.9.2 tag

```bash
if [ "$OSMO_FAST" = 1 ]; then echo "--fast : osmo-hlr OBS"; \
    elif ! osmo-deb install osmo-hlr 1.9.2; then \
      { [ -d ${ROOT}/osmo-hlr ] || { cd ${ROOT} \
          && git clone https://gitea.osmocom.org/cellular-infrastructure/osmo-hlr \
          && git -C osmo-hlr checkout 1.9.2; }; } \
      && cd ${ROOT}/osmo-hlr \
      && autoreconf -fi \
      && ./configure \
      && make -j$(nproc) \
      && osmo-deb pack osmo-hlr 1.9.2 make install \
      && ldconfig; \
    fi
```

#### ── osmo-msc: built unpatched from the 1.15.0 tag

```bash
if [ "$OSMO_FAST" = 1 ]; then echo "--fast : osmo-msc OBS"; \
    elif ! osmo-deb install osmo-msc 1.15.0; then \
      { [ -d ${ROOT}/osmo-msc ] || { cd ${ROOT} \
          && git clone https://gitea.osmocom.org/cellular-infrastructure/osmo-msc \
          && git -C osmo-msc checkout 1.15.0; }; } \
      && cd ${ROOT}/osmo-msc \
      && autoreconf -fi \
      && ./configure --enable-smpp \
      && make -j$(nproc) \
      && osmo-deb pack osmo-msc 1.15.0 make install \
      && ldconfig; \
    fi
```

#### ── gapk: ALSA-output probe patch (GAPK_ALSA_PROBE), NOT applied by the build ─

patches/gapk-pq-alsa-output-probe.patch is a diagnostic (inert unless GAPK_ALSA_PROBE=1) that tells whether a silent MS listener is caused upstream (PCM already zero in the gapk chain) or downstream (ALSA/PulseAudio). It is kept versioned in patches/ but not applied here, so an upstream change to pq_alsa.c cannot break the image. To re-enable: apply it after the `git clone`, before `cd osmo-gapk`, in the RUN below (it cannot stay as a `#` line inside the `\` continuation), i.e.

```text
  git -C ${ROOT}/osmo-gapk apply /tmp/gapk-pq-alsa-output-probe.patch && \
```

and add back:

```text
  COPY patches/gapk-pq-alsa-output-probe.patch /tmp/gapk-pq-alsa-output-probe.patch
```

Check first with: git -C <gapk clone> apply --check patches/gapk-pq-alsa-output-probe.patch --enable-gsmhr: the GSM-HR codec (ETSI 06.06 reference code, downloaded from 3gpp.org by libgsmhr/fetch_sources.py) for the HR <-> FR transcoder between osmo-mgw and Asterisk (start.sh --hr). libgsmhr is built first and alone: a parallel make compiles libgsmhr.c before the download has finished. The deb version carries "+hr" so that a cached package built without the codec is not reused.

```bash
export OSMO_WITH_GAPK=1
```

```bash
export OSMO_WITH_SMSC=1
```

```bash
export OSMO_WITH_SMS_CODING_UTILS=1
```

```bash
export OSMO_WITH_LIBOSMO_DSP=1
```

```bash
if [ "$OSMO_WITH_GAPK" != 1 ]; then echo "osmo-gapk : composant desactive"; \
    elif ! osmo-deb install osmo-gapk 0.git+hr; then \
      cd ${ROOT} && \
      git clone https://gitea.osmocom.org/osmocom/gapk osmo-gapk && \
      cd osmo-gapk && \
      autoreconf -fi && \
      ./configure --enable-alsa --enable-gsmhr && \
      make -C libgsmhr && \
      make -j$(nproc) && \
      osmo-deb pack osmo-gapk 0.git+hr make install && \
      ldconfig; \
    fi
```

#### ── gsup-smsc-proto: external SMSC connected to OsmoHLR over GSUP

Programs: proto-smsc-daemon (MO SMS reception + MT relay over GSUP)

```text
          proto-smsc-sendmt (MT SMS injection over a local UNIX socket)
```

Build deps: libosmocore, libosmogsm, libosmo-gsup-client The top-level Makefile forces DESTDIR= empty, so the two sub-directories are installed here directly with the DESTDIR that osmo-deb sets (their own Makefiles honour it).

```bash
if [ "$OSMO_WITH_SMSC" != 1 ]; then echo "gsup-smsc-proto : composant desactive"; \
    elif ! osmo-deb install gsup-smsc-proto 0.git; then \
      cd ${ROOT} && \
      git clone https://gitea.osmocom.org/themwi/gsup-smsc-proto && \
      cd gsup-smsc-proto && \
      ./configure --with-osmo=/usr/local && \
      make -j$(nproc) && \
      osmo-deb pack gsup-smsc-proto 0.git \
        sh -c 'for i in daemon sendmt; do make -C "$i" DESTDIR="$DESTDIR" install || exit 1; done' && \
      ldconfig; \
    fi
```

#### ── sms-coding-utils: SMS PDU encode/decode (GSM 03.40)

sms-encode-text, gen-sms-deliver-pdu, sms-pdu-decode, etc. The top-level Makefile sets DESTDIR= empty and passes it to sub-directories; a variable given on make's COMMAND LINE wins and propagates, hence the explicit `make install DESTDIR=...`. bindir is /usr/local/bin per configure. The tarball comes from www.freecalypso.org through .cache/freecalypso (filled by build.sh before the build; an empty cache is filled inside the step, the rw bind mount discards it afterwards, nothing lands in the image).

```bash
if [ "$OSMO_WITH_SMS_CODING_UTILS" != 1 ]; then echo "sms-coding-utils : composant desactive"; \
    elif ! osmo-deb install sms-coding-utils 0.r1; then \
      cd ${ROOT} && \
      freecalypso-fetch --cache /opt/GSM/.cache/freecalypso --dest ${ROOT} sms-coding-utils-latest.tar.bz2 && \
      tar xf sms-coding-utils-latest.tar.bz2 && \
      cd sms-coding-utils-r1 && \
      ./configure && \
      make -j$(nproc) && \
      osmo-deb pack sms-coding-utils 0.r1 \
        sh -c 'mkdir -p "$DESTDIR/usr/local/bin" && make install DESTDIR="$DESTDIR"'; \
    fi
```

#### ── libosmo-dsp (transceiver/burst_ind dependency)

```bash
if [ "$OSMO_WITH_LIBOSMO_DSP" != 1 ]; then echo "libosmo-dsp : non selectionne (ni transceiver ni burst_ind)"; \
    elif ! osmo-deb install libosmo-dsp 0.git; then \
      cd /opt/GSM \
      && git clone https://gitea.osmocom.org/sdr/libosmo-dsp.git \
      && cd libosmo-dsp \
      && autoreconf -fi \
      && ./configure \
      && make -j$(nproc) \
      && osmo-deb pack libosmo-dsp 0.git make install \
      && ldconfig; \
    fi
```


## Etape 3 : bb

STAGE bb — osmocom-bb, the Calypso firmware and the two gcc-9 branches

_Dans Docker : `FROM osmo-core`. Sur une machine, on continue dans le meme systeme._

ARG does not cross a FROM: stages that call osmo-deb or use ${ROOT} must redeclare them, otherwise ROOT is empty and OSMO_DEB_REFRESH=1 (build.sh --no-cache) does not reach this far.

```bash
export ROOT=/opt/GSM
```

```bash
export OSMO_DEB_REFRESH=0
```

#### ── Calypso build

Three patches are applied to osmocom-bb and the WHOLE tree is snapshotted into the package: trx_toolkit, osmocon and the host binaries are read from the tree at runtime, not only from /usr/local. The same three patches are also applied natively by install_modules/40-patches.sh.

```text
  - clck-gen-frame-tolerance: fake_trx's TDMA clock only resets for a delay
    larger than one frame (4.615 ms), so sub-frame jitter no longer drops
    speech frames.
  - plmn-a6-reinsert: a SIM re-inserted without RPLMN (SAP reconnect) no
    longer stays in A6 with an "unhandled" PLMN search.
  - sim-plmn-from-bcd: PLMNsel / FPLMN read with osmo_plmn_to_bcd instead of
    from_bcd.
```

patches/osmocom-bb-osmocon-kc-filter.patch is kept for reference but not applied (the Kc comes from calypso_dsp_shunt.c via /dev/shm/calypso_kc_l1).

```bash
mkdir -p "$(dirname /tmp/osmocom-bb-clck-gen-frame-tolerance.patch)" && cp -r "$REPO"/patches/osmocom-bb-clck-gen-frame-tolerance.patch /tmp/osmocom-bb-clck-gen-frame-tolerance.patch
```

```bash
mkdir -p "$(dirname /tmp/osmocom-bb-plmn-a6-reinsert.patch)" && cp -r "$REPO"/patches/osmocom-bb-plmn-a6-reinsert.patch /tmp/osmocom-bb-plmn-a6-reinsert.patch
```

```bash
mkdir -p "$(dirname /tmp/osmocom-bb-sim-plmn-from-bcd.patch)" && cp -r "$REPO"/patches/osmocom-bb-sim-plmn-from-bcd.patch /tmp/osmocom-bb-sim-plmn-from-bcd.patch
```

```text
  - mobile-lora-ptt: "take" / "release" in the mobile's VTY, the walkie-talkie
    semaphore of the LoRa voice link (start.sh --lora, wiki/LoRa.md).
```

```bash
mkdir -p "$(dirname /tmp/osmocom-bb-mobile-lora-ptt.patch)" && cp -r "$REPO"/patches/osmocom-bb-mobile-lora-ptt.patch /tmp/osmocom-bb-mobile-lora-ptt.patch
```

OSMOCOM_BB_REF: osmocom-bb is PINNED. Upstream a0a315e2 "trxcon/trx_if: migrate to libosmo-trx" removed trxcon from `make nofirmware` and made it require libosmo-trx, so a clone of HEAD no longer produces src/host/trxcon/src/trxcon. eac4eed1 is the bench tree the three patches are made against.

```bash
export OSMOCOM_BB_REF=eac4eed1
```

The package carries the pin (0.git.<ref>): moving OSMOCOM_BB_REF drops a cached osmocom-bb.

```bash
if ! osmo-deb install osmocom-bb "0.git.${OSMOCOM_BB_REF}"; then \
      cd ${ROOT} && \
      git clone https://gitea.osmocom.org/phone-side/osmocom-bb && \
      git -C ${ROOT}/osmocom-bb checkout -q ${OSMOCOM_BB_REF} && \
      git -C ${ROOT}/osmocom-bb apply /tmp/osmocom-bb-clck-gen-frame-tolerance.patch && \
      git -C ${ROOT}/osmocom-bb apply /tmp/osmocom-bb-plmn-a6-reinsert.patch && \
      git -C ${ROOT}/osmocom-bb apply /tmp/osmocom-bb-sim-plmn-from-bcd.patch && \
      git -C ${ROOT}/osmocom-bb apply /tmp/osmocom-bb-mobile-lora-ptt.patch && \
      cd osmocom-bb/src && \
      # Full build: firmware (layer1.bin/.elf for Calypso) + host tools (mobile,
      # trxcon, virtphy, ccch_scan). The firmware is needed for PHY_MODE=qemu,
      # where QEMU emulates a Calypso and runs layer1.
      make nofirmware && \
      osmo-deb snapshot osmocom-bb "0.git.${OSMOCOM_BB_REF}" ${ROOT}/osmocom-bb; \
    fi
```

#### ── Firmware Calypso prebuild (layer1.highram.*)

`make nofirmware` above does NOT build the firmware: the prebuilt binaries from bbaranoff/firmware are fetched and placed where PHY_MODE=qemu looks for them. Order is fixed: this block needs BOTH this clone AND the /opt/GSM/ osmocom-bb tree above. GIT_TERMINAL_PROMPT=0 makes a login-prompting clone fail fast with no terminal; --depth 1 fetches only the prebuilt binaries, not the history. [2026-12-04] THE COMMIT IS IN THE VERSION (osmo-deb gitver): 0.git.<head of the repository>. A cached package of another commit is not installed, the tree is cloned again. FIRMWARE_REF (packaging/osmo-refs.sh, given by build.sh and the workflows) is that head: as a build argument it also renews this layer when the repository moves; empty, osmo-deb reads the head.

```bash
export FIRMWARE_REF=""
```

```bash
v="$(osmo-deb gitver https://github.com/bbaranoff/firmware "$FIRMWARE_REF")"; \
    if ! osmo-deb install calypso-firmware "$v"; then \
      GIT_TERMINAL_PROMPT=0 git clone --depth 1 \
        https://github.com/bbaranoff/firmware /opt/GSM/firmware \
      && osmo-deb snapshot calypso-firmware "$v" /opt/GSM/firmware; \
    fi
```

The single firmware copy lives in /opt/GSM/firmware: that is what both QEMU (-kernel .elf) and osmocon (romload .bin) are given (qemu paths.env knows only $GSM_ROOT/firmware). If you recompile the firmware in osmocom-bb, place the result in /opt/GSM/firmware.

#### ── GCC 9 for the experimental osmocom-bb branches (jolly/testing, burst_ind) ─

gcc-9 and gcc-11 are installed with the rest, above; here we only declare the alternatives, whose order matters for osmocom-bb.

```bash
update-alternatives --install /usr/bin/gcc gcc /usr/bin/gcc-9 90 \
       --slave /usr/bin/g++ g++ /usr/bin/g++-9 \
    && update-alternatives --install /usr/bin/gcc gcc /usr/bin/gcc-11 110 \
       --slave /usr/bin/g++ g++ /usr/bin/g++-11
```

```bash
update-alternatives --set gcc /usr/bin/gcc-9
```

osmocom-bb jolly/testing -> transceiver (soft-SDR BTS for Calypso) Both the binary AND the tree go into the package, so the sources survive a cache rebuild (see the .deb cache note in the header). patches/osmocom-bb-transceiver-qemu-bench.patch: the host `transceiver` app serves the emulated Calypso (start-native.sh --osmo-trx, c54x_exe/run.sh OSMO_TRX=1): --no-sync (BTS mode from reset, no cell to listen to), --ts-mask (single timeslot), --l1ctl/--base-port, and SETTSC/SETFORMAT/NOMTXPOWER acknowledged (osmo-bts-trx >= 1.3 treats them as critical). Also applied natively by install_modules/40-patches.sh.

```bash
mkdir -p "$(dirname /tmp/osmocom-bb-transceiver-qemu-bench.patch)" && cp -r "$REPO"/patches/osmocom-bb-transceiver-qemu-bench.patch /tmp/osmocom-bb-transceiver-qemu-bench.patch
```

```bash
export OSMO_WITH_TRANSCEIVER=1
```

```bash
export OSMO_WITH_BURST_IND=1
```

```bash
if [ "$OSMO_WITH_TRANSCEIVER" != 1 ]; then echo "transceiver : composant desactive"; \
    elif ! osmo-deb install osmocom-bb-transceiver 0.git; then \
      git clone --branch jolly/testing --depth 1 \
        https://gitea.osmocom.org/phone-side/osmocom-bb.git \
        /opt/GSM/osmocom-bb-transceiver \
      && git -C /opt/GSM/osmocom-bb-transceiver apply /tmp/osmocom-bb-transceiver-qemu-bench.patch \
      && cd /opt/GSM/osmocom-bb-transceiver/src \
      && make HOST_layer23_CONFARGS=--enable-transceiver nofirmware -j$(nproc) \
      && cp /opt/GSM/osmocom-bb-transceiver/src/host/layer23/src/transceiver/transceiver \
         /usr/local/bin/transceiver \
      && osmo-deb snapshot osmocom-bb-transceiver 0.git /usr/local/bin/transceiver \
             /opt/GSM/osmocom-bb-transceiver; \
    fi
```

osmocom-bb fixeria/burst_ind -> ccch_scan / bcch_scan / cell_log ccch_scan gets the -a option (patches/osmocom-bb-burst_ind-ccch-scan-arfcn.patch): without it it asks FBSB on its built-in ARFCN 871 instead of the cell's, and never synchronises (result=255).

```bash
if [ "$OSMO_WITH_BURST_IND" != 1 ]; then echo "burst_ind : composant desactive"; \
    elif ! osmo-deb install osmocom-bb-burst-ind 0.git; then \
      git clone --branch fixeria/burst_ind --depth 1 \
        https://gitea.osmocom.org/phone-side/osmocom-bb.git \
        /opt/GSM/osmocom-bb-burst_ind \
      && cd /opt/GSM/osmocom-bb-burst_ind/src \
      && sed -i 's/return L23_OPT_TAP | L23_OPT_DBG;/return L23_OPT_TAP | L23_OPT_DBG | L23_OPT_ARFCN;/' \
           host/layer23/src/misc/app_ccch_scan.c \
      && grep -q 'L23_OPT_DBG | L23_OPT_ARFCN' host/layer23/src/misc/app_ccch_scan.c \
      && make nofirmware -j$(nproc) \
      && cp /opt/GSM/osmocom-bb-burst_ind/src/host/layer23/src/misc/ccch_scan \
         /usr/local/bin/ccch_scan \
      && { cp /opt/GSM/osmocom-bb-burst_ind/src/host/layer23/src/misc/bcch_scan \
         /usr/local/bin/bcch_scan 2>/dev/null || true; } \
      && { cp /opt/GSM/osmocom-bb-burst_ind/src/host/layer23/src/misc/cell_log \
         /usr/local/bin/cell_log 2>/dev/null || true; } \
      && osmo-deb snapshot osmocom-bb-burst-ind 0.git /opt/GSM/osmocom-bb-burst_ind \
           $(ls /usr/local/bin/ccch_scan /usr/local/bin/bcch_scan /usr/local/bin/cell_log 2>/dev/null); \
    fi
```

Back to the default compiler: this stage only produces .deb files, but leaving it on gcc-9 would trap anyone deriving a step from it.

```bash
update-alternatives --set gcc /usr/bin/gcc-11
```


## Etape 4 : qemu

STAGE qemu — the single QEMU tree: /opt/GSM/qosmo (--enable-l1-grgsm)

_Dans Docker : `FROM base`. Sur une machine, on continue dans le meme systeme._

ARG does not cross a FROM: stages that call osmo-deb or use ${ROOT} must redeclare them, otherwise ROOT is empty and OSMO_DEB_REFRESH=1 (build.sh --no-cache) does not reach this far.

```bash
export ROOT=/opt/GSM
```

```bash
export OSMO_DEB_REFRESH=0
```

QEMU Calypso — virtual RAN (emulated baseband)

Architecture:

```text
  - QEMU emulates a Calypso SoC (ARM7TDMI + DSP TMS320C54x)
  - the ARM runs the real osmocom-bb firmware layer1.highram.elf
  - the DSP loads the real ROM (calypso_dsp.txt) at boot
  - bridge.py relays bursts between osmo-bts-trx (UDP 5700-5702) and the DSP
    BSP (UDP 6702), with QEMU as the TDMA clock master
  - the mobile (layer23) connects directly to the L1CTL socket published by
    the firmware via QEMU's serial PTY
```

See scripts/run.sh PHY_MODE=qemu for the runtime orchestration.

qosmo + c54x_exe + grgsm_exe

```text
  /opt/GSM/qosmo      single QEMU tree (bbaranoff/qosmO), --enable-l1-grgsm.
                      Carries run.sh, run_modules, cfgs. The same binary serves
                      the --dsp mode: CALYPSO_DSP_EXTERN=1 disables the gr-gsm
                      L1 there. `ninja install` also installs the C launcher
                      `qosmo`.
  /opt/GSM/c54x_exe   the C54x OUTSIDE QEMU (TI mask-ROM, its ROM in rom/).
                      Builds the /opt/GSM/qosmo sources: AFTER qosmo.
  /opt/GSM/grgsm_exe  the gr-gsm layer 1 outside QEMU, same qosmo sources.
```

The WHOLE qosmo tree is snapshotted, build/ included: QEMU_BIN points at $OQC_ROOT/build/qemu-system-arm, and QEMU reads build/qemu-bundle to relocate itself (see Dockerfile.lite). [2026-12-04] qosmo 0.git.<commit> (osmo-deb gitver, see the firmware above): the head of the repository, QOSMO_REF when build.sh or a workflow gives it. The clone is put ON that commit.

```bash
export QOSMO_REF=""
```

```bash
v="$(osmo-deb gitver https://github.com/bbaranoff/qosmO "$QOSMO_REF")"; \
    if ! osmo-deb install qosmo "$v"; then \
      git clone https://github.com/bbaranoff/qosmO /opt/GSM/qosmo \
      && cd /opt/GSM/qosmo \
      && osmo-deb checkout "$v" \
      && python3 -m venv /root/.venv-qemu \
      && . /root/.venv-qemu/bin/activate \
      && pip install --no-cache-dir tomli \
      && mkdir -p build && cd build \
      && ../configure --target-list=arm-softmmu --enable-l1-grgsm \
             --prefix=/opt/GSM/qemu-install --disable-werror --disable-docs \
      && make -j$(nproc) \
      && make install \
      && cp /opt/GSM/qemu-install/bin/qemu-system-arm /usr/local/bin/qemu-system-arm \
      && cp /opt/GSM/qemu-install/bin/qosmo /usr/local/bin/qosmo \
      && osmo-deb snapshot qosmo "$v" /opt/GSM/qosmo /opt/GSM/qemu-install \
             /root/.venv-qemu /usr/local/bin/qemu-system-arm /usr/local/bin/qosmo; \
    fi
```


## Etape 5 : l1

STAGE l1 — the two layer-1 builds outside QEMU: c54x_exe and grgsm_exe

_Dans Docker : `FROM qemu`. Sur une machine, on continue dans le meme systeme._

ARG does not cross a FROM: stages that call osmo-deb or use ${ROOT} must redeclare them, otherwise ROOT is empty and OSMO_DEB_REFRESH=1 (build.sh --no-cache) does not reach this far.

```bash
export ROOT=/opt/GSM
```

```bash
export OSMO_DEB_REFRESH=0
```

These build the /opt/GSM/qosmo sources (already present, this stage derives from qemu) and link to libosmocoding/libosmocore for c54x_exe. /usr/local is pulled from osmo-core rather than deriving this stage from it: copying /usr/local (a few hundred MB) is far cheaper than copying QEMU's build tree (~1.5 GB of objects) the other way.

_Copie entre etapes Docker (`--from=osmo-core /usr/local /usr/local`) : sur une seule machine, `/usr/local` est deja en place._

```bash
ldconfig
```

c54x_exe: its Makefile puts -march=native in CFLAGS, which would SIGILL at startup on a CPU other than the build host's. We keep its flags without that one. [2026-12-04] On x86_64: plain x86-64 (runs on every x86-64 CPU) tuned with -mtune=znver2 (instruction scheduling only). Measured in TCH on the bench (Ryzen 5500U, DSP time per frame, budget 4.62 ms): native 4.22, x86-64-v3 4.35, x86-64 4.38 ms - AVX2 brings almost nothing, the gap to native is the tuning. The ROM is also placed at /opt/GSM/calypso_dsp.*.bin, c54x_exe's default --rom-dir. The ROM is not in the c54x_exe repo: rom/fetch-rom.sh downloads the FreeCalypso 3606 dump, converts it to .bin and verifies SHA256SUMS.3606; calypso_dsp.txt (the raw dump) is downloaded separately. dsp-rom-3606-dump.txt comes from ftp.freecalypso.org (~18 KB/s) through .cache/freecalypso (tools/freecalypso-fetch.sh: downloaded once, SHA256 checked, bind-mounted here); fetch-rom.sh reads it through a file:// URL, so the dump is never downloaded twice and never copied into the image. c54x-exe without the ROM (build.sh --fast downloads it from the osmo-operator release into .deb-cache/fast/, never installed by the final glob): the prebuilt tree, then the ROM the usual way, the whole cached as c54x-exe 0.git like a compiled one. The TI mask ROM is never published. [2026-12-04] c54x_exe IS REBUILT RIGHT AFTER qosmo. It compiles qosmo's own sources (QOSMO=, the calypso_*.c of the ARM side): a c54x_exe kept from a cache next to a qosmo just rebuilt is another program than its sources say. Its version carries BOTH commits - 0.git.<c54x_exe>.q<qosmo of this image> - so it is recompiled when either moves, here, in the stage that follows qemu. `make isa_test` goes with it: the ISA conformance binary (./isa_test tools/isa_tests.txt, harvard.sh) is built from the same core, in the same package. The --fast package (c54x-exe-norom_<same version>) is taken only when it is that very pair.

```bash
export C54X_REF=""
```

```bash
q="$(git -c safe.directory='*' -C /opt/GSM/qosmo rev-parse --short=7 HEAD 2>/dev/null || true)"; \
    cm="$(case "$(uname -m)" in x86_64) echo '-mtune=znver2' ;; esac)"; \
    v="$(osmo-deb gitver https://github.com/bbaranoff/c54x_exe "$C54X_REF" ${q:+q$q})"; \
    norom="/var/cache/osmo-debs/fast/c54x-exe-norom_${v}~noble_amd64.deb"; \
    if osmo-deb install c54x-exe "$v"; then :; \
    elif [ -s "$norom" ] && [ "${OSMO_DEB_REFRESH:-0}" != 1 ]; then \
      dpkg-deb -x "$norom" / \
      && cd /opt/GSM/c54x_exe \
      # [2026-12-04] Registers.bin is NOT ROM (a register snapshot, versioned in the public
      # c54x_exe repository), but publish-fast-debs.yml strips every calypso_dsp* from the norom
      # package: fetch-rom.sh then had nothing to copy and the first real --fast build stopped on
      # « /opt/GSM/calypso_dsp.Registers.bin n existe pas ». Taken from the repository, pinned.
      && { [ -s rom/calypso_dsp.Registers.bin ] || { \
             curl -fsSL --retry 3 -o rom/calypso_dsp.Registers.bin \
               https://raw.githubusercontent.com/bbaranoff/c54x_exe/dcaf41a4a3ebcd5b08dfcd3b4e4adaf98865b2c8/rom/calypso_dsp.Registers.bin \
             && echo "bee6b11dfe512d6ab68656aafc2ab49df977bf445ea82d7e18d2a16db336690c  rom/calypso_dsp.Registers.bin" | sha256sum -c --quiet -; }; } \
      && freecalypso-fetch --cache /opt/GSM/.cache/freecalypso dsp-rom-3606-dump.txt \
      && FREECALYPSO_URL=file:///opt/GSM/.cache/freecalypso bash rom/fetch-rom.sh --dest /opt/GSM --dest /opt/GSM/c54x_exe/rom \
      && cp /opt/GSM/.cache/freecalypso/dsp-rom-3606-dump.txt /opt/GSM/calypso_dsp.txt \
      && cp /opt/GSM/calypso_dsp.txt rom/calypso_dsp.txt \
      && osmo-deb snapshot c54x-exe "$v" /opt/GSM/c54x_exe \
             /opt/GSM/calypso_dsp.PROM0.bin /opt/GSM/calypso_dsp.PROM1.bin /opt/GSM/calypso_dsp.PROM2.bin \
             /opt/GSM/calypso_dsp.PROM3.bin /opt/GSM/calypso_dsp.DROM.bin /opt/GSM/calypso_dsp.PDROM.bin \
             /opt/GSM/calypso_dsp.Registers.bin /opt/GSM/calypso_dsp.txt \
      && osmo-deb install c54x-exe "$v"; \
    else \
      git clone https://github.com/bbaranoff/c54x_exe /opt/GSM/c54x_exe \
      && cd /opt/GSM/c54x_exe \
      && osmo-deb checkout "$v" \
      && make QOSMO=/opt/GSM/qosmo \
             CFLAGS="-O3 $cm -g -Wall -Werror=format -Werror=format-extra-args -Wno-unused-function -Wno-unused-variable -Wno-unused-but-set-variable -Wno-sign-compare" \
      && make isa_test QOSMO=/opt/GSM/qosmo \
             CFLAGS="-O3 $cm -g -Wall -Werror=format -Werror=format-extra-args -Wno-unused-function -Wno-unused-variable -Wno-unused-but-set-variable -Wno-sign-compare" \
      && test -x c54x_exe && test -x isa_test \
      && freecalypso-fetch --cache /opt/GSM/.cache/freecalypso dsp-rom-3606-dump.txt \
      && FREECALYPSO_URL=file:///opt/GSM/.cache/freecalypso bash rom/fetch-rom.sh --dest /opt/GSM --dest /opt/GSM/c54x_exe/rom \
      && cp /opt/GSM/.cache/freecalypso/dsp-rom-3606-dump.txt /opt/GSM/calypso_dsp.txt \
      && cp /opt/GSM/calypso_dsp.txt rom/calypso_dsp.txt \
      && osmo-deb snapshot c54x-exe "$v" /opt/GSM/c54x_exe \
             /opt/GSM/calypso_dsp.PROM0.bin /opt/GSM/calypso_dsp.PROM1.bin /opt/GSM/calypso_dsp.PROM2.bin \
             /opt/GSM/calypso_dsp.PROM3.bin /opt/GSM/calypso_dsp.DROM.bin /opt/GSM/calypso_dsp.PDROM.bin \
             /opt/GSM/calypso_dsp.Registers.bin /opt/GSM/calypso_dsp.txt; \
    fi
```

[2026-12-04] qosmocon (qosmo/tools/qosmocon): osmocon + the QEMU Calypso it starts, phase 4 of start.sh (c54x_exe/run.sh --qosmo, qosmo/run.sh). meson only builds it when libosmocore is there, and the qemu stage derives from base, without it: built here, where osmo-core's /usr/local is, at the path the launchers expect. Its own package 0.git.<qosmo commit>, so it follows qosmo.

```bash
q="$(git -c safe.directory='*' -C /opt/GSM/qosmo rev-parse --short=7 HEAD 2>/dev/null || true)"; \
    v="0.git${q:+.$q}"; \
    if ! osmo-deb install qosmocon "$v"; then \
      cd /opt/GSM/qosmo/tools/qosmocon \
      && mkdir -p /opt/GSM/qosmo/build/tools/qosmocon \
      && gcc -O2 -DHOST_BUILD -DPACKAGE_VERSION="\"$v\"" -Wno-unused-result -Wno-discarded-qualifiers \
             -Wno-format-truncation -I. qosmocon.c tpu_debug.c sercomm.c \
             $(pkg-config --cflags --libs libosmocore) -o /opt/GSM/qosmo/build/tools/qosmocon/qosmocon \
      && /opt/GSM/qosmo/build/tools/qosmocon/qosmocon -h >/dev/null 2>&1; \
      test -x /opt/GSM/qosmo/build/tools/qosmocon/qosmocon \
      && osmo-deb snapshot qosmocon "$v" /opt/GSM/qosmo/build/tools/qosmocon/qosmocon; \
    fi; \
    test -x /opt/GSM/qosmo/build/tools/qosmocon/qosmocon
```

```bash
export OSMO_WITH_GRGSM_EXE=1
```

grgsm_exe, as c54x_exe: built against qosmo, so 0.git.<grgsm_exe>.q<qosmo>, rebuilt with it.

```bash
export GRGSM_EXE_REF=""
```

```bash
if [ "$OSMO_WITH_GRGSM_EXE" != 1 ]; then echo "grgsm_exe : composant desactive"; exit 0; fi; \
    q="$(git -c safe.directory='*' -C /opt/GSM/qosmo rev-parse --short=7 HEAD 2>/dev/null || true)"; \
    v="$(osmo-deb gitver https://github.com/bbaranoff/grgsm_exE "$GRGSM_EXE_REF" ${q:+q$q})"; \
    if ! osmo-deb install grgsm-exe "$v"; then \
      git clone https://github.com/bbaranoff/grgsm_exE /opt/GSM/grgsm_exe \
      && cd /opt/GSM/grgsm_exe \
      && osmo-deb checkout "$v" \
      && make QOSMO=/opt/GSM/qosmo \
      && osmo-deb snapshot grgsm-exe "$v" /opt/GSM/grgsm_exe; \
    fi
```


## Etape 6 : grgsm-venv

STAGE grgsm-venv — GNU Radio 3.10 + gr-osmosdr + gr-gsm in /root/.env

gr-gsm links to libosmocore/libosmocoding/libosmogsm (its CMakeLists finds them via pkg-config), so this stage MUST start from osmo-core, not base. It stays parallel to `bb` and `l1`, which also derive from osmo-core.

_Dans Docker : `FROM osmo-core`. Sur une machine, on continue dans le meme systeme._

ARG does not cross a FROM: stages that call osmo-deb or use ${ROOT} must redeclare them, otherwise ROOT is empty and OSMO_DEB_REFRESH=1 (build.sh --no-cache) does not reach this far.

```bash
export ROOT=/opt/GSM
```

```bash
export OSMO_DEB_REFRESH=0
```

#### ── gr-gsm: GNU Radio 3.10 + gr-osmosdr + gr-gsm in the venv /root/.env

(= the real-SI demod engine used by si_bridge.py / grgsm_decode). The GNU Radio deps (apt build-dep) are installed by the single apt block at the top of the file, deb-src included: no apt here.

The build runs scripts/build_gnuradio.sh (vendored from the former gist 3683811057933af0954b661821e950d1): it creates /root/.env and installs the three, with -j bounded by the available RAM and, on aarch64, Ubuntu's python3-pyqt5 instead of a PyQt5 compiled from source (OOM). Then:

gr-gsm patch: the receiver publishes the SCH BSIC/FN (decode_sch) on the `measurements` port AND on stdout ("SCHBSIC <bsic> <fn>"). The DSP shunt reads it (si_bridge.py parses grgsm_decode's stdout -> UDP 4731 -> feed_sb) and encodes the REAL BSIC in dispatch_sb. Applied AFTER build_gnuradio.sh (which clones and builds gr-gsm), then rebuilt/reinstalled in the venv. Maintained in patches/.

matplotlib is used by tools/fft_global.sh and tools/matrix.sh. numpy STAYS at 1.x: build_gnuradio.sh pins "numpy<2" (GNU Radio 3.10 is built against it), but a bare `pip install matplotlib` would pull the latest matplotlib/contourpy, which require numpy>=2. The same-line constraint makes pip pick a numpy-1-compatible matplotlib. The cached package is 1.git (the 0.git one carried a numpy-2 venv).

The cached package (grgsm-venv) is the COMPLETE venv, patch and matplotlib included: that is why the three steps fit in one RUN. The /opt/GSM/{gnuradio,gr-osmosdr,gr-gsm} trees are not in the package - nothing reads them at runtime (the venv carries its .so with an RPATH on /root/.env).

```bash
mkdir -p "$(dirname /tmp/grgsm-receiver-publish-bsic-fn.patch)" && cp -r "$REPO"/patches/grgsm-receiver-publish-bsic-fn.patch /tmp/grgsm-receiver-publish-bsic-fn.patch
```

```bash
mkdir -p "$(dirname /tmp/build_gnuradio.sh)" && cp -r "$REPO"/scripts/build_gnuradio.sh /tmp/build_gnuradio.sh
```

--fast: the three packages gnuradio / gr-osmosdr / gr-gsm of the release (our builds, packaging/split-grgsm-venv.sh) are in the cache; the final stage installs them with the other osmo-build-*.deb. Nothing to build here.

```bash
if ls /var/cache/osmo-debs/osmo-build-gnuradio_*.deb /var/cache/osmo-debs/osmo-build-gr-osmosdr_*.deb \
          /var/cache/osmo-debs/osmo-build-gr-gsm_*.deb >/dev/null 2>&1; then \
      echo "gnuradio, gr-osmosdr, gr-gsm : paquets du cache, rien a compiler"; \
    elif ! osmo-deb install grgsm-venv 1.git; then \
      bash /tmp/build_gnuradio.sh \
      && git -C /opt/GSM/gr-gsm apply /tmp/grgsm-receiver-publish-bsic-fn.patch \
      && cd /opt/GSM/gr-gsm/build \
      && make -j"$(nproc)" \
      && make install \
      && . ~/.env/bin/activate && pip install matplotlib "numpy<2" \
      && osmo-deb snapshot grgsm-venv 1.git /root/.env /etc/ld.so.conf.d/gnuradio.conf; \
    fi && ldconfig
```


## Etape 7 : node

STAGE node - Node 22 and the osmo-egprs-web dashboard

_Dans Docker : `FROM base`. Sur une machine, on continue dans le meme systeme._

ARG does not cross a FROM: stages that call osmo-deb or use ${ROOT} must redeclare them, otherwise ROOT is empty and OSMO_DEB_REFRESH=1 (build.sh --no-cache) does not reach this far.

```bash
export ROOT=/opt/GSM
```

```bash
export OSMO_DEB_REFRESH=0
```

Node.js + osmo-egprs-web dashboard

No other build step depends on Node. The order inside this chain is constrained (see the ORDER notes below). Cloned under /opt/GSM because the ISO copies /opt/GSM as a whole (docker cp "$CID:/opt/GSM").

```bash
if [ ! -d "/opt/GSM/osmo-egprs-web/" ]; then \
      mkdir -p /opt/GSM && \
      git clone -b main https://github.com/bbaranoff/osmo-egprs-web /opt/GSM/osmo-egprs-web; \
    fi
```

#### ── Node.js runtime + osmo-egprs-web web service

/opt/GSM/osmo-egprs-web/server.js runs in native mode (local telnet VTY, no docker) and serves :8080. Startup is handled by start-native.sh (`systemctl restart osmo-egprs-web`); this only installs the runtime, the dependencies and the unit (enabled at boot).

Node 22 (LTS "Jod"): same major version as the ISO (nodesource setup_22.x in build-iso.sh). Keep both aligned: the dashboard is the same server.js.

```bash
export NODE_VERSION=v22.23.2
```

The tarball follows the image architecture (x64 on amd64, arm64 for a --platform linux/arm64 build for the Raspberry Pi).

```bash
case "$(uname -m)" in x86_64) _na=x64 ;; aarch64) _na=arm64 ;; *) echo "arch node inconnue: $(uname -m)" >&2; exit 1 ;; esac && \
    curl -fsSL "https://nodejs.org/dist/${NODE_VERSION}/node-${NODE_VERSION}-linux-${_na}.tar.xz" \
        -o /tmp/node.tar.xz && \
    mkdir -p /opt/node && \
    tar -xJf /tmp/node.tar.xz -C /opt/node --strip-components=1 && \
    rm -f /tmp/node.tar.xz && \
    ln -sf /opt/node/bin/node /usr/local/bin/node && \
    ln -sf /opt/node/bin/npm  /usr/local/bin/npm && \
    ln -sf /opt/node/bin/npx  /usr/local/bin/npx && \
    node --version
```

systemd unit (single source: services/ in this repo). Start is still done by start-native.sh (`systemctl restart osmo-egprs-web`).

```bash
mkdir -p "$(dirname /etc/systemd/system/osmo-egprs-web.service)" && cp -r "$REPO"/services/osmo-egprs-web.service /etc/systemd/system/osmo-egprs-web.service
```

```bash
ln -sf /etc/systemd/system/osmo-egprs-web.service \
        /etc/systemd/system/multi-user.target.wants/osmo-egprs-web.service
```

#### ── Web dashboard: install-web-service.sh

ORDER: this block must stay AFTER the /opt/GSM/osmo-egprs-web clone (top of this section); the COPY below writes into that repository.

Single source for the unit: install-web-service.sh installs the unit from /opt/GSM/osmo-egprs-web/osmo-egprs-web.service, so that copy is overwritten with services/osmo-egprs-web.service (which carries `CAP_IFACE=any`, needed for the dashboard capture).

```bash
mkdir -p "$(dirname /opt/GSM/osmo-egprs-web/osmo-egprs-web.service)" && cp -r "$REPO"/services/osmo-egprs-web.service /opt/GSM/osmo-egprs-web/osmo-egprs-web.service
```

Fail fast at build time if upstream removes the script.

```bash
test -s /opt/GSM/osmo-egprs-web/install-web-service.sh
```

JS dependencies (ws): a single `npm install`, after the clone. Non-fatal (`|| true`): node_modules is versioned in the repo, so an offline build works.

```bash
cd /opt/GSM/osmo-egprs-web && npm install --omit=dev --no-audit --no-fund || true
```

#### ── The installation runs here, at build time

The script resolves the node path (/usr/local/bin in the container) and writes the unit with the correct ExecStart, so the image ships a working unit.

`|| true`: there is no systemd during a build, so the script's `systemctl` calls fail; the unit, certificate and runtime are written before them.

Nothing is replayed at boot: the script downloads node when it is missing, and the bench must work offline. Boot only starts osmo-egprs-web.service.

```bash
bash /opt/GSM/osmo-egprs-web/install-web-service.sh || true
```


## Etape 8 : lte

STAGE lte - the bench's 4G: srsRAN_4G (ZeroMQ) and Open5GS in /opt/LTE

_Dans Docker : `FROM base`. Sur une machine, on continue dans le meme systeme._

ARG does not cross a FROM: stages that call osmo-deb or use ${ROOT} must redeclare them, otherwise ROOT is empty and OSMO_DEB_REFRESH=1 (build.sh --no-cache) does not reach this far.

```bash
export ROOT=/opt/GSM
```

```bash
export OSMO_DEB_REFRESH=0
```

osmo-lte-install --configs reads $OSMO_REPO, so this stage needs its own clone of the repo. The assembly stage makes its own clone, which is the one Dockerfile.run `git pull`s.

```bash
git clone https://github.com/bbaranoff/osmo-operator /opt/GSM/osmo-operator
```

#### ── The bench's 4G: srsRAN_4G (ZeroMQ) and Open5GS, in /opt/LTE

Two paths to the same packages (see packaging/snapshot-lte-debs.sh): the .deb cache provides osmo-build-libzmq / osmo-build-srsran / osmo-build-open5gs to `osmo-deb install` below, and nothing is compiled. With an empty cache, they are built from source by the same script as the native install (tools/osmo-lte-install.sh --build, OSMO_DEB=1 -> osmo-deb pack). libzmq comes from Ubuntu (libzmq3-dev, installed by `--deps`). Open5GS prefix: /opt/LTE/open5gs/install (bin, etc/open5gs, var/log).

Configs and launchers too (`--configs --launchers`, at the end of the RUN): the container runs as root and /root/.config/srsran is what srsenb/srsue read. The Open5GS .deb carries no yaml; the repo configs (from the /opt/GSM/osmo-operator clone above) are the only source. Subscribers (configs/open5gs/dump, subscribers.json) are not installed at build time: `osmo-epc start` restores them into MongoDB.

The 4G packages (runtime AND build) are in the top apt step of this file: the .debs carry only the binaries, not their dependencies (libmbedtls, libzmq5, libconfig++, boost_program_options, mongodb-org), so they stay installed.

```bash
mkdir -p "$(dirname /usr/local/sbin/osmo-lte-install)" && cp -r "$REPO"/tools/osmo-lte-install.sh /usr/local/sbin/osmo-lte-install
```

```bash
export OSMO_WITH_LTE=1
```

```bash
export OSMO_WITH_PMBOOTSTRAP=1
```

```bash
mkdir -p /opt/LTE && \
    if [ "$OSMO_WITH_LTE" != 1 ]; then echo "LTE : composant desactive"; exit 0; fi && \
    chmod 755 /usr/local/sbin/osmo-lte-install && \
    { osmo-deb install libzmq 4.3.5+git || true; } && \
    { osmo-deb install srsgui 0.1+git || true; } && \
    SRS_DEB_VER="$(osmo-lte-install --srs-deb-version)" && \
    if ! osmo-deb install srsran "$SRS_DEB_VER"; then \
        OSMO_DEB=1 OSMO_REPO=/opt/GSM/osmo-operator osmo-lte-install --build || { echo "ECHEC build srsRAN"; exit 1; }; \
    fi && \
    if ! osmo-deb install open5gs 2.8.0+git; then \
        OSMO_DEB=1 OSMO_REPO=/opt/GSM/osmo-operator osmo-lte-install --build || { echo "ECHEC build Open5GS"; exit 1; }; \
    fi && \
    OSMO_REPO=/opt/GSM/osmo-operator osmo-lte-install --configs --launchers && \
    ldconfig && test -x /usr/local/bin/srsenb && test -x /opt/LTE/open5gs/install/bin/open5gs-mmed \
    && test -s /opt/LTE/open5gs/install/etc/open5gs/mme.yaml && grep -q '^  sgsap:' /opt/LTE/open5gs/install/etc/open5gs/mme.yaml \
    && test -s /opt/LTE/open5gs/install/etc/freeDiameter/mme.conf && test -s /opt/LTE/open5gs/install/etc/open5gs/tls/mme.crt \
    && test -s /root/.config/srsran/enb.conf && test -x /usr/local/bin/osmo-lte && test -x /usr/local/bin/osmo-epc
```

#### ── Smartphone UI: patched pmbootstrap, in /opt/user_interface/pmos

The bench phone is a postmarketOS VM launched by pmbootstrap, patched for the PCI serial modem, bench audio, screen size and port 5038 (not adb): patches/pmbootstrap-osmo-bench-qemu.patch. Clone + patch are packaged as osmo-build-pmbootstrap: the ISO (50-injection-image.sh) installs it as-is and tools/osmo-pmos-install.sh finds it in place. The PPP kernel is not built here (pmbootstrap needs non-root and loop mounts): it comes from osmo-build-pmos-kernel (packaging/build-pmos-kernel-deb.sh, or GitHub bbaranoff/pmos_ppp_kernel), installed by 88-lte-pmos.sh.

```bash
mkdir -p "$(dirname /tmp/pmbootstrap-osmo-bench-qemu.patch)" && cp -r "$REPO"/patches/pmbootstrap-osmo-bench-qemu.patch /tmp/pmbootstrap-osmo-bench-qemu.patch
```

```bash
if [ "$OSMO_WITH_PMBOOTSTRAP" != 1 ]; then echo "pmbootstrap : composant desactive"; exit 0; fi; \
    if ! osmo-deb install pmbootstrap 0.git; then \
        mkdir -p /opt/user_interface/pmos && \
        git clone --branch 3.12.1 https://gitlab.postmarketos.org/postmarketOS/pmbootstrap.git /opt/user_interface/pmos/pmbootstrap && \
        cd /opt/user_interface/pmos/pmbootstrap && \
        git apply /tmp/pmbootstrap-osmo-bench-qemu.patch && \
        grep -q osmo_bench_args pmb/commands/qemu.py && \
        osmo-deb snapshot pmbootstrap 0.git /opt/user_interface/pmos/pmbootstrap; \
    fi && test -f /opt/user_interface/pmos/pmbootstrap/pmbootstrap.py
```


## Etape 9 : grgsm-1

============================================================================ STAGE osmocom-nitb - assembly. This is the published image. ============================================================================ Nothing is compiled here: the .debs produced by the stages are installed, then what no package carries is added (Node, the dashboard, the 4G, the repo, the build-context configs). build.sh (compose_build) and compose.yaml pass --target osmocom-nitb.

#### ── Group selection: <group>-1 = the real stage, <group>-0 = an empty stand-in

carrying the paths the assembly COPYs (so the COPY lines stay unconditional).

_Dans Docker : `FROM grgsm-venv`. Sur une machine, on continue dans le meme systeme._


## Etape 10 : grgsm-0

_Dans Docker : `FROM base`. Sur une machine, on continue dans le meme systeme._


## Etape 11 : lte-1

_Dans Docker : `FROM lte`. Sur une machine, on continue dans le meme systeme._


## Etape 12 : lte-0

_Dans Docker : `FROM base`. Sur une machine, on continue dans le meme systeme._

```bash
mkdir -p /opt/LTE
```


## Etape 13 : web-1

_Dans Docker : `FROM node`. Sur une machine, on continue dans le meme systeme._


## Etape 14 : web-0

_Dans Docker : `FROM base`. Sur une machine, on continue dans le meme systeme._

```bash
mkdir -p /opt/node /opt/GSM/osmo-egprs-web && : >/etc/systemd/system/osmo-egprs-web.service
```


## Etape 15 : grgsm-sel

_Dans Docker : `FROM grgsm-${OSMO_WITH_GNURADIO}`. Sur une machine, on continue dans le meme systeme._


## Etape 16 : lte-sel

_Dans Docker : `FROM lte-${OSMO_STAGE_LTE}`. Sur une machine, on continue dans le meme systeme._


## Etape 17 : web-sel

_Dans Docker : `FROM web-${OSMO_WITH_NODE}`. Sur une machine, on continue dans le meme systeme._


## Etape 18 : osmocom-nitb

_Dans Docker : `FROM base`. Sur une machine, on continue dans le meme systeme._

```bash
export OSMO_WITH_GRGSM_EXE=1
```

```bash
export OSMO_WITH_GNURADIO=1
```

```bash
export OSMO_WITH_LTE=1
```

```bash
export OSMO_WITH_PMBOOTSTRAP=1
```

```bash
export OSMO_WITH_EGPRS_WEB=1
```

```bash
export OSMO_WITH_NODE=1
```

```bash
export OSMO_WITH_TNCATTACH=1
```

```bash
export OSMO_WITH_RNS=1
```

```bash
export OSMO_WITH_GAPK=1
```

```bash
export OSMO_WITH_SMSC=1
```

```bash
export OSMO_WITH_SMS_CODING_UTILS=1
```

```bash
export OSMO_WITH_TRANSCEIVER=1
```

```bash
export OSMO_WITH_BURST_IND=1
```

```bash
export OSMO_WITH_LIBOSMO_DSP=1
```

```bash
export ROOT=/opt/GSM
```

#### ── 1. Packages from all stages

bb derives from osmo-core and l1 from qemu: their caches already include their parent's.

_Copie entre etapes Docker (`--from=bb         /var/cache/osmo-debs/ /var/cache/osmo-debs/`) : sur une seule machine, `/var/cache/osmo-debs/` est deja en place._

_Copie entre etapes Docker (`--from=l1         /var/cache/osmo-debs/ /var/cache/osmo-debs/`) : sur une seule machine, `/var/cache/osmo-debs/` est deja en place._

_Copie entre etapes Docker (`--from=grgsm-sel  /var/cache/osmo-debs/ /var/cache/osmo-debs/`) : sur une seule machine, `/var/cache/osmo-debs/` est deja en place._

_Copie entre etapes Docker (`--from=lte-sel    /var/cache/osmo-debs/ /var/cache/osmo-debs/`) : sur une seule machine, `/var/cache/osmo-debs/` est deja en place._

(No COPY from `node`: that stage never calls osmo-deb.) Install order matters for the four patched packages. osmo-trx, osmo-bts, osmo-hlr and osmo-msc exist in two versions with the same package name (e.g. osmo-trx 1.7.2 and 1.7.2+ipc). The glob installs in ASCII order, where "+" sorts before "~", so the unpatched one would win; the patched four are therefore reinstalled explicitly, last. --fast: no patched package (OBS stack, stage base).

```bash
export OSMO_FAST=0
```

A group left out: its packages (possibly in the host cache) are not installed. [2026-12-04] ONE VERSION PER PACKAGE BEFORE THE dpkg -i BY GLOB. The four COPY above merge the caches of the stages; a stage that never touched a package still carries the version the build context held (a qosmo of another commit, the former 0.git). osmo-deb wrote the version each stage installed or built in .voulu/<name>: every other version of that name goes.

```bash
set -eux; \
    cd /var/cache/osmo-debs; \
    for w in .voulu/*; do \
        if [ -f "$w" ]; then \
            n="$(basename "$w")"; k="$(cat "$w")"; \
            for f in osmo-build-"$n"_*.deb; do \
                if [ -e "$f" ] && [ "$f" != "$k" ]; then echo "paquet perime retire : $f (voulu : $k)"; rm -f "$f"; fi; \
            done; \
        fi; \
    done; \
    rm -rf .voulu; \
    [ "$OSMO_WITH_GRGSM_EXE" = 1 ]   || rm -f osmo-build-grgsm-exe_*.deb; \
    [ "$OSMO_WITH_GNURADIO" = 1 ]    || rm -f osmo-build-grgsm-venv_*.deb osmo-build-gnuradio_*.deb \
                                              osmo-build-gr-osmosdr_*.deb osmo-build-gr-gsm_*.deb; \
    [ "$OSMO_WITH_LTE" = 1 ]         || rm -f osmo-build-srsran_*.deb osmo-build-open5gs_*.deb osmo-build-libzmq_*.deb \
                                              osmo-build-srsgui_*.deb; \
    [ "$OSMO_WITH_PMBOOTSTRAP" = 1 ] || rm -f osmo-build-pmbootstrap_*.deb osmo-build-pmos-kernel_*.deb; \
    [ "$OSMO_WITH_GAPK" = 1 ]        || rm -f osmo-build-osmo-gapk_*.deb; \
    [ "$OSMO_WITH_SMSC" = 1 ]        || rm -f osmo-build-gsup-smsc-proto_*.deb; \
    [ "$OSMO_WITH_SMS_CODING_UTILS" = 1 ] || rm -f osmo-build-sms-coding-utils_*.deb; \
    [ "$OSMO_WITH_TRANSCEIVER" = 1 ] || rm -f osmo-build-osmocom-bb-transceiver_*.deb; \
    [ "$OSMO_WITH_BURST_IND" = 1 ]   || rm -f osmo-build-osmocom-bb-burst-ind_*.deb; \
    [ "$OSMO_WITH_LIBOSMO_DSP" = 1 ] || rm -f osmo-build-libosmo-dsp_*.deb; \
    cd /; \
    # Only this image's architecture: a cache restored from another arch's run
    # (amd64 <-> arm64) would otherwise make dpkg fail with "package
    # architecture (arm64) does not match system (amd64)".
    arch="$(dpkg --print-architecture)"; \
    dpkg -i --force-overwrite /var/cache/osmo-debs/osmo-build-*_"$arch".deb; \
    if [ "$OSMO_FAST" != 1 ]; then \
    dpkg -i --force-overwrite \
        /var/cache/osmo-debs/osmo-build-osmo-trx_1.7.2+ipc~*_"$arch".deb \
        /var/cache/osmo-debs/osmo-build-osmo-bts_1.10.0~*_"$arch".deb \
        /var/cache/osmo-debs/osmo-build-osmo-hlr_1.9.2~*_"$arch".deb \
        /var/cache/osmo-debs/osmo-build-osmo-msc_1.15.0~*_"$arch".deb; \
    fi; \
    rm -rf /var/cache/osmo-debs/fast; \
    ldconfig; \
    # --fast: our packages were built against the source-built Osmocom
    # libraries, the image has the OBS ones. A library whose soname moved
    # shows here (reported, not fatal).
    if [ "$OSMO_FAST" = 1 ]; then \
      for b in /usr/local/bin/* /opt/GSM/c54x_exe/c54x_exe /opt/LTE/open5gs/install/bin/*; do \
        if [ -f "$b" ] && ldd "$b" 2>/dev/null | grep -q 'not found'; then \
          echo "ATTENTION --fast : $b : $(ldd "$b" | grep 'not found' | tr -s ' \t\n' ' ')"; \
        fi; \
      done; \
    fi
```

The components this image was built with, in the .config format (/etc/osmocom/build.config, the /proc/config.gz of the bench): start.sh --configure only offers what is there. An ISO overwrites it with the full .config of make menuconfig (iso_modules/51-depot.sh).

```bash
mkdir -p /etc/osmocom && { \
      echo "# osmocom-nitb - composants du build (Dockerfile, OSMO_WITH_*)"; \
      for kv in GAPK=$OSMO_WITH_GAPK SMSC=$OSMO_WITH_SMSC SMS_CODING_UTILS=$OSMO_WITH_SMS_CODING_UTILS \
                TRANSCEIVER=$OSMO_WITH_TRANSCEIVER BURST_IND=$OSMO_WITH_BURST_IND LIBOSMO_DSP=$OSMO_WITH_LIBOSMO_DSP \
                GRGSM_EXE=$OSMO_WITH_GRGSM_EXE GNURADIO=$OSMO_WITH_GNURADIO LTE=$OSMO_WITH_LTE \
                PMBOOTSTRAP=$OSMO_WITH_PMBOOTSTRAP EGPRS_WEB=$OSMO_WITH_EGPRS_WEB NODE=$OSMO_WITH_NODE \
                TNCATTACH=$OSMO_WITH_TNCATTACH RNS=$OSMO_WITH_RNS; do \
        if [ "${kv#*=}" = 1 ]; then echo "CONFIG_FEAT_${kv%%=*}=y"; else echo "# CONFIG_FEAT_${kv%%=*} is not set"; fi; \
      done; } > /etc/osmocom/build.config
```

#### ── LoRa / Reticulum: the radio link of --lora

tncattach (markqvist, tag 0.1.9) attaches the RNode (Heltec V3, KISS over USB) as tnc0 (network/setup-lora-link.sh). rns brings rnodeconf / rnsd into the venv /root/.env that the grgsm-venv .deb just installed (pyserial + cryptography wheels exist for amd64 and arm64). wireguard-tools (wg0) comes from the apt block at the top. Same pins in install_modules/50-build.sh.

```bash
export TNCATTACH_REF=bb9ff10158c04a37cb3221152885a083e3059909
```

```bash
export RNS_VERSION=1.5.7
```

```bash
if [ "$OSMO_WITH_TNCATTACH" != 1 ]; then echo "tncattach : composant desactive"; exit 0; fi; \
    git clone https://github.com/markqvist/tncattach /opt/GSM/tncattach \
    && git -C /opt/GSM/tncattach checkout -q ${TNCATTACH_REF} \
    && make -C /opt/GSM/tncattach \
    && install -m755 /opt/GSM/tncattach/tncattach /usr/local/bin/tncattach \
    && tncattach -V && wg --version
```

```bash
if [ "$OSMO_WITH_RNS" != 1 ]; then echo "Reticulum (rns) : composant desactive"; exit 0; fi; \
    { [ -x /root/.env/bin/pip ] || python3 -m venv /root/.env; } \
    && /root/.env/bin/pip install --no-cache-dir "rns==${RNS_VERSION}" \
    && for b in rnodeconf rnsd rnstatus rnpath rnprobe; do ln -sf /root/.env/bin/$b /usr/local/bin/$b; done \
    && rnodeconf --version
```

#### ── 2. What no .deb carries

Node (tarball in /opt/node) and the dashboard (git clone with node_modules); install-web-service.sh already ran in the node stage.

_Copie entre etapes Docker (`--from=web-sel /opt/node                                   /opt/node`) : sur une seule machine, `/opt/node` est deja en place._

_Copie entre etapes Docker (`--from=web-sel /opt/GSM/osmo-egprs-web                     /opt/GSM/osmo-egprs-web`) : sur une seule machine, `/opt/GSM/osmo-egprs-web` est deja en place._

_Copie entre etapes Docker (`--from=web-sel /etc/systemd/system/osmo-egprs-web.service  /etc/systemd/system/osmo-egprs-web.service`) : sur une seule machine, `/etc/systemd/system/osmo-egprs-web.service` est deja en place._

```bash
if [ "$OSMO_WITH_NODE" != 1 ] || [ "$OSMO_WITH_EGPRS_WEB" != 1 ]; then \
      rm -rf /opt/node /opt/GSM/osmo-egprs-web /etc/systemd/system/osmo-egprs-web.service; \
      echo "egprs_web / node : composant desactive"; exit 0; fi; \
    ln -sf /opt/node/bin/node /usr/local/bin/node \
    && ln -sf /opt/node/bin/npm  /usr/local/bin/npm \
    && ln -sf /opt/node/bin/npx  /usr/local/bin/npx \
    && ln -sf /etc/systemd/system/osmo-egprs-web.service \
        /etc/systemd/system/multi-user.target.wants/osmo-egprs-web.service \
    && node --version
```

Explicit destination path: /opt/GSM/osmo-operator is the nominal location, used by Dockerfile.run (`git pull`), build-iso.sh and update.sh. Default branch (main), no explicit checkout: HEAD stays attached, as the `git pull` in Dockerfile.run requires.

```bash
git clone https://github.com/bbaranoff/osmo-operator /opt/GSM/osmo-operator
```

```bash
mkdir -p "$(dirname /usr/local/sbin/osmo-lte-install)" && cp -r "$REPO"/tools/osmo-lte-install.sh /usr/local/sbin/osmo-lte-install
```

```bash
chmod 755 /usr/local/sbin/osmo-lte-install
```

#### ── 4G

All of /opt/LTE, not only what the .debs carry: the Open5GS install prefix lives under the source tree, and /opt/LTE is outside /opt/GSM so osmo-deb pack embeds no sources (SRC_ROOT). This keeps the source trees in the image.

_Copie entre etapes Docker (`--from=lte-sel /opt/LTE /opt/LTE`) : sur une seule machine, `/opt/LTE` est deja en place._

The runtime packages (libzmq5, libmbedtls, libconfig++, mongodb-org...) are installed by the top apt step of this file: osmo-deb .debs declare no dependencies, so nothing is installed here.

`--configs --launchers`, same order as in the lte stage: the Open5GS yaml, enb.conf and the two launchers are written outside any DESTDIR, so no .deb carries them. They read /opt/GSM/osmo-operator, cloned above.

```bash
if [ "$OSMO_WITH_LTE" != 1 ]; then echo "LTE : groupe desactive"; exit 0; fi; \
    OSMO_REPO=/opt/GSM/osmo-operator osmo-lte-install --configs --launchers && \
    ldconfig && test -x /usr/local/bin/srsenb \
    && test -x /opt/LTE/open5gs/install/bin/open5gs-mmed \
    && test -s /opt/LTE/open5gs/install/etc/open5gs/mme.yaml && grep -q '^  sgsap:' /opt/LTE/open5gs/install/etc/open5gs/mme.yaml \
    && test -s /opt/LTE/open5gs/install/etc/freeDiameter/mme.conf \
    && test -s /opt/LTE/open5gs/install/etc/open5gs/tls/mme.crt \
    && test -s /root/.config/srsran/enb.conf && test -x /usr/local/bin/osmo-lte && test -x /usr/local/bin/osmo-epc
```

gcc alternatives: declared in the bb stage, which only passes on its .debs; redeclared here, with gcc-11 as default.

```bash
update-alternatives --install /usr/bin/gcc gcc /usr/bin/gcc-9 90 \
       --slave /usr/bin/g++ g++ /usr/bin/g++-9 \
    && update-alternatives --install /usr/bin/gcc gcc /usr/bin/gcc-11 110 \
       --slave /usr/bin/g++ g++ /usr/bin/g++-11 \
    && update-alternatives --set gcc /usr/bin/gcc-11
```

#### ── 3. Project files

```bash
cd /etc/osmocom
```

```bash
mkdir -p /etc/osmocom/ && cp -r "$REPO"/scripts/. /etc/osmocom/
```

```bash
mkdir -p /etc/osmocom/ && cp -r "$REPO"/configs/*cfg /etc/osmocom/
```

```bash
mv /etc/osmocom/run.sh /root/run.sh
```

gapk-start.sh (copied by `COPY scripts/.` above): symlink + state directory.

```bash
chmod +x /etc/osmocom/gapk-start.sh && \
    ln -sf /etc/osmocom/gapk-start.sh /usr/local/bin/gapk-start.sh && \
    mkdir -p /var/lib/gapk
```

```bash
cp -f /usr/local/bin/osmo* /usr/bin/ || true && \
    cp -f /usr/local/bin/proto-smsc-* /usr/bin/ || true && \
    cp -f /usr/local/bin/sms-* /usr/bin/ || true && \
    cp -f /usr/local/bin/gen-sms-* /usr/bin/ || true && \
    # Install any .service files from configs/
    cp /etc/osmocom/configs/*.service /lib/systemd/system/ 2>/dev/null || true
```

#### ── proto-SMSC binaries check

Built by gsup-smsc-proto, copied into /usr/bin just above. Warning only.

```bash
which proto-smsc-daemon && which proto-smsc-sendmt && \
    echo "proto-smsc binaries OK" || \
    echo "WARNING: proto-smsc binaries not found in PATH"
```

Permissions and systemd fixes (status 214/217: CPUScheduling and the osmocom user are not available in the container).

```bash
sed -i 's/^CPUScheduling/#CPUScheduling/g' /lib/systemd/system/osmo-*.service && \
    sed -i 's/User=osmocom/User=root/g' /lib/systemd/system/osmo-ggsn.service && \
    sed -i 's/User=osmocom/User=root/g' /lib/systemd/system/osmo-sgsn.service && \
    chmod +x /etc/osmocom/*.sh
```

Enable services; units from services/ go to /etc/systemd/system/.

```bash
mkdir -p "$(dirname /etc/systemd/system/osmo-bts-trx.service)" && cp -r "$REPO"/services/osmo-bts-trx.service /etc/systemd/system/osmo-bts-trx.service
```

```bash
systemctl enable osmo-bts-trx.service && \
    passwd -d root && \
    systemctl mask getty@tty1.service serial-getty@tty1.service
```

Host-side osmocom-bb binaries, installed in a single layer with explicit modes.

```bash
mkdir -p /root/.osmocom/bb/ \
    && install -m755 ${ROOT}/osmocom-bb/src/host/trxcon/src/trxcon           /usr/local/bin/trxcon \
    && install -m755 ${ROOT}/osmocom-bb/src/host/layer23/src/mobile/mobile   /usr/local/bin/mobile \
    && install -m755 ${ROOT}/osmocom-bb/src/host/virt_phy/src/virtphy        /usr/local/bin/virtphy
```

ccch_scan is installed from the fixeria/burst_ind branch, not from here. Interactive shell conveniences (read when a session starts).

```bash
echo "alias faketrx='python3 ${ROOT}/osmocom-bb/src/target/trx_toolkit/fake_trx.py'" >> ~/.bashrc
```

#### ── Interactive prompt (user red / hostname blue / cwd green / ☎️#)

\h = container name, set by `docker run --hostname "$container_name"` (start-docker.sh).

```bash
printf '%s\n' '' \
    '### calypso-prompt ###' \
    "export PS1='\[\033[1;31m\]\u\[\033[0m\]@\[\033[1;34m\]\h\[\033[0m\]:\[\033[1;32m\]\w\[\033[0m\]☎️# '" \
    '### end calypso-prompt ###' >> /root/.bashrc
```

```bash
mkdir -p "$(dirname /root/.osmocom/bb/mobile.cfg)" && cp -r "$REPO"/configs/mobile.cfg /root/.osmocom/bb/mobile.cfg
```

```bash
chmod +x /root/run.sh
```

proto-SMSC directories + Asterisk tree.

```bash
mkdir -p /var/log/osmocom /var/run/smsc \
        /etc/asterisk /var/lib/asterisk /var/log/asterisk /var/run/asterisk \
        /root/.osmocom/bb && \
    chmod 755 /etc/asterisk /var/lib/asterisk /var/log/asterisk \
        /var/run/asterisk /var/log/osmocom
```

#### ── PulseAudio system mode: config baked at build time

Every daemon must be reachable from startup: anonymous socket, null sinks gsm_audio / gsm_mic / osmo_tts_off, root in pulse-access. gsm_mic must exist with the daemon: configs/asound.conf points the gsm_in capture at gsm_mic.monitor, and gapk_io drops both playback and capture if capture fails.

```bash
set -eux; \
    usermod -aG pulse-access root 2>/dev/null || true; \
    test -f /etc/pulse/system.pa; \
    sed -i 's|^#\?load-module module-native-protocol-unix.*|load-module module-native-protocol-unix auth-anonymous=1 socket=/var/run/pulse/native|' /etc/pulse/system.pa; \
    grep -q 'auth-anonymous=1' /etc/pulse/system.pa \
      || echo 'load-module module-native-protocol-unix auth-anonymous=1 socket=/var/run/pulse/native' >> /etc/pulse/system.pa; \
    grep -q 'sink_name=gsm_audio' /etc/pulse/system.pa \
      || echo 'load-module module-null-sink sink_name=gsm_audio format=s16le rate=8000 channels=1 sink_properties=device.description=GSM_Audio' >> /etc/pulse/system.pa; \
    grep -q 'sink_name=gsm_mic' /etc/pulse/system.pa \
      || echo 'load-module module-null-sink sink_name=gsm_mic format=s16le rate=8000 channels=1 sink_properties=device.description=GSM_Mic' >> /etc/pulse/system.pa; \
    grep -q 'sink_name=osmo_tts_off' /etc/pulse/system.pa \
      || echo 'load-module module-null-sink sink_name=osmo_tts_off format=s16le rate=8000 channels=1 sink_properties=device.description=TTS_off' >> /etc/pulse/system.pa; \
    sed -i 's|^load-module module-suspend-on-idle|#load-module module-suspend-on-idle|' /etc/pulse/system.pa; \
    mkdir -p /var/run/pulse && chown -R pulse:pulse /var/run/pulse
```

root's shell profile activates the gr-gsm venv.

```bash
echo 'source ~/.env/bin/activate' >> ~/.bashrc
```

Camping bridge scripts (si_bridge.py, si_bridge_loop.sh, record_drain.py, grgsm_fft_live.py): in /opt/GSM/grgsm_exe/scripts, with the grgsm_exe clone.

#### Image metadata

SIGRTMIN+3 is systemd's clean shutdown signal.

_Metadonnee Docker, sans equivalent sur une machine : `STOPSIGNAL SIGRTMIN+3`._

_Metadonnee Docker, sans equivalent sur une machine : `ENTRYPOINT ["/etc/osmocom/entrypoint.sh"]`._

_Metadonnee Docker, sans equivalent sur une machine : `CMD ["/bin/bash"]`._


## Etape 19 : debs

#### ── Stage `debs`: the .deb cache only

`osmocom-nitb` is NOT the last stage of this file: everything that builds the image must pass `--target osmocom-nitb` (build.sh compose_build, compose.yaml build.target, iso_modules/21-docker-build.sh, .github/workflows/docker.yml). Without it, docker builds `debs`: an image containing only ~2 GB of packages.

Used by CI, where the image is pushed straight to GHCR without being loaded locally: a second pass `--target debs --output type=local` reuses the whole build cache and writes only /var/cache/osmo-debs to the runner disk, for actions/cache. On the host, build.sh uses debs_from_image instead.

_Etape Docker sans contenu propre (image `scratch`) : rien a faire sur une machine._

_Copie entre etapes Docker (`--from=osmocom-nitb /var/cache/osmo-debs/ /`) : sur une seule machine, `/var/cache/osmo-debs/` est deja en place._
