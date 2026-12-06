"""T-49 — cadena de despacho por capas: ``external`` y ``pool``.

``GUESTS_DELIVERY_CHAIN`` (por defecto ``pool``) declara el orden. Con
``external,pool`` se intenta primero la API externa hasta su cuota y lo que no
cubra va al pool de invitados.

Reglas que no se relajan:

* El resultado agregado **nunca** es ``confirmado``: lo máximo que una capa
  declara es una aceptación. La confirmación sigue siendo del contador
  independiente (T-09).
* Sin clave/URL de la API externa la cadena se reduce a ``pool`` sin ruido: no
  se llama a una capa cerrada ni se inventa una cuota.
* Un ``incierto`` de la capa externa **no** se reintenta en el pool: podría
  haberse entregado. Se devuelve tal cual para que el llamador lo trate como
  resultado desconocido.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

CHAIN_ENV = "GUESTS_DELIVERY_CHAIN"
DEFAULT_CHAIN = ("pool",)
LAYERS = ("external", "pool")


def parse_chain(raw: str | None) -> tuple[str, ...]:
    """Lee la cadena declarada. Desconocidos fuera; ``pool`` siempre presente."""
    items = [
        item.strip().lower()
        for item in str(raw or "").split(",")
        if item.strip()
    ]
    if not items:
        return DEFAULT_CHAIN
    ordered: list[str] = []
    for item in items:
        if item in LAYERS and item not in ordered:
            ordered.append(item)
    if "pool" not in ordered:
        ordered.append("pool")
    return tuple(ordered)


def chain_from_env() -> tuple[str, ...]:
    return parse_chain(os.environ.get(CHAIN_ENV, ""))


@dataclass(frozen=True)
class ChainResult:
    """Resultado agregado. ``confirmed`` es **siempre** ``False``."""

    status: str
    solicitados: int = 0
    entregados: int = 0
    detail: str = ""
    transaction_id: str | None = None
    por_capa: dict = field(default_factory=dict)

    @property
    def faltantes(self) -> int:
        return max(0, int(self.solicitados) - int(self.entregados))

    @property
    def confirmed(self) -> bool:
        return False

    @property
    def accepted(self) -> bool:
        return self.status == "aceptado"

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "solicitados": int(self.solicitados),
            "entregados": int(self.entregados),
            "faltantes": self.faltantes,
            "detail": self.detail,
            "por_capa": dict(self.por_capa),
            "confirmed": False,
        }


def _pool_call(pool, *, order_id: str, uid: str, region: str, amount: int):
    """Invoca la capa pool aceptando un callable o un adaptador."""
    if callable(pool):
        return pool(amount=amount)
    return pool.dispatch(order_id=order_id, uid=uid, region=region, amount=amount)


def _pool_result(result, amount: int) -> ChainResult:
    status = str(getattr(result, "status", "fallido") or "fallido")
    entregados = int(getattr(result, "entregados", 0) or 0)
    return ChainResult(
        status=status,
        solicitados=int(amount),
        entregados=entregados,
        detail=str(getattr(result, "detail", "") or ""),
        transaction_id=getattr(result, "transaction_id", None),
        por_capa={"pool": {"status": status, "entregados": entregados}},
    )


def deliver(
    *,
    order_id: str,
    uid: str,
    region: str,
    amount: int,
    external=None,
    pool=None,
    now=None,
) -> ChainResult:
    """Reparte ``amount`` likes entre las capas declaradas."""
    if pool is None:
        raise ValueError("la cadena necesita la capa pool")

    chain = chain_from_env()
    if "external" not in chain:
        return _pool_result(
            _pool_call(pool, order_id=order_id, uid=uid, region=region, amount=amount),
            amount,
        )

    if external is None:
        from ..providers.external_likes import ExternalLikesProvider

        external = ExternalLikesProvider()

    if not external.configured():
        # Capa cerrada: se reduce a pool, sin llamar a nadie.
        return _pool_result(
            _pool_call(pool, order_id=order_id, uid=uid, region=region, amount=amount),
            amount,
        )

    ext = external.dispatch(
        order_id=order_id, uid=uid, region=region, amount=int(amount), now=now
    )
    layers = {"external": ext.to_dict()}
    if ext.status == "aceptado":
        # Aceptación declarada, no entrega: no hay lectura independiente.
        return ChainResult(
            status="aceptado",
            solicitados=int(amount),
            entregados=int(amount),
            detail="external_acepto",
            transaction_id=ext.provider_id or None,
            por_capa=layers,
        )
    if ext.status == "incierto":
        # Pudo haberse enviado: no se reparte en el pool a ciegas.
        return ChainResult(
            status="incierto",
            solicitados=int(amount),
            entregados=0,
            detail="external_incierto",
            por_capa=layers,
        )

    result = _pool_call(pool, order_id=order_id, uid=uid, region=region, amount=int(amount))
    combined = _pool_result(result, amount)
    return ChainResult(
        status=combined.status,
        solicitados=int(amount),
        entregados=combined.entregados,
        detail=combined.detail,
        transaction_id=combined.transaction_id,
        por_capa={**layers, **combined.por_capa},
    )


def layers(now=None) -> list[dict]:
    """Estado de cada capa para la UI. Sin secretos: nombre, estado y cuota."""
    from ..providers.external_likes import ExternalLikesProvider

    chain = chain_from_env()
    try:
        external = ExternalLikesProvider()
        quota = external.quota_status(now=now)
        reason = external.closed_reason()
    except Exception:
        quota, reason = {"limite": 0, "usado": None, "restante": None}, "sin_lectura"
    declared = "external" in chain
    active = declared and not reason and (quota.get("restante") or 0) > 0
    if declared and not reason and not active:
        reason = "cuota_dia"
    return [
        {
            "capa": 1,
            "nombre": "API externa",
            "estado": "activa" if active else ("cerrada" if declared else "inactiva"),
            "motivo": "" if active else (reason if declared else "no_en_cadena"),
            "cuota": quota,
        },
        {
            "capa": 2,
            "nombre": "Pool de invitados",
            "estado": "activa" if "pool" in chain else "cerrada",
            "motivo": "",
            "cuota": {},
        },
    ]


__all__ = [
    "CHAIN_ENV",
    "ChainResult",
    "DEFAULT_CHAIN",
    "LAYERS",
    "chain_from_env",
    "deliver",
    "layers",
    "parse_chain",
]
