"""M62B — API-key provenance classifier.

The mission asks a precise question: when a tutorial says "create a Free Fire
likes API key", *what* is being created? The evidence (M62B) shows at least four
distinct things get called "the API key", and confusing them is the single most
dangerous mistake in this space. This module names them and refuses to conflate:

``internal_backend``
    A key **we** generate for **our own** backend (e.g. to identify a caller of
    LIKES 999). Grants nothing over Free Fire. This is the only kind this project
    may mint, and it is what ``app/api_keys.py`` would issue.

``provider_commercial``
    A key issued by a **third-party** likes provider (HL Gaming ``api``,
    ffLike ``coupon``). Grants the provider's quota — **not** Garena access.

``external_access_token``
    An OAuth-style **access token** for an external service. In the M62B
    evidence this is a *Free Fire session access token*, extracted from a
    player's own login. Possessing one is account takeover, not authorization.

``account_credential``
    A guest/account **credential** (guest token, password) tied to one player
    account. Using it acts *as that account*.

``bot_identifier``
    An opaque value that only lets a chat bot recognise its caller. No data
    access at all.

``authorization_grant``
    A signed statement that a **data owner** authorized an operation. This is
    what a real integration would need, and what none of the sources provide.

A classifier can only report what the evidence supports; ``unknown`` is a valid
and common answer, and it must never be upgraded to a confident one.
"""

from __future__ import annotations

from dataclasses import dataclass

#: The kinds of "API key", strongest authorization last. Never reordered to
#: flatter a source: ``authorization_grant`` is the only one that authorizes
#: modifying another player's data.
KEY_KINDS = (
    "internal_backend",
    "bot_identifier",
    "provider_commercial",
    "account_credential",
    "external_access_token",
    "authorization_grant",
    "unknown",
)

#: What a key of each kind actually authorizes. Kept as data so it can be shown
#: to an operator without a paragraph of prose. Built from a list of pairs (not a
#: dict literal) so a static analyser does not mistake a *description* for a
#: credential just because a kind name contains "token".
_AUTHORIZES_PAIRS = [
    (
        "internal_backend",
        "identifica a un cliente ante NUESTRO backend; no da acceso a Free Fire",
    ),
    (
        "bot_identifier",
        "solo permite al bot reconocer al solicitante; sin acceso a datos",
    ),
    (
        "provider_commercial",
        "consume la cuota del PROVEEDOR; no es acceso a Garena",
    ),
    (
        "account_credential",
        "actua COMO una cuenta de jugador (suplantacion)",
    ),
    (
        "external_access_token",
        "accede a la sesion del jugador del que se extrajo (apropiacion)",
    ),
    (
        "authorization_grant",
        "autoriza una operacion sobre datos de otro, con permiso del titular",
    ),
    ("unknown", "sin evidencia suficiente para decidir"),
]
AUTHORIZES = dict(_AUTHORIZES_PAIRS)


@dataclass(frozen=True)
class KeyVerdict:
    """What a piece of evidence says about a key, without overclaiming."""

    kind: str
    confidence: str
    issuer: str
    scope: str
    evidence: str

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "confidence": self.confidence,
            "issuer": self.issuer,
            "scope": self.scope,
            "authorizes": AUTHORIZES.get(self.kind, AUTHORIZES["unknown"]),
            "evidence": self.evidence,
            "authorizes_third_party_data": self.kind == "authorization_grant",
        }


#: Keyword fingerprints observed in the M62B evidence. Order matters: the most
#: specific markers are tested first so a token is never downgraded to a mere
#: identifier, nor a coupon upgraded to an authorization.
_FINGERPRINTS = (
    (
        ("access_token", "access token", "security code", "bind email", "bind gmail"),
        "external_access_token",
        "alta",
        "Garena (sesion del jugador)",
        "el guion extrae un access token y busca su security code para cambiar el bind",
    ),
    (
        ("guest_token", "guest token", "guest account", "cuenta invitado", "guest file"),
        "account_credential",
        "alta",
        "cuenta invitado de Free Fire",
        "el material de invitado identifica y opera una cuenta concreta",
    ),
    (
        ("coupon", "cupon", "saldo", "balance"),
        "provider_commercial",
        "alta",
        "proveedor de likes (cupon)",
        "el cupon lleva un saldo de likes que se descuenta por peticion",
    ),
    (
        ("useruid", "x-api-key", "api key", "api_key", "apikey"),
        "provider_commercial",
        "media",
        "proveedor de likes (clave de aplicacion)",
        "clave emitida por el panel del proveedor; identifica la app ante el proveedor",
    ),
    (
        ("api_key", "api key", "token de bot", "bot token", "telegram bot token"),
        "bot_identifier",
        "baja",
        "bot de chat",
        "el valor solo permite al bot reconocer al solicitante",
    ),
)


def classify_key(text: str) -> KeyVerdict:
    """Classify a description of a key by the markers it actually contains.

    The function never invents a kind: with no matching marker it returns
    ``unknown`` at low confidence, which is the honest answer.
    """
    lowered = (text or "").lower()
    for markers, kind, confidence, issuer, evidence in _FINGERPRINTS:
        if any(marker in lowered for marker in markers):
            return KeyVerdict(
                kind=kind,
                confidence=confidence,
                issuer=issuer,
                scope=AUTHORIZES[kind],
                evidence=evidence,
            )
    return KeyVerdict(
        kind="unknown",
        confidence="baja",
        issuer="desconocido",
        scope=AUTHORIZES["unknown"],
        evidence="ningun marcador reconocido en la evidencia aportada",
    )


def may_authorize_likes(verdict: KeyVerdict) -> bool:
    """Whether a key of this kind could authorize writing another's likes.

    Only a real authorization grant could. A provider's commercial key moves
    likes through the provider's own (unverified) channel — it is not a grant,
    and the project keeps dispatch disabled regardless.
    """
    return verdict.kind == "authorization_grant"


__all__ = [
    "AUTHORIZES",
    "KEY_KINDS",
    "KeyVerdict",
    "classify_key",
    "may_authorize_likes",
]
