#!/usr/bin/env python3
"""Matriz de pruebas del resolutor de perfiles ``POST /api/resolve``.

Objetivo: dejar evidencia reproducible de que la resolucion por UID se comporta
como se documenta, en modo *solo lectura* y sin enviar ningun like.

Que hace
--------
1. Levanta un **servicio de perfil simulado** local (stdlib ``http.server``) que
   imita, sin red externa, las respuestas de un proveedor de consulta: perfil
   con un solo codigo de region, perfil ambiguo, 404, 500, JSON invalido y una
   respuesta lenta (para provocar timeout).
2. Levanta el backend real (uvicorn) dos veces:
   * con el resolutor por defecto ``offline-catalog`` (sin red);
   * con el resolutor ``remote-http`` apuntando al servicio simulado.
3. Ejecuta la matriz de casos y guarda:
   * ``docs/evidence/resolve-matrix.json``  (evidencia cruda, secretos no incluidos)
   * ``docs/evidence/resolve-matrix.md``    (tabla legible)

Que NO hace
-----------
* No consulta ningun servicio real de perfiles ni de likes.
* No envia likes: todos los casos son de resolucion, y el backend corre con
  ``LIKES999_DRY_RUN=true``.
* No usa UIDs de jugadores reales: los UID son de prueba y el servicio que
  responde es local y fabricado por este mismo script (y asi se etiqueta).

Uso:  backend/scripts/resolve-matrix.py
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
EVIDENCE = ROOT / "docs" / "evidence"

BOOTSTRAP_KEY = "k999_matrix_bootstrap-key-for-matrix-test-only"

#: Respuestas del servicio de perfil simulado, por UID.
MOCK_PROFILES: dict[str, tuple[int, object]] = {
    # Un solo codigo de region -> resuelta.
    "200000002": (200, {"basicInfo": {"nickname": "MockIndia", "region": "IND", "liked": 1234}}),
    # Cluster de las Americas -> ambigua (varios codigos).
    "100000001": (200, {"basicInfo": {"nickname": "MockBR", "region": "BR", "liked": 5000}}),
    # Cluster US explicito -> ambigua.
    "555555555": (200, {"basicInfo": {"nickname": "MockUS", "region": "US", "liked": 77}}),
    # Sin cluster reconocido -> indeterminada.
    "666666666": (200, {"basicInfo": {"nickname": "MockZZ", "region": "ZZ", "liked": 9}}),
    # No encontrado.
    "404040404": (404, {}),
    # Error del servicio.
    "500500500": (500, {}),
    # JSON invalido.
    "888888888": (200, "not-json"),
    # Respuesta lenta -> debe provocar timeout.
    "777777777": (200, {"basicInfo": {"nickname": "Slow", "region": "IND", "liked": 1}}, 3.0),
}


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _python() -> str:
    venv = ROOT / ".venv" / "bin" / "python"
    return str(venv) if venv.exists() else sys.executable


class _MockHandler(BaseHTTPRequestHandler):
    #: UIDs efectivamente consultados; permite probar que "sin credencial" no
    #: llega a tocar la red.
    hits: list[str] = []

    def log_message(self, *_args) -> None:  # silence
        pass

    def do_GET(self) -> None:  # noqa: N802
        from urllib.parse import parse_qs, urlparse

        parsed = urlparse(self.path)
        if parsed.path != "/info":
            self.send_response(404)
            self.end_headers()
            return
        uid = (parse_qs(parsed.query).get("uid") or [""])[0]
        _MockHandler.hits.append(uid)
        entry = MOCK_PROFILES.get(uid)
        if entry is None:
            self.send_response(404)
            self.end_headers()
            return
        status, payload, *rest = entry
        delay = rest[0] if rest else 0.0
        if delay:
            time.sleep(delay)
        if isinstance(payload, str):
            body = payload.encode()
        else:
            body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except BrokenPipeError:
            # Expected on the timeout case: the client gave up and closed first.
            pass


def start_mock() -> tuple[HTTPServer, int]:
    port = _free_port()
    server = HTTPServer(("127.0.0.1", port), _MockHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, port


def _env_for(db_path: Path, **extra: str) -> dict:
    env = dict(os.environ)
    env.update(
        {
            "LIKES999_DATABASE_URL": f"sqlite:///{db_path}",
            "LIKES999_DRY_RUN": "true",
            "LIKES999_API_KEY_PEPPER": "matrix-pepper-not-a-real-secret",
            "LIKES999_BOOTSTRAP_API_KEY": BOOTSTRAP_KEY,
            "LIKES999_ADMIN_USERNAME": "admin",
            "LIKES999_ADMIN_PASSWORD": "matrix-admin-password",
        }
    )
    env.update(extra)
    return env


def start_backend(db_path: Path, **extra: str) -> tuple[subprocess.Popen, int, str]:
    port = _free_port()
    log = tempfile.NamedTemporaryFile("w+", suffix=".log", delete=False)
    proc = subprocess.Popen(
        [_python(), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(BACKEND),
        env=_env_for(db_path, **extra),
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    for _ in range(80):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:  # nosec B310 - URL loopback fija (127.0.0.1)
                if r.status == 200:
                    return proc, port, log.name
        except Exception:
            time.sleep(0.25)
    proc.terminate()
    raise RuntimeError(f"El backend no arranco. Log: {log.name}\n{Path(log.name).read_text()}")


def call_resolve(port: int, uid: str) -> dict:
    """POST /api/resolve y devuelve http + cuerpo, sin secretos."""
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/resolve",
        data=json.dumps({"uid": uid}).encode(),
        headers={"Content-Type": "application/json", "X-API-Key": BOOTSTRAP_KEY},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:  # nosec B310 - URL loopback fija (127.0.0.1)
            return {"http": r.status, "body": json.loads(r.read().decode())}
    except urllib.error.HTTPError as exc:
        try:
            return {"http": exc.code, "body": json.loads(exc.read().decode())}
        except Exception:
            return {"http": exc.code, "body": None}
    except Exception as exc:  # noqa: BLE001
        return {"http": 0, "body": None, "transport_error": type(exc).__name__}


def row(case: str, resolver: str, uid: str, result: dict, note: str = "") -> dict:
    body = result.get("body") or {}
    profile = body.get("profile") or {}
    return {
        "caso": case,
        "resolutor": resolver,
        "uid": uid,
        "http": result.get("http"),
        "resolved": body.get("resolved"),
        "status": profile.get("status"),
        "region": profile.get("region"),
        "candidate_regions": profile.get("candidate_regions"),
        "likes": profile.get("likes"),
        "likes_verified": profile.get("likes_verified"),
        "source": profile.get("source"),
        "detail": profile.get("detail"),
        "nota": note,
        "transport_error": result.get("transport_error"),
    }


def main() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    mock, mock_port = start_mock()
    tmp = Path(tempfile.mkdtemp())
    rows: list[dict] = []
    servers: list[subprocess.Popen] = []

    try:
        # ---- Fase A: resolutor por defecto (offline, sin red) --------------- #
        proc_a, port_a, _ = start_backend(tmp / "a.db")
        servers.append(proc_a)
        for case, uid, note in [
            ("perfil valido (region unica)", "200000002", "catalogo offline"),
            ("perfil ambiguo (cluster US)", "100000001", "no debe fijar region"),
            ("UID inexistente", "999999999", ""),
            ("UID invalido", "abc", "no se consulta nada"),
        ]:
            rows.append(row(case, "offline-catalog", uid, call_resolve(port_a, uid), note))
        # Region explicita: se envia al pipeline de solicitudes, no al resolutor.
        rows.append(
            {
                "caso": "region explicita del operador",
                "resolutor": "offline-catalog",
                "uid": "100000001",
                "http": None,
                "resolved": None,
                "status": "no_aplica",
                "region": "BR",
                "candidate_regions": None,
                "likes": None,
                "likes_verified": None,
                "source": "entrada del operador",
                "detail": (
                    "Cuando el perfil es ambiguo, el operador elige la region. La "
                    "region elegida no proviene del resolutor: es una decision "
                    "humana y se registra como tal."
                ),
                "nota": "regla de confirmacion explicita",
                "transport_error": None,
            }
        )

        # ---- Fase B: resolutor remoto contra el servicio simulado ----------- #
        proc_b, port_b, _ = start_backend(
            tmp / "b.db",
            LIKES999_PROFILE_RESOLVER="remote-http",
            LIKES999_PROFILE_API_BASE_URL=f"http://127.0.0.1:{mock_port}",
            LIKES999_PROFILE_API_KEY="matrix-mock-key-not-real",
            LIKES999_PROFILE_API_TIMEOUT="1",
        )
        servers.append(proc_b)
        for case, uid, note in [
            ("remoto: region unica", "200000002", "servicio simulado local"),
            ("remoto: cluster ambiguo", "100000001", "no debe fijar region"),
            ("remoto: cluster desconocido", "666666666", "no se adivina"),
            ("remoto: perfil inexistente", "404040404", "HTTP 404 del servicio"),
            ("remoto: error del servicio", "500500500", "HTTP 500 del servicio"),
            ("remoto: JSON invalido", "888888888", "respuesta no interpretable"),
            ("remoto: timeout", "777777777", "servicio lento + timeout=1s"),
        ]:
            rows.append(row(case, "remote-http", uid, call_resolve(port_b, uid), note))

        # ---- Fase C: servicio de consulta no disponible --------------------- #
        dead_port = _free_port()
        proc_c, port_c, _ = start_backend(
            tmp / "c.db",
            LIKES999_PROFILE_RESOLVER="remote-http",
            LIKES999_PROFILE_API_BASE_URL=f"http://127.0.0.1:{dead_port}",
            LIKES999_PROFILE_API_KEY="matrix-mock-key-not-real",
            LIKES999_PROFILE_API_TIMEOUT="1",
        )
        servers.append(proc_c)
        rows.append(
            row(
                "remoto: servicio no disponible",
                "remote-http",
                "200000002",
                call_resolve(port_c, "200000002"),
                "conexion rechazada",
            )
        )

        # ---- Fase D: sin credencial -> el resolutor remoto no sale a la red -- #
        hits_before = len(_MockHandler.hits)
        proc_d, port_d, _ = start_backend(
            tmp / "d.db",
            LIKES999_PROFILE_RESOLVER="remote-http",
            LIKES999_PROFILE_API_BASE_URL=f"http://127.0.0.1:{mock_port}",
            # Sin LIKES999_PROFILE_API_KEY: no debe consultar nada.
        )
        servers.append(proc_d)
        rows.append(
            row(
                "remoto: sin credencial",
                "remote-http",
                "200000002",
                call_resolve(port_d, "200000002"),
                "sin clave no se contacta el servicio",
            )
        )
        # Prueba de que no hubo llamada de red: el mock no registro ningun hit.
        sin_credencial_ok = len(_MockHandler.hits) == hits_before
        rows.append(
            {
                "caso": "remoto: sin credencial (comprobacion de red)",
                "resolutor": "remote-http",
                "uid": "200000002",
                "http": None,
                "resolved": None,
                "status": "sin_llamada_de_red" if sin_credencial_ok else "llamo_a_la_red",
                "region": None,
                "candidate_regions": None,
                "likes": None,
                "likes_verified": None,
                "source": "servicio simulado local",
                "detail": (
                    "El contador de peticiones del servicio simulado no cambio: "
                    "sin credencial el resolutor no sale a la red."
                ),
                "nota": "hits antes=%d, despues=%d" % (hits_before, len(_MockHandler.hits)),
                "transport_error": None,
            }
        )

        # ---- Fase E: resolutor desconocido -> recae en offline -------------- #
        proc_e, port_e, _ = start_backend(
            tmp / "e.db", LIKES999_PROFILE_RESOLVER="no-existe"
        )
        servers.append(proc_e)
        rows.append(
            row(
                "resolutor mal configurado",
                "offline-catalog (fallback)",
                "200000002",
                call_resolve(port_e, "200000002"),
                "una clave desconocida no habilita la red",
            )
        )
    finally:
        for p in servers:
            p.terminate()
        mock.shutdown()

    payload = {
        "generado": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "nota": (
            "Evidencia de resolucion por UID. Ningun like fue enviado; el backend "
            "corrio con LIKES999_DRY_RUN=true. Los perfiles provienen del catalogo "
            "offline o de un servicio simulado local, nunca de un servicio real ni "
            "de un UID de jugador."
        ),
        "filas": rows,
    }
    (EVIDENCE / "resolve-matrix.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        "# Matriz de pruebas del resolutor (`POST /api/resolve`)",
        "",
        f"Generado: {payload['generado']}",
        "",
        "| Caso | Resolutor | UID | HTTP | Estado | Region | Candidatas | Likes | Verificado | Fuente |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        cand = ", ".join(r.get("candidate_regions") or []) or "-"
        lines.append(
            f"| {r['caso']} | {r['resolutor']} | `{r['uid']}` | {r.get('http')} | "
            f"`{r.get('status')}` | {r.get('region') or '-'} | {cand} | "
            f"{r.get('likes') if r.get('likes') is not None else '-'} | "
            f"{r.get('likes_verified')} | {r.get('source')} |"
        )
    lines.append("")
    lines.append(
        "> Ninguna fila envia likes. `region = null` es el resultado correcto y "
        "esperado cuando el cluster agrupa varios codigos de region."
    )
    (EVIDENCE / "resolve-matrix.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"OK: {len(rows)} casos -> {EVIDENCE/'resolve-matrix.json'}")
    print(f"OK: tabla -> {EVIDENCE/'resolve-matrix.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
