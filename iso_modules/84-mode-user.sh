#!/bin/bash
# iso_modules/84-mode-user.sh - step 8d-bis: the GRUB « mode utilisateur ».
# Sourced by build-iso.sh in numeric order, right after 84-comptes.sh (same
# shell, variables, functions); not meant to run on its own. A top-level
# `return` means "nothing to do here". Declared in tools/features.conf
# (iso|mode-user). It was first named 84b-mode-user.sh: build-iso.sh only
# loads iso_modules/[0-9][0-9]-*.sh, so it was NEVER run and the GRUB entry
# booted the ordinary root desktop with the pmOS logo.
#
# WHAT IT IS. The normal boot keeps the osmo-operator bench exactly as it is
# (root/nirvana, services, configuration). A second GRUB entry boots the same
# system with osmo.mode=user: a kiosk session as the unprivileged account
# « user », which shows ONLY the postmarketOS VM (XFCE4, 1920x1080) full
# screen. The 2G and 4G stacks are started by systemd, but they stay owned by
# root: the user has no sudo and no access to the osmo layer. The user only
# drives the pmOS desktop.
#
# WHY A SEPARATE ACCOUNT. On the installed system /home is LUKS; the kiosk
# account lives in /var/lib/osmo-user (overlayroot, ephemeral), so opening the
# user mode neither unlocks nor exposes the operator's home and black box.
#
# THE VM IS STARTED BY ROOT, ON THE USER'S DISPLAY. The pmOS image lives in
# /root/.local/var/pmbootstrap and pmbootstrap requires root: a root systemd
# unit waits for the kiosk Xauthority, then runs osmo-pmos-qemu in SDL, at
# the REAL size of the screen (xrandr): the session has no window manager, so
# the SDL window has no decoration and covers exactly the screen.
#
# NOTHING IS ASKED, NOTHING ELSE IS REACHABLE (osmo.mode=user only):
#   - no getty on any console or serial line (the live key logs root in on
#     tty1/ttyS0 without a password, 84-comptes.sh), no VT switch (Xorg
#     DontVTSwitch), no ssh (83-espace-ram.sh);
#   - the QEMU monitor is not on the screen: pmbootstrap runs QEMU with
#     -nodefaults and « -serial stdio », and stdio is the unit's (journal,
#     stdin = /dev/null) - Ctrl+Alt+2 has no console to show;
#   - on a secured bench unlock-home asks no passphrase and leaves /home
#     closed, osmo-empreinte asks no « OUI », the initramfs no PIN, and the
#     shutdown drops the session without asking (configs/crypthome/);
#   - until the VM is on screen, the session shows a waiting screen that says
#     what is going on (first start: the image is being prepared).
#
# ONE OWNER OF /etc/gdm3/custom.conf: unlock-home (session_kiosque), with its
# backup restored at every boot. The helper below only writes the file on an
# image WITHOUT unlock-home (module home-chiffre left out).
#
# NO SERVICE IS MODIFIED. osmo-banc.service and osmo-lte.service are started
# as dependencies (Wants=), with their configuration untouched. In the normal
# boot the units of this module are skipped by ConditionKernelCommandLine.

# No GDM: there is no graphical mode to give to the user.
if [ "${ISO_DESKTOP:-0}" != "1" ] && [ ! -d "$ROOTFS/etc/gdm3" ]; then
    return 0
fi

echo -e "${GREEN}[8d-bis/9] Mode utilisateur (pmOS plein ecran, GRUB)...${NC}"

# ── The accounts: unprivileged, no sudo, a home they cannot write ──────────
# TWO ENTRIES, TWO ACCOUNTS (the kernel line says which: osmo.pmos=):
#   user    the SMARTPHONE entry (osmo.pmos=phosh, or nothing). Password
#           LOCKED: only the GDM autologin opens it.
#   bureau  the XFCE DESKTOP entry (osmo.pmos=xfce4). Password LOCKED too:
#           GDM logs it in without asking, a password would only let someone
#           log in as bureau outside the kiosk.
# NEITHER HAS ANY RIGHT ON ITS HOME BUT TO READ IT: /var/lib/osmo-<name> is
# root's (0755). The session keeps what it must write in /run/user/<uid>
# (XDG_*_HOME, osmo-user-session). /home - the encrypted volume - stays
# closed in that mode (unlock-home).
chroot "$ROOTFS" env LC_ALL=C.UTF-8 LANGUAGE= bash -c '
set -u
for c in user bureau; do
    id -u "$c" >/dev/null 2>&1 || useradd -M -d "/var/lib/osmo-$c" -s /bin/bash -c "Compte du mode utilisateur ($c)" "$c"
    for g in audio video render; do
        getent group "$g" >/dev/null && usermod -aG "$g" "$c"
    done
    mkdir -p "/var/lib/osmo-$c/.config"
    echo yes > "/var/lib/osmo-$c/.config/gnome-initial-setup-done"
    printf "[Desktop]\nSession=osmo-user\n" > "/var/lib/osmo-$c/.dmrc"
    chown -R root:root "/var/lib/osmo-$c"
    chmod -R u=rwX,go=rX "/var/lib/osmo-$c"
done
# locked, not empty: « * » is no valid hash, and passwd -l puts « ! » before it
for c in user bureau; do usermod -p "*" "$c" && passwd -l "$c" >/dev/null; done
' 2>/dev/null || echo -e "  ${YELLOW}!${NC} comptes du mode utilisateur incomplets"
echo -e "  ${GREEN}✓${NC} comptes ${CYAN}user${NC} (smartphone, verrouille) et ${CYAN}bureau${NC} (bureau XFCE, verrouille) : sans sudo, home en lecture seule"

# ── GDM: kiosk autologin in user mode, operator config restored otherwise ──
install -Dm755 /dev/stdin "$ROOTFS/usr/local/sbin/osmo-mode-user-gdm" <<'GDMHELPER'
#!/bin/bash
set -u
# Runs at every boot, AFTER unlock-home and before GDM.
#   user mode   : the kiosk's X settings (no VT switch), its session, and -
#                 only when unlock-home is not there to do it - the autologin;
#   normal boot : everything of the kiosk is taken away again (a plain
#                 installed disk keeps what is written to it).
state=/var/lib/osmo-mode-user
xconf=/etc/X11/xorg.conf.d/90-osmo-mode-user.conf
# unlock-home owns custom.conf whenever it is installed and configured to run
# (ConditionPathExists of unlock-home.service): session_kiosque / session_normale.
unlock_home_la() { [ -x /usr/local/sbin/unlock-home ] && [ -r /etc/default/crypthome ]; }
# the account of this entry: « bureau » for the XFCE desktop, « user » otherwise
compte=user
grep -qE '(^| )osmo\.pmos=(xfce4|xfce|bureau)( |$)' /proc/cmdline && id -u bureau >/dev/null 2>&1 && compte=bureau
if grep -qE '(^| )osmo\.mode=user( |$)' /proc/cmdline; then
    install -d /etc/gdm3 /etc/X11/xorg.conf.d /var/lib/AccountsService/users /run/osmo-mode-user
    # Ctrl+Alt+Fn must not leave the kiosk; Ctrl+Alt+Backspace neither
    cat > "$xconf" <<'XCONF'
Section "ServerFlags"
    Option "DontVTSwitch" "true"
    Option "DontZap" "true"
EndSection
XCONF
    for c in user bureau; do
        cat > "/var/lib/AccountsService/users/$c" <<'AC'
[User]
Language=fr_FR.UTF-8
XSession=osmo-user
SystemAccount=false
AC
    done
    if unlock_home_la; then
        grep -q "^AutomaticLogin=$compte\$" /etc/gdm3/custom.conf 2>/dev/null \
            || echo "osmo-mode-user-gdm: unlock-home n a pas pose le kiosque (voir journalctl -u unlock-home)" >&2
    else
        install -d "$state"
        if [ ! -e "$state/custom.conf.saved" ] && [ ! -e "$state/custom.conf.absent" ]; then
            if [ -f /etc/gdm3/custom.conf ]; then
                cp -p /etc/gdm3/custom.conf "$state/custom.conf.saved"
            else
                : > "$state/custom.conf.absent"
            fi
        fi
        cat > /etc/gdm3/custom.conf <<CONF
[daemon]
AutomaticLoginEnable=true
AutomaticLogin=$compte
WaylandEnable=false
CONF
    fi
else
    rm -f "$xconf"
    if [ -f "$state/custom.conf.saved" ]; then
        cp -p "$state/custom.conf.saved" /etc/gdm3/custom.conf
        rm -f "$state/custom.conf.saved"
    elif [ -f "$state/custom.conf.absent" ]; then
        rm -f /etc/gdm3/custom.conf
        rm -f "$state/custom.conf.absent"
    fi
fi
exit 0
GDMHELPER

install -Dm755 /dev/stdin "$ROOTFS/usr/local/bin/osmo-user-session" <<'SESSION'
#!/bin/bash
set -u
# The VM unit is started by graphical.target; it waits for the Xauthority
# itself. Do not call systemctl from the unprivileged session (polkit would
# ask for a password that no kiosk can give).
# THE SESSION IS THE WAITING SCREEN: a window as large as the screen, under
# everything, that says what the machine is doing until the phone covers it
# (and again whenever the VM is restarted). It must never end - GDM would
# show its login screen - so it is restarted for ever, and a machine without
# GTK just waits.
# The home is read-only (root's): what a session writes goes to /run/user.
r="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export XDG_CONFIG_HOME="$r/config" XDG_CACHE_HOME="$r/cache" XDG_DATA_HOME="$r/share" XDG_STATE_HOME="$r/state"
mkdir -p "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME" 2>/dev/null
xsetroot -solid '#101418' 2>/dev/null
xset s off -dpms 2>/dev/null
while :; do
    /usr/local/bin/osmo-user-attente 2>/dev/null
    sleep 2
    [ -x /usr/local/bin/osmo-user-attente ] && command -v python3 >/dev/null 2>&1 || exec sleep infinity
done
SESSION

install -Dm755 /dev/stdin "$ROOTFS/usr/local/bin/osmo-user-attente" <<'ATTENTE'
#!/usr/bin/python3
# osmo-user-attente - the kiosk's waiting screen (iso_modules/84-mode-user.sh).
# One undecorated window covering the screen: a title, one sentence, a spinner.
# The sentence follows /run/osmo-mode-user/etat, written by the root unit that
# starts the phone (osmo-mode-user-vm): « word text ». No button, no key: the
# kiosk has nothing to answer.
import os

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

ETAT = "/run/osmo-mode-user/etat"
TEXTES = {
    "": "Le téléphone démarre…",
    "attente": "Le téléphone démarre…",
    "premiere": "Première mise en route : le téléphone est en préparation.\nCela prend plusieurs minutes. N’éteignez pas la machine.",
    "demarrage": "Le téléphone démarre…",
    "reprise": "Le téléphone redémarre…",
    "echec": "Le téléphone n’a pas pu démarrer. Nouvel essai dans un instant…",
    "absent": "Le téléphone n’est pas installé sur cette machine.\nRedémarrez et choisissez l’entrée normale du menu.",
}


try:
    BUREAU = any(x in open("/proc/cmdline").read().split() for x in ("osmo.pmos=xfce4", "osmo.pmos=xfce", "osmo.pmos=bureau"))
except OSError:
    BUREAU = False
if BUREAU:          # the XFCE desktop entry: same sentences, the right word
    TEXTES = {k: v.replace("Le téléphone", "Le bureau").replace("le téléphone", "le bureau") for k, v in TEXTES.items()}


def lire():
    try:
        with open(ETAT) as f:
            mot = f.readline().split(None, 1)
    except OSError:
        return TEXTES[""]
    if not mot:
        return TEXTES[""]
    return TEXTES.get(mot[0], mot[1].strip() if len(mot) > 1 else TEXTES[""])


css = Gtk.CssProvider()
css.load_from_data(b"""
window { background-color: #101418; }
#titre { color: #ffffff; font-size: 34pt; font-weight: bold; }
#texte { color: #c8d0d8; font-size: 18pt; }
""")
Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
w = Gtk.Window(type=Gtk.WindowType.POPUP)      # no window manager here: placed and sized by us
ecran = Gdk.Screen.get_default()
w.move(0, 0)
w.set_default_size(ecran.get_width(), ecran.get_height())
w.resize(ecran.get_width(), ecran.get_height())
boite = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=28)
boite.set_halign(Gtk.Align.CENTER)
boite.set_valign(Gtk.Align.CENTER)
titre = Gtk.Label(label="postmarketOS")
titre.set_name("titre")
texte = Gtk.Label(label=lire())
texte.set_name("texte")
texte.set_justify(Gtk.Justification.CENTER)
roue = Gtk.Spinner()
roue.set_size_request(64, 64)
roue.start()
for x in (titre, roue, texte):
    boite.pack_start(x, False, False, 0)
w.add(boite)
w.show_all()
try:
    w.get_window().lower()                     # the phone's window goes over it
    w.get_window().set_cursor(Gdk.Cursor.new_for_display(Gdk.Display.get_default(), Gdk.CursorType.BLANK_CURSOR))
except Exception:
    pass


def suivre():
    texte.set_text(lire())
    try:
        w.get_window().lower()
    except Exception:
        pass
    return True


GLib.timeout_add_seconds(2, suivre)
Gtk.main()
ATTENTE

install -Dm644 /dev/stdin "$ROOTFS/usr/share/xsessions/osmo-user.desktop" <<'XSESSION'
[Desktop Entry]
Name=osmo-operator - mode utilisateur
Comment=postmarketOS plein ecran ; la couche osmo reste hors de portee
Exec=/usr/local/bin/osmo-user-session
Type=Application
DesktopNames=osmo-user
XSESSION
chmod 0644 "$ROOTFS/usr/share/xsessions/osmo-user.desktop"

# ── The VM: root, on the kiosk display, without a prompt ───────────────────
install -Dm755 /dev/stdin "$ROOTFS/usr/local/sbin/osmo-mode-user-vm" <<'VMHELPER'
#!/bin/bash
set -u
# what the waiting screen says (osmo-user-attente reads this file)
ETAT=/run/osmo-mode-user/etat
dire_etat() { install -d -m 0755 /run/osmo-mode-user; printf '%s\n' "$*" > "$ETAT.nouv" && mv -f "$ETAT.nouv" "$ETAT"; chmod 0644 "$ETAT" 2>/dev/null; }
[ -e "$ETAT" ] && dire_etat reprise || dire_etat attente
# WHICH ENTRY: the XFCE desktop (osmo.pmos=xfce4, account « bureau ») or the
# smartphone (Phosh, account « user »)
compte=user; export OSMO_PMOS_UI=phosh
if grep -qE '(^| )osmo\.pmos=(xfce4|xfce|bureau)( |$)' /proc/cmdline; then
    export OSMO_PMOS_UI=xfce4
    id -u bureau >/dev/null 2>&1 && compte=bureau
fi
# THE KIOSK: no GTK window (its menu bar quits, resets and opens the QEMU
# monitor), and a guest that reaches NOTHING of the host through its network
# card - neither the settings page nor any other service listening on
# 127.0.0.1 - but the 2G bench's ON/OFF switch. Its data goes through its
# modem (the bench's 4G). /etc/default/osmo-mode-user: OSMO_PMOS_NET_RESTRICT=0
# gives the card back (the phone then reaches the host's local services).
[ -r /etc/default/osmo-mode-user ] && . /etc/default/osmo-mode-user
export OSMO_PMOS_KIOSQUE=1 OSMO_PMOS_NET_RESTRICT="${OSMO_PMOS_NET_RESTRICT:-1}"
uid="$(id -u "$compte" 2>/dev/null || echo 1000)"
auth=""
i=0
while [ "$i" -lt 180 ]; do
    for a in "/run/user/$uid/gdm/Xauthority" "/var/lib/osmo-$compte/.Xauthority" "/run/user/$uid/.Xauthority"; do
        if [ -f "$a" ] && [ -S /tmp/.X11-unix/X0 ]; then auth="$a"; break; fi
    done
    [ -n "$auth" ] && break
    i=$((i + 1))
    sleep 1
done
if [ -z "$auth" ]; then
    echo "osmo-mode-user-vm: session X de $compte introuvable" >&2
    exit 1
fi
export DISPLAY=:0 XAUTHORITY="$auth" OSMO_PMOS_NO_PROMPT=1
QEMU=/opt/user_interface/pmos/bin/osmo-pmos-qemu.sh
[ -x "$QEMU" ] || QEMU="$(command -v osmo-pmos-qemu 2>/dev/null || true)"
if [ -z "$QEMU" ] || [ ! -x "$QEMU" ]; then
    echo "osmo-mode-user-vm: osmo-pmos-qemu introuvable" >&2
    dire_etat absent
    sleep 3600
    exit 1
fi
# THE REAL SIZE OF THE SCREEN. The guest boots in the size of its graphics
# card (OSMO_PMOS_RES, read by the pmbootstrap patch) and the session has no
# window manager: any other size leaves a band, or a desktop cut off. Asked
# to the X server of the kiosk; OSMO_PMOS_RES in the unit's environment
# forces one, 1920x1080 only when nothing answers.
res="${OSMO_PMOS_RES:-}"
if [ -z "$res" ]; then
    i=0
    while [ "$i" -lt 20 ] && [ -z "$res" ]; do
        res="$(xrandr --current 2>/dev/null | awk '/\*/ { print $1; exit }')"
        case "$res" in [0-9]*x[0-9]*) ;; *) res="$(xdpyinfo 2>/dev/null | awk '/dimensions:/ { print $2; exit }')" ;; esac
        case "$res" in [0-9]*x[0-9]*) ;; *) res=""; i=$((i + 1)); sleep 1 ;; esac
    done
fi
case "$res" in [0-9]*x[0-9]*) ;; *) res=1920x1080; echo "osmo-mode-user-vm: taille de l ecran inconnue - 1920x1080" >&2 ;; esac
echo "osmo-mode-user-vm: ecran ${res}, interface ${OSMO_PMOS_UI}, compte ${compte}"
# THE SMARTPHONE IS A PHONE: upright, the height of the screen, 9:16 - Phosh
# lays itself out from the shape it is given (a wide screen would make it a
# tablet). The desktop takes the whole screen. Without a window manager a
# window lands in the top left corner: the phone is moved to the middle, over
# the waiting screen, as soon as it appears (and again if QEMU remakes it).
ecran_l="${res%x*}"; ecran_h="${res#*x}"
if [ "$OSMO_PMOS_UI" = phosh ]; then
    tel_l=$(( ecran_h * 9 / 16 / 2 * 2 ))
    [ "$tel_l" -gt "$ecran_l" ] && tel_l="$ecran_l"
    res="${tel_l}x${ecran_h}"
    if command -v xdotool >/dev/null 2>&1; then
        ( x=$(( (ecran_l - tel_l) / 2 )); n=0
          while [ "$n" -lt 150 ]; do
              for w in $(xdotool search --onlyvisible --class qemu 2>/dev/null); do
                  xdotool windowmove "$w" "$x" 0 2>/dev/null
              done
              n=$((n + 1)); sleep 2
          done ) &
    fi
fi
# FIRST START: no decompressed image yet - osmo-pmos-qemu goes through
# osmo-pmos-build (the image of the ISO is decompressed; without it, a
# download or a full install: long, network). Said on the waiting screen.
vsuf=""; [ "$OSMO_PMOS_UI" = phosh ] || vsuf="-$OSMO_PMOS_UI"
work="$(sed -n 's/^work *= *//p' "$HOME/.config/pmbootstrap_v3$vsuf.cfg" 2>/dev/null | head -1)"
[ -n "$work" ] || work="$HOME/.local/var/pmbootstrap$vsuf"
if ls "$work"/chroot_native/home/pmos/rootfs/*.img >/dev/null 2>&1; then
    dire_etat demarrage
else
    dire_etat premiere
    [ -s "/opt/user_interface/pmos/image/qemu-amd64$vsuf.img.zst" ] \
        || echo "osmo-mode-user-vm: pas d image embarquee - telechargement ou installation complete (reseau)" >&2
fi
"$QEMU" "$res"
rc=$?
# the phone was switched off from its own desktop, or QEMU died: the waiting
# screen says so and systemd starts it again (Restart=always)
if [ "$rc" -eq 0 ]; then dire_etat reprise; else dire_etat echec; fi
exit "$rc"
VMHELPER

install -Dm644 /dev/stdin "$ROOTFS/etc/systemd/system/osmo-mode-user-gdm.service" <<'UNITGDM'
[Unit]
Description=osmo-operator - GDM kiosque (ou restauration au boot normal)
# AFTER unlock-home: it is the one that sets custom.conf for this boot
# (session_kiosque); this unit completes it, or does it alone on an image
# without unlock-home.
Before=gdm.service display-manager.service
After=local-fs.target unlock-home.service
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/osmo-mode-user-gdm
[Install]
WantedBy=graphical.target
UNITGDM

install -Dm644 /dev/stdin "$ROOTFS/etc/systemd/system/osmo-mode-user-vm.service" <<'UNITVM'
[Unit]
Description=osmo-operator - postmarketOS plein ecran (mode utilisateur)
ConditionKernelCommandLine=osmo.mode=user
After=osmo-mode-user-gdm.service osmo-banc.service osmo-lte.service
Wants=osmo-banc.service osmo-lte.service
[Service]
Type=simple
User=root
Environment=HOME=/root
Environment=OSMO_PMOS_DISPLAY=sdl
# no OSMO_PMOS_RES here: osmo-mode-user-vm takes the real size of the screen
# (a drop-in with Environment=OSMO_PMOS_RES=<w>x<h> forces one)
Environment=OSMO_PMOS_NO_PROMPT=1
# the monitor and the serial console of QEMU are on stdio: never a terminal
StandardInput=null
ExecStart=/usr/local/sbin/osmo-mode-user-vm
# always: a phone switched off from its own desktop comes back
Restart=always
RestartSec=5
TimeoutStopSec=30
[Install]
WantedBy=graphical.target
UNITVM

install -d "$ROOTFS/etc/systemd/system/graphical.target.wants"
ln -sfn /etc/systemd/system/osmo-mode-user-gdm.service \
        "$ROOTFS/etc/systemd/system/graphical.target.wants/osmo-mode-user-gdm.service"
ln -sfn /etc/systemd/system/osmo-mode-user-vm.service \
        "$ROOTFS/etc/systemd/system/graphical.target.wants/osmo-mode-user-vm.service"

# ── No console, no question, in user mode only ─────────────────────────────
# TEMPLATE drop-ins (every instance): the live key logs root in on tty1 and
# ttyS0 without a password (84-comptes.sh), and logind starts a getty on any
# console one switches to. The normal boot is untouched (the condition is on
# the kernel line).
for _u in getty@.service serial-getty@.service console-getty.service; do
    install -d "$ROOTFS/etc/systemd/system/$_u.d"
    cat > "$ROOTFS/etc/systemd/system/$_u.d/20-osmo-mode-user.conf" <<'NOGETTY'
[Unit]
# user mode (kiosk): no login prompt anywhere
ConditionKernelCommandLine=!osmo.mode=user
NOGETTY
done
# the black box asks its passphrase on the console at the FIRST boot of an
# installed bench (osmo-diffs-init.service): not to a kiosk - asked at the
# next normal boot, as when nothing is typed.
# the settings page (osmo-reglages, 127.0.0.1:8090) runs anything as root and
# has no password: not in a mode whose whole point is to hand over nothing
install -d "$ROOTFS/etc/systemd/system/osmo-reglages.service.d"
cat > "$ROOTFS/etc/systemd/system/osmo-reglages.service.d/20-osmo-mode-user.conf" <<'NOREGL'
[Unit]
ConditionKernelCommandLine=!osmo.mode=user
NOREGL
install -d "$ROOTFS/etc/systemd/system/osmo-diffs-init.service.d"
cat > "$ROOTFS/etc/systemd/system/osmo-diffs-init.service.d/20-osmo-mode-user.conf" <<'NOINIT'
[Unit]
ConditionKernelCommandLine=!osmo.mode=user
NOINIT
unset _u
echo -e "  ${GREEN}✓${NC} session kiosque + VM pmOS ; 2G/4G demarres par systemd, hors de portee de user"
echo -e "  ${GREEN}✓${NC} mode utilisateur : ni getty, ni changement de console, ni ssh, ni question (phrase, PIN, boite)"

# ── Installed system: a GRUB entry, generated by grub-mkconfig ─────────────
# /etc/grub.d/40_osmo_mode_user recomputes the newest kernel and the root
# UUID at every update-grub (Calamares, osmo-racine-live actualiser). It is
# skipped when the root is not directly readable by GRUB (LUKS): the live ISO
# entry below remains available.
install -Dm755 /dev/stdin "$ROOTFS/etc/grub.d/40_osmo_mode_user" <<'GRUBENTRY'
#!/bin/sh
set -e
version=""
for k in /boot/vmlinuz-*; do
    [ -e "$k" ] || continue
    v="${k#/boot/vmlinuz-}"
    if [ -z "$version" ]; then
        version="$v"
    elif command -v dpkg >/dev/null 2>&1 && dpkg --compare-versions "$v" gt "$version" 2>/dev/null; then
        version="$v"
    fi
done
[ -n "$version" ] || exit 0
[ -e "/boot/initrd.img-$version" ] || exit 0
uuid="$(grub-probe --target=fs_uuid / 2>/dev/null || true)"
[ -n "$uuid" ] || exit 0
entree() {   # entree TITLE KERNEL-ARGUMENT
cat <<EOF
menuentry '$1' --class ubuntu --class os {
    load_video
    insmod gzio
    insmod part_gpt
    insmod ext2
    search --no-floppy --fs-uuid --set=root $uuid
    linux /boot/vmlinuz-$version root=UUID=$uuid ro quiet splash osmo.mode=user $2
    initrd /boot/initrd.img-$version
}
EOF
}
entree 'osmo-operator - mode utilisateur : smartphone postmarketOS' osmo.pmos=phosh
entree 'osmo-operator - mode utilisateur : bureau XFCE postmarketOS' osmo.pmos=xfce4
GRUBENTRY
chmod 0755 "$ROOTFS/etc/grub.d/40_osmo_mode_user"
echo -e "  ${GREEN}✓${NC} GRUB installe : entrees ${CYAN}mode utilisateur${NC} smartphone et bureau XFCE"

# End of module: always 0.
true
