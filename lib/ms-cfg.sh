#!/bin/bash
# =============================================================================
#  lib/ms-cfg.sh - THE PARAMETERS OF A MOBILE, IN ONE PLACE.
#
#  Until 2026-12-04 each launcher computed and wrote the parameters of the
#  osmocom-bb « mobile » configs on its own (06-banc-dsp-menu, 13-adresses,
#  14-demarrage, update.sh, c54x_exe/run.sh, tools/osmo-ms-ajouter.sh,
#  tools/osmo-firmware-seul.sh): five copies of the IMSI formula, four of the
#  stick, three of the sockets. They all call this file now.
#
#  THE PLAN (who is who)
#    ms_op                    the operator (MS_OP_ID, OPERATOR_ID, radio-plan, 1)
#    ms_mcc / ms_mnc          the PLMN the BSC broadcasts (osmo-bsc.cfg), else 001 / op
#    ms_imsi N                MCC MNC <op on 4> <N on 6>
#    ms_ki N                  00 11 .. dd <N> <op>
#    ms_vty N                 4247 + 100 * (N - 1)
#    ms_imei                  random, Luhn digit computed
#    ms_bts_arfcn [B]         ARFCN of BTS B: 0 main cell, 1 side-car (default $MS_BTS, 0)
#
#  THE FILE
#    ms_cfg_ecrire FILE key=value...    writes the parameters in FILE
#    ms_cfg_copier SRC DST key=value... DST = SRC with those parameters
#    ms_cfg_lire FILE key               reads one back
#  keys: bts=B  stick=ARFCN|aucun  imsi  ki  rplmn  imei  vty  l2  sap  data
#        sim=test|sap|reader  alsa_out  alsa_in
#  bts=B writes the stick AND switches on the band of that ARFCN: a stick on a
#  band the mobile does not support makes gsm322_cs_powerscan loop at 100% CPU.
#
#  Run: lib/ms-cfg.sh imsi N | ki N | vty N | arfcn [B]
#       lib/ms-cfg.sh ecrire FILE key=value...   (copier SRC DST ..., lire FILE key)
# -----------------------------------------------------------------------------

_ms_d() { echo "${OSMOCOM_CFG:-/etc/osmocom}"; }
_ms_plan() { sed -n "s/^$1=\"\{0,1\}\([^\"]*\)\"\{0,1\}\$/\1/p" "$(_ms_d)/radio-plan.env" 2>/dev/null | tail -1; }

ms_op() {
    local o="${MS_OP_ID:-${OPERATOR_ID:-$(_ms_plan OPERATOR_ID)}}"
    [[ "$o" =~ ^[0-9]+$ ]] || o=1
    echo "$o"
}
# Only digits count: a template not regenerated yet holds __MCC__ / __MNC__.
ms_mcc() {
    local m="${MS_MCC:-$(awk '$1=="network" && $2=="country" && $3=="code" {print $4; exit}' "$(_ms_d)/osmo-bsc.cfg" 2>/dev/null)}"
    [[ "$m" =~ ^[0-9]{3}$ ]] || m=001
    echo "$m"
}
ms_mnc() {
    local m="${MS_MNC:-$(awk '$1=="mobile" && $2=="network" && $3=="code" {print $4; exit}' "$(_ms_d)/osmo-bsc.cfg" 2>/dev/null)}"
    [[ "$m" =~ ^[0-9]{2,3}$ ]] || m="$(printf '%02d' "$(ms_op)")"
    echo "$m"
}
ms_imsi() { printf '%s%s%04d%06d' "$(ms_mcc)" "$(ms_mnc)" "$(ms_op)" "$1"; }
ms_ki()   { printf '00 11 22 33 44 55 66 77 88 99 aa bb cc dd %02x %02x' "$1" "$(ms_op)"; }
ms_vty()  { echo $(( 4247 + 100 * ($1 - 1) )); }
ms_imei() {
    local body d i sum=0 dbl
    body="35892500$(printf '%06d' "$(( (RANDOM << 15 | RANDOM) % 1000000 ))")"
    for (( i = ${#body} - 1; i >= 0; i-- )); do
        d=${body:i:1}
        if [ $(( (${#body} - 1 - i) % 2 )) -eq 0 ]; then
            dbl=$(( d * 2 )); [ "$dbl" -gt 9 ] && dbl=$(( dbl - 9 )); sum=$(( sum + dbl ))
        else
            sum=$(( sum + d ))
        fi
    done
    printf '%s%d' "$body" "$(( (10 - sum % 10) % 10 ))"
}

# The ARFCN of BTS B: the environment (globals.conf, the launcher), then the
# radio plan written by generate_configs.sh, then the BSC config itself.
ms_bts_arfcn() {
    local n="${1:-${MS_BTS:-0}}" var a
    case "$n" in
        0) var=PLAN_ARFCN ;;
        1) var=PLAN_ARFCN_BTS1 ;;
        *) echo "ms-cfg : BTS $n inconnue (0 = principale, 1 = side-car)" >&2; return 1 ;;
    esac
    a="${!var:-}"
    [[ "$a" =~ ^[0-9]+$ ]] || a="$(_ms_plan "$var")"
    [[ "$a" =~ ^[0-9]+$ ]] || a="$(awk -v b=" bts $n" '$0==b{t=1} t && $1=="arfcn"{print $2; exit}' "$(_ms_d)/osmo-bsc.cfg" 2>/dev/null)"
    [[ "$a" =~ ^[0-9]+$ ]] || { echo "ms-cfg : ARFCN de la BTS $n introuvable (radio-plan.env, osmo-bsc.cfg)" >&2; return 1; }
    echo "$a"
}

# _ms_ligne FILE KEYWORD VALUE [AFTER]: « KEYWORD VALUE » in place of the
# existing line (its indentation kept), or added after the line AFTER.
_ms_ligne() {
    local f="$1" k="$2" v="${3//|/\\|}" apres="${4:-}"
    if grep -qE "^[[:space:]]*$k( |\$)" "$f"; then
        sed -i "s|^\([[:space:]]*\)$k\( .*\)\{0,1\}\$|\1$k $v|" "$f"
    elif [ -n "$apres" ] && grep -qE "^[[:space:]]*$apres( |\$)" "$f"; then
        sed -i "0,/^\([[:space:]]*\)$apres\( .*\)\{0,1\}\$/s||&\n\1$k $v|" "$f"
    else
        echo "ms-cfg : $f : pas de ligne « $k »${apres:+ ni « $apres »}" >&2; return 1
    fi
}

ms_cfg_ecrire() {
    local f="$1" kv k v a b; shift
    [ -w "$f" ] || { echo "ms-cfg : $f absent ou protege en ecriture" >&2; return 1; }
    for kv in "$@"; do
        k="${kv%%=*}"; v="${kv#*=}"
        case "$k" in
            bts)   a="$(ms_bts_arfcn "$v")" || return 1
                   ms_cfg_ecrire "$f" "stick=$a" || return 1
                   if   [ "$a" -le 124 ];                      then b="p-gsm e-gsm"
                   elif [ "$a" -ge 975 ] && [ "$a" -le 1023 ]; then b="e-gsm"
                   elif [ "$a" -ge 512 ] && [ "$a" -le 885 ];  then b="dcs"
                   else b=""; fi
                   for b in $b; do sed -i "s|^\([[:space:]]*\)no $b\$|\1$b|" "$f"; done ;;
            stick) if [ "$v" = aucun ]; then sed -i '/^[[:space:]]*stick /d' "$f"
                   else _ms_ligne "$f" stick "$v" tx-power || return 1; fi ;;
            imsi)  _ms_ligne "$f" imsi "$v" || return 1 ;;
            ki)    _ms_ligne "$f" ki "comp128 $v" || return 1 ;;
            rplmn) _ms_ligne "$f" rplmn "$v" || return 1 ;;
            imei)  _ms_ligne "$f" imei "$v 0" || return 1 ;;
            vty)   sed -i "s|^\([[:space:]]*bind 127\.0\.0\.1\) [0-9]*\$|\1 $v|" "$f" ;;
            l2)    _ms_ligne "$f" layer2-socket "$v" || return 1 ;;
            sap)   _ms_ligne "$f" sap-socket "$v" layer2-socket || return 1 ;;
            data)  sed -i "s#/tmp/ms_data[_0-9]*\\b#$v#g" "$f" ;;
            sim)   sed -i "s#^\([[:space:]]*\)sim \(sap\|test\|reader\)\$#\1sim $v#" "$f" ;;
            alsa_out) _ms_ligne "$f" alsa-output-dev "$v" || return 1 ;;
            alsa_in)  _ms_ligne "$f" alsa-input-dev "$v" || return 1 ;;
            *) echo "ms-cfg : parametre inconnu « $k »" >&2; return 1 ;;
        esac
    done
}

ms_cfg_copier() {
    local src="$1" dst="$2"; shift 2
    [ -r "$src" ] || { echo "ms-cfg : $src illisible" >&2; return 1; }
    [ "$src" -ef "$dst" ] 2>/dev/null || cp -f "$src" "$dst" || return 1
    ms_cfg_ecrire "$dst" "$@"
}

ms_cfg_lire() {
    local f="$1" k="$2" l
    case "$k" in
        vty) sed -n 's/^[[:space:]]*bind 127\.0\.0\.1 \([0-9]*\)$/\1/p' "$f" | head -1; return ;;
        ki)  k="ki comp128" ;;
        l2)  k=layer2-socket ;;
        sap) k=sap-socket ;;
    esac
    l="$(grep -m1 -E "^[[:space:]]*$k " "$f")" || return 1
    l="${l#"${l%%[![:space:]]*}"}"; echo "${l#"$k "}"
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
    c="${1:-}"; shift 2>/dev/null
    case "$c" in
        imsi|ki|vty) "ms_$c" "${1:?N}" ;;
        arfcn)  ms_bts_arfcn "${1:-}" ;;
        ecrire) ms_cfg_ecrire "$@" ;;
        copier) ms_cfg_copier "$@" ;;
        lire)   ms_cfg_lire "$@" ;;
        *) sed -n '2,32p' "$0" >&2; exit 2 ;;
    esac
fi
