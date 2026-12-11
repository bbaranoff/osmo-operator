#!/usr/bin/env bash
# osmo-firmware-seul.sh - ONE osmocom-bb firmware ALONE on one more emulated Calypso,
# next to the running bench (the "Firmware" tab of osmo-gtk, tools/osmo-ms-pont.py).
#
# It does what `banc-rssi` does (scripts/osmo-banc-aliases.sh), for any firmware on
# the disk: INSTANCE 4 of /opt/GSM/c54x_exe/run.sh (its own /dev/shm/calypso4, RUNDIR
# /tmp/c54x-pont4, BSP udp 6762), steps 1-3 only (c54x_exe, qosmo, osmocon: neither
# mobile nor bridge), and the AIR (pont/air.py) towards instance 1 on the ARFCN of
# the radio plan, unless a classic BTS runs (pont_dsp.py alive: the downlink then
# comes through the bridge copy). OSMO_FW_INSTANCE picks another instance (2 to 6 from the
# Firmware tab): the bridge serves them all, downlink copy on the BSP port of the instance and
# uplink from its TX ring (pont/pont_dsp.py, PONT_INSTANCES). The bench's stop spares the
# instance of a lone firmware (the mark $RUNDIR/firmware-seul, read by run.sh).
#
#   osmo-firmware-seul.sh liste                 one line per ELF of $BOARDS/<model>/:
#                                               model<TAB>app<TAB>variant<TAB>path<TAB>oui|non<TAB>note
#                                               (oui: start can run it; note: why not, or a warning)
#   osmo-firmware-seul.sh start MODEL FILE.elf  (root) stops what runs in instance 4, then starts it
#   osmo-firmware-seul.sh stop                  (root) = banc-rssi --stop
#   osmo-firmware-seul.sh status                state of instance 4, without root
#   the screen: /usr/bin/python3 tools/osmo-c123-gtk.py --instance 4   (alias c123-3)
#
# WHAT run.sh CAN RUN, unmodified:
#   - FIRMWARE_APP=<app> only takes board/compal_e88/<app>.highram.elf (run.sh:
#     FIRMWARE_ELF="$_FW/$FIRMWARE_APP.highram.elf"): one call, steps 4 and 5 skip
#     the mobile and the bridge by themselves. Used for those files.
#   - any other *.highram*.elf (another board, layer1.highram.gprs.elf): FIRMWARE_ELF=<path>
#     alone would start the mobile (step 4 only stands down for FIRMWARE_APP), so the
#     steps are called one by one: --step 1, 2, 3, then --step a (the air) if AIR=1.
#     qosmo emulates the C123 hardware (compal_e88): the screen and the keypad of
#     another board are not emulated, the firmware runs blind.
#   - compalram, e88loader, e88flash, mtkram: NOT runnable. Step 3 always loads
#     the .bin with `osmocon -m romload` (the Calypso ROM loader, high RAM); these
#     variants are linked for the Compal loader (osmocon -m c123xor / c155...) or for
#     the flash, and run.sh has no variable for the osmocon mode nor for an osmocom-bb
#     flash image (FIRMWARE_FLASH is the Magnetite setup: ti925t, C139 screen, rvinterf).
#
# Variables: GSM_ROOT, FIRMWARE_BOARDS (the board/ directory), RUN_SH, OSMO_FW_INSTANCE (4),
#   AIR (forced 0|1), CALYPSO_AIR_NIVEAUX (1), CALYPSO_FAUX_AIR (ARFCN of the radio plan).
set -u
GSM_ROOT="${GSM_ROOT:-/opt/GSM}"
BOARDS="${FIRMWARE_BOARDS:-$GSM_ROOT/firmware/board}"
MAGNETITE="${FIRMWARE_MAGNETITE:-$GSM_ROOT/firmware/magnetite}"    # FreeCalypso Magnetite flash images (*.img)
RUN_SH="${RUN_SH:-$GSM_ROOT/c54x_exe/run.sh}"
INST="${OSMO_FW_INSTANCE:-4}"
RUNDIR_I="/tmp/c54x-pont$INST"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# IMSI, Ki, ARFCN of each BTS and the writing of the mobile configs: lib/ms-cfg.sh
# shellcheck source=../lib/ms-cfg.sh
. "$HERE/../lib/ms-cfg.sh"
APP_BOARD=compal_e88          # the only board FIRMWARE_APP knows (run.sh _FW)

dire()  { printf '[firmware seul] %s\n' "$*"; }
rater() { printf '[firmware seul] ECHEC : %s\n' "$*" >&2; exit 1; }

# decouper FILE.elf -> APP (up to the first dot) and VARIANTE (the rest, without .elf)
decouper() {
    local n="${1%.elf}"
    APP="${n%%.*}"
    VARIANTE="${n#*.}"
    [ "$VARIANTE" = "$n" ] && VARIANTE=""
}

# classer MODEL FILE.elf -> MODE (app | elf | non) and NOTE (shown to the user)
classer() {
    local modele="$1" fichier="$2" chemin="$BOARDS/$1/$2"
    decouper "$fichier"
    MODE=non; NOTE=""
    case "$VARIANTE" in
        highram|highram.*)
            if [ ! -r "${chemin%.elf}.bin" ]; then
                NOTE="image ${fichier%.elf}.bin absente a cote du .elf (osmocon charge le .bin)"
            elif [ "$modele" = "$APP_BOARD" ] && [ "$VARIANTE" = highram ]; then
                MODE=app
            else
                MODE=elf
                case "$modele" in
                    "$APP_BOARD") ;;
                    compal_e86|compal_e99|se_j100|se_k2xx|pirelli_dpl10)
                        NOTE="ecran couleur de ce modele emule ; le reste du materiel est celui du C123 ($APP_BOARD)" ;;
                    *)  NOTE="le banc emule le materiel du C123 ($APP_BOARD) : ecran de ce modele non emule (le firmware tourne sans ecran)" ;;
                esac
            fi ;;
        compalram)
            NOTE="variante compalram : faite pour le chargeur Compal du telephone, le banc ne charge qu en romload (highram)" ;;
        e88loader|e88flash)
            NOTE="variante $VARIANTE : image pour la flash du telephone, le banc ne charge qu en RAM (highram)" ;;
        *)
            NOTE="variante ${VARIANTE:-inconnue} : le banc ne charge que les .highram (romload du Calypso)" ;;
    esac
}

lister() {
    local d f modele
    [ -d "$BOARDS" ] || rater "dossier des firmwares absent : $BOARDS"
    for d in "$BOARDS"/*/; do
        modele="$(basename "$d")"
        for f in "$d"*.elf; do
            [ -f "$f" ] || continue
            classer "$modele" "$(basename "$f")"
            printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$modele" "$APP" "$VARIANTE" "$f" \
                "$([ "$MODE" = non ] && echo non || echo oui)" "$NOTE"
        done
    done
    # [2026-12-03] MAGNETITE IS ONE OF THEM: the real firmware of the C139 (FreeCalypso, a 4 MiB
    # flash image, not an .elf) is a model like the others, "magnetite", launched by the same
    # run.sh (FIRMWARE_FLASH: the DSP and the air of the bench, where the standalone
    # scripts/magnetite-c139.sh had neither and searched for ever).
    for f in "$MAGNETITE"/*.img; do
        [ -f "$f" ] || continue
        printf 'magnetite\tmagnetite\tflash\t%s\toui\t%s\n' "$f" "vrai firmware TI en flash : pile et interface dans le firmware, ecran couleur du C139"
    done
}

# pid of step $1 of the instance if it lives (root or not: /proc, not kill -0)
pid_vivant() {
    local p
    p="$(cat "$RUNDIR_I/$1.pid" 2>/dev/null)" || return 1
    case "$p" in ''|*[!0-9]*) return 1 ;; esac
    [ -d "/proc/$p" ] && echo "$p"
}

en_marche() { pid_vivant dsp >/dev/null || pid_vivant qemu >/dev/null || pid_vivant osmocon >/dev/null; }

# the ELF the running QEMU was given (-kernel), read from its command line
elf_en_cours() {
    local p; p="$(pid_vivant qemu)" || return 1
    tr '\0' '\n' < "/proc/$p/cmdline" 2>/dev/null | grep -A1 -x -e -kernel | tail -n 1
}

etat() {
    local n p elf
    if en_marche; then
        elf="$(elf_en_cours)"
        if [ -z "$elf" ] && tr '\0' '\n' < "/proc/$(pid_vivant qemu)/cmdline" 2>/dev/null | grep -q 'flash\.img'; then
            dire "en marche : magnetite $(basename "$(cat "$RUNDIR_I/flash.src" 2>/dev/null || echo c139-flash.img)") (instance $INST)"
        elif [ -n "$elf" ]; then
            elf="$(readlink -f "$elf" 2>/dev/null || echo "$elf")"
            dire "en marche : $(basename "$(dirname "$elf")") $(basename "$elf") (instance $INST)"
        else
            dire "en marche (instance $INST)"
        fi
    else
        dire "arrete (instance $INST)"
    fi
    for n in dsp qemu osmocon air; do
        if p="$(pid_vivant "$n")"; then printf '  %-8s pid %s\n' "$n" "$p"
        else printf '  %-8s arrete\n' "$n"; fi
    done
    if pid_vivant air >/dev/null; then echo "  sur l air du banc (pont/air.py, vers l instance 1)"
    elif en_marche; then echo "  sans air.py (BTS classique : copie du pont ; ou AIR=0)"; fi
    en_marche && echo "  journaux : $RUNDIR_I/*.log ; ecran : /usr/bin/python3 $HERE/osmo-c123-gtk.py --instance $INST"
    return 0
}

racine() { [ "$(id -u)" = 0 ] || rater "$1 demande root (sudo $0 $1 ...) : run.sh isole l instance dans son /dev/shm"; }

# run.sh in the environment of banc-rssi (instance 4, MODE=dsp, air, realistic levels),
# without what a caller's environment could leave from another setup
run_sh() {   # run_sh VAR=value... -- run.sh arguments
    local vars=()
    while [ "$#" -gt 0 ] && [ "$1" != -- ]; do vars+=("$1"); shift; done
    [ "$#" -gt 0 ] && shift
    # [2026-12-03] NOT ON THE BENCH'S CORES. With the isolation on (/run/c54x-isol.env), run.sh
    # gave any other instance the whole reserved set at SCHED_FIFO: a firmware that never idles
    # (gta0x rssi: QEMU at 100 %) then sat, in real time, on the cores of the bench's DSP and
    # QEMU, and the bench's mobile lost the cell (FBSB 255, bridge "horloge lente"). The lone
    # firmware runs WITHOUT real-time priority on the cores of the core network
    # (ISOL_CPUS_CN, lightly loaded). Not ISOL_CPUS_RESTE: on this machine it is the hyperthread
    # SIBLING of the DSP's core, and a busy QEMU there gave the bench 60 bit errors per frame. Not
    # the ordinary cores either: with the desktop on them the romload stalled at 1 %.
    # ONE core only (the last of the list): given two cores without real time, the romload
    # stalled at 1 % on every try; on one it passes. Tried 2026-12-03: gta0x rssi on cpu 7, the
    # bench's mobile keeps its cell (BER 0). OSMO_FW_CPUS to choose.
    local isol=()
    if [ -r /run/c54x-isol.env ]; then
        local autres; autres="$(. /run/c54x-isol.env; c="${ISOL_CPUS_CN:-${ISOL_AUTRES:-}}"; echo "${c##*,}")"
        [ -n "${OSMO_FW_CPUS:-$autres}" ] && isol=("RT_CPUS=${OSMO_FW_CPUS:-$autres}" "RT_FIFO=" "RT_CPUS_PONT=${OSMO_FW_CPUS:-$autres}")
        # [2026-12-03, afternoon] THE DSP ON ITS OWN CORE. On the single core, c54x_exe (50 %) and QEMU
        # (75 %) shared one cpu: the firmware ran late ("ARM l1_sync still not finished after 256
        # waits"), the BCCH offset locked and unlocked, the TI firmware missed its IMMEDIATE
        # ASSIGNMENT, rssi synchronised without reading the BCCH. Before the change of the morning
        # (real time on the bench's cores) it had the cpu it needed. The DSP is PINNED to the other
        # core of the core-network pair (still no real time, still off the bench's cores); QEMU,
        # osmocon and the rest stay on the last one - pinned apart, not two cores to roam on (that
        # stalled the romload). OSMO_FW_CPU_DSP to choose, OSMO_FW_CPU_DSP= (empty) for one core.
        local cn dspcpu; cn="$(. /run/c54x-isol.env; echo "${ISOL_CPUS_CN:-}")"
        dspcpu="${cn%%,*}"; [ "$dspcpu" = "${OSMO_FW_CPUS:-$autres}" ] && dspcpu=""
        dspcpu="${OSMO_FW_CPU_DSP-$dspcpu}"
        [ -n "$dspcpu" ] && [ -z "${OSMO_FW_CPUS:-}" ] && isol+=("RT_CPUS_DSP=$dspcpu")
        # OSMO_FW_CPUS_QEMU: its own cpus for QEMU (tests; see the flash mode in demarrer)
        [ -n "${OSMO_FW_CPUS_QEMU:-}" ] && isol+=("RT_CPUS_QEMU=$OSMO_FW_CPUS_QEMU")
    fi
    env -u FIRMWARE_APP -u FIRMWARE_ELF -u FIRMWARE_BIN -u FIRMWARE_FLASH -u CALYPSO_LCD -u RT_CPUS_DSP -u RT_CPUS_QEMU \
        INSTANCE="$INST" MODE=dsp OSMO_TRX=0 ${isol[@]+"${isol[@]}"} ${vars[@]+"${vars[@]}"} bash "$RUN_SH" "$@"
}

arreter() {
    [ -r "$RUN_SH" ] || rater "run.sh absent : $RUN_SH"
    rm -f "$RUNDIR_I/firmware-seul"
    # restore the ciphering Magnetite had us lower (see demarrer)
    if [ -r "$RUNDIR_I/a5-avant-magnetite" ] && [ -x "$HERE/osmo-chiffrement.sh" ]; then
        _a5_avant="$(cat "$RUNDIR_I/a5-avant-magnetite")"; rm -f "$RUNDIR_I/a5-avant-magnetite"
        dire "retour au chiffrement du banc : « ${_a5_avant:-a5 1} »"
        bash "$HERE/osmo-chiffrement.sh" ${_a5_avant:-a5 1} 2>&1 | sed 's/^/    /'
    fi
    run_sh -- --stop
}

demarrer() {
    local modele="${1:-}" fichier="${2:-}" chemin air arfcn e
    [ -n "$modele" ] && [ -n "$fichier" ] || rater "usage : $0 start MODELE FICHIER.elf (voir : $0 liste)"
    case "$modele$fichier" in */*) rater "MODELE et FICHIER sont des noms, sans chemin (voir : $0 liste)" ;; esac
    chemin="$BOARDS/$modele/$fichier"
    [ "$modele" = magnetite ] && chemin="$MAGNETITE/$fichier"
    [ -f "$chemin" ] || rater "firmware absent : $chemin"
    [ -r "$RUN_SH" ] || rater "run.sh absent : $RUN_SH"
    if [ "$modele" = magnetite ]; then MODE=flash APP=magnetite NOTE=""; else classer "$modele" "$fichier"; fi
    # Magnetite (the TI firmware) does not decipher A5/1: a call only goes through with ciphering off.
    # The bench default is A5/1 (a5 1); here we lower it to a5 0 and remember to restore it on stop.
    if [ "$modele" = magnetite ] && [ -x "$HERE/osmo-chiffrement.sh" ]; then
        _a5_avant="$(bash "$HERE/osmo-chiffrement.sh" 2>/dev/null)"
        if [ "$_a5_avant" != "a5 0" ]; then
            mkdir -p "$RUNDIR_I"; printf '%s\n' "$_a5_avant" > "$RUNDIR_I/a5-avant-magnetite"
            dire "Magnetite ne dechiffre pas l A5/1 : chiffrement du banc mis a « a5 0 » (etait « $_a5_avant »)"
            bash "$HERE/osmo-chiffrement.sh" a5 0 2>&1 | sed 's/^/    /'
        fi
    fi
    [ "$MODE" = non ] && { printf '[firmware seul] NON LANCABLE : %s %s : %s\n' "$modele" "$fichier" "$NOTE" >&2; exit 3; }
    if en_marche; then
        dire "un firmware tourne deja dans l instance $INST : arret d abord"
        arreter
    fi
    # as banc-rssi: the air, unless a classic BTS runs (pont_dsp.py); the ARFCN of the radio plan
    air=1; pgrep -f 'pont/pont_dsp\.py' >/dev/null && air=0
    air="${AIR:-$air}"
    arfcn="$(ms_bts_arfcn 0 2>/dev/null)"
    local commun=("AIR=$air" "CALYPSO_AIR_NIVEAUX=${CALYPSO_AIR_NIVEAUX:-1}" "CALYPSO_FAUX_AIR=${CALYPSO_FAUX_AIR:-$arfcn}")
    # [2026-12-03] THE SCREEN OF THE BOARD: each osmocom-bb board drives its own panel
    # (firmware Makefile, FB_*_OBJS); qosmo models them (calypso_uwire.c) when CALYPSO_LCD
    # names the one of the firmware. compal_e88 keeps the C123 ST7558 (no variable).
    local ecran=""
    case "$modele" in
        compal_e86|magnetite) ecran=c139 ;; # TD014, the panel of the C139/C140
        compal_e99)    ecran=ssd1783 ;;     # Motorola C155
        se_j100)       ecran=ssd1963 ;;     # Sony Ericsson J100i
        pirelli_dpl10) ecran=s6b33b1x ;;    # Pirelli DP-L10, on CS4
        se_k2xx)       ecran=k2xx ;;        # Sony Ericsson K200i/K220i, on CS3
    esac
    # THE KEYPAD WIRING of the model (qosmo calypso_armio.c, one table per keymap.h of osmocom-bb):
    # with the Compal table the Pirelli and the K2xx answered another key to every button.
    case "$modele" in
        pirelli_dpl10) commun+=("CALYPSO_CLAVIER=${CALYPSO_CLAVIER:-pirelli}") ;;
        se_k2xx)       commun+=("CALYPSO_CLAVIER=${CALYPSO_CLAVIER:-se_k2xx}") ;;
    esac
    [ -n "${CALYPSO_LCD:-}" ] && ecran="$CALYPSO_LCD"
    [ -n "$ecran" ] && { commun+=("CALYPSO_LCD=$ecran"); dire "ecran du modele : $ecran"; }
    dire "$modele $fichier : instance $INST, $([ "$air" = 1 ] && echo "sur l air du banc" || echo "sans air.py (BTS classique ou AIR=0)"), ARFCN ${CALYPSO_FAUX_AIR:-${arfcn:-?}}"
    [ -n "$NOTE" ] && dire "attention : $NOTE"
    # THE BSP IN STREAM MODE FOR EVERY FIRMWARE BEHIND THE CLASSIC BTS (no air.py), not only the flash
    # images: it is in this mode that the BSP keys the bursts by BTS frame and that an SB window
    # opened one frame early still gets its SCH (qosmo calypso_bsp.c, CALYPSO_BSP_SB_DOUBLE).
    # Measured with rssi, six presses of "Sync": 3/6 before, 6/6 with both.
    [ "$air" = 1 ] || [ "$MODE" = flash ] || commun+=("CALYPSO_BSP_STREAM=${CALYPSO_BSP_STREAM:-1}")
    if [ "$MODE" = flash ]; then
        # [2026-12-03] THE BSP IN STREAM MODE, as on the bench (start-native.sh --dsp): one TS0 burst
        # per frame in FN order, the SCH delivered in the SB window of the TI L1. Without it the
        # firmware found the FB then every SB came out with a wrong CRC ("Searching" for ever).
        commun+=("CALYPSO_BSP_STREAM=${CALYPSO_BSP_STREAM:-1}")
        # THE TI LAYER 1. MS_MAGNETITE is what the bench sets when ITS mobile is Magnetite: the BSP
        # then keeps TS0 intact until the firmware has accepted its IMMEDIATE ASSIGNMENT and gives it
        # the whole SDCCH/8 timeslot afterwards, and the uplink follows the TI tasks. Without it the
        # BSP swaps TS0 for the announced sub-channel too early: RACH, IMM ASS never read, six
        # seconds of bursts, channel released - "Searching" for ever.
        commun+=("MS_MAGNETITE=${MS_MAGNETITE:-1}")
        # CATCHING UP WITH THE BTS (run.sh only turns it on with air.py). The classic BTS runs in real
        # time and is slaved to the bench's mobile, not to this phone: while the TI firmware boots
        # (DSP resets, "ARM l1_sync still not finished") the instance falls 1.6 s behind (340 frames
        # measured) and, the stream being played contiguously, never comes back. Its uplink bursts
        # were then dated in the past and dropped by the BTS: IMM ASS, 20 s of SDCCH bursts, no
        # SABM seen, "lchan allocation failed ... rll_ready=no". With the catch-up the LOCATION
        # UPDATING goes through (2026-12-03 15:39:55, TMSI allocated).
        [ "$air" = 1 ] || commun+=("CALYPSO_BSP_RATTRAPE=${CALYPSO_BSP_RATTRAPE:-1}")
        # NO VOCODER, NO VOICE PORT. A lone instance has no audio chain, and behind the classic BTS
        # nothing slaves the network clock to its DSP: with the ROM vocoder running in the emulated
        # DSP a TCH frame costs 40 ms (the whole instruction budget, every frame), and the modelled
        # voice port adds 8000 sample interrupts a second. The instance fell 550 frames behind in
        # 4 s and the BSC gave up the assignment. The call is signalling only.
        # [2026-12-04] OSMO_FW_VOCODEUR (the Mobile tab's « Vocodeur » list) says who codes the voice:
        #   gapk (the default, and what the lines above describe): the HOST. The DSP only does the
        #        channel (no ROM codec, no voice port), as start.sh --ms-magnetite --gapk; the speech
        #        itself is coded by the bridge when the bench runs with it (PONT_VOIX_HOTE=1,
        #        pont/voix_hote.py) - without it the call stays signalling only.
        #   rom  the mask-ROM codec in the emulated DSP, through the modelled voice port
        #        (CALYPSO_VSP=1), as start.sh --vocoder-rom: the instance may fall behind (above).
        # The environment still wins (CALYPSO_TI_VOCODEUR_OFF, CALYPSO_VSP).
        case "${OSMO_FW_VOCODEUR:-gapk}" in
            rom)
                commun+=("BANC_VOCODEUR=rom" "CALYPSO_TI_VOCODEUR_OFF=${CALYPSO_TI_VOCODEUR_OFF:-0}" "CALYPSO_VSP=${CALYPSO_VSP:-1}")
                dire "vocodeur : ROM du DSP (port voix modelise) - l instance peut prendre du retard sur la BTS" ;;
            gapk|hote)
                commun+=("CALYPSO_TI_VOCODEUR_OFF=${CALYPSO_TI_VOCODEUR_OFF:-1}" "CALYPSO_VSP=${CALYPSO_VSP:-0}")
                if [ "$air" != 1 ] && tr '\0' '\n' < "/proc/$(pgrep -f 'pont/pont_dsp\.py' | head -1)/environ" 2>/dev/null | grep -qx 'PONT_VOIX_HOTE=1'; then
                    dire "vocodeur : hote (gapk) - le DSP ne fait que le canal, la voix est codee par le pont (PONT_VOIX_HOTE=1)"
                else
                    dire "vocodeur : hote (gapk) - le DSP ne fait que le canal ; le pont du banc ne code pas la voix (banc lance sans --ms-magnetite --gapk) : appel en signalisation seule"
                fi ;;
            *) rater "OSMO_FW_VOCODEUR=$OSMO_FW_VOCODEUR inconnu (rom | gapk)" ;;
        esac
        # [2026-12-03] the TI layer 1 reads DSP_EN back in a loop after setting it: QEMU shows it
        # at least once (calypso_trx.c tpu_read), else the firmware hangs there now and then
        # (keypad dead, DSP without frame interrupt)
        commun+=("CALYPSO_TPU_DSP_EN_RELU=${CALYPSO_TPU_DSP_EN_RELU:-1}")
        # THREE CPUS FOR THE TI FIRMWARE. Its ARM side never idles: QEMU's vcpu thread takes a whole
        # cpu (96 %), and pinned to one cpu with its I/O thread and next to the DSP on the sibling
        # hyperthread, the instance ran slower than real time (32 catch-up jumps in 170 s). QEMU on
        # the two cpus of the core-network pair and the DSP on the last cpu of the bridge's pair:
        # 4 to 9 jumps. No romload here (flash image), so the two-cpu stall of the osmocom loader
        # does not apply.
        if [ -r /run/c54x-isol.env ] && [ -z "${OSMO_FW_CPUS:-}" ]; then
            export OSMO_FW_CPUS_QEMU="${OSMO_FW_CPUS_QEMU-$(. /run/c54x-isol.env; echo "${ISOL_CPUS_CN:-}")}"
            # [2026-12-03, evening] THE DSP NEXT TO ITS QEMU, NOT ON THE BRIDGE'S PAIR. The bridge runs
            # at SCHED_FIFO and two of its threads sat on the last cpu of its pair (20 % each): the
            # DSP of this instance, without real time, was preempted there (DSP phase 3 ms on
            # average, worst 43 ms; frame 5.2 ms for 4.615) - one catch-up jump of 29 frames every
            # 6 s, and the TI layer 1 loses the cell at each jump (it had registered: "LU accept,
            # then lost"). On the last cpu of the core-network pair, beside QEMU's I/O thread:
            # DSP phase 0.10 ms, frame 4.62-4.66 ms, 1 jump in 30 s instead of 5.
            export OSMO_FW_CPU_DSP="${OSMO_FW_CPU_DSP-$(. /run/c54x-isol.env; c="${ISOL_CPUS_CN:-}"; echo "${c##*,}")}"
        fi
        # THE SIM: the TI firmware registers by itself. Without CALYPSO_SIM_CFG the emulated SIM keeps
        # its default IMSI, without auth data in the HLR: LOCATION UPDATING REJECT, "Network
        # forbidden" on the screen.
        # ONE IDENTITY PER INSTANCE (2026-12-03): until then every lone firmware took the SIM of MS#2,
        # so Magnetite in instance 2 and Magnetite in instance 4 were the same subscriber
        # (001010001000002) twice on the cell. Instance N now gets the identity of MS number N of the
        # bench plan (tools/osmo-sim.sh, tools/osmo-ms-ajouter.sh): IMSI MCC MNC <op on 4> <N on 6> (lib/ms-cfg.sh),
        # Ki ...dd <N> <op>, number node*100000 + op*100 + N. The file is the template of MS#2
        # (mobile_faketrx*.cfg: sms-service-center and the rest) with those two lines replaced,
        # written to /run/osmo-ms/sim-fw-N.cfg, and the subscriber is created in the HLR if it is
        # not there yet. OSMO_FW_SIM_CFG=<mobile.cfg> for another SIM (nothing is created then).
        local sim="${OSMO_FW_SIM_CFG:-}" c gab="" op="${OSMO_MS_OP:-1}" imsi_i ki_i
        if [ -z "$sim" ]; then
            for c in "${OSMOCOM_HOME:-/root/.osmocom}"/bb/mobile_faketrx*.cfg; do [ -r "$c" ] && { gab="$c"; break; }; done
            if [ -n "$gab" ]; then
                imsi_i="$(MS_OP_ID="$op" ms_imsi "$INST")"
                ki_i="$(MS_OP_ID="$op" ms_ki "$INST")"
                sim="/run/osmo-ms/sim-fw-$INST.cfg"
                install -d -m755 /run/osmo-ms
                if ms_cfg_copier "$gab" "$sim" "imsi=$imsi_i" "ki=$ki_i"; then
                    bash "$HERE/osmo-sim.sh" hlr --creer --imsi "$imsi_i" --ms "$INST" --op "$op" 2>&1 | sed 's/^/    /'
                        [ "${PIPESTATUS[0]}" = 0 ] \
                        || dire "abonne $imsi_i non cree ou clef (Ki) non mise dans le HLR : le telephone sera refuse par le reseau"
                else
                    dire "gabarit inattendu ($gab) : pas de ligne imsi / ki a remplacer, SIM de MS#2 gardee"
                    sim="$gab"
                fi
            fi
        fi
        if [ -n "$sim" ]; then
            commun+=("CALYPSO_SIM_CFG=$sim"); dire "SIM : $sim ($(sed -n 's/^ *imsi  *//p' "$sim" | head -1))"
        else
            dire "attention : pas de SIM de MS#2 (mobile_faketrx*.cfg), IMSI par defaut inconnu du HLR : inscription refusee"
        fi
        # the flash image: steps 1 (DSP), 2 (QEMU on the flash), 3 (rvinterf when installed), air
        for e in 1 2 3 $([ "$air" = 1 ] && echo a); do
            run_sh "FIRMWARE_FLASH=$chemin" "${commun[@]}" -- --step "$e" \
                || { dire "l etape $e a echoue : nettoyage de l instance $INST"; arreter; exit 1; }
        done
    elif [ "$MODE" = app ]; then
        # exactly banc-rssi, with the chosen application
        run_sh "FIRMWARE_APP=$APP" "${commun[@]}" -- \
            || { dire "le lancement a echoue : nettoyage de l instance $INST"; arreter; exit 1; }
    else
        # FIRMWARE_ELF, step by step: without FIRMWARE_APP the full run would start the mobile
        for e in 1 2 3 $([ "$air" = 1 ] && echo a); do
            run_sh "FIRMWARE_ELF=$chemin" "${commun[@]}" -- --step "$e" \
                || { dire "l etape $e a echoue : nettoyage de l instance $INST"; arreter; exit 1; }
        done
    fi
    # THE MARK OF A LONE FIRMWARE: instances 2 and 3 are also the bench's (its mobile over the air,
    # the TS1 phone), and run.sh --stop of instance 1 takes them down with it. With this file in
    # the RUNDIR a bench relaunch spares the lone firmware there, as it always spared instance 4.
    mkdir -p "$RUNDIR_I" && printf '%s %s\n' "$modele" "$fichier" > "$RUNDIR_I/firmware-seul"    # read by the Mobile tab
    dire "lance. Ecran : /usr/bin/python3 $HERE/osmo-c123-gtk.py --instance $INST ; arret : $0 stop"
}

case "${1:-}" in
    liste|list)   lister ;;
    start)        racine start; demarrer "${2:-}" "${3:-}" ;;
    stop)         racine stop; arreter; dire "arrete (instance $INST)" ;;
    status|etat)  etat ;;
    -h|--help|"") sed -n '2,19p' "$0" ;;
    *)            rater "commande inconnue : $1 (liste | start MODELE FICHIER.elf | stop | status)" ;;
esac
