# osmo-operator — arm64 / Raspberry Pi 4

The same stack, built for arm64 and shipped as **SD card images** for the
Raspberry Pi 4 and the Orange Pi 5 family (Armbian 24.04 base, built by
`armbian/build-armbian.sh`). It is not a live ISO: the root filesystem
is a persistent ext4.

← [README](../README.md) · Details: [wiki/ISO](../wiki/ISO.md), [wiki/Build](../wiki/Build.md)

## What you get, and what you don't

| | arm64 image |
|---|---|
| Format | the Armbian `.img` of each board (in `output/images/` of armbian/build) |
| Base | Armbian 24.04, kernel and BSP of the board (apt.armbian.com); `--board=rpi4\|opi5\|all\|<board>` |
| 2G bench | yes: Osmocom core, Calypso QEMU, gr-gsm and DSP layer 1s, compiled natively for aarch64 |
| `--lite`, `--all` | no: refused by `build-iso.sh` for arm64 |
| Desktop (`--desktop`) | GNOME and the bench desktop, through Armbian's desktop build; no installer |
| 4G / CSFB / postmarketOS | no: srsRAN and Open5GS are not built for aarch64 (`iso_modules/88-lte-pmos.sh` exits early) |

## Flash and boot

```bash
sudo dd if=<image Armbian>.img of=/dev/sdX bs=4M status=progress conv=fsync
```

At first boot Armbian grows the root partition to fill the card.
Then use the bench as in [README-native](README-native.md): `./start-native.sh`.

## Build it

On an x86 host everything is emulated (qemu-user-static, `docker buildx
--platform linux/arm64`, the Armbian chroot): expect about ten hours for
the first build. The `.deb` cache makes later builds short.

```bash
sudo ./build.sh --arch=arm64          # the arm64 Docker image only (tagged :arm64)
sudo ./build-iso.sh --arm [--board=rpi4|opi5|all] [--desktop]   # the SD images (Armbian framework)
```

On an arm64 host, `build.sh` sees that target and host match and takes the
native path: no qemu-user, no buildx `--platform`.

Specific to the arm64 build:

- `build-iso.sh --arm` hands over to `armbian/build-armbian.sh` before any
  ISO module runs (`iso_modules/00-options.sh`): kernel, BSP, firmware and
  image come from the Armbian framework.
- `armbian/userpatches/customize-image.sh` installs the stack in the image
  chroot (packages, the arm64 `.deb`s, `/opt/GSM`) and compiles `toast`, the
  `qosmo` launcher and `c54x_exe` / `grgsm_exe` natively, so that no x86
  binary ends up in the rootfs.
- `--lite` and `--all` are refused with `--arm`.

Host packages: `./build.sh --arm` installs everything the arm64 chain needs on
the host (`qemu-user-static`, `binfmt-support`, `docker-buildx`, `debootstrap`,
`mtools`, `dosfstools`, `e2fsprogs`, `kpartx`, ...).

## CI

- `.github/workflows/docker-arm.yml` builds the arm64 base image **natively**
  on an `ubuntu-24.04-arm` runner (the emulated x86 path does not fit in
  GitHub's 6-hour job limit) and publishes it to GHCR as
  `osmocom-nitb:base-arm64-<fingerprint>`.
- `.github/workflows/build-arm.yml` pulls that image and produces the SD image.
  It runs on tags `rpi-*` / `arm-*` or by hand.

## Build it with the official Armbian framework (armbian/build)

`armbian/build-armbian.sh` builds the same image through
[github.com/armbian/build](https://github.com/armbian/build) instead of the
hand-made assembly of `build-iso.sh --arm`: Armbian produces the kernel, the
board support, the firmware partition and the `.img`; the stack is dropped in
through the framework's own hook, `userpatches/customize-image.sh`, with the
contents of the project's arm64 Docker image bind-mounted as `/tmp/overlay`.

```bash
sudo ./build.sh --arch=arm64                        # host packages (qemu-user, binfmt, buildx...) + the arm64 stack image, once
sudo armbian/build-armbian.sh                       # clone armbian/build, overlay, compile.sh
sudo armbian/build-armbian.sh --prepare             # everything but compile.sh (inspect userpatches/)
sudo armbian/build-armbian.sh --board=orangepi5 --branch=edge
```

| option | effect |
|---|---|
| `--board=`, `--branch=`, `--release=` | Armbian target (defaults `rpi4b`, `current`, `noble`) |
| `--armbian-dir=` | where armbian/build is cloned (default `/opt/GSM/armbian-build`) |
| `--image=` | stack image to overlay; default `osmocom-nitb:arm64` if present, else `ghcr.io/<repo>/osmocom-nitb:base-arm64-<fingerprint>` |
| `--desktop`, `--banc`, `--multi` | what the overlay enables |
| `--prepare` | everything but `compile.sh` |
| `--no-stack` | a bare Armbian image |
| `--update`, `--install-deps`, `--dry-run`, `--build-image` | refresh the clone, host dependencies, show the plan, rebuild the stack image first |

The image lands in `<armbian-dir>/output/images/`. `customize-image.sh`
installs the runtime packages, `dpkg -i` the build `.deb`s, copies
`/usr/local`, `/opt/GSM`, `/etc/osmocom` and the units, compiles natively what
an x86 host cannot (toast, the qosmo launcher, `c54x_exe`/`grgsm_exe`, the
bench `.deb`s), sets the accounts (root/osmo, osmocom/osmo) and skips Armbian's
first-login wizard.

## postmarketOS instead of Armbian (Raspberry Pi 4, Orange Pi 5 Max)

The Armbian images above are the full Ubuntu bench. A lighter path, built on postmarketOS (Phosh,
a Huawei E3372h stick, the c54x.org phone) and carrying its own GSM node (the `operator-dsp` bench
ported to Alpine packages, `c54x-noeud-pi`, A5/1 only), lives in
[bbaranoff/pmos](https://github.com/bbaranoff/pmos):

```bash
osmo-pmos-rpi          # Raspberry Pi 4  -> dist/rpi4-phosh.img.xz
osmo-pmos-opi5max      # Orange Pi 5 Max -> dist/opi5max-phosh.img.xz
```

Both boards share one kernel apk (linux-postmarketos-stable, clang) and the same node packages. The
Orange Pi 5 Max (RK3588, 4x A76 + 4x A55) boots mainline U-Boot from the SD card; its four A76 cores
take the four heavy processes of the bench that saturate a Pi 4. Its built-in WiFi (AP6611s) has no
mainline support: Ethernet or a USB dongle. Details, and what still needs the board:
[pmos README](https://github.com/bbaranoff/pmos#the-orange-pi-5-max-osmo-pmos-opi5max).
