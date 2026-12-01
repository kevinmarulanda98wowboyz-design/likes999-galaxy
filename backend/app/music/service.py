"""Servicio de biblioteca musical de GRIID (solo metadatos).

No hay reproductor propio ni catalogo espejo: se consulta al proveedor y se
normaliza lo que devuelve. Un campo que el proveedor no entrega queda vacio o en
``None``, nunca en un valor inventado.
"""

from __future__ import annotations

from typing import Any

from . import epidemic

MAX_LIMIT = 30
#: Un fragmento de historia no puede superar esto: el formato es corto y el
#: proveedor factura por pista usada.
MAX_FRAGMENT_SECONDS = 30
MIN_FRAGMENT_SECONDS = 3
DEFAULT_FRAGMENT_SECONDS = 15
GENRE_HINTS = (
    "gaming",
    "phonk",
    "edm",
    "electronic",
    "hip-hop",
    "trap",
    "epic",
    "cinematic",
    "instrumental",
    "latin",
    "brazilian",
    "colombian",
    "ambient",
)


def _names(entries: Any) -> list[str]:
    if not isinstance(entries, list):
        return []
    out: list[str] = []
    for entry in entries:
        if isinstance(entry, dict):
            name = str(entry.get("name") or "").strip()
        else:
            name = str(entry or "").strip()
        if name:
            out.append(name)
    return out


def _image(images: Any) -> str:
    if isinstance(images, dict):
        for key in ("S", "default", "M", "XS"):
            value = str(images.get(key) or "").strip()
            if value:
                return value
    return ""


def normalise_track(raw: Any) -> dict[str, Any] | None:
    """Normaliza una pista del proveedor. ``None`` si no trae identificador."""
    if not isinstance(raw, dict):
        return None
    track_id = str(raw.get("id") or "").strip()
    if not track_id:
        return None
    length = raw.get("length")
    try:
        duration = int(length) if length is not None else None
    except (TypeError, ValueError):
        duration = None
    preview_url = str(raw.get("previewUrl") or raw.get("audioUrl") or "").strip()
    return {
        "id": track_id,
        "title": str(raw.get("title") or "").strip(),
        "artists": _names(raw.get("mainArtists")) + _names(raw.get("featuredArtists")),
        "genres": _names(raw.get("genres")),
        "moods": _names(raw.get("moods")),
        "bpm": raw.get("bpm") if isinstance(raw.get("bpm"), int) else None,
        "duration_seconds": duration,
        "image_url": _image(raw.get("images")),
        "has_vocals": raw.get("hasVocals") if isinstance(raw.get("hasVocals"), bool) else None,
        "isrc": str(raw.get("isrc") or "").strip(),
        # ``preview_url`` solo existe si el proveedor la entrega. Con la
        # credencial de prototipo no llega ninguna: el cliente muestra el aviso
        # de que no hay reproduccion, no un reproductor vacio.
        "preview_url": preview_url,
        "preview_available": bool(preview_url),
        "is_preview_only": bool(raw.get("isPreviewOnly")),
        "source": "epidemic_sound",
    }


def search(term: str, *, limit: int = 20, genre: str = "") -> list[dict[str, Any]]:
    cleaned = (term or "").strip()[:80]
    if not cleaned:
        return []
    capped = max(1, min(int(limit or 20), MAX_LIMIT))
    payload = epidemic.get(
        "/v0/tracks/search", {"term": cleaned, "limit": capped}
    )
    tracks = payload.get("tracks")
    if not isinstance(tracks, list):
        return []
    out = [track for track in (normalise_track(item) for item in tracks) if track]
    wanted = (genre or "").strip().lower()
    if wanted:
        out = [
            track
            for track in out
            if any(wanted in name.lower() for name in track["genres"] + track["moods"])
        ]
    return out


def genres() -> list[dict[str, Any]]:
    payload = epidemic.get("/v0/genres")
    raw = payload.get("genres")
    if not isinstance(raw, list):
        return []
    out: list[dict[str, Any]] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        genre_id = str(entry.get("id") or "").strip()
        name = str(entry.get("name") or "").strip()
        if genre_id and name:
            out.append({"id": genre_id, "name": name, "image_url": _image(entry.get("images"))})
    return out


class SelectionError(RuntimeError):
    """Seleccion musical invalida. ``code`` viaja a la respuesta HTTP."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _fragment(music: dict[str, Any], duration: int) -> tuple[int, int]:
    try:
        start = max(0, int(music.get("start_seconds") or 0))
    except (TypeError, ValueError):
        start = 0
    try:
        end = int(music.get("end_seconds") or 0)
    except (TypeError, ValueError):
        end = 0
    if duration:
        start = min(start, max(0, duration - 1))
    if end <= start:
        end = start + DEFAULT_FRAGMENT_SECONDS
    if duration:
        end = min(end, duration)
    if end - start > MAX_FRAGMENT_SECONDS:
        end = start + MAX_FRAGMENT_SECONDS
    if end - start < MIN_FRAGMENT_SECONDS:
        raise SelectionError(
            "fragmento_corto",
            f"El fragmento debe durar al menos {MIN_FRAGMENT_SECONDS} segundos.",
        )
    return start, end


def verify_selection(music: dict[str, Any]) -> dict[str, Any]:
    """Revalida pista y fragmento contra el catalogo antes de guardarlos.

    Falla en cerrado: sin confirmacion del proveedor no se guarda musica. El
    fragmento lo limita el servidor, no el cliente.
    """
    from . import epidemic

    track_id = str(music.get("track_id") or "").strip()[:64]
    title = str(music.get("title") or "").strip()[:200]
    artists = str(music.get("artists") or "").strip()[:200]
    if not track_id:
        raise SelectionError("musica_invalida", "La pista seleccionada no trae identificador.")
    try:
        found = verify_track(track_id, title=title)
    except epidemic.MusicNotConfigured:
        raise SelectionError(
            "musica_no_configurada",
            "La biblioteca musical no esta configurada en este despliegue.",
        ) from None
    except epidemic.MusicError:
        raise SelectionError(
            "musica_no_disponible",
            "No se pudo verificar la pista con el proveedor. Intenta de nuevo.",
        ) from None
    if found is None:
        raise SelectionError(
            "musica_no_verificada",
            "La pista no aparece en el catalogo del proveedor.",
        )
    duration = int(found.get("duration_seconds") or 0)
    start, end = _fragment(music, duration)
    return {
        "track_id": found["id"],
        "title": found["title"] or title,
        "artists": ", ".join(found["artists"]) or artists,
        "start_seconds": start,
        "end_seconds": end,
        "license_status": "catalog_verified",
        "usage_scope": "preview_only" if found.get("is_preview_only") else "catalog",
    }


def verify_track(track_id: str, *, title: str = "") -> dict[str, Any] | None:
    """Confirma que la pista existe en el catalogo del proveedor.

    No hay endpoint de detalle por id en el nivel de acceso actual, asi que la
    verificacion se hace buscando el titulo y exigiendo que el id coincida. Si no
    coincide, la seleccion se rechaza: una pista no se da por valida porque el
    cliente lo diga.
    """
    wanted = (track_id or "").strip()
    if not wanted:
        return None
    term = (title or "").strip()
    if not term:
        return None
    payload = epidemic.get("/v0/tracks/search", {"term": term[:80], "limit": MAX_LIMIT})
    tracks = payload.get("tracks")
    if not isinstance(tracks, list):
        return None
    for item in tracks:
        if isinstance(item, dict) and str(item.get("id") or "").strip() == wanted:
            return normalise_track(item)
    return None


def status() -> dict[str, Any]:
    return {
        "configured": epidemic.configured(),
        "provider": "epidemic_sound",
        "preview_playback": "provider_dependent",
        "genres_hint": list(GENRE_HINTS),
    }
