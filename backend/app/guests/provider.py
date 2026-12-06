"""T-10 — el pool de guests como ``LikeProvider`` de medicion.

Envuelve el adaptador T-08 para que el flujo web (``app.credits.send_likes``)
use el mismo pipeline canonico (``submit_request``) sin un segundo motor.

Declaracion honesta:

* ``performs_real_side_effects = True`` y ``authorized = False``: el pool no es
  un contrato con un tercero (``authorization='tolerated'``). La puerta propia
  del pool (endpoints capturados, clave, canario verde, cortacircuitos e
  interruptor) es la que decide, y se consulta en cada pedido.
* ``request_likes`` **nunca** confirma: devuelve ``ACEPTADO`` con
  ``reported_likes=entregados``. La confirmacion la produce la lectura del
  contador por la via independiente (T-09) en ``app.credits``.
"""

from __future__ import annotations

from ..providers.base import (
    CounterReading,
    DispatchResult,
    LikeProvider,
    ProviderError,
)
from ..providers.capabilities import Capability, ProviderCapabilities
from ..domain import ProviderOutcome
from .adapter import GuestPoolAdapter

#: Estados del adaptador que significan "no se envio nada": fallo limpio.
CLEAN_REFUSALS = frozenset(
    {"sin_capacidad", "pendiente", "deshabilitado", "pausado", "ocupado", "rechazado", "fallido"}
)


def _adapter_regions(adapter) -> tuple[str, ...]:
    from .importer import allowed_regions

    try:
        return tuple(allowed_regions())
    except Exception:
        return ()


class GuestPoolProvider(LikeProvider):
    key = "ff-guests"
    display_name = "Pool de invitados (medicion)"
    version = "1"
    supports_reading = True
    supports_dispatch = True
    performs_real_side_effects = True
    authorized = False
    authorization_reference = ""
    requires_player_password = False
    kind = "guest_pool"

    def __init__(self, *, adapter: GuestPoolAdapter | None = None, counter=None) -> None:
        self._adapter = adapter or GuestPoolAdapter()
        self._counter = counter
        #: Ultimo resultado del adaptador, para que el llamador sepa cuantos
        #: likes se entregaron de verdad (nunca se infiere del 2xx).
        self.last_result = None
        #: T-49: resultado agregado cuando la cadena incluye la API externa.
        self.last_chain = None

    # -- puerta -------------------------------------------------------- #
    def gate(self) -> tuple[bool, str]:
        return self._adapter.dispatch_allowed()

    def payment_allowed(self) -> tuple[bool, str]:
        """Puerta del dinero (T-57): distinta del despacho de prueba."""
        return self._adapter.payment_allowed()

    # -- capacidades declaradas ---------------------------------------- #
    def _routes_independent(self) -> bool:
        """La lectura solo es independiente si su ruta no es la del envio."""
        from .counter import IndependentCounter

        try:
            IndependentCounter(endpoints_path=getattr(self._adapter, "_endpoints_path", None))._assert_independent()
        except Exception:
            return False
        return True

    def declared_capabilities(self) -> ProviderCapabilities:
        caps = {Capability.READ_COUNTER, Capability.DISPATCH}
        if self._routes_independent():
            caps.add(Capability.INDEPENDENT_VERIFICATION)
        return ProviderCapabilities(
            capabilities=frozenset(caps),
            regions=tuple(_adapter_regions(self._adapter)),
        )

    # -- lectura ------------------------------------------------------- #
    def read_counter(self, uid: str, region: str) -> CounterReading:
        from .counter import CounterUnavailable, NotIndependentRoute

        try:
            reading = self._reader().read(uid, region)
        except (CounterUnavailable, NotIndependentRoute) as exc:
            raise ProviderError("respuesta_no_interpretable", str(exc)) from exc
        return CounterReading(
            uid=reading.uid,
            region=reading.region,
            likes=int(reading.likes),
            source="garena-profile",
            raw=reading.to_dict(),
        )

    def _reader(self):
        if self._counter is None:
            from .counter import IndependentCounter

            self._counter = IndependentCounter()
        return self._counter

    # -- despacho ------------------------------------------------------ #
    def request_likes(
        self,
        uid: str,
        region: str,
        amount: int,
        *,
        dry_run: bool,
        operation_id: str = "",
    ) -> DispatchResult:
        if dry_run:
            return DispatchResult(
                outcome=ProviderOutcome.SIMULADO,
                requested_amount=int(amount),
                error_code="dry_run",
                error_message="Pedido de laboratorio: no se envio nada.",
            )
        result = self._dispatch(
            order_id=operation_id or f"op-{uid}",
            uid=uid,
            region=region,
            amount=int(amount),
        )
        self.last_result = result
        if result.status in CLEAN_REFUSALS:
            # Nada salio: fallo definitivo, reembolsable.
            raise ProviderError(
                "salida_no_configurada",
                f"El pool no despacho ({result.status}: {result.detail or 'sin detalle'}).",
            )
        if result.status == "incierto":
            raise ProviderError(
                "conexion_interrumpida",
                f"Resultado incierto del pool ({result.detail or 'sin detalle'}).",
            )
        return DispatchResult(
            outcome=ProviderOutcome.ACEPTADO,
            requested_amount=int(amount),
            provider_request_id=result.transaction_id or "",
            reported_likes=int(result.entregados),
            raw_response={
                "status": result.status,
                "solicitados": result.solicitados,
                "entregados": result.entregados,
                "faltantes": result.faltantes,
                "detail": result.detail,
            },
        )


    def _dispatch(self, *, order_id: str, uid: str, region: str, amount: int):
        """T-49: respeta ``GUESTS_DELIVERY_CHAIN`` (default: solo pool)."""
        from .chain import chain_from_env, deliver

        if "external" not in chain_from_env():
            return self._adapter.dispatch(
                order_id=order_id, uid=uid, region=region, amount=amount
            )
        result = deliver(
            order_id=order_id,
            uid=uid,
            region=region,
            amount=amount,
            pool=lambda *, amount: self._adapter.dispatch(
                order_id=order_id, uid=uid, region=region, amount=amount
            ),
        )
        self.last_chain = result
        return result


__all__ = ["CLEAN_REFUSALS", "GuestPoolProvider"]
