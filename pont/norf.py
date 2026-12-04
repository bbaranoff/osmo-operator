#!/usr/bin/env python3
"""norf - the bench without RF: the air and the bridge, one launcher.

Installed as /usr/local/bin/norf (install_modules/80-bureau.sh). The emulated
Calypsos (qosmocon: QEMU, dspcon: the DSP) have no radio: what stands for it is
in pont/ - the bridge to the BTS (pont_dsp.py, pont.py), the air between two
Calypsos (air.py), the voice port (vsp_audio). norf starts one of them with
the arguments of the bench, then BECOMES it (exec): its pid is the one of the
program, a kill stops it, its output is the program's.

  norf pont   [--grgsm] [--dsp-port P] [--no-record] [-- args]   the bridge to osmo-bts-trx
  norf air    [-I N] [-- args]                                   the air of instance N
  norf air    --graine PORT [--instances "2 3"]                  the multiplexer of the seed (the bridge's)
  norf vsp                                                       the voice port (PCM <-> PulseAudio)
  norf -n ...                                                    print the command, run nothing

The air of instance N (as c54x_exe/run.sh did it until 2026-12-04):
  A = the other side: instance 2's ring (/dev/shm/calypso2, udp 6712) for N = 1,
      the host's (HOTE_SHM, udp 6702) otherwise;
  B = this instance: /dev/shm/calypso_tx_rom -> udp CALYPSO_BSP_PORT (6702);
  C = phone 2 of the TRX (TS1, instance OSMO_TRX_TS1_INSTANCE) when it runs.

Environment: PONT_PY, AIR_PY (other programs), HOTE_SHM (/run/calypso-shm-hote),
CALYPSO_BSP_PORT, OSMO_TRX_TS1_INSTANCE (3), UL_RAW (PONT_UL_RAW, 1),
ASSEMBLY_LOGS (PONT_HORLOGE_MAX 16). The rest passes through to the program.
"""
import argparse
import os
import shlex
import sys

PONT = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.dirname(PONT)


def vivant(pidfile):
    try:
        os.kill(int(open(pidfile).read().split()[0]), 0)
        return True
    except (OSError, ValueError, IndexError):
        return False


def bsp_port(n):
    """udp port of the BSP of instance n (c54x_exe/run.sh)"""
    return 6702 + 10 * (n - 1) + (30 if n >= 3 else 0)


def cmd_pont(a):
    prog = os.environ.get("PONT_PY") or os.path.join(PONT, "pont.py" if a.grgsm else "pont_dsp.py")
    args = []
    if not a.grgsm:
        args += ["--dsp-port", str(a.dsp_port)]
    if a.no_record:
        args.append("--no-record")
    env = {"PONT_UL_RAW": os.environ.get("UL_RAW", "1")}
    if os.environ.get("ASSEMBLY_LOGS") == "1":
        env["PONT_HORLOGE_MAX"] = os.environ.get("PONT_HORLOGE_MAX", "16")
    return [sys.executable, prog] + args + a.reste, env


def cmd_air(a):
    prog = os.environ.get("AIR_PY") or os.path.join(PONT, "air.py")
    if a.graine:
        # classic BTS: the multiplexer of the seed (pont/graine.py lancer_air), every other instance
        args = ["--graine", str(a.graine)] + (["--instances", a.instances] if a.instances else [])
        return [sys.executable, "-u", prog] + args + a.reste, {}
    hote = os.environ.get("HOTE_SHM", "/run/calypso-shm-hote")
    n = a.instance
    autre_shm, autre_port = (("/dev/shm/calypso2", 6712) if n == 1 else (hote, 6702))
    args = ["--a-ring", autre_shm + "/calypso_tx_rom", "--a-port", str(autre_port),
            "--b-ring", "/dev/shm/calypso_tx_rom", "--b-port", os.environ.get("CALYPSO_BSP_PORT", "6702")]
    t = int(os.environ.get("OSMO_TRX_TS1_INSTANCE", "3"))
    if os.path.exists("/tmp/osmocom_l2_%d" % t) and vivant("/tmp/c54x-pont%d/dsp.pid" % t):
        args += ["--c-ring", "%s/calypso%d/calypso_tx_rom" % (hote, t), "--c-port", str(bsp_port(t))]
    args += ["--tch-cfg", "/dev/shm/calypso_tch_cfg"]
    return [sys.executable, "-u", prog] + args + a.reste, {}


def cmd_vsp(a):
    return [sys.executable, "-m", "pont.vsp_audio"] + a.reste, {}


def main():
    p = argparse.ArgumentParser(prog="norf", description=__doc__.split("\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="\n".join(__doc__.split("\n")[2:]))
    p.add_argument("-n", "--dry-run", action="store_true", help="print the command, run nothing")
    sub = p.add_subparsers(dest="quoi", required=True)
    s = sub.add_parser("pont", help="the bridge to osmo-bts-trx (TRXD 5700-5702)")
    s.add_argument("--grgsm", action="store_true", help="pont.py towards the gr-gsm L1 (default: pont_dsp.py, the DSP)")
    s.add_argument("--dsp-port", type=int, default=6702, help="BSP of the DSP (default 6702)")
    s.add_argument("--no-record", action="store_true", help="no air recording (PONT_AIRREC=0)")
    s.set_defaults(f=cmd_pont)
    s = sub.add_parser("air", help="the air between this Calypso and the other one")
    s.add_argument("-I", "--instance", type=int, default=int(os.environ.get("INSTANCE", "1")),
                   help="Calypso instance (default $INSTANCE, 1)")
    s.add_argument("--graine", type=int, help="multiplexer of the seed on this udp port (classic BTS)")
    s.add_argument("--instances", help='with --graine: the instances served (default PONT_INSTANCES, "2 3 4 5 6")')
    s.set_defaults(f=cmd_air)
    s = sub.add_parser("vsp", help="the voice port: calypso_pcm_ul/_dl <-> PulseAudio")
    s.set_defaults(f=cmd_vsp)
    av = sys.argv[1:]
    reste = []
    if "--" in av:
        i = av.index("--")
        av, reste = av[:i], av[i + 1:]
    a = p.parse_args(av)
    a.reste = reste
    cmd, env = a.f(a)
    if a.dry_run:
        print(" ".join("%s=%s" % (k, shlex.quote(v)) for k, v in env.items()),
              "cd", shlex.quote(REPO), "&&", " ".join(shlex.quote(c) for c in cmd))
        return 0
    os.environ.update(env)
    os.chdir(REPO)       # pont is a package: python3 -m pont.x, and the relative imports of pont.py
    sys.stdout.flush()
    os.execv(cmd[0], cmd)


if __name__ == "__main__":
    sys.exit(main())
