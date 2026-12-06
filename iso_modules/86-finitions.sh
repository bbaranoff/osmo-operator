#!/bin/bash
# iso_modules/86-finitions.sh - live-boot toram fix, sssd, firefox, plymouth, grub, terminal banner, unmount
# Sourced by build-iso.sh in numeric order: same shell, same variables, same
# functions. Not meant to run on its own. A `return` at the top of a module
# means "nothing to do here" (this is how --arm skips a step).

# ── live-boot: tmpfs size computation of the RAM copy ───────────────────────
# The "in RAM" menu entry passes "toram=filesystem.squashfs": live-boot then
# copies ONLY the squashfs. lib/live/boot/9990-toram-todisk.sh sizes the tmpfs
# with
#     size=$( expr $(ls -la ${MODULETORAMFILE} | awk '{print $5}') / 1024 + 5000 )
# which prints "expr: syntax error" when the initramfs ls (busybox) does not
# return the size in the 5th field. Not fatal (the tmpfs falls back to its
# default size), but noisy. expr is replaced by shell arithmetic with the
# field VALIDATED before use and an explicit fallback; "ls -lan" avoids user
# name resolution, which can widen the column in an initramfs without a full
# /etc/passwd. The patch must precede update-initramfs, hence the explicit
# regeneration right after.
_LB_TORAM="$ROOTFS/lib/live/boot/9990-toram-todisk.sh"
if [ -f "$_LB_TORAM" ] && grep -q 'expr \$(ls -la \${MODULETORAMFILE}' "$_LB_TORAM"; then
    python3 - "$_LB_TORAM" <<'PYLB'
import sys
p = sys.argv[1]
s = open(p, encoding='utf-8').read()
old = "\t\t\tsize=$( expr $(ls -la ${MODULETORAMFILE} | awk '{print $5}') / 1024 + 5000 )\n"
new = ("\t\t\t_lbsz=$(ls -lan \"${MODULETORAMFILE}\" 2>/dev/null | awk '{print $5}')\n"
       "\t\t\tcase \"${_lbsz}\" in ''|*[!0-9]*) _lbsz=0 ;; esac\n"
       "\t\t\tsize=$(( _lbsz / 1024 + 5000 ))\n")
sys.exit(0 if (open(p, 'w', encoding='utf-8').write(s.replace(old, new, 1)) and old in s) else 0)
PYLB
    if grep -q '_lbsz' "$_LB_TORAM"; then
        _LB_K=$(ls "$ROOTFS"/boot/vmlinuz-* 2>/dev/null | sort -V | tail -1 | sed "s|.*/vmlinuz-||")
        if [ -n "$_LB_K" ]; then
            chroot "$ROOTFS" update-initramfs -u -k "$_LB_K" >/dev/null 2>&1 \
                || echo -e "  ${YELLOW}!${NC} update-initramfs a echoue apres la retouche live-boot"
        fi
        echo -e "  ${GREEN}✓${NC} live-boot : calcul de taille ${CYAN}toram${NC} fiabilise (plus d appel a expr)"
    else
        echo -e "  ${YELLOW}!${NC} live-boot : la ligne attendue n a pas ete trouvee - non modifie"
    fi
else
    echo -e "  ${GREEN}·${NC} live-boot : rien a corriger (absent, ou deja corrige)"
fi

# ── sssd: a service that fails at boot for nothing ──────────────────────────
# ubuntu-desktop-minimal pulls sssd (gnome-online-accounts / realmd). On a
# machine in NO domain - a bench - sssd has no provider configured and exits
# with an error at every boot, leaving a permanently red entry in
# "systemctl --failed". MASKED rather than purged: purging would drag desktop
# packages along by reverse dependency. Reversible for whoever joins a domain:
#     systemctl unmask sssd && systemctl enable --now sssd
for _s in sssd sssd-autofs sssd-nss sssd-pac sssd-pam sssd-ssh sssd-sudo; do
    chroot "$ROOTFS" systemctl mask "$_s" >/dev/null 2>&1 || true
done
echo -e "  ${GREEN}✓${NC} sssd masque (aucun domaine sur un banc) - ${CYAN}systemctl unmask sssd${NC} pour le rendre"

# ── FIREFOX: THE BENCH BROWSER, AND NOTHING ELSE ────────────────────────────
# Chromium requires either a change of account or --no-sandbox when the
# session runs as root ("Running as root without --no-sandbox is not
# supported"); Firefox starts as root without an intermediate launcher. The
# Chromium plumbing older images may have installed (launcher, profile
# runtime units, duplicate .desktop files) is removed: an ISO rebuilt over a
# cached rootfs would otherwise keep a "chromium" launcher leading nowhere and
# units failing at boot.
rm -f "$ROOTFS/usr/local/bin/chromium" \
      "$ROOTFS/usr/local/bin/chromium-browser" \
      "$ROOTFS/etc/profile.d/98-osmo-chromium.sh" \
      "$ROOTFS/usr/share/applications/chromium.desktop" \
      "$ROOTFS/usr/share/applications/chromium-browser.desktop" \
      "$ROOTFS/var/lib/snapd/desktop/applications/chromium_chromium.desktop" 2>/dev/null || true
for _u in osmo-chromium-runtime osmo-chromium-desktop; do
    chroot "$ROOTFS" systemctl disable "$_u" >/dev/null 2>&1 || true
    rm -f "$ROOTFS/etc/systemd/system/$_u.service" \
          "$ROOTFS/etc/systemd/system/multi-user.target.wants/$_u.service"
done
rm -rf "$ROOTFS/var/lib/osmo-chromium" 2>/dev/null || true

# ── THE DASHBOARD MICROPHONE: WHAT FIREFOX REQUIRES ─────────────────────────
# Three conditions for the osmo-egprs-web microphone button to work:
#   1. A REACHABLE AUDIO SERVER: osmo-pulse.service + osmo-pulse-link.sh.
#      Without it getUserMedia returns "NotFoundError": zero devices.
#   2. A SECURE CONTEXT: navigator.mediaDevices does NOT EXIST over http:// on
#      an IP - only https:// or http://localhost. That is the HTTPS listener
#      of server.js, armed with the certificate installed by
#      install-web-service.sh.
#   3. THE PERMISSION, AND TRUST IN THE CERTIFICATE: this block.
# A policy rather than a click: the certificate is self-signed, and without a
# policy the operator must accept an exception before seeing the page, then
# answer a second prompt for the microphone; a refusal is remembered and the
# button stays dead silently.
# /etc/firefox/policies/policies.json is the system policy path on Linux; the
# Mozilla deb (80-chroot.sh) reads it directly. Its CONTENT cannot be written
# here: it names the origins (https://<ip>:80) and the certificate of THIS
# machine, which do not exist at build time. install-web-service.sh generates
# it, together with the certificate and from the same address list.
install -d "$ROOTFS/etc/firefox/policies"
echo -e "  ${GREEN}✓${NC} Chromium retire ; ${CYAN}Firefox${NC} seul navigateur (politique micro+certificat posee au boot)"


# ── PLYMOUTH: THE BENCH PRESENTS ITSELF FROM POWER-ON ───────────────────────
# A home-made "script" theme: a pylon on the left, a mobile on the right and a
# GSM burst going back and forth between them (the 8 timeslots of the frame,
# the lit one moving). THE IMAGES ARE GENERATED HERE, not stored:
# tools/plymouth-render.py draws them (Pillow + DejaVu, the same dependencies
# as the wallpaper); thirty PNGs would be unreadable in a diff.
# The theme ALSO handles the LUKS passphrase prompt (SetDisplayPasswordFunction):
# on an encrypted install the screen would otherwise look frozen while the
# machine waits for a passphrase.
_PLY_SRC="${CONFIGS_ROOT:-/opt/GSM/configs}/plymouth/osmo-bts"
_PLY_DST="$ROOTFS/usr/share/plymouth/themes/osmo-bts"
# plymouthd lives in /usr/sbin on noble (not /usr/bin), and the theme is of
# type "script": without the script.so plugin plymouthd ignores the theme and
# falls back to text mode. Both are checked.
# No `$(ls ... | head -1)` here: build-iso.sh runs under `set -euo pipefail`
# and an empty glob (rootfs without plymouth - the interstp hub) would make ls
# exit 2 and abort the build silently. nullglob + array spawns no process and
# cannot fail; an empty array yields the empty string the -n test expects.
shopt -s nullglob; _PLY_SOS=("$ROOTFS"/usr/lib/*/plymouth/script.so); shopt -u nullglob
_PLY_SO="${_PLY_SOS[0]-}"
if [ -d "$_PLY_SRC" ] && [ -x "$ROOTFS/usr/sbin/plymouthd" ] && [ -n "$_PLY_SO" ]; then
    install -d "$_PLY_DST"
    install -m644 "$_PLY_SRC/osmo-bts.plymouth" "$_PLY_SRC/osmo-bts.script" "$_PLY_DST/"
    # --template: the repository's template; the renderer writes next to the
    # images the script with the geometry injected (it OVERWRITES the raw copy
    # installed just above, on purpose: it is the version aligned with the drawing).
    if python3 "$DIR/tools/plymouth-render.py" --out "$_PLY_DST" \
            --template "$_PLY_SRC/osmo-bts.script" >/dev/null 2>&1; then
        chmod 644 "$_PLY_DST"/*.png
        # ── THE THEME CHOICE GOES THROUGH update-alternatives ────────────────
        # `plymouth-set-default-theme` does NOT EXIST on noble. Ubuntu manages
        # the theme through alternatives: /usr/share/plymouth/themes/default.plymouth
        # links to /etc/alternatives/default.plymouth, where bgrt is registered
        # with priority 110. Register above it (200) and set the choice. A
        # direct `ln -sfn` on default.plymouth would be ERASED by the first
        # apt-get touching plymouth.
        chroot "$ROOTFS" update-alternatives --install \
            /usr/share/plymouth/themes/default.plymouth default.plymouth \
            /usr/share/plymouth/themes/osmo-bts/osmo-bts.plymouth 200 >/dev/null 2>&1 || true
        chroot "$ROOTFS" update-alternatives --set default.plymouth \
            /usr/share/plymouth/themes/osmo-bts/osmo-bts.plymouth >/dev/null 2>&1 \
            || ln -sfn /usr/share/plymouth/themes/osmo-bts/osmo-bts.plymouth \
                       "$ROOTFS/usr/share/plymouth/themes/default.plymouth"
        # The theme must GET INTO the initrd: without this file hook-functions
        # only embeds the original default theme and the screen stays Ubuntu's
        # despite the link above.
        install -d "$ROOTFS/etc/initramfs-tools/conf.d"
        echo "FRAMEBUFFER=y" > "$ROOTFS/etc/initramfs-tools/conf.d/splash"
        chroot "$ROOTFS" update-initramfs -u >/dev/null 2>&1 || true
        echo -e "  ${GREEN}✓${NC} plymouth : theme ${CYAN}osmo-bts${NC} (pylone <-> mobile, rafale GSM, saisie LUKS)"
    else
        echo -e "  ${YELLOW}!${NC} plymouth : rendu des images echoue (python3-pil ?) - theme Ubuntu conserve"
    fi
else
    echo -e "  ${YELLOW}!${NC} plymouth ou son greffon script absent du rootfs - pas de theme de demarrage"
fi

# ── PLYMOUTH: THE TRAVELLING FOR THE BENCH, pmOS FOR THE USER MODE ──────────
# Two marks, chosen at boot from the kernel command line:
#   normal boot      -> "travelling": one continuous shot from the solar system
#                       down to the Moon over the sea, under a starry sky with
#                       a shooting star (configs/plymouth/travelling/*.gif, its
#                       frames written by tools/plymouth-render-gif.py). The
#                       SAME theme plays the neuralyser - the stick and its red
#                       light, then the white flash - when osmo-racine-live
#                       ends a session that is not written to the disk.
#                       LIVE KEY AND INSTALLED SYSTEM ALIKE: Calamares copies
#                       this rootfs, hooks included.
#   (alternative)    -> "chrome": a metallic ring opened by a gap, a dot in the
#                       opening and a reflection (tools/plymouth-render-chrome.py)
#   osmo.mode=user    -> "pmos-spin": the official postmarketOS logo
#                       (configs/plymouth/pmos-spin, GPL-3.0)
# The initramfs hook copies BOTH themes (the stock hook only copies the
# default one); the init-premount script then picks one from /proc/cmdline
# before plymouthd starts. osmo-bts (200) and chrome (220) stay alternatives,
# the travelling is the default. Plymouth only draws a theme when the kernel
# line says « splash »: the live entries carry it (90-iso.sh), the installed
# GRUB has it by default.
_TRV_SRC="${CONFIGS_ROOT:-/opt/GSM/configs}/plymouth/travelling"
_TRV_DST="$ROOTFS/usr/share/plymouth/themes/travelling"
_TRV_OK=0
_CHR_SRC="${CONFIGS_ROOT:-/opt/GSM/configs}/plymouth/chrome"
_CHR_DST="$ROOTFS/usr/share/plymouth/themes/chrome"
_PMOS_SRC="${CONFIGS_ROOT:-/opt/GSM/configs}/plymouth/pmos-spin"
_PMOS_DST="$ROOTFS/usr/share/plymouth/themes/pmos-spin"
if [ -d "$_CHR_SRC" ] && [ -d "$_PMOS_SRC" ] \
   && [ -x "$ROOTFS/usr/sbin/plymouthd" ] && [ -n "$_PLY_SO" ]; then
    install -d "$_CHR_DST" "$_PMOS_DST"
    install -m644 "$_CHR_SRC/chrome.plymouth" "$_CHR_SRC/chrome.script" "$_CHR_DST/"
    if python3 "$DIR/tools/plymouth-render-chrome.py" --out "$_CHR_DST" >/dev/null 2>&1; then
        chmod 644 "$_CHR_DST"/*.png
    else
        echo -e "  ${YELLOW}!${NC} plymouth : rendu chrome echoue (python3-pil ?)"
    fi
    # the travelling: 86 frames of the film (one every 100 ms), 69 of the
    # neuralyser (one every 50 ms) - the numbers travelling.script has
    # written in; anything else and the theme is left out (chrome stays)
    if [ -f "$_TRV_SRC/travelling.gif" ] && [ -f "$_TRV_SRC/neuralyser.gif" ]; then
        install -d "$_TRV_DST"
        _trv_n="$(python3 "$DIR/tools/plymouth-render-gif.py" --gif "$_TRV_SRC/travelling.gif" \
                    --out "$_TRV_DST" --nom frame --pas 100 --ciel 1,3,6 2>/dev/null || true)"
        _trv_m="$(python3 "$DIR/tools/plymouth-render-gif.py" --gif "$_TRV_SRC/neuralyser.gif" \
                    --out "$_TRV_DST" --nom neuralyser --pas 50 \
                    --uni blanc=255,255,255 --uni noir=0,0,0 2>/dev/null || true)"
        if [ "$_trv_n" = 86 ] && [ "$_trv_m" = 69 ]; then
            install -m644 "$_TRV_SRC/travelling.plymouth" "$_TRV_SRC/travelling.script" "$_TRV_DST/"
            chmod 644 "$_TRV_DST"/*.png
            _TRV_OK=1
        else
            rm -rf "$_TRV_DST"
            echo -e "  ${YELLOW}!${NC} plymouth : images du travelling non ecrites (film ${_trv_n:-?}/86, neuralyseur ${_trv_m:-?}/69 ; python3-pil ?) - chrome reste le theme"
        fi
        unset _trv_n _trv_m
    fi
    _PLY_DEF=chrome; [ "$_TRV_OK" = 1 ] && _PLY_DEF=travelling
    install -m644 "$_PMOS_SRC"/*.png "$_PMOS_SRC"/pmos-spin.plymouth \
        "$_PMOS_SRC"/pmos-spin.script "$_PMOS_DST/"
    [ -f "$_PMOS_SRC/LICENSE" ] && install -m644 "$_PMOS_SRC/LICENSE" "$_PMOS_DST/LICENSE"

    chroot "$ROOTFS" update-alternatives --install \
        /usr/share/plymouth/themes/default.plymouth default.plymouth \
        /usr/share/plymouth/themes/chrome/chrome.plymouth 220 >/dev/null 2>&1 || true
    chroot "$ROOTFS" update-alternatives --install \
        /usr/share/plymouth/themes/default.plymouth default.plymouth \
        /usr/share/plymouth/themes/pmos-spin/pmos-spin.plymouth 230 >/dev/null 2>&1 || true
    [ "$_TRV_OK" = 1 ] && { chroot "$ROOTFS" update-alternatives --install \
        /usr/share/plymouth/themes/default.plymouth default.plymouth \
        /usr/share/plymouth/themes/travelling/travelling.plymouth 240 >/dev/null 2>&1 || true; }
    chroot "$ROOTFS" update-alternatives --set default.plymouth \
        "/usr/share/plymouth/themes/$_PLY_DEF/$_PLY_DEF.plymouth" >/dev/null 2>&1 \
        || ln -sfn "/usr/share/plymouth/themes/$_PLY_DEF/$_PLY_DEF.plymouth" \
                   "$ROOTFS/usr/share/plymouth/themes/default.plymouth"

    # Default theme of the real root (shutdown prompt, late plymouthd).
    install -d "$ROOTFS/etc/plymouth"
    cat > "$ROOTFS/etc/plymouth/plymouthd.conf" <<PLYCONF
[Daemon]
Theme=$_PLY_DEF
PLYCONF

    # Both themes must be in the initrd: the stock plymouth hook only embeds
    # the default one, so the choice made at boot would find nothing.
    install -d "$ROOTFS/etc/initramfs-tools/hooks" \
               "$ROOTFS/etc/initramfs-tools/scripts/init-premount"
    cat > "$ROOTFS/etc/initramfs-tools/hooks/osmo-mode-themes" <<'PLYHOOK'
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
    chmod 0755 "$ROOTFS/etc/initramfs-tools/hooks/osmo-mode-themes"
    cat > "$ROOTFS/etc/initramfs-tools/scripts/init-premount/00-osmo-mode-theme" <<'PLYSEL'
#!/bin/sh
# osmo.mode=user -> postmarketOS logo ; every other boot -> the travelling
# (the chrome ring on an image built without it).
theme=chrome
[ -f /usr/share/plymouth/themes/travelling/travelling.plymouth ] && theme=travelling
case " $(cat /proc/cmdline) " in
    *" osmo.mode=user "*) theme=pmos-spin ;;
esac
mkdir -p /etc/plymouth
if [ -f /etc/plymouth/plymouthd.conf ]; then
    if grep -q '^Theme=' /etc/plymouth/plymouthd.conf; then
        sed -i "s/^Theme=.*/Theme=$theme/" /etc/plymouth/plymouthd.conf
    else
        printf '\n[Daemon]\nTheme=%s\n' "$theme" >> /etc/plymouth/plymouthd.conf
    fi
else
    printf '[Daemon]\nTheme=%s\n' "$theme" > /etc/plymouth/plymouthd.conf
fi
ln -sfn "/usr/share/plymouth/themes/$theme/$theme.plymouth" \
        /usr/share/plymouth/themes/default.plymouth
exit 0
PLYSEL
    chmod 0755 "$ROOTFS/etc/initramfs-tools/scripts/init-premount/00-osmo-mode-theme"
    install -d "$ROOTFS/etc/initramfs-tools/conf.d"
    echo "FRAMEBUFFER=y" > "$ROOTFS/etc/initramfs-tools/conf.d/splash"
    chroot "$ROOTFS" update-initramfs -u >/dev/null 2>&1 || true
    echo -e "  ${GREEN}✓${NC} plymouth : ${CYAN}${_PLY_DEF}${NC} par defaut (ciel etoile, etoile filante, neuralyseur a l extinction), ${CYAN}pmos-spin${NC} en mode utilisateur (chrome, osmo-bts en alternatives)"
    unset _PLY_DEF
fi

# ── GRUB: "osmo" THEME ON THE INSTALLED SYSTEM ──────────────────────────────
# Generated by tools/grub-theme-render.py (sober: night blue, the handset
# on the left, the BTS on the right). Installed in /boot/grub/themes: Calamares copies the rootfs, /boot
# included, and grub-mkconfig (run by the installer) reads /etc/default/grub.d.
# The menu is SHOWN for 5 s (Ubuntu hides it by default: an invisible theme).
if python3 "$DIR/tools/grub-theme-render.py" --out "$ROOTFS/boot/grub/themes/osmo" >/dev/null 2>&1; then
    install -d "$ROOTFS/etc/default/grub.d"
    cat > "$ROOTFS/etc/default/grub.d/osmo-theme.cfg" <<'GRUBTHEME'
# GRUB theme "osmo" (tools/grub-theme-render.py). Menu shown for 5 s.
GRUB_THEME=/boot/grub/themes/osmo/theme.txt
GRUB_GFXMODE=auto
GRUB_TIMEOUT_STYLE=menu
GRUB_TIMEOUT=5
# the picture also behind GRUB's terminal (shown while the kernel loads, full
# screen and without border in the theme): the drawing stays, no black screen
GRUB_BACKGROUND=/boot/grub/themes/osmo/background.png
GRUBTHEME
    echo -e "  ${GREEN}✓${NC} grub : theme ${CYAN}osmo${NC} (systeme installe)"
else
    echo -e "  ${YELLOW}!${NC} grub : rendu du theme echoue (python3-pil, grub-mkfont, fonts-ubuntu ?) - menu texte"
fi

# ── THE TERMINAL BANNER ─────────────────────────────────────────────────────
# /usr/local/bin/osmo-banner is played from .bashrc (below). Three guards,
# none of them decorative:
#   $- == *i*   INTERACTIVE shell only: otherwise scp, rsync and git over ssh
#               read the banner as their protocol and fail on "protocol error".
#   [ -t 1 ]    a terminal, not a file: cursor sequences make a log unreadable.
#   OSMO_BANNER a shell within a shell (tmux, sudo -i, a make that opens a
#               bash) does not replay it: once per terminal is enough.
# The banner itself (a telecom figlet drawn at random, then a sentence) lives
# in tools/osmo-banner.sh.
install -Dm755 "$DIR/tools/osmo-banner.sh" "$ROOTFS/usr/local/bin/osmo-banner"
# ── screenfetch: WITHOUT ITS EASTER EGG ─────────────────────────────────────
# screenfetch draws a random number AT EACH LINE and, for five values out of a
# thousand, SHUFFLES the order of logo and info lines
# ("case $(awk ... rand ...) in 411|188|15|166|609)"). Those five values are
# neutralised; the rest of the script is intact.
[ -f "$ROOTFS/usr/bin/screenfetch" ] && \
    sed -i 's/^\([[:space:]]*\)411|188|15|166|609)/\1--jamais--)/' "$ROOTFS/usr/bin/screenfetch"

# Installed in the .bashrc of BOTH accounts, and in /etc/skel for those the
# installer will create. APPENDED, never rewriting the file: Ubuntu's .bashrc
# carries the prompt, colours and aliases.
for _h in "$ROOTFS/root" "$ROOTFS/home/osmocom" "$ROOTFS/etc/skel"; do
    install -d "$_h"
    [ -f "$_h/.bashrc" ] || cp "$ROOTFS/etc/skel/.bashrc" "$_h/.bashrc" 2>/dev/null || : > "$_h/.bashrc"
    grep -q 'osmo-banner' "$_h/.bashrc" 2>/dev/null || cat >> "$_h/.bashrc" <<'BASHRC'

# ── osmo-operator banner ───────────────────────────────────────────────────────
# Interactive AND terminal AND not already played: see /usr/local/bin/osmo-banner.
# Removing these three lines is enough to get rid of it.
if [[ $- == *i* ]] && [ -t 1 ] && [ -z "${OSMO_BANNER:-}" ] && [ -x /usr/local/bin/osmo-banner ]; then
    export OSMO_BANNER=1
    /usr/local/bin/osmo-banner
fi
# The bench prompt: user yellow, host green, path blue - ROOT in red, host
# in yellow.
if [[ $- == *i* ]]; then
    if [ "$EUID" = 0 ]; then
        PS1='\[\e[1;31m\]\u\[\e[0m\]@\[\e[1;33m\]\h\[\e[0m\]:\[\e[1;34m\]\w\[\e[0m\]\$ '
    else
        PS1='\[\e[1;33m\]\u\[\e[0m\]@\[\e[1;32m\]\h\[\e[0m\]:\[\e[1;34m\]\w\[\e[0m\]\$ '
    fi
fi
BASHRC
    # The bench prompt, sourced LAST (configs/bash/osmo-invite.bash): host in
    # orange, a green telephone off the hook for root (#), a red one hung up
    # for the others ($).
    grep -q 'osmo-invite.bash' "$_h/.bashrc" 2>/dev/null || \
        printf '\n# The bench prompt: green telephone off the hook for root, red hung up otherwise\n[ -f /etc/osmo-invite.bash ] && . /etc/osmo-invite.bash\n' >> "$_h/.bashrc"
done
install -Dm644 "${CONFIGS_ROOT:-/opt/GSM/configs}/bash/osmo-invite.bash" "$ROOTFS/etc/osmo-invite.bash"
chroot "$ROOTFS" chown -R osmocom:osmocom /home/osmocom 2>/dev/null || true
echo -e "  ${GREEN}✓${NC} banniere de terminal : ${CYAN}screenfetch${NC} (logo pixel art du banc) + une phrase"

# ── The « Installation » tab of osmo-gtk must be all green at first boot ───
# It shows ./install.sh --check. The image is built from its own package
# list (80-chroot), not from the Dockerfile's, which is the one the « deps »
# step checks: what is missing from it is installed here, while apt and the
# network are still there; then the state of every step is printed, so a
# step that would not be green on the installed system shows in the build.
if [ -f "$ROOTFS/opt/GSM/osmo-operator/install.sh" ]; then
    if ! chroot "$ROOTFS" bash -c 'cd /opt/GSM/osmo-operator && NO_COLOR=1 bash install.sh --check 2>/dev/null' \
            | grep -q '^\[ OK \] Dependances'; then
        chroot "$ROOTFS" bash -c 'cd /opt/GSM/osmo-operator && DEBIAN_FRONTEND=noninteractive bash install.sh --only deps' \
            >/dev/null 2>&1 || echo -e "  ${YELLOW}!${NC} dependances du Dockerfile : installation incomplete dans l image"
    fi
    _chk="$(chroot "$ROOTFS" bash -c 'cd /opt/GSM/osmo-operator && NO_COLOR=1 bash install.sh --check 2>/dev/null' || true)"
    if printf '%s\n' "$_chk" | grep -q '^\[\(----\| ?  \)\]'; then
        echo -e "  ${YELLOW}!${NC} onglet Installation : des etapes ne sont pas vertes dans l image :"
        printf '%s\n' "$_chk" | grep '^\[\(----\| ?  \)\]' | sed 's/^/      /'
    else
        echo -e "  ${GREEN}✓${NC} onglet Installation : toutes les etapes sont vertes"
    fi
fi

# ── git: THE TREES OF THE BENCH ARE TRUSTED BY EVERY ACCOUNT ───────────────
# [2026-12-04] The trees of /opt/GSM belong to root (the image is built as root)
# and the bench runs as osmocom: git then refuses them ("detected dubious
# ownership in repository"), and the page « Machine et services » of osmo-gtk
# showed that error four times instead of the versions; update.sh, git log in
# a terminal: same refusal. /etc/gitconfig names every tree that has a .git
# (git 2.43 of Ubuntu 24.04 has no "/opt/GSM/*" pattern: one line per tree).
# Rewritten at each build: the list follows what the image holds.
_gc="$ROOTFS/etc/gitconfig"
git config --file "$_gc" --unset-all safe.directory 2>/dev/null || true
_n=0
for _g in "$ROOTFS"/opt/GSM/*/.git "$ROOTFS"/opt/GSM/*/*/.git; do
    [ -e "$_g" ] || continue
    _d="${_g%/.git}"
    git config --file "$_gc" --add safe.directory "${_d#"$ROOTFS"}"
    _n=$((_n + 1))
done
chmod 644 "$_gc" 2>/dev/null || true
echo -e "  ${GREEN}✓${NC} git : ${_n} arbre(s) de /opt/GSM declares surs pour tous les comptes (${CYAN}/etc/gitconfig${NC}, safe.directory)"

# ── No « upgrade to Ubuntu NN.NN » offer ───────────────────────────────────
# The bench is tied to its release (packages built for it, a read-only system
# disk): the new-release dialog of update-manager / update-notifier and the
# login message must never show. Prompt=never is what every one of them
# reads; the GUI and its login check are removed when present, the motd
# script is switched off.
install -d "$ROOTFS/etc/update-manager"
if [ -f "$ROOTFS/etc/update-manager/release-upgrades" ]; then
    sed -i 's/^Prompt=.*/Prompt=never/' "$ROOTFS/etc/update-manager/release-upgrades"
    grep -q '^Prompt=never' "$ROOTFS/etc/update-manager/release-upgrades" \
        || printf '[DEFAULT]\nPrompt=never\n' > "$ROOTFS/etc/update-manager/release-upgrades"
else
    printf '[DEFAULT]\nPrompt=never\n' > "$ROOTFS/etc/update-manager/release-upgrades"
fi
chroot "$ROOTFS" bash -c 'DEBIAN_FRONTEND=noninteractive apt-get purge -y ubuntu-release-upgrader-gtk >/dev/null 2>&1' || true
[ -f "$ROOTFS/etc/update-motd.d/91-release-upgrade" ] && chmod -x "$ROOTFS/etc/update-motd.d/91-release-upgrade"
rm -f "$ROOTFS/var/lib/ubuntu-release-upgrader/release-upgrade-available" \
      "$ROOTFS/var/lib/update-notifier/release-upgrade-available" 2>/dev/null
install -d "$ROOTFS/usr/share/glib-2.0/schemas"
cat > "$ROOTFS/usr/share/glib-2.0/schemas/91_osmo-no-release-upgrade.gschema.override" <<'GS'
[com.ubuntu.update-manager]
check-new-release-ignore='*'
check-dist-upgrades=false
[com.ubuntu.update-notifier]
release-check-time=4102444800
GS
chroot "$ROOTFS" glib-compile-schemas /usr/share/glib-2.0/schemas >/dev/null 2>&1 || true
# and the units that look for a new release, whatever package brings them back
chroot "$ROOTFS" systemctl --global mask update-notifier-release.path update-notifier-release.service >/dev/null 2>&1 || true
chroot "$ROOTFS" systemctl mask update-notifier-motd.timer >/dev/null 2>&1 || true
echo -e "  ${GREEN}✓${NC} pas de proposition de mise a niveau vers une autre version d Ubuntu (Prompt=never)"

umount "$ROOTFS/var/cache/apt/archives" 2>/dev/null||true
umount "$ROOTFS"/{dev/pts,proc,sys,dev} 2>/dev/null||true

echo -e "  ${GREEN}✓${NC} config terminee"


# [2026-12-02] The backgrounds on offer, for every account and every mode: the
# beacon pictures only (clair, sombre, ondes, lumiere rouge). After everything
# that installs a picture.
[ -f "$DIR/tools/osmo-fonds-menage.sh" ] && { bash "$DIR/tools/osmo-fonds-menage.sh" "$ROOTFS" | sed 's/^/  /' || true; }

# End of module: `. file` returns the status of its LAST command, and
# build-iso.sh runs under set -e. A module ending on a false test
# ("[ ... ] && { ...; }") would stop everything silently. Always 0 here.
true
