#!/bin/bash
# =============================================================================
# osmo-demarrage-magnetite.sh - THE START OF THE BENCH FOR THE MAGNETITE AND ITS VOICE.
#
# The TI firmware (FreeCalypso Magnetite, C139) only gets a call with its voice when every
# condition below holds; this script checks them, sets the ones it can, and only then starts
# the bench (launch.sh --service). Button « Demarrage Magnetite » of osmo-gtk.
#
#   1. the flash image         $MAGNETITE_FLASH (/opt/GSM/firmware/magnetite/c139-flash.img)   required
#   2. libgsm.so.1             the bridge codes the voice with it (pont/voix_hote.py)           required
#   3. the phone of the bench  --bts-classique --ms-magnetite --gapk in OSMO_BANC_ARGS          set here
#                              (Magnetite on the bridge, instance 1; voice by the host)
#   4. the ciphering           A5/0 (the call of the TI firmware does not pass with A5/1)       set here
#   5. the sound               PulseAudio gsm_audio / gsm_mic (loudspeaker, microphone)         warning
#   6. nothing else running    the bench, the added phones and the lone firmware are stopped    done here
#
#   osmo-demarrage-magnetite.sh            check, set, start
#   osmo-demarrage-magnetite.sh verifier   check only: nothing is written, nothing is started
# =============================================================================
set -u
REPO="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
GSM_ROOT="${GSM_ROOT:-/opt/GSM}"
FLASH="${MAGNETITE_FLASH:-$GSM_ROOT/firmware/magnetite/c139-flash.img}"
SEUL=0; [ "${1:-}" = verifier ] && SEUL=1
ko=0
ok()   { echo "  ✓ $*"; }
non()  { echo "  ✗ $*" >&2; ko=1; }
note() { echo "  ! $*"; }

echo "Demarrage Magnetite : les conditions"
[ "$SEUL" = 1 ] || [ "$(id -u)" = 0 ] || { non "root requis"; exit 1; }

# 1
if [ -r "$FLASH" ] && [ "$(stat -c %s "$FLASH")" -ge 1048576 ]; then ok "image flash : $FLASH"
else non "image flash absente ou trop petite : $FLASH (depot bbaranoff/firmware, dossier magnetite ; doc/magnetite.md)"; fi
# 2
if ldconfig -p 2>/dev/null | grep -q 'libgsm\.so\.1'; then ok "libgsm.so.1 : le pont code la voix"
else non "libgsm.so.1 absente : apt install libgsm1 (sans elle le pont ne demarre pas la voix)"; fi
[ "$ko" = 0 ] || { echo "Conditions non remplies : le banc n est pas demarre." >&2; exit 1; }

# 3 and 4: what this script sets
lu="$(bash "$REPO/tools/osmo-banc-args.sh" lire)"
a5="$(bash "$REPO/tools/osmo-chiffrement.sh")"
if [ "$SEUL" = 1 ]; then
    case "$lu" in *"voc=gapk ms=magnetite"*) ok "telephone du banc : Magnetite sur le pont, vocodeur gapk" ;;
                  *) note "telephone du banc : $lu - sera mis sur Magnetite + gapk" ;; esac
    [ "$a5" = "a5 0" ] && ok "chiffrement : A5/0" || note "chiffrement : $a5 - sera mis a A5/0"
else
    bash "$REPO/tools/osmo-banc-args.sh" telephone magnetite || { non "OSMO_BANC_ARGS non ecrit"; exit 1; }
    if [ "$a5" = "a5 0" ]; then ok "chiffrement : A5/0"
    else bash "$REPO/tools/osmo-chiffrement.sh" a5 0 >/dev/null && ok "chiffrement : $a5 -> A5/0" || { non "chiffrement non passe a A5/0"; exit 1; }; fi
fi
# 5
if command -v pactl >/dev/null 2>&1; then
    s="$(PULSE_SERVER="${PULSE_SERVER:-unix:/var/run/pulse/native}" pactl list short sinks 2>/dev/null)"
    if echo "$s" | grep -q gsm_audio && echo "$s" | grep -q gsm_mic; then ok "son : gsm_audio (haut-parleur) et gsm_mic (micro)"
    else note "son : gsm_audio / gsm_mic introuvables (osmo-pulse.service) - l appel passera, sans son"; fi
else note "son : pactl absent, PulseAudio non verifie"; fi
[ "$SEUL" = 1 ] && exit 0

# 6
echo "Arret de ce qui tourne (banc, telephones ajoutes, firmware seul)"
systemctl stop osmo-banc 2>/dev/null
bash "$REPO/tools/osmo-ms-ajouter.sh" retirer tous >/dev/null 2>&1
bash "$REPO/tools/osmo-firmware-seul.sh" stop >/dev/null 2>&1
echo "Demarrage du banc : start.sh --bts-classique --ms-magnetite --gapk"
exec bash "$REPO/launch.sh" --service
