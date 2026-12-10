"""T-05 / T-11 / T-12 — worker de un pedido contra el pool de guests.

Un pedido se atiende con **un guest por like**: se reclama (``BEGIN IMMEDIATE``),
se reserva el par ``(guest, target)``, se refresca el token y se envia. El
worker **no confirma**: devuelve ``enviado`` (aceptacion del proveedor) y deja la
confirmacion al contador independiente (T-09).

T-11: :meth:`GuestPoolWorker.dispatch_many` entrega hasta ``amount`` likes con
un claim por iteracion y una pausa entre envios. Si no alcanza, el resultado es
``parcial`` con ``faltantes``; nunca se presenta como completo.

T-12: el lock ``like_target_lock`` (uno por target) y la fila ``like_sent`` en
estado ``reservado`` **antes** de la llamada impiden que dos workers dupliquen
el like y que un reintento manual tras un ``incierto`` lo reenvie.

Estados que devuelve un envio:

* ``sin_guests`` — no hay candidato. El pedido queda aceptado, no confirmado.
* ``pendiente``  — el endpoint no esta capturado: no se despacha nada.
* ``fallido``    — fallo definitivo (credenciales del guest, validacion).
* ``incierto``   — timeout/5xx tras el despacho: pudo enviarse. Nunca se
                   reintenta con otro guest. Tambien cubre ``par_reservado``:
                   hay una reserva sin 2xx y no se reenvia sola.
* ``enviado``    — el proveedor acepto la operacion (sin evidencia de entrega).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import time
from dataclasses import dataclass, field

from . import crypto, garena, login, store
from . import refresh as refresh_mod
from .garena import (
    GarenaClient,
    EndpointPending,
    GarenaAuthError,
    GarenaRejectedError,
    GarenaServerError,
    GarenaTransportError,
)

#: Guests distintos que se intentan por pedido antes de rendirse.
MAX_GUESTS_PER_ORDER = 3
#: Reintentos del refresh por guest (spec T-05: maximo 2).
MAX_REFRESH_RETRIES = 2
#: Pausa entre dos likes del mismo pedido (T-11). Se ajusta con
#: ``GUESTS_PAUSE_BETWEEN_SENDS`` (T-37); el valor por defecto no cambia.
PAUSE_BETWEEN_SENDS = 0.8
#: Presupuesto de tiempo por pedido (T-37). ``0`` lo desactiva.
ORDER_BUDGET_SECONDS = 45.0


def pause_between_sends() -> float:
    """Pausa configurada entre envios. Un valor invalido cae al default."""
    raw = os.environ.get("GUESTS_PAUSE_BETWEEN_SENDS", "").strip()
    if not raw:
        return PAUSE_BETWEEN_SENDS
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return PAUSE_BETWEEN_SENDS


def order_budget_seconds() -> float:
    """Presupuesto de tiempo por pedido. Un valor invalido cae al default."""
    raw = os.environ.get("GUESTS_ORDER_BUDGET_SECONDS", "").strip()
    if not raw:
        return ORDER_BUDGET_SECONDS
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return ORDER_BUDGET_SECONDS
#: T-26: el access token se renueva al 80 % de su vida util (queda el 20 %).
REFRESH_AT_FRACTION = 0.8


def _parse_iso(value: str) -> dt.datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)


def needs_refresh(now: dt.datetime, *, caduca_en: str = "", creado_en: str = "") -> bool:
    """¿Toca renovar el token? Sin fecha no se adivina: se refresca.

    La ventana se mide desde ``creado_en`` (cuando el pool recibio el token)
    hasta ``caduca_en``. Al 80 % de esa vida util se renueva aunque el token
    siga sirviendo: un token que caduca a mitad de un pedido deja el guest
    quemado sin necesidad.
    """
    expiry = _parse_iso(caduca_en)
    if expiry is None:
        return True
    moment = now.astimezone(dt.timezone.utc)
    if moment >= expiry:
        return True
    issued = _parse_iso(creado_en)
    if issued is None or issued >= expiry:
        return True
    lifetime = (expiry - issued).total_seconds()
    elapsed = (moment - issued).total_seconds()
    return elapsed >= lifetime * REFRESH_AT_FRACTION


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


@dataclass(frozen=True)
class BatchOutcome:
    """Resultado de un pedido de ``amount`` likes (T-11)."""

    status: str
    solicitados: int = 0
    entregados: int = 0
    detail: str = ""
    guests: tuple[str, ...] = ()
    transactions: tuple[str, ...] = field(default_factory=tuple)

    @property
    def faltantes(self) -> int:
        return max(0, int(self.solicitados) - int(self.entregados))

    @property
    def completo(self) -> bool:
        return self.entregados > 0 and self.faltantes == 0

    @property
    def uncertain(self) -> bool:
        return self.status == "incierto"

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "solicitados": self.solicitados,
            "entregados": self.entregados,
            "faltantes": self.faltantes,
            "guests": list(self.guests),
            "transactions": list(self.transactions),
            "detail": self.detail,
        }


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
        pause_seconds: float | None = None,
        budget_seconds: float | None = None,
        sleep=None,
        clock=None,
    ) -> None:
        # T-16: sin cliente explicito se usa el real (YAML de endpoints).
        self._client = client if client is not None else GarenaClient()
        self._db_path = db_path
        self._max_guests = max(1, int(max_guests))
        self._refresh_retries = max(0, int(refresh_retries))
        self._pause_seconds = max(
            0.0, float(pause_between_sends() if pause_seconds is None else pause_seconds)
        )
        self._budget_seconds = max(
            0.0, float(order_budget_seconds() if budget_seconds is None else budget_seconds)
        )
        self._sleep = sleep or time.sleep
        # Reloj monotono inyectable: las pruebas no duermen de verdad (T-37).
        self._clock = clock or time.monotonic

    # -- API ----------------------------------------------------------- #
    def dispatch(
        self,
        *,
        order_id: str,
        target_uid: str,
        region: str,
        now: dt.datetime | None = None,
    ) -> DispatchOutcome:
        """Un solo like (canario, pruebas). ``dispatch_many`` para pedidos."""
        batch = self.dispatch_many(
            order_id=order_id,
            target_uid=target_uid,
            region=region,
            amount=1,
            now=now,
        )
        status = batch.status
        if status == "aceptado":
            status = "enviado"
        elif status == "parcial":
            # Un pedido de uno nunca es parcial: si no se envio, es sin_capacidad.
            status = "fallido"
        return DispatchOutcome(
            status,
            guest_uid=batch.guests[0] if batch.guests else "",
            transaction_id=batch.transactions[0] if batch.transactions else None,
            detail=batch.detail,
            guests_tried=len(batch.guests),
        )

    def dispatch_many(
        self,
        *,
        order_id: str,
        target_uid: str,
        region: str,
        amount: int,
        now: dt.datetime | None = None,
    ) -> BatchOutcome:
        """Entrega hasta ``amount`` likes. Un claim y una pausa por envio."""
        target = str(target_uid or "").strip()
        if not target.isdigit():
            return BatchOutcome("fallido", detail="uid_no_numerico")
        region_code = str(region or "").strip().upper()
        if not region_code:
            return BatchOutcome("fallido", detail="region_vacia")
        try:
            solicitados = int(amount)
        except (TypeError, ValueError):
            return BatchOutcome("fallido", detail="amount_invalido")
        if solicitados <= 0:
            return BatchOutcome("fallido", detail="amount_invalido")

        moment = now or _utcnow()
        try:
            conn = store.connect(self._db_path, create=False)
        except FileNotFoundError:
            return BatchOutcome("sin_guests", solicitados=solicitados, detail="sin_pool")
        try:
            store.ensure_schema(conn)
            if not store.acquire_target_lock(conn, target, order_id, now=moment):
                return BatchOutcome(
                    "ocupado",
                    solicitados=solicitados,
                    detail="target_en_proceso",
                )
            try:
                return self._run_batch(
                    conn, order_id, target, region_code, solicitados, moment
                )
            finally:
                store.release_target_lock(conn, target, order_id)
        finally:
            conn.close()

    # -- interno ------------------------------------------------------- #
    def _run_batch(self, conn, order_id, target, region, solicitados, moment) -> BatchOutcome:
        entregados = 0
        guests: list[str] = []
        transactions: list[str] = []
        detail = ""
        status = "aceptado"
        started = self._clock()
        for index in range(solicitados):
            if index:
                # T-37: no se empieza un envio que no cabe en el presupuesto.
                # Se comprueba ANTES de reclamar: no queda reserva colgada.
                if (
                    self._budget_seconds > 0
                    and self._clock() - started + self._pause_seconds > self._budget_seconds
                ):
                    detail = "presupuesto_agotado"
                    status = "parcial"
                    break
                self._sleep(self._pause_seconds)
            elif self._budget_seconds > 0 and self._clock() - started >= self._budget_seconds:
                detail = "presupuesto_agotado"
                status = "parcial"
                break
            outcome = self._dispatch_one(conn, order_id, target, region, moment)
            if outcome.status == "enviado":
                entregados += 1
                guests.append(outcome.guest_uid)
                if outcome.transaction_id:
                    transactions.append(outcome.transaction_id)
                continue
            detail = outcome.detail or outcome.status
            if outcome.status == "pendiente":
                status = "parcial" if entregados else "pendiente"
            elif outcome.status == "incierto":
                status = "incierto"
            elif outcome.status == "sin_guests":
                status = "parcial" if entregados else "sin_guests"
            else:
                status = "parcial" if entregados else "fallido"
            break
        if entregados == solicitados:
            status = "aceptado"
        elif entregados and status == "aceptado":
            status = "parcial"
        return BatchOutcome(
            status,
            solicitados=solicitados,
            entregados=entregados,
            detail=detail,
            guests=tuple(guests),
            transactions=tuple(transactions),
        )

    def _dispatch_one(self, conn, order_id, target, region, moment) -> DispatchOutcome:
        """Reclama un guest (hasta ``max_guests`` si se queman) y envia un like."""
        tried = 0
        while tried < self._max_guests:
            guest_uid = store.claim(conn, target, region=region, now=moment)
            if guest_uid is None:
                if store.has_reservation(conn, target):
                    # T-12: una reserva sin 2xx no se reenvia sola.
                    return DispatchOutcome("incierto", detail="par_reservado")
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
                conn, guest_uid, order_id, target, region, moment
            )
            if (
                outcome.status == "fallido"
                and outcome.detail.startswith("guest:")
                and outcome.detail != "guest:rechazo"  # T-40: el guest sigue vivo
            ):
                continue  # guest quemado: se intenta otro
            return DispatchOutcome(
                outcome.status,
                guest_uid=guest_uid,
                transaction_id=outcome.transaction_id,
                detail=outcome.detail,
                guests_tried=tried,
            )
        return DispatchOutcome("fallido", detail="guests_agotados", guests_tried=tried)

    def _session(self, guest_uid: str, login_token: str) -> tuple[str, str, str]:
        """MajorLogin previo: ``(jwt, server_url, motivo)``.

        ``("", "", "")`` = sin login (endpoint ``login`` pendiente o cliente sin
        MajorLogin): se mantiene el flujo actual con el token OAuth. Un fallo
        host-wide devuelve un motivo ``login:*`` que NO quema al guest; solo
        ``login:auth`` es por cuenta.
        """
        # Se mira la clase, no la instancia: un mock devuelve un atributo para
        # cualquier nombre y dispararía un login falso en las pruebas.
        if not callable(getattr(type(self._client), "major_login", None)):
            return "", "", ""
        try:
            ses = self._client.major_login(
                open_id=str(guest_uid),
                login_token=login_token,
                access_token=login_token,
            )
        except login.LoginConfigError:
            return "", "", ""
        except login.LoginSignError as exc:
            return "", "", f"login:firma ({exc})"
        except login.LoginTransientError as exc:
            return "", "", f"login:transitorio ({exc})"
        except login.LoginAuthError as exc:
            return "", "", f"login:auth ({exc})"
        return ses.token, ses.server_url, ""

    def _use_guest(self, conn, guest_uid, order_id, target, region, moment) -> DispatchOutcome:
        row = conn.execute(
            "SELECT access_token_cifrado, refresh_token_cifrado, key_version,"
            " token_blob_cifrado, caduca_en, creado_en, blob_reconstruido,"
            " guest_password"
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

        # T-26: el blob original manda. Un token capturado puede traer mas
        # campos que el pool no guarda por separado; el refresh usa el objeto.
        blob_token = self._refresh_token_from_blob(row)
        if blob_token is not None:
            refresh_token = blob_token
        refresh_token = refresh_token.strip()

        if needs_refresh(
            moment, caduca_en=str(row["caduca_en"] or ""), creado_en=str(row["creado_en"] or "")
        ):
            outcome = self._renew(guest_uid, row, refresh_token)
            if outcome.status == refresh_mod.STATUS_CREDENCIAL_AUSENTE:
                # T-48: la fila no se quema; se completa cuando el voluntario
                # aporte la contraseña (modo `credencial`).
                store.mark_revoked(conn, guest_uid, now=moment)
                return DispatchOutcome("fallido", detail="guest:sin_password")
            if outcome.status == refresh_mod.STATUS_PENDIENTE:
                # Sin endpoint de refresco no se usa el token: se devuelve el
                # guest en vez de quemarlo por una carencia de configuracion.
                store.release(conn, guest_uid, now=moment)
                return DispatchOutcome("pendiente", detail="refresh_pendiente")
            if not outcome.renewed:
                detail = outcome.detail or "guest:refresh_fallido"
                if detail in ("GarenaTransportError", "GarenaServerError", "guest:token_vacio"):
                    store.release(conn, guest_uid, now=moment)
                    return DispatchOutcome("pendiente", detail=detail)
                store.mark_burned(conn, guest_uid, now=moment)
                return DispatchOutcome("fallido", detail=detail)
            if not outcome.access_token:
                store.release(conn, guest_uid, now=moment)
                return DispatchOutcome("pendiente", detail="guest:token_vacio")
            store.update_tokens(
                conn,
                guest_uid,
                access_token=outcome.access_token,
                refresh_token=outcome.refresh_token,
            )
            access_token = outcome.access_token

        # MajorLogin: cambia el token OAuth por un JWT de sesión si el endpoint
        # `login` está capturado. Sin login se usa el token actual. Un fallo
        # host-wide (firma/transitorio) no quema al guest; `auth` sí (por cuenta).
        jwt, _server_url, motivo = self._session(guest_uid, access_token)
        if motivo.startswith("login:auth"):
            store.mark_burned(conn, guest_uid, now=moment)
            return DispatchOutcome("fallido", detail="guest:credenciales")
        if motivo:
            store.release(conn, guest_uid, now=moment)
            return DispatchOutcome("pendiente", detail=motivo)
        send_token = jwt or access_token

        # T-12: la reserva se escribe ANTES de la llamada. Si el proceso muere
        # o la respuesta se pierde, el par queda reservado y no se reenvia.
        if not store.reserve_like(conn, guest_uid, target, order_id, now=moment):
            store.release(conn, guest_uid, now=moment)
            return DispatchOutcome("fallido", detail="guest:ya_reservado")

        try:
            response = self._client.send_like(send_token, target, region)
            endpoint = getattr(self._client, "last_endpoint", None)
        except EndpointPending:
            store.drop_reservation(conn, guest_uid, target)
            store.release(conn, guest_uid, now=moment)
            return DispatchOutcome("pendiente", detail="endpoint_pendiente")
        except GarenaAuthError:
            store.drop_reservation(conn, guest_uid, target)
            store.mark_burned(conn, guest_uid, now=moment)
            return DispatchOutcome("fallido", detail="guest:credenciales")
        except GarenaRejectedError:
            # T-40: un 4xx de negocio no es una credencial invalida. El guest
            # vuelve al pool y el pedido queda fallido con motivo legible.
            store.drop_reservation(conn, guest_uid, target)
            store.release(conn, guest_uid, now=moment)
            return DispatchOutcome("fallido", detail="guest:rechazo")
        except (GarenaTransportError, GarenaServerError) as exc:
            store.drop_reservation(conn, guest_uid, target)
            store.release(conn, guest_uid, now=moment)
            return DispatchOutcome("pendiente", detail=str(exc))

        store.mark_success(conn, guest_uid, target, order_id, now=moment)
        return DispatchOutcome(
            "enviado", transaction_id=_transaction_id(response, endpoint)
        )

    @staticmethod
    def _refresh_token_from_blob(row) -> str | None:
        """``refreshToken`` del JSON cifrado, si el blob se puede leer.

        Un blob ilegible no invalida el guest: se cae al token de la columna y
        el refresh decide. Un blob sin ``refreshToken`` devuelve ``None``.
        """
        encrypted = str(row["token_blob_cifrado"] or "")
        if not encrypted:
            return None
        try:
            raw = crypto.decrypt(encrypted, version=row["key_version"])
            payload = json.loads(raw)
        except Exception:
            return None
        if not isinstance(payload, dict):
            return None
        token = str(payload.get("refreshToken") or "").strip()
        return token or None

    def _renew(self, guest_uid, row, refresh_token: str) -> "refresh_mod.RefreshOutcome":
        """T-48: refresco por la estrategia declarada en el YAML."""
        mode = refresh_mod.mode_of(self._endpoints())
        password = self._password_of(row) if mode == "credencial" else ""
        return refresh_mod.renew(
            self._client,
            modo=mode,
            refresh_token=refresh_token,
            uid=str(guest_uid),
            password=password,
            retries=self._refresh_retries,
        )

    def _endpoints(self):
        try:
            return garena.load_endpoints(getattr(self._client, "_path", None))
        except Exception:
            return {}

    @staticmethod
    def _password_of(row) -> str:
        """Descifra la contraseña del invitado. Un fallo se trata como ausente."""
        encrypted = str(row["guest_password"] or "")
        if not encrypted:
            return ""
        try:
            return crypto.decrypt(encrypted, version=row["key_version"])
        except Exception:
            return ""


__all__ = [
    "DispatchOutcome",
    "GuestPoolWorker",
    "MAX_GUESTS_PER_ORDER",
    "MAX_REFRESH_RETRIES",
    "REFRESH_AT_FRACTION",
    "needs_refresh",
]
