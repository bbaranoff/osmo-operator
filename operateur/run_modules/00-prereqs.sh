MOD_REGISTER prereqs "Vérification des prérequis"
MOD_REQUIRED[prereqs]=1
MOD_PURE[prereqs]=1

mod_prereqs_check() {
    local missing="" v p
    for v in OSMOCOM_CFG NITB_ROOT; do
        p="${!v:-}"
        [ -n "$p" ] && [ -e "$p" ] || missing="$missing $v"
    done
    if [ -n "$missing" ]; then
        mod_hint "réglez les chemins dans operateur/environnement/bench.env, puis ./run.sh --check-paths"
        mod_fail "dépendances introuvables :$missing"
        return $MOD_RC_FAIL
    fi
    mod_ok
}

mod_prereqs_start() {
    mod_say "operateur     : ${OPERATEUR_TREE}"
    mod_say "configs       : ${OSMOCOM_CFG}"
    mod_say "calypso       : ${QOSMO_RUN} (qosmocon)"
    mod_say "exécution     : ${RUN_DIR}"
    mod_say "journaux      : ${LOG_DIR}"
    mod_ok
}

mod_prereqs_status() { return $MOD_RC_FAIL; }
