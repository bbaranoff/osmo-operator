# Notes de travail — v0.2-2

État au 2 décembre 2026. **Rien de ce qui suit n'a tourné sur une ISO reconstruite.**
Ce qui a été réellement essayé est marqué « essayé » ; tout le reste est écrit et
vérifié en syntaxe seulement (`bash -n`, `py_compile`, YAML).

## 1. Schémas

### 1.1 Le démarrage du banc, en trois phases

```
 start.sh  (= telephone rouge du dock, osmo-banc.service)
 ├── PHASE 1  COEUR     start_core.sh   HLR MSC BSC STP MGW SGSN GGSN Asterisk
 │                                      (run.sh de qosmo, sans la chaine Calypso)
 ├── PHASE 2  RADIO     start_ran.sh    le Calypso emule qui EST la radio de la BTS
 │                                      (c54x_exe/run.sh, instance 1, --bts)
 ├── PHASE 3  MOBILE    start_ms.sh     le telephone emule (instance 2, par l air)
 └── en plus            add_ms.sh       un telephone de plus (instances 5..12)

 arret : chacun le sien, ce qui est EN DESSOUS continue
   add_ms.sh --stop     les telephones ajoutes        -> mobile, radio, coeur restent
   start_ms.sh --stop   le mobile                     -> radio, coeur restent
   start_ran.sh --stop  la radio (et le mobile qui en depend : c54x_exe/run.sh
                        --stop de l instance 1 emporte les instances 2 et 3)
                                                      -> coeur reste
   start_core.sh --stop le coeur                      -> la chaine n est pas touchee
   start.sh --stop      tout
```

BTS classique (osmo-bts-trx + pont, sans `--bts`) : la radio fait partie du cœur ;
`start_ran.sh` n'a rien à lancer et le dit, `start_ms.sh` lance le mobile et son pont
(instance 1).

### 1.2 Qui est qui sur l'air

```
 instance 1   la radio de la BTS (--bts)      /tmp/c54x-pont      ecran : c123
 instance 2   le mobile du banc               /tmp/c54x-pont2     c123-1
 instance 3   la 2e radio (TS1)               /tmp/c54x-pont3     c123-2
 instance 4   le firmware seul (rssi...)      /tmp/c54x-pont4     c123-3   osmo-firmware-seul.sh
 instances 5..12  les telephones ajoutes      /tmp/c54x-pontN              osmo-ms-ajouter.sh
 Magnetite C139   /dev/shm/magnetite                                       magnetite-c139.sh

            anneau TX (bursts emis)                 UDP vers le BSP (bursts recus)
 radio (1) ───────────────► air.py du telephone N ───────────────► telephone N
 radio (1) ◄─────────────── air.py du telephone N ◄─────────────── telephone N
 un air.py PAR telephone ; tous lisent l anneau de la radio, tous lui ecrivent.

 telephone N (N >= 5) : IMSI 001 01 0001 00000N · Ki ...dd <N> 01
                        numero = noeud*100000 + 100 + N · abonne cree dans le HLR
```

### 1.3 Le téléphone postmarketOS (VM)

```
 osmo-pmos-qemu [smartphone|tablette|bureau]
   OSMO_PMOS_UI=phosh  -> ~/.config/pmbootstrap_v3.cfg        image qemu-amd64.img.zst
   OSMO_PMOS_UI=xfce4  -> ~/.config/pmbootstrap_v3-xfce4.cfg  image qemu-amd64-xfce4.img.zst
        │
        ▼  pmbootstrap qemu --host-qemu   (patch du banc, re-applique si sa somme change)
   QEMU hote + OVMF DE L HOTE (/usr/share/OVMF/OVMF_CODE_4M.fd) + NVRAM neuve
        ├─ -snapshot (OSMO_PMOS_RO=1) : rien n est garde ; ecritures dans /dev/shm
        ├─ virtio-vga-gl + SDL gl
        ├─ reseau slirp : ssh 2222 ; 10.0.2.100:80 -> bouton du banc 2G (si le service ecoute)
        │                 kiosque : restrict=on (rien d autre de l hote)
        └─ modem du banc (ttyS1) + carte son
   osmo-pmos-setup : modem, voix, Network Monitor, icones « Banc 2G : allumer / eteindre »
```

Cause de « Display output is not active. » sur Radeon (**essayé**, image copiée, rien gardé) :

| firmware | variables | résultat |
|---|---|---|
| OVMF du chroot Alpine | celles de la machine | aucun démarrage en 56 s |
| OVMF du chroot Alpine | neuves | aucun démarrage en 56 s |
| **OVMF de l'hôte** | neuves | invite de connexion en 6 s |

Lancé ensuite pour de vrai avec le lanceur du dépôt et un pmbootstrap corrigé : SSH en
12 s, KVM, écran actif, Phosh.

### 1.4 Mode utilisateur

```
 GRUB ── osmo.mode=user osmo.pmos=phosh  -> compte « user »   (verrouille)   smartphone, droit, centre
      └─ osmo.mode=user osmo.pmos=xfce4  -> compte « bureau » (mdp osmo)     bureau XFCE, plein ecran
 GDM (autologin) -> osmo-user-session -> ecran d attente -> osmo-mode-user-vm -> VM plein ecran
 home des deux comptes : a root, lecture seule ; /home chiffre : ferme ; pas de console, pas de ssh,
 pas de page de reglages ; reseau de la VM : rien de l hote sauf le bouton du banc 2G
```

Un confort, pas une barrière, tant que GRUB n'est pas verrouillé.

### 1.5 WAN (WireGuard) par invitation

```
 HUB 10.99.0.1 (par defaut)                         AUTRE NOEUD
 osmo-gtk > Reseau > « Inviter un noeud... »        osmo-gtk > Reseau > « Ouvrir une invitation... »
   wg inviter [N] [adresse publique] FICHIER  ───►    wg importer FICHIER
   (accepte 10.99.0.N, ecrit SA configuration)       (tunnel monte, rien a taper)
        fichier = configuration wg-quick complete, AVEC la cle privee du noeud :
        un fichier par noeud, a remettre comme un mot de passe
 reglage a la main : wg regler ADRESSE [PORT]  (cle privee par OSMO_WG_CLE ou stdin)
 demarrage du banc : osmo-banc-args.sh wan N [HUB] | lora 1|2 [PORT]  -> OSMO_BANC_ARGS
```

### 1.6 osmo-gtk

```
 barre du banc : [Demarrer le banc] [Arreter = TOUT] [reglages du prochain demarrage : telephone · vocodeur · A5 ;
                 autres demarrages : pour Magnetite, chaine seule, arreter la chaine seule] · etat de la chaine · root
 pages (colonne de gauche) : Radio (Air, Spectres, Trames) · Reseau (Coeur de reseau, WAN et LoRa, Trunk SIP) ·
   Mobiles emules (Telephones emules, Couche 2/3, Puces) · Vrais telephones (Invitations et comptes, Network Monitor) ·
   Banc (Vue d ensemble, Machine et services, Journaux) · Construire (Configuration, Installation, Tests) · Documentation
   --onglet garde les identifiants : Air, Core, L23, Mobile, Reseau, Telephones, Etat, Infos, Kconfig...
   Firmware : modele + firmware (lus dans /opt/GSM/firmware/board), instance 4 ; Magnetite (installer si absent)
   Mobile   : « Ajouter un telephone » ; a gauche le C123 / C139 avec son ecran, a droite osmocon
   Reseau   : encart WAN (adresse, port, cles, invitation), encart LoRa (noeud, port serie)
```

## 2. Fait

| Sujet | Fichiers | Essayé ? |
|---|---|---|
| pmOS Radeon : patch re-appliqué par somme de contrôle | `tools/osmo-pmos-install.sh`, `tools/osmo-pmos-build.sh` | cause et correctif essayés hors installation |
| pmOS : lecture seule, bouton 2G, réseau du kiosque | `patches/pmbootstrap-osmo-bench-qemu.patch`, `tools/osmo-pmos-qemu.sh`, `tools/osmo-banc-bouton.py` | lancement essayé ; bouton et kiosque non |
| pmOS : deux interfaces (Phosh, XFCE) | `tools/osmo-pmos-*.sh`, `iso_modules/88-lte-pmos.sh` | non (pas d'image XFCE) |
| Mode utilisateur à deux entrées, deux comptes | `iso_modules/84-mode-user.sh`, `iso_modules/90-iso.sh`, `configs/crypthome/unlock-home` | non |
| Plymouth « travelling » (film système solaire), neuralyseur | `configs/plymouth/travelling/`, `iso_modules/86-finitions.sh`, `tools/plymouth-installer.sh` | rendu des images seulement |
| Clé de la boîte dans l'empreinte, TOTP, PAM | `configs/crypthome/*`, `iso_modules/84-comptes.sh` | TOTP : vecteur RFC |
| WireGuard par invitation, réglage à la main | `tools/osmo-wg.sh`, `scripts/osmo-wg-profile.sh` | non |
| Options WAN / LoRa du banc | `tools/osmo-banc-args.sh` | lecture / écriture sur un fichier d'essai |
| Firmware seul, Magnetite | `tools/osmo-firmware-seul.sh`, `tools/osmo-ms-pont.py` | `liste`, `status` |
| Un téléphone de plus | `tools/osmo-ms-ajouter.sh`, `add_ms.sh` | `liste` |
| Téléphone intégrable dans une autre fenêtre | `tools/osmo-c123-gtk.py --plug` | non |
| Onglets Mobile et Reseau, arrêt général, arrêt de la chaîne | `tools/osmo-ms-pont.py` | compile ; fenêtre jamais ouverte |
| Démarrage en trois phases | `start_core.sh`, `start_ran.sh`, `start_ms.sh`, `scripts/start-phase.sh`, `startup_scripts/1[034]-*.sh` | non |
| Workflows : image pmOS, option XFCE, v0.2-2, release | `.github/workflows/` | YAML valide |

## 3. À faire

Dans l'ordre.

1. **Sur le banc** : `sudo tools/osmo-pmos-install.sh --layout --launchers` (le pmbootstrap
   installé porte encore l'ancien patch : c'est pour cela que le lanceur du bureau affiche
   « Display output is not active. »).
2. **Image XFCE** : workflow « Build image postmarketOS » (`ui=xfce4`), ou « Release v0.2-2 »
   qui l'enchaîne avec les ISO. Premier passage = premier essai du workflow.
3. **Essayer l'ISO**, live puis installée : les deux entrées du mode utilisateur, le bouton
   2G depuis le téléphone, Plymouth, le neuralyseur, `osmo-ssh`.
4. **Essayer les trois phases** : `start_core.sh`, `start_ran.sh`, `start_ms.sh`, puis chaque
   `--stop` en vérifiant que ce qui est en dessous tourne encore. À surveiller :
   `startup_scripts/13-adresses.sh` fait d'autres préparatifs (socket PCU, NAT, tableau de
   bord) à chaque phase ; ils sont censés être rejouables, ce n'est pas vérifié.
5. **Essayer un téléphone ajouté** (`add_ms.sh`) : inscription, puis un appel pendant que le
   mobile du banc est lui aussi en appel. Chaque `air.py` lit les ASSIGNMENT COMMAND de la
   cellule : deux téléphones en TCH en même temps peuvent se gêner.
6. **Essayer l'onglet Mobile** : le téléphone intégré (Gtk.Socket / `--plug`) n'a jamais été
   affiché ; l'échelle (`--scale 0.62`) est une estimation.
7. **Plymouth sur le système installé** : `sudo tools/plymouth-installer.sh`, quand la racine
   en RAM a de la place (l'initramfs change : resceller ensuite, `osmo-tpm sceller`).
8. **GRUB** : décider s'il est verrouillé (sans cela le mode utilisateur se contourne au menu).

### `air.py` : un seul multiplexeur pour X MS — pas fait

Aujourd'hui il y a **un `air.py` par MS** (lancé par `c54x_exe/run.sh`, étape 5) : chacun lit
l'anneau de la radio et lui renvoie les bursts de SA MS. Cela relaie bien X MS, mais personne
n'arbitre : chaque processus décode les ASSIGNMENT COMMAND de la cellule pour son compte, et
deux MS en TCH en même temps ne sont pas départagées. Le vrai multiplexeur serait UN `air.py` :

```
 radio (anneau A, BSP A) ◄──► air.py --ms ANNEAU:PORT[:TCH_CFG]  (repete X fois)
     descendant : A -> toutes les MS
     montant    : chaque MS -> A, aiguille par MS selon SON canal (SDCCH/TCH, tn)
     etat par MS : seq de son anneau, decalage de fn, canal assigne
```

Il faut pour cela que `c54x_exe/run.sh` cesse de lancer son propre `air.py` (AIR=0 pour les
MS, un seul lancé par osmo-operator) : autre dépôt, et non essayable sur un banc en BTS
classique (essai du 2 décembre : sans Calypso radio, l'air d'une MS de plus relaie 0 burst).

### `start.sh --ms-only X`

`start.sh --ms-only X [--mobile|--ccch_scan|--bcch_scan|--cell_log] [--stop]`, X de 2 à 5 :
la MS X sur `/tmp/osmocom_l2_X`, même BTS, même ARFCN. Changer son programme sans arrêter sa
chaîne : `tools/osmo-ms-ajouter.sh changer N APP` (N de 2 à 16 : toute instance qui tourne
avec un firmware layer1). **Essayé** en BTS classique : la chaîne et le socket montent, mais
la MS n'entend rien ; le script le refuse maintenant et dit de démarrer avec `--bts`
(seule la MS 4 en écoute seule y entend le descendant, par la copie du pont).

### Demandé, pas fait : hors de ce dépôt

Ces trois points touchent `/opt/GSM/qosmo` et `/opt/GSM/c54x_exe`, deux autres dépôts.

- **Le `run.sh` de qosmo ne lance que qosmo, celui du DSP que le DSP.** Aujourd'hui
  `c54x_exe/run.sh` enchaîne DSP, QEMU, osmocon, mobile, pont ou air, et son `--stop` de
  l'instance 1 emporte les instances 2 et 3 (lignes ~995-1001) ; le `run.sh` de qosmo monte
  le cœur. Ici, seul l'appelant a été découpé (`OSMO_PHASE`). Il resterait à sortir de
  `c54x_exe/run.sh` les étapes 2 à 5 (QEMU → qosmo, osmocon/mobile/pont → osmo-operator).
- **Variables d'environnement séparées par dépôt** (osmo-operator, qosmo, c54x_exe) : elles
  sont mêlées dans `startup_scripts/14-demarrage.sh` (`CALYPSO_*`, `PONT_*`, `INSNS`,
  `LOCKSTEP`, `BANC_*`, `OSMO_*`) et exportées en bloc. Proposition : trois fichiers
  (`/etc/default/osmo-banc`, `qosmo.env`, `c54x.env`), chacun lu par son seul `run.sh`, et
  un préfixe par dépôt.
- **Firmwares non highram** (compalram, e88loader, mtkram) : `c54x_exe/run.sh` ligne ~553 a
  le mode d'osmocon en dur (`-m romload`) ; ligne ~124 `FIRMWARE_APP` ne connaît que
  `compal_e88/<app>.highram.elf`.

### Choix faits, à confirmer

- « Démarrage complet » et « Arrêter » d'osmo-gtk ne touchent pas la 4G (elle a son icône).
- Les trois scripts de phase prennent `--bts` par défaut quand ni la ligne de commande ni
  `/etc/default/osmo-banc` ne donnent d'options.
- La zone d'écoute de WireGuard est un port : WireGuard n'écoute pas sur une adresse choisie.

### 2 décembre : couche 1 par MS, side-car éteint, VTY par MS

- `start.sh --ms-only X --APP --qemu|--faketrx|--virtphy` : la couche 1 se choisit par MS
  (`tools/osmo-ms-ajouter.sh lancer X APP L1`). Toujours le socket `/tmp/osmocom_l2_X`,
  VTY `4247 + 100 × (X − 1)` (4247, 4347 … 4947). faketrx : banc lancé avec `--sidecar` et
  `FLOTTE_FAKETRX ≥ X−1`. virtphy : cellule virtuelle (BTS 2), lancée au besoin.
  **Seuls les refus sont essayés** ; aucune MS faketrx ni virtphy n'a tourné.
- Side-car (BTS#1 fake_trx, MS#2, modem GPRS) **éteint par défaut** ; `--sidecar` le rallume.
  Le choix « hybride » du menu `--configure` ne le rallume pas tout seul.
- `mobile.cfg` des MS ajoutées : `alsa-output-dev default` / `alsa-input-dev default`
  (`OSMO_MS_ALSA_OUT` / `OSMO_MS_ALSA_IN` pour autre chose).
- osmo-egprs-web (autre dépôt) : `bb1`…`bb8` = 4247…4947, `bbs` = 4248 (MS du side-car).
- Paquet Network Monitor : source 0.11.2, `dist/` encore 0.11.1 — pas reconstruit
  (chroot pmbootstrap sur la racine en RAM pleine, abuild absent).

### 3 décembre : bugs trouvés et corrections (journal)

**Le dump DSP comme banc d'essai.** `compal_dsp_dump` (osmocom-bb) lancé dans l'émulation, sortie
comparée à la vraie ROM (`c54x_exe/rom/calypso_dsp.txt`) : le firmware teste toute la chaîne
(chargeur, API RAM, cœur C54x, UART) et la ROM sert de référence exacte. Outil :
`tools/dsp-dump-diff.py <osmocon.log> [calypso_dsp.txt]`. Cinq défauts sortis de ce seul essai :

| # | Symptôme | Cause | Correction |
|---|---|---|---|
| 1 | chaque bloc du dump = 1 mot juste puis du vieux contenu d'API RAM | `RPTB` dont la dernière instruction est un `CALL` : le cœur ne rebouclait pas (le `RET` revient sur REA+1 hors séquence) ; c'est la boucle de lecture de `bl_stage3.S` | qosmo `calypso_c54x.c` : l'adresse de retour empilée (REA+1) devient RSA et BRC décompte (`CALYPSO_RPTB_CALL_FIN=0` pour l'ancien comportement) |
| 2 | la DROM sortait de la ROM programme (des opcodes à la place de coefficients) ; la lecture « data » écrivait l'API RAM dans la mémoire | `BC X,tc` décidé sur `A == 0` quand il ne suit pas un `CMPM`/`BITF`, et `BCD X,tc` sautant sans ses deux instructions de retard | qosmo `c54x_exec.c` : `CALYPSO_C54X_BC_TC=1` (vrai TC sur tous les `BC`), avec `CALYPSO_C54X_BCD_TC=1` déjà existant |
| 3 | six mots faux par bloc (0x0980) aux mots 12..14 des pages R | le modèle de puissance remplace toute écriture du DSP dans `a_pm`/`D_PM`, même quand ce n'est pas le L1 de la ROM qui écrit | qosmo `c54x_mem.c` : seulement une fois le L1 de la ROM démarré (un `IDLE` exécuté depuis le reset) |
| 4 | le dump s'arrêtait après ~3 blocs (sortie tronquée, « 6>i ») | l'UART émulé écrivait sans attendre : pty plein = octets perdus (le `delay_ms` du firmware est bien plus court qu'en vrai) | qosmo `calypso_uart.c` : écriture bloquante (`CALYPSO_UART_TX_BLOQUANT=0` pour revenir) |
| 5 | PROM1, PROM2 et PROM3 = trois fois la page 0 (32 644 + 32 691 + 8 181 mots faux) | `READA` prenait sa page dans XPC ; le silicium la prend dans A(22-16) : le dumper, en page 0, lit les pages avec `ldu @addr_lo,A ; add @addr_hi,16,A ; reada` | qosmo `c54x_exec.c` : page = A(22-16) (`CALYPSO_C54X_READA_PAGE=0` pour revenir à XPC) |

**Profil par défaut = DSP fidèle + vocodeur ROM.** Les réglages de fidélité du cœur
(`CALYPSO_C54X_BC_TC`, `BCD_TC`, `BCD_CARRY`, `BCTC_NORM`, `BCTC_COMBO`, `OVM_LOGIQUE`, `CALYPSO_MAC`,
`CALYPSO_NORM_TC=0`) n'étaient posés que par `start-native.sh` : un firmware seul ou un `run.sh`
à la main tournait sur un cœur moins fidèle. Ils sont maintenant les défauts de `c54x_exe/run.sh`,
avec `BANC_VOCODEUR=rom`, `CALYPSO_VSP=1`, `PONT_UL_RAW_TCH=1` (sauf `FIRMWARE_APP`).
Vérifié sur le banc avec `tests/banc-max.sh --dsp` : camp, attache, SMS MO/MT, USSD, appel et voix (ton 994 Hz retrouvé) passent.

**Magnetite lancé seul à côté du banc (BTS classique) : pas de réseau.** Quatre causes, dans l'ordre :

1. BSP sans mode flux (`CALYPSO_BSP_STREAM=1`, posé seulement pour le banc) : FB trouvée, SB
   toujours en CRC faux. → posé par `tools/osmo-firmware-seul.sh` pour une image flash.
2. Montant jamais relayé : le pont ne lisait que l'anneau `calypso_tx_rom` de l'instance 1. →
   « anneaux annexes » (`PONT_UL_ANNEXES`, défaut `/dev/shm/calypso4/calypso_tx_rom`) : RACH sur TS0,
   bursts normaux sur le créneau donné par l'IMMEDIATE ASSIGNMENT qui répond à un RACH de l'annexe
   (écrit aussi dans SON `calypso_dcch_cfg`). L'anneau est rouvert quand l'instance redémarre.
3. SIM par défaut (IMSI 00101000000001, sans Ki au HLR) : LOCATION UPDATING REJECT, « Network
   forbidden », et un abonné fantôme 27686 créé à la volée. → SIM de la MS#2
   (`mobile_faketrx*.cfg`, numéro 100102) ; `OSMO_FW_SIM_CFG` pour une autre.
4. L'ancien lanceur (`scripts/magnetite-c139.sh`, sans DSP) n'a jamais de réseau avec une BTS
   classique : ne plus s'en servir depuis la fenêtre.

**Firmware seul et banc sur les mêmes cœurs.** Le firmware seul héritait du temps réel (FIFO) sur
les cœurs réservés au DSP et au QEMU du banc : le mobile du banc perdait la cellule. Il tourne
maintenant sans temps réel sur un cœur du groupe réseau (`OSMO_FW_CPUS` pour choisir).

**« TOA AVG is not 16 qbits (got 20) » / « BURST ID 2!=1 ».** Marge du burst normal dans sa fenêtre
(`CALYPSO_BSP_NB_MARGE`) : 3 → la ROM mesure TOA 5 (20 qbits), le L1 osmocom corrige sans fin ;
2 → TOA 4 (16 qbits), plus de message. Les « BURST ID 2!=1 » vus ensuite ne viennent pas de la
marge : mesuré à 0 avec la marge à 2 quand aucun firmware seul ne tourne ; ils sont apparus avec
des firmwares seuls en plus sur la machine (charge). À revoir si ça revient.

**osmo-gtk.** Le contenu est dans une zone défilante : la fenêtre n'a plus de taille minimale
(1600 × 810 avant), donc le bouton « agrandir » marche sur un écran petit ou mis à l'échelle.

**« DSP Error Status: 8 » sur un firmware seul (rssi).** 8 = `DMA_PROG` : la file des demandes DMA de
la ROM déborde parce qu'aucun échantillon n'arrive. Ce n'est pas un défaut du cœur : l'instance ne
reçoit pas le descendant. Avec une BTS classique seuls les ports de `PONT_DSP_COPIES` sont servis
(6762 = instance 4, 6790 = page FFT, 6782 = instance 6) ; une autre instance (13…), ou le pont en
cours de redémarrage, donne une erreur 8 par mesure. Vérifié : même résultat avec le profil du cœur
de la veille.

**Firmware seul en retard depuis le matin.** Le passage à un seul cœur sans temps réel (pour ne
plus gêner le banc) faisait partager un cpu à `c54x_exe` (50 %) et QEMU (75 %) : « ARM l1_sync still
not finished after 256 waits », BCCH verrouillé/déverrouillé, IMM ASS ratés par Magnetite, rssi
synchronisé sans MCC/MNC/LAC. Le DSP est maintenant épinglé sur l'autre cœur de la paire du cœur de
réseau (`OSMO_FW_CPU_DSP`). Chargement du firmware vérifié ; l'effet sur la synchro et sur
l'inscription de Magnetite reste à constater.

**Magnetite seul : inscrit (15:39:55, TMSI alloué, LAC 1 / cell 6007).** Ce qui manquait après l'IMM ASS :
le retard. La BTS classique tourne en temps réel et son horloge est asservie au mobile du banc, pas à ce
téléphone ; pendant le démarrage du firmware TI (resets du DSP, « ARM l1_sync still not finished after
256 waits ») l'instance prend 340 trames de retard (1,6 s, lu dans `calypso_horloge`) et, le flux étant
joué en continu trame par trame, ne les rattrape jamais. Ses bursts montants étaient donc datés dans le
passé et jetés par la BTS : IMM ASS accepté, 20 s de bursts SDCCH, aucun SABM vu, « lchan allocation
failed … rll_ready=no » au BSC. `run.sh` n'active le rattrapage (`CALYPSO_BSP_RATTRAPE`) qu'avec air.py ;
`tools/osmo-firmware-seul.sh` le pose maintenant pour une image flash derrière la BTS classique, avec
`MS_MAGNETITE=1` (TS0 intact jusqu'au mode dédié, tout le créneau SDCCH/8 ensuite). Reste : l'instance
retombe en retard d'une trentaine de trames toutes les quelques secondes (32 rattrapages en 170 s), et
le premier LOCATION UPDATING de l'essai a été rejeté avant celui qui passe.

**Magnetite seul : le « forbidden » une fois sur deux.** Capture A + Abis et écoute de l'anneau montant de
l'instance (blocs déchiffrés hors ligne avec le Kc recalculé du RAND) : le téléphone répétait sa dernière
trame I (AUTHENTICATION RESPONSE, CIPHERING MODE COMPLETE ou TMSI REALLOCATION COMPLETE selon l'essai)
sans jamais recevoir d'acquittement, puis le MSC rejetait. Cause : le L1 TI surveille les voisines depuis
le canal dédié (FB51/SB51, une tâche FB entre deux blocs SDCCH) ; `montant.c` prenait toute tâche FB pour
une recherche de synchro et rendait TS0 au mobile, descendant coupé. Tant que des tâches montantes sont
vues, le canal est gardé (`MONTANT_TI_FB_LIBERE=1` : ancien comportement). Résultat : 3 inscriptions sur
3 en A5/1, un seul IMM ASS, DISC propre. La seconde chance SCH (`CALYPSO_BSP_SB_DOUBLE`) est coupée pour
`MS_MAGNETITE` (BCCH verrouillé 0 fois avec, 6 et 17 fois sans, sur 150 s).

**Magnetite seul : appel entrant.** État : paging, authentification, chiffrement, SETUP, CALL CONFIRMED,
ASSIGNMENT COMMAND passent ; en A5/0 l'ASSIGNMENT COMPLETE puis l'ALERTING arrivent (2 essais de suite) ;
en A5/1 l'ASSIGNMENT COMPLETE est arrivé une fois, le plus souvent Assignment Failure. Corrigé :
- créneau du TCH : la fenêtre TPU ne le donne pas avec le L1 TI (TS6 lu pour un TCH sur TS3). `montant.c`
  lit l'ASSIGNMENT COMMAND dans `a_cd`, là où la ROM le livre déchiffré (`MONTANT_TI_ASS=0` pour couper) ;
- montant : le pont relaie les bursts de l'annexe sur le créneau que son BSP sert (`calypso_bsp_dedie`),
  plus seulement celui de l'IMM ASS ;
- vocodeur ROM et port voix coupés pour une image flash seule (`CALYPSO_TI_VOCODEUR_OFF=1`,
  `CALYPSO_VSP=0`) : le vocodeur consommait tout le budget d'instructions, 40 ms par trame ;
- plus aucun saut de rattrapage en mode dédié pour le firmware TI : son L1 ne se recale pas sur un canal
  dédié, après un saut de 150 trames `a_a5fn` valait 141748 pour le burst 141898.
Reste : sur le TCH le DSP émulé tourne à environ 60 % du temps réel même sans vocodeur (≈ 80 000
instructions par trame contre 11 000 au repos), le retard croît de ~80 trames/s ; le téléphone rate
parfois le paging ; l'écran ne montre pas l'appel entrant (pas de décroché au clavier). Pistes écartées :
verrou de l'IRQ trame (ILR est déjà en front, sans effet) ; arrêt réel du vcpu quand le firmware coupe
l'horloge ARM (QEMU de 100 % à 8 %, mais plus d'inscription : IMM ASS reçu, jamais de mode dédié).
`CALYPSO_PONT_ATTENTE_TRACE=<n>` trace les attentes de l1_sync de n essais ou plus.

**rssi : « Sync » une fois sur deux, puis pas de MCC/MNC/LAC (corrigé).** Mesuré avec six appuis sur
OK : 3/6. Cause : le firmware osmocom place sa fenêtre SB à partir de la FB (`prim_fbsb.c`, `toa - 23`
appliqué deux fois) ; le TOA de la ROM, 7 trames + 5 bits, devient 6 trames + 1209 bits, soit un
décalage de 4836 qbits que le banc n'applique pas au burst : une fois sur deux la fenêtre s'ouvre sur
la trame FCCH, une trame avant le SCH, et tous les SB de l'essai échouent. Les réglages « canned »
(`PONT_CAN_SB_TOA`…) n'y changent rien et restent vides. Correction, sans rien forger (c'est toujours
la ROM qui démodule et décode) : qosmo `calypso_bsp.c`, la « seconde chance » (le SCH qui suit le FCCH
est livré dans cette fenêtre) est active pendant la première synchro, avant le verrou BCCH
(`CALYPSO_BSP_SB_DOUBLE` : 0 jamais, 1 toujours) ; et `tools/osmo-firmware-seul.sh` pose
`CALYPSO_BSP_STREAM=1` pour tout firmware derrière la BTS classique. Résultat : 6/6, l'écran affiche
BSIC 0/7, MCC 1, MNC 01, LAC 0001, cell id 1777. Banc revérifié (`banc-max.sh --dsp` : SMS, USSD, appel, voix).

**IC-gtk : les vrais échanges du firmware avec les puces (2026-12-03).** La page Puces animait un train
dès qu'un registre lu toutes les 100 ms avait changé : une animation, pas ce que le firmware fait. Le
greffon TCG `busring` (qosmo/tools/qosmo-tbring/busring.c, chargé par run.sh, `BUS_RING=0` pour le
couper) enregistre chaque lecture ou écriture de l'ARM dans l'espace des périphériques (≥ 0xFFD00000) :
instant, PC, adresse, valeur, largeur, sens, dans l'anneau `/dev/shm/calypso_bus` (32 octets par accès,
~30 000 accès/s) ; l'instruction (octets, désassemblés par objdump faute de capstone dans QEMU) dans
`calypso_bus.asm`. Une boucle qui répète le même accès en moins de 5 ms ne fait qu'un enregistrement
(compteur `repeats`). IC-gtk dessine chaque accès sur le fil entre l'ARM et la puce adressée, liste les
messages (temps, PC, instruction, registre, valeur), et un clic sur un train ou une ligne montre
l'instruction et le chronogramme. Déduits de l'accès, selon la puce : le mot série TSP (MOVE TX_n,
CTRL1, CTRL2 dans la RAM du TPU) vers le TRF6151, le caractère UART (start, 8 bits, stop), l'octet I2C
de l'écran. Limites : seul le côté ARM est journalisé (le DSP tourne dans c54x_exe, pas dans QEMU) ;
sur le bus parallèle les valeurs et l'ordre sont ceux de l'accès, les durées ne sont pas à l'échelle ;
le mot TSP est montré à l'écriture de l'instruction TPU, pas à l'instant où le TPU le joue. Vérifié avec
le journal actif : sync rssi 4/4, banc-max --dsp 16/16.

**Magnetite dans l'instance 2 : pas de réseau (2026-12-03, soir).** L'onglet Firmware propose les
instances 2 à 6, mais le pont de la BTS classique ne servait que la 4 : copie du descendant vers 6762
(et 6782, 6790), montant lu dans le seul anneau `/dev/shm/calypso4/calypso_tx_rom`. Dans l'instance 2
(BSP udp 6712) le DSP ne recevait aucun burst (`[apm-bilan] PM <- burst 0`) : « Searching » sans fin.
Vérifié sans toucher au pont, en relayant sa copie 6762 vers 6712 : FB, SCH, BCCH, puis 34 RACH — restés
sans réponse, l'anneau de l'instance 2 n'étant pas lu. Corrigé : `pont/pont_dsp.py` sert chaque instance
de `PONT_INSTANCES` (défaut `2 3 4 5 6`), port BSP `6702 + 10 × (N − 1) + 30 si N ≥ 3` et anneau
`/dev/shm/calypsoN/calypso_tx_rom` ; `PONT_DSP_COPIES` / `PONT_UL_ANNEXES` remplacent toujours chaque
liste. Le pont lit ces réglages au démarrage : relancer le banc. Second défaut : `run.sh --stop` de
l'instance 1 arrête aussi les instances 2 (mobile sur l'air) et 3 (téléphone du TS1), donc relancer le
banc tuait le firmware seul qui s'y trouvait. `osmo-firmware-seul.sh` pose la marque
`$RUNDIR/firmware-seul` ; `run.sh` épargne alors l'instance, sauf si elle tourne sur air.py ;
`osmo-ms-ajouter.sh` et le lancement du téléphone du TS1 retirent la marque. Un firmware lancé banc
arrêté part sur air.py (`AIR=1`) : le lancer une fois le banc en marche. Non essayé : l'inscription
complète depuis l'instance 2 avec le nouveau pont ; un mobile osmocom de l'onglet Mobile derrière la BTS
classique (toujours limité à l'écoute en instance 4 par `osmo-ms-ajouter.sh`).

**Magnetite : « LU accept, puis perdu » (2026-12-03, soir).** Trois choses distinctes :
1. Après la libération du canal, `calypso_bsp.c` déverrouillait un calage juste (« no BCCH read for 1506
   frames » : la phase dédiée de 7 s comptait comme du temps sans BCCH), puis `bsp_ccch_calage` prenait
   la fenêtre que le L1 TI ouvre sur la trame SCH devant le bloc (p51 11 avant 12..15) pour un bloc en
   avance : offset +1, cellule perdue. Corrigé (`CALYPSO_BSP_BCCH_GARDE_DEDIE=0`, `CALYPSO_BSP_CCCH_SCH=0`
   pour revenir) ; c'est `c54x_exe` qui compile ce fichier (`make` dans c54x_exe), pas QEMU.
2. Le DSP de l'instance (sans temps réel) était épinglé sur le cpu 5, où tournent deux fils FIFO du
   pont : phase DSP 3 ms en moyenne, trame 5,2 ms, un rattrapage de 29 trames toutes les 6 s. Sur le
   dernier cpu de la paire du cœur de réseau (7) : phase DSP 0,10 ms, trame 4,62–4,66 ms, 1 rattrapage en
   30 s. Défaut de `osmo-firmware-seul.sh` changé.
3. Reste : l'instance tourne encore ~0,7 % sous le temps réel ; à chaque rattrapage (+29 trames) le L1 TI
   perd la cellule et la retrouve seul quelques secondes après (BCCH reverrouillé à l'offset +29). Pas
   corrigé.
Écran blanc au démarrage : la flash de travail (`/tmp/c54x-pont4/flash.img`, gardée entre deux lancements)
après un arrêt en pleine écriture ; recréée depuis l'image (`FLASH_RESET=1`), le firmware redémarre.
Hypothèse seulement : la copie fautive est gardée (`flash.img.ecran-blanc`), pas analysée.

**IC-gtk : la carte SIM.** Les accès s'arrêtaient à l'interface SIM. Un octet écrit dans DTX part vers la
carte, un octet lu dans DRX en vient (caractère ISO 7816 sur le fil `sim_carte`) ; registres SIM nommés.
Seul un firmware qui pilote la SIM en produit (Magnetite) ; le mobile osmocom du banc n'y touche pas.

**Magnetite seul : appel entrant en A5/1 (2026-12-03, 19:32).** Appel de 100101 vers 100102 : SETUP 19:32:25,
`Assignment Complete` 19:32:30 (TCH sur TS3, bursts montants de l'annexe relayés sur TS3), canal libéré à
19:32:45. Pendant le TCH l'instance tourne à 7,9 ms par trame pour 4,615 (limite déjà notée : DSP émulé à
~60 % du temps réel sur un TCH). Un seul essai.

**Magnetite : « décroché » après l'appel (2026-12-03, 19:32).** Pas seulement de la lenteur : le DSP émulé
part dans la mémoire vide pendant le TCH et finit bloqué. Journal de l'essai (`/tmp/c54x-pont4`) :
`[trou-prog]` à l'instruction 85 281 732 — PROM0 `0xbc3b` (`MVDM 0x4367,AR1 ; LD *AR1+,A ; BC ; MVMD ;
CALA A`) appelle A = `0x4183`, de la RAM vide, et le PC glisse dans les zéros ; puis écritures folles
(`[garde-3d89]`, `[etat-tch] 3fba -> 1500`, `-> 30490`), `[imr0] IMR -> 0`, et à la fin de l'appel un
remplissage de toute la RAM par `0x0013` depuis le PDROM `0xff67` (SP, XPC, API RAM compris). Ensuite le DSP
consomme tout son budget à chaque trame (`insn=1481666 busy`) : 105 ms par trame, 588 rattrapages, téléphone
perdu jusqu'au relancement. La liste de tâches du TCH (pointeur en `0x4367`, sondes `[liste-tache]`,
`[base-tch]`) pointe hors de la ROM : cause non trouvée. À revoir : le « vocodeur qui consomme tout le
budget » de l'après-midi avait le même symptôme (budget plein) et pouvait être ce même emballement.
Pendant l'appel, avant le blocage : 7,9 ms par trame, dont 6,3 ms à attendre le `l1_sync` de l'ARM.

**Vocodeur d'une MS sur QEMU : ROM ou gapk.** `osmo-ms-ajouter.sh lancer X APP L1 [rom|gapk]` et
`changer N APP [rom|gapk]` ; gapk = `BANC_VOCODEUR=hote CALYPSO_VSP=0 PONT_UL_RAW_TCH=0`. Liste « Vocodeur »
dans les onglets Mobile et Couche 2/3 (active pour un mobile sur QEMU). Pas essayé en appel.

**Magnetite : les deux `PONT_RESET` dans la même trame (2026-12-03, 20 h).** Ce n'est pas l'émulation :
le firmware relâche deux fois le reset du DSP. Point d'arrêt en écriture sur `CNTL_RST` (`0xFFFFFD04`),
même suite aux fn 74420 et 78150 : bit 1 mis (`0x19d478`, appelé de `0x161aae`), relâché (`0x19d79a`,
appelé du code en RAM `0x814720`), remis (`0x19d494`, de `0x814726`), relâché (`0x19d484`, de `0x81472c`).
Le premier relâchement est annulé aussitôt par le second reset ; `c54x_exe` redémarre donc sa ROM deux
fois de suite (« RESET #n » et « #n+1 » au même fn). Chaque reset est suivi d'une trame bloquée
(« ARM l1_sync still not finished after 256 waits », puis 8192) : c'est ce blocage qui coûte, pas le
doublon. Non corrigé.

**Le pont est la graine, l'air le multiplexeur (2026-12-03).** `pont/graine.py` : une prise udp 6791
par où le pont donne chaque burst de la BTS et reçoit le montant des autres instances.
`pont/air.py --graine 6791` (lancé par le pont DSP, `PONT_AIR=0` pour le lancer à la main) sert les
instances de `PONT_INSTANCES` : descendant vers leur BSP, anneau `calypso_tx_rom` lu, IMMEDIATE
ASSIGNMENT et créneau dédié suivis par instance. Les deux se répondent (`AIR1?` / `PNT1!`) et
survivent au redémarrage de l'autre. Le multiplex sort du pont (`PONT_UL_ANNEXES` n'existe plus,
`PONT_DSP_COPIES` ne garde que les copies brutes, 6790). L'ancien relais entre deux Calypsos
(`--a-ring … --b-ring …`, `AIR=1`) est gardé dans le même fichier. Essai hors banc : `python3
pont/tests_air.py`, 11 points sur 11. Pas essayé sur le banc (il tournait) : suite dans
`doc/TODO-air-pont.md`.

**Démultiplexeur à l'entrée du pont (2026-12-03).** `pont/demux.py` : huit voies, TS0 à TS7, nommées
par le `phys_chan_config` (TS0 `CCCH+SDCCH4`, `SDCCH8`, `TCH/F`…). Le descendant de la BTS est trié par
voie vers ses sorties (`bsp`, `copies`, `graine`, puis les fonctions du pont : `sch`, `signalisation`,
`tch`, raccordées par `Downlink.raccorder` selon le canal) ; le montant (mobile du banc, instances de
l'air nommées par `AIR1N`) y prend sa trame : un burst par (voie, fn), le second est jeté et compté
(`PONT_DEMUX_ARBITRE=0` pour le laisser passer). Essais hors banc seulement (`pont/tests_air.py`,
15 sur 15) ; pas essayé sur le banc.

**Firmware seul : une identité par instance.** Magnetite prenait toujours la SIM de la MS#2 : deux
instances = deux fois l'abonné 001010001000002. `osmo-firmware-seul.sh` donne à l'instance N l'IMSI
`…00000N` et son Ki du plan (`/run/osmo-ms/sim-fw-N.cfg`) et crée l'abonné au HLR ; abonnés 3 à 6
créés (100103 à 100106). Pris en compte au prochain lancement du firmware.

**Magnetite, appel entrant : saut du DSP en `0x4183` (essai du 3 décembre, 19:32).** Chaîne relue
dans la ROM : l'IT de trame met la tâche TCH `0xbc27` en file (`0xb91d`, file `0xaa9f`) et pose les
bases du répartiteur (`0x4366`, `0x4367`) ; le répartiteur `0xbc2c` les laisse en fin de liste. Deux
IT de trame à 2 901 instructions d'écart (le plus court ailleurs : 50 585) ⇒ deux répartitions pour
une base : `0xdf04 + 12×2 + 7 = 0xdf23` → DROM `0xf140` → PDROM `0x4183`, `CALA` en RAM vide, puis
écritures folles et budget plein. Garde ajoutée dans `c54x_exe/src/pont.c` (`[fenetre-pendante]`,
`PONT_TCH_FENETRE_PENDANTE=0` pour la couper) : sur le TCH, si la fenêtre NB de la trame précédente
est encore armée à l'IT de trame, un effacement y est déposé et le DSP finit cette trame avant l'IT.
**Essayée à 22:18 (instance 4, appel vers le 600) : coupée par défaut** (`PONT_TCH_FENETRE_PENDANTE=1`
pour la remettre). Elle s'est déclenchée sur des trames consécutives d'un début de TCH sain (fenêtre
encore armée après l'effacement) : c'est un cas normal, pas la panne. Sur cet appel le DSP a cessé
d'exécuter vers la trame 16600 (0 instruction par trame, `d_fn` figé, pas de saut), T313 au MSC. Journal copié dans `~/claude-science/essai-20261203-1932/`.

**`[chrono]` : « after DONE » est du temps du `c54x_exe`, pas de l'ARM.** `qemu` et `go` sont les
attentes de l'ARM. Sur le TCH : 6,33 ms après le DONE, ARM à 0,9 ms. Le DSP y exécute ~38 000
instructions par trame en moyenne (20,6 M entre les trames 8870 et 9414), et le cœur tourne à
~14 M instructions/s (budget plein de 1 481 666 en 104 ms).

**Deux firmwares seuls sur le même cœur ne s'inscrivent pas.** `osmo-firmware-seul.sh` met tout
firmware seul sur la paire 6,7 (un cœur physique). Avec les instances 2 et 4 ensemble, la 4 prenait
31 trames de retard sur la BTS et ratait ses assignations (« Searching ») ; seule, elle s'inscrit
en une minute. Magnetite n'a pas la voix par réglage : `CALYPSO_TI_VOCODEUR_OFF=1`, `CALYPSO_VSP=0`.

**Magnetite figé (clavier mort, DSP sans IT de trame) : attente de `DSP_EN`.** Le L1 de TI fait
`TPU_CTRL |= 0x10; while (!(TPU_CTRL & 0x10));` (RAM `0x8125da`). Le TICK de QEMU consommait le
bit entre l'écriture et la relecture : boucle sans fin, IT ouvertes (les trames continuent, plus
aucune tâche : clavier, SIM, écran), et plus jamais de `DSP_EN`, donc DSP à 0 instruction par
trame et `d_fn` figé — l'arrêt du TCH de 22:18 une seconde après l'assignation, et le clavier
mort de 22:40 (PC=`0x8125e4` à chaque relevé, `TPU_CTRL=0x0400`). `calypso_trx.c` : un `DSP_EN`
consommé avant relecture est montré une fois à la lecture suivante (`CALYPSO_TPU_DSP_EN_RELU=1`,
posé par `osmo-firmware-seul.sh` pour Magnetite ; ligne `[tpu]` dans `qemu.log`). Compilé, pas
encore essayé.
