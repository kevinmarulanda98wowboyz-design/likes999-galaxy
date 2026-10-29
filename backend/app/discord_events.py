"""Discord / Hyperlikes event adapter for the M52 forensic pipeline.

Purpose
-------
A Hyperlikes bot answers in Discord with a card of the shape:

    Apodo: <nick>
    Likes antes: <n>
    Likes enviados: +<k>
    Likes despues: <m>
    Cuota diaria: <used>/<limit>

This module turns such a card into a **forensic event** that the M52 observer
can record next to its own counter readings, and it states, in code, what the
card does and does not prove.

What is and is not an authorized route
--------------------------------------
Reading Discord *live* needs an authenticated session. This project has none
(the managed browser is logged out; the Discord API returns HTTP 401 without a
token), so there is **no** live reader here and none is attempted. The one
authorized route is a card the user copies from their own screen. That route is
modelled explicitly: an event carries a :class:`DiscordEventProvenance`, and a
transcription is labelled as such -- never as an independent server read.

The honesty rule this module enforces
-------------------------------------
A bot card is a **claim**. Its "despues" is normally ``antes + enviados``, i.e.
a value the bot computed, not a counter it read back. So:

* the arithmetic is checked and reported (it is the one verifiable thing);
* a card that is arithmetically self-consistent is still **not** evidence that
  the game counter moved;
* the event can only ever reach the verdict ``cambio_observado`` /
  ``correlacion_temporal`` when compared against real readings -- never
  ``confirmado``. That mirrors the M51 evidence rule: only provider-produced
  evidence confirms, and a bot message is not that.

Nothing here sends a command, consumes credits, or touches a socket.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from enum import Enum

from .profile_anomalies import Anomaly, Severity
from .profile_readings import Reading

#: Discord snowflakes are 64-bit ids rendered in decimal.
_SNOWFLAKE_RE = re.compile(r"^\d{5,25}$")

#: ``discord.com/channels/<guild>/<channel>/<message>`` (message optional).
_CHANNEL_URL_RE = re.compile(
    r"discord(?:app)?\.com/channels/(?P<guild>\d+)/(?P<channel>\d+)(?:/(?P<message>\d+))?"
)


class DiscordEventProvenance(str, Enum):
    """How the event's bytes reached us. Never inferred from the content."""

    #: The user copied the card text from their own screen and pasted it here.
    USER_TRANSCRIPTION = "user_transcription"
    #: The user supplied a screenshot; a human read the fields off it.
    USER_SCREENSHOT = "user_screenshot"
    #: A live authenticated read. Not implemented: no session is authorized.
    LIVE_SESSION = "live_session"
    #: Origin not stated. Treated as the weakest possible.
    UNKNOWN = "unknown"


#: Provenances that a person supplied directly, so the *content* is trusted to
#: be what they saw, but it is still a claim about the world.
HUMAN_PROVENANCES = {
    DiscordEventProvenance.USER_TRANSCRIPTION,
    DiscordEventProvenance.USER_SCREENSHOT,
}


@dataclass(frozen=True)
class HyperlikeFields:
    """The fields a Hyperlikes card is expected to show, all optional."""

    nickname: str | None = None
    uid: str | None = None
    region: str | None = None
    likes_before: int | None = None
    likes_added: int | None = None
    likes_after: int | None = None
    quota_used: int | None = None
    quota_limit: int | None = None
    status: str | None = None

    def to_dict(self) -> dict:
        return {
            "nickname": self.nickname,
            "uid": self.uid,
            "region": self.region,
            "likes_before": self.likes_before,
            "likes_added": self.likes_added,
            "likes_after": self.likes_after,
            "quota_used": self.quota_used,
            "quota_limit": self.quota_limit,
            "status": self.status,
        }


@dataclass(frozen=True)
class ArithmeticCheck:
    """Whether the card's three counters are internally consistent.

    ``derived_after`` is true when ``after == before + added``: the bot could
    have produced "after" by addition alone, so the card is not independent
    evidence of the counter. This is the central forensic fact about these
    cards and it is reported, not hidden.
    """

    checked: bool
    consistent: bool | None
    derived_after: bool | None
    detail: str

    def to_dict(self) -> dict:
        return {
            "checked": self.checked,
            "consistent": self.consistent,
            "derived_after": self.derived_after,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class DiscordEvent:
    """One Hyperlikes card, captured as evidence with its provenance."""

    fields: HyperlikeFields
    provenance: DiscordEventProvenance = DiscordEventProvenance.UNKNOWN
    captured_at: str = ""
    guild_id: str = ""
    channel_id: str = ""
    message_id: str = ""
    bot_name: str = ""
    #: SHA-256 of the exact text the user supplied, so the raw artifact can be
    #: checked later without storing it verbatim here.
    source_sha256: str = ""
    source_excerpt: str = ""
    notes: list[str] = field(default_factory=list)

    def arithmetic(self) -> ArithmeticCheck:
        return check_arithmetic(self.fields)

    def to_dict(self) -> dict:
        return {
            "fields": self.fields.to_dict(),
            "provenance": self.provenance.value,
            "captured_at": self.captured_at,
            "guild_id": self.guild_id,
            "channel_id": self.channel_id,
            "message_id": self.message_id,
            "bot_name": self.bot_name,
            "source_sha256": self.source_sha256,
            "source_excerpt": self.source_excerpt,
            "arithmetic": self.arithmetic().to_dict(),
            "notes": list(self.notes),
        }


# --------------------------------------------------------------------------- #
# Parsing a card the user supplied
# --------------------------------------------------------------------------- #
#: Field labels seen in Hyperlikes-style cards, in Portuguese and Spanish.
_LABELS: dict[str, tuple[str, ...]] = {
    "nickname": ("apodo", "apelido", "nick", "nome", "nombre", "player"),
    "uid": ("uid", "id do jogador", "id", "conta"),
    "region": ("regiao", "região", "región", "region", "servidor", "server"),
    "likes_before": ("likes antes", "likes anteriores", "antes"),
    "likes_added": ("likes enviados", "enviados", "anadidos", "añadidos"),
    "likes_after": (
        "likes despues", "likes después", "likes depois",
        "likes posteriores", "despues", "después", "depois", "posteriores",
    ),
    "quota": ("cuota diaria", "cuota", "limite diario", "quota"),
    "status": ("status", "estado", "situacao", "situação", "situación"),
}

#: ``label: value`` on one line. The label may contain letters and spaces.
_LINE_RE = re.compile(r"^\s*(?P<label>[^\d:][^:]{0,40}?)\s*[:=]\s*(?P<value>.+?)\s*$")


def _parse_int(value: str) -> int | None:
    """Read a possibly decorated integer (``+194``, ``23.705``, ``23705``)."""
    cleaned = value.strip().lstrip("+").replace(".", "").replace(",", "").replace(" ", "")
    cleaned = re.sub(r"[^\d-]", "", cleaned)
    if not cleaned or cleaned == "-":
        return None
    try:
        return int(cleaned)
    except ValueError:
        return None


def _label_key(label: str) -> str | None:
    norm = label.strip().lower()
    for key, names in _LABELS.items():
        for name in names:
            if norm == name or norm.startswith(name):
                return key
    return None


def parse_hyperlike_card(text: str) -> HyperlikeFields:
    """Parse the fields out of a card the user pasted.

    Only literal, labelled fields are read. Nothing is guessed from free prose:
    a number without a label is ignored, so a stray figure in the message cannot
    become a counter.
    """
    values: dict[str, object] = {}
    quota_used = quota_limit = None
    for line in text.splitlines():
        match = _LINE_RE.match(line)
        if not match:
            continue
        key = _label_key(match.group("label"))
        if key is None:
            continue
        raw = match.group("value").strip()
        if key == "quota":
            q = re.match(r"^\s*(\d+)\s*/\s*(\d+)", raw)
            if q:
                quota_used, quota_limit = int(q.group(1)), int(q.group(2))
            else:
                quota_used = _parse_int(raw)
        elif key in ("nickname", "uid", "region", "status"):
            values[key] = raw
        else:
            values[key] = _parse_int(raw)

    return HyperlikeFields(
        nickname=values.get("nickname"),
        uid=values.get("uid"),
        region=values.get("region"),
        likes_before=values.get("likes_before"),
        likes_added=values.get("likes_added"),
        likes_after=values.get("likes_after"),
        quota_used=quota_used,
        quota_limit=quota_limit,
        status=values.get("status"),
    )


def check_arithmetic(fields: HyperlikeFields) -> ArithmeticCheck:
    """Check ``antes + enviados == despues`` and say whether "despues" is derived."""
    before, added, after = fields.likes_before, fields.likes_added, fields.likes_after
    if before is None or added is None or after is None:
        return ArithmeticCheck(
            checked=False,
            consistent=None,
            derived_after=None,
            detail="No hay tres contadores (antes, enviados, despues) para comprobar.",
        )
    consistent = before + added == after
    return ArithmeticCheck(
        checked=True,
        consistent=consistent,
        derived_after=consistent,
        detail=(
            f"{before} + {added} = {before + added}; el bot muestra {after}. "
            + (
                "El 'despues' coincide con la suma, asi que pudo calcularse por "
                "aritmetica: la tarjeta NO es evidencia independiente del contador."
                if consistent
                else "El 'despues' NO coincide con la suma; la tarjeta es incoherente."
            )
        ),
    )


def event_from_text(
    text: str,
    *,
    provenance: DiscordEventProvenance = DiscordEventProvenance.UNKNOWN,
    captured_at: str = "",
    source_ref: str = "",
    bot_name: str = "",
) -> DiscordEvent:
    """Build an event from the exact text the user supplied.

    ``source_ref`` may be a ``discord.com/channels/...`` link; the guild/channel/
    message ids are extracted from it when present. The SHA-256 is over the text
    as given, so it can be re-checked against the original artifact.
    """
    guild = channel = message = ""
    match = _CHANNEL_URL_RE.search(source_ref or "")
    if match:
        guild = match.group("guild") or ""
        channel = match.group("channel") or ""
        message = match.group("message") or ""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    excerpt = text.strip().splitlines()[0][:120] if text.strip() else ""
    return DiscordEvent(
        fields=parse_hyperlike_card(text),
        provenance=provenance,
        captured_at=captured_at,
        guild_id=guild,
        channel_id=channel,
        message_id=message,
        bot_name=bot_name,
        source_sha256=digest,
        source_excerpt=excerpt,
    )


# --------------------------------------------------------------------------- #
# Anomalies specific to a Discord/Hyperlikes event
# --------------------------------------------------------------------------- #
def detect_event_anomalies(event: DiscordEvent) -> list[Anomaly]:
    """Discrepancies in a single card, as M52 anomalies.

    Codes continue the M52 series (A40+) so a report can mix them with the
    reading anomalies without collision.
    """
    found: list[Anomaly] = []
    f = event.fields
    arith = event.arithmetic()

    if event.provenance is DiscordEventProvenance.UNKNOWN:
        found.append(
            Anomaly(
                code="A40_EVENT_WITHOUT_PROVENANCE",
                severity=Severity.MEDIA,
                title="Evento sin procedencia declarada",
                rule="provenance is UNKNOWN",
                detail=(
                    "No se declara de donde salio el texto. Un dato sin procedencia "
                    "no se puede clasificar como evidencia."
                ),
                evidence={"provenance": event.provenance.value},
                steps=("Indicar si es transcripcion del usuario o captura.",),
            )
        )

    if event.provenance is DiscordEventProvenance.LIVE_SESSION:
        found.append(
            Anomaly(
                code="A41_LIVE_SESSION_NOT_AUTHORIZED",
                severity=Severity.CRITICA,
                title="Se declara una lectura en vivo no autorizada",
                rule="provenance is LIVE_SESSION but no authorized session exists",
                detail=(
                    "Este proyecto no tiene sesion de Discord autorizada. Un evento "
                    "marcado como lectura en vivo seria falso."
                ),
                evidence={"provenance": event.provenance.value},
                steps=("Reclasificar el evento con su procedencia real.",),
            )
        )

    if arith.checked and arith.consistent is False:
        found.append(
            Anomaly(
                code="A42_CARD_ARITHMETIC_INCONSISTENT",
                severity=Severity.ALTA,
                title="La tarjeta es aritmeticamente incoherente",
                rule="before + added != after",
                detail=arith.detail,
                evidence=f.to_dict(),
                steps=("Registrar la tarjeta tal cual y no usarla como medida.",),
            )
        )

    if arith.derived_after:
        found.append(
            Anomaly(
                code="A43_AFTER_IS_DERIVED",
                severity=Severity.MEDIA,
                title="El 'despues' de la tarjeta es un valor derivado",
                rule="after == before + added",
                detail=arith.detail,
                evidence={
                    "before": f.likes_before,
                    "added": f.likes_added,
                    "after": f.likes_after,
                },
                steps=(
                    "No tratar el 'despues' como una segunda lectura del contador.",
                    "Comparar contra una lectura propia antes y despues.",
                ),
                hypothesis=False,
            )
        )

    if f.likes_added == 0:
        found.append(
            Anomaly(
                code="A44_ZERO_SENT_MAY_MEAN_QUOTA",
                severity=Severity.BAJA,
                title="Cero enviados: posible cuota agotada",
                rule="likes_added == 0",
                detail=(
                    "Un 'enviados' de 0 suele significar que el UID ya recibio su "
                    "cuota hoy, no un error de red. No se puede distinguir desde "
                    "la tarjeta."
                ),
                evidence={"likes_added": f.likes_added, "quota_used": f.quota_used},
                steps=("Consultar la cuota diaria si el bot la ofrece.",),
                hypothesis=True,
            )
        )

    if f.uid and not _SNOWFLAKE_RE.match(f.uid) and not f.uid.isdigit():
        found.append(
            Anomaly(
                code="A45_UID_NOT_NUMERIC",
                severity=Severity.MEDIA,
                title="El UID de la tarjeta no es numerico",
                rule="uid is not all digits",
                detail=f"El UID '{f.uid}' no es un id de jugador numerico.",
                evidence={"uid": f.uid},
                steps=("Confirmar que el campo es un UID de Free Fire.",),
            )
        )

    return found


# --------------------------------------------------------------------------- #
# Comparison against the observer's own readings
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class EventComparison:
    """What the card claimed versus what the observer measured."""

    verdict: str
    labels: tuple[str, ...]
    claimed_before: int | None
    claimed_after: int | None
    claimed_added: int | None
    measured_before: int | None
    measured_after: int | None
    measured_delta: int | None
    limitations: tuple[str, ...]
    anomalies: tuple[Anomaly, ...]

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "labels": list(self.labels),
            "claimed_before": self.claimed_before,
            "claimed_after": self.claimed_after,
            "claimed_added": self.claimed_added,
            "measured_before": self.measured_before,
            "measured_after": self.measured_after,
            "measured_delta": self.measured_delta,
            "limitations": list(self.limitations),
            "anomalies": [a.to_dict() for a in self.anomalies],
        }


def compare_event_with_readings(
    event: DiscordEvent,
    readings: list[Reading],
    *,
    provider_evidence_valid: bool = False,
) -> EventComparison:
    """Compare a card's claim with the observer's own before/after readings.

    The verdict is deliberately conservative. A card plus a matching measured
    increase is at most ``correlacion_temporal``; it becomes
    ``evidencia_de_proveedor`` only when the caller has established real provider
    evidence (which no Discord card is). It is **never** ``confirmado`` here.
    """
    usable = [r for r in readings if r.is_usable and r.likes is not None]
    anomalies = list(detect_event_anomalies(event))

    if not usable:
        return EventComparison(
            verdict="sin_datos",
            labels=("fuente_real_no_configurada",),
            claimed_before=event.fields.likes_before,
            claimed_after=event.fields.likes_after,
            claimed_added=event.fields.likes_added,
            measured_before=None,
            measured_after=None,
            measured_delta=None,
            limitations=(
                "No hay lecturas propias utilizables para comparar con la tarjeta.",
                "Sin lectura propia antes/despues, la tarjeta no se puede verificar.",
            ),
            anomalies=tuple(anomalies),
        )

    measured_before = usable[0].likes
    measured_after = usable[-1].likes
    measured_delta = measured_after - measured_before

    labels: list[str] = []
    limitations: list[str] = [
        "Una tarjeta de bot es una afirmacion; no es evidencia producida por el "
        "proveedor del juego.",
        "La correlacion temporal es proximidad en el tiempo, no causalidad.",
    ]

    # Reuse the M52 rule for claim-vs-measurement.
    from .profile_anomalies import detect_claim_vs_measurement

    if event.fields.likes_after is not None:
        anomalies.extend(
            detect_claim_vs_measurement(
                reported_likes=event.fields.likes_after,
                measured_likes=measured_after,
            )
        )

    if measured_delta != 0:
        labels.append("cambio_observado")
    if event.fields.likes_added and measured_delta == event.fields.likes_added:
        labels.append("coincide_con_lo_declarado")
    if event.fields.likes_added and measured_delta != event.fields.likes_added:
        labels.append("discrepancia_contador_declarado")

    if provider_evidence_valid and measured_delta != 0:
        verdict = "evidencia_de_proveedor"
    elif measured_delta != 0:
        verdict = "correlacion_temporal"
    else:
        verdict = "cambio_observado" if measured_delta == 0 else "sin_datos"

    labels.append("causalidad_no_demostrada")
    if measured_delta == 0 and event.fields.likes_added:
        limitations.append(
            "El contador medido no se movio aunque la tarjeta declara un envio; "
            "el envio no se refleja en la fuente observada."
        )

    return EventComparison(
        verdict=verdict,
        labels=tuple(labels),
        claimed_before=event.fields.likes_before,
        claimed_after=event.fields.likes_after,
        claimed_added=event.fields.likes_added,
        measured_before=measured_before,
        measured_after=measured_after,
        measured_delta=measured_delta,
        limitations=tuple(limitations),
        anomalies=tuple(anomalies),
    )


__all__ = [
    "ArithmeticCheck",
    "DiscordEvent",
    "DiscordEventProvenance",
    "EventComparison",
    "HyperlikeFields",
    "check_arithmetic",
    "compare_event_with_readings",
    "detect_event_anomalies",
    "event_from_text",
    "parse_hyperlike_card",
]
