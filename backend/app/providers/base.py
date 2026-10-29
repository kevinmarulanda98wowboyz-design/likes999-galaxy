"""Provider abstraction.

A provider is anything that can (a) read a like counter and (b) request an
increase. Splitting those two capabilities is deliberate: verification must be
able to run *independently* of the component that performs the side effect, so
that a provider cannot mark its own homework.

Nothing in this package talks to Garena or to any unlicensed third party. The
only shipped adapter is ``simulated``. Adding a real adapter requires that the
service has public documentation and terms of use that permit this use; see
``docs/PROVIDERS.md`` for the evaluation record.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field

from ..domain import ProviderOutcome
from .capabilities import NO_CAPABILITIES, Capability, ProviderCapabilities


@dataclass
class CounterReading:
    """A measured like counter for a (uid, region)."""

    uid: str
    region: str
    likes: int
    source: str
    raw: dict = field(default_factory=dict)


@dataclass
class DispatchResult:
    """Outcome of asking a provider to add likes.

    ``outcome == ACEPTADO`` means the provider *accepted* the operation. It is
    explicitly not evidence that likes were added; only verification decides
    that.

    ``provider_request_id`` is the provider's own identifier for the operation,
    when it returns one. It exists so a later status query or a support ticket
    can refer to the *same* operation instead of a re-sent one.

    ``reported_likes`` is the amount the provider *claims* it delivered. It is a
    claim, never a measurement: it is recorded for audit and for the
    "provider says X, we measured Y" comparison, and it can never, on its own,
    move a request to ``confirmado``.
    """

    outcome: ProviderOutcome
    http_status: int | None = None
    latency_ms: int | None = None
    error_code: str = ""
    error_message: str = ""
    raw_response: dict = field(default_factory=dict)
    requested_amount: int = 0
    #: The provider's own operation id, when it returns one. Empty if unknown.
    provider_request_id: str = ""
    #: What the provider *claims* it delivered. Not a measurement.
    reported_likes: int | None = None


@dataclass
class StatusQueryResult:
    """Read-only answer to "what happened to operation X?".

    A status query is a *read*: it must never change anything on the provider's
    side and must never be a disguised re-dispatch. ``state`` is the provider's
    word for where the operation stands; ``reported_likes`` remains a claim.
    """

    request_id: str
    #: Free-form provider state, e.g. ``pendiente``/``aceptado``/``fallido``.
    state: str
    detail: str = ""
    reported_likes: int | None = None
    http_status: int | None = None
    latency_ms: int | None = None
    raw_response: dict = field(default_factory=dict)


class ProviderError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


#: Estados normalizados de una respuesta de proveedor (M64).
#:
#: Existen para no confundir cuatro cosas distintas: el trabajo corrio bien
#: dentro del simulador, la operacion externa se confirmo, fallo de forma
#: definitiva, o quedo inconclusa. ``SIMULATED_SUCCESS`` nunca es
#: ``SUCCESS_CONFIRMED``.
STATUS_SIMULATED_SUCCESS = "SIMULATED_SUCCESS"
STATUS_SUCCESS_CONFIRMED = "SUCCESS_CONFIRMED"
STATUS_AUTH_FAILED = "AUTH_FAILED"
STATUS_RATE_LIMITED = "RATE_LIMITED"
STATUS_SERVER_ERROR = "SERVER_ERROR"
STATUS_INVALID_RESPONSE = "INVALID_RESPONSE"
STATUS_INCONCLUSIVE = "INCONCLUSIVE"

RESPONSE_STATUSES: tuple[str, ...] = (
    STATUS_SIMULATED_SUCCESS,
    STATUS_SUCCESS_CONFIRMED,
    STATUS_AUTH_FAILED,
    STATUS_RATE_LIMITED,
    STATUS_SERVER_ERROR,
    STATUS_INVALID_RESPONSE,
    STATUS_INCONCLUSIVE,
)


@dataclass
class ResponseResult:
    """Respuesta tipada y normalizada de un proveedor.

    Separa lo que se observo en el transporte (``http_status``), lo que dijo el
    proveedor (``provider_code``) y lo que nosotros concluimos (``status``,
    ``confirmed``). ``simulated`` es obligatorio en la practica: un resultado de
    laboratorio lo declara para que nunca se lea como una entrega real.
    """

    status: str
    message: str = ""
    http_status: int | None = None
    provider_code: str = ""
    #: Solo True cuando la operacion externa esta confirmada. Nunca por un 200.
    confirmed: bool = False
    #: True cuando el resultado proviene del simulador.
    simulated: bool = True
    #: True cuando un reintento tecnico tiene sentido (5xx, timeout, 429).
    retryable: bool = False
    #: Carga cruda, ya redactada por quien la produzca.
    raw: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.status not in RESPONSE_STATUSES:
            raise ValueError(
                f"status desconocido: {self.status!r}. Validos: {list(RESPONSE_STATUSES)}."
            )
        # Un resultado simulado no puede declararse confirmado: eso seria
        # atribuir una entrega real a una simulacion.
        if self.simulated and self.confirmed:
            raise ValueError(
                "un ResponseResult simulado no puede tener confirmed=True: "
                "una simulacion no confirma una entrega real."
            )

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "message": self.message,
            "http_status": self.http_status,
            "provider_code": self.provider_code,
            "confirmed": self.confirmed,
            "simulated": self.simulated,
            "retryable": self.retryable,
            "raw": self.raw,
        }


class LikeProvider(abc.ABC):
    """Interface every provider adapter must implement."""

    #: Stable key used in config and stored on each request.
    key: str = "abstract"
    #: Human-readable name for the admin panel.
    display_name: str = "Abstract provider"
    #: Adapter version, recorded per request for auditability.
    version: str = "0"
    #: True when the adapter can read counters (enables verification).
    supports_reading: bool = False
    #: True when the adapter can perform a real side effect.
    supports_dispatch: bool = False
    #: Regions the provider claims to serve, uppercase. Empty means "unknown".
    regions: tuple[str, ...] = ()

    # ------------------------------------------------------------------ #
    # Integration contract (Phase 3)
    # ------------------------------------------------------------------ #
    #: True when the adapter performs a *real* side effect (a genuine like
    #: dispatch). The ``simulated`` adapter sets this to ``False`` because it
    #: only mutates an in-memory counter. Any adapter that talks to a real
    #: service MUST set this to ``True``, and then the contract below applies.
    performs_real_side_effects: bool = False

    #: Explicit authorization to perform real side effects. Defaults to
    #: ``False`` so a new adapter is inert until someone deliberately flips it
    #: *and* records where the authorization comes from. The service refuses to
    #: dispatch a real side effect while this is ``False``.
    authorized: bool = False

    #: Where the authorization is documented: a URL, a ticket id, or the
    #: contract clause. Must be non-empty whenever ``authorized`` is ``True``;
    #: an authorization nobody can point at is not an authorization.
    authorization_reference: str = ""

    #: True when the adapter needs the player's password. The project forbids
    #: this outright, so ``register`` rejects any adapter that sets it.
    requires_player_password: bool = False

    #: Explicit self-declaration of what this provider can do, in which
    #: regions, with which packages. Defaults to "nothing", so a new adapter is
    #: inert until its author states what it supports. See
    #: ``app/providers/capabilities.py``.
    capabilities: "ProviderCapabilities" = NO_CAPABILITIES

    @abc.abstractmethod
    def read_counter(self, uid: str, region: str) -> CounterReading:
        """Return the current like counter. Raises ``ProviderError`` on failure."""

    @abc.abstractmethod
    def request_likes(
        self,
        uid: str,
        region: str,
        amount: int,
        *,
        dry_run: bool,
        operation_id: str = "",
    ) -> DispatchResult:
        """Ask the provider to add ``amount`` likes.

        When ``dry_run`` is true the adapter must perform no side effect and
        return ``ProviderOutcome.SIMULADO``.

        ``operation_id`` is an optional, caller-supplied id for *this*
        operation. An adapter that supports idempotency may use it to return the
        recorded outcome of a repeated call instead of acting twice; an adapter
        that does not may ignore it.
        """

    def query_status(self, request_id: str) -> StatusQueryResult:
        """Read the state of a previously submitted operation.

        Read-only by contract. The default implementation **fails closed**: a
        provider that has not explicitly declared the ``STATUS_QUERY``
        capability cannot answer, and pretending otherwise would invite a
        re-dispatch disguised as a check. Adapters that really support it must
        override this *and* declare ``Capability.STATUS_QUERY``.
        """
        if Capability.STATUS_QUERY not in self.declared_capabilities().capabilities:
            raise ProviderError(
                "estado_no_soportado",
                f"El proveedor '{self.key}' no declara la capacidad de consultar "
                "el estado de una operacion; no se consulta nada.",
            )
        raise ProviderError(
            "estado_no_implementado",
            f"El proveedor '{self.key}' declara STATUS_QUERY pero no implementa "
            "query_status().",
        )

    def declared_capabilities(self) -> "ProviderCapabilities":
        """The capability declaration, with ``regions`` kept in sync.

        Adapters historically declared regions via the ``regions`` class
        attribute. To avoid a silent behaviour change, an adapter that sets
        ``regions`` but leaves ``capabilities`` empty gets its regions copied
        across. Capabilities themselves are **never** inferred: only the
        provider's own declaration counts.
        """
        caps = self.capabilities
        if not caps.regions and self.regions:
            return ProviderCapabilities(
                capabilities=caps.capabilities,
                regions=tuple(self.regions),
                packages=caps.packages,
            )
        return caps

    def describe(self) -> dict:
        return {
            "key": self.key,
            "display_name": self.display_name,
            "version": self.version,
            "supports_reading": self.supports_reading,
            "supports_dispatch": self.supports_dispatch,
            "regions": list(self.regions),
            "performs_real_side_effects": self.performs_real_side_effects,
            "authorized": self.authorized,
            "authorization_reference": self.authorization_reference,
            "requires_player_password": self.requires_player_password,
            "capabilities": self.declared_capabilities().to_dict(),
        }
