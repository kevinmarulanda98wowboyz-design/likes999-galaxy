"""Discord command interface: ``/like UID`` and the result card.

This is the Discord counterpart of ``app/whatsapp.py``. Like that module it is
**pure**: it parses a message, plans a request and renders text. It never opens
a socket, never dispatches and never touches the database. The dispatch gate
lives in ``app/providers`` and is not reachable from here.

Why a separate module instead of a flag in ``whatsapp.py``
---------------------------------------------------------
Discord differs from WhatsApp in ways that affect parsing, so the difference is
worth naming rather than hiding behind a boolean:

* messages usually arrive with a mention prefix (``<@123456> /like ...``) that
  must be stripped before the command is recognised;
* both slash-command (``/like``) and legacy prefix (``!like``) forms are in
  use, and the slash form is what the HYPER LIKE APP evidence shows.

Everything *after* parsing — validation, region ambiguity, the refusal to
invent a region, the "nothing was sent" wording — is delegated to
``whatsapp.parse_command`` / ``whatsapp.plan_command``. Duplicating that logic
would mean two places to keep honest, so it is reused deliberately.

Evidence basis
--------------
The card shape follows the *observed* reply format of public Free Fire like
bots: apodo, likes anteriores, likes posteriores, likes enviados, cuota diaria
(see ``docs/HYPERLIKE-RESEARCH.md``). That is a **shape** reference only. No
endpoint, host or credential from those projects is used, and none of them is
treated as an authorized provider.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .domain import RequestStatus, VerificationOutcome
from .whatsapp import (
    CommandPlan,
    ParsedCommand,
    parse_command,
    plan_command,
    render_reply,
)

#: Discord renders a user mention as ``<@123>`` or ``<@!123>``.
_MENTION_RE = re.compile(r"^<@!?\d+>\s*")

#: Command words accepted with the legacy prefix form. Order matters at match
#: time (longest first, see [normalize_prefix]), so a shorter prefix cannot
#: swallow a longer one and leave a stray character behind.
_PREFIX_COMMANDS = ("!likeff", "!likes", ".likes", "!like", ".like")

#: Statuses that mean "the counter proved likes were added".
CONFIRMED_STATUSES = {RequestStatus.CONFIRMADO.value}

#: Statuses where something was sent but no evidence of a real increase exists.
UNCONFIRMED_STATUSES = {
    RequestStatus.ENVIADO.value,
    RequestStatus.NO_CONFIRMADO.value,
}


def strip_mention(text: str) -> str:
    """Remove a leading Discord mention, if any.

    Only a *leading* mention is stripped. A mention elsewhere is left alone, so
    a message that merely talks about a user is not turned into a command.
    """
    return _MENTION_RE.sub("", text, count=1)


def normalize_prefix(text: str) -> str:
    """Rewrite the accepted legacy prefixes to the canonical ``/like``.

    Returns the text unchanged when it is not a prefixed command, so the
    downstream parser still sees (and rejects) genuinely unknown input.
    """
    lowered = text.lower()
    for word in _PREFIX_COMMANDS:
        if lowered.startswith(word):
            rest = text[len(word):]
            # ``!likes`` must not swallow ``!like``; either way the tail is what
            # matters, and a bare word with no uid is rejected downstream.
            return "/like" + rest
    return text


def parse_discord_command(message: object) -> ParsedCommand:
    """Parse one Discord message into a [ParsedCommand].

    Handles the mention prefix and the legacy command prefixes, then delegates
    the actual grammar to ``whatsapp.parse_command`` so both interfaces accept
    exactly the same arguments and reject exactly the same things.

    ``/cuota`` is recognised here because it is Discord-specific; it is reported
    as ``kind="quota"``, which the planner turns into a read-only answer.
    """
    if not isinstance(message, str):
        # Delegate so the error wording stays identical across interfaces.
        return parse_command(message)

    cleaned = strip_mention(message.strip())
    if cleaned.lower() in {"/cuota", "!cuota", ".cuota", "/quota", "!quota"}:
        return ParsedCommand(kind="quota", raw=cleaned)
    cleaned = normalize_prefix(cleaned)
    return parse_command(cleaned)


def plan_discord_command(
    parsed: ParsedCommand,
    *,
    resolver=None,
    send_enabled: bool = False,
) -> CommandPlan:
    """Plan a parsed Discord command. Thin wrapper over the shared planner.

    ``quota`` has no side effect at all, so it is answered directly rather than
    routed through the like planner, which has no notion of it.
    """
    if parsed.kind == "quota":
        return CommandPlan(action="cuota")
    return plan_command(parsed, resolver=resolver, send_enabled=send_enabled)


def render_discord_reply(plan: CommandPlan, *, available: int | None = None) -> str:
    """Render the reply for a plan, reusing the shared wording."""
    if plan.action == "cuota":
        return "LIKES 999\n" + quota_view(available, None)
    return render_reply(plan, available=available)


# --------------------------------------------------------------------------- #
# Result card
# --------------------------------------------------------------------------- #
@dataclass
class ResultCardData:
    """Everything the card is allowed to show, passed in explicitly.

    Nothing here is inferred: a value that was not measured stays ``None`` and
    the card says so. That is what keeps an estimate from being rendered as a
    delivery.
    """

    uid: str
    region: str | None = None
    status: str = ""
    provider: str = ""
    nickname: str | None = None
    likes_before: int | None = None
    likes_after: int | None = None
    likes_added: int | None = None
    verification_outcome: str = ""
    quota_used: int | None = None
    quota_limit: int | None = None
    attempted_at: str = ""
    error_code: str = ""
    error_message: str = ""
    notes: list[str] = field(default_factory=list)


def _fmt(value: int | None) -> str:
    """Format a possibly-absent number without ever inventing a zero."""
    return "no medido" if value is None else f"{value:,}".replace(",", ".")


def is_confirmed(data: ResultCardData) -> bool:
    """Whether the card may state that likes were actually added.

    Confirmation requires *both* a confirmed status and a measured increase.
    Either one alone is not enough: a status can be set optimistically by a
    caller, and an increase can be observed without the request being ours.
    """
    if data.status not in CONFIRMED_STATUSES:
        return False
    if data.likes_before is None or data.likes_after is None:
        return False
    return data.likes_after > data.likes_before


def render_result_card(data: ResultCardData) -> str:
    """Render the before/after result card.

    The card is the whole transparency contract, so the rules are explicit:

    * the headline says ``CONFIRMADO`` only when [is_confirmed] holds; otherwise
      it says ``NO CONFIRMADO`` and never shows a positive delivery;
    * a counter that was not measured prints ``no medido``, not ``0``;
    * when the card cannot confirm, it says so in words rather than relying on
      the reader noticing a missing field;
    * the quota line appears only when a quota was actually supplied.
    """
    confirmed = is_confirmed(data)
    headline = "LIKES 999 - RESULTADO CONFIRMADO" if confirmed else "LIKES 999 - RESULTADO NO CONFIRMADO"

    lines = [headline, ""]
    lines.append(f"UID: {data.uid}")
    lines.append(f"Region: {data.region or 'desconocida'}")
    if data.nickname:
        lines.append(f"Apodo: {data.nickname}")
    lines.append(f"Proveedor: {data.provider or 'ninguno'}")

    lines.append("")
    lines.append(f"Likes antes:   {_fmt(data.likes_before)}")
    lines.append(f"Likes despues: {_fmt(data.likes_after)}")

    if confirmed:
        # Derive the delta from the two measured counters rather than trusting
        # a caller-supplied field, which may be absent or wrong.
        delta = data.likes_after - data.likes_before
        lines.append(f"Likes anadidos: +{_fmt(delta)} (medido)")
    else:
        # Deliberately not printing a number as a delivery.
        lines.append("Likes anadidos: no confirmado")

    if data.quota_used is not None and data.quota_limit is not None:
        remaining = max(data.quota_limit - data.quota_used, 0)
        lines.append(f"Cuota diaria: {data.quota_used}/{data.quota_limit} usadas, {remaining} restantes")
    elif data.quota_used is not None:
        lines.append(f"Cuota diaria: {data.quota_used} usadas (limite no informado)")

    if data.attempted_at:
        lines.append(f"Fecha: {data.attempted_at}")

    if data.error_code or data.error_message:
        lines.append("")
        lines.append(f"Error: {data.error_code or 'error'} - {data.error_message}".rstrip(" -"))

    if not confirmed:
        lines.append("")
        lines.append(_explain_unconfirmed(data))

    for note in data.notes:
        lines.append(note)

    return "\n".join(lines)


def _explain_unconfirmed(data: ResultCardData) -> str:
    """Say, in words, why the card cannot confirm a delivery.

    The reader should not have to infer this from a missing field, so each
    distinguishable reason gets its own sentence.
    """
    if data.status == RequestStatus.SIMULADO.value:
        return "Modo simulacion: no se contacto a ningun proveedor y no se envio nada."
    if data.verification_outcome == VerificationOutcome.NO_VERIFICABLE.value:
        return (
            "No fue posible medir el contador antes/despues, asi que no se puede "
            "afirmar que se anadieran likes."
        )
    if data.verification_outcome == VerificationOutcome.SIN_CAMBIO.value:
        return (
            "El proveedor reporto exito, pero el contador no cambio. Un exito del "
            "proveedor no es prueba de entrega."
        )
    if data.status in UNCONFIRMED_STATUSES:
        return (
            "Se registro un envio, pero no hay evidencia medida de un aumento del "
            "contador. Un HTTP 200 no demuestra likes anadidos."
        )
    if data.status == RequestStatus.INCIERTO.value:
        return (
            "El resultado es incierto: el envio pudo o no haber llegado al "
            "proveedor (fallo de transporte). No se reintenta automaticamente "
            "para no duplicar la operacion."
        )
    if data.status == RequestStatus.FALLIDO.value:
        return "La solicitud fallo; no se entrego nada."
    if data.status == RequestStatus.RECHAZADO.value:
        return "La solicitud fue rechazada antes de cualquier envio."
    return (
        "Sin evidencia medida de un aumento del contador, la entrega no puede "
        "darse por confirmada."
    )


def quota_view(used: int | None, limit: int | None) -> str:
    """One-line quota summary, shared by the reply and the card."""
    if used is None:
        return "Cuota diaria: no consultada"
    if limit is None:
        return f"Cuota diaria: {used} usadas (limite no informado)"
    return f"Cuota diaria: {max(limit - used, 0)} de {limit} restantes"


def render_help() -> str:
    """Help text listing the public commands and the current send state."""
    return (
        "LIKES 999 GALAXY - comandos\n"
        "  /like UID             consulta el perfil y prepara la solicitud\n"
        "  /like UID REGION      fija la region (BR, SAC, US, NA)\n"
        "  /cuota                muestra la cuota diaria\n"
        "  /ayuda                muestra esta ayuda\n"
        "Envio real: DESACTIVADO (no hay proveedor autorizado).\n"
        "El resultado solo se marca CONFIRMADO si el contador sube."
    )
