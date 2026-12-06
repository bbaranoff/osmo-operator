# 30-sources - fetch the repositories. Idempotent: an already cloned repository is left as is
# (no pull unless REINSTALL=1: pulling would modify the user's work in progress without asking).
INST_REGISTER sources "Recuperation des sources Osmocom"
INST_DEPS[sources]="prereqs"

_SRC_REPOS="osmocom-bb|https://gitea.osmocom.org/phone-side/osmocom-bb|
osmo-gapk|https://gitea.osmocom.org/osmocom/gapk|
gsup-smsc-proto|https://gitea.osmocom.org/themwi/gsup-smsc-proto|
libosmo-dsp|https://gitea.osmocom.org/sdr/libosmo-dsp.git|
operator|${OPERATOR_REPO:-https://github.com/bbaranoff/operator}|
no_rf|${NO_RF_REPO:-https://github.com/bbaranoff/no_rf}|
osmo-gtk|${OSMO_GTK_REPO:-https://github.com/bbaranoff/osmo-gtk}|
pmos|${PMOS_REPO:-https://github.com/bbaranoff/pmos}|
scripts|${SCRIPTS_REPO:-https://github.com/bbaranoff/scripts}|
configs|${CONFIGS_REPO:-https://github.com/bbaranoff/configs}|
calamares|${CALAMARES_REPO:-https://github.com/bbaranoff/calamares}|
addition|${ADDITION_REPO:-https://github.com/bbaranoff/addition}|
pbx|${PBX_REPO:-https://github.com/bbaranoff/pbx}|
interface|${INTERFACE_REPO:-https://github.com/bbaranoff/interface}|"
# [2026-12-06] The last eight: the parts taken out of osmo-operator, which delegates to them
# (environment/paths.env). Not published yet: set <NAME>_REPO to a URL or a local mirror.

inst_sources_done() {
    local l; while IFS='|' read -r dir url br; do
        [ -z "$dir" ] && continue
        have_repo "$GSM_ROOT/$dir" || return 1
    done <<< "$_SRC_REPOS"
    return 0
}
inst_sources_run() {
    mkdir -p "$GSM_ROOT" || { inst_fail "impossible de creer $GSM_ROOT"; return $INST_RC_FAIL; }
    local dir url br n=0
    while IFS='|' read -r dir url br; do
        [ -z "$dir" ] && continue
        if have_repo "$GSM_ROOT/$dir"; then
            if [ "${REINSTALL:-0}" = 1 ]; then
                inst_say "$dir : deja present, mise a jour (git pull --ff-only)"
                git -C "$GSM_ROOT/$dir" pull --ff-only \
                    || inst_say "$dir : mise a jour impossible (modifications locales ?), laisse tel quel"
                n=$((n+1))
            else
                inst_say "$dir : deja present, laisse tel quel"
            fi
            continue
        fi
        inst_say "clonage $dir"
        git clone ${br:+--branch "$br"} "$url" "$GSM_ROOT/$dir" || { inst_fail "echec du clonage de $dir ($url)"; return $INST_RC_FAIL; }
        n=$((n+1))
    done <<< "$_SRC_REPOS"
    [ $n -eq 0 ] && return $INST_RC_DONE
    inst_ok
}
inst_sources_verify() {
    local missing="" dir url br
    while IFS='|' read -r dir url br; do
        [ -z "$dir" ] && continue
        have_repo "$GSM_ROOT/$dir" || missing="$missing $dir"
    done <<< "$_SRC_REPOS"
    [ -n "$missing" ] && { inst_fail "depots absents :$missing"; return $INST_RC_FAIL; }
    inst_ok
}
