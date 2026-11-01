"""Almacen de media subida por el usuario (avatares y adjuntos del feed).

Dos decisiones que no son negociables:

* **El tipo se decide por los bytes, no por el nombre.** Un ``.png`` puede
  contener HTML o un script; servirlo desde el mismo origen que la sesion es
  XSS almacenado. Aqui se miran las firmas reales y lo que no sea una imagen
  conocida se rechaza.
* **El nombre lo elige el servidor.** El del cliente solo se usa para la
  extension. Nada de ``../`` ni de rutas: se genera un nombre aleatorio y se
  sirve desde una ruta plana.
"""

from __future__ import annotations

import logging
import re
import secrets
from pathlib import Path

logger = logging.getLogger(__name__)

#: Tamano maximo aceptado. Un avatar o un adjunto de feed no necesita mas.
MAX_UPLOAD_BYTES = 5 * 1024 * 1024

#: Firma (magic bytes) -> extension canonica. Es la unica fuente de verdad del
#: tipo: el ``Content-Type`` y la extension que manda el cliente se ignoran.
_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\xff\xd8\xff", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"GIF87a", "gif"),
    (b"GIF89a", "gif"),
    (b"RIFF", "webp"),  # RIFF....WEBP; se comprueba WEBP mas abajo
)

_SAFE_STEM = re.compile(r"[^a-z0-9]+")


class UploadError(Exception):
    """Subida rechazada. ``code`` es apto para una URL de aviso."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def detect_image_type(data: bytes) -> str | None:
    """Devuelve ``jpg``/``png``/``gif``/``webp`` o ``None`` si no es una imagen.

    Se leen los magic bytes, no el nombre del fichero: es lo unico que un
    cliente no puede falsificar sin dejar de ser la imagen que dice ser.
    """
    if len(data) < 12:
        return None
    for signature, kind in _SIGNATURES:
        if data.startswith(signature):
            if kind == "webp":
                # RIFF es generico (tambien WAV/AVI); WEBP va en el offset 8.
                return "webp" if data[8:12] == b"WEBP" else None
            return kind
    return None


def safe_stem(raw_name: str) -> str:
    """Reduce el nombre del cliente a un tallo seguro y corto.

    Solo se conserva para dar contexto en el nombre final; nunca se usa como
    ruta. Se normaliza a minusculas y se recorta a 32 caracteres.
    """
    stem = Path(raw_name or "").stem.lower()
    stem = _SAFE_STEM.sub("-", stem).strip("-")
    return stem[:32] or "media"


def store_image(data: bytes, *, raw_name: str, upload_dir: Path) -> str:
    """Guarda ``data`` si es una imagen valida y devuelve su URL publica.

    Lanza :class:`UploadError` con un codigo estable cuando no se puede.
    """
    if not data:
        raise UploadError("vacio", "El archivo llego vacio.")

    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadError(
            "demasiado_grande",
            f"El archivo supera {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )

    kind = detect_image_type(data)
    if kind is None:
        raise UploadError(
            "formato_no_soportado",
            "Solo se aceptan imagenes JPG, PNG, GIF o WebP.",
        )

    upload_dir.mkdir(parents=True, exist_ok=True)
    # ``secrets.token_hex`` en vez de un contador: el nombre no debe ser
    # adivinable ni colisionar entre subidas concurrentes.
    filename = f"{safe_stem(raw_name)}-{secrets.token_hex(8)}.{kind}"
    target = upload_dir / filename
    target.write_bytes(data)

    return f"/static/uploads/{filename}"
