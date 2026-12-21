#!/usr/bin/env python3
"""Captura autenticada del backend de un panel (ADR-0011).

La superficie, el host y la autenticación salen de ``contracts/``. La cookie
de sesión (o la ``api_key``) es del operador y se lee del vault cifrado o de un
archivo/entorno local; nunca se imprime ni se escribe en la evidencia.

Ejemplos::

    # Guardar la cookie del panel en el vault (el archivo queda 0600)
    python tools/panel_capture.py --surface likeffbr_panel \
        --vault /data/wire/vault.json --store-cookie --cookie-file ~/.panel.cookies

    # Lecturas libres y UN envío de prueba; la ruta interna debe salir del --map
    python tools/panel_capture.py --surface likeffbr_panel \
        --vault /data/wire/vault.json \
        --get /painel/autolike --csrf-page /painel/autolike \
        --send /painel/autolike/novo \
        --form uid=123456789 --form regiao=BR

Un ``GET`` de lectura no consume cupo. El envío se limita a uno por ejecución
y a ``limite_dia`` de la superficie. Un ``401`` marca ``needs_relink``; un
``409`` es cooldown de 24 h por UID; un ``419`` pide ``_csrf`` o
``X-XSRF-TOKEN``.
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.wire.contracts import SurfaceContract, load_surface_contracts  # noqa: E402
from backend.app.wire.gate import allow_dispatch  # noqa: E402
from backend.app.wire.panel import (  # noqa: E402
    PanelAuthError,
    PanelCaptureSession,
    auth_for_surface,
    cookie_header_from_file,
    csrf_from_cookie,
    fetch_csrf_token,
)
from backend.app.wire.quota import Quota  # noqa: E402
from backend.app.wire.vault import VaultError, VaultKeyMissing, WireVault  # noqa: E402

DEFAULT_CONTRACT = REPO_ROOT / "contracts" / "mirror.surfaces.yaml"
DEFAULT_EVIDENCE = REPO_ROOT / "docs" / "wire" / "evidence"


def _surface(name: str, contract: Path) -> SurfaceContract:
    for item in load_surface_contracts(contract):
        if item.name == str(name or "").strip():
            return item
    raise KeyError(f"superficie no declarada: {name}")


def _param(value: str) -> tuple[str, str]:
    if "=" not in value:
        raise argparse.ArgumentTypeError("usa clave=valor")
    key, item = value.split("=", 1)
    return key.strip(), item


def _vault(path: str) -> WireVault | None:
    if not path:
        return None
    return WireVault(path)


def _cookie(args: argparse.Namespace) -> str:
    value = str(args.cookie or "").strip()
    if value:
        return value
    if args.cookie_file:
        try:
            return cookie_header_from_file(args.cookie_file)
        except (OSError, http.cookiejar.LoadError, ValueError) as exc:
            raise PanelAuthError("sin_auth", f"cookie_file: {type(exc).__name__}") from exc
    return str(
        os.environ.get("PANEL_SESSION_COOKIE")
        or os.environ.get("LIKESFFBR_SESSION_COOKIE")
        or os.environ.get("TOKEN_FFBR")
        or os.environ.get("TOKENFF_BR")
        or ""
    ).strip()


def _api_key(args: argparse.Namespace) -> str:
    value = str(args.api_key or "").strip()
    if value:
        return value
    if args.api_key_file:
        try:
            return Path(args.api_key_file).expanduser().read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise PanelAuthError("sin_auth", f"api_key_file: {type(exc).__name__}") from exc
    return str(
        os.environ.get("PANEL_API_KEY")
        or os.environ.get("LIKESFFBR_API_KEY")
        or ""
    ).strip()


def _csrf(args: argparse.Namespace, cookie: str) -> str:
    value = str(getattr(args, "csrf", "") or "").strip()
    if value:
        return value
    path = str(getattr(args, "csrf_file", "") or "").strip()
    if path:
        try:
            return Path(path).expanduser().read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise PanelAuthError("sin_csrf", f"csrf_file: {type(exc).__name__}") from exc
    env = str(os.environ.get("PANEL_CSRF_TOKEN", "")).strip()
    return env or csrf_from_cookie(cookie)


def _quota(args: argparse.Namespace) -> Quota:
    root = str(args.state_dir or "").strip()
    if not root:
        root = os.environ.get("LIKES999_STATE_HOME") or tempfile.gettempdir()
    return Quota(Path(root) / "wire-quota")


def _store(args: argparse.Namespace, surface: SurfaceContract, vault: WireVault | None) -> int:
    if vault is None:
        print(json.dumps({"error": "falta_vault"}, ensure_ascii=False))
        return 2
    try:
        if args.store_cookie:
            value = _cookie(args)
            if not value:
                print(json.dumps({"error": "sin_cookie"}, ensure_ascii=False))
                return 2
            meta = vault.put_session_cookie(
                surface.name,
                value,
                expires_at=args.expires_at,
                ttl=args.ttl or None,
            )
        else:
            value = _api_key(args)
            if not value:
                print(json.dumps({"error": "sin_api_key"}, ensure_ascii=False))
                return 2
            vault.put_api_key(surface.name, value)
            meta = {"name": surface.name, "status": "activo"}
    except (ValueError, VaultError) as exc:
        print(json.dumps({"error": type(exc).__name__}, ensure_ascii=False))
        return 2
    print(json.dumps({"ok": True, **meta}, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--surface", required=True)
    parser.add_argument("--contract", default=str(DEFAULT_CONTRACT))
    parser.add_argument("--vault", default=os.environ.get("LIKES999_WIRE_VAULT", ""))
    parser.add_argument("--cookie", default="")
    parser.add_argument("--cookie-file", default="")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--api-key-file", default="")
    parser.add_argument("--csrf", default="", help="X-XSRF-TOKEN para POST (Laravel)")
    parser.add_argument("--csrf-file", default="", help="Archivo con el X-XSRF-TOKEN")
    parser.add_argument(
        "--csrf-page",
        default="",
        metavar="RUTA",
        help="GET libre para leer _csrf/_token del formulario",
    )
    parser.add_argument("--store-cookie", action="store_true")
    parser.add_argument("--store-api-key", action="store_true")
    parser.add_argument("--expires-at", default="", help="ISO-8601 o epoch de la cookie")
    parser.add_argument("--ttl", type=int, default=0, help="Segundos de vida de la cookie")
    parser.add_argument("--get", action="append", default=[], metavar="RUTA")
    parser.add_argument("--send", default="", metavar="RUTA")
    parser.add_argument("--method", default="")
    parser.add_argument("--url", default="")
    parser.add_argument("--param", action="append", default=[], type=_param)
    parser.add_argument(
        "--form",
        action="append",
        default=[],
        type=_param,
        metavar="CLAVE=VALOR",
        help="Campo de formulario para POST",
    )
    parser.add_argument("--account", default="")
    parser.add_argument("--state-dir", default="")
    parser.add_argument("--evidence-root", default=str(DEFAULT_EVIDENCE))
    parser.add_argument("--no-evidence", action="store_true")
    parser.add_argument("--operador", default="operador")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.store_cookie and args.store_api_key:
        print(json.dumps({"error": "elige_una_credencial"}, ensure_ascii=False))
        return 2
    try:
        surface = _surface(args.surface, Path(args.contract))
    except (OSError, KeyError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 2

    try:
        vault = _vault(args.vault)
    except (VaultKeyMissing, VaultError) as exc:
        print(json.dumps({"error": getattr(exc, "code", "vault_error")}, ensure_ascii=False))
        return 2

    if args.store_cookie or args.store_api_key:
        return _store(args, surface, vault)

    if not args.get and not args.send and not args.url:
        print(json.dumps({"error": "sin_rutas"}, ensure_ascii=False))
        return 2
    if args.send and args.url:
        print(json.dumps({"error": "send_y_url_excluyentes"}, ensure_ascii=False))
        return 2

    cookie = _cookie(args)
    try:
        auth = auth_for_surface(
            surface,
            vault=vault,
            cookie=cookie,
            api_key=_api_key(args),
        )
        csrf = _csrf(args, cookie)
    except PanelAuthError as exc:
        print(json.dumps({"error": exc.code, "detail": exc.detail}, ensure_ascii=False))
        return 4 if exc.code == "needs_relink" else 3

    quota = _quota(args)
    params = dict(args.param)
    form_body = dict(args.form)
    verb = (args.method or surface.method or "GET").upper()
    send_requested = bool(args.send) or bool(args.url and verb != "GET")
    if send_requested and args.csrf_page:
        try:
            token, field_name = fetch_csrf_token(
                surface, auth, url=args.csrf_page
            )
        except PanelAuthError as exc:
            if exc.code == "needs_relink" and vault is not None:
                try:
                    vault.mark_session_cookie_relink(surface.name)
                except Exception:
                    pass
            print(json.dumps({"error": exc.code, "detail": exc.detail}, ensure_ascii=False))
            return 4 if exc.code == "needs_relink" else 3
        if field_name in ("_csrf", "_token", "csrf_token", "csrf"):
            form_body[field_name] = token
            csrf = ""
        else:
            csrf = token
    if send_requested:
        decision = allow_dispatch(
            surface,
            region=form_body.get("regiao") or params.get("region") or "BR",
            quota=quota,
            vault=vault,
            account=args.account,
            provided_auth=auth.kind if auth.value else "",
        )
        if not decision.allowed:
            print(
                json.dumps(
                    {"error": "despacho_bloqueado", "reason": decision.reason},
                    ensure_ascii=False,
                )
            )
            return 5

    session = PanelCaptureSession(
        surface,
        auth,
        quota=quota,
        account=args.account,
        evidence_root=str(args.evidence_root),
        write_evidence=not args.no_evidence,
        region=(dict(args.param).get("region") if args.param else ""),
        csrf=csrf,
        vault=vault,
        operador=args.operador,
    )
    results = []
    if args.url:
        if args.dry_run:
            results.append({"dry_run": True, "url": args.url, "method": verb})
        elif verb == "GET":
            results.append(session.get(args.url, params=params).to_dict())
        else:
            results.append(
                session.send(
                    args.url,
                    method=verb,
                    params=params,
                    form_body=form_body,
                ).to_dict()
            )
    for path in args.get:
        if args.dry_run:
            results.append({"dry_run": True, "url": path, "method": "GET"})
        else:
            results.append(session.get(path, params=params).to_dict())
    if args.send:
        if args.dry_run:
            results.append({"dry_run": True, "url": args.send, "method": verb, "envio": True})
        else:
            results.append(
                session.send(
                    args.send,
                    method=verb,
                    params=params,
                    form_body=form_body,
                ).to_dict()
            )

    payload = results[0] if len(results) == 1 else results
    if args.json or len(results) > 1:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(payload, ensure_ascii=False))
    errors = [
        str(row.get("error") or "")
        for row in results
        if isinstance(row, dict)
    ]
    if "needs_relink" in errors:
        return 4
    if any(errors):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
