"""The evidence contract for a dispatch (M51).

M50 introduced ``dispatch_ref`` as "evidence that a dispatch happened". M51
audits that idea and finds it too weak: a bare string is whatever the caller
typed. Anyone can pass ``dispatch_ref="op-42"`` and, before this module, obtain
a *confirmed* result for a delivery that never happened.

This module makes the strength of the evidence explicit and typed, so a caller
cannot launder a claim into a confirmation:

* ``NONE``         — no dispatch is claimed at all.
* ``CALLER_CLAIM`` — a reference supplied by *our own caller*. It is a claim,
  not proof: it is not tied to anything the provider produced. It can never
  confirm.
* ``PROVIDER_ACK`` — an identifier the *provider itself* returned in its
  response to our dispatch. It proves the provider acknowledged an operation,
  and it must correspond to the requested (uid, region) and be fresh. This is
  the strongest evidence available today.
* ``SIGNED``       — a provider-signed attestation whose signature we verify
  with a key the provider publishes. **No audited provider offers this**, so
  the kind exists to be honest about the gap rather than to be faked: a
  ``SIGNED`` evidence with ``signature_verified=False`` confirms nothing.

Design rules
------------
* **A caller-supplied reference is never sufficient.** Only evidence the
  provider produced (and, for ``SIGNED``, that we verified) may confirm.
* **Evidence is about a specific operation.** It carries the uid/region it
  refers to; evidence for another account does not confirm this one.
* **Stale or out-of-order evidence does not confirm.** An acknowledgement that
  arrives long after the reading it is supposed to explain is not usable.
* **Fail closed.** An unknown kind, a missing reference, an unverified
  signature: all resolve to "cannot confirm".
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from enum import Enum


class EvidenceKind(str, Enum):
    """How strong a piece of dispatch evidence is. Ordered weakest to strongest."""

    NONE = "none"
    CALLER_CLAIM = "caller_claim"
    PROVIDER_ACK = "provider_ack"
    SIGNED = "signed"


#: Maximum age of an acknowledgement, in seconds, relative to the reading it is
#: meant to explain. An ack older than this cannot be linked to that reading.
MAX_EVIDENCE_AGE_SECONDS = 600


@dataclass(frozen=True)
class DispatchEvidence:
    """A typed claim that an operation reached the provider.

    Only :attr:`can_confirm` evidence may support a *confirmed* result. Every
    other field is context used to decide that, never a substitute for it.
    """

    kind: EvidenceKind = EvidenceKind.NONE
    #: The reference itself. Empty for ``NONE``.
    reference: str = ""
    #: The account this evidence is about. Must match the reading's uid.
    uid: str = ""
    #: The region this evidence is about. Must match the reading's region.
    region: str = ""
    #: Which provider produced it (empty for a caller claim).
    provider: str = ""
    #: When we received the acknowledgement.
    received_at: dt.datetime | None = None
    #: Only meaningful for ``SIGNED``: whether the signature checked out.
    signature_verified: bool = False

    # ------------------------------------------------------------------ #
    # Strength
    # ------------------------------------------------------------------ #
    @property
    def can_confirm(self) -> bool:
        """Whether this evidence may support a confirmed result *at all*.

        This says nothing about whether it matches a particular operation or is
        fresh; :meth:`validate` checks that. It only answers "is the *kind*
        strong enough to ever confirm".
        """
        if self.kind is EvidenceKind.SIGNED:
            # A signature we did not verify proves nothing.
            return self.signature_verified and bool(self.reference)
        if self.kind is EvidenceKind.PROVIDER_ACK:
            return bool(self.reference)
        return False

    # ------------------------------------------------------------------ #
    # Validity against a concrete operation
    # ------------------------------------------------------------------ #
    def validate(
        self,
        *,
        uid: str,
        region: str,
        now: dt.datetime | None = None,
        max_age_seconds: int = MAX_EVIDENCE_AGE_SECONDS,
    ) -> tuple[bool, str]:
        """Check this evidence against the operation it is meant to explain.

        Returns ``(ok, reason)``. ``ok`` is ``True`` only when the evidence is
        strong enough, refers to the same account, and is fresh enough.
        """
        if not self.can_confirm:
            return False, self._weak_reason()

        if self.uid and uid and self.uid != uid:
            return False, (
                "La evidencia se refiere a otro UID; no puede atribuirse a esta "
                "operacion."
            )
        if not self.uid:
            return False, (
                "La evidencia no declara a que UID corresponde; no se puede "
                "vincular a esta operacion."
            )

        want_region = (region or "").strip().upper()
        got_region = (self.region or "").strip().upper()
        if got_region and want_region and got_region != want_region:
            return False, (
                "La evidencia pertenece a otra region; no es comparable con esta "
                "lectura."
            )
        if not got_region:
            return False, (
                "La evidencia no declara la region; no se puede vincular a esta "
                "operacion."
            )

        if self.received_at is not None:
            moment = now or dt.datetime.now(dt.timezone.utc)
            got = self.received_at
            if got.tzinfo is None:
                got = got.replace(tzinfo=dt.timezone.utc)
            age = (moment - got).total_seconds()
            if age > max_age_seconds:
                return False, (
                    f"La evidencia llego hace {int(age)}s; supera el limite de "
                    f"{max_age_seconds}s y no puede vincularse a esta lectura."
                )
            if age < 0:
                return False, (
                    "La evidencia esta fechada en el futuro; no es utilizable."
                )
        else:
            return False, (
                "La evidencia no declara cuando se recibio; sin marca temporal no "
                "se puede comprobar su frescura."
            )

        return True, "Evidencia del proveedor verificada y vinculada a la operacion."

    def _weak_reason(self) -> str:
        if self.kind is EvidenceKind.NONE:
            return (
                "No hay evidencia de envio; el aumento (si lo hay) no se atribuye "
                "a esta operacion."
            )
        if self.kind is EvidenceKind.CALLER_CLAIM:
            return (
                "La referencia la aporta el propio llamador; no es prueba de que "
                "el proveedor haya ejecutado nada."
            )
        if self.kind is EvidenceKind.SIGNED:
            return (
                "La evidencia se declara firmada pero la firma no se ha verificado; "
                "no se acepta como prueba."
            )
        return "Evidencia insuficiente para confirmar."

    def to_dict(self) -> dict:
        return {
            "kind": self.kind.value,
            "reference": self.reference,
            "uid": self.uid,
            "region": self.region,
            "provider": self.provider,
            "received_at": self.received_at.isoformat() if self.received_at else None,
            "signature_verified": self.signature_verified,
            "can_confirm": self.can_confirm,
        }


#: The empty evidence: nothing claimed, nothing provable.
NO_EVIDENCE = DispatchEvidence(kind=EvidenceKind.NONE)


def caller_claim(reference: str, *, uid: str = "", region: str = "") -> DispatchEvidence:
    """Wrap a caller-supplied reference. Explicitly *not* proof of dispatch."""
    return DispatchEvidence(
        kind=EvidenceKind.CALLER_CLAIM,
        reference=str(reference or "")[:128],
        uid=str(uid or "")[:32],
        region=str(region or "").upper()[:8],
    )


def provider_ack(
    reference: str,
    *,
    uid: str,
    region: str,
    provider: str,
    received_at: dt.datetime | None = None,
) -> DispatchEvidence:
    """Wrap an identifier the provider itself returned in its response."""
    return DispatchEvidence(
        kind=EvidenceKind.PROVIDER_ACK,
        reference=str(reference or "")[:128],
        uid=str(uid or "")[:32],
        region=str(region or "").upper()[:8],
        provider=str(provider or "")[:64],
        received_at=received_at,
    )


def evidence_from_dispatch(
    *,
    provider_request_id: str,
    uid: str,
    region: str,
    provider: str,
    accepted: bool,
    received_at: dt.datetime | None = None,
) -> DispatchEvidence:
    """Build evidence from what a provider actually returned.

    A provider that *accepted* the operation but returned **no** identifier has
    given us an acknowledgement we cannot point to: there is no verifiable
    execution evidence, so the result is not confirmable. That case yields
    :data:`NO_EVIDENCE`, never a fabricated reference.
    """
    if not accepted:
        return NO_EVIDENCE
    if not provider_request_id:
        return NO_EVIDENCE
    return provider_ack(
        provider_request_id,
        uid=uid,
        region=region,
        provider=provider,
        received_at=received_at,
    )


__all__ = [
    "DispatchEvidence",
    "EvidenceKind",
    "MAX_EVIDENCE_AGE_SECONDS",
    "NO_EVIDENCE",
    "caller_claim",
    "evidence_from_dispatch",
    "provider_ack",
]
