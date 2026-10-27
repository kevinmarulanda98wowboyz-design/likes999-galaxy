"""Decoupled interfaces for future external integrations.

Nothing here talks to a network. These are the *seams*: abstract contracts plus
an in-memory fake, so a future adapter can be written against a tested shape
without changing the core. No endpoint, credential or provider is invented.

Three seams are defined:

* :class:`NotificationChannel` — outbound notifications (a WhatsApp-compatible
  integration would implement this).
* :class:`RewardProvider` — a future ads/rewards integration.
* :class:`LikeProviderAdapter` marker — already exists in ``providers.base``;
  referenced here only so the documentation has one place to point at.

Why fakes and not stubs
-----------------------
A fake that records what it was asked to send lets tests assert the *contract*
now (ordering, redaction, no secrets in payloads) without any real integration.
That is what makes the seam trustworthy later.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field


@dataclass(frozen=True)
class OutboundMessage:
    """One notification to deliver.

    ``recipient`` is an opaque address (a chat id, a phone hash). ``body`` must
    already be safe to show a human: no tokens, no credentials. Adapters must not
    add secrets to it.
    """

    recipient: str
    body: str
    #: Free-form template name, so an adapter can pick formatting.
    template: str = ""
    #: Values the template needs. Never place secrets here.
    context: dict = field(default_factory=dict)


class NotificationChannel(abc.ABC):
    """Outbound notification seam.

    A WhatsApp-compatible integration would implement this. It is **not**
    implemented here, and no assumption is made about whether a given messaging
    API permits operating inside arbitrary groups — that must be verified
    against the provider's own policy before any adapter is written.
    """

    key: str = "abstract"
    display_name: str = "Abstract notification channel"
    #: True when the channel actually delivers something outside the process.
    performs_real_side_effects: bool = False
    #: True when the integration has been explicitly authorized, with a
    #: reference. Defaults to False so a new adapter is inert.
    authorized: bool = False
    authorization_reference: str = ""

    @abc.abstractmethod
    def send(self, message: OutboundMessage) -> bool:
        """Deliver ``message``. Return True on acceptance, never raise on
        a normal delivery failure (return False instead)."""


class RewardProvider(abc.ABC):
    """Rewards/ads seam. Subject to the ad provider's own policies.

    Not implemented. Defined so a future integration has a contract and so the
    core never grows a dependency on a specific ad network.
    """

    key: str = "abstract"
    display_name: str = "Abstract reward provider"
    performs_real_side_effects: bool = False
    authorized: bool = False
    authorization_reference: str = ""

    @abc.abstractmethod
    def grant(self, *, participant_ref: str, amount: int, reason: str) -> bool:
        """Grant a reward. Return True when granted, False otherwise."""


class RecordingNotificationChannel(NotificationChannel):
    """In-memory fake used by tests. Performs no side effect."""

    key = "recording"
    display_name = "Canal de prueba (en memoria)"

    def __init__(self) -> None:
        self.sent: list[OutboundMessage] = []

    def send(self, message: OutboundMessage) -> bool:
        self.sent.append(message)
        return True


class RecordingRewardProvider(RewardProvider):
    """In-memory fake used by tests. Performs no side effect."""

    key = "recording"
    display_name = "Recompensas de prueba (en memoria)"

    def __init__(self) -> None:
        self.granted: list[tuple[str, int, str]] = []

    def grant(self, *, participant_ref: str, amount: int, reason: str) -> bool:
        self.granted.append((participant_ref, amount, reason))
        return True
