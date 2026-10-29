#!/usr/bin/env python3
"""A local, controlled sandbox target for LIKES 999 (M69).

This is the *controlled network environment* the project uses to exercise a
real dispatch end to end without touching any third-party service. It is a tiny
stdlib HTTP server that:

* ``GET  /counter?uid=&region=``  -> ``{"uid":..., "region":..., "likes":N}``
* ``POST /like``                  -> ``{"success":true,"request_id":...,"likes_enviados":N}``
* ``POST /fail``                  -> HTTP 500 (to exercise the uncertain path)

It keeps a per-UID counter in memory, so a before/after read is meaningful. It
is deliberately dumb: no authentication, no persistence, no real game logic.
Its only purpose is to be a *target we control* on loopback.

Usage
-----
    python backend/scripts/sandbox_target.py --port 8099

Then, in another shell, point the backend at it (see
``docs/MISSION69_REAL_DISPATCH.md`` for the full walkthrough):

    LIKES999_SANDBOX_DISPATCH_ENABLED=true
    LIKES999_SANDBOX_ALLOWED_HOSTS=127.0.0.1
    LIKES999_SANDBOX_ALLOW_PRIVATE_HOSTS=true
    LIKES999_DRY_RUN=false

This server is a *test double*, never a provider. It must never be exposed
beyond loopback.
"""

from __future__ import annotations

import argparse
import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

#: uid -> current like counter. Starts at a fixed base so a delta is visible.
_COUNTERS: dict[str, int] = {}
_LOCK = threading.Lock()

#: Likes added per accepted request when the body does not ask for an amount.
_DEFAULT_AMOUNT = 1


def _counter_for(uid: str) -> int:
    with _LOCK:
        return _COUNTERS.setdefault(uid, 1000)


def _add_likes(uid: str, amount: int) -> int:
    with _LOCK:
        _COUNTERS[uid] = _COUNTERS.get(uid, 1000) + max(0, int(amount))
        return _COUNTERS[uid]


class Handler(BaseHTTPRequestHandler):
    server_version = "LIKES999-sandbox/0.1"

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # quieter default logging
        print(f"[sandbox] {self.address_string()} {fmt % args}", flush=True)

    # ------------------------------------------------------------------ #
    # Routes
    # ------------------------------------------------------------------ #
    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        parsed = urlparse(self.path)
        if parsed.path != "/counter":
            self._send_json(404, {"success": False, "error": "NOT_FOUND"})
            return
        query = parse_qs(parsed.query)
        uid = (query.get("uid") or [""])[0]
        region = (query.get("region") or [""])[0]
        if not uid:
            self._send_json(400, {"success": False, "error": "uid requerido"})
            return
        self._send_json(200, {"uid": uid, "region": region, "likes": _counter_for(uid)})

    def do_POST(self) -> None:  # noqa: N802 - stdlib naming
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = {}

        if parsed.path == "/fail":
            # A 5xx after the request left: the client must treat it as uncertain.
            self._send_json(500, {"success": False, "error": "SANDBOX_INTERNAL"})
            return

        if parsed.path != "/like":
            self._send_json(404, {"success": False, "error": "NOT_FOUND"})
            return

        uid = str(body.get("uid") or "").strip()
        if not uid:
            self._send_json(400, {"success": False, "error": "uid requerido"})
            return
        region = str(body.get("region") or "")
        amount = body.get("amount")
        amount = _DEFAULT_AMOUNT if not isinstance(amount, int) else amount
        new_total = _add_likes(uid, amount)
        self._send_json(
            200,
            {
                "success": True,
                "request_id": uuid.uuid4().hex[:12],
                "uid": uid,
                "region": region,
                "likes_enviados": amount,
                "likes_total": new_total,
            },
        )


def serve(host: str = "127.0.0.1", port: int = 8099) -> ThreadingHTTPServer:
    """Start the sandbox and return the running server (caller stops it)."""
    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sandbox target for LIKES 999 (M69).")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8099)
    args = parser.parse_args()

    server = serve(args.host, args.port)
    print(f"[sandbox] escuchando en http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("[sandbox] detenido", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
