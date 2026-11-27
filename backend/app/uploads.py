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
import os
import re
import secrets
from pathlib import Path

from .config import settings

logger = logging.getLogger(__name__)

#: Prefijo publico estable. Cambiar el directorio fisico no cambia las URLs.
PUBLIC_UPLOADS_URL = "/static/uploads"

#: Directorio historico de desarrollo, servido desde el propio arbol.
DEFAULT_UPLOADS_DIR = Path(__file__).resolve().parent / "static" / "uploads"

#: Tamano maximo aceptado para una imagen. Un avatar o un adjunto de feed no
#: necesita mas.
MAX_UPLOAD_BYTES = 5 * 1024 * 1024

#: Tamano maximo para un clip de video. Mas holgado que la imagen, pero acotado:
#: 30 segundos de un movil rondan los 10-25 MB, y el disco de Render Free es
#: efimero y compartido.
MAX_VIDEO_BYTES = 25 * 1024 * 1024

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

#: Firma de contenedor de video -> extension. Solo se aceptan los formatos que
#: cualquier movil graba y que un ``<video>`` reproduce sin transcodificar.
_VIDEO_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\x1a\x45\xdf\xa3", "webm"),  # Matroska/WebM (EBML)
    (b"OggS", "ogv"),
)


class UploadError(Exception):
    """Subida rechazada. ``code`` es apto para una URL de aviso."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class StorageError(RuntimeError):
    """Fallo interno al persistir un archivo; nunca es culpa del cliente."""

    code = "almacenamiento"

    def __init__(self, message: str = "No se pudo guardar el archivo.") -> None:
        super().__init__(message)
        self.message = message


class UploadConfigError(RuntimeError):
    """Configuracion del directorio de uploads invalida o inutilizable."""


def _uploads_path(raw: str | None = None) -> Path:
    """Calcula la ruta sin crear ni escribir nada en disco.

    Las rutas absolutas se normalizan para que ``StaticFiles`` y la API usen
    exactamente el mismo valor. Una ruta relativa se conserva para que el
    arranque pueda rechazarla con un mensaje operativo claro.
    """
    value = (raw or "").strip()
    if not value:
        return DEFAULT_UPLOADS_DIR.resolve()
    path = Path(value)
    return path.resolve() if path.is_absolute() else path


def resolve_uploads_dir(raw: str | None = None) -> Path:
    """Resuelve y valida la ruta, sin crear el directorio."""
    path = _uploads_path(raw)
    if not path.is_absolute():
        raise UploadConfigError(
            "LIKES999_UPLOADS_DIR debe ser una ruta absoluta."
        )
    return path


def _prepare_uploads_dir(path: Path) -> Path:
    if path.exists() and not path.is_dir():
        raise UploadConfigError(
            f"El directorio de uploads no es un directorio: {path}"
        )

    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise UploadConfigError(
            f"No se pudo crear el directorio de uploads {path}: {exc}"
        ) from exc

    if not path.is_dir():
        raise UploadConfigError(f"El directorio de uploads no existe: {path}")
    if not os.access(path, os.W_OK | os.X_OK):
        raise UploadConfigError(f"El directorio de uploads no es escribible: {path}")
    return path


def configured_dir(raw: str | None = None) -> Path:
    """Resuelve, crea y comprueba una ruta de uploads explicita."""
    return _prepare_uploads_dir(resolve_uploads_dir(raw))


def ensure_uploads_dir() -> Path:
    """Crea y valida la ruta compartida durante el arranque de la app."""
    path = UPLOADS_DIR
    if not path.is_absolute():
        raise UploadConfigError(
            "LIKES999_UPLOADS_DIR debe ser una ruta absoluta."
        )
    return _prepare_uploads_dir(path)


#: Ruta compartida por ``main.py`` y ``api_v2.py``. El import solo la calcula;
#: ``ensure_uploads_dir()`` la crea y valida al arrancar la aplicación.
UPLOADS_DIR = _uploads_path(settings.uploads_dir)


def _save(data: bytes, *, filename: str, upload_dir: Path) -> str:
    """Escribe el archivo y devuelve la URL publica invariante.

    Un fallo de disco se registra como error operativo y se convierte en
    :class:`StorageError`; no se confunde con una validacion del archivo.
    """
    target = upload_dir / filename
    try:
        upload_dir.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    except OSError as exc:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            logger.warning("No se pudo limpiar el archivo parcial (%s).", filename)
        logger.error(
            "Fallo de almacenamiento al guardar media (%s): tipo=%s errno=%s",
            filename,
            type(exc).__name__,
            getattr(exc, "errno", None),
        )
        raise StorageError() from exc
    return f"{PUBLIC_UPLOADS_URL}/{filename}"


def detect_video_type(data: bytes) -> str | None:
    """Devuelve ``mp4``/``webm``/``ogv`` o ``None`` si no es un video soportado.

    El MP4 no tiene una firma fija al principio: la caja ``ftyp`` empieza en el
    offset 4 y su marca varia (``isom``, ``mp42``, ``avc1``...). Se comprueba
    que exista ``ftyp`` en su sitio, que es lo que distingue un MP4 de
    cualquier otro fichero.
    """
    if len(data) < 12:
        return None
    for signature, kind in _VIDEO_SIGNATURES:
        if data.startswith(signature):
            return kind
    if data[4:8] == b"ftyp":
        return "mp4"
    return None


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

    Lanza :class:`UploadError` con un codigo estable para errores de validacion
    y :class:`StorageError` si falla la escritura en disco.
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

    filename = f"{safe_stem(raw_name)}-{secrets.token_hex(8)}.{kind}"
    return _save(data, filename=filename, upload_dir=upload_dir)


def store_video(data: bytes, *, raw_name: str, upload_dir: Path) -> str:
    """Guarda un clip de video corto si es valido y devuelve su URL publica.

    Mismo criterio que :func:`store_image`: el tipo lo deciden los bytes. La
    duracion **no** se valida aqui: leerla exige decodificar el contenedor, y
    meter un decodificador de video en el proceso web es peor negocio que el
    problema que resuelve. El tope de 30 s se aplica en el cliente (que si
    puede leer ``duration`` sin coste) y el servidor acota lo que de verdad
    controla: el tamano y el formato.
    """
    if not data:
        raise UploadError("vacio", "El archivo llego vacio.")

    if len(data) > MAX_VIDEO_BYTES:
        raise UploadError(
            "demasiado_grande",
            f"El clip supera {MAX_VIDEO_BYTES // (1024 * 1024)} MB.",
        )

    kind = detect_video_type(data)
    if kind is None:
        raise UploadError(
            "formato_no_soportado",
            "Solo se aceptan clips MP4, WebM u OGV.",
        )

    filename = f"{safe_stem(raw_name)}-{secrets.token_hex(8)}.{kind}"
    return _save(data, filename=filename, upload_dir=upload_dir)
