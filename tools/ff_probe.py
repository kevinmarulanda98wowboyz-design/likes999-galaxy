from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from pathlib import Path

from app.guests import garena, login, register


def _load_env() -> None:
    env_file = Path("/srv/likes999-galaxy/.vps/.env")
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", "\""):
            val = val[1:-1]
        if key and key not in os.environ:
            os.environ[key] = val


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sonda de diagnóstico de credenciales (modo CSV o directo)"
    )
    parser.add_argument(
        "csv_path", nargs="?", help="Ruta al CSV de invitados (modo CSV)"
    )
    parser.add_argument("target_uid", nargs="?", help="UID objetivo (modo CSV)")
    parser.add_argument(
        "--dry",
        action="store_true",
        help="Construye petición de login y verifica sin enviar like",
    )
    parser.add_argument("--token", default="", help="login_token del invitado (modo directo)")
    parser.add_argument(
        "--open-id", dest="open_id", default="", help="open_id del invitado (modo directo)"
    )
    parser.add_argument("--uid", default="", help="UID objetivo (modo directo)")
    parser.add_argument(
        "--region", default="", help="Región objetivo, p.ej. US (modo directo)"
    )
    parser.add_argument(
        "--register",
        action="store_true",
        help="Alta completa: guest OAuth + MajorRegister + MajorLogin",
    )
    parser.add_argument(
        "--nickname", default="", help="Nickname 4-12 para MajorRegister"
    )
    parser.add_argument(
        "--emit-csv",
        action="store_true",
        help="imprime uid,token,refresh,open_id,region en una linea",
    )
    parser.add_argument(
        "--evidence-root",
        default="",
        help="si se indica, guarda request/response/meta de la sonda bajo esta raíz",
    )
    parser.add_argument(
        "--surface",
        default="",
        help="nombre de superficie para la evidencia (p.ej. native)",
    )
    return parser.parse_args(argv)


def _resolve_credentials(
    args: argparse.Namespace,
) -> tuple[str, str, str, str] | None:
    """Devuelve (open_id, token, target_uid, region) o ``None`` si faltan datos.

    Los flags explícitos ganan sobre el CSV: con ``--token``/``--open-id`` no se
    lee ningún fichero.
    """
    if args.token or args.open_id:
        if not (args.token and args.open_id):
            print("modo directo requiere --token y --open-id")
            return None
        return args.open_id, args.token, args.uid or args.target_uid or "", args.region

    if not args.csv_path:
        print("falta csv_path o --token/--open-id")
        return None

    csv_file = Path(args.csv_path)
    if not csv_file.exists():
        print(f"Archivo no encontrado: {csv_file}")
        return None

    with csv_file.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    if not rows:
        print("CSV sin filas")
        return None

    row = rows[0]
    open_id = str(row.get("open_id") or row.get("openId") or row.get("uid") or "").strip()
    token = str(
        row.get("access_token") or row.get("login_token") or row.get("token") or ""
    ).strip()
    region = args.region or str(row.get("region") or "").strip()
    return open_id, token, args.uid or args.target_uid or "", region


def _likes(value: int | None) -> str:
    return "?" if value is None else str(value)


def _run_register(args: argparse.Namespace) -> int:
    import secrets

    from app.guests import oauth

    secret = os.environ.get("GARENA_CLIENT_SECRET", "").strip() or None
    region = (args.region or "US").strip().upper()
    nickname = (args.nickname or "").strip() or (
        "P" + str(secrets.randbelow(9000000) + 1000000)
    )
    client = garena.GarenaClient()
    try:
        uid, password = oauth.register_guest(client_secret=secret)
        token = oauth.grant_token(uid=uid, password=password, client_secret=secret)
        client.major_register(
            open_id=token.open_id,
            access_token=token.access_token,
            nickname=nickname,
            region=region,
        )
        fresh = oauth.grant_token(uid=uid, password=password, client_secret=secret)
        session = client.major_login(
            open_id=fresh.open_id,
            login_token=fresh.access_token,
            access_token=fresh.access_token,
        )
    except oauth.OAuthConfigError as exc:
        print(f"register: CONFIG ({exc})")
        return 2
    except oauth.OAuthError as exc:
        print(f"register: OAUTH ({exc})")
        return 3
    except login.LoginConfigError as exc:
        print(f"register: CONFIG ({exc})")
        return 2
    except login.LoginAuthError as exc:
        print(f"register: AUTH ({exc})")
        return 3
    except login.LoginSignError as exc:
        print(f"register: FIRMA ({exc})")
        return 4
    except login.LoginTransientError as exc:
        print(f"register: TRANSITORIO ({exc})")
        return 4
    if args.emit_csv:
        print(
            ",".join(
                [
                    str(uid),
                    fresh.access_token,
                    fresh.refresh_token or "",
                    fresh.open_id,
                    region,
                ]
            )
        )
        return 0
    print(f"register: OK; login: OK jwt_len={len(session.token)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    _load_env()

    args = _parse_args(argv)

    if args.register:
        return _run_register(args)

    resolved = _resolve_credentials(args)
    if resolved is None:
        return 2
    open_id, token, target_uid, region = resolved

    if not target_uid:
        print("falta --uid/target_uid")
        return 2

    client = garena.GarenaClient()
    try:
        ses = client.major_login(
            open_id=open_id, login_token=token, access_token=token
        )
    except login.LoginConfigError as exc:
        print(f"login: CONFIG ({exc})")
        return 2
    except login.LoginAuthError as exc:
        print(f"login: AUTH ({exc})")
        return 3
    except login.LoginSignError as exc:
        print(f"login: FIRMA ({exc})")
        return 4
    except login.LoginTransientError as exc:
        print(f"login: TRANSITORIO ({exc})")
        return 4

    print(f"login ok | server_url={ses.server_url}")
    if ses.server_url:
        client.base_url = ses.server_url
    jwt = ses.token

    likes_before = None
    try:
        before = client.read_profile(target_uid, region, access_token=jwt)
        likes_before = register.decode_likes(getattr(before, "raw", b""))
        print(f"profile antes: {before.status_code} likes={_likes(likes_before)}")
    except Exception as exc:  # noqa: BLE001 - la sonda reporta, no revienta
        print(f"profile antes: ERROR ({exc})")

    if args.dry:
        print("modo --dry activo: se omite el envío de like")
        return 0

    like = client.send_like(jwt, target_uid, region)
    print(f"like: {like.status_code} {like.data}")
    like_raw = getattr(like, "raw", b"")
    if like_raw:
        try:
            fields = register.decode_fields(like_raw)
            print(f"like fields: {dict(list(fields.items())[:8])}")
        except ValueError:
            print(f"like raw: {like_raw[:80]!r}")
        time.sleep(5)
    after = client.read_profile(target_uid, region, access_token=jwt)
    likes_after = register.decode_likes(getattr(after, "raw", b""))
    delta = (
        likes_after - likes_before
        if likes_before is not None and likes_after is not None
        else None
    )
    if likes_before is not None and likes_after is not None:
        print(
            f"profile despues: {after.status_code} likes={likes_after} "
            f"delta={delta:+d}"
        )
    else:
        print(
            f"profile despues: {after.status_code} likes={_likes(likes_after)} delta=?"
        )

    if args.evidence_root:
        if not args.surface:
            print("--evidence-root requiere --surface", file=sys.stderr)
            return 2
        from app.wire.evidence import record

        request = (
            "curl -sS -X POST '<URL_REDACTADA>' "
            "-H 'Authorization: Bearer <TOKEN_REDACTADO>' "
            f"--data 'target_uid={target_uid}&region={region}'"
        )
        response = (
            f"HTTP {like.status_code}\n{like.data}\n"
            f"likes_before={_likes(likes_before)}\nlikes_after={_likes(likes_after)}"
        )
        record(
            args.evidence_root,
            args.surface,
            request=request,
            status=like.status_code,
            response=response,
            region=region,
            delta=delta,
        )
        print(f"evidencia: {args.evidence_root}/{args.surface}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
