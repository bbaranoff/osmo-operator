# TODO — to check

What the split of 2026-12-06 and the DSP hot plug changed, and was NOT run for real yet.
Only syntax (`bash -n`, `py_compile`), `--help` output and the existence of every target
path were checked. Tick each line once seen working.

## 0. Before anything

- [ ] Create the eight repositories on GitHub (`bbaranoff/<name>`) and push them:
      operator, no_rf, osmo-gtk, pmos, scripts, configs, calamares, addition.
      Until then, Docker and the native install fail at the clone
      (workaround: `--build-arg <NAME>_REPO=<url or mirror>`, or `<NAME>_REPO=` in the environment).
- [ ] Review then merge the osmo-operator branch `split-operator-no_rf`.
- [ ] Commit qosmo (hot plug, `-N`, `-D`, install link) and c54x_exe (`make install`, `arm_perdu`, `dspcon` messages).

## 1. The phone (qosmo + c54x_exe)

- [ ] Restart `dspcon`, `qosmocon`, `mobile` (the running ones are the old binaries).
- [ ] `mobile` takes `/tmp/osmocom_l2` and camps on the cell.
- [ ] A second client on `/tmp/osmocom_l2_1` (`qosmocon -N 1`) gets L1CTL too.
- [ ] dspcon after qosmocon: yellow « DSP joined », firmware reboot, mobile camps again.
- [ ] dspcon killed: « DSP gone », reboot without DSP; dspcon back: reboot with it.
- [ ] qosmocon killed: dspcon stays and accepts the next qosmocon.
- [ ] `qosmocon -D none`: no DSP wait, gr-gsm chain (`run.sh`) unchanged.

## 2. The network and the bridge (operator + no_rf)

- [ ] `operator`: every service up, `operator --status`, `operator --stop`.
- [ ] `op_norf`: operator then no_rf, tmux attaches; `op_norf --stop`.
- [ ] `no_rf` / `no_rf air` / `no_rf --status | --stop`.
- [ ] `operator/install.sh --check`: libosmo-gprs still reported MANQUE (package names differ).
- [ ] `globals.conf` is now written in `/opt/GSM/operator/` (no longer in osmo-operator):
      osmo-reglages, osmo-db, globals-complet, kconfig read it there.

## 3. osmo-operator delegating

- [ ] `./start.sh --check-paths` (with the bench stopped).
- [ ] `./start.sh` full start: run.sh = `operator/operateur/run.sh`, regeneration of the
      configs from `operator` (startup_scripts/11), bridge from `no_rf` (09, 15),
      `C123_WINDOW` from osmo-gtk (13-flotte), fleet `scripts/ms-flotte.sh`.
- [ ] `start_core.sh`, `start_ran.sh`, `start_ms.sh` (start-phase.sh from `scripts`).
- [ ] `launch/start-docker.sh` (generate_configs.sh, asound, SMS routing from `operator`).
- [ ] `update.sh` on an installed machine: osmo-gtk / c123 links (make install of osmo-gtk),
      osmo-pmos from `pmos`, gapk-start.sh from `operator`, voix-forks from `scripts`.
- [ ] systemd: `osmo-dsp-rom-max.service`, `osmo-egprs-dsp.service` (now `/opt/GSM/scripts/`).
- [ ] Desktop entries: osmo-launch (Exec `/opt/GSM/osmo-gtk/...`), osmo-gtk.
- [ ] tools: osmo-ms-ajouter (ecran → osmo-gtk), osmo-firmware-seul, osmo-launcher
      (osmo_gtk_style imported from osmo-gtk), conky, osmo-wallpaper, plymouth-*, osmo-lte-install
      (`configs/srsran`, `configs/open5gs` from `configs`).

## 4. Install, image, ISO

- [ ] `sudo ./install.sh`: 30-sources clones the eight, 70-configs from `operator`,
      80-bureau runs the make install of osmo-gtk, no_rf, operator, pmos.
- [ ] `docker build` (Dockerfile): base clones the eight, osmo-core finds the network patches
      in `/opt/GSM/operator/patches`, grgsm `/opt/GSM/interface/scripts/build_gnuradio.sh`,
      pmbootstrap patch from `pmos`.
- [ ] `build.sh --build-run` (Dockerfile.run): pull of the eight, copy from `operator`.
- [ ] `build-iso.sh`: 70-scripts fills `/opt/GSM/<name>` in the image when missing,
      85 (Calamares from `calamares`, conky/wallpapers from `configs`),
      86 (plymouth, bash prompt), 88 (pmos copied whole, 4G configs), 89 (crypthome).
- [ ] `packaging/build-debs.sh pont`: package now installs `/opt/GSM/no_rf/pont`.
- [ ] armbian `customize-image.sh`.

## 5. The new repositories themselves

- [ ] osmo-gtk: the window opens; Installation/Kconfig/Tests/Wiki tabs find osmo-operator;
      tests « pont.tests_tchh » run in no_rf; TTCN and `scripts/check.sh` in operator;
      Magnetite (scripts) and « addition --magnetite »; skins listed from `osmo-gtk/data`.
- [ ] pmos: `osmo-pmos up` (phonesim from osmo-operator, audio.sh from operator);
      `osmo-pmos-install` sourced by addition / update / ISO uses the pmos tree.
- [ ] pmos workflow `build-pmos-image.yml`: publishes in pmos's releases, while
      the scripts still download from osmo-operator's `pmos-image` release: pick one.
- [ ] addition: window and `--status`; finds `tools/*-install.sh` in osmo-operator.
- [ ] scripts: banc-repro finds start-native.sh; egprs-dsp / calypso-mode read
      `operator/configs/gprs`; magnetite-c139 opens c123 from osmo-gtk.
- [ ] The docs (wiki/, doc/) still name `pont/`, `scripts/`, `configs/` relatively:
      read them as `no_rf/pont/`, `scripts`/`operator` repo, `configs`/`operator` repo.
