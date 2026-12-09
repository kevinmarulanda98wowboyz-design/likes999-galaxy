#!/usr/bin/env python3
"""Generador CLI de invitados Garena por API (solo stdlib, sin importar app)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import hmac
import json
import os
import secrets
import string
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

CSV_COLUMNS = [
    "uid",
    "region",
    "access_token",
    "refresh_token",
    "huella",
    "dispositivo",
    "creado_en",
    "lote",
    "nota",
    "password",
    "likes_dia",
    "origen",
]

DEFAULT_CLIENT_ID = "100067"
DEFAULT_REGISTER_URL = "https://100067.connect.garena.com/api/v2/oauth/guest:register"
DEFAULT_GRANT_URL = "https://ffmconnect.live.gop.garenanow.com/oauth/guest/token/grant"
DEFAULT_USER_AGENT = "GarenaMSDK/4.0.19P9(Android 13;SM-G991B;es;CO)"
DEFAULT_PAUSE_SECONDS = 8.0
REGISTER_FALLBACK = "https://ffmconnect.live.gop.garenanow.com/oauth/guest/register"
PASSWORD_CHARSET = string.ascii_letters + string.digits + "!@#$%^&*()"
MIN_PAUSE_SECONDS = 2.0

#: Misma lista que ``backend/app/guests/importer.py``. El generador no importa
#: ``app`` (en Termux no hay pydantic), asi que la lista se replica y un test
#: comprueba que las dos no se separen.
DEFAULT_REGIONS = ("BR", "SG", "IND", "US", "NA", "SAC")


def allowed_regions() -> frozenset[str]:
    raw = os.environ.get("LIKES999_GUEST_REGIONS", "")
    values = [item.strip().upper() for item in raw.split(",") if item.strip()]
    return frozenset(values or DEFAULT_REGIONS)

TransportFn = Callable[[str, Dict[str, str], Dict[str, str], float], Tuple[int, str]]


def _default_transport(
    url: str,
    form_data: Dict[str, str],
    headers: Dict[str, str],
    timeout: float = 15.0,
) -> Tuple[int, str]:
    encoded = urllib.parse.urlencode(form_data).encode("utf-8")
    req = urllib.request.Request(url, data=encoded, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", resp.getcode())
            body = resp.read().decode("utf-8", errors="replace")
            return int(status), body
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        return int(exc.code), body


def sign_payload(payload: str, client_secret: str) -> str:
    return hmac.new(
        client_secret.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def generate_device_identity() -> Tuple[str, str, str]:
    raw = "".join(secrets.choice(PASSWORD_CHARSET) for _ in range(64))
    password = hashlib.sha256(raw.encode("utf-8")).hexdigest().upper()
    huella = hashlib.sha256(secrets.token_bytes(32)).hexdigest()[:32]
    dispositivo = f"android-{secrets.token_hex(8)}"
    return password, huella, dispositivo


def _form_headers(params: Dict[str, str], client_secret: str, user_agent: str) -> Dict[str, str]:
    """Firma sobre el cuerpo EXACTO que se envia: mismo urlencode, mismo orden."""
    body = urllib.parse.urlencode(params)
    return {
        "User-Agent": user_agent,
        "Content-Type": "application/x-www-form-urlencoded",
        "Authorization": f"Signature {sign_payload(body, client_secret)}",
    }


def _register(
    transport: TransportFn,
    primary_url: str,
    params: Dict[str, str],
    client_secret: str,
    user_agent: str,
    timeout: float,
) -> Tuple[int, str]:
    """Registro con reintento al host de respaldo solo ante 400/404."""
    status, body = transport(
        primary_url, params, _form_headers(params, client_secret, user_agent), timeout
    )
    if status in (400, 404) and primary_url != REGISTER_FALLBACK:
        status, body = transport(
            REGISTER_FALLBACK,
            params,
            _form_headers(params, client_secret, user_agent),
            timeout,
        )
    return status, body


def _ensure_secure_permissions(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def load_existing_uids(csv_path: Path) -> set[str]:
    if not csv_path.exists():
        return set()
    uids: set[str] = set()
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            uid = (row.get("uid") or "").strip()
            if uid:
                uids.add(uid)
    return uids


def append_rows_secure(csv_path: Path, rows: List[Dict[str, str]]) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    file_exists = csv_path.exists() and csv_path.stat().st_size > 0
    with csv_path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        if not file_exists:
            writer.writeheader()
        for row in rows:
            clean_row = {col: str(row.get(col, "")) for col in CSV_COLUMNS}
            writer.writerow(clean_row)
    _ensure_secure_permissions(csv_path)


def check_csv_file(csv_path: Path) -> Dict[str, object]:
    if not csv_path.exists():
        raise FileNotFoundError(f"No existe el archivo CSV: {csv_path}")

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames or []
        missing_cols = [c for c in CSV_COLUMNS if c not in fieldnames]
        if missing_cols:
            raise ValueError(f"Faltan columnas requeridas: {', '.join(missing_cols)}")

        total = 0
        seen_uids: set[str] = set()
        duplicates = 0
        invalid_rows = 0

        for row in reader:
            total += 1
            uid = (row.get("uid") or "").strip()
            region = (row.get("region") or "").strip().upper()
            token = (row.get("access_token") or "").strip()
            origen = (row.get("origen") or "").strip()
            if not uid or not region or not token or origen != "api":
                invalid_rows += 1
            if uid in seen_uids:
                duplicates += 1
            elif uid:
                seen_uids.add(uid)

    mode = oct(csv_path.stat().st_mode & 0o777)
    return {
        "ok": invalid_rows == 0 and duplicates == 0 and total > 0,
        "archivo": str(csv_path),
        "filas": total,
        "duplicados": duplicates,
        "invalidas": invalid_rows,
        "permisos": mode,
    }


def provision_one(
    *,
    region: str,
    lote: str,
    nota: str,
    client_id: str,
    client_secret: str,
    register_url: str,
    grant_url: str,
    user_agent: str,
    transport: TransportFn,
    dry_run: bool = False,
    timeout: float = 15.0,
) -> Dict[str, str]:
    password, huella, dispositivo = generate_device_identity()
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    if dry_run:
        fake_uid = "dry" + secrets.token_hex(6)
        return {
            "uid": fake_uid,
            "region": region,
            "access_token": f"dry_{secrets.token_hex(12)}",
            "refresh_token": f"dry_ref_{secrets.token_hex(12)}",
            "huella": huella,
            "dispositivo": dispositivo,
            "creado_en": now_iso,
            "lote": lote,
            "nota": nota,
            "password": password,
            "likes_dia": "0",
            "origen": "api",
        }

    reg_params = {
        "client_id": client_id,
        "client_type": "2",
        "password": password,
        "source": "2",
        "client_secret": client_secret,
    }
    status_reg, body_reg = _register(
        transport, register_url, reg_params, client_secret, user_agent, timeout
    )
    if status_reg < 200 or status_reg >= 300:
        raise RuntimeError(f"guest:register fallo HTTP {status_reg}: {body_reg[:160]}")

    try:
        reg_json = json.loads(body_reg)
    except json.JSONDecodeError as exc:
        raise RuntimeError("guest:register devolvio JSON invalido") from exc

    data_obj = reg_json.get("data")
    if not isinstance(data_obj, dict):
        data_obj = {}
    uid = str(reg_json.get("uid") or data_obj.get("uid") or "").strip()
    if not uid:
        err = reg_json.get("error") or reg_json.get("msg") or "sin_uid"
        raise RuntimeError(f"guest:register sin uid: {err}")

    grant_params = {
        "client_id": client_id,
        "client_type": "2",
        "password": password,
        "response_type": "token",
        "uid": uid,
        "client_secret": client_secret,
    }
    grant_headers = {
        "User-Agent": user_agent,
        "Content-Type": "application/x-www-form-urlencoded",
    }
    status_grant, body_grant = transport(grant_url, grant_params, grant_headers, timeout)
    if status_grant < 200 or status_grant >= 300:
        raise RuntimeError(f"token:grant fallo HTTP {status_grant}: {body_grant[:160]}")

    try:
        grant_json = json.loads(body_grant)
    except json.JSONDecodeError as exc:
        raise RuntimeError("token:grant devolvio JSON invalido") from exc

    access_token = str(grant_json.get("access_token") or "").strip()
    refresh_token = str(grant_json.get("refresh_token") or "").strip()
    if not access_token:
        err = grant_json.get("error") or grant_json.get("msg") or "sin_access_token"
        raise RuntimeError(f"token:grant sin access_token: {err}")
    if not refresh_token:
        refresh_token = access_token
        nota = (nota + " sin_refresh").strip()

    return {
        "uid": uid,
        "region": region,
        "access_token": access_token,
        "refresh_token": refresh_token,
        "huella": huella,
        "dispositivo": dispositivo,
        "creado_en": now_iso,
        "lote": lote,
        "nota": nota,
        "password": password,
        "likes_dia": "0",
        "origen": "api",
    }


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Genera invitados Garena por API en CSV listo para import_guests.py"
    )
    parser.add_argument("--out", required=True, help="Ruta del archivo CSV de salida")
    parser.add_argument(
        "--region",
        default=os.environ.get("GARENA_REGION", "").strip().upper(),
        help="Codigo de region obligatorio (ej. SAC, BR, US)",
    )
    parser.add_argument("--cantidad", type=int, default=1, help="Cantidad de invitados a generar")
    parser.add_argument("--lote", default="api-termux", help="Etiqueta de lote")
    parser.add_argument("--nota", default="", help="Nota opcional para el lote")
    parser.add_argument(
        "--pausa",
        type=float,
        default=DEFAULT_PAUSE_SECONDS,
        help="Segundos de pausa entre solicitudes (minimo 2.0)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simula filas validas sin llamadas de red ni gasto real",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verifica estructura, duplicados y permisos del CSV existente",
    )
    return parser.parse_args(argv)


def main(
    argv: Optional[Sequence[str]] = None,
    transport: TransportFn = _default_transport,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> int:
    args = parse_args(argv)
    out_path = Path(args.out)
    if args.dry_run and not args.check:
        out_path = out_path.with_suffix(".dryrun.csv")

    if args.check:
        try:
            report = check_csv_file(out_path)
            print(json.dumps(report, ensure_ascii=False))
            return 0 if report["ok"] else 1
        except Exception as exc:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
            return 1

    region = (args.region or "").strip().upper()
    if not region:
        print(
            json.dumps(
                {"ok": False, "error": "Falta --region (o variable GARENA_REGION)"},
                ensure_ascii=False,
            )
        )
        return 2

    allowed = allowed_regions()
    if region not in allowed:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": f"region no soportada: {region}",
                    "regiones": sorted(allowed),
                },
                ensure_ascii=False,
            )
        )
        return 2

    if args.cantidad < 1:
        print(json.dumps({"ok": False, "error": "--cantidad debe ser >= 1"}, ensure_ascii=False))
        return 2

    pausa = max(float(args.pausa), MIN_PAUSE_SECONDS)
    client_secret = os.environ.get("GARENA_CLIENT_SECRET", "").strip()
    if not args.dry_run and not client_secret:
        print(
            json.dumps(
                {"ok": False, "error": "Falta GARENA_CLIENT_SECRET en el entorno"},
                ensure_ascii=False,
            )
        )
        return 2

    client_id = os.environ.get("GARENA_CLIENT_ID", DEFAULT_CLIENT_ID).strip() or DEFAULT_CLIENT_ID
    register_url = os.environ.get("GARENA_GUEST_REGISTER_URL", DEFAULT_REGISTER_URL).strip()
    grant_url = os.environ.get("GARENA_GUEST_GRANT_URL", DEFAULT_GRANT_URL).strip()
    user_agent = os.environ.get("GARENA_USER_AGENT", DEFAULT_USER_AGENT).strip()

    existing_uids = load_existing_uids(out_path)
    created_rows: List[Dict[str, str]] = []
    skipped_dups = 0

    for idx in range(args.cantidad):
        if idx > 0:
            sleep_fn(pausa)
        try:
            row = provision_one(
                region=region,
                lote=args.lote,
                nota=args.nota,
                client_id=client_id,
                client_secret=client_secret,
                register_url=register_url,
                grant_url=grant_url,
                user_agent=user_agent,
                transport=transport,
                dry_run=args.dry_run,
            )
        except Exception as exc:
            if created_rows:
                append_rows_secure(out_path, created_rows)
            print(
                json.dumps(
                    {
                        "ok": False,
                        "creados": len(created_rows),
                        "error": str(exc),
                    },
                    ensure_ascii=False,
                )
            )
            return 1

        if row["uid"] in existing_uids:
            skipped_dups += 1
            continue

        existing_uids.add(row["uid"])
        created_rows.append(row)

    if created_rows:
        append_rows_secure(out_path, created_rows)

    print(
        json.dumps(
            {
                "ok": True,
                "archivo": str(out_path),
                "creados": len(created_rows),
                "duplicados_omitidos": skipped_dups,
                "region": region,
                "dry_run": bool(args.dry_run),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
