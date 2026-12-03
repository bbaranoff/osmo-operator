#!/usr/bin/env python3
# pont_dsp.py - the bridge of the DSP setup (c54x_exe --arm, bursts to the
# C54x BSP on --dsp-port 6702). The grgsm setup has its own entry point,
# pont.py, with its own defaults; both share the package (trx, downlink,
# uplink, A5 ciphering).
#
# This entry point starts pont.dsp.main, the real DSP bridge: same building
# blocks, but the dedicated state follows the DSP instead of the bridge's own
# decoding (see pont/dsp/__init__.py). pont/__init__.py and pont.py do not
# depend on it. Started by c54x_exe/run.sh in MODE=dsp (default PONT_PY), so
# also by start-native.sh --dsp.
import os
import sys

# An uplink burst woken up after its frame is still sent, up to 26 frames
# late: the BTS files it by its fn (see trx.py Transmitter.run).
os.environ.setdefault("PONT_UL_RETARD_MAX", "26")
# The Kc is kept after the release (pont/dsp/uplink.py): the retention is
# what keeps it readable once montant.c is back in clear.
os.environ.setdefault("PONT_KC_RETENTION", "1")
# THE AIR MULTIPLEX, ONE INCREMENT PER INSTANCE. With a classic BTS the bridge is the only air: every
# other Calypso instance (a lone firmware of tools/osmo-firmware-seul.sh, a listener of
# tools/osmo-ms-ajouter.sh) hears the cell through a COPY of the downlink sent to its BSP, and is
# heard through its own TX ring, multiplexed towards the BTS (pont/dsp/uplink.py, annex rings).
# Both lists follow the instance number, as c54x_exe/run.sh derives them:
#   BSP port  6702 + 10 * (N - 1) + (30 if N >= 3)   -> 2: 6712, 3: 6752, 4: 6762, 5: 6772, 6: 6782
#   TX ring   /dev/shm/calypsoN/calypso_tx_rom
# Before 2026-12-03 only instance 4 had both (and 6 the downlink): Magnetite launched in instance 2
# from the Firmware tab received no burst at all (apm-bilan: PM <- burst 0) and searched for ever.
# A port without a listener or a ring that does not exist costs nothing. PONT_INSTANCES (default
# "2 3 4 5 6") names the instances served; PONT_DSP_COPIES / PONT_UL_ANNEXES still override each list
# (empty cuts it).
# 6790: the air of tools/osmo-ms-pont.py (constellation, eye, TDMA grid), so that the window shows
# the bench launched by start.sh / launch.sh too.
_instances = [int(n) for n in os.environ.get("PONT_INSTANCES", "2 3 4 5 6").replace(",", " ").split()
              if n.isdigit() and int(n) >= 2]
os.environ.setdefault("PONT_DSP_COPIES", " ".join(
    [str(6702 + 10 * (n - 1) + (30 if n >= 3 else 0)) for n in _instances] + ["6790"]))
os.environ.setdefault("PONT_UL_ANNEXES", " ".join("/dev/shm/calypso%d/calypso_tx_rom" % n for n in _instances))

sys.path[0] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from pont.dsp import main

if __name__ == "__main__":
    main()
