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


@dataclass(frozen=True)
class RegionCapacity:
    """Capacidad de una región para un target concreto (T-30)."""

    vivos: int = 0
    frescos: int = 0
    reclamables: int = 0
    pedidos: int = 0

    def to_dict(self) -> dict:
        return {
            "vivos": self.vivos,
            "frescos": self.frescos,
            "reclamables": self.reclamables,
            "pedidos": self.pedidos,
        }


def _readonly(db_path: Path) -> sqlite3.Connection | None:
    if not db_path.exists():
        return None
    try:
        return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5.0)
    except sqlite3.Error:
        return None


_TABLES = frozenset({"guest", "like_sent", "dispatch_state"})


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    if table not in _TABLES:
        return set()
    try:
        return {str(row[1]) for row in conn.execute(f"PRAGMA table_info({table})")}
    except sqlite3.Error:
        return set()


def agotamiento(
    target_uid: object,
    *,
    n: int | None = None,
    now: dt.datetime | None = None,
    path: str | Path | None = None,
) -> dict:
    """Cuántas cuentas frescas quedan por región y cuántos pedidos de ``n`` caben.

    Solo lectura y siempre un hecho medido: ``frescos`` son guests vivos que no
    han likeado a ``target_uid``; ``reclamables`` exige además estar ``libre``
    con el cooldown vencido. ``pedidos = reclamables // n``. Sin pool, o con un
    pool sin región conocida, todo es cero y la frase lo dice: nunca se
    presenta una capacidad estimada como disponible.
    """
    target = str(target_uid or "").strip()
    size = int(n) if n is not None else _default_request_size()
    if size <= 0:
        size = 0
    db_path = Path(path) if path else guests_db_path()
    moment = now or _utcnow()
    counts: dict[str, list[int]] = {}

    conn = _readonly(db_path)
    if conn is not None:
        try:
            columns = _columns(conn, "guest")
            if "region" in columns:
                liked: set[str] = set()
                if target and _columns(conn, "like_sent"):
                    liked = {
                        str(row[0])
                        for row in conn.execute(
                            "SELECT guest_uid FROM like_sent WHERE target_uid=?",
                            (target,),
                        )
                    }
                has_cooldown = "cooldown_until" in columns
                now_iso = moment.astimezone(dt.timezone.utc).isoformat()
                rows = conn.execute(
                    "SELECT uid, region, state, cooldown_until FROM guest"
                    " WHERE state IN ('libre','ocupada','durmiendo')"
                ).fetchall()
                for uid, region, state, cooldown in rows:
                    code = str(region or "").strip()
                    if not code:
                        continue
                    # [vivos, frescos, reclamables]
                    bucket = counts.setdefault(code, [0, 0, 0])
                    bucket[0] += 1
                    fresh = str(uid) not in liked
                    if fresh:
                        bucket[1] += 1
                    if (
                        fresh
                        and str(state) == "libre"
                        and (
                            not has_cooldown
                            or not str(cooldown or "").strip()
                            or str(cooldown) <= now_iso
                        )
                    ):
                        bucket[2] += 1
        except sqlite3.Error:
            counts = {}
        finally:
            conn.close()

    regiones = {
        code: RegionCapacity(
            vivos=values[0],
            frescos=values[1],
            reclamables=values[2],
            pedidos=(values[2] // size) if size else 0,
        )
        for code, values in sorted(counts.items())
    }

    total = sum(item.pedidos for item in regiones.values())
    return {
        "target_uid": target,
        "likes_por_pedido": size,
        "regiones": {code: item.to_dict() for code, item in sorted(regiones.items())},
        "pedidos_totales": total,
        "frase": _agotamiento_text(total, size, bool(regiones)),
    }


def _default_request_size() -> int:
    try:
        from ..config import settings

        return max(0, int(settings.send_likes))
    except Exception:
        return 0


def _agotamiento_text(total: int, size: int, hay_regiones: bool) -> str:
    if not hay_regiones:
        return (
            "El pool no tiene cuentas con region conocida: la solicitud se acepta, "
            "nunca se confirma."
        )
    if total == 0:
        return (
            f"Hoy no caben pedidos completos de {size} likes: no quedan cuentas "
            "frescas reclamables para este UID."
        )
    return (
        f"Hoy caben {total} pedido(s) de {size} likes con las cuentas frescas "
        "del pool."
    )


def canary_pair_ok(
    target_uid: object,
    *,
    now: dt.datetime | None = None,
    path: str | Path | None = None,
) -> bool:
    """True si algun guest reclamable sigue sin like al UID del canario (T-31).

    El par guest→target es permanente: cada canario quema una cuenta para su
    UID. Sin cuentas frescas el canario no puede volver a probar nada, y eso se
    avisa antes de ejecutarlo en vez de descubrirlo con un rojo.
    """
    try:
        report = agotamiento(target_uid, n=1, now=now, path=path)
    except Exception:
        return False
    return any(item["reclamables"] > 0 for item in report["regiones"].values())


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
    "RegionCapacity",
    "agotamiento",
    "canary_pair_ok",
    "guests_db_path",
    "pool_health",
]
