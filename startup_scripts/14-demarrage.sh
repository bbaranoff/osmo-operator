# 14-demarrage.sh - part of start.sh (hand-off to run.sh and the DSP bench)
# Sourced by start.sh in the main shell: same order, same variables.
if [ "$DSP_BANC" = 1 ]; then
    # ── THE FORK BRINGS UP EVERYTHING EXCEPT THE CALYPSO CHAIN ─────────────
    # The fork runs its usual plan; only the four modules that c54x_exe
    # provides (qemu, pty, osmocon, l2) are skipped, and the DSP bench is then
    # launched with its five steps. --no-attach is mandatory: without it the
    # fork attaches to tmux and control never comes back here.
    #
    # The bench settings come from the bench itself (c54x_exe/run_real.sh):
    #   INSNS                    instruction budget per frame (see below)
    #   LOCKSTEP=1               QEMU only advances the frame once the DSP has
    #                            finished the previous one; otherwise it skips
    #                            3 frames out of 4
    #   IQ=none                  no synthetic cell: the bursts come from the
    #                            real BTS, through pont.py
    #   CALYPSO_BSP_STREAM=1     one TS0 burst per frame, in FN order
    #   CALYPSO_RHEA_DMA_XFER=1  without it the API page is never filled:
    #                            no SB, no BCCH, no SI
    # Everything stays overridable: only what the operator did not set is set.
    export MODE=dsp PONT=1
    # --osmo-trx: transceiver instead of mobile, no bridge (c54x_exe/run.sh
    # forces PONT=0 itself; it is set here for the dry-run).
    if [ "${OSMO_TRX:-0}" = 1 ]; then export OSMO_TRX PONT=0; fi
    # ARM asm trace, read by c54x_exe/run.sh (step 2, QEMU -d).
    export ASSEMBLY_LOGS="${ASSEMBLY_LOGS:-0}" ASSEMBLY_LOGS_FLAGS ASSEMBLY_LOGS_FILTRE
    : "${IQ:=none}";        export IQ
    # INSNS is only a ceiling (the DSP stops at its IDLE, c54x_exe/src/pont.c
    # jouer_trame). TCH decoding needs up to ~87000 insn/frame with osmocom
    # layer1; below that the decoding spills over the next frame and corrupts
    # the speech Viterbi state. The real C54x has ~480000 cycles per frame.
    # Magnetite (--ms-magnetite): the TI firmware needs far more than osmocom
    # in TCH: at 120000 the DSP task queue overflows (d_error_status 20h/28h),
    # L1 sees its results late, restarts the DSP and the call to 600 drops
    # (Assignment Failure). 480000 leaves no unfinished tick.
    # DEFAULT: auto (c54x_exe/run.sh): max frequency of the DSP's reserved cpu
    # / nproc x 4.615 ms, 1.3M on a Ryzen 7 5800U, never below 130000 (and
    # 480000 for Magnetite). Being a ceiling, it costs nothing when unused.
    if [ -n "${MS_MAGNETITE:-}" ] && [ -z "${INSNS:-}" ]; then
        _ia="$(sed -n '/^insns_auto() {/,/^}/p' "${RUN_SH:-/opt/GSM/c54x_exe/run.sh}" 2>/dev/null)"
        INSNS="$(eval "$_ia" 2>/dev/null; insns_auto 2>/dev/null)"; unset _ia
        [ -n "$INSNS" ] && [ "$INSNS" -ge 480000 ] 2>/dev/null || INSNS=480000
    fi
    : "${INSNS:=auto}";     export INSNS
    : "${LOCKSTEP:=1}";     export LOCKSTEP
    : "${CALYPSO_BSP_STREAM:=1}";    export CALYPSO_BSP_STREAM
    : "${CALYPSO_RHEA_DMA_XFER:=1}"; export CALYPSO_RHEA_DMA_XFER
    # TCH-VOICE in l1phy (ROM vocoder), not in gapk. The ROM profile of
    # /etc/default/osmo-banc (scripts/dsp-rom-max.sh: BANC_VOCODEUR=rom,
    # CALYPSO_VSP=1 and the vocoder emulator flags) is loaded here so that a
    # manual launch gets the same profile as osmo-banc.service; the
    # environment always wins. l1phy is the default: run.sh derives
    # mobile_pont_rom.cfg from it (config_vocodeur_rom).
    # BANC_VOCODEUR=hote switches back to gapk.
    if [ -r /etc/default/osmo-banc ]; then
        while IFS='=' read -r _k _v; do
            case "$_k" in ''|\#*|*[!A-Za-z0-9_]*) continue ;; esac
            [ -n "${!_k+x}" ] || export "$_k=$_v"
        done < /etc/default/osmo-banc
        unset _k _v
    fi
    : "${BANC_VOCODEUR:=rom}"; export BANC_VOCODEUR
    # --gapk with --ms-magnetite: no L23 mobile for GAPK, the voice is coded by
    # the bridge (pont/voix_hote.py, libgsm); the DSP only does the channel
    # (CALYPSO_VSP=0).
    if [ "$BANC_VOCODEUR" = hote ] && [ -n "${MS_MAGNETITE:-}" ]; then
        : "${PONT_VOIX_HOTE:=1}"; export PONT_VOIX_HOTE
    fi
    : "${CALYPSO_VSP:=1}";     export CALYPSO_VSP
    # The rest of the --vocodeur-rom profile, even without
    # /etc/default/osmo-banc: the FR codec emulator flags and PONT_UL_RAW_TCH.
    # Without them the ROM receives the microphone but codes the silence
    # frame, and the 600 echo test stays mute. Same values as
    # scripts/dsp-rom-max.sh profile --vocodeur-rom (the default).
    if [ "$BANC_VOCODEUR" = rom ]; then
        for _kv in CALYPSO_NORM_TC=0 CALYPSO_C54X_BCTC_NORM=1 PONT_UL_RAW_TCH=1 \
                   CALYPSO_C54X_BCD_CARRY=1 CALYPSO_C54X_OVM_LOGIQUE=1 CALYPSO_MAC=1 \
                   CALYPSO_C54X_BCD_TC=1 CALYPSO_C54X_BCTC_COMBO=1; do
            _k="${_kv%%=*}"; [ -n "${!_k+x}" ] || export "$_kv"
        done
        unset _kv _k
    fi
    : "${OSMO_DSP_PERF:=1}"; export OSMO_DSP_PERF
    if [ "$OSMO_DSP_PERF" = 1 ]; then . "$HERE/perf.sh"; fi
    RUN_ARGS+=(--skip "$DSP_MODULES_RETIRES" --no-attach)
    if [ $DRY -eq 1 ]; then
        say_begin "Phases 2 a 5"
        say_end " -- " "$C_DIM" "Phases 2 a 5" "dry-run"
        printf '  2 OPERATEUR  CALYPSO_PROFILE=%s bash %s %s\n' "$CALYPSO_PROFILE" "$RUN_SH" "${RUN_ARGS[*]}"
        printf '  3-5 DSP, QOSMO, NORF  MODE=dsp PONT=%s IQ=%s INSNS=%s LOCKSTEP=%s BANC_VOCODEUR=%s%s%s bash %s --dsp | --qosmo | --norf\n' \
            "$PONT" "$IQ" "$INSNS" "$LOCKSTEP" "$BANC_VOCODEUR" \
            "${QEMU_ICOUNT:+ QEMU_ICOUNT=$QEMU_ICOUNT}" \
            "$([ "${ASSEMBLY_LOGS:-0}" = 1 ] && echo " ASSEMBLY_LOGS=1")" "$BANC_DSP"
        if [ "$OSMO_DSP_PERF" = 1 ]; then
            printf '     perf.sh : PONT_DSP_SLICE=%s CALYPSO_PONT_EVENT_WAKE=%s CALYPSO_REJEU_ENREG=%s\n' \
                "$PONT_DSP_SLICE" "$CALYPSO_PONT_EVENT_WAKE" "$CALYPSO_REJEU_ENREG"
        fi
        [ "${OSMO_TRX:-0}" = 1 ] && printf '     OSMO_TRX=1 : trx.highram.elf + transceiver --no-sync (pas de mobile, pas de pont) ; %s\n' "$(trx_ts_desc)"
        [ "${OSMO_TRX_TS1:-0}" = 1 ] && printf '     OSMO_TRX_TS1=1 : INSTANCE=3 OSMO_TRX_PHONE=2 bash %s   (le 2e Calypso TRX, TS1, avant le transceiver)\n' "$BANC_DSP"
        # Classic BTS (--bts-classic or default): the mobile is on the bridge,
        # Magnetite through FIRMWARE_FLASH.
        [ "${OSMO_TRX:-0}" != 1 ] && printf '     BTS classique : osmo-bts-trx <-> pont_dsp.py ; mobile %s\n' \
            "$([ -n "${MS_MAGNETITE:-}" ] && echo "Magnetite (FIRMWARE_FLASH=$MAGNETITE_FLASH)" || echo "osmocom-bb (mobile + layer1)")"
        [ "${OSMO_TRX:-0}" = 1 ] && [ "${MS_AIR:-0}" = 1 ] && printf '  3. INSTANCE=2 AIR=1 MODE=dsp %sbash %s   (le mobile par l air, quand le firmware trx est en mode BTS)\n' "${MS_MAGNETITE:+FIRMWARE_FLASH=$MAGNETITE_FLASH }" "$BANC_DSP"
        exit 0
    fi
    # The instance 1 mobile reads mobile_pont.cfg as is (run.sh only rewrites
    # instances 2+). Rewritten by start.sh --configure (conf_ecrasable):
    #  - its BTS (--ms-bts), otherwise FBSB fails in a loop in the
    #    multi-operator containers - also when --ms-bts is given;
    #  - its SIM (imsi, ki, rplmn), taken from mobile.cfg, the card generated
    #    per operator, so that the HLR of the operator knows the IMSI.
    # Everything through lib/ms-cfg.sh.
    _cfg_pont="$(dirname "$BANC_DSP")/mobile_pont.cfg"
    _sim_src="$BB_DIR/mobile.cfg"
    if [ -w "$_cfg_pont" ] && conf_ecrasable "$_cfg_pont"; then
        _sim=()
        if [ -r "$_sim_src" ]; then
            for _k in imsi ki rplmn; do
                _v="$(ms_cfg_lire "$_sim_src" "$_k")" && _sim+=("$_k=$_v")
            done
        fi
        ms_cfg_ecrire "$_cfg_pont" "bts=$MS_BTS" "${_sim[@]}"
    elif [ -w "$_cfg_pont" ] && [ "${MS_BTS_CHOISI:-0}" = 1 ]; then
        conf_garde "$_cfg_pont" "SIM du mobile du banc DSP"
        ms_cfg_ecrire "$_cfg_pont" "bts=$MS_BTS"
    else
        conf_garde "$_cfg_pont" "BTS et SIM du mobile du banc DSP"
    fi
    unset _cfg_pont _sim_src _sim _k _v
    # ── [2026-12-02] THE THREE PHASES, SAID. The full start (the red phone of
    # the dock, osmo-banc.service) is the same three steps as start_core.sh,
    # start_ran.sh and start_ms.sh, one after the other: each is announced by
    # a banner in the launch window and in the journal. « sur », not a slash:
    # the progress bar of the window reads the [n/m] markers of run.sh.
    phase_dire() {   # phase_dire N "TITLE" "what it brings up"
        printf '\n%s══════ PHASE %s sur 3 : %s ══════%s\n       %s\n' "${C_OK:-}" "$1" "$2" "${C_Z:-}" "$3"
    }
    # ── [2026-12-02] ONE PHASE ONLY (OSMO_PHASE=core|ran|ms: start_core.sh,
    # start_ran.sh, start_ms.sh). The same environment as the full start, set
    # above; then only that perimeter is launched, and nothing below it is
    # touched: the radio needs the core, the mobile needs the radio.
    #   core  the network (run.sh of the fork, without the Calypso chain)
    #   ran   --bts: the Calypso that IS the radio of the BTS (instance 1).
    #         Classic BTS (osmo-bts-trx + bridge): the radio belongs to the
    #         core, there is nothing to start here.
    #   ms    --bts: the mobile over the air (instance 2). Classic BTS: the
    #         mobile and its bridge (instance 1).
    if [ "${OSMO_PHASE:-tout}" != tout ]; then
        case "$OSMO_PHASE" in
            core)
                phase_dire 1 "COEUR DE RESEAU" "HLR, MSC, BSC, STP, MGW, SGSN, GGSN, Asterisk (start_core.sh)"
                audio_start
                say_begin "Coeur de reseau (sans $DSP_MODULES_RETIRES)"
                if ! env CALYPSO_PROFILE="$CALYPSO_PROFILE" bash "$RUN_SH" "${RUN_ARGS[@]}"; then
                    say_end " KO " "$C_KO" "Coeur de reseau" "le plan du fork a echoue"
                    exit 1
                fi
                banc_apres_lancement
                say_end " OK " "$C_OK" "Coeur de reseau" "profil=$CALYPSO_PROFILE ; ensuite : start_ran.sh puis start_ms.sh"
                exit 0 ;;
            ran)
                if [ "${OSMO_TRX:-0}" != 1 ]; then
                    say_begin "Radio"
                    say_end " -- " "$C_DIM" "Radio" "BTS classique : la radio (osmo-bts-trx) fait partie du coeur, rien a lancer ici (--bts pour le Calypso radio)"
                    exit 0
                fi
                phase_dire 2 "RADIO" "le Calypso emule qui est la radio de la BTS (start_ran.sh)"
                say_begin "Radio (Calypso TRX, instance 1)"
                bash "$BANC_DSP" || { say_end " KO " "$C_KO" "Radio (Calypso TRX, instance 1)" "voir /tmp/c54x-pont"; exit 1; }
                say_end " OK " "$C_OK" "Radio (Calypso TRX, instance 1)" "$(trx_ts_desc) ; ensuite : start_ms.sh"
                exit 0 ;;
            ms)
                phase_dire 3 "MOBILE" "le telephone emule : DSP, layer1, mobile (start_ms.sh)"
                if [ "${OSMO_TRX:-0}" = 1 ]; then
                    say_begin "Mobile par l'air (instance 2)"
                    _ok=0
                    for _i in $(seq 1 "${OSMO_TRX_BTS_ATTENTE:-150}"); do
                        grep -aq 'BTS MODE: [0-9]* [1-9]' /tmp/c54x-pont/osmocon.log 2>/dev/null && { _ok=1; break; }
                        sleep 1
                    done
                    [ "$_ok" = 1 ] && say_end " OK " "$C_OK" "Mobile par l'air (instance 2)" "radio en mode BTS apres ${_i}s" \
                        || say_end " !! " "$C_KO" "Mobile par l'air (instance 2)" "la radio n'est pas en mode BTS (start_ran.sh lance ?) ; on lance quand meme"
                    exec env -u FIRMWARE_ELF -u FIRMWARE_BIN ${FIRMWARE_SRC:+FIRMWARE_ELF="$FIRMWARE_ELF"} \
                        ${MS_MAGNETITE:+FIRMWARE_FLASH="$MAGNETITE_FLASH"} \
                        INSTANCE=2 AIR=1 OSMO_TRX=0 ${SAP_DSP_MOBILE_CFG:+MOBILE_CFG="$SAP_DSP_MOBILE_CFG"} bash "$BANC_DSP"
                fi
                exec env ${MS_MAGNETITE:+FIRMWARE_FLASH="$MAGNETITE_FLASH"} ${SAP_DSP_MOBILE_CFG:+MOBILE_CFG="$SAP_DSP_MOBILE_CFG"} bash "$BANC_DSP" ;;
            *)  echo "[start.sh] OSMO_PHASE inconnu : $OSMO_PHASE (core | ran | ms)" >&2; exit 2 ;;
        esac
    fi
    # ══ THE START, PHASE BY PHASE (phase 1, CONFIGURATION, was startup_scripts 01-13) ══
    #   2 OPERATEUR  operateur/run.sh, without the Calypso chain ($DSP_MODULES_RETIRES)
    #   3 DSP        c54x_exe/run.sh --dsp     dspcon: c54x_exe on the ROM of the DSP
    #   4 QOSMO      c54x_exe/run.sh --qosmo   qosmocon: QEMU -M calypso joined to the DSP + romload, the mobile
    #   5 NORF       c54x_exe/run.sh --norf    norf: the bridge to osmo-bts-trx (or the air), the voice port
    # The bridge comes LAST: it slaves its clock to the DSP's (pont/trx.py), which must be there.
    # MODE=dsp is exported above and overrides the profile's. --sap: the "sim sap" copy of
    # mobile_pont.cfg, for the bench only. --ms-magnetite: FIRMWARE_FLASH replaces layer1.
    phase_banc 2 "OPERATEUR" "STP HLR MGW MSC BSC GGSN SGSN PCU Asterisk SMSC, BTS ($RUN_SH)"
    audio_start
    say_begin "Operateur (sans $DSP_MODULES_RETIRES)"
    if ! env CALYPSO_PROFILE="$CALYPSO_PROFILE" bash "$RUN_SH" "${RUN_ARGS[@]}"; then
        say_end " KO " "$C_KO" "Operateur" "operateur/run.sh a echoue, chaine Calypso non lancee"
        exit 1
    fi
    say_end " OK " "$C_OK" "Operateur" "profil=$CALYPSO_PROFILE"
    # the BTS and what the operator launched outside systemd: their cpus and their nice (13-isolation.sh)
    banc_apres_lancement
    chaine_calypso() {   # chaine_calypso [env VAR=...]: phases 3, 4, 5 of one Calypso (c54x_exe/run.sh)
        local d=(env "$@" ${MS_MAGNETITE:+FIRMWARE_FLASH="$MAGNETITE_FLASH"} ${SAP_DSP_MOBILE_CFG:+MOBILE_CFG="$SAP_DSP_MOBILE_CFG"} bash "$BANC_DSP")
        phase_banc 3 "DSP" "dspcon : c54x_exe sur la ROM du DSP (INSNS=$INSNS LOCKSTEP=$LOCKSTEP IQ=$IQ perf=$OSMO_DSP_PERF)"
        "${d[@]}" --dsp || return 1
        phase_banc 4 "QOSMO" "qosmocon : QEMU -M calypso rejoint le DSP, romload, puis $([ "${OSMO_TRX:-0}" = 1 ] && echo "le transceiver ($(trx_ts_desc))" || echo "le mobile")"
        "${d[@]}" --qosmo || return 1
        phase_banc 5 "NORF" "norf : $([ "${OSMO_TRX:-0}" = 1 ] && echo "rien (le transceiver tient 5700-5702)" || echo "le pont vers osmo-bts-trx"), le port voix"
        "${d[@]}" --norf || return 1
        printf '\n  journaux : /tmp/c54x-pont   suivre : %s --logs   arreter : start.sh --stop\n' "$BANC_DSP"
    }
    chaine_calypso || exit 1
    # --bts --ms: the chain above is the BTS radio (trx firmware, instance 1). Once it has switched
    # to BTS mode (osmo-bts-trx sent POWERON: "BTS MODE: 7 514" in osmocon.log), the mobile over
    # the air: instance 2, its whole chain (DSP, qosmo, air). Explicit OSMO_TRX=0 (instance 2 must
    # not start a second transceiver); the stock layer1 (an explicit FIRMWARE_SRC keeps precedence).
    if [ "${OSMO_TRX:-0}" = 1 ] && [ "${MS_AIR:-0}" = 1 ]; then
        say_begin "Mobile par l'air (instance 2)"
        _ok=0
        for _i in $(seq 1 "${OSMO_TRX_BTS_ATTENTE:-150}"); do
            grep -aq 'BTS MODE: [0-9]* [1-9]' /tmp/c54x-pont/osmocon.log 2>/dev/null && { _ok=1; break; }
            sleep 1
        done
        if [ "$_ok" = 1 ]; then
            say_end " OK " "$C_OK" "Mobile par l'air (instance 2)" "firmware trx en mode BTS apres ${_i}s"
        else
            say_end " !! " "$C_KO" "Mobile par l'air (instance 2)" "le firmware trx n'est pas en mode BTS (osmo-bts-trx absente ?) ; on lance quand meme"
        fi
        sleep 10
        chaine_calypso -u FIRMWARE_ELF -u FIRMWARE_BIN ${FIRMWARE_SRC:+FIRMWARE_ELF="$FIRMWARE_ELF"} INSTANCE=2 AIR=1 OSMO_TRX=0 || exit 1
    fi
    exit 0
fi
