"""Provider abstraction.

A provider is anything that can (a) read a like counter and (b) request an
increase. Splitting those two capabilities is deliberate: verification must be
able to run *independently* of the component that performs the side effect, so
that a provider cannot mark its own homework.

Nothing in this package talks to Garena or to any unlicensed third party. The
only shipped adapter is ``simulated``. Adding a real adapter requires that the
service has public documentation and terms of use that permit this use; see
``docs/providers-comparison.md`` for the evaluation record.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field

from ..domain import ProviderOutcome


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

    def describe(self) -> dict:
        return {
            "key": self.key,
            "display_name": self.display_name,
            "version": self.version,
            "supports_reading": self.supports_reading,
            "supports_dispatch": self.supports_dispatch,
            "regions": list(self.regions),
        }
