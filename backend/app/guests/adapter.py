"""T-08 — adaptador ``ff-guests`` sobre la capa de supply.

Declaracion explicita (nada es compatible por defecto):

* ``kind = "guest_pool"``
* ``authorization = "tolerated"`` — el pool de invitados del propio dueno no es
  un contrato con un tercero; **no** habilita el cobro de dinero (T-09).
* ``performs_real_side_effects = True`` y ``requires_player_password = False``.

``dispatch_allowed()`` falla en cerrado: sin endpoints capturados, sin
``GUEST_TOKEN_KEY`` o sin guests vivos, no se despacha. ``dispatch()`` valida
UID y region antes de tocar la red y **nunca** devuelve ``confirmado``: una
aceptacion del proveedor no es una entrega medida.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from ..supply.models import InternalProvider, ProviderState, ProviderType
from .canary import canary_green
from . import garena
from .importer import allowed_regions
from .pool import pool_health
from .worker import GuestPoolWorker

#: Estados que el adaptador puede devolver. Solo ``aceptado`` implica que el
#: proveedor recibio la operacion; ninguno implica entrega verificada.
ADAPTER_STATUSES = ("aceptado", "sin_capacidad", "pendiente", "fallido", "incierto")


@dataclass(frozen=True)
class AdapterResult:
    status: str
    detail: str = ""
    guest_uid: str = ""
    transaction_id: str | None = None

    @property
    def confirmed(self) -> bool:
        return False  # un adaptador no confirma: lo hace el contador (T-09)

    @property
    def accepted(self) -> bool:
        return self.status == "aceptado"

    @property
    def uncertain(self) -> bool:
        return self.status == "incierto"


class GuestPoolAdapter:
    kind = "guest_pool"
    authorization = "tolerated"
    performs_real_side_effects = True
    requires_player_password = False

    def __init__(
        self,
        *,
        client=None,
        db_path=None,
        endpoints_path=None,
        timeout: float = 15.0,
        retries: int = 2,
    ) -> None:
        self._client = client or garena.GarenaClient(
            endpoints_path=endpoints_path, timeout=timeout, retries=retries
        )
        self._db_path = db_path
        self._endpoints_path = endpoints_path
        self._worker = GuestPoolWorker(client=self._client, db_path=db_path)

    # -- declaracion --------------------------------------------------- #
    def as_internal_provider(self, *, provider_id: str = "ff-guests") -> InternalProvider:
        health = pool_health(path=self._db_path)
        return InternalProvider(
            id=provider_id,
            name="Pool de invitados (ff-guests)",
            provider_type=ProviderType.INTERNAL.value,
            state=ProviderState.ACTIVE.value,
            adapter_key=self.kind,
            capacity_available=int(health.libres),
            capacity_max=int(health.vivas),
            capacity_unit="likes",
            real_capacity=True,
            # tolerated != contrato: no hay autorizacion de terceros.
            authorized=False,
            authorization_reference="",
            kind=self.kind,
            authorization=self.authorization,
        )

    # -- puerta -------------------------------------------------------- #
    def dispatch_allowed(self) -> tuple[bool, str]:
        status = garena.endpoints_status(self._endpoints_path)
        missing = [
            name
            for name in ("refresh", "like")
            if status[name]["estado"] != "capturado"
        ]
        if missing:
            return False, "endpoint_pendiente:" + ",".join(missing)
        if not os.environ.get("GUEST_TOKEN_KEY", "").strip():
            return False, "sin_clave_de_pool"
        if pool_health(path=self._db_path).vivas <= 0:
            return False, "sin_guests"
        if not canary_green():
            # Sin canario verde no hay evidencia de entrega: los pedidos nuevos
            # quedan aceptados y no se despacha.
            return False, "canario_rojo"
        return True, ""

    # -- despacho ------------------------------------------------------ #
    def dispatch(
        self,
        *,
        order_id: str,
        uid: str,
        region: str,
        amount: int = 1,
        now=None,
    ) -> AdapterResult:
        target = str(uid or "").strip()
        if not target.isdigit():
            return AdapterResult("fallido", detail="uid_no_numerico")
        if str(region or "").strip().upper() not in allowed_regions():
            return AdapterResult("fallido", detail="region_no_permitida")

        allowed, reason = self.dispatch_allowed()
        if not allowed:
            if reason.startswith("endpoint_pendiente"):
                return AdapterResult("pendiente", detail=reason)
            if reason == "sin_guests":
                return AdapterResult("sin_capacidad", detail=reason)
            return AdapterResult("fallido", detail=reason)

        outcome = self._worker.dispatch(
            order_id=order_id,
            target_uid=target,
            region=str(region).strip().upper(),
            now=now,
        )
        mapping = {
            "enviado": "aceptado",
            "sin_guests": "sin_capacidad",
            "pendiente": "pendiente",
            "fallido": "fallido",
            "incierto": "incierto",
        }
        return AdapterResult(
            mapping.get(outcome.status, "incierto"),
            detail=outcome.detail,
            guest_uid=outcome.guest_uid,
            transaction_id=outcome.transaction_id,
        )


__all__ = ["ADAPTER_STATUSES", "AdapterResult", "GuestPoolAdapter"]
