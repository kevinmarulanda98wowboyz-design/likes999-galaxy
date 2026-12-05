"""T-05 — worker de un pedido contra el pool de guests.

Un pedido se atiende con **un guest**: se reclama (``BEGIN IMMEDIATE``), se
refresca el token y se envia el like. El worker **no confirma**: devuelve
``enviado`` (aceptacion del proveedor) y deja la confirmacion al contador
independiente (T-09).

Estados que devuelve:

* ``sin_guests`` — no hay candidato. El pedido queda aceptado, no confirmado.
* ``pendiente``  — el endpoint no esta capturado: no se despacha nada.
* ``fallido``    — fallo definitivo (credenciales del guest, validacion).
* ``incierto``   — timeout/5xx tras el despacho: pudo enviarse. Nunca se
                   reintenta con otro guest.
* ``enviado``    — el proveedor acepto la operacion (sin evidencia de entrega).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from . import crypto, store
from .garena import (
    EndpointPending,
    GarenaAuthError,
    GarenaServerError,
    GarenaTransportError,
)

#: Guests distintos que se intentan por pedido antes de rendirse.
MAX_GUESTS_PER_ORDER = 3
#: Reintentos del refresh por guest (spec T-05: maximo 2).
MAX_REFRESH_RETRIES = 2


@dataclass(frozen=True)
class DispatchOutcome:
    status: str
    guest_uid: str = ""
    transaction_id: str | None = None
    detail: str = ""
    guests_tried: int = 0

    @property
    def accepted(self) -> bool:
        return self.status == "enviado"

    @property
    def uncertain(self) -> bool:
        return self.status == "incierto"


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _transaction_id(response, endpoint) -> str | None:
    """Solo devuelve un id si el endpoint capturado lo declara explicitamente."""
    if "transaction_id" not in tuple(getattr(endpoint, "response_fields", ()) or ()):
        return None
    value = response.field("transaction_id")
    return None if value in (None, "") else str(value)


class GuestPoolWorker:
    def __init__(
        self,
        *,
        client,
        db_path=None,
        max_guests: int = MAX_GUESTS_PER_ORDER,
        refresh_retries: int = MAX_REFRESH_RETRIES,
    ) -> None:
        self._client = client
        self._db_path = db_path
        self._max_guests = max(1, int(max_guests))
        self._refresh_retries = max(0, int(refresh_retries))

    def dispatch(
        self,
        *,
        order_id: str,
        target_uid: str,
        region: str,
        now: dt.datetime | None = None,
    ) -> DispatchOutcome:
        target = str(target_uid or "").strip()
        if not target.isdigit():
            return DispatchOutcome("fallido", detail="uid_no_numerico")
        if not str(region or "").strip():
            return DispatchOutcome("fallido", detail="region_vacia")

        moment = now or _utcnow()
        try:
            conn = store.connect(self._db_path, create=False)
        except FileNotFoundError:
            return DispatchOutcome("sin_guests", detail="sin_pool")
        try:
            store.ensure_schema(conn)
            tried = 0
            while tried < self._max_guests:
                guest_uid = store.claim(conn, target, now=moment)
                if guest_uid is None:
                    if tried:
                        # Se intentaron guests y todos fallaron: no es "sin pool".
                        return DispatchOutcome(
                            "fallido", detail="guests_agotados", guests_tried=tried
                        )
                    return DispatchOutcome(
                        "sin_guests", detail="sin_candidato", guests_tried=0
                    )
                tried += 1
                outcome = self._use_guest(
                    conn, guest_uid, order_id, target, str(region), moment
                )
                if outcome.status == "fallido" and outcome.detail.startswith("guest:"):
                    continue  # guest quemado: se intenta otro
                return DispatchOutcome(
                    outcome.status,
                    guest_uid=guest_uid,
                    transaction_id=outcome.transaction_id,
                    detail=outcome.detail,
                    guests_tried=tried,
                )
            return DispatchOutcome("fallido", detail="guests_agotados", guests_tried=tried)
        finally:
            conn.close()

    def _use_guest(self, conn, guest_uid, order_id, target, region, moment) -> DispatchOutcome:
        row = conn.execute(
            "SELECT access_token_cifrado, refresh_token_cifrado, key_version"
            " FROM guest WHERE uid=?",
            (guest_uid,),
        ).fetchone()
        if row is None:
            return DispatchOutcome("fallido", detail="guest:desaparecido")

        try:
            access_token = crypto.decrypt(
                row["access_token_cifrado"], version=row["key_version"]
            )
            refresh_token = crypto.decrypt(
                row["refresh_token_cifrado"], version=row["key_version"]
            )
        except Exception:
            store.mark_burned(conn, guest_uid, now=moment)
            return DispatchOutcome("fallido", detail="guest:token_ilegible")

        try:
            refreshed = self._refresh(refresh_token)
        except EndpointPending:
            # Sin endpoint de refresco no se usa el token: se devuelve el guest
            # en vez de quemarlo por una carencia de configuracion.
            store.release(conn, guest_uid, now=moment)
            return DispatchOutcome("pendiente", detail="refresh_pendiente")
        if not refreshed:
            store.mark_burned(conn, guest_uid, now=moment)
            return DispatchOutcome("fallido", detail="guest:refresh_fallido")

        try:
            response = self._client.send_like(access_token, target, region)
            endpoint = getattr(self._client, "last_endpoint", None)
        except EndpointPending:
            store.release(conn, guest_uid, now=moment)
            return DispatchOutcome("pendiente", detail="endpoint_pendiente")
        except GarenaAuthError:
            store.mark_burned(conn, guest_uid, now=moment)
            return DispatchOutcome("fallido", detail="guest:credenciales")
        except (GarenaTransportError, GarenaServerError) as exc:
            # Pudo haberse enviado: no se reintenta con otro guest.
            store.mark_burned(conn, guest_uid, now=moment)
            return DispatchOutcome("incierto", detail=str(exc))

        store.mark_success(conn, guest_uid, target, order_id, now=moment)
        return DispatchOutcome(
            "enviado", transaction_id=_transaction_id(response, endpoint)
        )

    def _refresh(self, refresh_token: str) -> bool:
        for _ in range(self._refresh_retries + 1):
            try:
                self._client.refresh(refresh_token)
                return True
            except (GarenaAuthError, GarenaTransportError, GarenaServerError):
                continue
        return False


__all__ = ["DispatchOutcome", "GuestPoolWorker", "MAX_GUESTS_PER_ORDER", "MAX_REFRESH_RETRIES"]
