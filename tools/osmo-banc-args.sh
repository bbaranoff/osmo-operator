#!/bin/bash
# =============================================================================
# osmo-banc-args.sh - HOW THE BENCH STARTS, kept: the WAN and LoRa options of
# OSMO_BANC_ARGS in /etc/default/osmo-banc (read by osmo-banc.service, i.e. by
# every « start the bench » button). The other words of that line, and the
# other lines of the file, are left as they are.
#
#   osmo-banc-args.sh lire                   wan=N|non hub=IP lora=N|non port=DEV|auto voc=rom|gapk ms=osmocom|magnetite asm=oui|non
#   osmo-banc-args.sh wan N [HUB_IP]         --wan --node N --hub-ip HUB (10.99.0.1)
#   osmo-banc-args.sh wan non
#   osmo-banc-args.sh lora 1|2 [PORT]        --lora N [--lora-port=PORT]
#   osmo-banc-args.sh lora non
#   osmo-banc-args.sh vocodeur rom|gapk      rom (the default: the DSP ROM codes the voice, no
#                                            option) | gapk (--gapk: the host codes it - osmo-gapk
#                                            in the osmocom mobile, the bridge for --ms-magnetite)
#   osmo-banc-args.sh telephone osmocom|magnetite
#                                            the phone of the bench: osmocom (layer1 + mobile, no option) |
#                                            magnetite (--bts-classique --ms-magnetite --gapk: the TI
#                                            firmware on the bridge, its voice coded by the host)
#   osmo-banc-args.sh asm oui|non            --assembly-logs: the asm trace of the emulated ARM (QEMU -d
#                                            in_asm + the ring of executed blocks, /var/tmp/c54x-pont)
#   osmo-banc-args.sh profil                 the whole line: THE COMMON PROFILE of the bench
#   osmo-banc-args.sh ecrire OPTION...       writes the whole line (start.sh options)
#   osmo-banc-args.sh reset                  empties it: the default bench (classic BTS, osmocom
#                                            mobile, DSP ROM vocoder)
# [2026-12-04] THE COMMON PROFILE: every start of the bench follows this line - the red phone,
# « Demarrer le banc » of osmo-gtk (whose settings menu shows, writes and resets it), launch.sh,
# and start.sh run without a set-up option. start.sh --regen-conf OPTION... writes it too.
# Taken into account at the NEXT start of the bench (nothing is restarted here).
# =============================================================================
set -u
F="${OSMO_BANC_DEFAULT:-/etc/default/osmo-banc}"
err() { echo "  ✗ $*" >&2; exit 1; }

lus() { sed -n 's/^OSMO_BANC_ARGS=//p' "$F" 2>/dev/null | tail -1 | sed 's/^"\(.*\)"$/\1/; s/^'"'"'\(.*\)'"'"'$/\1/'; }

sans() {   # sans wan|lora : the words of the line without that family
    local w saut=0 out=()
    for w in $(lus); do
        [ "$saut" = 1 ] && { saut=0; continue; }
        case "$1:$w" in
            wan:--wan) continue ;;
            wan:--node|wan:--hub-ip) saut=1; continue ;;
            wan:--node=*|wan:--hub-ip=*) continue ;;
            lora:--lora) saut=1; continue ;;
            lora:--lora=*|lora:--lora-port=*) continue ;;
            voc:--gapk|voc:--vocodeur-hote|voc:--vocoder-rom|voc:--vocodeur-rom) continue ;;
            ms:--ms-magnetite|ms:--bts-classique|ms:--bts-classic) continue ;;
            asm:--assembly-logs) continue ;;
        esac
        out+=("$w")
    done
    echo "${out[*]:-}"
}

ecrire() {   # ecrire "words"
    local v; v="$(echo "$1" | sed 's/^ *//; s/ *$//; s/  */ /g')"
    [ "$(id -u)" = 0 ] || err "root requis"
    touch "$F" || err "impossible d ecrire $F"
    if grep -q '^OSMO_BANC_ARGS=' "$F"; then
        sed -i "s|^OSMO_BANC_ARGS=.*|OSMO_BANC_ARGS=\"$v\"|" "$F"
    else
        printf 'OSMO_BANC_ARGS="%s"\n' "$v" >> "$F"
    fi
    echo "  ✓ demarrage du banc : ${v:-(aucune option)}   [$F] - pris en compte au prochain demarrage"
}

case "${1:-}" in
    lire)
        a=" $(lus) "
        w=non; h=10.99.0.1; l=non; p=auto
        [[ "$a" == *" --wan "* ]] && w="$(echo "$a" | sed -n 's/.* --node[ =]\([0-9]*\).*/\1/p')" && w="${w:-1}"
        hh="$(echo "$a" | sed -n 's/.* --hub-ip[ =]\([0-9.]*\).*/\1/p')"; [ -n "$hh" ] && h="$hh"
        ll="$(echo "$a" | sed -n 's/.* --lora[ =]\([12]\).*/\1/p')"; [ -n "$ll" ] && l="$ll"
        pp="$(echo "$a" | sed -n 's/.* --lora-port=\([^ ]*\).*/\1/p')"; [ -n "$pp" ] && p="$pp"
        v=rom; [[ "$a" == *" --gapk "* || "$a" == *" --vocodeur-hote "* ]] && v=gapk
        m=osmocom; [[ "$a" == *" --ms-magnetite "* ]] && m=magnetite
        s=non; [[ "$a" == *" --assembly-logs "* ]] && s=oui
        echo "wan=$w hub=$h lora=$l port=$p voc=$v ms=$m asm=$s" ;;
    wan)
        if [ "${2:-}" = non ]; then ecrire "$(sans wan)"; exit 0; fi
        [[ "${2:-}" =~ ^[0-9]{1,3}$ ]] && [ "$2" -ge 1 ] && [ "$2" -le 254 ] || err "wan N (1..254) ou wan non"
        hub="${3:-10.99.0.1}"
        [[ "$hub" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || err "adresse du hub invalide : $hub"
        ecrire "$(sans wan) --wan --node $2 --hub-ip $hub" ;;
    lora)
        if [ "${2:-}" = non ]; then ecrire "$(sans lora)"; exit 0; fi
        [[ "${2:-}" =~ ^[12]$ ]] || err "lora 1|2 [PORT] ou lora non"
        port="${3:-}"
        [ -z "$port" ] || [[ "$port" =~ ^/dev/[A-Za-z0-9_./:-]+$ ]] || err "port serie invalide : $port"
        ecrire "$(sans lora) --lora $2${port:+ --lora-port=$port}" ;;
    vocodeur)
        case "${2:-}" in
            rom)  ecrire "$(sans voc)" ;;
            gapk) ecrire "$(sans voc) --gapk" ;;
            *)    err "vocodeur rom|gapk" ;;
        esac ;;
    telephone)
        case "${2:-}" in
            osmocom)   ecrire "$(sans ms)" ;;
            # the voice of a Magnetite is coded by the host: --gapk goes with it
            magnetite) ecrire "$(sans ms | sed 's/--gapk//g; s/--vocodeur-hote//g; s/--vocoder-rom//g; s/--vocodeur-rom//g') --bts-classique --ms-magnetite --gapk" ;;
            *)         err "telephone osmocom|magnetite" ;;
        esac ;;
    asm)
        case "${2:-}" in
            oui) ecrire "$(sans asm) --assembly-logs" ;;
            non) ecrire "$(sans asm)" ;;
            *)   err "asm oui|non" ;;
        esac ;;
    profil) lus ;;
    ecrire)
        shift
        for w in "$@"; do
            case "$w" in *[\"\'\|\\\$\`\;\&]*) err "caractere refuse dans « $w »" ;; esac
        done
        ecrire "$*" ;;
    reset) ecrire "" ;;
    *) sed -n '8,27p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
