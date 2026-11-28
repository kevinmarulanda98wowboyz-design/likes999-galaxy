"""Entrega real de correo transaccional por SMTP.

No hay proveedor simulado: si ``LIKES999_EMAIL_PROVIDER`` está vacío o la
configuración SMTP está incompleta, ``send_email`` falla en cerrado con
``EmailNotConfigured`` y la recuperación responde 503. Un código de seis dígitos
nunca se escribe en logs, ni siquiera cuando el envío falla.
"""

from __future__ import annotations

import hashlib
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import parseaddr

from .config import settings

logger = logging.getLogger(__name__)


class EmailNotConfigured(RuntimeError):
    """No hay un transporte SMTP real completo."""


class EmailDeliveryError(RuntimeError):
    """El proveedor SMTP rechazó o no pudo entregar el mensaje."""


def _clean_header(value: str, *, label: str) -> str:
    text = str(value or "").strip()
    if not text or "\r" in text or "\n" in text:
        raise EmailNotConfigured(f"{label} no es válido.")
    return text


def _from_address() -> str:
    raw = _clean_header(settings.email_from, label="LIKES999_EMAIL_FROM")
    _, address = parseaddr(raw)
    if not address or "@" not in address or any(ch.isspace() for ch in address):
        raise EmailNotConfigured("LIKES999_EMAIL_FROM no contiene un correo válido.")
    return raw


def _recipient_hash(address: str) -> str:
    return hashlib.sha256(address.encode("utf-8")).hexdigest()[:12]


def send_email(*, to: str, subject: str, text: str) -> None:
    """Envía un mensaje de texto por SMTP. No devuelve el código ni lo registra."""
    if not settings.email_configured:
        raise EmailNotConfigured("El correo transaccional no está configurado.")

    recipient = _clean_header(to, label="destinatario")
    if "@" not in recipient or any(ch.isspace() for ch in recipient):
        raise EmailDeliveryError("El destinatario no es válido.")

    message = EmailMessage()
    message["From"] = _from_address()
    message["To"] = recipient
    message["Subject"] = _clean_header(subject, label="asunto")
    message.set_content(str(text or ""))

    timeout = max(1.0, float(settings.smtp_timeout_seconds))
    security = settings.smtp_security
    try:
        if security == "ssl":
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                settings.smtp_host,
                settings.smtp_port,
                timeout=timeout,
                context=ssl.create_default_context(),
            )
        else:
            client = smtplib.SMTP(
                settings.smtp_host, settings.smtp_port, timeout=timeout
            )
        with client:
            client.ehlo()
            if security == "starttls":
                client.starttls(context=ssl.create_default_context())
                client.ehlo()
            if settings.smtp_username:
                client.login(settings.smtp_username, settings.smtp_password)
            client.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        # Solo un hash corto del destinatario: ni correo, ni código, ni cuerpo.
        logger.error(
            "Fallo al enviar correo transaccional a %s: %s",
            _recipient_hash(recipient),
            type(exc).__name__,
        )
        raise EmailDeliveryError("No se pudo entregar el correo.") from exc

    logger.info("Correo transaccional entregado a %s", _recipient_hash(recipient))


__all__ = ["EmailDeliveryError", "EmailNotConfigured", "send_email"]
