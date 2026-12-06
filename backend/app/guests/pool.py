"""Guest pool — health and capacity ceiling (T-02b / T-05).

``pool_health()`` is **read-only**: it never creates the database, never seeds
and never repairs. A missing ``guests.db`` means "no guests yet", which is an
honest zero, not an error. The write side lives in :mod:`app.guests.store`.
"""

from __future__ import annotations

import datetime as dt
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

#: Estados vivos: pueden llegar a entregar. ``quemada`` ya no.
LIVE_STATES = ("libre", "ocupada", "durmiendo")
BURNED_STATE = "quemada"


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def guests_db_path() -> Path:
    """Ruta de ``guests.db``. Configurable para pruebas y para el VPS."""
    override = os.environ.get("LIKES999_GUESTS_DB", "").strip()
    if override:
        return Path(override)
    from ..config import settings

    home = str(getattr(settings, "state_home", "") or "").strip() or "."
    return Path(home) / "guests.db"


#: Likes por guest y dia con el cooldown de 6 h (24 / 6).
LIKES_PER_GUEST_DAY = 4


@dataclass(frozen=True)
class PoolHealth:
    """Hechos del pool.

    ``techo_real`` (T-13) cuenta solo guests **reclamables ahora**: ``libre`` y
    con el cooldown vencido. ``ocupada`` y ``durmiendo`` no pueden entregar en
    este instante y van en ``no_reclamables``. ``techo_dia`` aplica el factor
    del cooldown (4 likes por guest y dia) y es lo que se publica.
    """

    vivas: int = 0
    libres: int = 0
    ocupadas: int = 0
    durmiendo: int = 0
    quemadas_7d: int = 0
    reclamables: int = 0

    @property
    def techo_real(self) -> int:
        """Guests que un claim elegiria ahora mismo."""
        return int(self.reclamables)

    @property
    def no_reclamables(self) -> int:
        return max(0, int(self.vivas) - int(self.reclamables))

    @property
    def techo_dia(self) -> int:
        return int(self.reclamables) * LIKES_PER_GUEST_DAY

    def to_dict(self) -> dict:
        return {
            "vivas": self.vivas,
            "libres": self.libres,
            "ocupadas": self.ocupadas,
            "durmiendo": self.durmiendo,
            "quemadas_7d": self.quemadas_7d,
            "reclamables": self.reclamables,
            "no_reclamables": self.no_reclamables,
            "techo_real": self.techo_real,
            "techo_dia": self.techo_dia,
        }


def pool_health(*, now: dt.datetime | None = None, path: str | Path | None = None) -> PoolHealth:
    """Cuenta el pool sin escribir nada. Sin base → todo a cero."""
    db_path = Path(path) if path else guests_db_path()
    if not db_path.exists():
        return PoolHealth()
    moment = now or _utcnow()
    cutoff = (moment - dt.timedelta(days=7)).isoformat()
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5.0)
    except sqlite3.Error:
        return PoolHealth()
    try:
        rows = conn.execute(
            "SELECT state, COUNT(*) FROM guest GROUP BY state"
        ).fetchall()
        burned = conn.execute(
            "SELECT COUNT(*) FROM guest WHERE state=? AND last_used_at>=?",
            (BURNED_STATE, cutoff),
        ).fetchone()
    except sqlite3.Error:
        # Sin tabla todavía: el pool no existe. Cero, no excepción.
        return PoolHealth()
    finally:
        conn.close()
    counts = {str(state): int(total) for state, total in rows}
    libres = counts.get("libre", 0)
    ocupadas = counts.get("ocupada", 0)
    durmiendo = counts.get("durmiendo", 0)
    return PoolHealth(
        vivas=libres + ocupadas + durmiendo,
        libres=libres,
        ocupadas=ocupadas,
        durmiendo=durmiendo,
        quemadas_7d=int(burned[0] if burned else 0),
        reclamables=_count_reclamables(db_path, moment),
    )


def _count_reclamables(db_path: Path, moment: dt.datetime) -> int:
    """Guests ``libre`` con cooldown vencido. Lectura pura, sin crear nada."""
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5.0)
    except sqlite3.Error:
        return 0
    try:
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM guest WHERE state='libre'"
                " AND (cooldown_until='' OR cooldown_until<=?)"
                # T-27: sin region conocida no se puede elegir un guest: no
                # cuenta como reclamable hasta que resolve_identity la rellene.
                " AND region != ''",
                (moment.astimezone(dt.timezone.utc).isoformat(),),
            ).fetchone()
        except sqlite3.OperationalError:
            # Tabla artesanal sin ``cooldown_until``: un ``libre`` cuenta como
            # reclamable, pero sigue exigiendo region conocida (T-27).
            try:
                row = conn.execute(
                    "SELECT COUNT(*) FROM guest WHERE state='libre' AND region != ''"
                ).fetchone()
            except sqlite3.OperationalError:
                # Sin columna ``region`` no hay region conocida que probar.
                return 0
        return int(row[0] if row else 0)
    except sqlite3.Error:
        return 0
    finally:
        conn.close()


__all__ = [
    "BURNED_STATE",
    "LIKES_PER_GUEST_DAY",
    "LIVE_STATES",
    "PoolHealth",
    "guests_db_path",
    "pool_health",
]
