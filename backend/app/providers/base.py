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
from .capabilities import NO_CAPABILITIES, ProviderCapabilities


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
    """

    outcome: ProviderOutcome
    http_status: int | None = None
    latency_ms: int | None = None
    error_code: str = ""
    error_message: str = ""
    raw_response: dict = field(default_factory=dict)
    requested_amount: int = 0


class ProviderError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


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
        self, uid: str, region: str, amount: int, *, dry_run: bool
    ) -> DispatchResult:
        """Ask the provider to add ``amount`` likes.

        When ``dry_run`` is true the adapter must perform no side effect and
        return ``ProviderOutcome.SIMULADO``.
        """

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
