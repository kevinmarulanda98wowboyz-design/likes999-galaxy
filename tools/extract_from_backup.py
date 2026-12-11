#!/usr/bin/env python3
"""T-25 — extrae el token de invitado de un backup de HyperOS.

    python3 tools/extract_from_backup.py backup.zip --out guests.csv
    python3 tools/extract_from_backup.py backup.zip --allow-unknown-region

Entra un ZIP de backup de HyperOS (el que produce la copia local del teléfono)
y sale un CSV en el formato de ``tools/import_guests.py``. Solo biblioteca
estándar.

Qué busca
---------
Ficheros XML bajo ``apps/com.dti.freefire/sp/`` y ``apps/com.garena.msdk/sp/``.
Dentro, el valor de ``<string name="com.garena.msdk.guest_token">``; si esa
clave no existe, ``com.garena.msdk.token``. La preferencia es estricta: un
``token`` no se usa si hay ``guest_token``.

El valor viene escapado para XML y su contenido es JSON: se aplica
``html.unescape`` y después ``json.loads``. Se mapea
``authToken → access_token``, ``refreshToken → refresh_token``,
``openId → uid`` y el JSON **original completo** se copia a ``token_blob``
(el refresh necesita el objeto entero, no solo un campo).

Fechas
------
``caduca_en`` sale de ``expiryTimestamp`` y ``refresh_caduca_en`` de
``refresh_expiry_time``; se aceptan segundos, milisegundos o ISO-8601 y se
normalizan a UTC.

Región
------
El backup no dice la región del invitado. Se deja **vacía** y el importador la
rechaza; ``--allow-unknown-region`` permite la fila para resolverla después con
``tools/resolve_identity.py`` (T-27). Una región no se adivina.

Códigos de salida
-----------------
* ``0`` fila(s) escrita(s)
* ``2`` ZIP cifrado o corrupto
* ``3`` no hay ``sp/`` en el backup
* ``4`` token incompleto (falta authToken/refreshToken/openId)
* ``5`` hay token pero no hay región y no se pasó ``--allow-unknown-region``

Nunca se imprime un token completo: solo los 12 primeros y los 6 últimos
caracteres.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html
import json
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

SP_PREFIXES = ("apps/com.dts.freefireth/sp/", "apps/com.dti.freefire/sp/", "apps/com.garena.msdk/sp/")
GUEST_TOKEN_KEYS = ("com.garena.msdk.guest_token", "com.garena.msdk.token")

CSV_COLUMNS = (
    "uid",
    "region",
    "access_token",
    "refresh_token",
    "huella",
    "dispositivo",
    "creado_en",
    "lote",
    "nota",
    "token_blob",
    "caduca_en",
    "refresh_caduca_en",
)

EXIT_OK = 0
EXIT_CORRUPT = 2
EXIT_NO_SP = 3
EXIT_INCOMPLETE = 4
EXIT_NO_REGION = 5


class BackupError(RuntimeError):
    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def mask(token: str) -> str:
    """12 primeros + 6 últimos. Un token corto se tapa entero."""
    text = str(token or "")
    if len(text) <= 18:
        return "*" * len(text)
    return f"{text[:12]}…{text[-6:]}"


def _utc_iso(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).isoformat()


def _parse_epoch(value) -> str:
    """Segundos, milisegundos o ISO-8601 → ISO UTC. Vacío si no se entiende."""
    if value is None or value == "":
        return ""
    if isinstance(value, (int, float)):
        number = float(value)
        if number > 1e11:  # milisegundos
            number = number / 1000.0
        try:
            return _utc_iso(dt.datetime.fromtimestamp(number, tz=dt.timezone.utc))
        except (OverflowError, OSError, ValueError):
            return ""
    text = str(value).strip()
    try:
        number = float(text)
    except ValueError:
        pass
    else:
        return _parse_epoch(number)
    try:
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return ""
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return _utc_iso(parsed)


def _string_values(xml_bytes: bytes) -> dict[str, str]:
    """``{name: texto}`` de los ``<string name=...>`` del XML."""
    root = ET.fromstring(xml_bytes)
    values: dict[str, str] = {}
    for node in root.iter("string"):
        name = node.get("name")
        if not name:
            continue
        values[str(name)] = node.text or ""
    return values


def _decode_token(raw: str) -> dict:
    """``html.unescape`` + ``json.loads``. Debe ser un objeto."""
    text = html.unescape(str(raw or "")).strip()
    if not text:
        raise BackupError(EXIT_INCOMPLETE, "valor de token vacio")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise BackupError(EXIT_CORRUPT, f"token no es JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise BackupError(EXIT_CORRUPT, "token no es un objeto JSON")
    return data


def _find_tokens(archive: zipfile.ZipFile) -> list[dict]:
    """Lee los XML de ``sp/`` y devuelve los tokens encontrados, en orden."""
    names = [
        name
        for name in archive.namelist()
        if name.startswith(SP_PREFIXES) and name.lower().endswith(".xml")
    ]
    if not names:
        raise BackupError(EXIT_NO_SP, "el backup no tiene apps/.../sp/*.xml")

    found: list[dict] = []
    seen: set[str] = set()
    for name in names:
        try:
            raw = archive.read(name)
        except (RuntimeError, zipfile.BadZipFile, OSError) as exc:
            # RuntimeError es lo que lanza zipfile con una entrada cifrada.
            raise BackupError(EXIT_CORRUPT, f"no se pudo leer {name}: {exc}") from exc
        try:
            values = _string_values(raw)
        except ET.ParseError as exc:
            raise BackupError(EXIT_CORRUPT, f"XML ilegible en {name}: {exc}") from exc
        key = next((k for k in GUEST_TOKEN_KEYS if values.get(k)), "")
        if not key:
            continue
        payload = _decode_token(values[key])
        open_id = str(payload.get("openId") or "").strip()
        access = str(payload.get("authToken") or "").strip()
        refresh = str(payload.get("refreshToken") or "").strip()
        missing = [
            label
            for label, value in (("authToken", access), ("refreshToken", refresh), ("openId", open_id))
            if not value
        ]
        if missing:
            raise BackupError(
                EXIT_INCOMPLETE, f"token incompleto en {name}: falta {', '.join(missing)}"
            )
        if open_id in seen:
            continue
        seen.add(open_id)
        found.append(
            {
                "source": name,
                "key": key,
                "payload": payload,
                "uid": open_id,
                "access_token": access,
                "refresh_token": refresh,
            }
        )
    return found


def build_rows(tokens: list[dict], *, region: str, lote: str, now: dt.datetime) -> list[dict]:
    rows: list[dict] = []
    for token in tokens:
        payload = token["payload"]
        rows.append(
            {
                "uid": token["uid"],
                "region": region,
                "access_token": token["access_token"],
                "refresh_token": token["refresh_token"],
                # La huella se deriva del openId: el backup no trae un id de
                # dispositivo fiable y no se inventa uno.
                "huella": hashlib.sha256(f"hyperos:{token['uid']}".encode()).hexdigest()[:16],
                "dispositivo": "hyperos-backup",
                "creado_en": _utc_iso(now),
                "lote": lote,
                # T-48: un backup guarda tokens, nunca la contraseña. Que la
                # fila salga sin ella es lo esperado, no un fallo.
                "nota": f"T-25 {token['key']}; sin_password",
                "token_blob": json.dumps(payload, ensure_ascii=False, sort_keys=True),
                "caduca_en": _parse_epoch(payload.get("expiryTimestamp")),
                "refresh_caduca_en": _parse_epoch(payload.get("refresh_expiry_time")),
            }
        )
    return rows


def extract(
    backup: Path,
    *,
    allow_unknown_region: bool = False,
    lote: str = "hyperos-backup",
    now: dt.datetime | None = None,
) -> list[dict]:
    moment = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    try:
        archive = zipfile.ZipFile(backup)
    except (zipfile.BadZipFile, OSError) as exc:
        raise BackupError(EXIT_CORRUPT, f"ZIP ilegible: {exc}") from exc
    with archive:
        tokens = _find_tokens(archive)
    if not tokens:
        raise BackupError(EXIT_INCOMPLETE, "no hay token de invitado en sp/")
    region = ""
    if not region and not allow_unknown_region:
        raise BackupError(
            EXIT_NO_REGION,
            "el backup no dice la region; usa --allow-unknown-region y "
            "resuelvela despues con tools/resolve_identity.py",
        )
    return build_rows(tokens, region=region, lote=lote, now=moment)


def write_csv(rows: list[dict], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Token de invitado desde un backup HyperOS")
    parser.add_argument("backup", type=Path, help="ZIP del backup")
    parser.add_argument("--out", type=Path, default=Path("guests.csv"))
    parser.add_argument("--lote", default="hyperos-backup")
    parser.add_argument(
        "--allow-unknown-region",
        action="store_true",
        help="permite la fila sin region (se resuelve luego con T-27)",
    )
    parser.add_argument("--dry-run", action="store_true", help="no escribe el CSV")
    args = parser.parse_args(argv)

    started = time.time()
    try:
        rows = extract(
            args.backup,
            allow_unknown_region=args.allow_unknown_region,
            lote=args.lote,
        )
    except BackupError as exc:
        print(f"ABORTADO ({exc.code}): {exc.message}", file=sys.stderr)
        return exc.code

    for row in rows:
        print(
            f"{row['uid']} · {row['nota']} · region={row['region'] or '(vacia)'} · "
            f"access={mask(row['access_token'])} · refresh={mask(row['refresh_token'])} · "
            f"caduca={row['caduca_en'] or '(sin fecha)'} · "
            f"refresh_caduca={row['refresh_caduca_en'] or '(sin fecha)'}"
        )
    if not args.dry_run:
        write_csv(rows, args.out)
        print(f"escrito: {args.out} ({len(rows)} fila(s)) en {time.time() - started:.2f}s")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
