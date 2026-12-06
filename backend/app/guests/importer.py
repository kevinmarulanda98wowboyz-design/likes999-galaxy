"""T-07 — importador CSV del pool de guests (``tools/import_guests.py``).

Columnas exactas del CSV::

    uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota

Todas obligatorias menos ``nota``. Reglas:

* ``uid`` unico en el archivo **y** en la base: un duplicado **aborta el
  archivo entero** (no se inserta nada).
* ``region`` debe estar en la lista blanca (``LIKES999_GUEST_REGIONS``, por
  defecto ``BR,SG,IND,US,NA``). Una region fuera de la lista se rechaza.
* ``huella`` repetida en el mismo lote: **aviso**, se importa igual.
* Tokens cifrados AES-GCM con ``GUEST_TOKEN_KEY``; sin clave **falla cerrado**.
* Se inserta ``state='libre'`` y ``cooldown_until = ahora + 24 h``.
* Una sola transaccion: o entran todas las filas validas, o ninguna.
* ``--dry-run`` valida y cuenta sin escribir.

``--force`` permite reimportar un uid que ya existe **solo si esta ``quemada``**
(token nuevo para un guest muerto). Cualquier otro choque de uid aborta.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import os
from pathlib import Path

from . import crypto, store
from .pool import pool_health

COLUMNS = (
    "uid",
    "region",
    "access_token",
    "refresh_token",
    "huella",
    "dispositivo",
    "creado_en",
    "lote",
    "nota",
)
REQUIRED = tuple(column for column in COLUMNS if column != "nota")

#: Regiones por defecto del pool. Se amplian con ``LIKES999_GUEST_REGIONS``.
DEFAULT_REGIONS = ("BR", "SG", "IND", "US", "NA")


class ImportAbort(RuntimeError):
    """Aborta el archivo entero: nada se inserta."""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


def allowed_regions() -> frozenset[str]:
    raw = os.environ.get("LIKES999_GUEST_REGIONS", "")
    values = [item.strip().upper() for item in raw.split(",") if item.strip()]
    return frozenset(values or DEFAULT_REGIONS)


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _parse_created(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ValueError("creado_en vacio")
    parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("creado_en sin zona horaria")
    return parsed.astimezone(dt.timezone.utc).isoformat()


def _read_rows(text: str) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(text))
    header = tuple(reader.fieldnames or ())
    if set(header) != set(COLUMNS) or len(header) != len(COLUMNS):
        raise ImportAbort(
            "columnas",
            f"cabecera exacta requerida: {','.join(COLUMNS)} (recibida: {','.join(header)})",
        )
    rows: list[dict[str, str]] = []
    for raw in reader:
        if not any(str(value or "").strip() for value in raw.values()):
            continue
        rows.append({key: str(raw.get(key) or "").strip() for key in COLUMNS})
    if not rows:
        raise ImportAbort("vacio", "el CSV no tiene filas")
    return rows


def _validate(row: dict[str, str], regions: frozenset[str]) -> list[str]:
    problems: list[str] = []
    if not row["uid"].isdigit():
        problems.append("uid_no_numerico")
    if row["region"].upper() not in regions:
        problems.append(f"region_no_permitida:{row['region'] or '(vacia)'}")
    for field in ("access_token", "refresh_token", "huella", "dispositivo"):
        if not row[field]:
            problems.append(f"{field}_vacio")
    try:
        _parse_created(row["creado_en"])
    except ValueError as exc:
        problems.append(f"creado_en_invalido:{exc}")
    return problems


def import_csv(
    csv_text: str,
    *,
    db_path: str | Path | None = None,
    dry_run: bool = False,
    lote: str = "",
    force: bool = False,
    now: dt.datetime | None = None,
    cooldown_hours: int = 24,
) -> dict:
    """Importa el CSV y devuelve el recuento. Lanza :class:`ImportAbort`."""
    rows = _read_rows(csv_text)
    if lote:
        labelled = [row for row in rows if row["lote"]]
        if labelled:
            rows = [row for row in rows if row["lote"] == lote]
            if not rows:
                raise ImportAbort("lote", f"ninguna fila con lote={lote!r}")
        else:
            for row in rows:
                row["lote"] = lote

    # uid unico en el archivo: un duplicado aborta todo.
    seen: set[str] = set()
    for row in rows:
        if row["uid"] in seen:
            raise ImportAbort("uid_duplicado", f"uid {row['uid']} repetido en el archivo")
        seen.add(row["uid"])

    # La clave se comprueba antes de tocar la base: sin clave, fail-closed.
    crypto.key()

    regions = allowed_regions()
    accepted: list[dict[str, str]] = []
    rejected: list[dict] = []
    warned = 0
    huellas: dict[str, set[str]] = {}
    for row in rows:
        problems = _validate(row, regions)
        if problems:
            rejected.append({"uid": row["uid"], "problems": problems})
            continue
        batch = row["lote"]
        huella = row["huella"]
        if huella in huellas.setdefault(batch, set()):
            warned += 1
        huellas[batch].add(huella)
        accepted.append(row)

    conn = None
    try:
        if dry_run:
            try:
                conn = store.connect(db_path, create=False)
            except FileNotFoundError:
                conn = None
        else:
            conn = store.connect(db_path, create=True)
            store.ensure_schema(conn)

        if conn is not None:
            for row in accepted:
                state = store.state_of(conn, row["uid"])
                if state is None:
                    continue
                if force and state == "quemada":
                    continue
                raise ImportAbort(
                    "uid_en_base",
                    f"uid {row['uid']} ya existe con state={state} (usa --force solo para quemada)",
                )

        moment = (now or _utcnow()).astimezone(dt.timezone.utc)
        cooldown = (moment + dt.timedelta(hours=int(cooldown_hours))).isoformat()
        if not dry_run:
            conn.execute("BEGIN IMMEDIATE")
            try:
                for row in accepted:
                    access_blob, version = crypto.encrypt(row["access_token"])
                    refresh_blob, _ = crypto.encrypt(row["refresh_token"], version=version)
                    guest = store.GuestRow(
                        uid=row["uid"],
                        region=row["region"].upper(),
                        access_token_cifrado=access_blob,
                        refresh_token_cifrado=refresh_blob,
                        key_version=version,
                        creado_en=_parse_created(row["creado_en"]),
                        state="libre",
                        cooldown_until=cooldown,
                    )
                    if store.state_of(conn, row["uid"]) == "quemada":
                        store.replace_guest(conn, guest)
                    else:
                        store.insert_guest(conn, guest)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
    finally:
        if conn is not None:
            conn.close()

    health = pool_health(now=moment, path=db_path)
    return {
        "insertadas": 0 if dry_run else len(accepted),
        "avisadas": warned,
        "rechazadas": len(rejected),
        "techo_real": health.techo_real,
        "dry_run": dry_run,
        "rechazos": rejected,
    }
