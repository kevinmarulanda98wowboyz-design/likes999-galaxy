"""M66 — Paquete de la fachada comercial de WhatsApp.

Antes de M66 la logica de comandos vivia en ``app/whatsapp.py``. Se movio a
:mod:`app.whatsapp.commands` **sin cambiar su comportamiento** y se reexporta
aqui, de modo que ``from app.whatsapp import parse_command`` sigue funcionando y
``app/discord_bot.py`` y ``app/main.py`` no necesitan cambios.

Este paquete anade la capa de integracion (recepcion del webhook, identidad y
respuestas). El envio real de mensajes permanece **desactivado**.
"""

from __future__ import annotations

from .commands import (
    COMMAND_PREFIX,
    MAX_MESSAGE_LENGTH,
    CommandPlan,
    ParsedCommand,
    parse_command,
    plan_command,
    render_reply,
)

__all__ = [
    "COMMAND_PREFIX",
    "MAX_MESSAGE_LENGTH",
    "CommandPlan",
    "ParsedCommand",
    "parse_command",
    "plan_command",
    "render_reply",
]
