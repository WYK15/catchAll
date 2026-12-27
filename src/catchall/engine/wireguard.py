import base64
import io
import json
import re
import socket

import segno
from mitmproxy_rs import wireguard

from catchall.config import DEMO, VPN_PORT


def lan_ip():
    # UDP connect selects an interface without sending a datagram.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(("192.0.2.2", 9))
        return sock.getsockname()[0]


def host_routes(names):
    hosts = {DEMO}
    routes = {DEMO}
    for raw in names:
        name = raw.rstrip(".").lower().encode("idna").decode()
        if not re.fullmatch(r"[a-z0-9.-]+", name):
            raise ValueError(f"请输入 IPv4 地址或域名：{raw}")
        routes.update(item[4][0] for item in socket.getaddrinfo(
            name, None, socket.AF_INET, socket.SOCK_STREAM))
        hosts.add(name)
    return sorted(hosts), sorted(routes)


def pairing_qr(state, hosts, endpoint, routes):
    keys = json.loads((state / "wireguard.conf").read_text(encoding="utf-8"))
    dns = "" if hosts else "DNS = 10.0.0.53\n"
    config = (
        f"[Interface]\nPrivateKey = {keys['client_key']}\nAddress = 10.0.0.1/32\n{dns}\n"
        f"[Peer]\nPublicKey = {wireguard.pubkey(keys['server_key'])}\n"
        f"Endpoint = {endpoint}:{VPN_PORT}\n"
        f"AllowedIPs = {', '.join(routes)}\n"
        "PersistentKeepalive = 25\n"
    )
    qr = io.BytesIO()
    segno.make(config, micro=False).save(qr, kind="png", scale=5)
    return base64.b64encode(qr.getvalue()).decode()
