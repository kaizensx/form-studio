"""The bench's egress proxy: HTTP CONNECT to an allow-list of host:port pairs, nothing else.

    python -m form.bench.egress --port 3128 --allow api.anthropic.com:443[,host:port ...]

It runs in its own container on two networks: the default bridge (a route out) and the trial's internal network
(no route out). The agent's container reaches the model provider only through it (HTTPS_PROXY); every other host,
plain HTTP and any other method get 403. Each decision is printed (host, port, allowed), never a byte of the traffic,
which stays TLS end to end.
"""
from __future__ import annotations

import argparse
import select
import socket
import sys
import threading


def allowed(target: str, allow: set[str]) -> bool:
    host, _, port = target.rpartition(":")
    return bool(host) and port.isdigit() and f"{host.lower()}:{port}" in allow


def _pipe(a: socket.socket, b: socket.socket) -> None:
    socks = [a, b]
    try:
        while True:
            r, _, x = select.select(socks, [], socks, 300)
            if x or not r:
                return
            for s in r:
                data = s.recv(65536)
                if not data:
                    return
                (b if s is a else a).sendall(data)
    except OSError:
        return
    finally:
        for s in socks:
            try:
                s.close()
            except OSError:
                pass


def handle(client: socket.socket, allow: set[str]) -> None:
    try:
        client.settimeout(30)
        head = b""
        while b"\r\n\r\n" not in head and len(head) < 16384:
            chunk = client.recv(4096)
            if not chunk:
                return
            head += chunk
        line = head.split(b"\r\n", 1)[0].decode("latin-1")
        parts = line.split()
        if len(parts) < 2 or parts[0].upper() != "CONNECT" or not allowed(parts[1], allow):
            print(f"deny {line[:200]}", flush=True)
            client.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            client.close()
            return
        host, _, port = parts[1].rpartition(":")
        upstream = socket.create_connection((host, int(port)), timeout=30)
        print(f"allow {host}:{port}", flush=True)
        client.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        client.settimeout(None)
        upstream.settimeout(None)
        _pipe(client, upstream)
    except OSError as e:
        print(f"error {e}", flush=True)
        try:
            client.close()
        except OSError:
            pass


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=3128)
    ap.add_argument("--allow", required=True, help="host:port[,host:port ...]")
    a = ap.parse_args(argv)
    allow = {x.strip().lower() for x in a.allow.split(",") if x.strip()}
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", a.port))
    srv.listen(64)
    print(f"egress proxy on :{a.port}, allowed: {sorted(allow)}", flush=True)
    while True:
        c, _ = srv.accept()
        threading.Thread(target=handle, args=(c, allow), daemon=True).start()


if __name__ == "__main__":
    sys.exit(main())
