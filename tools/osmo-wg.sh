#!/bin/bash
# =============================================================================
# osmo-wg.sh - THE WAN WIREGUARD TUNNEL (wiki/WAN.md §3) IN ONE COMMAND.
#
# The addressing plan is fixed (10.99.0.0/24):
#   10.99.0.1   the hub (co-located inter-STP), the only one that LISTENS (udp 51820)
#   10.99.0.N   the other nodes, which call the hub
# One command per node, and one line to copy on the hub per node added.
# The keys are generated HERE, on the machine: never in the ISO (every live
# system would share the same keys).
#
#   wg 1          (= wg 10.99.0.1)       this node becomes the hub
#   wg N HUB_IP[:PORT] HUB_PUB           this node becomes 10.99.0.N (N = 2..254)
#                                        and joins the hub; prints the
#                                        "wg peer ..." line to type on the hub
#   wg peer PUBLIC_KEY N                 (on the hub) accept this node
#   wg inviter [N] [HUB_IP[:PORT]] [FILE]  (on the hub - this node BECOMES the
#                                        hub 10.99.0.1 if it is nothing yet)
#                                        accept node N (the first free one
#                                        without N) and write ITS whole
#                                        configuration in ONE file
#   wg importer FILE                     (on the other node) take that file:
#                                        the tunnel is up, nothing to type
#   wg regler ADDRESS [PORT]             set by hand the address of this node
#                                        (10.99.0.1 by default) and the UDP
#                                        port it listens on; a private key
#                                        given on stdin replaces the one of
#                                        the machine. The peers are kept.
#   wg up | wg down                      bring the installed tunnel up / down
#   wg status | wg pub                   N or 10.99.0.N, either form anywhere
# "wg" is the function of /etc/profile.d/97-osmo-wg.sh: it routes these forms
# here, everything else (wg show, wg genkey...) goes to the real wg.
# =============================================================================
set -u

IF="${OSMO_WG_IF:-wg0}"
PORT="${OSMO_WG_PORT:-51820}"
NET=10.99.0
HUB="$NET.1"
DIR=/etc/wireguard
CONF="$DIR/$IF.conf"

RED='\033[0;31m'; GREEN='\033[0;32m'; CYAN='\033[0;36m'; NC='\033[0m'
_ok()  { echo -e "  ${GREEN}✓${NC} $*"; }
_say() { echo -e "  ${CYAN}→${NC} $*"; }
_err() { echo -e "  ${RED}✗${NC} $*" >&2; }

usage() { sed -n '13,32p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-1}"; }

case "${1:-}" in ""|-h|--help) usage 0 ;; esac
if [ "$(id -u)" -ne 0 ]; then
    exec sudo "$0" "$@"
fi
command -v wg >/dev/null 2>&1 && command -v wg-quick >/dev/null 2>&1 \
    || { _err "wireguard-tools absent : apt install wireguard-tools"; exit 1; }

# _ip_ok 10.99.0.N: N in 1..254
_ip_ok() {
    [[ "$1" =~ ^10\.99\.0\.([0-9]{1,3})$ ]] && [ "${BASH_REMATCH[1]}" -ge 1 ] && [ "${BASH_REMATCH[1]}" -le 254 ]
}

_cles() {
    install -d -m700 "$DIR"
    if [ ! -s "$DIR/$IF.priv" ]; then
        (umask 077; wg genkey > "$DIR/$IF.priv")
        _ok "cle privee generee ($DIR/$IF.priv)"
    fi
    wg pubkey < "$DIR/$IF.priv" > "$DIR/$IF.pub"
}

# SCTP (M3UA, SGs) goes through the tunnel: opened to the subnet, no more.
_parefeu() {
    iptables -C INPUT -i "$IF" -s "$NET.0/24" -j ACCEPT 2>/dev/null \
        || iptables -I INPUT -i "$IF" -s "$NET.0/24" -j ACCEPT
    if [ "${1:-}" = hub ]; then
        iptables -C INPUT -p udp --dport "$PORT" -j ACCEPT 2>/dev/null \
            || iptables -I INPUT -p udp --dport "$PORT" -j ACCEPT
    fi
    if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q '^Status: active'; then
        ufw allow in on "$IF" from "$NET.0/24" >/dev/null
        [ "${1:-}" = hub ] && ufw allow "$PORT/udp" >/dev/null
    fi
}

_monter() {
    systemctl enable "wg-quick@$IF" >/dev/null 2>&1
    systemctl restart "wg-quick@$IF" || { _err "wg-quick@$IF ne demarre pas : journalctl -u wg-quick@$IF"; exit 1; }
    _ok "$IF monte, et a chaque demarrage (wg-quick@$IF)"
}

_ecrire() {  # _ecrire <contenu> : remplace wg0.conf, l ancien garde en .bak
    [ -f "$CONF" ] && cp -a "$CONF" "$CONF.bak" && _say "ancien $CONF garde en $CONF.bak"
    systemctl stop "wg-quick@$IF" 2>/dev/null
    (umask 077; printf '%s\n' "$1" > "$CONF")
}

hub() {
    _cles
    # SaveConfig: the peers added by "wg peer" survive a restart
    _ecrire "[Interface]
Address    = $HUB/24
ListenPort = $PORT
PrivateKey = $(cat "$DIR/$IF.priv")
SaveConfig = true"
    _parefeu hub
    _monter
    echo
    _say "HUB $HUB pret. Sur chaque autre noeud :"
    echo "      wg N <IP publique de cette machine>:$PORT $(cat "$DIR/$IF.pub")      (N = 2..254 : 10.99.0.N)"
}

noeud() {
    local ip="$1" ep="$2" pub="$3"
    [[ "$ep" == *:* ]] || ep="$ep:$PORT"
    [[ "$pub" =~ ^[A-Za-z0-9+/]{42,43}=$ ]] || { _err "cle publique du hub invalide : $pub"; exit 1; }
    _cles
    _ecrire "[Interface]
Address    = $ip/24
PrivateKey = $(cat "$DIR/$IF.priv")

[Peer]
# the hub ($HUB)
PublicKey  = $pub
Endpoint   = $ep
AllowedIPs = $NET.0/24
PersistentKeepalive = 25"
    _parefeu
    _monter
    echo
    _say "NOEUD $ip pret. Sur le hub ($HUB), tapez :"
    echo "      wg peer $(cat "$DIR/$IF.pub") ${ip##*.}"
    _say "puis ici : ping -c3 $HUB"
}

peer() {
    local pub="$1" ip="$2"
    [ -f "$CONF" ] && grep -q "^Address *= *$HUB/" "$CONF" \
        || { _err "ce noeud n est pas le hub ($HUB) : « wg 1 » d abord"; exit 1; }
    wg show "$IF" >/dev/null 2>&1 || _monter
    wg set "$IF" peer "$pub" allowed-ips "$ip/32" || exit 1
    wg-quick save "$IF" >/dev/null 2>&1
    _ok "pair $ip accepte (et enregistre dans $CONF)"
}

# THE INVITATION FILE (osmo-gtk, tab « Reseau »): the two-way exchange above
# (a key one way, a line the other way) in ONE file made on the hub and
# opened on the other node. It is a plain wg-quick configuration, so it also
# works anywhere without this script (wg-quick up ./file).
# IT HOLDS THE NODE'S PRIVATE KEY (generated here, for it): whoever has the
# file IS that node. Hand it over like a password - a USB key, scp - and one
# file per node, never twice the same.
_est_hub() { [ -f "$CONF" ] && grep -q "^Address *= *$HUB/" "$CONF"; }

_libre() {   # the first 10.99.0.N (N >= 2) no peer holds yet
    local n pris
    pris="$( { wg show "$IF" allowed-ips 2>/dev/null; grep -s '^AllowedIPs' "$CONF"; } | grep -o "$NET\.[0-9]*/32" | sed "s/^$NET\.//; s|/32||")"
    for n in $(seq 2 254); do
        echo "$pris" | grep -qx "$n" || { echo "$n"; return 0; }
    done
    return 1
}

_ip_locale() {   # the address this machine goes out with: the default endpoint
    ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -1
}

inviter() {
    local n="$1" ep="$2" out="$3" priv pub
    if ! _est_hub; then
        [ -f "$CONF" ] && { _err "ce noeud est deja un noeud ordinaire ($(sed -n 's/^Address *= *//p' "$CONF" | head -1)) : seul le hub ($HUB) invite"; exit 1; }
        _say "ce noeud devient le hub $HUB"
        hub >/dev/null || exit 1
    fi
    wg show "$IF" >/dev/null 2>&1 || _monter
    [ -n "$n" ] || n="$(_libre)" || { _err "plus d adresse libre dans $NET.0/24"; exit 1; }
    [ "$n" -ge 2 ] && [ "$n" -le 254 ] || { _err "numero de noeud invalide : $n (2..254)"; exit 1; }
    [ -n "$ep" ] || ep="$(_ip_locale)"
    [ -n "$ep" ] || { _err "adresse de ce hub inconnue : wg inviter $n ADRESSE[:PORT]"; exit 1; }
    [[ "$ep" == *:* ]] || ep="$ep:$PORT"
    [ -n "$out" ] || out="$PWD/osmo-wg-noeud-$n.conf"
    priv="$(wg genkey)"; pub="$(printf '%s' "$priv" | wg pubkey)"
    wg set "$IF" peer "$pub" allowed-ips "$NET.$n/32" || exit 1
    wg-quick save "$IF" >/dev/null 2>&1
    (umask 077; cat > "$out" <<INVIT
# osmo-wg invitation - noeud $NET.$n du hub $HUB ($ep)
# A ouvrir sur l AUTRE noeud : osmo-gtk, onglet Reseau, « Ouvrir une invitation »
# (ou : wg importer CE_FICHIER). Contient la cle privee de ce noeud : un
# fichier par noeud, a remettre comme un mot de passe.
[Interface]
Address    = $NET.$n/24
PrivateKey = $priv

[Peer]
# the hub ($HUB)
PublicKey  = $(cat "$DIR/$IF.pub")
Endpoint   = $ep
AllowedIPs = $NET.0/24
PersistentKeepalive = 25
INVIT
    )
    [ -n "${SUDO_UID:-}" ] && chown "$SUDO_UID:${SUDO_GID:-$SUDO_UID}" "$out" 2>/dev/null
    _ok "noeud $NET.$n accepte sur ce hub"
    _ok "invitation ecrite : $out"
    _say "le hub est annonce a l adresse $ep - derriere une box, donner l adresse publique : wg inviter $n ADRESSE"
}

importer() {
    local f="$1" adr priv
    [ -r "$f" ] || { _err "fichier illisible : $f"; exit 1; }
    adr="$(sed -n 's/^Address *= *\([0-9.]*\).*/\1/p' "$f" | head -1)"
    priv="$(sed -n 's/^PrivateKey *= *//p' "$f" | head -1)"
    _ip_ok "$adr" && [ "$adr" != "$HUB" ] || { _err "ce fichier n est pas une invitation ($NET.2 a $NET.254 attendu, lu : ${adr:-rien})"; exit 1; }
    [[ "$priv" =~ ^[A-Za-z0-9+/]{42,43}=$ ]] && grep -q '^\[Peer\]' "$f" && grep -q '^Endpoint' "$f" \
        || { _err "invitation incomplete (cle, pair ou adresse du hub absents) : $f"; exit 1; }
    _est_hub && { _err "ce noeud est le hub ($HUB) : il invite, il n importe pas (wg down d abord pour changer de role)"; exit 1; }
    install -d -m700 "$DIR"
    _ecrire "$(grep -v '^#' "$f")"
    (umask 077; printf '%s\n' "$priv" > "$DIR/$IF.priv")
    wg pubkey < "$DIR/$IF.priv" > "$DIR/$IF.pub"
    _parefeu
    _monter
    _ok "NOEUD $adr relie au hub $HUB"
    ping -c2 -W2 "$HUB" >/dev/null 2>&1 && _ok "le hub repond ($HUB)" \
        || _say "le hub ne repond pas encore ($HUB) : son adresse dans l invitation est-elle joignable d ici ?"
}

# BY HAND (osmo-gtk, the WireGuard box): the address, the listening port and,
# if one is given on stdin, the private key. WireGuard listens on a UDP PORT,
# on every address of the machine: there is no listening address to choose.
# The [Peer] blocks of the configuration in place are kept as they are.
regler() {
    local adr="$1" port="$2" cle="" pairs=""
    [[ "$adr" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || { _err "adresse invalide : $adr"; exit 1; }
    [[ "$port" =~ ^[0-9]{1,5}$ ]] && [ "$port" -ge 1 ] && [ "$port" -le 65535 ] || { _err "port invalide : $port"; exit 1; }
    # the key: OSMO_WG_CLE (osmo-gtk), else one line of stdin when it is not a
    # terminal - never an argument (ps would show it)
    cle="${OSMO_WG_CLE:-}"
    [ -n "$cle" ] || [ -t 0 ] || IFS= read -r -t 2 cle || true
    if [ -n "$cle" ]; then
        [[ "$cle" =~ ^[A-Za-z0-9+/]{42,43}=$ ]] || { _err "cle privee invalide (44 caracteres base64 attendus)"; exit 1; }
        install -d -m700 "$DIR"
        (umask 077; printf '%s\n' "$cle" > "$DIR/$IF.priv")
        _ok "cle privee remplacee"
    fi
    _cles
    wg show "$IF" >/dev/null 2>&1 && wg-quick save "$IF" >/dev/null 2>&1
    [ -f "$CONF" ] && pairs="$(awk '/^\[Peer\]/{p=1} p' "$CONF")"
    _ecrire "[Interface]
Address    = $adr/24
ListenPort = $port
PrivateKey = $(cat "$DIR/$IF.priv")
SaveConfig = true${pairs:+

$pairs}"
    PORT="$port"; _parefeu hub
    _monter
    _ok "ce noeud : $adr, ecoute udp $port, cle publique $(cat "$DIR/$IF.pub")"
}

# "wg 5" = "wg 10.99.0.5" (and "wg peer KEY 5")
_ip() { [[ "$1" =~ ^[0-9]{1,3}$ ]] && echo "$NET.$1" || echo "$1"; }
case "${1:-}" in
    peer) [ $# -ge 3 ] && set -- "$1" "$2" "$(_ip "$3")" "${@:4}" ;;
    inviter|importer|role|regler|lire) ;;
    [0-9]*) set -- "$(_ip "$1")" "${@:2}" ;;
esac

case "${1:-}" in
    ""|-h|--help) usage 0 ;;
    up)     [ -f "$CONF" ] || { _err "pas de $CONF : wg 1 (hub) ou wg N ... (noeud)"; exit 1; }
            _monter; wg show "$IF" | sed -n '1,4p' ;;
    status) wg show "$IF" 2>/dev/null || _say "$IF absent" ;;
    down)   systemctl disable --now "wg-quick@$IF" && _ok "$IF arrete (et plus au demarrage)" ;;
    pub)    [ -s "$DIR/$IF.pub" ] && cat "$DIR/$IF.pub" || { _err "pas de cle : wg 1 (hub) ou wg N ... (noeud)"; exit 1; } ;;
    inviter)
        shift; n=""; ep=""; out=""
        for a in "$@"; do
            if [ -z "$n" ] && [ -z "$ep" ] && [[ "$a" =~ ^[0-9]{1,3}$ ]]; then n="$a"
            elif [[ "$a" == */* || "$a" == *.conf ]]; then out="$a"
            else ep="$a"; fi
        done
        inviter "$n" "$ep" "$out" ;;
    importer)
        [ $# -eq 2 ] || usage
        importer "$2" ;;
    regler)
        [ $# -ge 2 ] && [ $# -le 3 ] || usage
        regler "$2" "${3:-$PORT}" ;;
    lire)   # for osmo-gtk: address, port, public key (never the private one)
        echo "adresse=$(sed -n 's/^Address *= *\([0-9.]*\).*/\1/p' "$CONF" 2>/dev/null | head -1)"
        echo "port=$(sed -n 's/^ListenPort *= *//p' "$CONF" 2>/dev/null | head -1)"
        echo "publique=$(cat "$DIR/$IF.pub" 2>/dev/null)" ;;
    role)   # one word for osmo-gtk: hub | noeud N | aucun, then up/down
        if _est_hub; then r=hub
        elif [ -f "$CONF" ]; then r="noeud $(sed -n 's/^Address *= *\([0-9.]*\).*/\1/p' "$CONF" | head -1)"
        else r=aucun; fi
        wg show "$IF" >/dev/null 2>&1 && echo "$r monte" || echo "$r arrete" ;;
    peer)
        [ $# -eq 3 ] && _ip_ok "$3" && [ "$3" != "$HUB" ] || usage
        peer "$2" "$3" ;;
    *)
        _ip_ok "$1" || usage
        if [ "$1" = "$HUB" ]; then
            [ $# -eq 1 ] || usage
            hub
        else
            [ $# -eq 3 ] || { _err "un noeud doit connaitre le hub : wg ${1##*.} HUB_IP[:PORT] CLE_PUBLIQUE_DU_HUB"; exit 1; }
            noeud "$1" "$2" "$3"
        fi ;;
esac
