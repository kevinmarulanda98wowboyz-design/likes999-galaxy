"""Errores compartidos por los proveedores musicales.

Los modulos de proveedor no exponen detalles de transporte: el servicio traduce
estos tipos a codigos HTTP. Ningun mensaje incluye la credencial.
"""

from __future__ import annotations


class MusicError(RuntimeError):
    """Error de la integracion musical."""


class MusicNotConfigured(MusicError):
    """No hay credencial configurada: la integracion falla en cerrado."""


class MusicUnauthorized(MusicError):
    """La credencial no autoriza la peticion."""


class MusicRateLimited(MusicError):
    """El proveedor pidio bajar el ritmo."""

    def __init__(self, message: str, retry_after: float | None = None, limit: str = "") -> None:
        super().__init__(message)
        self.retry_after = retry_after
        self.limit = limit


class MusicUnavailable(MusicError):
    """El proveedor no respondio o devolvio algo inesperado."""


class MusicNotFound(MusicError):
    """La pista pedida no existe en el catalogo."""
