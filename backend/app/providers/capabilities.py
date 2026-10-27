"""Explicit provider capabilities, packages and cost estimates.

This module exists because of one hard rule: **nothing is compatible by
default**. A provider that does not *declare* a region, a package or a
capability is treated as not offering it. Silence is never consent.

The classes here are deliberately small and frozen. They describe what a
provider claims, not what it does; the :mod:`app.providers.gateway` module is
what acts on those claims.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Capability(str, Enum):
    """A distinct thing a provider may or may not be able to do.

    Capabilities are additive: a provider declares the set it supports. An
    empty set means "we know nothing", which the gateway reads as "cannot do
    it", never as "probably can".
    """

    #: Read the player's like counter. Required for independent verification.
    READ_COUNTER = "read_counter"
    #: Perform a real like delivery (a side effect).
    DISPATCH = "dispatch"
    #: Determine the region of a UID without being told.
    REGION_DETECTION = "region_detection"
    #: Publish a catalog of packages with their like counts.
    PACKAGE_CATALOG = "package_catalog"
    #: Publish a price, so a cost can be estimated before executing.
    COST_ESTIMATE = "cost_estimate"
    #: Validate that a UID exists before spending anything.
    UID_VALIDATION = "uid_validation"
    #: Query the state of a previously submitted operation (read-only).
    STATUS_QUERY = "status_query"
    #: Honour an idempotency key so a retry cannot double-charge.
    IDEMPOTENCY = "idempotency"
    #: Expose a counter reading that does not come from the dispatch path
    #: itself. Only such a reading can confirm a delivery.
    INDEPENDENT_VERIFICATION = "independent_verification"


@dataclass(frozen=True)
class Package:
    """One purchasable like package.

    ``price_minor`` is in the currency's minor unit (cents). ``None`` means the
    price is **not published**, which the gateway treats as "cannot estimate",
    not as "free".
    """

    code: str
    likes: int
    price_minor: int | None = None
    currency: str = ""
    notes: str = ""

    @property
    def price_known(self) -> bool:
        return self.price_minor is not None and bool(self.currency)

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "likes": self.likes,
            "price_minor": self.price_minor,
            "currency": self.currency,
            "price_known": self.price_known,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class CostEstimate:
    """What it would cost to ask for ``amount`` likes.

    ``known`` is the field that matters. When it is ``False`` the gateway
    refuses to proceed: the task requires a cost to be presented *before* a
    real operation, and an unpublished price makes that impossible.
    """

    amount: int
    price_minor: int | None = None
    currency: str = ""
    known: bool = False
    package_code: str = ""
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "amount": self.amount,
            "price_minor": self.price_minor,
            "currency": self.currency,
            "known": self.known,
            "package_code": self.package_code,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class ProviderCapabilities:
    """A provider's self-declaration. Immutable and explicit.

    ``regions`` empty means "does not declare any region", and the gateway will
    refuse every region for that provider. It is never read as "all regions".
    """

    capabilities: frozenset[Capability] = field(default_factory=frozenset)
    regions: tuple[str, ...] = ()
    packages: tuple[Package, ...] = ()

    def supports(self, capability: Capability) -> bool:
        return capability in self.capabilities

    def normalized_regions(self) -> tuple[str, ...]:
        """Uppercase, de-duplicated, order-preserving region codes."""
        seen: dict[str, None] = {}
        for code in self.regions:
            if code:
                seen[str(code).strip().upper()] = None
        return tuple(seen)

    def supports_region(self, region: str) -> bool:
        """True only when the region is *explicitly* declared."""
        if not region:
            return False
        return str(region).strip().upper() in self.normalized_regions()

    def package(self, code: str) -> Package | None:
        for pkg in self.packages:
            if pkg.code == code:
                return pkg
        return None

    def to_dict(self) -> dict:
        return {
            "capabilities": sorted(c.value for c in self.capabilities),
            "regions": list(self.normalized_regions()),
            "packages": [p.to_dict() for p in self.packages],
        }


#: The empty declaration. A provider built on this can do nothing, by design.
NO_CAPABILITIES = ProviderCapabilities()
