"""M66 — Cliente de respuestas (adaptador simulado por defecto).

Durante M66 **no** se envian mensajes salientes reales de WhatsApp. Este modulo
define la interfaz y un adaptador simulado que **registra** la respuesta que se
habria enviado, para poder comprobarla en pruebas.

El envio real queda para una fase posterior, con autorizacion explicita y
secretos configurados. El adaptador real (si algun dia se implementa) debe
construir la peticion contra un origen **fijo** de Meta; nunca contra una URL
recibida por el mensaje (ver la seccion de SSRF en la documentacion de M66).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class OutgoingMessage:
    """Un mensaje que se habria enviado. Sin secretos."""

    to_number: str
    text: str


class ReplySender(Protocol):
    """Interfaz de envio. El adaptador simulado la implementa."""

    def send(self, to_number: str, text: str) -> bool: ...


@dataclass
class RecordingReplySender:
    """Adaptador simulado: **no** envia nada, solo registra.

    ``sent`` conserva los mensajes en orden para que las pruebas comprueben que
    respuesta se habria generado, sin tocar la red.
    """

    sent: list[OutgoingMessage] = field(default_factory=list)

    def send(self, to_number: str, text: str) -> bool:
        self.sent.append(OutgoingMessage(to_number=to_number, text=text))
        return True

    def last_text(self) -> str:
        return self.sent[-1].text if self.sent else ""


__all__ = ["OutgoingMessage", "RecordingReplySender", "ReplySender"]
