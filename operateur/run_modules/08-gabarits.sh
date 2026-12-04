# run_modules/08-gabarits.sh - the templates of the operator, RENDERED once (lib/gabarits.sh gab_rendre).
#
# [2026-12-04] It no longer installs the whole set: each module poses its own files
# (MOD_CONFIG[slug], run.sh -> gab_poser, before the module's check). This one poses only what
# no module claims (the helper scripts of /etc/osmocom, radio-plan.env...) and /etc/asound.conf.
# start.sh --configure / --regen still rewrite the whole set in phase 1 (11-regen-configs.sh).
MOD_REGISTER gabarits "Gabarits de configuration du cœur"
MOD_REQUIRED[gabarits]=0
MOD_DEPS[gabarits]="config"
MOD_TIMEOUT[gabarits]=20

MOD_ENABLED_IF[gabarits]='[ "${NO_OSMO_START:-0}" != 1 ]'

: "${EGPRS_DIR:=${NITB_ROOT}}"
: "${EGPRS_LIB:=$EGPRS_DIR/lib/gabarits.sh}"
: "${OPERATOR_ID:=1}"
: "${MCC:=001}"
: "${MNC:=01}"
: "${OPERATOR_NAME:=OsmoDirect}"
: "${ENCRYPTION:=a5 0}"


mod_gabarits_check() {
    if [ ! -d "$EGPRS_DIR/configs" ]; then
        mod_hint "posez EGPRS_DIR=<racine osmo_egprs> si l'arborescence a bougé"
        mod_skip "osmo_egprs introuvable ($EGPRS_DIR) : les gabarits ne sont pas de ce dépôt"
        return $MOD_RC_SKIP
    fi
    if [ ! -r "$EGPRS_LIB" ]; then
        mod_hint "la bibliothèque est l'extraction de start-direct.sh.legacy L174-258 ; elle doit accompagner osmo_egprs"
        mod_fail "bibliothèque de gabarits absente : $EGPRS_LIB"
        return $MOD_RC_FAIL
    fi
    if [ "$(id -u)" -ne 0 ]; then
        mod_fail "root requis pour écrire dans ${OSMOCOM_CFG:-/etc/osmocom} et /etc/asterisk"
        return $MOD_RC_FAIL
    fi
    if [ "${N_OPERATORS:-1}" -gt 1 ]; then
        mod_hint "le multi-opérateur pose une configuration par netns ; aucun module du cœur ne démarre encore dans un netns"
        mod_fail "N_OPERATORS=${N_OPERATORS} : ce module ne sait poser que le mono-opérateur (cf. POURQUOI 4)"
        return $MOD_RC_FAIL
    fi
    mod_ok
}

mod_gabarits_status() { return $MOD_RC_FAIL; }

mod_gabarits_start() {
    local cip gw inter_shutdown="shutdown" multi="/etc/osmocom/osmo-multi.conf" f n=0
    cip="$(op_private_ip "$OPERATOR_ID")"
    gw="$(op_private_gw "$OPERATOR_ID")"
    if [ -r "$multi" ] && grep -q '^MULTI_HUB_IP=' "$multi" 2>/dev/null; then
        inter_shutdown=""
        mod_say "inter-STP déclaré (osmo-multi.conf) : ASP as-inter laissé ACTIF"
    fi
    mod_say "opérateur $OPERATOR_ID · MCC/MNC ${MCC}/${MNC} · chiffrement « ${ENCRYPTION} »"
    mod_say "rendu     : $EGPRS_DIR/configs -> $(gab_rendu)"
    ( cd "$EGPRS_DIR" && gab_rendre "$cip" "$gw" "$OPERATOR_ID" \
        "1.1.1" "1.1.2" "1.1.3" "$MCC" "$MNC" "$OPERATOR_NAME" \
        "${INTER_STP_IP:-127.0.0.1}" "$inter_shutdown" "1" ) || {
        mod_fail "le rendu des gabarits a échoué (détail dans le journal du module)"; return $MOD_RC_FAIL; }
    # what no module claims: posed here
    local reclames=" ${MOD_CONFIG[*]} "
    for f in $(gab_fichiers); do
        case "$reclames" in *" $f "*) continue ;; esac
        gab_poser "$f" && n=$((n + 1))
    done
    mod_say "$n fichiers communs (sans module) traités ; chaque module pose les siens"
    if [ -f "$EGPRS_DIR/configs/asound.conf" ] && { [ ! -f /etc/asound.conf ] || [ "${GAB_ECRASER:-0}" = 1 ]; }; then
        cp -f "$EGPRS_DIR/configs/asound.conf" /etc/asound.conf && mod_say "/etc/asound.conf posé"
    fi
    mod_ok
}

# the RENDERED files: every token substituted, the requested encryption in BSC and MSC
mod_gabarits_wait() {
    local d f restants=""
    d="$(gab_rendu)/osmocom"
    for f in "$d"/*.cfg; do
        [ -f "$f" ] || continue
        grep -qE '__[A-Z0-9_]+__' "$f" 2>/dev/null && \
            restants="$restants ${f##*/}:$(grep -oE '__[A-Z0-9_]+__' "$f" | sort -u | tr '\n' ',')"
    done
    if [ -n "$restants" ]; then
        mod_hint "ces jetons n'ont pas de valeur dans apply_config_templates (generate_configs.sh)"
        mod_fail "jetons non substitués :$restants"
        return $MOD_RC_FAIL
    fi
    for f in "$d/osmo-bsc.cfg" "$d/osmo-msc.cfg"; do
        grep -qF "$ENCRYPTION" "$f" 2>/dev/null || {
            mod_hint "attendu « $ENCRYPTION » dans $f ; vérifiez que le gabarit porte bien __ENCRYPTION__"
            mod_fail "le chiffrement demandé n'est pas dans le rendu ($f)"
            return $MOD_RC_FAIL; }
    done
    mod_ok
}

mod_gabarits_stop() { return 0; }
