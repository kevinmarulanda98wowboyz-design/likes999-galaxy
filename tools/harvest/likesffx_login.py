"""Autoriza una cuenta operadora de likesffx y guarda su refresh token.

Uso:
    python tools/harvest/likesffx_login.py --signup --email a@b.c --password 'x'
    python tools/harvest/likesffx_login.py --email a@b.c --password 'x'

La clave publica se lee de ``--key``, de ``LIKESFFX_SUPABASE_ANON_KEY`` o del
KeyPool. El resultado se escribe con permisos 0600; no se imprime el token.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import string
import sys
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.wire.adapters.likesffx import SUPABASE_URL_DEFAULT  # noqa: E402
from backend.app.wire.keypool import DEFAULT_PATH as KEYPOOL_DEFAULT_PATH  # noqa: E402
from backend.app.wire.keypool import KeyPool, KeyPoolError  # noqa: E402
from backend.app.wire.vault import WireVault  # noqa: E402

SUPA = os.environ.get("LIKESFFX_SUPABASE_URL", SUPABASE_URL_DEFAULT).rstrip("/")
OUT_DEFAULT = Path(os.path.expanduser("~/.ff_likesffx.json"))


def gen_pass(length: int = 20) -> str:
    alphabet = string.ascii_letters + string.digits + "!@#$%"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def _public_key(explicit: str) -> str:
    if explicit.strip():
        return explicit.strip()
    from_env = os.environ.get("LIKESFFX_SUPABASE_ANON_KEY", "").strip()
    if from_env:
        return from_env
    path = os.environ.get("LIKES999_KEYPOOL", str(KEYPOOL_DEFAULT_PATH))
    try:
        return KeyPool(path).get("likesffx", "anon_key")
    except KeyPoolError:
        return ""


def _error_code(response: httpx.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        return response.text[:120]
    if isinstance(data, dict):
        return str(
            data.get("error_code")
            or data.get("error_description")
            or data.get("msg")
            or data.get("error")
            or response.reason_phrase
        )
    return response.reason_phrase


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", default="")
    parser.add_argument("--signup", action="store_true")
    parser.add_argument("--key", default="", help="Publishable key de Supabase")
    parser.add_argument("--out", default=str(OUT_DEFAULT))
    parser.add_argument(
        "--vault",
        default="",
        help="Vault cifrado donde guardar el refresh token (opcional)",
    )
    args = parser.parse_args()

    key = _public_key(args.key)
    if not key:
        print(
            "falta la publishable key: usa --key, LIKESFFX_SUPABASE_ANON_KEY "
            "o LIKES999_KEYPOOL",
            file=sys.stderr,
        )
        return 2

    password = args.password or gen_pass()
    headers = {"apikey": key, "Content-Type": "application/json"}
    with httpx.Client(timeout=30) as client:
        if args.signup:
            signup = client.post(
                f"{SUPA}/auth/v1/signup",
                headers=headers,
                json={"email": args.email, "password": password},
            )
            print("signup", signup.status_code, _error_code(signup))
            if signup.status_code >= 400:
                return 2

        login = client.post(
            f"{SUPA}/auth/v1/token?grant_type=password",
            headers=headers,
            json={"email": args.email, "password": password},
        )
        if login.status_code != 200:
            print("login", login.status_code, _error_code(login), file=sys.stderr)
            if args.signup:
                print(
                    "La cuenta puede requerir confirmación por email; confírmala "
                    "y vuelve a ejecutar sin --signup.",
                    file=sys.stderr,
                )
            return 2
        data = login.json()

    refresh = str(data.get("refresh_token") or "")
    if not refresh:
        print("login sin refresh_token", file=sys.stderr)
        return 2

    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "email": args.email,
                "password": password,
                "refresh_token": refresh,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    os.chmod(out, 0o600)
    if args.vault:
        WireVault(args.vault).put_refresh_token("likesffx", refresh)
        print("vault", args.vault, "refresh=", True)
    print("ok", out, "refresh=", True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
