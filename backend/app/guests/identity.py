"""T-27 — región y UID numérico del invitado, resueltos desde el perfil.

El backup solo trae el ``openId`` (hexadecimal) y ningún dato de región. Este
módulo llama al endpoint ``profile`` ya capturado, lee la región real y el UID
numérico del juego, y los escribe en la fila del guest.

Reglas duras:

* Sin endpoint ``profile`` capturado **no se toca la fila**: se informa
  ``endpoint_pendiente`` con la lista exacta de lo que falta.
* Una región que no está en la lista blanca no se escribe: no se adivina.
* ``uid`` (openId) y ``game_uid`` (numérico) son columnas distintas. El UID
  numérico nunca sustituye al ``openId``, que es la clave de la fila.
* Solo los guests con región conocida son reclamables (``pool_health``).
"""

from __future__ import annotations

import datetime as dt
from collections import deque
from pathlib import Path

from . import store
from .garena import EndpointPending, GarenaClient
from .importer import allowed_regions

REGION_KEYS = ("region", "region_code", "regionCode", "server", "zone")
GAME_UID_KEYS = ("uid", "account_id", "accountId", "player_id", "playerId", "game_uid")


class IdentityError(RuntimeError):
    """La respuesta no permite escribir una identidad con seguridad."""

    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


def _find(payload, keys: tuple[str, ...]) -> str:
    """Primer valor no vacío de ``keys`` en el árbol de diccionarios."""
    queue: deque = deque([payload])
    while queue:
        node = queue.popleft()
        if isinstance(node, dict):
            for key in keys:
                value = node.get(key)
                if isinstance(value, (str, int)) and str(value).strip():
                    return str(value).strip()
            queue.extend(node.values())
        elif isinstance(node, list):
            queue.extend(node)
    return ""


def extract_identity(payload: dict) -> tuple[str, str]:
    """``(region, game_uid)`` de la respuesta del perfil. Fail-closed."""
    if not isinstance(payload, dict):
        raise IdentityError("respuesta_invalida", "el perfil no es un objeto")
    region = _find(payload, REGION_KEYS).upper()
    if not region:
        raise IdentityError("sin_region", "el perfil no trae region")
    if region not in allowed_regions():
        raise IdentityError("region_no_permitida", f"region {region} fuera de la lista blanca")
    game_uid = _find(payload, GAME_UID_KEYS)
    if not game_uid.isdigit():
        raise IdentityError("sin_uid_numerico", "el perfil no trae un UID numerico")
    return region, game_uid


def seed_region(uid: str, region: str, *, db_path: str | Path | None = None) -> dict:
    """Siembra la región de un guest a mano (T-29, vía alternativa).

    Se usa cuando el endpoint ``profile`` exige una región sí o sí: el operador
    la aporta y queda en la fila antes de resolver. Solo se acepta una región
    de la lista blanca; nunca se inventa ni se deduce del UID.
    """
    code = str(region or "").strip().upper()
    if not code:
        raise IdentityError("sin_region", "region vacia")
    allowed = tuple(allowed_regions())
    if code not in allowed:
        return {
            "estado": "region_no_permitida",
            "uid": str(uid),
            "region": code,
            "permitidas": list(allowed),
        }
    conn = store.connect(db_path, create=False)
    try:
        row = conn.execute("SELECT region FROM guest WHERE uid=?", (str(uid),)).fetchone()
        if row is None:
            return {"estado": "guest_no_encontrado", "uid": str(uid)}
        before = str(row["region"] or "")
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute("UPDATE guest SET region=? WHERE uid=?", (code, str(uid)))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        return {"estado": "sembrada", "uid": str(uid), "region": code, "antes": before}
    finally:
        conn.close()


def resolve(
    uid: str,
    *,
    db_path: str | Path | None = None,
    client: GarenaClient | None = None,
    now: dt.datetime | None = None,
) -> dict:
    """Resuelve y escribe región + UID numérico. Nunca inventa nada."""
    conn = store.connect(db_path, create=False)
    try:
        row = conn.execute(
            "SELECT uid, region, game_uid FROM guest WHERE uid=?", (str(uid),)
        ).fetchone()
        if row is None:
            return {"estado": "guest_no_encontrado", "uid": str(uid)}

        client = client or GarenaClient()
        row_region = str(row["region"] or "").strip()
        try:
            # Sin región en la fila el perfil es la única fuente: el marcador
            # ``{region}`` se deja literal en la petición (T-29) en vez de
            # mandar un parámetro vacío que el servidor rechazaría sin motivo.
            response = client.read_profile(
                str(uid), row_region, keep_unfilled_region=not row_region
            )
        except EndpointPending as exc:
            return {
                "estado": "endpoint_pendiente",
                "uid": str(uid),
                "faltan": list(exc.missing),
                "endpoint": "profile",
            }
        except Exception as exc:  # red, 4xx/5xx: la fila no se toca
            return {
                "estado": "error",
                "uid": str(uid),
                "motivo": type(exc).__name__,
                "detalle": str(exc)[:200],
            }

        try:
            region, game_uid = extract_identity(getattr(response, "data", {}) or {})
        except IdentityError as exc:
            return {"estado": "sin_datos", "uid": str(uid), "motivo": exc.code, "detalle": exc.message}

        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                "UPDATE guest SET region=?, game_uid=? WHERE uid=?",
                (region, game_uid, str(uid)),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        return {
            "estado": "resuelto",
            "uid": str(uid),
            "region": region,
            "game_uid": game_uid,
            "antes": {"region": str(row["region"] or ""), "game_uid": str(row["game_uid"] or "")},
            "resuelto_en": (now or dt.datetime.now(dt.timezone.utc)).isoformat(),
        }
    finally:
        conn.close()


__all__ = [
    "GAME_UID_KEYS",
    "IdentityError",
    "REGION_KEYS",
    "extract_identity",
    "resolve",
    "seed_region",
]
