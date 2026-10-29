#!/usr/bin/env python3
"""LIKES999 Android/Termux agent — CLI (M59).

Runs on the phone (Termux, no root, no Shizuku required) and reports *facts* to
the backend over its authenticated API. It never sends a password, a token, a
cookie or a session file; the API key is read from the environment only and is
never printed.

Commands
--------
    python -m scripts.android_agent diag
    python -m scripts.android_agent heartbeat --api-key $LIKES999_API_KEY
    python -m scripts.android_agent action --kind open_app --note "abri la app"

The backend is chosen with ``LIKES999_BACKEND_URL`` (default
``http://127.0.0.1:8000``). Only ``GET /health`` and the authenticated
``/api/*`` surface are used; the agent adds no endpoint of its own.

Honesty
-------
``diag`` and ``heartbeat`` report the device facts they can read and explicitly
refuse to claim a session or a completed operation. A heartbeat is a heartbeat:
reaching the backend is not proof that anything was delivered.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.android_agent import ActionKind, AndroidAgent  # noqa: E402

DEFAULT_BACKEND = "http://127.0.0.1:8000"
EXIT_OK = 0
EXIT_ERROR = 1


def _emit(payload: dict) -> None:
    json.dump(payload, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")


def _backend_url(args) -> str:
    return (args.backend or os.environ.get("LIKES999_BACKEND_URL") or DEFAULT_BACKEND).rstrip("/")


def _api_key(args) -> str:
    # Read from the flag first, else the environment. Never logged, never echoed.
    return args.api_key or os.environ.get("LIKES999_API_KEY", "")


def _http_get(url: str, *, api_key: str = "", timeout: float = 10.0):
    """Minimal HTTP GET. Imported lazily so the stdlib-only paths never need httpx."""
    import httpx

    headers = {"X-API-Key": api_key} if api_key else {}
    with httpx.Client(timeout=timeout) as client:
        return client.get(url, headers=headers)


def cmd_diag(args) -> int:
    agent = AndroidAgent()
    _emit({"ok": True, "command": "diag", "diagnostics": agent.diagnostics()})
    return EXIT_OK


def cmd_action(args) -> int:
    agent = AndroidAgent()
    action = agent.record_action(args.kind, note=args.note, uid=args.uid)
    _emit(
        {
            "ok": True,
            "command": "action",
            "recorded": action.to_dict(),
            "note": "Accion autoinformada por el operador; no es prueba de nada externo.",
        }
    )
    return EXIT_OK


def cmd_observe(args) -> int:
    """One timestamped observation, optionally linked to a capture file."""
    agent = AndroidAgent()
    if args.capture:
        agent.link_capture(args.capture, sha256=args.sha256, note=args.note)
    _emit({"ok": True, "command": "observe", "observation": agent.observe()})
    return EXIT_OK


def cmd_error(args) -> int:
    agent = AndroidAgent()
    error = agent.record_error(args.source, args.code, args.message)
    _emit(
        {
            "ok": True,
            "command": "error",
            "recorded": error.to_dict(),
            "note": "Error visible reportado por el operador; no se leen datos internos de la app.",
        }
    )
    return EXIT_OK


def cmd_heartbeat(args) -> int:
    url = _backend_url(args)
    api_key = _api_key(args)
    if not api_key:
        _emit(
            {
                "ok": False,
                "code": "sin_credencial",
                "message": (
                    "Falta la clave de API. Exporta LIKES999_API_KEY o pasa "
                    "--api-key. No se envia ninguna peticion sin credencial."
                ),
            }
        )
        return EXIT_ERROR

    agent = AndroidAgent()
    diagnostics = agent.diagnostics()
    try:
        health = _http_get(f"{url}/health", timeout=args.timeout)
        health_ok = health.status_code == 200
    except Exception as exc:  # noqa: BLE001
        _emit(
            {
                "ok": False,
                "code": "backend_inalcanzable",
                "message": f"No se pudo contactar con {url}: {type(exc).__name__}",
                "diagnostics": diagnostics,
            }
        )
        return EXIT_ERROR

    whoami_status = None
    try:
        who = _http_get(f"{url}/api/whoami", api_key=api_key, timeout=args.timeout)
        whoami_status = who.status_code
    except Exception:  # noqa: BLE001
        whoami_status = None

    _emit(
        {
            "ok": bool(health_ok),
            "command": "heartbeat",
            "backend": url,
            "health_ok": health_ok,
            "authenticated": whoami_status == 200,
            "whoami_status": whoami_status,
            "diagnostics": diagnostics,
            "note": (
                "Un heartbeat confirma conectividad y credencial, no una sesion de "
                "juego ni una entrega de likes."
            ),
        }
    )
    return EXIT_OK if health_ok else EXIT_ERROR


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="android_agent", description="Agente LIKES999 para Termux (M59)")
    parser.add_argument("--backend", default="", help="URL del backend (por defecto LIKES999_BACKEND_URL)")
    parser.add_argument("--timeout", type=float, default=10.0)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("diag", help="diagnostico de dispositivo (solo lectura)")

    p_hb = sub.add_parser("heartbeat", help="prueba de conectividad y credencial con el backend")
    p_hb.add_argument("--api-key", default="", help="clave de API (mejor via LIKES999_API_KEY)")

    p_act = sub.add_parser("action", help="registra una accion manual del operador")
    p_act.add_argument("--kind", default=ActionKind.OTHER.value, choices=[k.value for k in ActionKind])
    p_act.add_argument("--note", default="")
    p_act.add_argument("--uid", default="")

    p_obs = sub.add_parser("observe", help="una observacion con marca de tiempo")
    p_obs.add_argument("--capture", default="", help="ruta de la captura en el dispositivo")
    p_obs.add_argument("--sha256", default="", help="hash de esa captura (calculado aparte)")
    p_obs.add_argument("--note", default="")

    p_err = sub.add_parser("error", help="registra un error visible del operador")
    p_err.add_argument("--source", required=True)
    p_err.add_argument("--code", required=True)
    p_err.add_argument("--message", default="")

    return parser


_DISPATCH = {
    "diag": cmd_diag,
    "heartbeat": cmd_heartbeat,
    "action": cmd_action,
    "observe": cmd_observe,
    "error": cmd_error,
}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return _DISPATCH[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
