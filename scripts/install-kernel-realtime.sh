#!/bin/bash
# Install Canonical's PREEMPT_RT kernel on the native bench.
set -euo pipefail

usage() {
    printf '%s\n' "Usage: sudo $0 [--check]" \
        'Attache la machine à Ubuntu Pro si nécessaire, active realtime-kernel et installe le noyau.' \
        '--check vérifie la racine et GRUB sans modifier APT.'
}

fail() { printf 'install-kernel-realtime: %s\n' "$*" >&2; exit 1; }

pro_state() {
    pro status --format json | python3 -c '
import json, sys
p = json.load(sys.stdin)
if sys.argv[1] == "attached":
    print("yes" if p["attached"] else "no")
else:
    print(next((s["status"] for s in p["services"] if s["name"] == sys.argv[1]), ""))
' "$1"
}

install_rt() {
    local action=$1 overlay=$2 attached enabled image release rt_release= cfg=/boot/grub/grub.cfg
    local root_dev boot_dev
    root_dev=$(grub-probe --target=device /) || fail 'GRUB ne trouve pas la racine.'
    boot_dev=$(grub-probe --target=device /boot) || fail 'GRUB ne trouve pas /boot.'
    printf 'Périphériques détectés par GRUB : / = %s, /boot = %s\n' "$root_dev" "$boot_dev"
    [[ $action != --check ]] || return 0

    attached=$(pro_state attached)
    if [[ $attached != yes ]]; then
        pro attach --no-auto-enable
    fi
    enabled=$(pro_state realtime-kernel)
    if [[ $enabled != enabled ]]; then
        # Set up the Pro APT source, then let the one apt command below install
        # or finish configuring the packages, including the GRUB hooks.
        pro enable realtime-kernel --access-only --assume-yes
    fi
    apt-get install --assume-yes --no-remove ubuntu-realtime
    [[ $(dpkg-query -W -f='${db:Status-Status}' ubuntu-realtime) == installed ]] ||
        fail 'ubuntu-realtime n’est pas configuré.'

    update-grub
    if [[ $overlay == yes ]]; then
        # Same as osmo-racine-live: GRUB must not write grubenv at boot on
        # the measured system disk. Validate the generated file before use.
        local tmp_cfg
        tmp_cfg=$(mktemp /boot/grub/grub.cfg.osmo-rt.XXXXXX)
        if ! sed -E 's/save_env( +[A-Za-z_]+)+/true/g' "$cfg" > "$tmp_cfg" ||
           ! grub-script-check "$tmp_cfg"; then
            rm -f -- "$tmp_cfg"
            fail 'la configuration GRUB sans écriture de grubenv est invalide.'
        fi
        chmod --reference="$cfg" "$tmp_cfg"
        mv -f -- "$tmp_cfg" "$cfg"
    fi
    grub-script-check "$cfg"

    for image in /boot/vmlinuz-*-realtime*; do
        release=${image#/boot/vmlinuz-}
        if [[ -s $image && -s /boot/initrd.img-$release ]] &&
           grep -qx 'CONFIG_PREEMPT_RT=y' "/boot/config-$release" &&
           grep -Fq "vmlinuz-$release " "$cfg" && grep -Fq "initrd.img-$release" "$cfg"; then
            rt_release=$release
        fi
    done
    [[ -n $rt_release ]] || fail 'aucun noyau PREEMPT_RT avec initramfs dans GRUB.'
    printf 'Noyau PREEMPT_RT configuré : %s\n' "$rt_release"
    if [[ $overlay == yes ]]; then
        printf '%s\n' 'Enregistre la session sur disque avec sudo osmo-valider-session (phrase de /home).'
    fi
    printf '%s\n' 'Après redémarrage, vérifie le noyau actif avec uname -r et cat /sys/kernel/realtime.'
}

overlay_rt() {
    local action=$1 parent_ns=$2 dev fs fstab_dev fstab_fs
    [[ $(readlink /proc/self/ns/mnt) != "$parent_ns" ]] || fail 'espace de montage non isolé.'
    read -r dev fs < <(findmnt -rn -o SOURCE,FSTYPE --mountpoint /media/root-ro) ||
        fail 'racine persistante introuvable sous /media/root-ro.'
    [[ $fs == ext4 && -b $dev ]] || fail '/media/root-ro doit être une partition ext4 installée.'
    [[ $(findmnt -rn -o SOURCE,FSTYPE -T /boot/grub) == 'overlayroot overlay' ]] ||
        fail '/boot/grub doit faire partie de la racine overlay d’osmo-operator.'
    read -r fstab_dev fstab_fs < <(findmnt --fstab --evaluate --tab-file /media/root-ro/etc/fstab \
        -rn -o SOURCE,FSTYPE --mountpoint /) || fail 'fstab persistant incomplet.'
    [[ $fstab_fs == ext4 && $fstab_dev -ef $dev ]] || fail 'le fstab et la partition réelle sont incohérents.'

    export OSMO_RT_ROOT_DEVICE=$dev
    OSMO_RT_STAGE=$(mktemp -d)
    export OSMO_RT_STAGE
    trap 'rm -rf -- "$OSMO_RT_STAGE"' EXIT
    cp /usr/sbin/grub-probe "$OSMO_RT_STAGE/grub-probe.real"
    cat > "$OSMO_RT_STAGE/grub-probe" <<'PROBE'
#!/bin/bash
# Translate just the paths backed by the validated ext4 root; leave EFI and
# device probes alone. This file is visible only in the installer's namespace.
if (( $# > 0 )); then
    case "${!#}" in
        /|/boot|/boot/*)
            if [[ $(findmnt -rn -o SOURCE,FSTYPE -T "${!#}") == 'overlayroot overlay' ]]; then
                exec "$OSMO_RT_STAGE/grub-probe.real" "${@:1:$#-1}" --device "$OSMO_RT_ROOT_DEVICE"
            fi ;;
    esac
fi
exec "$OSMO_RT_STAGE/grub-probe.real" "$@"
PROBE
    chmod 755 "$OSMO_RT_STAGE/grub-probe"
    mount --bind "$OSMO_RT_STAGE/grub-probe" /usr/sbin/grub-probe
    # initramfs-tools needs the real root entry to include fsck.ext4.
    mount --bind /media/root-ro/etc/fstab /etc/fstab
    install_rt "$action" yes
}

main() {
    local action=${1:-install} root self cmd
    [[ $# -le 1 ]] || { usage >&2; exit 2; }
    case $action in
        -h|--help) usage; return 0 ;;
        install|--check) ;;
        *) usage >&2; exit 2 ;;
    esac
    (( EUID == 0 )) || fail 'lance le script avec sudo.'
    for cmd in apt-get dpkg-query pro python3 grub-probe update-grub grub-script-check; do
        command -v "$cmd" >/dev/null || fail "$cmd est introuvable."
    done
    root=$(findmnt -rn -o SOURCE,FSTYPE --mountpoint /)
    case $root in
        'overlayroot overlay')
            [[ -x /usr/local/bin/osmo-valider-session ]] || fail 'validation de session osmo-operator introuvable.'
            self=$(realpath -- "${BASH_SOURCE[0]}")
            exec unshare --mount --propagation private -- bash -c \
                'source "$1"; overlay_rt "$2" "$3"' _ "$self" "$action" "$(readlink /proc/self/ns/mnt)"
            ;;
        *' overlay') fail 'lance l’installation depuis le système Ubuntu natif.' ;;
        *) install_rt "$action" no ;;
    esac
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then main "$@"; fi
