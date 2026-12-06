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

#: T-50: tope duro por cuenta y dia (techo real de Garena por destino).
MAX_LIKES_PER_GUEST_DAY = 100


def per_guest_ceiling(likes_dia: int = 0) -> int:
    """Techo de likes por cuenta y dia.

    ``likes_dia`` es el valor **medido** por ``tools/giver_limit_probe.py``
    (T-42). Sin dato (0) se usa el default historico de 4. Un valor medido
    mayor lo eleva: fijarlo en 4 haria inutil la medicion, que es justo lo que
    T-50 viene a conectar. El tope duro es el techo de Garena por destino.
    """
    try:
        measured = int(likes_dia)
    except (TypeError, ValueError):
        measured = 0
    if measured <= 0:
        return LIKES_PER_GUEST_DAY
    return max(1, min(measured, MAX_LIKES_PER_GUEST_DAY))

#: T-34: ventana de reutilizacion de un par guest→target, en horas.
#: ``0`` (default) = el par es permanente, como siempre.
PAIR_TTL_ENV = "LIKES999_LIKE_PAIR_TTL_HOURS"


def pair_ttl_hours(value: int | None = None) -> int:
    """Horas tras las que un par ``enviado`` puede reutilizarse (T-34).

    ``0`` es el comportamiento historico: el par no caduca nunca. Un valor
    invalido en el entorno cae a ``0`` en vez de tumbar el despacho.
    """
    if value is None:
        raw = os.environ.get(PAIR_TTL_ENV, "0").strip()
        try:
            value = int(raw)
        except (TypeError, ValueError):
            value = 0
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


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
    #: T-43: voluntarios que cerraron sesion. Ni vivos ni quemados.
    revocadas: int = 0
    voluntarios: int = 0
    #: T-50: techo medido de las cuentas reclamables (-1 = sin medicion).
    techo_dia_medido: int = -1

    @property
    def techo_real(self) -> int:
        """Guests que un claim elegiria ahora mismo."""
        return int(self.reclamables)

    @property
    def no_reclamables(self) -> int:
        return max(0, int(self.vivas) - int(self.reclamables))

    @property
    def techo_dia(self) -> int:
        if int(self.techo_dia_medido) >= 0:
            return int(self.techo_dia_medido)
        return int(self.reclamables) * LIKES_PER_GUEST_DAY

    def to_dict(self) -> dict:
        return {
            "vivas": self.vivas,
            "libres": self.libres,
            "ocupadas": self.ocupadas,
            "durmiendo": self.durmiendo,
            "quemadas_7d": self.quemadas_7d,
            "revocadas": self.revocadas,
            "voluntarios": self.voluntarios,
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
        try:  # T-43: una base anterior a la columna no rompe el informe
            revocadas = conn.execute(
                "SELECT COUNT(*) FROM guest WHERE state='revocada'"
            ).fetchone()
            voluntarios = conn.execute(
                "SELECT COUNT(*) FROM guest WHERE origen='voluntario'"
            ).fetchone()
        except sqlite3.Error:
            revocadas = voluntarios = (0,)
    except sqlite3.Error:
        # Sin tabla todavía: el pool no existe. Cero, no excepción.
        return PoolHealth()
    finally:
        conn.close()
    counts = {str(state): int(total) for state, total in rows}
    libres = counts.get("libre", 0)
    ocupadas = counts.get("ocupada", 0)
    durmiendo = counts.get("durmiendo", 0)
    reclamables, techo = _reclamable_ceiling(db_path, moment)
    return PoolHealth(
        vivas=libres + ocupadas + durmiendo,
        libres=libres,
        ocupadas=ocupadas,
        durmiendo=durmiendo,
        quemadas_7d=int(burned[0] if burned else 0),
        reclamables=reclamables,
        revocadas=int(revocadas[0] if revocadas else 0),
        voluntarios=int(voluntarios[0] if voluntarios else 0),
        techo_dia_medido=techo,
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
    ttl_hours: int | None = None,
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
                ttl = pair_ttl_hours(ttl_hours)
                if target and _columns(conn, "like_sent"):
                    if ttl > 0:
                        # T-34: un par ``enviado`` mas viejo que el TTL vuelve a
                        # contar como libre. Una reserva nunca caduca aqui.
                        cutoff = (
                            moment - dt.timedelta(hours=ttl)
                        ).astimezone(dt.timezone.utc).isoformat()
                        liked = {
                            str(row[0])
                            for row in conn.execute(
                                "SELECT guest_uid FROM like_sent WHERE target_uid=?"
                                " AND (state != 'enviado' OR sent_at > ?)",
                                (target, cutoff),
                            )
                        }
                    else:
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


def canary_cost(
    target_uid: object,
    *,
    now: dt.datetime | None = None,
    path: str | Path | None = None,
) -> dict:
    """Cuanto pool consume el canario de un UID (T-35).

    ``pares_gastados`` son filas de ``like_sent`` contra ese UID (cada canario
    quema una); ``frescos`` son las cuentas que aun pueden likearte. Con menos
    de 5 frescos el canario esta cerca de quedarse sin cuentas.
    """
    target = str(target_uid or "").strip()
    report = agotamiento(target, n=1, now=now, path=path)
    gastados = 0
    db_path = Path(path) if path else guests_db_path()
    conn = _readonly(db_path)
    if conn is not None:
        try:
            if _columns(conn, "like_sent"):
                row = conn.execute(
                    "SELECT COUNT(*) FROM like_sent WHERE target_uid=?", (target,)
                ).fetchone()
                gastados = int(row[0] or 0) if row else 0
        except sqlite3.Error:
            gastados = 0
        finally:
            conn.close()
    frescos = sum(item["frescos"] for item in report["regiones"].values())
    reclamables = sum(item["reclamables"] for item in report["regiones"].values())
    return {
        "target_uid": target,
        "pares_gastados": gastados,
        "frescos": frescos,
        "reclamables": reclamables,
        "aviso": frescos < 5,
    }


def autonomia(
    volumen_diario: object,
    *,
    now: dt.datetime | None = None,
    path: str | Path | None = None,
    ttl_hours: int | None = None,
) -> dict:
    """Dias que aguanta el pool a un volumen diario (T-36).

    Con TTL ``0`` un guest sirve una vez por target: ``dias = vivos // volumen``.
    Con TTL ``>0`` la cuenta se reutiliza tras la ventana: si las reclamables
    cubren el volumen de hoy, el pool es ``sostenible``. Sin pool no se estima:
    ``0`` dias y estado ``sin_pool``.
    """
    try:
        volumen = int(volumen_diario)
    except (TypeError, ValueError):
        volumen = 0
    if volumen <= 0:
        return {
            "volumen_diario": 0,
            "regiones": {},
            "estado": "sin_datos",
            "frase": "Sin volumen configurado no hay autonomia que calcular.",
        }
    ttl = pair_ttl_hours(ttl_hours)
    report = agotamiento("", n=volumen, now=now, path=path, ttl_hours=ttl)
    regiones: dict[str, dict] = {}
    for code, item in report["regiones"].items():
        if ttl > 0 and item["reclamables"] >= volumen:
            regiones[code] = {"dias": None, "estado": "sostenible"}
        else:
            dias = item["vivos"] // volumen
            regiones[code] = {
                "dias": dias,
                "estado": "limitado" if dias else "sin_pool",
            }
    total = min((item["dias"] for item in regiones.values() if item["dias"] is not None), default=None)
    if any(item["estado"] == "sostenible" for item in regiones.values()):
        total = None
    elif regiones:
        total = min((item["dias"] or 0) for item in regiones.values())
    if not regiones:
        total = 0
        frase = "El pool esta vacio: no hay dias que estimar."
        estado = "sin_pool"
    elif total is None:
        frase = f"El pool se sostiene a {volumen} likes/dia con TTL de {ttl} h."
        estado = "sostenible"
    elif total <= 0:
        frase = f"El pool no cubre {volumen} likes/dia: no quedan dias a este ritmo."
        estado = "sin_pool"
    else:
        frase = f"Te quedan {total} dia(s) a {volumen} likes/dia."
        estado = "limitado"
    return {
        "volumen_diario": volumen,
        "ttl_horas": ttl,
        "regiones": regiones,
        "dias": total,
        "estado": estado,
        "frase": frase,
    }


def _reclamable_ceiling(db_path: Path, moment: dt.datetime) -> tuple[int, int]:
    """``(guests reclamables, techo diario)`` con el ``likes_dia`` de cada uno."""
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5.0)
    except sqlite3.Error:
        return 0, 0
    try:
        try:
            rows = conn.execute(
                "SELECT likes_dia FROM guest WHERE state='libre'"
                " AND (cooldown_until='' OR cooldown_until<=?) AND region != ''",
                (moment.astimezone(dt.timezone.utc).isoformat(),),
            ).fetchall()
        except sqlite3.OperationalError:
            # Base artesanal o anterior a T-50: cuenta y default de siempre.
            try:
                rows = conn.execute(
                    "SELECT 0 FROM guest WHERE state='libre' AND region != ''"
                ).fetchall()
            except sqlite3.OperationalError:
                return 0, 0
        ceiling = sum(per_guest_ceiling(row[0]) for row in rows)
        return len(rows), ceiling
    except sqlite3.Error:
        return 0, 0
    finally:
        conn.close()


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
    "MAX_LIKES_PER_GUEST_DAY",
    "LIVE_STATES",
    "PAIR_TTL_ENV",
    "PoolHealth",
    "RegionCapacity",
    "agotamiento",
    "autonomia",
    "canary_cost",
    "canary_pair_ok",
    "guests_db_path",
    "pair_ttl_hours",
    "per_guest_ceiling",
    "pool_health",
]
