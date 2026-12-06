#!/bin/bash
# plymouth-installer.sh - THE « travelling » PLYMOUTH THEME ON A MACHINE ALREADY
# INSTALLED (the « natif »), without rebuilding the ISO.
#
#     sudo tools/plymouth-installer.sh          install and make it the default
#     sudo tools/plymouth-installer.sh --voir   say what is installed, change nothing
#
# Same result as iso_modules/86-finitions.sh puts in a new image: the frames
# of configs/plymouth/travelling/travelling.gif (the film) and neuralyser.gif
# written as PNGs in /usr/share/plymouth/themes/travelling, the theme made
# the default (alternatives, plymouthd.conf), the initramfs hook that carries
# the themes and the script that picks one at boot (osmo.mode=user keeps the
# postmarketOS logo), then update-initramfs.
#
# TWO THINGS TO KNOW ON A SECURED BENCH (root in RAM, measured boot):
#   - what this writes is in the RAM layer like the rest of the session: it
#     is on the disk only once the session is WRITTEN (the /home passphrase
#     at shutdown, or osmo-valider-session);
#   - the initramfs changes, so the measured boot no longer matches what the
#     TPM sealed: the next boot says so, and asks the owner to accept and
#     seal again (osmo-tpm). Expected, once.
set -eu
[ "$(id -u)" = 0 ] || { echo "root requis : sudo $0" >&2; exit 1; }
REPO="$(cd "$(dirname "$0")/.." && pwd)"
SRC="${CONFIGS_ROOT:-/opt/GSM/configs}/plymouth/travelling"
DST=/usr/share/plymouth/themes/travelling
PY=/usr/bin/python3
if [ "${1:-}" = --voir ]; then
    echo "theme par defaut : $(readlink -f /usr/share/plymouth/themes/default.plymouth 2>/dev/null)"
    echo "plymouthd.conf   : $(grep -s '^Theme=' /etc/plymouth/plymouthd.conf || echo aucun)"
    echo "travelling       : $(ls "$DST"/frame-*.png 2>/dev/null | wc -l) image(s) du film, $(ls "$DST"/neuralyser-*.png 2>/dev/null | wc -l) du neuralyseur"
    echo "ligne du noyau   : $(grep -qw splash /proc/cmdline && echo "splash present" || echo "PAS de splash : Plymouth ne dessine aucun theme")"
    exit 0
fi
[ -f "$SRC/travelling.gif" ] && [ -f "$SRC/neuralyser.gif" ] || { echo "GIF absents de $SRC" >&2; exit 1; }
[ -x /usr/sbin/plymouthd ] || { echo "plymouth n est pas installe sur cette machine" >&2; exit 1; }
"$PY" -c 'import PIL' 2>/dev/null || { echo "Pillow absent : apt install python3-pil" >&2; exit 1; }

tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
n="$("$PY" "$REPO/tools/plymouth-render-gif.py" --gif "$SRC/travelling.gif" --out "$tmp" --nom frame --pas 100 --ciel 1,3,6)"
m="$("$PY" "$REPO/tools/plymouth-render-gif.py" --gif "$SRC/neuralyser.gif" --out "$tmp" --nom neuralyser --pas 50 \
        --uni blanc=255,255,255 --uni noir=0,0,0)"
# the numbers travelling.script has written in
[ "$n" = 86 ] && [ "$m" = 69 ] || { echo "nombre d images inattendu (film $n/86, neuralyseur $m/69) : rien n est installe" >&2; exit 1; }
rm -rf "$DST"; install -d "$DST"
install -m644 "$tmp"/*.png "$SRC/travelling.plymouth" "$SRC/travelling.script" "$DST/"
echo "theme pose : $DST ($n images du film, $m du neuralyseur)"

update-alternatives --install /usr/share/plymouth/themes/default.plymouth default.plymouth \
    "$DST/travelling.plymouth" 240 >/dev/null 2>&1 || true
update-alternatives --set default.plymouth "$DST/travelling.plymouth" >/dev/null 2>&1 \
    || ln -sfn "$DST/travelling.plymouth" /usr/share/plymouth/themes/default.plymouth
install -d /etc/plymouth
printf '[Daemon]\nTheme=travelling\n' > /etc/plymouth/plymouthd.conf

# the themes in the initramfs, and the choice at boot (as 86-finitions.sh)
install -d /etc/initramfs-tools/hooks /etc/initramfs-tools/scripts/init-premount /etc/initramfs-tools/conf.d
cat > /etc/initramfs-tools/hooks/osmo-mode-themes <<'PLYHOOK'
#!/bin/sh
PREREQ=""
prereqs() { echo "$PREREQ"; }
case "$1" in
    prereqs) prereqs; exit 0 ;;
esac
. /usr/share/initramfs-tools/hook-functions
for t in travelling chrome pmos-spin; do
    if [ -d "/usr/share/plymouth/themes/$t" ]; then
        mkdir -p "$DESTDIR/usr/share/plymouth/themes"
        cp -a "/usr/share/plymouth/themes/$t" "$DESTDIR/usr/share/plymouth/themes/"
    fi
done
exit 0
PLYHOOK
chmod 0755 /etc/initramfs-tools/hooks/osmo-mode-themes
cat > /etc/initramfs-tools/scripts/init-premount/00-osmo-mode-theme <<'PLYSEL'
#!/bin/sh
# osmo.mode=user -> postmarketOS logo ; every other boot -> the travelling
# (the chrome ring on an image built without it).
theme=chrome
[ -f /usr/share/plymouth/themes/travelling/travelling.plymouth ] && theme=travelling
case " $(cat /proc/cmdline) " in
    *" osmo.mode=user "*) [ -d /usr/share/plymouth/themes/pmos-spin ] && theme=pmos-spin ;;
esac
mkdir -p /etc/plymouth
printf '[Daemon]\nTheme=%s\n' "$theme" > /etc/plymouth/plymouthd.conf
ln -sfn "/usr/share/plymouth/themes/$theme/$theme.plymouth" \
        /usr/share/plymouth/themes/default.plymouth
exit 0
PLYSEL
chmod 0755 /etc/initramfs-tools/scripts/init-premount/00-osmo-mode-theme
echo "FRAMEBUFFER=y" > /etc/initramfs-tools/conf.d/splash
echo "initramfs : reconstruction..."
update-initramfs -u
echo "fait : theme « travelling » par defaut."
grep -qw splash /proc/cmdline || echo "ATTENTION : la ligne du noyau n a pas « splash » - Plymouth ne dessinera pas le theme."
if [ -e /etc/osmo-tpm/actif ]; then
    echo "BANC SCELLE : l initramfs a change - le prochain demarrage le dira et demandera d accepter puis de resceller (attendu, une fois)."
fi
if findmnt -no FSTYPE / 2>/dev/null | grep -q overlay; then
    echo "RACINE EN RAM : ceci n est sur le disque qu une fois la session ECRITE (phrase de /home a l extinction, ou osmo-valider-session)."
fi
