"""WhatsApp command interface: ``/like UID``.

This module is a **pure, side-effect-free** translation layer between a chat
message and a like-request *plan*. It exists so the future WhatsApp bot adapter
has one tested place to parse commands, decide the region question, apply daily
limits and deduplication, and render a transparent reply.

It deliberately does **not** dispatch anything, open a socket, or touch the
database. Two reasons:

* The send path is blocked until an authorized provider exists (Phase 3/4 gate).
  A bot must not be a way around that gate.
* Keeping the decision logic pure makes it exhaustively testable without a
  phone, a WhatsApp session, or a network.

The contract with the bot adapter is therefore: parse -> plan -> (if and only if
the gate allows) submit -> render. Everything up to ``submit`` lives here.

Design notes that come from the observed ``LEGACYC7 Bot`` behaviour (see
``docs/LEGACYC7-RESEARCH.md`` §8), used as a *shape* reference only, never as an
integration:

* one command, UID only, never a password;
* an explicit quota line with a daily reset;
* an explicit failure line that says nothing was charged.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..brand import BRAND
from ..validation import ValidationError, normalize_region, normalize_uid

#: Prefix accepted for a like command. Case-insensitive.
COMMAND_PREFIX = "/like"

#: Maximum message length we will even look at. A chat message is short; a
#: longer one is either a paste or an abuse attempt, and parsing it is waste.
MAX_MESSAGE_LENGTH = 120


@dataclass(frozen=True)
class ParsedCommand:
    """The result of reading one chat message.

    ``kind`` is one of: ``like``, ``help``, ``empty``, ``unknown``, ``invalid``.
    Only ``like`` carries a UID and may proceed to planning.
    """

    kind: str
    uid: str = ""
    region: str | None = None
    raw: str = ""
    error_code: str = ""
    error_message: str = ""


@dataclass
class CommandPlan:
    """What we *would* do for a parsed command, before any dispatch.

    This is a plan, not an action. ``would_dispatch`` is always ``False`` while
    no authorized provider exists; it documents intent so the reply can be
    honest about what is and is not happening.
    """

    action: str  # "consultar" | "rechazar" | "ayuda"
    uid: str = ""
    region: str | None = None
    region_status: str = ""  # resuelta | ambigua | indeterminada | seleccionada | falta
    candidate_regions: list[str] = field(default_factory=list)
    rejection_code: str = ""
    rejection_message: str = ""
    #: Always False today. Flips only when an authorized provider exists AND the
    #: operator has enabled real sending; the reply text depends on it.
    would_dispatch: bool = False
    #: Plain-language notes the reply must show, so nothing is implied.
    notes: list[str] = field(default_factory=list)


def parse_command(message: object) -> ParsedCommand:
    """Parse one chat message into a [ParsedCommand].

    Grammar (deliberately tiny)::

        /like <uid> [region]

    Anything else is reported as ``unknown`` (not an error the user must fix) or
    ``invalid`` (a real mistake worth explaining).
    """
    if message is None:
        return ParsedCommand(kind="empty", raw="")
    if not isinstance(message, str):
        return ParsedCommand(kind="invalid", error_code="mensaje_invalido",
                             error_message="El mensaje debe ser texto.")

    text = message.strip()
    if not text:
        return ParsedCommand(kind="empty", raw="")
    if len(text) > MAX_MESSAGE_LENGTH:
        return ParsedCommand(
            kind="invalid",
            raw=text[:MAX_MESSAGE_LENGTH],
            error_code="mensaje_largo",
            error_message="El mensaje es demasiado largo para ser un comando.",
        )

    lowered = text.lower()
    # Help is accepted both as "/help" and as a bare greeting-ish keyword.
    if lowered in {"/help", "/ayuda", "help", "ayuda", "/start"}:
        return ParsedCommand(kind="help", raw=text)

    if not lowered.startswith(COMMAND_PREFIX):
        return ParsedCommand(kind="unknown", raw=text)

    # Split off the command word and keep the rest.
    rest = text[len(COMMAND_PREFIX):].strip()
    if not rest:
        return ParsedCommand(
            kind="invalid",
            raw=text,
            error_code="uid_requerido",
            error_message="Falta el UID. Usa: /like UID",
        )

    parts = rest.split()
    if len(parts) > 2:
        return ParsedCommand(
            kind="invalid",
            raw=text,
            error_code="demasiados_argumentos",
            error_message="Demasiados argumentos. Usa: /like UID [REGION]",
        )

    raw_uid = parts[0]
    try:
        uid = normalize_uid(raw_uid)
    except ValidationError as exc:
        return ParsedCommand(
            kind="invalid", raw=text, error_code=exc.code, error_message=exc.message
        )

    region: str | None = None
    if len(parts) == 2:
        try:
            region = normalize_region(parts[1])
        except ValidationError as exc:
            return ParsedCommand(
                kind="invalid", raw=text, error_code=exc.code, error_message=exc.message
            )

    return ParsedCommand(kind="like", uid=uid, region=region, raw=text)


def plan_command(
    parsed: ParsedCommand,
    *,
    resolver=None,
    send_enabled: bool = False,
) -> CommandPlan:
    """Turn a parsed command into a transparent plan.

    ``resolver`` is an optional read-only profile resolver (same interface as
    ``providers.profile.ProfileResolver``). When omitted, no region can be
    inferred and the plan says so, asking the operator to pick one — never
    guessing a default.

    ``send_enabled`` must be ``False`` until an authorized provider exists; the
    plan records it so the reply cannot imply a real send happened.
    """
    if parsed.kind == "help":
        return CommandPlan(action="ayuda")
    if parsed.kind in {"empty", "unknown"}:
        return CommandPlan(action="rechazar", rejection_code="comando_no_reconocido",
                           rejection_message="Comando no reconocido. Usa: /like UID")
    if parsed.kind != "like":
        return CommandPlan(action="rechazar", rejection_code=parsed.error_code,
                           rejection_message=parsed.error_message)

    plan = CommandPlan(action="consultar", uid=parsed.uid)

    # Region: an explicit code wins; otherwise ask the resolver, and if the
    # resolver cannot pin one, ask the operator. Never assume a default.
    if parsed.region:
        plan.region = parsed.region
        plan.region_status = "seleccionada"
    elif resolver is not None:
        result = resolver.resolve(parsed.uid)
        status = getattr(result, "status", None)
        status_value = getattr(status, "value", status)
        plan.region_status = str(status_value)
        plan.candidate_regions = list(getattr(result, "candidate_regions", []) or [])
        region = getattr(result, "region", None)
        if region and plan.region_status == "resuelta":
            plan.region = region
    else:
        plan.region_status = "falta"

    if plan.region is None:
        plan.notes.append(
            "No se pudo determinar una unica region; el operador debe elegirla. "
            "No se asume ninguna por defecto."
        )

    if not send_enabled:
        plan.would_dispatch = False
        plan.notes.append(
            "Envio real desactivado: no existe proveedor autorizado. "
            "No se enviara ningun like."
        )
    else:
        plan.would_dispatch = True

    return plan


def render_reply(plan: CommandPlan, *, available: int | None = None) -> str:
    """Render the user-facing reply for a plan.

    The reply is the whole transparency contract: it always states the UID, the
    region (or that it is unknown), whether anything was sent, and any limit.
    It never claims a delivery that was not verified.
    """
    if plan.action == "ayuda":
        return (
            f"{BRAND.full_name}\n"
            "Comandos:\n"
            "  /like UID            consulta el perfil y prepara la solicitud\n"
            "  /like UID REGION     fija la region explicitamente (BR, SAC, US, NA)\n"
            "Envio real: desactivado (sin proveedor autorizado)."
        )

    if plan.action == "rechazar":
        return f"{BRAND.full_name} - SOLICITUD RECHAZADA\n{plan.rejection_message}"

    lines = [BRAND.full_name]
    lines.append(f"UID: {plan.uid}")

    if plan.region:
        origen = "elegida por ti" if plan.region_status == "seleccionada" else "detectada"
        lines.append(f"Region: {plan.region} ({origen})")
    else:
        lines.append("Region: desconocida")
        if plan.candidate_regions:
            lines.append("Candidatas: " + ", ".join(plan.candidate_regions))
        lines.append("Indica la region: /like " + plan.uid + " BR")

    if available is not None:
        lines.append(f"Disponibles hoy: {available}")

    if plan.would_dispatch:
        lines.append("Estado: ENVIADO AL PROVEEDOR (sin verificar).")
        lines.append("El resultado se confirmara solo con evidencia del contador.")
    else:
        lines.append("Estado: PLANIFICADA (no enviada).")
        for note in plan.notes:
            lines.append(note)
        lines.append("Nada fue enviado ni cobrado.")

    return "\n".join(lines)
