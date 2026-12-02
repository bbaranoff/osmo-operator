#!/usr/bin/python3
# osmo-banc-bouton.py - THE ON/OFF SWITCH OF THE 2G BENCH, and nothing else.
#
#     osmo-banc-bouton.py [--port 8095] [--bind 127.0.0.1] [--unit osmo-banc.service]
#
# For the phone (the postmarketOS VM, user mode included): whoever uses it
# may switch the 2G bench on and off - and has no other power over the host.
# This is the whole interface:
#   GET  /        a page: the state, one button
#   GET  /etat    « on », « off » or « en cours » (text)
#   POST /on      systemctl start  <unit>   (not waited for: it takes a minute)
#   POST /off     systemctl stop   <unit>
# No argument is read from the request, no path, no shell: the two commands
# are fixed lists. It listens on 127.0.0.1; QEMU hands it to the guest as
# http://10.0.2.100/ (guestfwd, patches/pmbootstrap-osmo-bench-qemu.patch).
# services/osmo-banc-bouton.service runs it; osmo-pmos-setup puts the two
# icons « Banc 2G » in the phone.
import argparse
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UNIT = "osmo-banc.service"

PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="5"><title>Banc 2G</title>
<style>
body{font-family:sans-serif;background:#101418;color:#fff;text-align:center;margin:0;padding:8vh 4vw}
h1{font-size:2.2em;margin:0 0 .4em}p{font-size:1.3em;color:#c8d0d8}
button{font-size:1.8em;padding:.7em 1.6em;border:0;border-radius:.5em;color:#fff;margin-top:1em;width:80%%;max-width:420px}
.on{background:#1f8f4a}.off{background:#b3261e}.wait{background:#555}
</style></head><body><h1>Banc 2G</h1><p>%(texte)s</p>
<form method="post" action="%(action)s"><button class="%(classe)s" %(inactif)s>%(bouton)s</button></form>
</body></html>"""


def etat():
    try:
        r = subprocess.run(["systemctl", "is-active", UNIT], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "off"
    if r == "active":
        return "on"
    if r in ("activating", "deactivating", "reloading"):
        return "en cours"
    return "off"


class Bouton(BaseHTTPRequestHandler):
    server_version = "osmo-banc-bouton"

    def repondre(self, code, corps, genre="text/plain; charset=utf-8", suite=None):
        d = corps.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", genre)
        self.send_header("Content-Length", str(len(d)))
        self.send_header("Cache-Control", "no-store")
        if suite:
            self.send_header("Location", suite)
        self.end_headers()
        self.wfile.write(d)

    def do_GET(self):
        if self.path == "/etat":
            return self.repondre(200, etat() + "\n")
        if self.path != "/":
            return self.repondre(404, "rien ici\n")
        e = etat()
        v = {"on": dict(texte="Le réseau 2G est allumé.", action="/off", classe="off", bouton="Éteindre", inactif=""),
             "off": dict(texte="Le réseau 2G est éteint.", action="/on", classe="on", bouton="Allumer", inactif=""),
             "en cours": dict(texte="Un instant : le réseau 2G démarre ou s’arrête…", action="/", classe="wait",
                              bouton="Patientez", inactif="disabled")}[e]
        self.repondre(200, PAGE % v, "text/html; charset=utf-8")

    def do_POST(self):
        if self.path not in ("/on", "/off"):
            return self.repondre(404, "rien ici\n")
        verbe = "start" if self.path == "/on" else "stop"
        try:
            subprocess.run(["systemctl", "--no-block", verbe, UNIT], timeout=10,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            return self.repondre(500, "echec\n")
        self.log_message("banc 2G : %s demande", verbe)
        # a browser goes back to the page; wget just reads « ok »
        self.repondre(303, "ok\n", suite="/")

    def log_message(self, fmt, *a):
        print("osmo-banc-bouton : " + fmt % a, flush=True)


def main():
    global UNIT
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8095)
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--unit", default=UNIT)
    a = ap.parse_args()
    UNIT = a.unit
    ThreadingHTTPServer((a.bind, a.port), Bouton).serve_forever()


if __name__ == "__main__":
    main()
