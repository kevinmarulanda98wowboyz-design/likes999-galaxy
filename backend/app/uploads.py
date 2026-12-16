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
import io
import logging
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import zipfile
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

#: La historia se edita en el telefono y admite una foto de camara sin recortar.
MAX_STORY_MEDIA_BYTES = 8 * 1024 * 1024

#: Tamano maximo para un clip de video. Dos minutos de un movil rondan los
#: 100-150 MB; el tope queda holgado para no rechazar una grabacion normal.
def _env_int(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, ""))
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


MAX_VIDEO_BYTES = _env_int("LIKES999_MAX_VIDEO_MB", 120) * 1024 * 1024

#: Duracion maxima de un clip. Coincide con ``video_rights.MAX_CLIP_SECONDS``.
MAX_VIDEO_SECONDS = _env_int("LIKES999_MAX_CLIP_SECONDS", 120)

#: Los clips pequenos no se recodifican: el coste de CPU supera la ganancia.
VIDEO_COMPRESS_THRESHOLD_BYTES = _env_int("LIKES999_VIDEO_COMPRESS_MB", 12) * 1024 * 1024

#: Ancho maximo de salida. Mantener 1080p conserva la calidad visible en movil
#: y evita reenviar un 4K que ninguna pantalla de la app va a mostrar.
VIDEO_MAX_WIDTH = _env_int("LIKES999_VIDEO_MAX_WIDTH", 1920)

#: Una nota de voz no necesita el tamano de un clip: 5 minutos de Opus rondan
#: 2-4 MB. El tope protege el disco sin cortar conversaciones normales.
MAX_AUDIO_BYTES = _env_int("LIKES999_MAX_AUDIO_MB", 12) * 1024 * 1024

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


def detect_audio_type(data: bytes) -> str | None:
    """Devuelve ``webm``/``ogg``/``m4a``/``wav`` o ``None``.

    Los contenedores de audio comparten firmas con los de video. No se intenta
    distinguir pistas: si el navegador puede grabarlo y reproducirlo, el
    contenedor es suficiente. El ``Content-Type`` del cliente no se usa.
    """
    if len(data) < 12:
        return None
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    if data.startswith(b"OggS"):
        return "ogg"
    if data[4:8] == b"ftyp":
        return "m4a"
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        return "wav"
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


def _store_image_file(
    data: bytes,
    *,
    raw_name: str,
    upload_dir: Path,
    max_bytes: int = MAX_UPLOAD_BYTES,
) -> str:
    if not data:
        raise UploadError("vacio", "El archivo llego vacio.")

    if len(data) > max_bytes:
        raise UploadError(
            "demasiado_grande",
            f"El archivo supera {max_bytes // (1024 * 1024)} MB.",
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
    filename = _store_image_file(
        data,
        raw_name=raw_name,
        upload_dir=target_dir,
        max_bytes=MAX_STORY_MEDIA_BYTES,
    )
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
    limit = MAX_STORY_MEDIA_BYTES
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
    "ogg": "audio/ogg",
    "m4a": "audio/mp4",
    "wav": "audio/wav",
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


def _ffmpeg_binary() -> str | None:
    return shutil.which(os.environ.get("LIKES999_FFMPEG_BIN", "ffmpeg"))


def _ffprobe_binary() -> str | None:
    return shutil.which(os.environ.get("LIKES999_FFPROBE_BIN", "ffprobe"))


def _video_seconds(path: Path) -> float | None:
    """Duracion real del contenedor, si ffprobe esta disponible."""
    ffprobe = _ffprobe_binary()
    if ffprobe is None:
        return None
    command = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=20, check=False
        )
        seconds = float(result.stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return seconds if seconds > 0 else None


def _compress_video(source: Path, *, workdir: Path) -> bytes | None:
    """Recodifica el video a H.264 sin tocar la pista de audio.

    El audio se copia tal cual; si el contenedor de destino no lo admite,
    ffmpeg falla y se conserva el archivo original. ``None`` si no se puede.
    """
    ffmpeg = _ffmpeg_binary()
    if ffmpeg is None:
        return None
    target = workdir / "optimized.mp4"
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-map",
        "0:a?",
        "-vf",
        f"scale=min({VIDEO_MAX_WIDTH}\\,iw):-2",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "copy",
        "-movflags",
        "+faststart",
        "-threads",
        "2",
        str(target),
    ]
    try:
        subprocess.run(
            command, capture_output=True, timeout=300, check=True
        )
    except (OSError, subprocess.SubprocessError):
        logger.warning("ffmpeg no pudo comprimir el video", exc_info=True)
        return None
    if not target.is_file():
        return None
    compressed = target.read_bytes()
    if len(compressed) < 12 or detect_video_type(compressed) != "mp4":
        return None
    return compressed


def _optimize_video(data: bytes, kind: str) -> tuple[bytes, str]:
    """Mide la duracion y comprime si el archivo es grande. Nunca falla en cerrado.

    Si ffmpeg/ffprobe no estan instalados o el recodificado falla, se guarda el
    original. Un video valido no se rechaza por no poder optimizarlo.
    """
    try:
        with tempfile.TemporaryDirectory(prefix="griid-video-") as tmp:
            source = Path(tmp) / f"source.{kind}"
            source.write_bytes(data)
            seconds = _video_seconds(source)
            if seconds is not None and seconds > MAX_VIDEO_SECONDS + 0.5:
                raise UploadError(
                    "demasiado_largo",
                    f"El video supera los {MAX_VIDEO_SECONDS // 60} minutos permitidos.",
                )
            # Solo el MP4 acepta la pista de audio original al recomprimir. En
            # WebM/OGV se guarda el archivo tal cual para no recodificar audio.
            if kind != "mp4" or len(data) < VIDEO_COMPRESS_THRESHOLD_BYTES:
                return data, kind
            compressed = _compress_video(source, workdir=Path(tmp))
            if compressed is None or len(compressed) >= len(data):
                return data, kind
            logger.info("video comprimido: %s -> %s bytes", len(data), len(compressed))
            return compressed, "mp4"
    except OSError:
        logger.warning("no se pudo optimizar el video", exc_info=True)
        return data, kind


def store_video(data: bytes, *, raw_name: str, upload_dir: Path) -> str:
    """Guarda un clip de video valido y devuelve su URL publica.

    El tipo lo deciden los bytes. La duracion se mide con ``ffprobe`` cuando
    esta disponible; si no, se confia en el cliente. Los MP4 grandes se
    recodifican a H.264 (CRF 23, maximo 1080p) y conservan la pista de audio
    original; WebM/OGV se guardan tal cual.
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
            "Solo se aceptan clips MP4/MOV, WebM u OGV.",
        )

    data, kind = _optimize_video(data, kind)
    filename = f"{safe_stem(raw_name)}-{secrets.token_hex(8)}.{kind}"
    return _save(data, filename=filename, upload_dir=upload_dir)


def store_audio(data: bytes, *, raw_name: str, upload_dir: Path) -> str:
    """Guarda una nota de voz y devuelve su URL publica.

    La duracion no se lee aqui: el servidor no decodifica contenedores. Se
    acota lo que si controla, el tamano y el formato, y el cliente declara la
    duracion solo para pintarla.
    """
    if not data:
        raise UploadError("vacio", "La nota de voz llego vacia.")

    if len(data) > MAX_AUDIO_BYTES:
        raise UploadError(
            "demasiado_grande",
            f"La nota de voz supera {MAX_AUDIO_BYTES // (1024 * 1024)} MB.",
        )

    kind = detect_audio_type(data)
    if kind is None:
        raise UploadError(
            "formato_no_soportado",
            "Solo se aceptan notas de voz WebM, OGG, M4A o WAV.",
        )

    filename = f"{safe_stem(raw_name)}-{secrets.token_hex(8)}.{kind}"
    return _save(data, filename=filename, upload_dir=upload_dir)


# --------------------------------------------------------------------------- #
# Herramientas de la comunidad
# --------------------------------------------------------------------------- #
#: Formatos aceptados. No se aceptan ejecutables directos: las apps Android
#: viajan como APK (un ZIP) y los packs como ZIP. Los archivos de configuracion
#: y sensibilidad son texto o binarios acotados.
TOOL_ALLOWED_EXTENSIONS = frozenset(
    {
        "apk",
        "zip",
        "rar",
        "7z",
        "cfg",
        "ini",
        "txt",
        "json",
        "csv",
        "xml",
        "sens",
        "lua",
        "bin",
        "dat",
        "pak",
        "obb",
        "md",
    }
)

#: Contenedores que se pueden abrir y revisar sin ejecutar nada.
TOOL_ZIP_EXTENSIONS = frozenset({"apk", "zip"})

#: Contenedores que no se pueden inspeccionar con la biblioteca estandar.
TOOL_UNSCANNED_ARCHIVES = frozenset({"rar", "7z"})

#: Extensiones que no deberian viajar dentro de un pack de la comunidad. Un
#: ZIP con un .exe/.bat/.ps1 no es una configuracion: es una via de ejecucion.
TOOL_SUSPICIOUS_EXTENSIONS = frozenset(
    {
        "exe",
        "scr",
        "bat",
        "cmd",
        "com",
        "pif",
        "lnk",
        "msi",
        "ps1",
        "vbs",
        "vbe",
        "js",
        "jse",
        "wsf",
        "wsh",
        "hta",
        "dll",
        "sys",
        "drv",
        "jar",
    }
)

#: Firmas de ejecutables nativos. Aunque el archivo se llame .cfg, si empieza
#: por MZ/ELF/Mach-O no se guarda.
_TOOL_EXECUTABLE_MAGIC = (
    b"MZ",
    b"\x7fELF",
    b"\xca\xfe\xba\xbe",
    b"\xcf\xfa\xed\xfe",
    b"\xfe\xed\xfa\xce",
    b"\xfe\xed\xfa\xcf",
)

_TOOL_MIME_TYPES = {
    "apk": "application/vnd.android.package-archive",
    "zip": "application/zip",
    "rar": "application/vnd.rar",
    "7z": "application/x-7z-compressed",
    "cfg": "text/plain",
    "ini": "text/plain",
    "txt": "text/plain",
    "json": "application/json",
    "csv": "text/csv",
    "xml": "application/xml",
    "sens": "application/octet-stream",
    "lua": "text/plain",
    "bin": "application/octet-stream",
    "dat": "application/octet-stream",
    "pak": "application/octet-stream",
    "obb": "application/octet-stream",
    "md": "text/markdown",
}

#: Un ZIP de 500 MB descomprimido ya es demasiado para una herramienta movil.
MAX_TOOL_UNCOMPRESSED_BYTES = 500 * 1024 * 1024
MAX_TOOL_ZIP_ENTRIES = 5000
MAX_TOOL_ZIP_RATIO = 200


def _tool_uploads_path(raw: str | None, public_dir: Path) -> Path:
    value = (raw or "").strip()
    if not value:
        return (public_dir.parent / "community-tools").resolve()
    path = Path(value)
    if not path.is_absolute():
        raise UploadConfigError(
            "LIKES999_TOOL_UPLOADS_DIR debe ser una ruta absoluta."
        )
    path = path.resolve()
    try:
        path.relative_to(public_dir.resolve())
    except ValueError:
        return path
    raise UploadConfigError(
        "LIKES999_TOOL_UPLOADS_DIR no puede estar dentro de "
        "LIKES999_UPLOADS_DIR: el directorio publico no debe servir herramientas."
    )


def ensure_tool_uploads_dir() -> Path:
    """Crea el directorio privado de herramientas con permisos 0700."""
    path = TOOL_UPLOADS_DIR
    if not path.is_absolute():
        raise UploadConfigError(
            "LIKES999_TOOL_UPLOADS_DIR debe ser una ruta absoluta."
        )
    try:
        path.relative_to(UPLOADS_DIR.resolve())
    except ValueError:
        prepared = _prepare_uploads_dir(path)
        try:
            os.chmod(prepared, 0o700)
        except OSError as exc:
            raise UploadConfigError(
                f"No se pudo restringir el directorio de herramientas {prepared}: {exc}"
            ) from exc
        return prepared
    raise UploadConfigError(
        "El directorio de herramientas no puede estar dentro del publico."
    )


#: Ruta privada compartida por el arranque y la API. Las descargas se sirven
#: con ``FileResponse`` desde un endpoint, nunca por ``/static``.
TOOL_UPLOADS_DIR = _tool_uploads_path(settings.tool_uploads_dir, UPLOADS_DIR)


def tool_file_path(storage_name: str) -> Path | None:
    return _safe_child(TOOL_UPLOADS_DIR, storage_name)


def delete_tool_file(storage_name: str) -> None:
    path = tool_file_path(storage_name)
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("No se pudo borrar el archivo de herramienta (%s).", storage_name)


def tool_mime_type(extension: str) -> str:
    return _TOOL_MIME_TYPES.get(extension.lower().lstrip("."), "application/octet-stream")


def _tool_extension(raw_name: str) -> str:
    name = Path(raw_name or "").name.lower()
    if "." not in name:
        return ""
    extension = name.rsplit(".", 1)[1]
    return extension if re.fullmatch(r"[a-z0-9]{1,8}", extension) else ""


def _zip_entry_is_suspicious(name: str) -> bool:
    normalised = name.replace("\\", "/").lstrip("/")
    if not normalised or ".." in normalised.split("/"):
        return True
    extension = _tool_extension(normalised)
    return extension in TOOL_SUSPICIOUS_EXTENSIONS


def analyze_tool(data: bytes, *, raw_name: str) -> tuple[str, str, str]:
    """Valida firma, extension y contenido basico de una herramienta.

    Devuelve ``(extension, analysis_status, analysis_note)``. No es un
    antivirus: no ejecuta el archivo ni consulta firmas externas. Rechaza
    ejecutables directos y archivos ZIP/APK con rutas peligrosas o ejecutables
    dentro. Los RAR/7Z no se pueden abrir con la biblioteca estandar, asi que
    quedan en ``pending`` y la comunidad puede reportarlos.
    """
    if not data:
        raise UploadError("vacio", "El archivo llego vacio.")
    extension = _tool_extension(raw_name)
    if extension not in TOOL_ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(TOOL_ALLOWED_EXTENSIONS))
        raise UploadError(
            "tipo_no_permitido",
            f"Formato no permitido. Formatos aceptados: {allowed}.",
        )
    if len(data) > settings.tool_max_bytes:
        raise UploadError(
            "demasiado_grande",
            f"El archivo supera {settings.tool_max_bytes // (1024 * 1024)} MB.",
        )
    if any(data.startswith(signature) for signature in _TOOL_EXECUTABLE_MAGIC):
        raise UploadError(
            "ejecutable_no_permitido",
            "El archivo parece un ejecutable. Comprime la herramienta en ZIP o sube un APK.",
        )

    if extension in TOOL_ZIP_EXTENSIONS:
        if not data.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
            raise UploadError(
                "contenido_no_coincide",
                "El archivo no es un ZIP/APK valido.",
            )
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                infos = archive.infolist()
                if len(infos) > MAX_TOOL_ZIP_ENTRIES:
                    raise UploadError(
                        "archivo_sospechoso",
                        "El archivo tiene demasiadas entradas para revisarlo.",
                    )
                total = 0
                for info in infos:
                    if _zip_entry_is_suspicious(info.filename):
                        raise UploadError(
                            "archivo_sospechoso",
                            "El archivo contiene rutas o ejecutables no permitidos.",
                        )
                    total += int(info.file_size)
                    if total > MAX_TOOL_UNCOMPRESSED_BYTES:
                        raise UploadError(
                            "archivo_sospechoso",
                            "El contenido descomprimido es demasiado grande.",
                        )
                    if info.compress_size and info.file_size / info.compress_size > MAX_TOOL_ZIP_RATIO:
                        raise UploadError(
                            "archivo_sospechoso",
                            "El archivo parece un ZIP bomba.",
                        )
        except zipfile.BadZipFile as exc:
            raise UploadError(
                "contenido_no_coincide",
                "El archivo no es un ZIP/APK valido.",
            ) from exc
        return extension, "basic_ok", "ZIP/APK revisado: rutas y ejecutables basicos."

    if extension in TOOL_UNSCANNED_ARCHIVES:
        magic = b"Rar!\x1a\x07" if extension == "rar" else b"7z\xbc\xaf\x27\x1c"
        if not data.startswith(magic):
            raise UploadError(
                "contenido_no_coincide",
                f"El archivo no es un {extension.upper()} valido.",
            )
        return (
            extension,
            "pending",
            "Contenedor comprimido no inspeccionado por el servidor. Revisalo antes de usarlo.",
        )

    return extension, "basic_ok", "Firma, extension y tamano revisados."


def store_tool(
    data: bytes, *, raw_name: str
) -> tuple[str, str, str, str, str, str]:
    """Guarda una herramienta validada en el directorio privado.

    Devuelve ``(storage_name, extension, sha256, analysis_status,
    analysis_note, mime_type)``. El nombre lo genera el servidor; el del
    cliente solo aporta la extension ya validada.
    """
    extension, analysis_status, analysis_note = analyze_tool(data, raw_name=raw_name)
    filename = f"tool-{secrets.token_hex(16)}.{extension}"
    _write(data, filename=filename, upload_dir=TOOL_UPLOADS_DIR)
    target = TOOL_UPLOADS_DIR / filename
    try:
        os.chmod(target, 0o600)
    except OSError as exc:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
        raise StorageError() from exc
    return (
        filename,
        extension,
        hashlib.sha256(data).hexdigest(),
        analysis_status,
        analysis_note,
        tool_mime_type(extension),
    )
