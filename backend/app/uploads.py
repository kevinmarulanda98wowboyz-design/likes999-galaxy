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

import hashlib
import hmac
import logging
import os
import re
import secrets
from pathlib import Path

from .config import settings

logger = logging.getLogger(__name__)

#: Prefijo publico estable. Cambiar el directorio fisico no cambia las URLs.
PUBLIC_UPLOADS_URL = "/static/uploads"

#: Las historias usan una clave interna, nunca una URL publica. La clave se
#: firma con HMAC y se resuelve contra el directorio privado en el endpoint.
STORY_MEDIA_PREFIX = "story-media:"

#: Directorio historico de desarrollo, servido desde el propio arbol.
DEFAULT_UPLOADS_DIR = Path(__file__).resolve().parent / "static" / "uploads"

#: Tamano maximo aceptado para una imagen. Un avatar o un adjunto de feed no
#: necesita mas.
MAX_UPLOAD_BYTES = 5 * 1024 * 1024

#: Tamano maximo para un clip de video. Mas holgado que la imagen, pero acotado:
#: 30 segundos de un movil rondan los 10-25 MB, y el disco de Render Free es
#: efimero y compartido.
def _env_int(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, ""))
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


MAX_VIDEO_BYTES = _env_int("LIKES999_MAX_VIDEO_MB", 60) * 1024 * 1024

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
_SAFE_FILENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}")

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


def _story_uploads_path(raw: str | None, public_dir: Path) -> Path:
    value = (raw or "").strip()
    if not value:
        return (public_dir.parent / "story-uploads").resolve()
    path = Path(value)
    if not path.is_absolute():
        raise UploadConfigError(
            "LIKES999_STORY_UPLOADS_DIR debe ser una ruta absoluta."
        )
    path = path.resolve()
    try:
        path.relative_to(public_dir.resolve())
    except ValueError:
        return path
    raise UploadConfigError(
        "LIKES999_STORY_UPLOADS_DIR no puede estar dentro de "
        "LIKES999_UPLOADS_DIR: el directorio publico no debe servir historias."
    )


def ensure_story_uploads_dir() -> Path:
    """Crea y valida el directorio privado de historias."""
    path = STORY_UPLOADS_DIR
    if not path.is_absolute():
        raise UploadConfigError(
            "LIKES999_STORY_UPLOADS_DIR debe ser una ruta absoluta."
        )
    try:
        path.relative_to(UPLOADS_DIR.resolve())
    except ValueError:
        prepared = _prepare_uploads_dir(path)
        try:
            os.chmod(prepared, 0o700)
        except OSError as exc:
            raise UploadConfigError(
                f"No se pudo restringir el directorio privado {prepared}: {exc}"
            ) from exc
        return prepared
    raise UploadConfigError(
        "El directorio privado de historias no puede estar dentro del publico."
    )


#: Directorio privado, deliberadamente fuera del arbol servido por
#: ``/static/uploads``. No se monta en ninguna ruta HTTP: solo lo sirve el
#: endpoint autenticado de historias.
STORY_UPLOADS_DIR = _story_uploads_path(settings.story_uploads_dir, UPLOADS_DIR)


def _story_media_secret() -> bytes:
    return (
        settings.story_media_secret
        or settings.session_secret
        or settings.api_key_pepper
        or "griid-story-media-dev"
    ).encode("utf-8")


def _safe_media_filename(name: str) -> bool:
    return bool(name) and bool(_SAFE_FILENAME.fullmatch(name)) and name not in {".", ".."}


def safe_media_filename(name: str) -> bool:
    """Valida un nombre plano de media sin permitir rutas ni separadores."""
    return _safe_media_filename(name)


def story_media_signature(user_id: int, filename: str) -> str:
    message = f"{int(user_id)}:{filename}".encode("utf-8")
    return hmac.new(_story_media_secret(), message, hashlib.sha256).hexdigest()[:32]


def story_media_key(user_id: int, filename: str) -> str:
    if not _safe_media_filename(filename):
        raise ValueError("Nombre de media no valido.")
    return (
        f"{STORY_MEDIA_PREFIX}{int(user_id)}:{filename}:"
        f"{story_media_signature(int(user_id), filename)}"
    )


def parse_story_media_key(value: str, *, owner_id: int | None = None) -> str | None:
    """Devuelve el nombre firmado o ``None`` si la clave no es valida."""
    if not value.startswith(STORY_MEDIA_PREFIX):
        return None
    parts = value[len(STORY_MEDIA_PREFIX):].split(":")
    if len(parts) != 3:
        return None
    raw_owner, filename, signature = parts
    if not raw_owner.isdigit() or not _safe_media_filename(filename):
        return None
    key_owner = int(raw_owner)
    if owner_id is not None and key_owner != int(owner_id):
        return None
    expected = story_media_signature(key_owner, filename)
    if not hmac.compare_digest(signature, expected):
        return None
    return filename


def _safe_child(base: Path, filename: str) -> Path | None:
    if not _safe_media_filename(filename):
        return None
    try:
        root = base.resolve()
        target = (root / filename).resolve()
        target.relative_to(root)
    except (OSError, ValueError):
        return None
    return target


def story_media_path(
    media: str,
    *,
    owner_id: int | None = None,
    public_dir: Path | None = None,
    private_dir: Path | None = None,
) -> Path | None:
    """Resuelve una clave privada o una URL publica legacy a un archivo real."""
    public_root = public_dir or UPLOADS_DIR
    private_root = private_dir or STORY_UPLOADS_DIR
    if media.startswith(STORY_MEDIA_PREFIX):
        filename = parse_story_media_key(media, owner_id=owner_id)
        return _safe_child(private_root, filename) if filename else None
    if media.startswith(f"{PUBLIC_UPLOADS_URL}/"):
        filename = media.rsplit("/", 1)[-1]
        return _safe_child(public_root, filename)
    return None


def _write(data: bytes, *, filename: str, upload_dir: Path) -> None:
    """Escribe el archivo; convierte fallos de disco en ``StorageError``."""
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


def _save(data: bytes, *, filename: str, upload_dir: Path) -> str:
    """Escribe el archivo y devuelve la URL publica invariante."""
    _write(data, filename=filename, upload_dir=upload_dir)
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


def _store_image_file(data: bytes, *, raw_name: str, upload_dir: Path) -> str:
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
    _write(data, filename=filename, upload_dir=upload_dir)
    return filename


def store_image(data: bytes, *, raw_name: str, upload_dir: Path) -> str:
    """Guarda una imagen publica y devuelve su URL invariante."""
    filename = _store_image_file(data, raw_name=raw_name, upload_dir=upload_dir)
    return f"{PUBLIC_UPLOADS_URL}/{filename}"


def store_story_image(
    data: bytes, *, raw_name: str, owner_id: int, upload_dir: Path | None = None
) -> str:
    """Guarda una imagen en el namespace privado y devuelve una clave firmada."""
    target_dir = upload_dir or STORY_UPLOADS_DIR
    filename = _store_image_file(data, raw_name=raw_name, upload_dir=target_dir)
    try:
        os.chmod(target_dir / filename, 0o600)
    except OSError as exc:
        try:
            (target_dir / filename).unlink(missing_ok=True)
        except OSError:
            pass
        raise StorageError() from exc
    return story_media_key(owner_id, filename)


def detect_story_media(data: bytes) -> tuple[str, str] | None:
    """Devuelve ``(kind, extension)`` de una historia: imagen o video."""
    image = detect_image_type(data)
    if image:
        return "image", image
    video = detect_video_type(data)
    if video:
        return "video", video
    return None


def store_story_media(
    data: bytes, *, raw_name: str, owner_id: int, upload_dir: Path | None = None
) -> tuple[str, str]:
    """Guarda imagen o video de historia y devuelve ``(clave_firmada, kind)``.

    Mismo namespace privado que las imagenes: el video tampoco se sirve por
    ``/static/uploads``; solo lo entrega el endpoint autenticado de historias.
    """
    target_dir = upload_dir or STORY_UPLOADS_DIR
    if not data:
        raise UploadError("vacio", "El archivo llego vacio.")
    detected = detect_story_media(data)
    if detected is None:
        raise UploadError(
            "formato_no_soportado",
            "La historia admite una imagen JPG, PNG, GIF o WebP, o un video MP4/WebM.",
        )
    kind, extension = detected
    limit = MAX_VIDEO_BYTES if kind == "video" else MAX_UPLOAD_BYTES
    if len(data) > limit:
        raise UploadError(
            "demasiado_grande",
            f"El archivo supera {limit // (1024 * 1024)} MB.",
        )
    filename = f"{safe_stem(raw_name)}-{secrets.token_hex(8)}.{extension}"
    _write(data, filename=filename, upload_dir=target_dir)
    try:
        os.chmod(target_dir / filename, 0o600)
    except OSError as exc:
        try:
            (target_dir / filename).unlink(missing_ok=True)
        except OSError:
            pass
        raise StorageError() from exc
    return story_media_key(owner_id, filename), kind


_MEDIA_TYPES = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "mp4": "video/mp4",
    "webm": "video/webm",
    "ogv": "video/ogg",
}


def media_type_for_path(path: Path) -> str:
    """``Content-Type`` segun la extension ya validada por magic bytes."""
    return _MEDIA_TYPES.get(path.suffix.lower().lstrip("."), "application/octet-stream")


def detect_story_media_from_path(path: Path | None) -> str | None:
    """Tipo de una historia ya guardada, leido de sus magic bytes."""
    if path is None or not path.is_file():
        return None
    try:
        head = path.read_bytes()[:12]
    except OSError:
        return None
    detected = detect_story_media(head)
    return detected[0] if detected else None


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
