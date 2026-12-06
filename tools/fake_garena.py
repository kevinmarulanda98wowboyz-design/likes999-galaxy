#!/usr/bin/env python3
"""T-16 — Garena **falso** local para el banco de pruebas.

Sustituye la captura real que aun no existe. Escucha solo en bucle local y
habla el contrato de ``config/garena.local.yaml``:

* ``POST /refresh``  -> ``{"access_token": "at-..."}``
* ``POST /like``     -> ``{"ok": true, "transaction_id": "tx-..."}`` y suma 1
  al contador del UID destino
* ``POST /register`` -> ``{"ok": true, "uid": ...}``
* ``GET  /profile``  -> ``{"uid": ..., "region": ..., "likes": N}``

Perillas de laboratorio (nunca en produccion):

* ``--latencia S``      retrasa cada respuesta S segundos
* ``--fallo-5xx``       responde 500 a los likes (transporte incierto)
* ``--fallo-401``       responde 401 a los likes (credencial quemada)
* ``--contador-congelado`` el perfil no refleja los likes aceptados

No es un cliente del juego ni imita su protocolo: es un servidor HTTP propio
que existe unicamente para probar nuestro pipeline.
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

COUNTERS: dict[str, int] = {}
COUNTERS_LOCK = threading.Lock()
OPTIONS = {"latencia": 0.0, "fallo_5xx": False, "fallo_401": False, "congelado": False}


def _likes_of(uid: str) -> int:
    with COUNTERS_LOCK:
        return COUNTERS.get(uid, 1000)


def _add_like(uid: str) -> None:
    with COUNTERS_LOCK:
        COUNTERS[uid] = COUNTERS.get(uid, 1000) + 1


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # noqa: A003 - silencio deliberado
        return

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return {}

    def _sleep(self) -> None:
        if OPTIONS["latencia"] > 0:
            time.sleep(float(OPTIONS["latencia"]))

    def do_POST(self):  # noqa: N802 - nombre impuesto por BaseHTTPRequestHandler
        path = urlparse(self.path).path
        payload = self._body()
        self._sleep()
        if path == "/refresh":
            self._json(200, {"access_token": f"at-{int(time.time())}"})
            return
        if path == "/register":
            self._json(200, {"ok": True, "uid": payload.get("uid", "")})
            return
        if path == "/like":
            if OPTIONS["fallo_401"]:
                self._json(401, {"error": "unauthorized"})
                return
            if OPTIONS["fallo_5xx"]:
                self._json(500, {"error": "boom"})
                return
            uid = str(payload.get("uid") or "")
            if not uid.isdigit():
                self._json(400, {"error": "uid"})
                return
            if not OPTIONS["congelado"]:
                _add_like(uid)
            self._json(200, {"ok": True, "transaction_id": f"tx-{uid}-{time.time_ns()}"})
            return
        self._json(404, {"error": "not_found"})

    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        self._sleep()
        if parsed.path == "/profile":
            query = parse_qs(parsed.query)
            uid = str((query.get("uid") or [""])[0])
            region = str((query.get("region") or [""])[0])
            self._json(200, {"uid": uid, "region": region, "likes": _likes_of(uid)})
            return
        if parsed.path == "/health":
            self._json(200, {"ok": True, "counters": dict(COUNTERS)})
            return
        self._json(404, {"error": "not_found"})


def serve(port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", int(port)), Handler)
    return server


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Garena falso local (T-16)")
    parser.add_argument("--puerto", type=int, default=8801)
    parser.add_argument(
        "--puerto-profile",
        type=int,
        default=0,
        help="segundo puerto para /profile (ruta de lectura independiente)",
    )
    parser.add_argument("--latencia", type=float, default=0.0)
    parser.add_argument("--fallo-5xx", action="store_true")
    parser.add_argument("--fallo-401", action="store_true")
    parser.add_argument("--contador-congelado", action="store_true")
    args = parser.parse_args(argv)
    OPTIONS.update(
        latencia=args.latencia,
        fallo_5xx=args.fallo_5xx,
        fallo_401=args.fallo_401,
        congelado=args.contador_congelado,
    )
    server = serve(args.puerto)
    print(f"garena-falso escuchando en http://127.0.0.1:{args.puerto}", flush=True)
    second = None
    if args.puerto_profile:
        second = serve(args.puerto_profile)
        threading.Thread(target=second.serve_forever, daemon=True).start()
        print(
            f"garena-falso perfil en http://127.0.0.1:{args.puerto_profile}",
            flush=True,
        )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if second is not None:
            second.shutdown()
            second.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
