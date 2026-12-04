# 07-plan-mobile.sh - part of start.sh (mobile plan summary)
# Sourced by start.sh in the main shell: same order, same variables.
printf '  %sPLMN MS%s    MCC %s  MNC %s  operateur %s  ->  IMSI %s / %s\n' \
    "${C_DIM:-}" "${C_Z:-}" "$MS_MCC" "$MS_MNC" "$MS_OP_ID" "$(ms_imsi 1)" "$(ms_imsi 2)"
printf '  %sradio%s      BTS 0 ARFCN %s   BTS 1 ARFCN %s (side-car, unit-id %s)   mobiles sur la BTS %s (--ms-bts)\n' \
    "${C_DIM:-}" "${C_Z:-}" "$MS_ARFCN1" "$MS_ARFCN2" "$SC_UNIT_ID" "$MS_BTS"
