#!/usr/bin/env python3
"""Canjea un code SSO de Garena y guarda la sesión como medidor.

El code es de un solo uso. Se lee de ``TOKEN_GARENA`` (URL completa o code),
de ``--url``/``--code`` o de stdin sin eco. Nunca se imprime el code ni el
token; solo se guarda la sesión en un archivo 0600.

El ``client_secret`` de 100067 es público del cliente Free Fire. Se puede
sobrescribir con ``GARENA_CLIENT_SECRET``.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import urllib.parse
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.guests import sso  # noqa: E402

APP_ID = "100067"
DEFAULT_REDIRECT = "gop100067://auth/"
TOKEN_URL = "https://100067.connect.garena.com/oauth/token"
PUBLIC_CLIENT_SECRET = (
    "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
)


def _redirect_from(raw: str) -> str:
    if raw.startswith("{"):
        return DEFAULT_REDIRECT
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path or '/'}"
    return DEFAULT_REDIRECT


def _read_payload(args: argparse.Namespace) -> str:
    if args.url:
        return args.url.strip()
    env = str(os.environ.get("TOKEN_GARENA") or "").strip()
    if env:
        return env
    if args.code:
        return args.code.strip()
    if sys.stdin.isatty():
        return getpass.getpass("URL/code SSO: ").strip()
    return sys.stdin.readline().strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="", help="URL de retorno con code= (no se imprime)")
    parser.add_argument("--code", default="", help="code suelto; evita la línea de comandos")
    parser.add_argument("--out", default=os.path.expanduser("~/.ff_meter.json"))
    parser.add_argument("--token-url", default=TOKEN_URL)
    parser.add_argument("--redirect", default="", help="redirect_uri exacto del code")
    parser.add_argument("--client-secret", default="")
    args = parser.parse_args()

    raw = _read_payload(args)
    if not raw:
        print("falta el code", file=sys.stderr)
        return 2
    try:
        code = sso.extract_code(raw)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    redirect = args.redirect.strip() or _redirect_from(raw)
    secret = (
        args.client_secret.strip()
        or str(os.environ.get("GARENA_CLIENT_SECRET") or "").strip()
        or PUBLIC_CLIENT_SECRET
    )
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": APP_ID,
        "app_id": APP_ID,
        "client_secret": secret,
        "redirect_uri": redirect,
    }
    print(f"redirect={redirect} code_len={len(code)}")
    try:
        response = httpx.post(
            args.token_url,
            data=form,
            timeout=30,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": "GarenaMSDK/4.0.19P9(Android 13;en;US;)",
            },
        )
    except httpx.HTTPError as exc:
        print(f"transporte: {type(exc).__name__}", file=sys.stderr)
        return 2

    try:
        data = response.json()
    except ValueError:
        data = {}
    print(f"http={response.status_code}")
    if response.status_code != 200 or not str(data.get("access_token") or "").strip():
        error = data.get("error") or data.get("msg") or "sin_token"
        detail = data.get("error_description") or data.get("message") or ""
        print(f"error={error}" + (f" detalle={detail}" if detail else ""))
        return 1

    out = {
        "access_token": str(data.get("access_token") or ""),
        "refresh_token": str(data.get("refresh_token") or ""),
        "open_id": str(data.get("open_id") or ""),
        "kind": "sso",
        "redirect_uri": redirect,
        "token_url": args.token_url,
    }
    path = Path(args.out).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    os.chmod(path, 0o600)
    print(
        f"ok archivo={path} open_id={'si' if out['open_id'] else 'no'} "
        f"refresh={'si' if out['refresh_token'] else 'no'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
