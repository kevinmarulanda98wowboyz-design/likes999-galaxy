"""M64 — Cooldown de 24 horas por UID, atomico.

Tabla compatible con el esquema pedido::

    target_cooldowns(target_uid TEXT PRIMARY KEY, last_interaction TEXT NOT NULL)

SQLite no tiene ``TIMESTAMP WITH TIME ZONE``. Se almacena **ISO-8601 en UTC con
sufijo ``+00:00``**, que ordena lexicograficamente igual que cronologicamente
mientras todos los valores sean UTC con el mismo desplazamiento. Se normaliza
siempre a UTC antes de escribir y antes de comparar; una fecha sin zona se
rechaza en lugar de asumirse.

Atomicidad
----------
El chequeo y la actualizacion forman **una sola** seccion critica:
``BEGIN IMMEDIATE`` toma el bloqueo de escritura *antes* de leer, de modo que dos
conexiones (o dos procesos) no pueden leer ambas "libre" y escribir ambas. Si el
bloqueo esta ocupado, se reintenta dentro de ``busy_timeout`` y, si aun asi
falla, se devuelve un error estructurado en vez de un resultado ambiguo.

Honestidad
----------
El cooldown es una proteccion **nuestra** contra solicitudes duplicadas. No es
garantia de que una plataforma externa no sancione una cuenta, y el mensaje de
error no lo sugiere.
"""

from __future__ import annotations

import datetime as dt
import sqlite3
from dataclasses import dataclass
from pathlib import Path

#: Duracion por defecto del cooldown.
DEFAULT_COOLDOWN_SECONDS = 24 * 60 * 60

#: Codigo de error estable para el consumidor HTTP.
CODE_COOLDOWN_ACTIVE = "TARGET_COOLDOWN_ACTIVE"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS target_cooldowns (
    target_uid       TEXT PRIMARY KEY,
    last_interaction TEXT NOT NULL
);
"""


class CooldownError(Exception):
    """Error de uso del cooldown."""


class CooldownBusyError(CooldownError):
    """El bloqueo de escritura de SQLite no se pudo tomar a tiempo."""


@dataclass(frozen=True)
class CooldownDecision:
    """Resultado de intentar adquirir el cooldown para un UID."""

    uid: str
    acquired: bool
    remaining_seconds: int = 0
    last_interaction: str = ""
    code: str = ""
    message: str = ""

    def to_dict(self) -> dict:
        return {
            "uid": self.uid,
            "acquired": self.acquired,
            "remaining_seconds": self.remaining_seconds,
            "last_interaction": self.last_interaction,
            "code": self.code,
            "message": self.message,
        }


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def normalise_utc(moment: dt.datetime) -> dt.datetime:
    """Fuerza UTC. Una fecha sin zona es un error, no se asume nada."""
    if moment.tzinfo is None:
        raise CooldownError("la fecha debe incluir zona horaria (UTC)")
    return moment.astimezone(dt.timezone.utc)


def format_stamp(moment: dt.datetime) -> str:
    """ISO-8601 UTC con ``+00:00``, comparable lexicograficamente."""
    return normalise_utc(moment).isoformat()


def parse_stamp(raw: str) -> dt.datetime:
    """Lee un sello ISO-8601. Exige zona horaria."""
    try:
        parsed = dt.datetime.fromisoformat(raw)
    except ValueError as exc:
        raise CooldownError(f"sello de fecha invalido: {raw!r}") from exc
    return normalise_utc(parsed)


class TargetCooldown:
    """Cooldown por UID en su propio archivo SQLite (WAL).

    Se usa un archivo propio (como :mod:`app.task_queue`) para que la seccion
    critica de 24 h no compita con las transacciones de solicitudes.
    """

    def __init__(
        self,
        db_path: str | Path,
        *,
        cooldown_seconds: int = DEFAULT_COOLDOWN_SECONDS,
        busy_timeout_ms: int = 10_000,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.cooldown_seconds = max(0, int(cooldown_seconds))
        self.busy_timeout_ms = max(1, int(busy_timeout_ms))
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, isolation_level=None, timeout=self.busy_timeout_ms / 1000.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(f"PRAGMA busy_timeout={self.busy_timeout_ms}")
        return conn

    def peek(self, uid: str) -> CooldownDecision:
        """Solo lectura: informa el estado sin adquirir el cooldown."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT last_interaction FROM target_cooldowns WHERE target_uid = ?",
                (uid,),
            ).fetchone()
        if row is None:
            return CooldownDecision(uid=uid, acquired=True)
        return self._evaluate(uid, row["last_interaction"], _utcnow())

    def acquire(self, uid: str, *, now: dt.datetime | None = None) -> CooldownDecision:
        """Intenta adquirir el cooldown de forma **atomica**.

        Si el UID esta libre (o el cooldown expiro), escribe el nuevo sello y
        devuelve ``acquired=True``. Si esta activo, devuelve ``acquired=False``
        con el tiempo restante y el codigo estable. Dos llamadas concurrentes
        para el mismo UID: solo una adquiere.
        """
        moment = normalise_utc(now or _utcnow())
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT last_interaction FROM target_cooldowns WHERE target_uid = ?",
                (uid,),
            ).fetchone()

            if row is not None:
                decision = self._evaluate(uid, row["last_interaction"], moment)
                if not decision.acquired:
                    conn.execute("ROLLBACK")
                    return decision

            conn.execute(
                """INSERT INTO target_cooldowns (target_uid, last_interaction)
                   VALUES (?, ?)
                   ON CONFLICT(target_uid) DO UPDATE SET last_interaction = excluded.last_interaction""",
                (uid, format_stamp(moment)),
            )
            conn.execute("COMMIT")
            return CooldownDecision(
                uid=uid, acquired=True, last_interaction=format_stamp(moment)
            )
        except sqlite3.OperationalError as exc:
            # "database is locked" tras agotar busy_timeout: error explicito, no
            # un resultado ambiguo.
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise CooldownBusyError(
                f"no se pudo adquirir el bloqueo de escritura para {uid}: {exc}"
            ) from exc
        finally:
            conn.close()

    def release(self, uid: str) -> bool:
        """Borra el cooldown de un UID (uso administrativo)."""
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM target_cooldowns WHERE target_uid = ?", (uid,)
            )
            return cur.rowcount > 0

    def _evaluate(self, uid: str, last_raw: str, moment: dt.datetime) -> CooldownDecision:
        last = parse_stamp(last_raw)
        elapsed = (moment - last).total_seconds()
        remaining = int(self.cooldown_seconds - elapsed)
        if remaining > 0:
            return CooldownDecision(
                uid=uid,
                acquired=False,
                remaining_seconds=remaining,
                last_interaction=last_raw,
                code=CODE_COOLDOWN_ACTIVE,
                message=(
                    f"Este UID ya tiene una solicitud reciente. "
                    f"Espera {remaining} segundos. "
                    "(Proteccion propia contra duplicados; no es una garantia "
                    "sobre sanciones de terceros.)"
                ),
            )
        return CooldownDecision(uid=uid, acquired=True, last_interaction=last_raw)


__all__ = [
    "CODE_COOLDOWN_ACTIVE",
    "CooldownBusyError",
    "CooldownDecision",
    "CooldownError",
    "DEFAULT_COOLDOWN_SECONDS",
    "TargetCooldown",
    "format_stamp",
    "normalise_utc",
    "parse_stamp",
]
