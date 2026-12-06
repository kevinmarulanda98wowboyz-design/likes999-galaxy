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

import datetime as dt
import os
import sqlite3
from dataclasses import dataclass

from ..supply.models import InternalProvider, ProviderState, ProviderType
from .canary import canary_green
from . import garena, store
from .importer import allowed_regions
from .pool import guests_db_path, pool_health
from .worker import GuestPoolWorker

#: Tope duro de likes por pedido (T-11). Configurable, nunca ilimitado.
MAX_LIKES_DEFAULT = 120

#: Estados que el adaptador puede devolver. Solo ``aceptado`` implica que el
#: proveedor recibio **todos** los likes del pedido; ninguno implica entrega
#: verificada.
ADAPTER_STATUSES = (
    "aceptado",
    "parcial",
    "sin_capacidad",
    "pendiente",
    "fallido",
    "incierto",
    "ocupado",
    "rechazado",
    "deshabilitado",
    "pausado",
)


def max_likes_per_order() -> int:
    try:
        value = int(os.environ.get("GUESTS_MAX_LIKES_PER_ORDER", MAX_LIKES_DEFAULT))
    except (TypeError, ValueError):
        return MAX_LIKES_DEFAULT
    return value if value > 0 else MAX_LIKES_DEFAULT


def dispatch_enabled() -> bool:
    """T-15: interruptor de emergencia. Cualquier valor raro no lo apaga."""
    raw = os.environ.get("GUESTS_DISPATCH_ENABLED", "1").strip().lower()
    return raw not in {"0", "false", "no", "off", "disabled"}


@dataclass(frozen=True)
class AdapterResult:
    status: str
    detail: str = ""
    guest_uid: str = ""
    transaction_id: str | None = None
    solicitados: int = 0
    entregados: int = 0

    @property
    def faltantes(self) -> int:
        return max(0, int(self.solicitados) - int(self.entregados))

    @property
    def confirmed(self) -> bool:
        return False  # un adaptador no confirma: lo hace el contador (T-09)

    @property
    def accepted(self) -> bool:
        return self.status == "aceptado"

    @property
    def uncertain(self) -> bool:
        return self.status == "incierto"

    @property
    def request_status(self) -> str:
        """Estado que debe tomar la solicitud segun la entrega real (T-11)."""
        if self.status == "aceptado":
            return "esperando_verificacion"
        if self.status == "incierto":
            return "incierto"
        if self.status == "pendiente":
            return "solicitado"
        return "no_confirmado"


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
        """Puerta de **pedidos nuevos**: kill switch, config, pool y canario."""
        return self._gate(for_new_order=True)

    def payment_allowed(self) -> tuple[bool, str]:
        """Puerta de **cobro** (T-57): ademas exige endpoints verificados.

        Un endpoint copiado de repos de referencia tiene forma suficiente para
        una prueba, pero nadie ha comprobado que el servicio lo acepte. Cobrar
        sobre una suposicion no es aceptable, asi que la puerta de cobro queda
        cerrada hasta que una llamada real lo confirme (``verificado_en``).
        """
        return self._gate(for_new_order=True, for_payment=True)

    def _gate(
        self, *, for_new_order: bool, for_payment: bool = False
    ) -> tuple[bool, str]:
        if not dispatch_enabled():
            return False, "despacho_deshabilitado"
        status = garena.endpoints_status(self._endpoints_path)
        missing = [
            name
            for name in ("refresh", "like")
            if status[name]["estado"] != "capturado"
        ]
        if missing:
            return False, "endpoint_pendiente:" + ",".join(missing)
        if for_payment:
            unverified = garena.unverified_endpoints(status)
            if unverified:
                return False, "endpoint_no_verificado:" + ",".join(unverified)
        if not os.environ.get("GUEST_TOKEN_KEY", "").strip():
            return False, "sin_clave_de_pool"
        health = pool_health(path=self._db_path)
        if for_new_order and health.vivas <= 0:
            # Un pedido ya aceptado sigue intentandose: el worker dira si hay
            # candidato (y una reserva pendiente debe verse como incierto, no
            # como "sin capacidad").
            return False, "sin_guests"
        if not canary_green():
            # Sin canario verde no hay evidencia de entrega: los pedidos nuevos
            # quedan aceptados y no se despacha.
            return False, "canario_rojo"
        if self._breaker_open():
            return False, "cortacircuitos"
        if for_new_order and health.reclamables * 5 < health.vivas:
            # T-15: con menos del 20 % reclamable no se aceptan pedidos nuevos.
            # Los ya aceptados siguen intentandose (dispatch no aplica esta regla).
            return False, "pool_bajo"
        return True, ""

    def _breaker_open(self) -> bool:
        try:
            conn = store.connect(self._db_path, create=False)
        except (FileNotFoundError, sqlite3.Error):
            return False
        try:
            return store.breaker_open(conn, now=dt.datetime.now(dt.timezone.utc))
        except sqlite3.Error:
            return False
        finally:
            conn.close()

    def _record_result(self, *, ok: bool) -> dict:
        try:
            conn = store.connect(self._db_path, create=True)
        except (OSError, sqlite3.Error):
            return {}
        try:
            store.ensure_schema(conn)
            return store.record_dispatch_result(
                conn, ok=ok, now=dt.datetime.now(dt.timezone.utc)
            )
        except sqlite3.Error:
            return {}
        finally:
            conn.close()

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
        try:
            solicitados = int(amount)
        except (TypeError, ValueError):
            return AdapterResult("rechazado", detail="amount_invalido")
        if solicitados <= 0:
            return AdapterResult("rechazado", detail="amount_invalido")
        tope = max_likes_per_order()
        if solicitados > tope:
            return AdapterResult("rechazado", detail=f"amount_excede_max:{tope}")

        allowed, reason = self._gate(for_new_order=False)
        if not allowed:
            if reason.startswith("endpoint_pendiente"):
                return AdapterResult("pendiente", detail=reason)
            if reason == "sin_guests":
                return AdapterResult("sin_capacidad", detail=reason)
            if reason == "despacho_deshabilitado":
                return AdapterResult("deshabilitado", detail=reason)
            if reason == "cortacircuitos":
                return AdapterResult("pausado", detail=reason)
            return AdapterResult("fallido", detail=reason)

        batch = self._worker.dispatch_many(
            order_id=order_id,
            target_uid=target,
            region=str(region).strip().upper(),
            amount=solicitados,
            now=now,
        )
        self._record_result(ok=batch.status == "aceptado")
        mapping = {
            "aceptado": "aceptado",
            "parcial": "parcial",
            "sin_capacidad": "sin_capacidad",
            "sin_guests": "sin_capacidad",
            "pendiente": "pendiente",
            "fallido": "fallido",
            "incierto": "incierto",
            "ocupado": "ocupado",
        }
        return AdapterResult(
            mapping.get(batch.status, "incierto"),
            detail=batch.detail,
            guest_uid=batch.guests[0] if batch.guests else "",
            transaction_id=batch.transactions[0] if batch.transactions else None,
            solicitados=solicitados,
            entregados=batch.entregados,
        )

    # -- simulacion ---------------------------------------------------- #
    def dry_run(
        self,
        *,
        order_id: str,
        uid: str,
        region: str,
        amount: int = 1,
        now=None,
    ) -> dict:
        """T-15: que haria el despacho. Sin red, sin escritura, sin cobro."""
        try:
            solicitados = int(amount)
        except (TypeError, ValueError):
            solicitados = 0
        allowed, reason = self._gate(for_new_order=False)
        reclamables = self._claimable(uid=str(uid), region=str(region), limit=max(0, solicitados))
        return {
            "order_id": str(order_id),
            "allowed": bool(allowed),
            "reason": reason,
            "mode": "medicion" if allowed and reclamables else "simulado",
            "solicitados": solicitados,
            "reclamables": len(reclamables),
            "entregables": min(solicitados, len(reclamables)) if solicitados > 0 else 0,
            "would_claim": reclamables,
            "endpoints": garena.endpoints_status(self._endpoints_path),
            "dry_run": True,
        }

    def _claimable(self, *, uid: str, region: str, limit: int) -> list[str]:
        """Lectura pura: guests que un claim elegiria ahora mismo."""
        if limit <= 0:
            return []
        path = guests_db_path() if self._db_path is None else self._db_path
        from pathlib import Path

        target = Path(path)
        if not target.exists():
            return []
        try:
            conn = sqlite3.connect(f"file:{target}?mode=ro", uri=True, timeout=5.0)
        except sqlite3.Error:
            return []
        try:
            moment = dt.datetime.now(dt.timezone.utc)
            now_iso = moment.isoformat()
            from .pool import pair_ttl_hours

            ttl = pair_ttl_hours()
            if ttl > 0:
                # T-34: la vista previa usa la misma ventana que ``claim``.
                cutoff = (moment - dt.timedelta(hours=ttl)).isoformat()
                rows = conn.execute(
                    "SELECT uid FROM guest WHERE state='libre'"
                    " AND (cooldown_until='' OR cooldown_until<=?)"
                    " AND region=?"
                    " AND uid NOT IN (SELECT guest_uid FROM like_sent"
                    "                 WHERE target_uid=?"
                    "                   AND (state != 'enviado' OR sent_at > ?))"
                    " ORDER BY last_used_at ASC, uid ASC LIMIT ?",
                    (now_iso, str(region).strip().upper(), str(uid), cutoff, int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT uid FROM guest WHERE state='libre'"
                    " AND (cooldown_until='' OR cooldown_until<=?)"
                    " AND region=?"
                    " AND uid NOT IN (SELECT guest_uid FROM like_sent WHERE target_uid=?)"
                    " ORDER BY last_used_at ASC, uid ASC LIMIT ?",
                    (now_iso, str(region).strip().upper(), str(uid), int(limit)),
                ).fetchall()
            return [str(row[0]) for row in rows]
        except sqlite3.Error:
            return []
        finally:
            conn.close()
