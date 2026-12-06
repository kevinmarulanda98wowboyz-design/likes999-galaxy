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
import json
import os
import re
from pathlib import Path

from . import crypto, store
from .pool import MAX_LIKES_PER_GUEST_DAY, pool_health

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
#: T-26: columnas opcionales. ``token_blob`` es el JSON original de la captura
#: (T-25); las dos fechas son la caducidad del access y del refresh.
OPTIONAL_COLUMNS = (
    "token_blob",
    "caduca_en",
    "refresh_caduca_en",
    # T-43: procedencia y referencia de login del voluntario (se cifra).
    "origen",
    "login_ref",
    # T-48: contraseña del invitado (modo `credencial`). Se cifra.
    "password",
    # T-50: techo medido por cuenta (T-42). 0 o vacio = sin dato.
    "likes_dia",
)
ORIGENES = ("propio", "voluntario", "api")
REQUIRED = tuple(column for column in COLUMNS if column != "nota")

#: Regiones por defecto del pool. Se amplian con ``LIKES999_GUEST_REGIONS``.
DEFAULT_REGIONS = ("BR", "SG", "IND", "US", "NA", "SAC")

#: ``openId`` de Garena: hexadecimal en la captura real (T-25), pero se admite
#: cualquier identificador alfanumerico sin separadores.
_UID_RE = re.compile(r"[A-Za-z0-9_-]{8,64}")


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
    allowed = set(COLUMNS) | set(OPTIONAL_COLUMNS)
    if not set(COLUMNS).issubset(set(header)) or not set(header).issubset(allowed):
        raise ImportAbort(
            "columnas",
            f"cabecera requerida: {','.join(COLUMNS)} "
            f"(opcionales: {','.join(OPTIONAL_COLUMNS)}; recibida: {','.join(header)})",
        )
    fields = tuple(COLUMNS) + tuple(name for name in OPTIONAL_COLUMNS if name in header)
    rows: list[dict[str, str]] = []
    for raw in reader:
        if not any(str(value or "").strip() for value in raw.values()):
            continue
        rows.append({key: str(raw.get(key) or "").strip() for key in fields})
    if not rows:
        raise ImportAbort("vacio", "el CSV no tiene filas")
    return rows


def _blob_for(row: dict[str, str]) -> tuple[str, bool]:
    """JSON para el refresh. Si el CSV trae ``token_blob`` se usa tal cual.

    Sin blob se reconstruye con los tres campos que el pool conoce y se marca
    ``blob_reconstruido``: no se finge que es la captura original.
    """
    original = str(row.get("token_blob") or "").strip()
    if original:
        try:
            parsed = json.loads(original)
        except ValueError as exc:
            raise ImportAbort("token_blob", f"token_blob no es JSON: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ImportAbort("token_blob", "token_blob debe ser un objeto JSON")
        return json.dumps(parsed, ensure_ascii=False, sort_keys=True), False
    rebuilt = {
        "authToken": row["access_token"],
        "refreshToken": row["refresh_token"],
        "openId": row["uid"],
    }
    return json.dumps(rebuilt, ensure_ascii=False, sort_keys=True), True


def _validate(
    row: dict[str, str], regions: frozenset[str], *, allow_unknown_region: bool = False
) -> list[str]:
    problems: list[str] = []
    # T-26: la identidad del invitado es su ``openId``, que en la captura real
    # es hexadecimal (no numerico). El UID numerico del juego es otro dato y lo
    # resuelve T-27 desde el perfil; aqui solo se exige un identificador seguro.
    if not _UID_RE.match(row["uid"]):
        problems.append("uid_invalido")
    if row["region"]:
        if row["region"].upper() not in regions:
            problems.append(f"region_no_permitida:{row['region']}")
    elif not allow_unknown_region:
        problems.append("region_no_permitida:(vacia)")
    if row.get("origen") and row["origen"] not in ORIGENES:
        problems.append(f"origen_invalido:{row['origen']}")
    raw_dia = str(row.get("likes_dia") or "").strip()
    if raw_dia:
        try:
            value = int(raw_dia)
        except ValueError:
            problems.append(f"likes_dia_invalido:{raw_dia}")
        else:
            if value < 0 or value > MAX_LIKES_PER_GUEST_DAY:
                problems.append(f"likes_dia_invalido:{raw_dia}")
    if len(str(row.get("password") or "")) > 256:
        problems.append("password_demasiado_larga")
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
    allow_unknown_region: bool = False,
    origen: str = "propio",
    password: str = "",
    likes_dia: int = 0,
) -> dict:
    """Importa el CSV y devuelve el recuento. Lanza :class:`ImportAbort`."""
    default_origen = str(origen or "propio").strip().lower()
    if default_origen not in ORIGENES:
        raise ImportAbort("origen", f"origen invalido: {default_origen}")
    default_password = str(password or "")
    if len(default_password) > 256:
        raise ImportAbort("password", "password demasiado larga")
    try:
        default_dia = int(likes_dia or 0)
    except (TypeError, ValueError):
        raise ImportAbort("likes_dia", "likes_dia debe ser un numero") from None
    if default_dia < 0 or default_dia > MAX_LIKES_PER_GUEST_DAY:
        raise ImportAbort("likes_dia", "likes_dia fuera de rango")
    rows = _read_rows(csv_text)
    for row in rows:
        row["origen"] = row.get("origen", "") or default_origen
        row["password"] = row.get("password", "") or default_password
        if not str(row.get("likes_dia") or "").strip() and default_dia:
            row["likes_dia"] = str(default_dia)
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
        problems = _validate(row, regions, allow_unknown_region=allow_unknown_region)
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
                    blob, reconstruido = _blob_for(row)
                    blob_blob, _ = crypto.encrypt(blob, version=version)
                    login_ref = str(row.get("login_ref") or "").strip()
                    login_blob = (
                        crypto.encrypt(login_ref, version=version)[0] if login_ref else ""
                    )
                    guest_password = str(row.get("password") or "")
                    password_blob = (
                        crypto.encrypt(guest_password, version=version)[0]
                        if guest_password
                        else ""
                    )
                    guest = store.GuestRow(
                        uid=row["uid"],
                        region=row["region"].upper(),
                        access_token_cifrado=access_blob,
                        refresh_token_cifrado=refresh_blob,
                        key_version=version,
                        creado_en=_parse_created(row["creado_en"]),
                        state="libre",
                        cooldown_until=cooldown,
                        token_blob_cifrado=blob_blob,
                        caduca_en=row.get("caduca_en", ""),
                        refresh_caduca_en=row.get("refresh_caduca_en", ""),
                        blob_reconstruido=reconstruido,
                        origen=row.get("origen") or default_origen,
                        login_ref_cifrado=login_blob,
                        guest_password=password_blob,
                        likes_dia=int(str(row.get("likes_dia") or "0").strip() or 0),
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
    # T-63: un CSV puede mezclar origenes; se informa el recuento real, no el
    # valor por defecto. ``origen`` se conserva por compatibilidad.
    origenes: dict[str, int] = {}
    for row in accepted:
        key = str(row.get("origen") or default_origen)
        origenes[key] = origenes.get(key, 0) + 1
    return {
        "origen": default_origen,
        "origenes": origenes,
        "reclamables": health.reclamables,
        "con_login_ref": sum(1 for row in accepted if str(row.get("login_ref") or "").strip()),
        # T-48: cuántas filas traen contraseña. Nunca el valor.
        "con_password": sum(1 for row in accepted if str(row.get("password") or "").strip()),
        "insertadas": 0 if dry_run else len(accepted),
        "avisadas": warned,
        "rechazadas": len(rejected),
        "techo_real": health.techo_real,
        "dry_run": dry_run,
        "rechazos": rejected,
    }
