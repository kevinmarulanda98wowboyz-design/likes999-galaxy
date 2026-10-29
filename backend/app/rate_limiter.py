"""M66 — Rate limiting por IP para operaciones sensibles (ventana corta).

Que aporta y que **no** aporta
-----------------------------
Aplica un cupo por IP y por ventana corta (60 s por defecto) a las operaciones
que crean efectos o son caras de procesar: crear ordenes, rotar claves, renovar
licencias y recibir el webhook de WhatsApp. Es una **politica inicial
configurable**, no una garantia de proteccion absoluta contra ataques.

Alcance real (hosting actual: un solo host, SQLite, app unica)
-------------------------------------------------------------
El contador vive en la **misma base de datos SQLite** que el resto de la
aplicacion (tabla ``rate_limit_counters``, ver :mod:`app.shared_state`). Por eso:

* Es **compartido entre los workers de un mismo host** que apunten al mismo
  fichero SQLite, y **sobrevive a un reinicio** del proceso.
* **No** es un limite distribuido: dos instancias en hosts distintos con bases
  separadas tienen contadores independientes.
* **No** sustituye una proteccion perimetral (WAF/CDN) frente a ataques
  distribuidos.

Cuando la base de datos no esta disponible se usa un respaldo **por proceso**
(documentado abajo). Es una debilidad real y solo se alcanza si la base falla.

Identidad de la IP
------------------
La IP se obtiene en :func:`app.main._client_ip`, que solo honra
``X-Forwarded-For`` cuando ``LIKES999_TRUST_FORWARDED_FOR`` esta activo. Por
defecto esta apagado, asi que una cabecera falsificada **no** crea un cupo nuevo.
"""

from __future__ import annotations

import collections
import logging
import threading
import time

from .config import settings
from . import shared_state

logger = logging.getLogger(__name__)

#: Respaldo por proceso: cubo -> instantes (segundos) dentro de la ventana.
#: Solo se usa si la base de datos no responde; es un debilitamiento real.
_FALLBACK_HITS: dict[str, collections.deque[float]] = {}
_FALLBACK_LOCK = threading.Lock()

#: Numero maximo de cubos distintos que el respaldo conserva antes de purgar los
#: mas antiguos. Evita crecimiento ilimitado de memoria si la BD falla.
_FALLBACK_MAX_BUCKETS = 10_000


def _window_seconds() -> int:
    return max(1, int(settings.rate_limit_window_seconds))


def _fallback_check(bucket: str, limit: int, *, now: float, window: int) -> tuple[bool, int]:
    """Ventana deslizante por proceso. Solo si la BD no responde."""
    with _FALLBACK_LOCK:
        hits = _FALLBACK_HITS.setdefault(bucket, collections.deque())
        cutoff = now - window
        while hits and hits[0] < cutoff:
            hits.popleft()
        if len(hits) >= limit:
            retry = int((hits[0] + window - now)) + 1
            return False, max(1, retry)
        hits.append(now)
        # Poda global acotada: si hay demasiados cubos, se descartan los vacios.
        if len(_FALLBACK_HITS) > _FALLBACK_MAX_BUCKETS:
            for key in [k for k, v in _FALLBACK_HITS.items() if not v]:
                del _FALLBACK_HITS[key]
        return True, 0


def check_ip(bucket: str, limit: int, *, now: float | None = None) -> tuple[bool, int]:
    """Registra un acceso en ``bucket`` y dice si esta permitido.

    ``bucket`` es una cadena opaca compuesta por el llamante (por ejemplo
    ``orders:<ip>``). Prefijos distintos dan cupos distintos.

    Devuelve ``(permitido, retry_after_segundos)``. ``retry_after`` es 0 cuando
    la llamada se permite. ``now`` (segundos) es inyectable para pruebas
    deterministas del reloj.
    """
    if limit <= 0:
        return True, 0
    window = _window_seconds()
    moment = time.time() if now is None else float(now)
    try:
        return shared_state.check_and_increment(
            bucket, limit, window_seconds=window, now=int(moment)
        )
    except Exception:  # pragma: no cover - defensivo: BD no disponible
        logger.warning(
            "Limitador persistente no disponible; se usa el respaldo por proceso "
            "(no compartido entre instancias)."
        )
        return _fallback_check(bucket, limit, now=moment, window=window)


def check_orders(ip: str, *, limit: int | None = None, now: float | None = None) -> tuple[bool, int]:
    """Cupo para ``POST /api/orders`` por IP."""
    cap = settings.orders_per_ip_per_window if limit is None else limit
    return check_ip(f"orders:{ip or 'sin-ip'}", cap, now=now)


def check_sensitive(ip: str, *, limit: int | None = None, now: float | None = None) -> tuple[bool, int]:
    """Cupo para operaciones sensibles (rotacion de clave, renovacion)."""
    cap = settings.sensitive_per_ip_per_window if limit is None else limit
    return check_ip(f"sensitive:{ip or 'sin-ip'}", cap, now=now)


def check_whatsapp_webhook(
    ip: str, *, limit: int | None = None, now: float | None = None
) -> tuple[bool, int]:
    """Cupo para la recepcion del webhook de WhatsApp (GET y POST)."""
    cap = settings.whatsapp_webhook_per_ip_per_window if limit is None else limit
    return check_ip(f"whatsapp-webhook:{ip or 'sin-ip'}", cap, now=now)


def reset_for_tests(*, shared: bool = True) -> None:
    """Limpia contadores. Solo para pruebas.

    ``shared=True`` limpia tambien la tabla de la base de datos; usarlo solo
    cuando el motor apunta a una base desechable. ``shared=False`` limpia solo el
    respaldo por proceso, seguro en cualquier momento.
    """
    with _FALLBACK_LOCK:
        _FALLBACK_HITS.clear()
    if shared:
        shared_state.reset_shared_state_for_tests()


__all__ = [
    "check_ip",
    "check_orders",
    "check_sensitive",
    "check_whatsapp_webhook",
    "reset_for_tests",
]
