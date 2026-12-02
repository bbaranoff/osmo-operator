# osmo-operator : démarrage natif, services de l'ISO et authentification

Relevé du 2026-12-02 (`main`, après `ea3d1e2`), fait en lisant le code, sans
banc lancé. Dépôts lus : `osmo-operator`, `/opt/GSM/qosmo` (run.sh,
run_modules), `/opt/GSM/c54x_exe` (banc DSP), `/opt/GSM/osmo-egprs-web`
(dashboard) et `/opt/GSM/osmo-hlr` (VTY).

> **Ce banc est un labo, pas un réseau de production.** Côté GSM,
> l'authentification est faible exprès : Ki publics, RAND fixe, abonnés créés
> à la demande, VTY sans mot de passe, secrets de démo. La section 4 la décrit
> comme un fonctionnement voulu.
> Les **points d'attention** (section 6) ne portent que sur ce qui sort du
> banc : la machine hôte, le LAN réel, et les appels sortants vers le réseau
> téléphonique public (RTC).

---

## 1. La chaîne de démarrage natif

```
start-native.sh (= start.sh)
 ├─ --ms-only X        → tools/osmo-ms-ajouter.sh (un MS de plus, rien d'autre)
 ├─ --configure        → menu Kconfig (kconfig/start) → osmo-db.py globals-depuis-config → --config
 ├─ --config[=F]       → tools/start-config.sh --args → ré-exec avec les options du menu
 ├─ --docker           → launch/start-docker.sh
 ├─ --lora [1|2]       → network/setup-lora-link.sh / setup-lora-payload.sh (voix RF ou ancien plan IP)
 ├─ --hr / --lora      → tools/osmo-hr-transcodeur.py (127.0.0.1:5062, PID /run/osmo-hr-transcodeur.pid)
 └─ sinon              → source startup_scripts/01..15-*.sh (même shell)
       └─ 14-demarrage : bash /opt/GSM/qosmo/run.sh --skip qemu,pty,osmocon,l2 --no-attach
                         puis exec /opt/GSM/c54x_exe/run.sh (MODE=dsp)
```

Valeurs par défaut : `DSP_MODE=1`, `MULTITHREADING=1`, `NO_SIDECAR=1`,
`PROFILE=faketrx-qemu` et `ENCRYPTION="a5 1"`. Le chemin DSP passe la main par
`exec` et n'atteint donc jamais `15-fin.sh`.

### 1.1 startup_scripts (tous supposent root)

| Script | Rôle | Ce qu'il écrit ou lance |
|---|---|---|
| 01-defauts-options | Défauts, analyse des options, `detect_node_id` (env → `/etc/osmo-role` → table WAN) | Source `/etc/osmocom/coeur.env` |
| 02-noeud-couleurs | `NODE_ID`, `HUB_IP` (lu dans `asp-to-inter` de `osmo-stp.cfg`), `killall_python` | — |
| 03-affichage | Affichage, `osmo-db.py sync` + `coherence`, source `globals.conf` | — |
| 04-environnement | `environment/load.env`, `RUN_DIR=/run/osmo-direct` | — |
| 05-run-sh | Résout `RUN_SH` et `BANC_DSP`, retire les modules side-car | `/opt/log/banc` → logs |
| 06-banc-dsp-menu | Arrêt du DSP, menu whiptail, `generate_mobile_cfg`, plan MCC/MNC/ARFCN | Avec `RAND` : drop-ins `/run/systemd/system/osmo-{hlr,msc}.service.d/rand.conf` + redémarrage des deux |
| 07-plan-mobile | Affichage | — |
| 08-mobile-ms1 | `mobile.cfg` du MS#1 (VTY 4247, `/tmp/osmocom_l2`, SAP `/tmp/osmocom_sap`) | `/root/.osmocom/bb/mobile.cfg` |
| 09-mobile-cfg-tmux | cfg MS#1/MS#2, pont.py (gr-gsm seulement), `RUN_ARGS` | `/run/osmo-banc/*`, `systemctl set-environment` |
| 10-identite-noeud | Actions qui ne démarrent pas le banc (list/status/genconf/stop), identité du nœud | — |
| 11-regen-configs | Seulement avec `--regen` / `OSMO_CONFIGURE` : sauvegarde puis réécrit `/etc/osmocom` et `/etc/asterisk` (lib/gabarits.sh) | Sinon `NO_GABARITS=1` |
| 12-pcap-softsim | `set-node-id.sh` (identité SS7), WAN (`setup-wan-mesh.sh`, hub inter-STP), `local-ip` du STP | `/usr/local/bin/tcpdump` (wrapper en anneau) |
| 13-adresses | Arrête l'ancien banc ; `pcu-socket.sh`, `apn-nat.sh` (MASQUERADE 176.16.32.0/24, ip_forward=1), `osmo-ip-plan.sh --apply` (192.168.x.1/.10 /32 sur la carte qui sort vers Internet) ; redémarre egprs-web ; oFono/phonesim/RIL ; `--sap` | `/etc/asterisk/manager.d/osmo.conf`, `/etc/ofono/phonesim.conf`, `/etc/osmocom/mynode<N>.conf` |
| 13-flotte | `scripts/ms-flotte.sh start` si `FLOTTE_*` > 0 | — |
| 13-isolation | `Nice=-5` (drop-ins), `c54x_exe/isoler.sh on`, puis `adopter` | `/run/systemd/system/*.d/50-banc-nice.conf` |
| 14-demarrage | `MODE=dsp PONT=1`, `perf.sh`, met à jour `mobile_pont.cfg` (ARFCN, imsi/ki), `audio_start`, run.sh, puis `exec` du banc DSP | — |
| 15-fin | Mode gr-gsm seulement : `exec run.sh` | — |

### 1.2 /opt/GSM/qosmo/run.sh (moteur de modules)

Chaque module passe par : `ENABLED_IF` → dépendances → `status` / `check` /
`start` / `wait`. Les démons sont lancés par `core_svc_start` :
`systemctl start` si l'unité existe, sinon `setsid <bin> -c /etc/osmocom/<x>.cfg`.

| Module | Démon | Écoute |
|---|---|---|
| 10-stp | osmo-stp | VTY 4239 ; M3UA SCTP 2905 (127.0.0.1 + .2) ; client inter-STP 2908 |
| 11-hlr | osmo-hlr (`/var/lib/osmocom/hlr.db`) | VTY 4258 ; GSUP 127.0.0.2:4222 |
| 12-mgw | osmo-mgw | VTY 4243 ; MGCP 127.0.0.1:2427 ; RTP 4002-16001 |
| 13-msc | osmo-msc | VTY 4254 ; ASP 2906 → 2905 ; MNCC `/tmp/msc_mncc` ; SMPP 2775 |
| 14-bsc | osmo-bsc | VTY 4242 ; Abis OML 3002 / RSL 3003 (pas d'`ipa bind`) |
| 15/16 apn0, ggsn | osmo-ggsn | VTY 4260 ; GTP 2123/2152 sur **192.168.2.10** |
| 17-sgsn | osmo-sgsn | VTY 4245 ; NS **192.168.2.10:23000** |
| 18-pcu | osmo-pcu | VTY 4240 ; `/tmp/pcu_bts` (777) |
| 19-asterisk | asterisk (`setsid`, pas systemd) | pjsip **0.0.0.0:5060** ; AMI 127.0.0.1:5038 |
| 20-sip-connector | osmo-sip-connector | 127.0.0.1:5061 → 5060 |
| 21-abonnes-hlr | — | provisionne IMSI/MSISDN/Ki par la VTY 4258 |
| 22-smsc | proto-smsc-daemon + sms-interop-relay.py | `/tmp/sendmt_socket` ; relais **0.0.0.0:7890** |
| 25-audio | gapk / PulseAudio | session tmux `gapk` |
| 44-gdb-telnet | gdb-telnet.py | 127.0.0.1:44444 |
| 60-bts | osmo-bts-trx (gardien-bts, `chrt -r 1`) | VTY 4241 ; TRX 127.0.0.1:5700-5702 |
| 75-gsmtap | tcpdump udp/4729 | `$RUN_DIR/captures/*.pcap` |
| 35/80-tmux/panes | tmux `calypso` (`-S /tmp/osmocom_tmux`) | — |

En mode DSP, les modules qemu, pty, osmocon et l2 ne tournent pas : c'est
c54x_exe qui les fournit. Les modules side-car (58-71) ne tournent pas non
plus, puisque `NO_SIDECAR=1`.

### 1.3 /opt/GSM/c54x_exe/run.sh (banc DSP, `RUNDIR=/tmp/c54x-pont`)

1. `c54x_exe --arm /tmp/calypso_dsp.sock`, avec la mémoire partagée
   `/dev/shm/calypso_api_ram` (0666). Le socket BSP UDP 6702 écoute sur
   **0.0.0.0**, sauf si `CALYPSO_BSP_BIND_LOOPBACK=1` est posé.
2. `qemu-system-arm -M calypso` (gdb sur tcp:127.0.0.1:1234, moniteur unix)
   et gdb-telnet 44444.
3. `osmocon -m romload … -s /tmp/osmocom_l2`.
4. `mobile -c mobile_pont_rom.cfg` (VTY 127.0.0.1:4247), ou `transceiver`
   avec `OSMO_TRX=1`.
5. `pont/pont_dsp.py` (TRXD 5700-5702 sur 127.0.0.1 → udp 6702), plus
   `vsp_audio`.

Une instance autre que 1 se relance sous `unshare -m`, avec son propre
`/dev/shm/calypso<N>` et des ports décalés de +N.

---

## 2. Les services offerts par l'ISO (unités du projet)

Le preset `services/80-osmo-operator.preset` désactive au boot tout ce qui
fait tourner un élément réseau. Ne démarrent seuls que les consoles web,
l'audio et le stockage. Source : `iso_modules/82-services.sh`.

| Unité | Rôle | Écoute | Auth | Au boot (ISO nœud) |
|---|---|---|---|---|
| osmo-egprs-web | Dashboard opérateur : VTY, captures, audio, `/api/conf` | **0.0.0.0:8080** + TLS :80 (cert auto-signé par machine) | **aucune** ; écriture limitée aux IP de la machine | **activé** |
| open5gs-webui | Console des abonnés 4G | **0.0.0.0:8999** | login amont `admin` / `1423` (jamais changé) | **activé** (si construit) |
| osmo-fft-web | Spectres MS/BTS en direct | **0.0.0.0:8081** | aucune (lecture seule) | **activé** |
| osmo-reglages | Page de réglages, console VTY, `globals.conf` | 127.0.0.1:8090 | aucune | **activé** |
| osmo-banc-bouton | Marche/arrêt du banc 2G pour le téléphone (VM pmOS) | 127.0.0.1:8095 (→ 10.0.2.100:80 dans la VM) | aucune, une unité fixe | **activé** |
| osmo-pulse | PulseAudio système (`gsm_audio`, `gsm_mic`) | `/var/run/pulse/native`, `auth-anonymous=1` | aucune | activé |
| osmo-inscription | Inscription des téléphones : invitation → compte SIP | **0.0.0.0:8088** (HTTP clair) | code d'invitation (16 car., ~79 bits) ; `/banc/*` par user + mot de passe SIP ; `/admin/*` sur 127.0.0.1 seulement | **installé, non activé** depuis `ea3d1e2` ; démarré par osmo-gtk |
| osmo-banc | Le banc GSM autonome (`start.sh --no-attach`, tmux `calypso`) | voir §1 | — | installé, non activé (`OSMO_ISO_BANC=1` pour l'activer) |
| osmo-multi | Multi-opérateur (natif + conteneurs + inter-STP) | — | — | installé, non activé |
| osmo-lte | 4G : Open5GS + srsENB + srsUE (ZeroMQ) | — | — | installé, non activé |
| osmo-egprs-dsp | Cellule EGPRS + modem GPRS sur le banc DSP | — | — | à la demande |
| osmo-dsp-rom-max | Workflow « la ROM fait le maximum » | — | — | à la demande |
| osmo-bts-trx | BTS TRX seule | — | — | à la demande |
| osmo-supplements | Suppléments choisis dans l'installeur (premier boot) | — | — | si quelque chose est coché |
| osmo-egprs-web-install | Installe et rafraîchit le dashboard et son certificat TLS | — | — | oneshot |
| osmo-interstp | Hub SS7 du WAN (PC 0.0.0) | SCTP **2908** | aucune (`dynamic-permitted`) | **activé sur l'ISO interstp seulement** |
| osmo-empreinte / -fond | Contrôle d'intégrité du disque `/` (SHA-256) | — | — | installé « sécurisé » |
| osmo-diffs / -init | Boîte noire (diffs chiffrés en age, chaîne ancrée dans le TPM) | — | phrase propre à la boîte | installé « sécurisé » |
| osmo-point (.timer) | Point de contrôle de la session toutes les 10 min | — | clé publique | installé « sécurisé » |
| osmo-garde | Garde une copie des montages de `/home` (namespace privé) | — | — | installé « sécurisé » |
| osmo-fin-session | À l'arrêt : la phrase de `/home` enregistre la session, sinon tout est effacé | — | phrase LUKS | installé « sécurisé » |
| osmo-zram | Swap compressé en RAM | — | — | activé |

Les unités écrites directement par les iso_modules ont un rôle d'entretien :

- 81 : plan IP sur la carte qui sort vers Internet, mise à jour des dépôts
  embarqués, lanceur qosmo ;
- 83 : docker hors overlayfs, rotation et purge des journaux ;
- 84 : GDM kiosque, pmOS plein écran ;
- 85 : fonds d'écran.

---

## 3. Mécanismes d'authentification : la machine hôte

### 3.1 Disque et démarrage (option « sécurisé », TPM 2.0 requis)

- **LUKS2 sur `/home`** seulement (argon2id). `/`, la boîte noire et le swap
  restent en clair. Le swap est chiffré avec une clé aléatoire à chaque boot.
- **unlock-home** demande la phrase sur la console (3 essais, 60 s).
  Entrée, une erreur ou l'expiration ouvrent une **session root « invité »**
  en RAM. Après une alerte d'intégrité, il n'y a plus de session invité : il
  faut taper `OUI` puis la phrase, sinon la machine s'éteint.
- **Racine en lecture seule** (overlayroot). À l'arrêt,
  `osmo-racine-live fin` vérifie la phrase (`cryptsetup --test-passphrase`) :
  la session est écrite si la phrase est donnée, effacée sinon.
- **Boîte noire** :
  - chiffrement age vers une clé publique ; la clé privée est chiffrée avec
    une phrase propre à la boîte, distincte de celle de `/home` ;
  - fichiers `chattr +i`, chaîne SHA-256 dont la tête est dans le TPM
    (NV 0x1800A51) ;
  - verrou `flock` ;
  - copie distante par ssh, `command=` forcé, en ajout seulement.
- **Empreinte du disque** :
  - clé de signature Ed25519 dans `/home`, chiffrée en scrypt ;
  - clé publique ancrée dans le TPM (NV 0x1800A50) ;
  - auth « owner » du TPM dérivée de la phrase (PBKDF2, 300 000 tours). Cette
    hiérarchie n'a pas de verrou anti-dictionnaire ; c'est documenté dans
    wiki/Poste-securise.md.
- **Measured boot** : les PCR 0/2/4/7/8/9/13 scellent un secret TOTP ou une
  phrase, derrière un PIN vérifié par le TPM.
- **Secure Boot** : shim et noyau signés Microsoft/Canonical, rien n'est signé
  localement, et l'initramfs n'est pas vérifié (d'où le measured boot). Le mot
  de passe d'enrôlement MOK NVIDIA vaut `osmo-operator` par défaut.
- **Outils** : `osmo-secrets` change la preuve TPM, la phrase de `/home` ou la
  phrase de la boîte. `osmo-reenroler` refait le scellement.
- **Clé de secours** : chaîne Ubuntu signée + initramfs Alpine, sans réseau
  (pilotes retirés). L'entrée `s` ouvre un shell root sans mot de passe, ce
  qui est voulu pour une clé hors ligne.
- **GRUB** : pas de mot de passe. Une ligne noyau modifiée n'est détectée que
  si le measured boot est actif.

### 3.2 Comptes

| Compte | Mot de passe | Où | Remarque |
|---|---|---|---|
| root (live) | `osmo` | 84-comptes.sh | autologin tty1/ttyS0/ttyAMA0 + GDM ; Calamares l'enlève à l'installation |
| osmocom (live) | `osmo` | 84-comptes.sh | sudo ; supprimé par Calamares |
| bureau (kiosque XFCE) | verrouillé (depuis le 2026-12-02) | 84-mode-user.sh | autologin GDM seulement |
| user (kiosque smartphone) | verrouillé | 84-mode-user.sh:80 | autologin GDM seulement |
| utilisateur installé | choisi | calamares users.conf | autologin, mot de passe vide accepté, groupes **sudo + docker** |
| VM pmOS user / root | `147147` | tools/osmo-pmos*.sh | ssh 127.0.0.1:2222, `sshpass`, `StrictHostKeyChecking=no` |

Il n'y a aucune règle sudoers ni polkit propre au projet : l'élévation passe
par pkexec, puis sudo. sshd est installé mais désactivé (clé seulement,
`osmo-ssh on` pour une session). Il n'y a pas de pare-feu « tout refuser » :
seulement des règles ACCEPT et NAT.

### 3.3 WireGuard par invitation (tools/osmo-wg.sh)

- Plan 10.99.0.0/24, hub en 10.99.0.1, UDP 51820. Les clés sont générées sur
  la machine (`/etc/wireguard/wg0.priv`, umask 077), jamais livrées dans l'ISO.
- `wg peer PUB N` autorise un pair : `allowed-ips 10.99.0.N/32`.
- `wg inviter` **génère la clé privée du nœud sur le hub** et l'écrit dans un
  fichier wg-quick (mode 600, sans PresharedKey). Le hub connaît donc toutes
  les clés, et le fichier vaut accès pour qui le détient.
- `wg importer` recopie le fichier tel quel dans `wg0.conf` (voir §6).
- Le pare-feu accepte tout 10.99.0.0/24 sur wg0.

### 3.4 CI

- Seul `GITHUB_TOKEN` est utilisé.
- GHCR : `packages: write`. Les releases : `contents: write`.
- `id-token: write` est déclaré dans docker.yml mais rien ne s'en sert.
- Les actions sont épinglées par tag, pas par SHA.
- Pas de `pull_request_target`.
- Aucun secret trouvé dans l'historique git.

---

## 4. Mécanismes d'authentification : le réseau GSM et télécom (labo, voulu)

| Mécanisme | Comment c'est fait |
|---|---|
| Ki des abonnés | `00112233445566778899aabbccdd` + `%02x(ms)` + `%02x(op)`, COMP128v1, provisionné par la VTY HLR (qosmo `21-abonnes-hlr.sh`). Même formule dans tous les chemins (ms-ajouter, flotte, egprs, docker). |
| IMSI | `MCC MNC %04d(op) %06d(ms)` → `001010001000001` |
| `SIM_ALGO` | Seul `mobile.cfg` le suit : le HLR est toujours en comp128v1, donc une autre valeur fait échouer l'auth. |
| HLR | `subscriber-create-on-demand 5 cs+ps` ; GSUP 127.0.0.2:4222, identifié par le nom IPA seulement |
| MSC | `authentication optional`, `encryption a5 1` (`a5 0` seulement dans qosmo 08-gabarits), triplets réutilisés 3 fois |
| SGSN | `authentication optional`, `auth-policy remote` |
| RAND fixe | patches `*-force-rand-toy.patch` compilés dans osmo-hlr, osmo-msc, osmo-bts et osmocom-bb ; armés par `RAND` (HLR/MSC/BTS) et `FORCE_RAND` (mobile). HLR et MSC forcent 0 ; la BTS accepte un hex quelconque, ce qui est **incohérent**. Le patch HLR met aussi à zéro les vecteurs 3G. |
| SIM | `sim test` (Ki dans `mobile*.cfg`) ; softSIM SAP sur `/tmp/osmocom_sap` ; vraie carte sysmoISIM programmée avec le Ki du plan et **OPc tout à zéro** ; ADM1 jamais devinée |
| Kc | osmocon l'écrit dans `/dev/shm/calypso_kc` (pour le déchiffrement) |
| VTY / CTRL | `no login` partout, aucun mot de passe ; liaison par défaut sur la boucle locale |
| SIP | pjsip `linphone_A` / `linphone_B` : `tester` / `testerB` ; l'endpoint MSC est identifié par 127.0.0.1 ; les trunks inter-nœuds par IP source ; pas de SRTP |
| AMI | `osmo` / `osmocom1`, 127.0.0.1 seulement |
| SMPP | ESME `msc_tester` / `osmocom1`, port 2775 |
| Relais SMS inter-opérateurs | 0.0.0.0:7890, JSON, sans auth (filtrage iptables par IP source sur le WAN) |
| SS7 | STP et hub inter-STP : `accept-asp-connections dynamic-permitted`, sans auth. Le répondeur MAP refuse SAI, donc aucun vecteur ne sort par MAP. |
| LTE | abonné Open5GS `001010001000001`, avec le même K que le MS#1 GSM et un OPc fixe ; MME : EEA0 en tête, EIA0 autorisé |

---

## 5. Inscription des téléphones (osmo-inscription)

1. osmo-gtk (onglet « Téléphones ») démarre le service, puis crée une
   invitation : `osmo://inscription?noeud=…&pseudo=…&code=…` (QR code).
2. Network Monitor envoie le code et reçoit un compte SIP 3000-3999 dont le
   mot de passe est `secrets.token_urlsafe(12)`. Le compte est écrit dans
   `/etc/asterisk/pjsip_inscrits.conf` et `/var/lib/osmo-inscription/etat.json`
   (0600).
3. Ensuite, `user` + `mdp` (le mot de passe SIP) ouvrent `/banc/*` :
   - `/banc/vty` : commandes `show …` / `list …` sur les VTY du cœur ;
     `show subscriber imsi …` y affiche le **Ki** (osmo-hlr
     `hlr_vty_subscr.c:151`) ;
   - `/banc/action` : marche/arrêt de `osmo-banc`.

   En GET, le mot de passe passe dans l'URL.
4. `/admin/*` et `/proxy/sortant` répondent seulement depuis 127.0.0.1.
   `/proxy`, `/proxy/bluetooth` et `/numeros` ne demandent rien.

---

## 6. Points d'attention (hors labo : hôte, LAN réel, appels payants)

Par ordre d'importance. Les constats 1 à 4 ont été vérifiés dans le code.

1. **osmo-egprs-web donne root depuis le LAN.** Le service est activé au
   boot, tourne en root et écoute sur 0.0.0.0:8080/:80 sans aucune auth.
   - Le WebSocket n'a pas de contrôle d'Origin. Son `vty_connect` prend l'IP
     choisie par le client (`server.js:1966`), et `vty_exec` exécute
     n'importe quelle commande VTY.
   - `POST /api/conf/ecrire` (`conf-api.js:163`) n'est protégé que par
     « l'IP source est une adresse de cette machine » (`conf-api.js:63`). Il
     n'y a pas de jeton CSRF, donc une page web ouverte sur le banc peut
     écrire.
   - Les fichiers modifiables (`osmo-db.py:56-67`) comprennent `globals.conf`
     (sourcé par root), `/etc/systemd/system/osmo-*`, `/etc/default/osmo-*`
     et `/etc/asterisk/**`. Cela mène à une exécution de code en root.
   - `GET /api/conf/fichier` n'est pas filtré du tout : depuis le LAN, on lit
     les secrets AMI et SIP.
2. **osmo-reglages : injection shell dans `globals.conf`.** `ecrire_globals`
   (`osmo-reglages.py:299`) n'enlève que `"` et le saut de ligne : `$(…)` et
   les backticks passent, puis s'exécutent en root au prochain `start.sh`. Les
   clés hors patron sont écrites sans filtre. Il n'y a pas de contrôle CSRF ni
   Host, et la VM pmOS non-kiosque l'atteint par 10.0.2.2.
   `osmo-db.py:303` filtre déjà ces caractères : il suffit de réutiliser ce
   contrôle.
3. **`wg importer` exécute le contenu de l'invitation.** Le fichier est recopié
   dans `wg0.conf` (`osmo-wg.sh:218`), si bien qu'un `PostUp=` est exécuté par
   `wg-quick` en root. Il faudrait ne garder que `Address`, `PrivateKey`,
   `PublicKey`, `Endpoint`, `AllowedIPs` et `PersistentKeepalive`.
4. **Sortie vers le RTC.** `[gsm_in]` mène à `sub-sortie-ext` (trunk SIP,
   dongle, Bluetooth). Avec la création d'abonnés à la demande et `auth
   optional`, n'importe quel mobile qui s'attache peut appeler dehors dès
   qu'un trunk réel est configuré.
5. **Services 0.0.0.0 sans auth sur le LAN réel**, alors qu'il n'y a pas de
   pare-feu « tout refuser » :
   - pjsip 5060 ;
   - relais SMS 7890 ;
   - BSP 6702 (c54x_exe) ;
   - fft-web 8081 ;
   - open5gs-webui 8999 (`admin` / `1423`) ;
   - SMPP 2775 (probablement toutes les interfaces) ;
   - Abis 3002/3003 (probablement) ;
   - GGSN/SGSN, sur les adresses 192.168.2.x posées sur la carte qui sort vers
     Internet ;
   - inscription 8088 quand elle est démarrée.
6. **Comptes** :
   - l'utilisateur installé est dans `docker` (équivalent root) et peut avoir
     un mot de passe vide ;
   - `xhost +SI:localuser:$OWNER` laisse le compte propriétaire (qui lance
     Firefox) injecter des touches dans le X de root.
7. **VM pmOS hors kiosque.** Le slirp n'est pas `restrict=on`, alors que la VM
   a un mot de passe connu (147147) et sudo. Elle voit les services
   127.0.0.1 de l'hôte comme « locaux ».
8. **Mode kiosque** (`osmo.mode=user`) : il saute phrase, `OUI` et PIN, et
   s'ouvre même si l'empreinte du disque diffère.

---

## 7. Incohérences relevées en passant

- `encryption` vaut `a5 1` partout dans ce dépôt (lib/gabarits.sh corrigé le
  2026-12-02), mais `a5 0` dans qosmo `08-gabarits.sh`.
- `SIM_ALGO` est proposé (xor, milenage…) mais le HLR est toujours en
  comp128v1.
- Le RAND forcé est à 0 seulement côté HLR/MSC, mais accepte un hex
  quelconque côté BTS.
- qosmo `03-rundir` ne tourne jamais : il dépend d'un module `profil` qui
  n'existe pas.
- Le port 44444 est demandé deux fois : par le module gdbtelnet de run.sh et
  par l'étape 2 de c54x_exe.
- `MODEM_GPRS` est exporté à 0, mais `_lib/modem.sh` met 1 par défaut (sans
  effet tant que le side-car est éteint).
- `configs/open5gs/dump/open5gs/sessions.bson` (dans git) contient une
  session admin expirée de la WebUI, restaurée telle quelle.
- `/etc/asterisk/pjsip_inscrits.conf` est écrit avec l'umask par défaut, donc
  probablement lisible par tous.
- *(corrigé dans `ea3d1e2`)* osmo-inscription était activé au boot, alors que
  la doc le disait démarré par osmo-gtk ; le commentaire d'osmo-reglages
  annonçait 0.0.0.0.
