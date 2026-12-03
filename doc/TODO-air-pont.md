# Réécriture de `pont/air.py` et du pont : la graine et le multiplexeur

Ouvert le 2026-12-03.

## Le partage

- **Le pont est la graine.** Il tient la BTS (TRXC / horloge / TRXD), le mobile du banc (instance 1) et
  rien d'autre. Tout ce que la BTS émet, et tout ce qui monte vers elle, sort par une seule prise :
  `pont/graine.py`, udp 127.0.0.1:`PONT_GRAINE_PORT` (6791).
- **L'air est le multiplexeur.** `pont/air.py --graine 6791` s'abonne à la graine, distribue le
  descendant au BSP de chaque instance (2 à 6), lit l'anneau `calypso_tx_rom` de chacune et rend ses
  bursts montants à la graine. L'état des instances (RACH, IMMEDIATE ASSIGNMENT, créneau dédié,
  libération) vit dans l'air, plus dans le pont.
- **Ils se répondent.** L'air appelle (`AIR1?`, une fois par seconde), la graine répond (`PNT1!` :
  numéro de démarrage, ARFCN, BSIC, fn). Chacun survit au redémarrage de l'autre : l'air rappelle
  tant que la graine se tait, la graine oublie un abonné muet depuis 3 s.

- **Le démultiplexeur est à l'entrée du pont** (`pont/demux.py`) : huit voies, une par créneau (TS0 à
  TS7), nommées par le `phys_chan_config` du BSC (TS0 `CCCH+SDCCH4`, `SDCCH8`, `TCH/F`…).
  - Descendant : chaque burst de la BTS va aux sorties branchées sur sa voie, dans l'ordre : `bsp`
    (mobile du banc), `copies`, `graine` (l'air), `horloge` (pont DSP), `enregistrement`, puis les
    fonctions du pont que le canal demande (`Downlink.raccorder`) : TS0 `sch+signalisation+tch`,
    SDCCH8 `signalisation+tch`, les autres `tch`. Le plan est écrit au journal au démarrage
    (`demux : TS0 CCCH+SDCCH4 -> …`).
  - Montant : un burst par trame et par voie. Deux sources sur le même (tn, fn) : la première tient
    la trame, l'autre est jetée et comptée (`PONT_DEMUX_ARBITRE=0` : comptée, pas jetée). La source
    est 1 pour le mobile du banc, N pour l'instance N (l'air la nomme : `AIR1N`).
  - Une ligne `demux : TS0 DL … UL … (source:bursts) collisions …` avec les STATS du pont.
  - L'air peut ne demander que certaines voies (`--voies "0-3"`, `PONT_AIR_VOIES`) : masque porté
    par `AIR1?`.

## Les messages (un datagramme chacun)

| sens | en-tête | corps | rôle |
|---|---|---|---|
| air → pont | `AIR1?` | masque des voies (1), facultatif | appel et maintien |
| pont → air | `PNT1!` | boot(4) arfcn(2) bsic(1) fn(4), gros-boutiste | réponse |
| pont → air | `PNT1B` | le paquet du BSP : tn fn(4) att drapeau 0 + 148 bits | burst descendant, ou montant en écho (drapeau `0xA5`) |
| pont → air | `PNT1I` | fn(4) + bloc L2 | IMMEDIATE ASSIGNMENT lue sur le CCCH |
| air → pont | `AIR1N` | inst(1) tn(1) fn(4) + 148 bits | burst montant de l'instance, à émettre vers la BTS |
| air → pont | `AIR1M` | tn(1) fn(4) + 148 bits | le même sans nom d'instance (ancien air), encore lu |

## À faire

- [x] `pont/graine.py` : la prise, l'abonné, le montant reçu vers `Trx.send_ul`.
- [x] `pont/trx.py` : chaque burst descendant et chaque écho montant vont aussi à la graine.
- [x] `pont/downlink.py` : l'IMMEDIATE ASSIGNMENT va à la graine ; l'état « annexe » en sort.
- [x] `pont/dsp/uplink.py` : plus d'anneaux annexes (`PONT_UL_ANNEXES`) ni de `tn_dedie_annexe`.
- [x] `pont/pont.py` (grgsm) et `pont/pont_dsp.py` (DSP) : la graine démarre dans les deux ; le pont
      DSP lance l'air (`PONT_AIR=0` pour le lancer à la main) et le relance s'il tombe.
- [x] `pont/air.py` réécrit : mode multiplexeur (`--graine`), et l'ancien relais entre deux Calypsos
      (`--a-ring … --b-ring …`, appelé par `c54x_exe/run.sh` étape 5, `AIR=1`) gardé tel quel.
- [x] `PONT_DSP_COPIES` : ne garde que les copies brutes (6790, la page FFT) ; un port servi par
      l'air en est retiré, sinon l'instance recevrait chaque burst deux fois.
- [x] Essai hors banc : `pont/tests_air.py` (fausse BTS, faux BSP, faux anneau).
- [x] Essai sur le banc (2026-12-03, banc relancé à 20:14) : `air : pont ok`, 600 000 bursts
      descendants distribués, instance 4 : RACH, IMMEDIATE ASSIGNMENT (SDCCH/8 TS1 SS0), 117 bursts
      normaux sur TS1, canal rendu.
- [x] Inscription de Magnetite par ce chemin : instance 4, IMSI 001010001000004, LOCATION UPDATING
      accepté à 20:19:44 (TMSI 1C245CB9 au MSC et dans l'EF LOCI de la SIM, liste des PLMN interdits
      vidée). Un seul essai.
- [x] `pont/demux.py` : démultiplexeur à l'entrée du pont, huit voies, raccordées aux fonctions du
      pont ; essais hors banc (`pont/tests_air.py`, 15 points ; fausse BTS sur le vrai `Trx`).
- [ ] Démultiplexeur sur le banc : pas essayé (le pont tournait), à voir au prochain lancement :
      le plan des huit voies au journal, la ligne `demux :` des STATS, les collisions éventuelles.
- [ ] Servir chaque instance par voie dans l'air (TS0 et son créneau dédié seulement) au lieu des
      huit créneaux à toutes.
- [ ] `c54x_exe/run.sh` : `--stop` de l'instance 1 n'a rien à faire (l'air meurt avec le pont) ; à
      vérifier sur le banc.
- [ ] Le relais entre deux Calypsos (`AIR=1`, BTS sur firmware trx) : le faire passer lui aussi par
      une graine (le TRX de l'instance 1 comme graine) pour n'avoir qu'un seul chemin.
- [ ] Un fn par instance : aujourd'hui tout le monde reçoit le fn de la BTS ; une instance en retard
      se rattrape dans son BSP (`CALYPSO_BSP_RATTRAPE`). Le faire dans l'air, qui voit toutes les
      instances, reste à étudier.
- [ ] Wiki (`Lancer-a-la-main.md`, `ISO.md`) : `PONT_UL_ANNEXES` n'existe plus, `PONT_INSTANCES` est
      lu par l'air.
