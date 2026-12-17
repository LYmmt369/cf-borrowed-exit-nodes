#!/usr/bin/env python3
"""Verify a borrowed-exit node by manual WS+VLESS tunnel through the local egress proxy.
Usage: tunnel_verify.py <private-env-file> [trace_repeats]
Env file must contain UUID and PAGES_HOST. Prints 204 results and Cloudflare trace exits.
"""
import os, socket, ssl, base64, uuid, struct, pathlib, sys
from urllib.parse import urlparse

env = {}
for line in pathlib.Path(sys.argv[1]).read_text().splitlines():
    if "=" in line:
        k, v = line.split("=", 1)
        env[k] = v.strip()
host = env["PAGES_HOST"]
proxy = urlparse(os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY"))


def ws_connect():
    s = socket.create_connection((proxy.hostname, proxy.port), 15)
    s.settimeout(20)
    auth = base64.b64encode(f"{proxy.username}:{proxy.password}".encode()).decode() if proxy.username else ""
    req = f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n"
    if auth:
        req += f"Proxy-Authorization: Basic {auth}\r\n"
    s.sendall((req + "\r\n").encode())
    resp = b""
    while b"\r\n\r\n" not in resp:
        resp += s.recv(4096)
    ctx = ssl.create_default_context(cafile="/run/hatch/egress-tls/ca-bundle.pem")
    ss = ctx.wrap_socket(s, server_hostname=host)
    key = base64.b64encode(os.urandom(16)).decode()
    ss.sendall(f"GET / HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
    resp = b""
    while b"\r\n\r\n" not in resp:
        resp += ss.recv(4096)
    assert b"101" in resp.splitlines()[0], resp.splitlines()[0]
    return ss


def ws_send(ss, data):
    mask = os.urandom(4)
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
    n = len(data)
    if n < 126:
        hdr = bytes([0x82, 0x80 | n])
    elif n < 65536:
        hdr = bytes([0x82, 0x80 | 126]) + struct.pack(">H", n)
    else:
        hdr = bytes([0x82, 0x80 | 127]) + struct.pack(">Q", n)
    ss.sendall(hdr + mask + masked)


def recv_exact(ss, n, buf):
    while len(buf) < n:
        chunk = ss.recv(65536)
        if not chunk:
            raise ConnectionError("closed")
        buf += chunk
    return buf[:n], buf[n:]


def ws_recv(ss, buf):
    hdr, buf = recv_exact(ss, 2, buf)
    ln = hdr[1] & 0x7F
    if ln == 126:
        ext, buf = recv_exact(ss, 2, buf)
        ln = struct.unpack(">H", ext)[0]
    elif ln == 127:
        ext, buf = recv_exact(ss, 8, buf)
        ln = struct.unpack(">Q", ext)[0]
    payload, buf = recv_exact(ss, ln, buf)
    return hdr[0] & 0x0F, payload, buf


def tunnel_get(target_host, path):
    ss = ws_connect()
    buf = b""
    tb = target_host.encode()
    header = bytes([0]) + uuid.UUID(env["UUID"]).bytes + bytes([0, 1]) + struct.pack(">H", 443) + bytes([2, len(tb)]) + tb
    ws_send(ss, header)
    op, payload, buf = ws_recv(ss, buf)
    assert payload[:2] == b"\x00\x00", payload.hex()
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    tls = ssl.create_default_context().wrap_bio(incoming, outgoing, server_hostname=target_host)
    if payload[2:]:
        incoming.write(payload[2:])

    def pump():
        data = outgoing.read()
        if data:
            ws_send(ss, data)

    while True:
        try:
            tls.do_handshake()
            break
        except ssl.SSLWantReadError:
            pump()
            op, payload, buf = ws_recv(ss, buf)
            incoming.write(payload)
    pump()
    tls.write(f"GET {path} HTTP/1.1\r\nHost: {target_host}\r\nUser-Agent: verify\r\nConnection: close\r\n\r\n".encode())
    pump()
    out = b""
    while True:
        try:
            chunk = tls.read(65536)
            if not chunk:
                break
            out += chunk
        except ssl.SSLWantReadError:
            try:
                op, payload, buf = ws_recv(ss, buf)
            except Exception:
                break
            if op == 8:
                break
            incoming.write(payload)
        except ssl.SSLError:
            break
    ss.close()
    return out


if __name__ == "__main__":
    repeats = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    for i in range(1, 4):
        try:
            r = tunnel_get("www.gstatic.com", "/generate_204")
            print(f"generate_204 attempt {i}:", r.splitlines()[0].decode(errors="replace") if r else "empty")
        except Exception as e:
            print(f"generate_204 attempt {i}: ERROR {type(e).__name__} {e}")
    for i in range(1, repeats + 1):
        try:
            r = tunnel_get("www.cloudflare.com", "/cdn-cgi/trace")
            body = r.split(b"\r\n\r\n", 1)[-1].decode(errors="replace")
            fields = dict(l.split("=", 1) for l in body.strip().splitlines() if "=" in l)
            print(f"trace {i}: ip={fields.get('ip')} loc={fields.get('loc')} colo={fields.get('colo')} warp={fields.get('warp')}")
        except Exception as e:
            print(f"trace {i}: ERROR {type(e).__name__} {e}")
