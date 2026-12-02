# osmo-operator : tout ce que l'ISO offre, et ce qu'elle change par rapport à Ubuntu

Relevé du 2026-12-02 (`main`, `13c7d88`), fait en lisant les sources
(`osmo-operator`, `/opt/GSM/qosmo`, `/opt/GSM/c54x_exe`,
`/opt/GSM/osmo-egprs-web`, `/opt/GSM/network_monitoring`), sans rien lancer.

Ce document va avec [AUDIT-natif-services-auth.md](AUDIT-natif-services-auth.md),
qui couvre la chaîne de démarrage natif, la liste des services et les
mécanismes d'authentification.

Abréviations : `OO` = `/opt/GSM/osmo-operator`, `Q` = `/opt/GSM/qosmo`,
`C` = `/opt/GSM/c54x_exe`, `im/` = `iso_modules/`,
`cd/` = `iso_modules/80-chroot.d/`.

---

## Partie A : les images

### A.1 Variantes

| Image | Contenu | Option |
|---|---|---|
| `osmo-operator.iso` (ou `-N`) | Nœud complet. Une seule image pour les 9 nœuds : le numéro se choisit au démarrage. | `build-iso.sh --role=operator [--node=N]` |
| `osmo-operator-lite.iso` | Le même nœud, construit depuis `Dockerfile.lite`, sans les ateliers de compilation de `/opt/GSM`. Ce qui tourne est identique. | `--lite` |
| `osmo-operator-desktop.iso` | Nœud + GNOME, Wireshark, Linphone, Calamares, Firefox, mode utilisateur, pmOS embarqué (environ +2,5 Go). | `--desktop` |
| `interstp.iso` | Hub SS7 seul (PC 0.0.0, M3UA 2908), sans radio, audio, PBX, web ni MongoDB. | `--role=interstp` |
| Image SD arm64 (RPi4, OPi5) | Banc 2G (cœur, Calypso QEMU, couche 1 gr-gsm et DSP compilées sur place), `--lite` possible. Pas de bureau, d'installeur, de 4G ni de pmOS. | `--arm --board=…` → `armbian/build-armbian.sh` |
| Clé de secours | Mini-ISO de 120 à 150 Mo, sans réseau (voir D.6). | `secours/build-secours.sh`, workflow `build-secours.yml` |

**Défaut, ou `--all`** : les quatre ISO amd64 sont construites d'une traite, la
lite et la desktop réutilisant le même rootfs.

**Autres options** :
- `--banc` / `--multi` : activent `osmo-banc` / `osmo-multi` au boot.
- `--softsim`, `--pmos`, `--kb=fr`.
- `--version=24.04|22.04`.
- `--skip-build`, `--build-docker`, `--with-debs` / `--without-debs`.
- WAN : `--wan`, `--wan-nodes=`, `--wan-id=`, `--hub-ip=`.
- Modules optionnels : `--with=` / `--without=` (liste dans `tools/features.conf`).

**Formulaire** : l'icône `osmo-iso` (`tools/osmo-iso-gtk.py`) lance la
construction depuis une fenêtre, sans ligne de commande.

### A.2 Construction

- **Kconfig** (`make menuconfig | <nom>_defconfig | build | iso | debs |
  release`). Les defconfigs fournis sont :

  | defconfig | Usage |
  |---|---|
  | `docker`, `docker_fast`, `docker_mini`, `docker_arm64` | images Docker |
  | `iso`, `iso_operator`, `iso_lite`, `iso_desktop` (osmo-banc activé), `iso_interstp` | ISO |
  | `sd_arm64` | image SD |
  | `native` | installation sur la machine |
  | `c54x_exe` | banc DSP |
  | `debs`, `release` | paquets et release apt |

- **Images Docker** : `Dockerfile` (osmocom-nitb, environ 11 Go, étapes base →
  osmo-core → bb → qemu → l1 → grgsm-venv → node → lte → debs),
  `Dockerfile.lite`, `Dockerfile.run` (osmocom-run), `Dockerfile.stp`.
  `docker-bake.hcl` et `compose.yaml` les assemblent.
- **`build.sh`** : `--fast` installe Osmocom depuis OBS et prend les .deb des
  releases au lieu de compiler. Les .deb compilés sont gardés en cache dans
  `/var/cache/osmo-debs` (`packaging/osmo-deb.sh`).
- **Workflows CI** :

  | Workflow | Ce qu'il produit |
  |---|---|
  | `build-iso.yml` | les ISO (le nom du run reprend les options) |
  | `docker.yml` | GHCR `osmocom-nitb:base-<empreinte>` et `latest`, interstp |
  | `docker-arm.yml` | image Docker arm64 |
  | `build-arm.yml` | images SD |
  | `build-pmos-image.yml` | images pmOS Phosh / XFCE |
  | `build-secours.yml` | clé de secours, testée sous QEMU avec Secure Boot |
  | `publish-fast-debs.yml` | .deb de `--fast` (`source=build` ou `source=ghcr`) |
  | `release-v0.2-2.yml` | orchestre les autres |
  | `ghcr-cleanup.yml` | nettoyage hebdomadaire de GHCR |

### A.3 Menu de démarrage (live, `im/90-iso.sh:218-309`)

Le live démarre avec `boot=live` (live-boot, pas casper). Entrées du menu :

- défaut (`quiet splash`) ;
- **en RAM** (toram) ;
- **persistant** (volume `persistence`, non chiffré) ;
- **sans accélération graphique** (nomodeset) ;
- **mode utilisateur : smartphone postmarketOS** (`osmo.mode=user
  osmo.pmos=phosh`) ;
- **mode utilisateur : bureau XFCE postmarketOS** (`osmo.pmos=xfce4`) ;
- sous-menu verbeux.

Le thème GRUB « osmo » est rendu par `tools/grub-theme-render.py`. Sur la
machine installée, `/etc/grub.d/40_osmo_mode_user` ajoute les deux entrées
« mode utilisateur ». Avec le poste sécurisé, `43_osmo-boite` ajoute les
entrées `osmo.home=ram` et `osmo.retour=N`.

Plymouth a plusieurs thèmes : **travelling** (défaut, avec l'animation
neuralyzer), **pmos-spin** (mode utilisateur), osmo-bts, chrome et
vortex-ubuntu. Le thème dessine aussi la demande de phrase LUKS.

### A.4 Installeur (Calamares) et premier démarrage

- **Pages** : bienvenue, langue, clavier, partitions (seul `/home` en LUKS2 ;
  partitions `/var/lib/osmo-diffs` de 5 Go et `osmo-swap` de 8 Go), compte,
  pilote NVIDIA, miroir, **Options**, résumé.
- **Options** (`netinstall-options.conf`) : chaque case active un
  supplément.

  | Case | Cochée par défaut |
  |---|---|
  | Poste sécurisé (TPM 2.0 requis) | oui |
  | Code TPM sur le téléphone + PIN | oui |
  | Multi-opérateur (Docker, ~11 Go) | non |
  | OpenCL, Claude Code, Jeux et médias | non |
  | gnuarm, Magnetite, osmocom-bb TRX, firmwares Calypso | non |
  | Fernvale, SIMCom | non |

- **`osmo-options/main.py`** écrit `/etc/osmo-supplements` et
  `/etc/osmo-operator/options`. Si le poste sécurisé est coché et qu'un TPM
  est présent, il lance `osmo-racine-live poser`.
- **`shellprocess-osmo.conf`**, pendant l'installation :
  - déverrouille root et supprime le compte live `osmocom` ;
  - supprime les connexions automatiques root (tty, série) et met le nouvel
    utilisateur en connexion automatique GDM ;
  - rétablit la règle PAM de GDM qui refuse root ;
  - branche le swap chiffré à clé jetable ;
  - purge live-boot.
- **Premier démarrage** : `osmo-supplements.service` lance
  `addition.sh $OSMO_SUPPLEMENTS` (3 essais, journal dans
  `/opt/log/osmo-supplements.log`).
- **`addition.sh`** (icône « Suppléments ») :
  - options : `--multi`, `--multi-build`, `--docker`, `--opencl`, `--claude`,
    `--paquets`, `--extras`, `--sim`, `--gnuarm`, `--magnetite`, `--trx`,
    `--calypso-fw`, `--fernvale`, `--simcom`, `--firmwares`, `--all`,
    `--status` ;
  - sans option, une fenêtre GTK.
- **`update.sh`** (icône « Update ») rattrape une machine installée : icônes,
  unités, lanceurs, audio, patches. Il tourne une fois par session et joue
  l'animation « SMS délivré ».
- **Extras** (`tools/osmo-extras-install.sh`) : freedoom, chocolate-doom,
  openarena, kodi, YouTube avec uBlock, dossiers « Jeux » et « Media ».

---

## Partie B : le RAN (radio)

### B.1 Lancement

- **Commande** : `start.sh` (= `start-native.sh`), voir
  [AUDIT §1](AUDIT-natif-services-auth.md).
- **Profils** : `faketrx-qemu` (défaut, alias `hybrid`), `faketrx`, `qemu`,
  `noproc` / `core`.
- **Menu** : `start.sh --configure` (Kconfig, depuis
  `/etc/osmocom/build.config`), puis `--config` pour le rejouer.
- **Service** : `osmo-banc.service` (options dans `/etc/default/osmo-banc`).
- **Icône** « Lancer le banc GSM » : `launch.sh --bts-classique --ms`. Actions :
  service, tableau de bord, tmux, VTY 4247, Constellation, gr-gsm, arrêt.
- **Démarrage par phases** : `start_core.sh`, `start_ran.sh`, `start_ms.sh`
  (`OSMO_PHASE=core|ran|ms`).
- **Alias** : banc-trx, banc-mobile(-stop/-status/-logs), banc-mobile-seul,
  banc-rssi, banc-stop/status/logs, c123, c123-1..3, c123-tous.

### B.2 Couches 1

| Mode | Ce que c'est | Comment | État |
|---|---|---|---|
| **DSP** (c54x_exe) | Le DSP TI C54x à ROM masquée émulé hors de QEMU. qosmo fait tourner l'ARM et la couche 1 osmocom-bb (`CALYPSO_DSP_EXTERN`). Chaîne : c54x_exe → qosmo → osmocon → mobile → pont_dsp.py | défaut (`DSP_MODE=1`), `BANC_DSP=` | **défaut**, bascule sur gr-gsm si absent |
| **gr-gsm** | Couche 1 gr-gsm dans QEMU (`calypso_l1_grgsm.c`) alimentée par pont.py (GSMTAP 4730/4731) | `--grgsm`, `DSP_MODE=0` | ancien défaut |
| **grgsm_exe** | Couche 1 gr-gsm autonome (118 Ko, sans QEMU), pour le rejeu et l'inspection | `grgsm_exe --trames N` | outil |
| **pont** | Se fait passer pour un transceiver osmo-bts-trx (TRXD 5700-5702) : DL, A5, UL, I/Q, GSMTAP, TCH/H | étape 5 du banc DSP | défaut |
| **BTS classique** | osmo-bts-trx ↔ pont_dsp ; le téléphone émulé est le MS | `--bts-classic` | disposition par défaut de `--dsp` |
| **Calypso en TRX de BTS** | QEMU fait tourner `trx.highram.elf` ; `transceiver` remplace mobile + pont | `--bts` / `--osmo-trx` (`OSMO_TRX=1`), alias banc-trx | |
| **`--ts 1\|2\|2/1`** | Timeslots du TRX Calypso | `--ts` | seul `2/1` (défaut) a passé un appel ; `--ts 2` fait le LU mais pas d'appel |
| **`--bts --ms` / AIR** | Un second Calypso (instance 2, mobile) se cale sur le Calypso TRX à travers un air émulé (`pont/air.py`) | `INSTANCE=2 AIR=1` | ère expérimentale |
| **Multi-instance** | `INSTANCE=N` : `unshare -m`, `/dev/shm/calypsoN`, sockets et ports décalés. Rôles : 1 = radio/mobile, 2 = MS par l'air, 3 = second TRX, 4 = firmware seul / rssi, 5 à 12 = téléphones en plus | `instances/instance-N.env` | |
| **Side-car** | BTS#1 = osmo-bts-trx + fake_trx + trxcon + MS#2 (+ modem GPRS, PCU#2) | `--sidecar`, `OSMO_SIDECAR=1`, `FLOTTE_FAKETRX>0` | **éteint par défaut**, jamais avec `--lora` |
| **virtphy** | Couche 1 virtuelle (GSMTAP multicast) sur osmo-bts-virtual (BTS 2) | `--ms-only X --virtphy`, `FLOTTE_VIRTPHY`, egprs | optionnel |
| **osmo-trx** | osmo-trx 1.7.2+ipc avec 2 patches | build Docker/ISO | chemin historique |
| **air-mesh** | Partage des bursts entre nœuds : le mobile d'un nœud entend la BTS d'un autre | `--air-mesh[=PORT]` | WAN requis |
| **Bruit** | Dégradation du DL : `ber`, `souple` (AWGN), `iq` (expérimental), `relais` ; `BRUIT_SNR_DB` agit dans le cœur C54x | `BRUIT_MODE=…`, `C/run.sh --step b` | éteint par défaut ; `wiki/Injecteur-bruit.md` **manque** |
| **Isolation CPU** | Cœurs réservés (slices systemd, SCHED_FIFO) au DSP, à QEMU, au pont et au cœur réseau ; c54x-garde | `C/isoler.sh on\|off\|status\|adopter\|grub\|garde`, `--no-isolation` | défaut |
| **perf.sh** | Réglages basse latence du DSP | `OSMO_DSP_PERF=0` pour couper | défaut |

**Réglages du DSP** (`C/run.sh`) :
- synchronisation : `LOCKSTEP=1` (QEMU attend le DSP à chaque trame) ;
- charge : `INSNS=auto` (130 000 instructions minimum, 480 000 pour
  Magnetite) ;
- signal d'entrée : `IQ=none|fcch|noise|tone|cell` ;
- temps réel : `RT_*` ;
- étapes et calcul : `--step 1|b|2|3|4|5|a`, `--plan` / `--coeurs`
  (multithreading).

**Outils DSP** :

| Outil | Rôle |
|---|---|
| `balayage.sh` | balayage des paramètres de rejeu |
| `harvard.sh` | shell des espaces P/D |
| `run_real.sh` | banc sans béquille, verdict SI/LAI |
| `run_si.sh` | test BCCH/SI |
| `tools/*` | dsp_tester, rejeu_banc… |

Documentation : `LAUNCH.md`, `MAILBOX.md`, `docs/`.

**qosmo** : `--icount`, `--assembly-logs` (anneau TB), `--launcher`,
gdb-telnet 44444.

### B.3 Magnetite (FreeCalypso, vrai firmware TI)

- **Ce que c'est** : le firmware TI TCS211 refait par FreeCalypso Magnetite
  (Nucleus, L2/L3 TI, interface BMI, traces RVTMUX), cible C139
  `hybrid-ui-vo`. Il tourne dans qosmo à la place de la couche 1 osmocom-bb.
  Documentation : `doc/magnetite.md`.
- **Installation** : `addition.sh --magnetite`, ou la case de l'installeur.
  - chaîne de compilation : Wine + TI TMS470 ;
  - sources : `fc-magnetite` et `fc-host-tools`, épinglées par SHA256
    (`tools/freecalypso-fetch.sh`) ;
  - 4 patches (`fc-magnetite-banc`, `alr-arfcn-forced`,
    `sms-msginfo-doublefree`, `parole-ul-au-go`), construit en `DWNLD 0`.
- **Démarrage** : flash 4 Mio `firmware/magnetite/c139-flash.img`
  (bootloader Compal + `fwimage.bin` à 0x10000, FFS à 0x3C0000). QEMU part en
  `-drive if=pflash`, CPU `ti925t`, écran `CALYPSO_LCD=c139`. Ce qui change
  dans le banc :
  - `rvinterf` remplace osmocon à l'étape 3 ;
  - il n'y a pas de `mobile` à l'étape 4 ;
  - avec `--gapk`, la voix passe par l'hôte (`pont/voix_hote.py`).
- **Lancement** :
  - `--ms-magnetite` ;
  - `--bts --ms-magnetite` (le C139 en instance 2 par l'air) ;
  - `scripts/magnetite-c139.sh start|gtk|traces|fsio|status|stop` ;
  - l'onglet Firmware d'osmo-gtk.
- **Limites** : appels en A5/0 seulement ; `fc-fsio format` casse le FFS ;
  `DWNLD 1` (patch DSP) échoue.

### B.4 Firmwares et ROM

- **`layer1.highram.elf`** : `compal_e88` par défaut. Variantes :
  `layer1.highram.gprs`, `trx.highram`, `rssi.highram`, `hello_world`,
  `loader`, `compal_dsp_dump`. Autres cartes : e86/e99, gta0x, pirelli, se_*,
  mt62xx.
  - `layer1.highram_patched.elf`, cité par `Q/environnement/bench.env`,
    **n'existe pas** : le banc prend `layer1.highram.elf` à la place.
- **Firmware seul** : `tools/osmo-firmware-seul.sh liste|start MODELE
  FICHIER.elf|stop|status`, en instance 4. Aussi par l'onglet Firmware
  d'osmo-gtk.
- **`addition.sh --gnuarm/--trx/--calypso-fw/--fernvale/--simcom/--firmwares`**
  (`tools/osmo-firmwares-install.sh`) : arm-elf-gcc 4.5.2, couche 1 GPRS,
  rssi, TRX, MT6260, SIMCom.
- **ROM DSP** : `calypso_dsp.{DROM,PDROM,PROM0-3,Registers}.bin` dans
  `/opt/GSM/`. On la récupère avec `C/rom/fetch-rom.sh --version 3606|3311`
  (contrôle SHA256) ; elle n'est pas dans git. `verif_rom.sh` la compare
  octet par octet au dump FreeCalypso 3606.

### B.5 Côté MS

- **Programmes de couche 2/3** : `--mobile` (défaut), `--ccch_scan`,
  `--bcch_scan`, `--cell_log`. Un seul à la fois sur `/tmp/osmocom_l2`.
- **`--ms-only X`** (X de 2 à 5) avec `[--qemu|--faketrx|--virtphy]
  [--stop]` : ajoute un MS sans rien relancer. Socket
  `/tmp/osmocom_l2_X`, VTY 4247+100(X-1).
  `tools/osmo-ms-ajouter.sh` gère aussi
  `ajouter/retirer/liste/ecran/l1/changer/l23` (instances 5 à 12, chacune avec
  sa SIM et son entrée HLR).
- **Flotte** (`scripts/ms-flotte.sh`) :
  - `FLOTTE_VIRTPHY=N` : IMSI `00101009100000K`, VTY 4400+K ;
  - `FLOTTE_FAKETRX=M` : VTY 4420+K.
- **Écran du C123** (`tools/osmo-c123-gtk.py`) : affiche l'écran LCD émulé
  et envoie les touches. Modèles c123 / c139, `--toutes`, `--calibrate`.
- **SIM** :
  - SIM de test : défaut ;
  - `--sap` / `--softsim` : softSIM Ruby sur `/tmp/osmocom_sap` ;
  - `--sap=pcsc` / `--omnikey` : vraie carte sysmoISIM-SJA5 ;
  - `tools/osmo-sim.sh lecteur|lire|programmer|verifier` (pySim) programme
    une carte.
- **GPRS** :
  - `--gprs-modem` : modem du side-car ;
  - `scripts/calypso-mode.sh voix|data` : bascule le Calypso entre voix et
    données ;
  - `scripts/egprs-dsp.sh` : cellule EGPRS virtuelle (BTS 2, PCU, virtphy,
    modem dans le netns msgprs), aussi en service `osmo-egprs-dsp`.
- **« La ROM fait le maximum »** : `scripts/dsp-rom-max.sh run|profile|report`,
  ou `osmo-dsp-rom-max.service`.

### B.6 Voix

- **Vocodeur ROM** (défaut, `BANC_VOCODEUR=rom`, `CALYPSO_VSP=1`) : le codec
  FR de la ROM DSP passe par le port voix SP0 modélisé, puis par
  `pont/vsp_audio.py` (`gsm_mic` ↔ `gsm_audio`).
- **Vocodeur hôte** (`--gapk`) : osmo-gapk dans `mobile`. Pour Magnetite,
  libgsm.
- **Demi-débit** (`--hr`, TCH/H) :
  - `network/setup-lora-codec.sh` règle le BSC, le mobile et la jambe SIP ;
  - `tools/osmo-hr-transcodeur.py` (127.0.0.1:5062) fait la passerelle avec
    Asterisk, qui ne connaît pas le GSM-HR ;
  - les configs ne sont réécrites que par `--configure`.
- **Chaîne audio** :
  - `lib/audio.sh`, `scripts/audio-chain.sh` ;
  - PulseAudio système avec `gsm_audio` et `gsm_mic` à 8 kHz ;
  - diagnostics : `audio-diag.sh`, `call-diag.sh`.

### B.7 LoRa et ISM

- **`--lora [1|2]`** : la voix des appels entre nœuds passe sur un RNode
  (Heltec V3, KISS).
  - Trames FR (33 o) ou HR (14 o), avec détection de parole (VAD) et un
    sémaphore de canal ; le nœud 1 est prioritaire.
  - Talkie : `LORA_PTT=manual` (`tools/lora-ptt take|release`, ou commandes
    VTY `take` / `release` du mobile) ou VOX.
  - La signalisation reste sur wg0 : `--wan --node N --hub-ip 10.99.0.1`
    est ajouté automatiquement.
- **`LORA_MODE=ip`** (ancien plan) : tncattach monte `tnc0` (10.200.0.x,
  868 MHz, SF7, 21,88 kbit/s) ; le RTP et les SMS passent sur `tnc0`, la
  signalisation sur `wg0`.
- **`--payload-ism[=serial|exec|fifo|loopback]`** : seul le texte des SMS
  passe en radio ISM (`network/setup-payload-ism.sh`,
  `scripts/ism_payload.py`).

### B.8 Observation

| Outil | Ce qu'il montre |
|---|---|
| **fft-web** (:8081, `/psd?src=ms\|bts`) | spectre et waterfall du MS et de la BTS, depuis les FIFO I/Q |
| `tools/fft*.sh`, `pont/record.py` | enregistrement et tracé des fichiers I/Q |
| `tools/osmo-fft-snap.py` | panneau du bureau : une moitié 4G (spectre UL de srsUE capté sur ZMQ), une moitié 2G (I/Q du mobile et `mobile.log`) |
| `tools/osmo-ts-probe.py` → `timeslots.json` | timeslots actifs, affichés par la bande d'osmo-gtk et `osmo-topzone.py` |
| Constellation (osmo-gtk) | constellation, diagramme de l'œil, grille TDMA |
| Capture GSMTAP | `tcpdump` UDP 4729, avec le wrapper en anneau |
| Wireshark root (`tools/osmo-wireshark-root.sh`) | toutes les interfaces, filtre BPF du banc |

### B.9 LTE (4G)

- **`osmo-lte start|start-gui|…`** (service `osmo-lte`, icône « 4G du
  banc ») : lance Open5GS, puis srsENB, puis srsUE sur ZeroMQ.
- **`tools/osmo-epc.sh`** :
  - Open5GS dans `/opt/LTE` ;
  - SGs vers OsmoMSC (CSFB) ;
  - pool UE 10.45.0.0/16.
- **`tools/osmo-lte-install.sh`** installe le tout.
- **Console des abonnés** : open5gs-webui (:8999).

### B.10 Matériel réel

- **Dongle Huawei** : voir C.5.
- **Lecteur PC/SC** : carte SIM (voir B.5).
- **RNode LoRa** : voir B.7.
- **Pilote NVIDIA** : icône « Pilotes graphiques »
  (`tools/osmo-drivers.sh`).
- **SDR** (USRP, LimeSDR) : **aucun lanceur dédié**. On ne trouve que
  `configs/osmo-trx.cfg` et `osmo-trx-uhd` / `lms` dans la liste des
  processus à isoler.

---

## Partie C : téléphones, poste et services

### C.1 osmo-gtk « Constellation » (`tools/osmo-ms-pont.py`)

**Ouverture** : `osmo-gtk` (alias `constellation`), ou
`--onglet X` pour arriver sur un onglet. Un bouton « root » demande le mot de
passe une fois pour toute la session. Une **bande de timeslots** reste
toujours visible : 8 cases qui clignotent quand le timeslot porte des
bursts, avec l'ARFCN, l'IMSI et l'A5.

La fenêtre a 18 onglets.

| Onglet | Contenu |
|---|---|
| **Air** | Constellation, œil, I/Q UL/DL, TOA, grille TDMA 8×51, SNR/EVM, curseur de bruit. Boutons « Démarrage complet », « Chaîne seule », « Arrêter ». |
| **Core** | État des démons du cœur, console VTY avec raccourcis par démon, journaux |
| **L23** | Lanceur couche 2/3 par instance (MS 1 à 16, couche 1 qemu / fake_trx / virtphy, programme). Pour MS 1 : étape 4, VTY et `mobile.log`. |
| **Journaux** | dsp, qemu, osmocon, mobile, pont, vsp, gdb, boîte aux lettres ARM↔DSP, démons, osmo-banc, osmo-lte |
| **Kconfig** | `start.sh --configure` en arbre GTK |
| **Tests** | rejeu DSP, ROM, TOA, TCH/H, banc-max, pytest, TTCN-3, `checks/*` |
| **Firmware** | Firmware seul sur un C123 de plus ; installation et lancement de Magnetite |
| **Mobile** | « Ajouter un téléphone » : un C123 de plus avec sa SIM (instances 5 à 12), photo du téléphone avec l'écran et les touches en direct |
| **Réseau** | WireGuard (adresse, port, clés, Monter / Arrêter, Inviter / Ouvrir une invitation), réglages voix LoRa |
| **Téléphones** | Inscription des téléphones (C.2) |
| **Trunk SIP** | Serveur, identifiant, mot de passe, numéro présenté, enregistrement → `/etc/asterisk/pjsip_trunk.conf` (640) |
| **Notebooks** | `wiki/*.ipynb` exécutés cellule par cellule |
| **Wiki** | README, wiki, docs c54x, avec recherche |
| **Infos** | machine, isolation, budget DSP, services, ports, plan radio, versions |
| **Installation** | `install.sh --list/--check/--only/--reinstall` |
| **État** | l'ancien Conky dans un onglet (rafraîchi toutes les 5 s) |
| **Console web** | osmo-egprs-web intégré (WebKit2) |
| **Network Monitor** | lance `network-monitor.py` dans sa propre fenêtre |

**Autres fenêtres** :
- `tools/osmo-gtk-run.py` : enveloppe GTK d'une commande (`--root`, `--tty`,
  `--progress`), utilisée par presque toutes les icônes.
- `tools/osmo-launcher.py` : barre de lancement transparente. Catégories :
  Banc, Jeux, Média, Téléphone (Linphone, oFono, pmOS), Outils (Wireshark).
- `tools/osmo-panel.py` : encart cliquable sur le fond d'écran (caché par
  défaut).
- `tools/osmo-iso-gtk.py` : formulaire de construction d'image.

### C.2 Inscription des téléphones (`tools/osmo-inscription.py`, :8088)

Le service est démarré depuis l'onglet **Téléphones**. Il n'est pas actif au
boot depuis `ea3d1e2`.

1. **Invitation** : osmo-gtk crée le lien
   `osmo://inscription?noeud=<ip>&pseudo=<p>&code=<c>`, avec un code de 16
   caractères, et l'affiche en QR (`qrencode`, sans fichier). En ligne de
   commande : `--nouveau-qrcode PSEUDO`, `--nouveau-code`, `--liste`.
2. **Compte SIP** : `POST /inscription` attribue le premier numéro libre de
   3000 à 3999, avec un mot de passe aléatoire. Le `sip_domain` renvoyé est
   l'adresse source qui joint le client, ce qui marche aussi pour un
   téléphone en données 4G. Le service écrit `pjsip_inscrits.conf` et
   `extensions_inscrits.conf` :
   - les inscrits s'appellent entre eux (`_3XXX`) ;
   - un mobile GSM peut appeler un inscrit ;
   - l'appel vers l'extérieur n'est ouvert qu'aux comptes autorisés
     (`--sortie NUM oui|non`, ou l'interrupteur de l'onglet) ;
   - les SMS SIP partent vers le GSM par `sms-sip-vers-gsm.py`.
3. **Ligne Bluetooth** (chan_mobile) : le téléphone prête sa SIM pour la
   voix.
   - **Associer** : bouton « Associer un téléphone (Bluetooth) » d'osmo-gtk
     (`/admin/bluetooth/associer`), ou depuis l'application
     (`/proxy/bluetooth/associer`, avec le compte SIP). Cela ouvre une
     fenêtre d'appairage de **180 s** : rfkill, `bluetoothctl` (agent
     KeyboardDisplay, appairable, visible, réponse « oui » automatique). Le
     premier appareil appairé devient la ligne.
   - **Configuration** (`bt_configurer`) : `hciconfig voice 0x0060`, appareil
     déclaré de confiance, vérification du profil Handsfree (0x111f),
     `module load chan_mobile`, `mobile search` pour trouver le port RFCOMM,
     écriture de `/etc/asterisk/chan_mobile.conf` (`[smartphone]
     context=smartphone_in`), rechargement.
     `POST /proxy/bluetooth/ligne` refait la ligne depuis un téléphone déjà
     appairé.
   - **Dialplan** :
     - `[sortie-smartphone]` : un compte autorisé sort par la SIM du
       téléphone (si `MobileStatus=2`), sinon par le trunk ;
     - `7X.` / `77X.` : depuis Linphone, un poste interne ou un mobile GSM,
       on sort par la SIM du téléphone ;
     - `[smartphone_in]` : un appel reçu sur la SIM fait sonner tous les
       comptes ainsi que `linphone_A` et `linphone_B` (avec une garde
       anti-boucle) ;
     - `7123` : la messagerie de l'opérateur de la SIM.
   - **Prérequis** : drop-in `bluetoothd -C` (`configs/bluetooth-chan-mobile.conf`),
     paquet `asterisk-mobile`, modèle `configs/chan_mobile.conf.example`.
   - **Attention** : `[sub-sortie-ext]` essaie d'abord `MobileStatus(smartphone)`.
     Un téléphone Bluetooth connecté devient donc, sans rien dire, la sortie
     par défaut vers le réseau public.
4. **Prêt de SIM pour les SMS** (`/proxy/*`) : un Android annonce sa présence
   (`/proxy/etat`, considéré parti après 90 s sans nouvelles).
   - Un SMS reçu sur la SIM est livré au banc (`/proxy/entrant`, par l'AMI
     ou le relais 7890).
   - Un SMS du banc vers l'extérieur est mis en file (`/proxy/sortant`, en
     local) puis récupéré par l'application (`/proxy/sortants`).
5. **`GET /numeros`** : expression régulière des numéros que le nœud sert
   lui-même. Le composeur Android natif s'en sert pour savoir quels numéros
   passer par le banc.
6. **Pilotage du banc depuis le téléphone** (`/banc/*`, avec le mot de passe
   SIP) :
   - `etat` : état du service, des processus de la chaîne, des démons du
     cœur et des abonnés HLR ;
   - `journal` ;
   - `vty` : commandes `show` et `list` seulement ;
   - `action` : démarrer ou arrêter `osmo-banc`.
7. **`/admin/*`** (local, utilisé par osmo-gtk) : `etat`, `invitation`,
   `sortie`, `effacer` (sélection, hors ligne, tout, invitations),
   `bluetooth/associer`.

**Network Monitor sur Android** (`network_monitoring/android`) :
- inscription par QR (ML Kit) ;
- appels et SMS SIP (Linphone SDK) ;
- volet Banc (état, journal, marche/arrêt) ;
- onglet Proxy (prêt de SIM pour les SMS) ;
- Bluetooth ;
- `Natif.kt` : les appels du banc passent par l'application Téléphone de
  Google ;
- accès à fft-web, osmo-reglages et au WebSocket du dashboard ;
- modes Basique / Medium / Expert.

**Network Monitor sur pmOS et sur l'hôte** (`network-monitor.py`, GTK4) :
onglets Téléphone, Messages, Radio (cellule, signal, voisines, trames),
Nœud (dont Banc), Compte. Les données viennent de ModemManager et du
WebSocket du dashboard. Il est livré en apk et inclus par défaut dans l'ISO.

### C.3 Le téléphone postmarketOS (VM)

- **`osmo-pmos`**, commandes up, install, fetch, provision, start, toggle,
  stop, status, shell, mm, at, log.
  - Icône « Téléphone (postmarketOS) ».
  - Chaîne : Phosh / Calls / Chatty ↔ ModemManager ↔ `/dev/ttyS1` ↔ série
    QEMU TCP 12346 ↔ `osmo-phonesim-banc.py --connect` ↔ VTY / SMPP / AMI du
    banc.
  - Mot de passe de la VM : `147147`.
- **Formats** (`osmo-pmos-qemu.sh`) :
  - smartphone 720x1440 (défaut) ;
  - tablette 1280x800 ;
  - 1920x1080, qui prend l'image XFCE4 ;
  - accélération virtio-vga-gl.
- **Images** : Phosh (référence) ou XFCE4 (`OSMO_PMOS_UI`). Le noyau est
  recompilé avec PPP (pour les données ATD*99) ou pris dans le .deb.
  Construites par `build-pmos-image.yml`.
- **`osmo-pmos-setup`** (à refaire après chaque redémarrage du banc) :
  - corrige le DNS ;
  - ajoute une règle udev ModemManager ;
  - fait passer les données par PPP ;
  - branche la voix sur l'hôte (`--voix`) ;
  - pose dans le téléphone les icônes « Banc 2G : allumer / éteindre ».
- **`osmo-banc-bouton`** (127.0.0.1:8095, vu par la VM sur
  `http://10.0.2.100/`) : interrupteur marche/arrêt du banc 2G. C'est le seul
  pouvoir de la VM sur l'hôte.
- **Mode utilisateur** (kiosque, `osmo.mode=user`) : un compte `user` (ou
  `bureau` pour XFCE) qui ne voit que la VM en plein écran. Pas de getty,
  pas de changement de VT, pas de ssh, pas de moniteur QEMU. La 2G et la 4G
  sont lancées par systemd. Un écran d'attente reste affiché jusqu'à ce que
  la VM apparaisse.
- **Modem du banc** (`tools/osmo-phonesim-banc.py`, AT 27.007) :
  - il sert le plugin phonesim d'oFono (TCP 12345) et la VM pmOS ;
  - il incarne l'abonné 100101 (IMSI 001010001000001) ;
  - SMS : réception par SMPP, envoi par la VTY du MSC ;
  - appels par l'AMI ;
  - repli 4G → 2G pour la voix ;
  - données par le modem Calypso.
- **Autres passerelles modem** :

  | Outil | Rôle |
  |---|---|
  | `tools/osmo-ril-atmodem.py` | modem AT sur pty adossé à oFono (pour un RIL Android) |
  | `tools/osmo-ofono-bridge.py` | `osmo-sms-send`, `osmo-call`, état dans `/run/osmo-ril/state.json` |
  | `tools/at-cmd.py` | client AT manuel |

### C.4 Asterisk

**Numérotation** (`configs/extensions.conf`) :

| Numéro | Destination |
|---|---|
| 100 / 200 | Linphone A / B |
| 500 | annonce `lithium.wav` |
| 600 | test d'écho |
| 700 | message d'accueil |
| `<pfx><op>XX` | abonnés GSM locaux |
| 9 + numéro | appel inter-opérateurs |
| 00… → +E.164, `0[1-9]XXXXXXXX` → +33 | sortie vers l'extérieur |
| `_X.` | repli vers le MSC |

**Sous-routines et contextes** :
- `[sub-sortie-ext]` essaie dans l'ordre : smartphone Bluetooth, dongle, trunk
  SIP ;
- `[sub-record]` enregistre les appels (UL et DL séparés,
  `CALL_RECORDING=yes`) ;
- `[sub-annuaire]` donne le nom de l'appelant ;
- contextes : `[internal]`, `[gsm_in]`, `[interop_in]`, `[trunk_in]` (vers
  `DEST_TRUNK_IN=100101`), `[dongle_in]`.

`TRUNK_EXT=sip|dongle` se change à chaud. Il n'y a pas de messagerie vocale
Asterisk.

**Comptes et réglages** :
- PJSIP : `linphone_A` et `linphone_B`, `gsm_msc` (identifié par IP), plus
  `pjsip_trunk.conf` et `pjsip_inscrits.conf` inclus ;
- Linphone préconfiguré dans `/root`, `/home/osmocom` et `/etc/skel` ;
- `osmo-reglages` expose `/api/trunk` pour choisir sip ou dongle.

### C.5 Dongles (passerelle vers le réseau public)

| Outil | Rôle |
|---|---|
| `tools/huawei_at.py` | couche AT commune (E1550, E173, E169, E1750) |
| `osmo-dongle-sms.py` | envoi et réception de SMS |
| `osmo-dongle-call.py` | appels (dial, answer, `^DDSETEX=2` pour la voix PCM) |
| `osmo-dongle-passerelle.py` | passerelle SMS sur 127.0.0.1:12350, backend `at` ou `asterisk` (chan_dongle) |
| `osmo-dongle-install.sh` | compile chan_dongle, `--dongle` pour `TRUNK_EXT=dongle` |

### C.6 SMS

- **SMSC** : proto-smsc-daemon (GSUP vers le HLR), lancé par
  `scripts/smsc-start.sh`.
- **Relais** (`scripts/sms-interop-relay.py`, TCP 7890) : routage entre
  opérateurs et injection des SMS MT. Il prévient aussi les modems logiciels.
  Table de routage : `configs/sms-routing.conf`.
- **SMPP** : `smpp-first`, ESME `msc_tester`.
- **Envoi** : `send-mt-sms.sh`, `sms-sip-vers-gsm.py`, `sms_notify.py`,
  `osmo-sms-send`, `at-cmd.py --sms`, `osmo-dongle-sms.py`, ou le prêt de SIM
  Android.

### C.7 Consoles web

| Console | Port | Contenu |
|---|---|---|
| **osmo-egprs-web** | 8080 (+ TLS :80) | « Operations Console », voir le détail plus bas |
| **osmo-reglages** | 127.0.0.1:8090 | `globals.conf`, démons (running-config en direct + console VTY libre), fichiers `.cfg` (avec sauvegarde), état, API `/api/*` |
| **fft-web** | 8081 | spectres et waterfall |
| **open5gs-webui** | 8999 | abonnés 4G |
| **osmo-inscription** | 8088 | voir C.2 |
| **osmo-banc-bouton** | 8095 | voir C.3 |

Ce qu'offre **osmo-egprs-web** :
- vues Console et Spectres ;
- démarrer ou arrêter le banc ;
- capture tshark, décodage (Decode / Hex / JSON) ;
- « ↧Kc » : reprend la dernière clé de chiffrement Kc capturée pour le
  déchiffrement ;
- VTY dans une fenêtre surgissante ;
- enregistrement I/Q ;
- micro du navigateur envoyé vers `gsm_mic` ;
- pages `/conf`, `spectres`, `fft`, `fft_diff`, `info`, `tutorial` ;
- API `/api/conf*` et `/api/banc*`.

### C.8 Bureau

- **Icônes** (`data/desktop/`) :

  | Groupe | Icônes |
  |---|---|
  | Banc | Lancer le banc GSM, osmo-gtk, 4G du banc, Multi-opérateur |
  | Système | Suppléments, Update, Installer, osmo-iso, Pilotes graphiques, Aide, Tutoriel |
  | Poste sécurisé | Enregistrer, États du système, Remettre à zéro, Nouveaux secrets, Réenrôler, Test de l'alarme |
  | Divers | Dino, Peinture, Claude |

  Les icônes pmOS sont générées à part.
- **Conky** (`tools/conky-osmo-status.sh`) : sections rôle, vue, réseau, hub,
  cœur, radio, LTE, abonnés, services.
- **Calques du bureau** :
  - `osmo-topzone.py` : bandeau « LAB GSM » avec les timeslots qui
    clignotent ;
  - `osmo-fft-snap.py` : panneau qui passe d'un strip BD au spectre en
    direct ;
  - `osmo-dino.py` : jeu ;
  - `osmo-op.sh` : opérateur suivi, changé par Ctrl+AltGr+←/→.
- **Fonds d'écran** :
  - `osmo-fond.py` : alterne ville et antenne ;
  - la **balise** sur le mât suit l'état du banc toutes les 2 s
    (`osmo-balise.py`) ;
  - strips du jour (`osmo-wallpaper`, timer désactivé par défaut).
- **Terminal** : `osmo-banner` (figlet télécom), screenfetch modifié,
  `unimatrix` (pluie numérique), police katakana (chargée seulement par
  `osmo-rec`).
- **GNOME** : extension EasyScreenCast, profil gnome-terminal personnalisé,
  17 favoris dans le dock.
- **Outils en ligne de commande** :
  - `osmo-info` : aide HTML ;
  - `status.sh` : état des unités osmo-* ;
  - `vty-menu.sh` : menu whiptail des VTY ;
  - `osmo-suite.sh` : étapes de configuration restantes ;
  - `overlay-draw.py` : dessin par-dessus le bureau.

---

## Partie D : système et réseau

### D.1 Topologie

- **WAN multi-nœuds** : table `<id>:<ip>:<indicatif>` (`network/wan-nodes.sh`,
  figée dans `/etc/osmo-wan.conf` par `im/22-wan-table.sh`).
  `setup-wan-mesh.sh` monte le maillage : iptables, trunks PJSIP, dialplan,
  routage SMS. Le nœud se reconnaît tout seul (`wan_nodes_detect_self`), et
  `set-node-id.sh` lui donne son identité SS7 au démarrage.
- **Hub inter-STP** : l'ISO `interstp` et `osmo-interstp.service`.
- **WireGuard** (`wg`, `tools/osmo-wg.sh`) : plan 10.99.0.0/24, hub en .1,
  UDP 51820. Commandes `wg 1`, `wg N HUB_IP HUB_PUB`, `wg peer`,
  `wg inviter` / `importer`, `wg regler`, `wg up/down/status/pub`.
- **Multi-opérateur Docker** :
  - `launch/start-multi.sh` : l'opérateur 1 en natif, les opérateurs 2 et 3
    en conteneurs (172.20.0.12 et .13), le hub en .10 ;
  - `launch/start-docker.sh` : lanceur principal ;
  - `compose.sh` : build, up, down, ps, logs, shell, debs ;
  - `add_ms.sh` : ajoute un MS.
- **Laboratoire VirtualBox** (`tools/vbox-wan-lab.sh`) : 1 à 9 VM sur la même
  ISO.
- **Plan IP** (`osmo-ip-plan`) : pose 192.168.<nœud+1>.1 et .10 en /32 sur la
  carte de la route par défaut.
- **NAT de l'APN** : 176.16.32.0/24.

### D.2 Outils SS7

- **`ss7-console.py`** : diagramme navigable au clavier, `--list`,
  `audit <pc>`, `vty`, `map <op>`.
- **`navigation/`** (Python, bibliothèque standard seulement) :

  | Module | Rôle |
  |---|---|
  | `m3ua.py` | ASP (RFC 4666) |
  | `sccp.py` | UDT / XUDT |
  | `tcap.py` | dialogues TCAP |
  | `ber.py` | encodage X.690 minimal |
  | `mapops.py` | opérations MAP : sri-sm, sri, ati, sai, send-imsi, psi, ul |
  | `responder.py` | répondeur MAP (Osmocom parle GSUP, pas MAP) |
  | `topo.py` | inventaire du labo |
  | `ss7-diag.py` | diagnostic SS7 complet |

- **`checks/`** : `check_all.sh`, `ss7_check.sh`, `wan_ss7_check.sh`,
  `diag-*`, `annuaire.sh`… Résultats décrits dans `wiki/Resultats.md`.
- `tout-en-un.py` n'est **pas** un outil SS7 : il rassemble tout le dépôt
  dans deux fichiers Quarto/Markdown.

### D.3 Outils de configuration

- **`tools/osmo-db.py`** (base SQLite de la configuration) : `sync`, `json`,
  `coherence`, `set`, `reset`, `ecrire`, `globals-depuis-config`.
- **`globals.conf`** : la référence (MCC/MNC, ARFCN…). Aucun lancement ne la
  réécrit.
- **`generate_configs.sh`** : remplit les gabarits `__MCC__`…
- **`tools/globals-complet.py`**, **`tools/env-dependances.py`** : modèles de
  configuration et carte des variables d'environnement.

### D.4 Journaux

- `/opt/log` : un seul dossier, sur le volume chiffré ; `/var/log/osmocom` y
  pointe.
- journald plafonné (en RAM sur amd64).
- logrotate toutes les 15 min.
- Captures gardées 1 h.
- tcpdump en anneau.
- Purge à chaque démarrage (`osmo-purge`).
- Journaux de construction : `/var/log/osmo-build/` dans l'image et
  `osmo-build-logs/` dans le dépôt.

### D.5 Poste sécurisé (ce que l'utilisateur voit)

Le détail technique est dans
[AUDIT §3.1](AUDIT-natif-services-auth.md) et `wiki/Poste-securise.md`.

- **Système en lecture seule, session en RAM.**
  - À l'arrêt, la session n'est écrite que si l'on donne la phrase de
    `/home` (écriture atomique, différentielle, 20 retours possibles).
  - Icônes : Enregistrer, Remettre à zéro, États ; écran REC et
    neuralyzer à l'arrêt.
- **`/home` chiffré (LUKS2).**
  - Phrase demandée au démarrage.
  - Sans phrase : session root « invité » en RAM.
  - Deux roots distincts : celui du propriétaire (`/home/.root`) et celui de
    l'invité (en RAM).
- **Boîte noire** : un enregistrement chiffré en age par événement, chaîné en
  SHA-256, avec sa propre phrase. Copie distante possible, en ajout seulement.
- **Empreinte du disque** : `/` et `/home` sont contrôlés à chaque démarrage.
  En cas d'écart, il faut taper `OUI`. Une icône permet de tester l'alarme.
- **TPM / measured boot** : code TOTP par QR ou phrase secrète scellée, plus
  un PIN vérifié par le TPM. Écran d'accueil au premier démarrage.
  « Nouveaux secrets » et « Réenrôler » pour changer ou refaire.
- **Swap** : zram, plus un swap chiffré à clé jetable.

### D.6 Clé de secours

- Chaîne Ubuntu signée (shim, GRUB, noyau) et espace utilisateur Alpine,
  clés épinglées.
- Pas de pilotes réseau.
- `osmo-secours` contrôle le disque en lecture seule ; l'entrée `s` ouvre un
  shell root.
- La copie forensique et la restauration sont encore « à venir ».

### D.7 Wiki et documentation

- **Pages du wiki** : Build, Environnement, Home, ISO (1045 lignes),
  Installer-qosmo / c54x_exe / grgsm_exe, Telephone-emule, Lancer-a-la-main,
  LoRa, Payload-ISM, Poste-securise, Reference (923 lignes), Resultats, SIM,
  Start-native, WAN.
- **Notebooks** : installation jusqu'au DSP, les modes, lancement pas à pas.
- **`doc/README-*`** : iso, arm, docker, native, ss7, lte, dsp, grgsm, tests,
  usage, architecture ; plus `magnetite.md` et les guides d'installation à
  partir de zéro.

---

## Partie E : ce que l'ISO change par rapport à une Ubuntu 24.04 de base

### E.1 Socle

- **rootfs** : `debootstrap --variant=minbase` noble (`im/40-rootfs.sh:64`),
  pas une image Docker. Docker sert seulement à en extraire :
  - les `osmo-build-*.deb`, installés en `--force-overwrite` ;
  - `/usr/local`, `/opt/GSM`, `/root/.env`, `/root/.venv-qemu`, `/opt/node` ;
  - `/etc/osmocom`, `/etc/asterisk` ;
  - les unités `osmo-*`.
- **Bibliothèques** :
  - la clôture `ldd` de l'image d'exécution écrase les bibliothèques d'apt
    (sauf la glibc) ;
  - les `libosmo*.so` de `/usr/lib` sont supprimées ;
  - `ld.so.conf.d` pointe vers `/usr/local/lib`.
- **Noyau** :
  - amd64 : `linux-image-generic` (6.8 GA, pas HWE) avec headers et dkms ;
  - arm64 : noyau Armbian bcm2711 ;
  - le noyau pmOS (avec PPP) sert à la VM, pas à l'hôte.
- **Firmware** : rien de demandé explicitement, sauf
  `/lib/firmware/TIAS2781RCA2.bin` (ampli du Lenovo Legion 7).
- **initramfs** : correctif `toram` de live-boot, hooks du thème du mode
  utilisateur, `FRAMEBUFFER=y`, cryptsetup-initramfs, lvm2, overlayroot, et
  sur la machine installée le hook `osmo-boite`.

### E.2 APT

- **`sources.list`** : main, universe et multiverse, sur **le miroir le plus
  rapide mesuré pendant la construction**, figé dans l'image. La branche
  `-security` passe par ce même miroir et non par security.ubuntu.com.
- **Dépôts ajoutés** (clés épinglées dans `im/keys/`) :
  - NodeSource 22.x ;
  - MongoDB 8.0 (sauf sur le hub) ;
  - Mozilla, épinglé en priorité 1000 (desktop) ;
  - Armbian (arm64) ;
  - **la release GitHub du projet**, `debs-banc`, déclarée **`[trusted=yes]`,
    donc sans signature**.
  - Aucun PPA. OBS Osmocom n'est utilisé que dans le Docker `--fast`.
- **Réglages de dpkg et d'apt livrés dans l'image** :
  - `/etc/dpkg/dpkg.cfg.d/02-unsafe-io` (`force-unsafe-io`) pour accélérer
    la construction ; il est retiré avant le squashfs, donc absent de l'image
    livrée ;
  - apt-fast, `90osmo-operator` (pas de traductions, 3 essais, hook
    `osmo-deb-check`).
- **Paquets ajoutés** :

  | Groupe | Paquets |
  |---|---|
  | Réseau et outils | socat, tcpdump, lksctp-tools, tmux, expect, whiptail, cryptsetup, wireguard-tools, openssh-server… |
  | Python et capture | python3-scapy, pytest, tshark |
  | Bibliothèques télécom | talloc, sctp, gnutls, mnl, ortp, gsm, sofia-sip… |
  | Nœud opérateur | pulseaudio, asterisk, asterisk-mobile, qrencode, ffmpeg, binutils-arm-none-eabi, gdb-multiarch |
  | Compilateurs | gcc / g++ 9 et 11 (alternatives 9, 11, 13, défaut 13) |
  | 4G | dépendances de srsRAN et d'Open5GS, MongoDB |
  | GNU Radio | `build-dep gnuradio` |
  | SIM | pcscd, pcsc-tools, opensc, pyscard, ruby, venv pySim |
  | Bureau | ubuntu-desktop-minimal, wireshark, linphone-desktop, vlc, calamares, grub-efi-amd64-signed, shim-signed, overlayroot, age, tpm2-tools, GTK3/4, libadwaita, VTE, ModemManager |
  | Extras | qemu-system-x86, ovmf, kodi, webkit2, ofono |
  | Navigateur | Firefox en .deb (Mozilla) + `firefox-l10n` |

  **Docker n'est pas dans l'ISO** : c'est un supplément optionnel.
- **Paquets retirés** :
  - avahi (et mdns dans `nsswitch`) ;
  - Firefox et Chromium en snap (paquets de transition) ;
  - pipewire-pulse et pipewire-media-session ;
  - ubuntu-release-upgrader-gtk ;
  - live-boot, purgé à l'installation.
- **Inchangé** :
  - unattended-upgrades et apt-daily ;
  - apport et ubuntu-advantage ;
  - aucun paquet bloqué (`apt-mark hold`) ;
  - snapd reste installé, activé seulement par sa socket.

### E.3 Habillage

- **Identité** : `os-release` (`osmo-operator`, `-lite`, `interstp`, version
  `OSMO_EGPRS_V2`), nom d'hôte `osmo-egprs`, `/etc/osmo-role`, `/etc/motd`
  en bannière ASCII. `lsb-release` et `issue` sont inchangés.
- **Démarrage** : thème GRUB `osmo`, quatre thèmes Plymouth.
- **Fonds d'écran** : `gsm-lab-*` et la balise.
- **GNOME** :
  - surcharges gschema : pas de veille, de verrouillage ni de suspension ;
    thème Yaru-blue ; clavier `--kb` ; 17 favoris ; Ctrl+AltGr+←/→ ;
    EasyScreenCast ;
  - dconf : profil gnome-terminal ;
  - `gnome-initial-setup` désactivé.
- **Programmes au démarrage de session** : conky, rafraîchissement DING,
  rappels du poste sécurisé.
- **Firefox** : page d'accueil par défaut **`https://pl4y.store`**
  (`cd/62-firefox.sh:51`).
- **Calamares** : branding `osmo`.
- **Clavier** : `fr` par défaut à la construction.
- **Pas de XFCE sur l'hôte** : le « bureau XFCE » est celui de la VM pmOS.

### E.4 Démarrage et disque

- **Live** : live-boot ; squashfs zstd -19 ; clés d'hôte ssh retirées ;
  ESP Secure Boot (shim et GRUB signés) ou grub-mkrescue non signé en repli.
- **Machine installée** : `GRUB_ENABLE_CRYPTODISK=y`, os-prober actif,
  délai de 5 s, entrées `40_osmo_mode_user` et `43_osmo-boite`. Aucun
  paramètre noyau ajouté (ni `isolcpus`, ni autre).
- **Poste sécurisé** :
  - overlayroot `tmpfs:swap=1,recurse=0` ;
  - `/home` en LUKS2 (`noauto`), `unlock-home.service` ;
  - les trousseaux de root vivent dans `/home/.crypthome`.
- **Swap** : `osmo-zram` (zstd) et `osmo-swap` à clé aléatoire.
- **fstab et tmpfs** : `/dev/shm` limité à 20 %, `tmp.mount` à 15 %.
- **journald** : volatile, 64 Mo (amd64) ; persistant, 256 Mo (arm64).
- **Journaux** : logrotate toutes les 15 min ; tmpfiles `osmo-captures` et
  `osmo-log`.

### E.5 Comptes et connexion

- **Comptes** : root / `osmo` ; `osmocom` / `osmo` (sudo) ; `user` et
  `bureau` (verrouillés, ouverts par GDM seulement).
- **Connexion automatique root** : tty1, ttyS0 (et ttyAMA0 sur arm64), et GDM
  (`AutomaticLogin=root`, `WaylandEnable=false`).
- **PAM** : la règle `user != root` de GDM est commentée ; `pam_lastlog` est
  retiré s'il manque.
- **Groupes** : le propriétaire de `/home` est ajouté à `pulse-access`,
  `audio` et `video`.
- **Linphone** : compte préconfiguré.
- **Installation** : voir A.4. L'utilisateur installé est dans `sudo` et
  `docker` ; un mot de passe vide est accepté.
- **sudoers.d** : aucun fichier.

### E.6 systemd

**Activé** :

| Origine | Unités |
|---|---|
| Ubuntu (réglées) | systemd-networkd, systemd-resolved, systemd-timesyncd, NetworkManager (desktop), mongod, snapd.socket, snapd.apparmor |
| Réseau et entretien du projet | osmo-ip-plan, osmo-update, osmo-qemu-link, tmp.mount, osmo-docker-storage, osmo-logrotate.timer, osmo-purge |
| Consoles web | osmo-egprs-web, open5gs-webui, osmo-fft-web, osmo-banc-bouton, osmo-reglages |
| Audio, mémoire, disque | osmo-pulse, osmo-zram, unlock-home |
| Mode utilisateur | osmo-mode-user-gdm, osmo-mode-user-vm |
| Hub seulement | osmo-interstp |
| Poste sécurisé (à l'installation) | osmo-fin-session, osmo-garde, osmo-point.timer, osmo-empreinte(-fond), osmo-diffs(-init), osmo-supplements |

**Installé mais pas activé** : osmo-banc, osmo-multi, osmo-lte,
osmo-inscription, osmo-wallpaper.timer.

**Désactivé** : asterisk, ssh (service et socket ; `osmo-ssh on` pour une
session), snapd.service, systemd-time-wait-sync.

**Preset** `80-osmo-operator.preset` : désactive tous les éléments réseau
(osmo-*, asterisk, ofono, kamailio, yate, open5gs, srsran).

**Masqué** :
- NetworkManager-wait-online, systemd-networkd-wait-online ;
- avahi ;
- sssd* ;
- update-notifier (motd et release) ;
- pulseaudio et pipewire-pulse au niveau global.

**Réglages du gestionnaire** :
- délais de démarrage 45 s et d'arrêt 30 s ;
- `CtrlAltDelBurstAction=none` ;
- `JobTimeoutSec=infinity` sur poweroff, reboot, halt et kexec.

**Drop-ins sur des unités Ubuntu** :
- `user@` (lien PulseAudio) ;
- `bluetooth` (`bluetoothd -C`) ;
- getty et serial-getty (connexion automatique, et
  `ConditionKernelCommandLine=!osmo.mode=user` pour couper getty en mode
  utilisateur ; même condition sur ssh, osmo-reglages et osmo-diffs-init) ;
- `ssh` (`ssh-keygen -A`) ;
- pipewire en utilisateur (`allow-root`) ;
- display-manager (`60-osmo-session`).

### E.7 Noyau, sysctl, udev

- **Ajouté** :
  - `/etc/modules-load.d/osmocom.conf` : modules `sctp` et `tun` ;
  - `setcap cap_net_raw,cap_net_admin+eip` sur `dumpcap`.
- **Rien d'autre sur l'hôte** : pas de sysctl.d, de blacklist modprobe ni de
  limits.d (temps réel), pas de règle udev (Calypso, RNode, SDR), pas
  d'`isolcpus`. L'isolation CPU se fait au lancement (`isoler.sh`). Les
  règles udev existantes sont dans la VM pmOS ou dans l'outil Fernvale.

### E.8 Audio et réseau

- **PulseAudio en mode système** (`osmo-pulse`) :
  - accès anonyme sur `/var/run/pulse/native` ;
  - sinks `gsm_audio` et `gsm_mic` à 8 kHz ;
  - `/etc/asound.conf` (`gsm_out` / `gsm_in`) ;
  - `client.conf.d` ;
  - wireplumber sans ALSA.
- **Réseau** :
  - systemd-networkd en DHCP sur en* et eth* ;
  - NetworkManager laisse de côté apn*, tun*, veth*, docker*, br-* et osmo* ;
  - les hooks dispatcher lancent `osmo-ip-plan` ;
  - pas de netplan.
- **DNS** : stub de resolved, avec un repli `/etc/resolv.conf.secours`
  (1.1.1.1, 8.8.8.8). mdns retiré de nsswitch.
- **sshd** : clé seulement, pas de mot de passe.
- **Pare-feu** : aucune règle ufw ni iptables au démarrage.
- **`/etc/environment` est remplacé** : PATH avec `/usr/local` en tête,
  `LD_LIBRARY_PATH` et `PKG_CONFIG_PATH` sur `/usr/local/lib`.

### E.9 Fichiers ajoutés

- **`/usr/local/sbin`** :
  - entretien : apt-fast, osmo-deb-check, osmo-apt-get, osmo-ip-plan,
    osmo-qemu-link, osmo-audio-chain, osmo-pulse-link, osmo-purge,
    osmo-docker-storage, osmo-wallpaper, osmo-deb ;
  - accès et mode utilisateur : osmo-ssh, osmo-mode-user-* ;
  - poste sécurisé : unlock-home, lock-home, osmo-racine-live, osmo-zram,
    osmo-swap-raccorder, osmo-empreinte, osmo-tpm, osmo-total, osmo-qr,
    osmo-secrets, osmo-reenroler, osmo-reset, osmo-etats, osmo-rec,
    osmo-diffs, crypthome-* et la suite.
- **`/usr/local/bin`** :
  - outils : osmo-update, le wrapper tcpdump en anneau, osmo-keyboard,
    osmo-banner, unimatrix, osmo-install, osmo-desktop-panel, osmo-tutorial,
    osmo-info, osmo-*-anim, un wrapper vlc ;
  - session : osmo-user-session, osmo-boite, osmo-valider-session,
    osmo-flash, run-as-owner ;
  - liens vers le dépôt : osmo-ms-pont et ses alias, osmo-iso, osmo-wg,
    osmo-launch, network-monitor, pmos, pmbootstrap, commandes banc-* ;
  - toute la pile Osmocom, srsRAN et QEMU.
  - Les fichiers de `/usr/local/bin` qui ne viennent pas d'un paquet sont
    **aussi copiés dans `/usr/bin`**.
- **`/etc/profile.d`** : 01-osmo-disclaimer, 97-osmo-gnuarm, 97-osmo-wg,
  98-osmo-banc-aliases, 98-osmo-session, 99-osmo-sms.
- **`/root/.bashrc`** : venv, `coeur.env`, alias, PS1 ☎️.
- **`/etc/skel`** : `.bashrc`, linphonerc, pmbootstrap, autostart crypthome.
- **`/opt`** :
  - `/opt/GSM/osmo-operator`, un **clone git** que `osmo-update` avance à
    chaque démarrage du live ;
  - les autres arbres de `/opt/GSM` (osmo-egprs-web, qosmo, c54x_exe,
    grgsm_exe, osmocom-bb, firmware, softsim, network_monitoring, pysim-venv,
    ROM DSP) ;
  - `/opt/LTE`, `/opt/user_interface` (pmOS), `/opt/node`, `/opt/log`.
- **Ailleurs** : `/var/cache/osmo-debs` (sauf `--without-debs`) et
  `/var/log/osmo-build/`.

### E.10 Écarts entre variantes

- **lite** : les sources Osmocom de `/opt/GSM` sont retirées, osmocom-bb et
  le build de qosmo allégés ; pas d'en-têtes, de `.a`, de `.o`, de doc ni de
  pages de manuel.
- **interstp** : seulement libosmocore, netif et sigtran ; ni radio, ni
  audio, ni PBX, ni web, ni MongoDB, ni outils SIM, ni dépôt de release ;
  `osmo-interstp` activé.
- **desktop** : seule variante qui a GNOME, Calamares, Firefox, la session,
  l'habillage, les extras, le mode utilisateur et Plymouth.
- **arm64** : `--arm` passe directement la main à
  `armbian/build-armbian.sh` (`im/00-options.sh`). La personnalisation se
  fait dans `armbian/userpatches/customize-image.sh`.

---

## Incohérences relevées dans ce catalogue

**Corrigées le 2026-12-02** :
- `dpkg force-unsafe-io` : retiré avant le squashfs (`im/90-iso.sh`), donc
  plus présent sur le live ni sur la machine installée.
- `im/82-arm-natif.sh` et `im/92-rpi-image.sh` : supprimés (`--arm` passe
  par Armbian) ; `doc/README-arm.md`, `wiki/ISO.md` et les commentaires sont
  remis d'accord.
- Commentaire de `--all` : aligné sur le code (le défaut construit déjà les
  quatre ISO).
- L'en-tête et l'aide `--onglet` d'osmo-gtk listent les 18 onglets.
- L'en-tête de `osmo-supplements-firstboot.sh` cite
  `netinstall-options.conf`.
- Compte `bureau` : verrouillé comme `user` (GDM l'ouvre tout seul).
- Debconf Wireshark : `setuid false` partout.
- `ENCRYPTION` : `lib/gabarits.sh` dit `a5 1` comme le reste.

**Restent, car ce sont des choix** :
- La branche `-security` d'apt passe par le miroir mesuré (choix documenté
  dans `packaging/apt-fast-install.sh`).
- Le dépôt apt de la release est en `[trusted=yes]`.
- La page d'accueil de Firefox est `https://pl4y.store` (`OSMO_FF_HOME` pour
  la changer).
- Un téléphone Bluetooth connecté passe avant le dongle et le trunk dans
  `[sub-sortie-ext]`.

**Hors de ce dépôt** :
- `wiki/Injecteur-bruit.md` (cité par qosmo et c54x_exe) et
  `layer1.highram_patched.elf` (cité par `Q/environnement/bench.env`)
  n'existent pas.
