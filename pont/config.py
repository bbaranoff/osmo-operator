import argparse
import os
from dataclasses import dataclass


def _env(name, default):
    return os.environ.get(name, default)


def arfcn_du_banc():
    """[2026-12-04] The ARFCN of the cell, for the GSMTAP the bridge emits: PONT_ARFCN, else the one
    start.sh exports (ARFCN, PLAN_ARFCN), else the radio plan, else 1. The default used to be 514 (the
    old DCS1800 plan): the bridge started without PONT_ARFCN stamped its frames ARFCN 514 next to the
    cell's ARFCN 1 (page Trames)."""
    for n in ("PONT_ARFCN", "ARFCN", "PLAN_ARFCN"):
        v = os.environ.get(n, "").strip()
        if v.isdigit():
            return v
    try:
        with open("/etc/osmocom/radio-plan.env") as f:
            for l in f:
                if l.startswith("PLAN_ARFCN="):
                    v = l.split("=", 1)[1].strip().strip('"')
                    if v.isdigit():
                        return v
    except OSError:
        pass
    return "1"


def _flag(name, default):
    return _env(name, default) not in ("0", "", "no")


@dataclass(frozen=True)
class Config:
    trx_bind: str
    trx_base: int
    dsp_port: int          # >0: copy every DL burst to the DSP (BSP UDP, 6702)
    arfcn: int
    bsic: int
    ul_fn_advance: int
    window_tol: int
    window_essais: int
    ul_retard_max: int
    rssi: int
    gsmtap_port: int
    sch_port: int
    tap: bool
    tap_port: int
    bsc_cfg: str
    clock_period: int
    kc_retention: bool
    record: bool
    record_ul: bool
    record_dl_path: str
    record_ul_path: str
    record_dl_fifo: str
    record_ul_fifo: str
    record_max_mb: int
    record_min_free_mb: int
    record_osr: int


def parse(argv=None):
    p = argparse.ArgumentParser(prog="pont", description="Pont TRX entre le BTS et la couche 1 gr-gsm de QEMU")
    p.add_argument("--arfcn", type=int, default=int(arfcn_du_banc()))
    p.add_argument("--bsic", type=int, default=int(_env("PONT_BSIC", "7")))
    p.add_argument("--trx-bind", default=_env("PONT_TRX_BIND", "127.0.0.1"))
    p.add_argument("--trx-base", type=int, default=int(_env("PONT_TRX_BASE", "5700")))
    p.add_argument("--dsp-port", type=int, default=int(_env("PONT_DSP_PORT", "0")),
                   help="port UDP du BSP du DSP C54x (c54x_exe --arm / qosmo-dsp) : 6702 ; 0 = coupe")
    p.add_argument("--bsc-cfg", default=_env("PONT_BSC_CFG", "/etc/osmocom/osmo-bsc.cfg"))
    p.add_argument("--no-tap", action="store_true", default=not _flag("PONT_TAP", "1"))
    p.add_argument("--no-record", action="store_true", default=not _flag("PONT_AIRREC", "1"))
    a = p.parse_args(argv)
    return Config(
        trx_bind=a.trx_bind,
        trx_base=a.trx_base,
        dsp_port=a.dsp_port,
        arfcn=a.arfcn,
        bsic=a.bsic,
        ul_fn_advance=int(_env("PONT_UL_FN_ADVANCE", "3")),
        window_tol=int(_env("PONT_WINDOW_TOL", "1")),
        # How many times to wait again for an uplink burst woken up too early
        # (clock slaved to the DSP, see trx.py Transmitter.run).
        window_essais=int(_env("PONT_WINDOW_ESSAIS", "12")),
        # Maximum lateness (frames) of an uplink burst still sent to the BTS,
        # see trx.py Transmitter.run. 0 = drop any late burst (package
        # default; pont_dsp.py, the DSP entry point, sets 26).
        ul_retard_max=int(_env("PONT_UL_RETARD_MAX", "0")),
        rssi=int(_env("PONT_RSSI", "60")),
        # 4730 is the target: the fixed port of the gr-gsm L1 of QEMU
        # (calypso_l1_grgsm.c). PONT_GSMTAP_PORT allows inserting
        # operateur/tools/injecteur_bruit.py (grgsm target, 14730 -> 4730); pont.py
        # sets it by itself when BRUIT_MODE is ber or relais.
        gsmtap_port=int(_env("PONT_GSMTAP_PORT", "4730")),
        sch_port=4731,
        tap=not a.no_tap,
        tap_port=int(_env("PONT_TAP_PORT", "4729")),
        bsc_cfg=a.bsc_cfg,
        clock_period=int(_env("PONT_CLCK_PERIOD_FN", "51")),
        kc_retention=_flag("PONT_KC_RETENTION", "1"),
        record=not a.no_record,
        record_ul=_flag("PONT_AIRREC_UL", "1"),
        # [2026-12-04] in the home directory, not /root: right for any user. NOT in RUN_DIR: a
        # tmpfs (RAM, 1.5 GB here) while these files grow to PONT_AIRREC_MAX_MB (4 GB) and
        # the recorder stops below PONT_AIRREC_MINFREE_MB (8 GB) free.
        record_dl_path=_env("PONT_AIRREC_DL_PATH", os.path.expanduser("~/record.cfile")),
        record_ul_path=_env("PONT_AIRREC_UL_PATH", os.path.expanduser("~/record_ul.cfile")),
        record_dl_fifo=_env("PONT_AIRREC_DL_FIFO", "/tmp/iq_fft.fifo"),
        record_ul_fifo=_env("PONT_AIRREC_UL_FIFO", "/tmp/iq_fft_ms.fifo"),
        record_max_mb=int(_env("PONT_AIRREC_MAX_MB", "4096")),
        record_min_free_mb=int(_env("PONT_AIRREC_MINFREE_MB", "8192")),
        record_osr=int(_env("PONT_AIRREC_OSR", "4")),
    )
