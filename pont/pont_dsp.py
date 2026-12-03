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
# THE AIR MULTIPLEX IS NO LONGER HERE. The bridge is the SEED (pont/graine.py, udp 6791): it holds the
# BTS and the bench mobile. Every other Calypso instance (a lone firmware of tools/osmo-firmware-seul.sh,
# a listener of tools/osmo-ms-ajouter.sh) is served by the multiplexer pont/air.py --graine, which the
# bridge launches (PONT_AIR=0: by hand): downlink to its BSP, uplink read in its TX ring, by instance:
#   BSP port  6702 + 10 * (N - 1) + (30 if N >= 3)   -> 2: 6712, 3: 6752, 4: 6762, 5: 6772, 6: 6782
#   TX ring   /dev/shm/calypsoN/calypso_tx_rom
# PONT_INSTANCES (default "2 3 4 5 6") names the instances the air serves.
# PONT_DSP_COPIES keeps the RAW copies of the downlink only (6790: the air view of
# tools/osmo-ms-pont.py). A port the air serves is taken out of it: a launcher that still sets
# "6762 6790" would otherwise give instance 4 every burst twice.
_instances = [int(n) for n in os.environ.get("PONT_INSTANCES", "2 3 4 5 6").replace(",", " ").split()
              if n.isdigit() and int(n) >= 2]
os.environ["PONT_INSTANCES"] = " ".join(str(n) for n in _instances)
_air = os.environ.get("PONT_AIR", "1") != "0" and os.environ.get("PONT_GRAINE_PORT", "6791") not in ("", "0")
_servis = {6702 + 10 * (n - 1) + (30 if n >= 3 else 0) for n in _instances} if _air else set()
os.environ["PONT_DSP_COPIES"] = " ".join(
    p for p in os.environ.get("PONT_DSP_COPIES", "6790").replace(",", " ").split()
    if not (p.isdigit() and int(p) in _servis))

sys.path[0] = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from pont.dsp import main

if __name__ == "__main__":
    main()
