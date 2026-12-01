#!/bin/bash
# iso_modules/84b-mode-user.sh - step 8d-bis: the GRUB « mode utilisateur ».
# Sourced by build-iso.sh in numeric order (same shell, variables, functions);
# not meant to run on its own. A top-level `return` means "nothing to do here".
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
# unit waits for the kiosk Xauthority, then runs osmo-pmos-qemu in SDL. The
# SDL window has no decoration and fills the 1080p screen, so the kiosk sees
# only the pmOS desktop.
#
# NO SERVICE IS MODIFIED. osmo-banc.service and osmo-lte.service are started
# as dependencies (Wants=), with their configuration untouched. In the normal
# boot the units of this module are skipped by ConditionKernelCommandLine.

# No GDM: there is no graphical mode to give to the user.
if [ "${ISO_DESKTOP:-0}" != "1" ] && [ ! -d "$ROOTFS/etc/gdm3" ]; then
    return 0
fi

echo -e "${GREEN}[8d-bis/9] Mode utilisateur (pmOS plein ecran, GRUB)...${NC}"

# ── The account: unprivileged, no sudo, ephemeral home ─────────────────────
chroot "$ROOTFS" env LC_ALL=C.UTF-8 LANGUAGE= bash -c '
set -u
id -u user >/dev/null 2>&1 || useradd -m -d /var/lib/osmo-user -s /bin/bash -c "Compte utilisateur (mode user)" user
echo "user:user" | chpasswd
for g in audio video render; do
    getent group "$g" >/dev/null && usermod -aG "$g" user
done
mkdir -p /var/lib/osmo-user/.config
echo yes > /var/lib/osmo-user/.config/gnome-initial-setup-done
chown -R user:user /var/lib/osmo-user
' 2>/dev/null || echo -e "  ${YELLOW}!${NC} compte user incomplet"
echo -e "  ${GREEN}✓${NC} compte ${CYAN}user${NC} (sans sudo, home /var/lib/osmo-user)"

# ── GDM: kiosk autologin in user mode, operator config restored otherwise ──
install -Dm755 /dev/stdin "$ROOTFS/usr/local/sbin/osmo-mode-user-gdm" <<'GDMHELPER'
#!/bin/bash
set -u
# GDM has no "this boot only" configuration: it reads custom.conf. In user
# mode the operator's autologin is saved once and replaced by the kiosk; on
# the next normal boot it is restored. Without this, a single user-mode boot
# would turn every later boot into the kiosk (installed system).
state=/var/lib/osmo-mode-user
install -d /etc/gdm3 /var/lib/AccountsService/users /var/lib/osmo-user/.config
if grep -q 'osmo.mode=user' /proc/cmdline; then
    install -d "$state"
    if [ ! -e "$state/custom.conf.saved" ] && [ ! -e "$state/custom.conf.absent" ]; then
        if [ -f /etc/gdm3/custom.conf ]; then
            cp -p /etc/gdm3/custom.conf "$state/custom.conf.saved"
        else
            : > "$state/custom.conf.absent"
        fi
    fi
    cat > /etc/gdm3/custom.conf <<'CONF'
[daemon]
AutomaticLoginEnable=true
AutomaticLogin=user
WaylandEnable=false
CONF
    cat > /var/lib/AccountsService/users/user <<'AC'
[User]
Language=fr_FR.UTF-8
XSession=osmo-user
SystemAccount=false
AC
    printf '[Desktop]\nSession=osmo-user\n' > /var/lib/osmo-user/.dmrc
    chown -R user:user /var/lib/osmo-user 2>/dev/null || true
else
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
exec sleep infinity
SESSION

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
uid="$(id -u user 2>/dev/null || echo 1000)"
auth=""
i=0
while [ "$i" -lt 180 ]; do
    for a in "/run/user/$uid/gdm/Xauthority" "/var/lib/osmo-user/.Xauthority" "/run/user/$uid/.Xauthority"; do
        if [ -f "$a" ] && [ -S /tmp/.X11-unix/X0 ]; then auth="$a"; break; fi
    done
    [ -n "$auth" ] && break
    i=$((i + 1))
    sleep 1
done
if [ -z "$auth" ]; then
    echo "osmo-mode-user-vm: session X de user introuvable" >&2
    exit 1
fi
export DISPLAY=:0 XAUTHORITY="$auth" OSMO_PMOS_NO_PROMPT=1
QEMU=/opt/user_interface/pmos/bin/osmo-pmos-qemu.sh
[ -x "$QEMU" ] || QEMU="$(command -v osmo-pmos-qemu 2>/dev/null || true)"
if [ -z "$QEMU" ] || [ ! -x "$QEMU" ]; then
    echo "osmo-mode-user-vm: osmo-pmos-qemu introuvable" >&2
    exit 1
fi
exec "$QEMU" bureau
VMHELPER

install -Dm644 /dev/stdin "$ROOTFS/etc/systemd/system/osmo-mode-user-gdm.service" <<'UNITGDM'
[Unit]
Description=osmo-operator - GDM kiosque (ou restauration au boot normal)
Before=gdm.service
After=local-fs.target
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
Environment=OSMO_PMOS_RES=1920x1080
Environment=OSMO_PMOS_NO_PROMPT=1
ExecStart=/usr/local/sbin/osmo-mode-user-vm
Restart=on-failure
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
echo -e "  ${GREEN}✓${NC} session kiosque + VM pmOS ; 2G/4G demarres par systemd, hors de portee de user"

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
cat <<EOF
menuentry 'osmo-operator - mode utilisateur (postmarketOS plein ecran)' --class ubuntu --class os {
    load_video
    insmod gzio
    insmod part_gpt
    insmod ext2
    search --no-floppy --fs-uuid --set=root $uuid
    linux /boot/vmlinuz-$version root=UUID=$uuid ro quiet splash osmo.mode=user
    initrd /boot/initrd.img-$version
}
EOF
GRUBENTRY
chmod 0755 "$ROOTFS/etc/grub.d/40_osmo_mode_user"
echo -e "  ${GREEN}✓${NC} GRUB installe : entree ${CYAN}mode utilisateur${NC}"

# End of module: always 0.
true
