"""M62 — Typed normalisation of provider responses.

The provider ecosystem returns several *shapes* for the same idea ("I added
some likes"). This module turns those shapes into one typed object and, just as
importantly, keeps straight what each number actually is:

* ``likes_before`` / ``likes_after`` — counters, only meaningful with a source.
* ``likes_added``                   — what the provider *claims* it added.
* ``measured_delta``                — after - before, when both are present.
* ``remaining_today``               — a quota figure, provider-defined.

Two rules this module enforces:

1. **Arithmetic is checked, not assumed.** If ``likes_added`` disagrees with
   ``after - before``, that is recorded as a discrepancy, never smoothed over.
2. **A claim is not a confirmation.** Even a perfectly consistent response stays
   ``no_confirmado`` unless an *independent* reading of the counter backs it.
   The provider marking its own homework is not evidence.

Shapes are recognised by their field names, so a new provider is a new ``SHAPES``
entry and nothing else. No endpoint, key or value is invented: a shape only
matches when the fields are actually present.
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: Normalised verification verdict. Deliberately *not* "verificado".
VERDICTS = ("confirmado", "no_confirmado", "incoherente", "incompleto")

#: Field aliases per known shape. Only the names seen in real public docs.
SHAPES: dict[str, dict[str, str]] = {
    # HL Gaming Official / THORYXFF style: "LikesBeforeCommand" family.
    "likes_command": {
        "before": "LikesBeforeCommand",
        "after": "LikesAfterCommand",
        "added": "LikesGivenByAPI",
        "nickname": "PlayerNickname",
        "uid": "UID",
        "status": "status",
    },
    # The user's Example A/B style: human-readable keys.
    "friendly": {
        "success": "Success",
        "before": "Likes Before",
        "after": "Likes After",
        "added": "Likes Added",
        "remaining": "remaining_today",
        "speed": "speed",
        "uid": "UID",
        "region": "region",
    },
    # Token-counting style (Example B): tokens_* + friendly counters.
    "tokens": {
        "tokens_http_success": "tokens_http_success",
        "tokens_used": "tokens_used",
    },
}


def _as_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip().replace(".", "").replace(",", "")
        if text.isdigit():
            return int(text)
    return None


@dataclass
class NormalizedResponse:
    """One provider response, normalised and honest about its own limits."""

    shape: str
    success: bool | None = None
    uid: str = ""
    region: str = ""
    likes_before: int | None = None
    likes_after: int | None = None
    likes_added_claimed: int | None = None
    remaining_today: int | None = None
    tokens_http_success: int | None = None
    tokens_used: int | None = None
    nickname: str = ""
    status: str = ""
    speed: str = ""
    extras: dict = field(default_factory=dict)

    @property
    def measured_delta(self) -> int | None:
        """after - before, only when both counters are present."""
        if self.likes_before is None or self.likes_after is None:
            return None
        return self.likes_after - self.likes_before

    @property
    def arithmetic_consistent(self) -> bool | None:
        """True/False when checkable; None when a term is missing."""
        delta = self.measured_delta
        if delta is None or self.likes_added_claimed is None:
            return None
        return delta == self.likes_added_claimed

    def verdict(self, *, independent_reading: bool = False) -> str:
        """The honest verdict for this response.

        ``confirmado`` needs *two* things: consistent arithmetic **and** an
        independent reading. A response can never confirm itself.
        """
        if self.likes_before is None or self.likes_after is None:
            return "incompleto"
        if self.arithmetic_consistent is False:
            return "incoherente"
        if independent_reading and self.measured_delta and self.measured_delta > 0:
            return "confirmado"
        return "no_confirmado"

    def to_dict(self) -> dict:
        return {
            "shape": self.shape,
            "success": self.success,
            "uid": self.uid,
            "region": self.region,
            "likes_before": self.likes_before,
            "likes_after": self.likes_after,
            "likes_added_claimed": self.likes_added_claimed,
            "measured_delta": self.measured_delta,
            "arithmetic_consistent": self.arithmetic_consistent,
            "remaining_today": self.remaining_today,
            "tokens_http_success": self.tokens_http_success,
            "tokens_used": self.tokens_used,
            "nickname": self.nickname,
            "status": self.status,
            "speed": self.speed,
            "verdict": self.verdict(),
        }


def detect_shape(payload: dict) -> str | None:
    """Which known shape this payload is, by the fields actually present.

    Order matters: the ``tokens`` shape is a superset of ``friendly`` (it carries
    the same counters *and* token counts), so it is tested first. A payload with
    both must not lose its token fields to ``friendly``.
    """
    if not isinstance(payload, dict):
        return None
    if "LikesBeforeCommand" in payload or "LikesAfterCommand" in payload:
        return "likes_command"
    if "tokens_http_success" in payload or "tokens_used" in payload:
        return "tokens"
    if "Likes Before" in payload or "Likes After" in payload:
        return "friendly"
    return None


def normalize(payload: dict) -> NormalizedResponse:
    """Turn a provider payload into a :class:`NormalizedResponse`.

    Unrecognised payloads raise ``ValueError`` instead of being guessed at: a
    response we cannot read is not a response we may act on.
    """
    shape = detect_shape(payload)
    if shape is None:
        raise ValueError("forma_de_respuesta_desconocida")
    aliases = SHAPES[shape]
    out = NormalizedResponse(shape=shape)

    if shape in ("friendly", "tokens"):
        # ``tokens`` carries the friendly counters too; read them from the
        # friendly aliases so no field is lost.
        friendly = SHAPES["friendly"]
        raw_success = payload.get(friendly["success"])
        out.success = bool(raw_success) if isinstance(raw_success, bool) else None
        out.speed = str(payload.get(friendly["speed"], ""))
        out.remaining_today = _as_int(payload.get(friendly["remaining"]))
    if shape == "tokens":
        out.tokens_http_success = _as_int(payload.get(aliases["tokens_http_success"]))
        out.tokens_used = _as_int(payload.get(aliases["tokens_used"]))

    counter_aliases = SHAPES["friendly"] if shape == "tokens" else aliases
    for role in ("before", "after", "added", "nickname", "status"):
        name = counter_aliases.get(role)
        if name is None:
            continue
        value = payload.get(name)
        if role in ("before", "after", "added"):
            setattr(out, f"likes_{'added_claimed' if role == 'added' else role}", _as_int(value))
        elif role == "nickname":
            out.nickname = str(value) if value is not None else ""
        elif role == "status":
            out.status = str(value) if value is not None else ""

    # uid / region live in different places per shape.
    uid = payload.get("UID", payload.get("uid"))
    if uid is not None:
        out.uid = str(uid)
    region = payload.get("region", payload.get("Region"))
    if region is not None:
        out.region = str(region)

    known = {v for aliases in SHAPES.values() for v in aliases.values()}
    known |= {"UID", "uid", "region", "Region"}
    out.extras = {k: v for k, v in payload.items() if k not in known}
    return out


def explain_fields() -> dict:
    """What each field can and cannot mean, with the evidence status.

    Kept explicit so nobody re-derives a meaning that the docs do not support.
    """
    return {
        "likes_before": "Contador previo. Solo utilizable con fuente e identidad conocidas.",
        "likes_after": "Contador posterior. Igual que el anterior.",
        "likes_added_claimed": "AFIRMACION del proveedor. No es una medicion.",
        "measured_delta": "after - before. Es aritmetica sobre dos contadores, no una confirmacion.",
        "remaining_today": (
            "Cuota. En HL Gaming es 'remainingToday' de la CUENTA/CLAVE, no una "
            "cuota por jugador. En el Ejemplo A no hay definicion publica."
        ),
        "tokens_http_success": (
            "NO tiene definicion publica. No se puede afirmar que sean 'likes "
            "aceptados'. Se registra como numero, sin interpretarlo."
        ),
        "tokens_used": "NO tiene definicion publica. Se registra sin interpretarlo.",
        "success": "Bandera del proveedor. No implica entrega.",
        "speed": "Texto de latencia declarado. No es una medicion nuestra.",
    }


__all__ = [
    "SHAPES",
    "VERDICTS",
    "NormalizedResponse",
    "detect_shape",
    "explain_fields",
    "normalize",
]
