"""Biblioteca musical de GRIID: Uncommon Ear primero, Epidemic como respaldo.

No hay catalogo espejo ni reproductor propio: se consulta al proveedor y se
normaliza lo que devuelve. Un campo que el proveedor no entrega queda vacio o en
``None``, nunca en un valor inventado.

Politica de licencias (``licenses.py``): por defecto solo se muestran pistas con
uso comercial permitido, sin share-alike, con licencia verificada y con linea de
credito cuando la licencia la exige. El filtro se aplica **en el servidor**, no
solo en la consulta: el proveedor podria devolver algo fuera de filtro.
"""

from __future__ import annotations

from typing import Any

from . import epidemic, licenses, uncommon_ear
from .errors import (
    MusicError,
    MusicNotFound,
    MusicNotConfigured,
    MusicRateLimited,
    MusicUnauthorized,
    MusicUnavailable,
)

__all__ = [
    "MAX_FRAGMENT_SECONDS",
    "MIN_FRAGMENT_SECONDS",
    "DEFAULT_FRAGMENT_SECONDS",
    "SelectionError",
    "MusicError",
    "MusicNotFound",
    "MusicNotConfigured",
    "MusicRateLimited",
    "MusicUnauthorized",
    "MusicUnavailable",
    "configured",
    "provider",
    "status",
    "search",
    "search_page",
    "track_detail",
    "similar",
    "filters",
    "genres",
    "verify_selection",
    "verify_track",
    "normalise_track",
]

MAX_LIMIT = 30
MAX_FRAGMENT_SECONDS = 30
MIN_FRAGMENT_SECONDS = 3
DEFAULT_FRAGMENT_SECONDS = 15

#: Categorias de la biblioteca. Los ids son los que admite Uncommon Ear; lo que
#: no exista en el catalogo no se inventa, se muestra como sugerencia de busqueda.
GENRE_HINTS = (
    "electronic",
    "synthwave",
    "chiptune",
    "hip-hop",
    "rock",
    "metal",
    "cinematic",
    "ambient",
)
MOOD_HINTS = ("upbeat", "epic", "intense", "calm")
USE_HINTS = ("loop", "stinger", "intro", "retro-game")
ENERGY_HINTS = ("calm", "steady", "driving")
TONE_HINTS = ("dark", "warm", "bright")


class SelectionError(RuntimeError):
    """Seleccion musical invalida. ``code`` viaja a la respuesta HTTP."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def provider() -> str:
    if uncommon_ear.configured():
        return "uncommon_ear"
    if epidemic.configured():
        return "epidemic_sound"
    return ""


def configured() -> bool:
    return bool(provider())


def _names(entries: Any) -> list[str]:
    if not isinstance(entries, list):
        return []
    out: list[str] = []
    for entry in entries:
        name = str(entry.get("name") if isinstance(entry, dict) else entry or "").strip()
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
    """Normaliza una pista de Epidemic Sound (formato historico)."""
    if not isinstance(raw, dict):
        return None
    track_id = str(raw.get("id") or "").strip()
    if not track_id:
        return None
    try:
        duration = int(raw.get("length")) if raw.get("length") is not None else None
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
        "preview_url": preview_url,
        "preview_available": bool(preview_url),
        "is_preview_only": bool(raw.get("isPreviewOnly")),
        "provider": "epidemic_sound",
        "source": "epidemic_sound",
        "allowed": True,
        "rejection_reason": "",
    }


def _seconds(value: Any) -> int | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return int(round(number)) if number > 0 else None


def normalise_uncommon(raw: Any) -> dict[str, Any] | None:
    """Normaliza una pista de Uncommon Ear y aplica la politica de licencias."""
    if not isinstance(raw, dict):
        return None
    track_id = str(raw.get("id") or "").strip()
    if not track_id:
        return None
    tags = raw.get("tags") if isinstance(raw.get("tags"), dict) else {}
    category = raw.get("category") if isinstance(raw.get("category"), dict) else {}
    verdict = licenses.evaluate(raw)
    preview_url = str(raw.get("preview_url") or "").strip()
    original_url = str(raw.get("original_url") or "").strip()
    return {
        "id": track_id,
        "title": str(raw.get("title") or "").strip(),
        "artists": [str(raw.get("artist") or "").strip()] if raw.get("artist") else [],
        "genres": [str(item) for item in tags.get("genre") or [] if item],
        "moods": [str(item) for item in tags.get("mood") or [] if item],
        "uses": [str(item) for item in tags.get("use") or [] if item],
        "instruments": [str(item) for item in tags.get("instrument") or [] if item],
        "category": str(category.get("label") or ""),
        "category_id": str(category.get("id") or ""),
        "bpm": _seconds(raw.get("bpm")),
        "duration_seconds": _seconds(raw.get("duration_s")),
        "image_url": "",
        "preview_url": preview_url,
        "preview_available": bool(preview_url),
        "original_url": original_url,
        "original_available": bool(original_url),
        "is_preview_only": not bool(original_url),
        "provider": "uncommon_ear",
        "source": "uncommon_ear",
        "allowed": bool(verdict["allowed"]),
        "rejection_reason": verdict["reason"],
        "credit_required": bool(verdict.get("credit_required")),
        "license": {
            "id": verdict["license_id"],
            "name": verdict["license_name"],
            "url": verdict["license_url"],
            "status": verdict["license_status"],
        },
        "terms": {
            "commercial": verdict["terms_commercial"],
            "credit": verdict["terms_credit"],
            "share_alike": verdict["terms_share_alike"],
        },
        "attribution": verdict["attribution"],
        "credit_line": verdict["credit_line"],
        "source_page": verdict["source_page"],
        "page_url": verdict["page_url"],
    }


def _normalise(raw: Any, which: str) -> dict[str, Any] | None:
    return normalise_uncommon(raw) if which == "uncommon_ear" else normalise_track(raw)


def _limit_value(limit: int) -> int:
    return max(1, min(int(limit or 20), MAX_LIMIT))


def search_page(
    term: str,
    *,
    limit: int = 20,
    cursor: str = "",
    genre: str = "",
    mood: str = "",
    energy: str = "",
    tone: str = "",
    use: str = "",
    include_rejected: bool = False,
) -> dict[str, Any]:
    """Una pagina de resultados ya filtrada por licencia.

    ``filtered_out`` cuenta las pistas descartadas por licencia: la interfaz
    puede explicar que el catalogo tiene mas, pero no mostrarlas.
    """
    cleaned = (term or "").strip()[:80]
    capped = _limit_value(limit)
    which = provider()
    if which == "uncommon_ear":
        payload = uncommon_ear.search(
            cleaned,
            limit=capped,
            cursor=cursor,
            genre=genre,
            mood=mood,
            energy=energy,
            tone=tone,
            use=use,
        )
    elif which == "epidemic_sound":
        payload = epidemic.get("/v0/tracks/search", {"term": cleaned or "gaming", "limit": capped})
    else:
        raise MusicNotConfigured("La biblioteca musical no esta configurada en este despliegue.")

    raw_tracks = payload.get("tracks")
    if not isinstance(raw_tracks, list):
        raw_tracks = []
    tracks: list[dict[str, Any]] = []
    rejected = 0
    for item in raw_tracks:
        track = _normalise(item, which)
        if track is None:
            continue
        if not track.get("allowed", True):
            rejected += 1
            if include_rejected:
                tracks.append(track)
            continue
        tracks.append(track)

    wanted = (genre or "").strip().lower()
    if wanted and which == "epidemic_sound":
        tracks = [
            track
            for track in tracks
            if any(wanted in name.lower() for name in track["genres"] + track["moods"])
        ]

    next_cursor = payload.get("cursor")
    return {
        "provider": which,
        "tracks": tracks,
        "cursor": str(next_cursor) if next_cursor not in (None, "") else "",
        "more": bool(next_cursor),
        "total": payload.get("total") if isinstance(payload.get("total"), (int, float)) else None,
        "filtered_out": rejected,
    }


def search(term: str, *, limit: int = 20, genre: str = "") -> list[dict[str, Any]]:
    return search_page(term, limit=limit, genre=genre)["tracks"]


def track_detail(track_id: str) -> dict[str, Any] | None:
    """Detalle de una pista. Devuelve tambien las rechazadas, con su motivo."""
    wanted = (track_id or "").strip()
    if not wanted:
        return None
    which = provider()
    if which == "uncommon_ear":
        return normalise_uncommon(uncommon_ear.track(wanted))
    if which == "epidemic_sound":
        return verify_track(wanted, title=wanted)
    raise MusicNotConfigured("La biblioteca musical no esta configurada en este despliegue.")


def similar(track_id: str, *, limit: int = 20, cursor: str = "") -> dict[str, Any]:
    wanted = (track_id or "").strip()
    if not wanted or provider() != "uncommon_ear":
        return {"tracks": [], "cursor": "", "more": False, "filtered_out": 0}
    payload = uncommon_ear.similar(wanted, limit=_limit_value(limit), cursor=cursor)
    tracks: list[dict[str, Any]] = []
    rejected = 0
    for item in payload.get("tracks") or []:
        track = normalise_uncommon(item)
        if track is None:
            continue
        if not track["allowed"]:
            rejected += 1
            continue
        tracks.append(track)
    next_cursor = payload.get("cursor")
    return {
        "tracks": tracks,
        "cursor": str(next_cursor) if next_cursor not in (None, "") else "",
        "more": bool(next_cursor),
        "filtered_out": rejected,
    }


def filters() -> dict[str, Any]:
    """Facetas reales del catalogo. Sin proveedor responde solo sugerencias."""
    if provider() != "uncommon_ear":
        return {
            "provider": provider(),
            "source": "hints",
            "genre": [{"id": item, "label": item, "track_count": None} for item in GENRE_HINTS],
            "mood": [{"id": item, "label": item, "track_count": None} for item in MOOD_HINTS],
            "use": [{"id": item, "label": item, "track_count": None} for item in USE_HINTS],
            "energy": [{"id": item, "label": item, "track_count": None} for item in ENERGY_HINTS],
            "tone": [{"id": item, "label": item, "track_count": None} for item in TONE_HINTS],
        }
    payload = uncommon_ear.meta()
    facets = payload.get("facets") if isinstance(payload.get("facets"), dict) else {}
    music = facets.get("music") if isinstance(facets.get("music"), dict) else {}

    def facet(name: str) -> list[dict[str, Any]]:
        raw = music.get(name)
        if not isinstance(raw, list):
            return []
        out: list[dict[str, Any]] = []
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            facet_id = str(entry.get("id") or "").strip()
            if not facet_id:
                continue
            count = entry.get("track_count")
            out.append(
                {
                    "id": facet_id,
                    "label": str(entry.get("label") or facet_id),
                    "track_count": count if isinstance(count, int) else None,
                }
            )
        return out

    return {
        "provider": "uncommon_ear",
        "source": "provider",
        "genre": facet("genre"),
        "mood": facet("mood"),
        "use": facet("use"),
        "energy": facet("energy"),
        "tone": facet("tone"),
    }


def genres() -> list[dict[str, Any]]:
    return [
        {"id": entry["id"], "name": entry["label"], "image_url": ""}
        for entry in filters()["genre"]
    ]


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


def _legal_payload(track: dict[str, Any], start: int, end: int) -> dict[str, Any]:
    license_data = track.get("license") if isinstance(track.get("license"), dict) else {}
    terms = track.get("terms") if isinstance(track.get("terms"), dict) else {}
    return {
        "provider": track.get("provider") or "uncommon_ear",
        "track_id": track["id"],
        "title": track.get("title") or "",
        "artists": ", ".join(track.get("artists") or []),
        "start_seconds": start,
        "end_seconds": end,
        "license_id": license_data.get("id") or "",
        "license_name": license_data.get("name") or "",
        "license_url": license_data.get("url") or "",
        "license_status": license_data.get("status") or "",
        "terms_commercial": terms.get("commercial"),
        "terms_credit": terms.get("credit") or "",
        "terms_share_alike": terms.get("share_alike"),
        "attribution": track.get("attribution") or "",
        "credit_line": track.get("credit_line") or "",
        "credit_required": bool(track.get("credit_required")),
        "source_page": track.get("source_page") or "",
        "page_url": track.get("page_url") or "",
        "preview_url": track.get("preview_url") or "",
        "original_url": track.get("original_url") or "",
        "usage_scope": "preview_only" if track.get("is_preview_only") else "catalog",
    }


def verify_selection(music: dict[str, Any]) -> dict[str, Any]:
    """Revalida pista, licencia y fragmento antes de guardar la seleccion.

    Falla en cerrado: sin confirmacion del proveedor, sin licencia apta o sin la
    linea de credito que la licencia exige, no se guarda musica.
    """
    track_id = str(music.get("track_id") or "").strip()[:64]
    if not track_id:
        raise SelectionError("musica_invalida", "La pista seleccionada no trae identificador.")

    which = provider()
    if not which:
        raise SelectionError(
            "musica_no_configurada",
            "La biblioteca musical no esta configurada en este despliegue.",
        )

    try:
        if which == "uncommon_ear":
            found = normalise_uncommon(uncommon_ear.track(track_id))
        else:
            found = verify_track(track_id, title=str(music.get("title") or "").strip())
    except MusicNotFound:
        raise SelectionError(
            "musica_no_verificada", "La pista no aparece en el catalogo del proveedor."
        ) from None
    except MusicNotConfigured:
        raise SelectionError(
            "musica_no_configurada",
            "La biblioteca musical no esta configurada en este despliegue.",
        ) from None
    except MusicError:
        raise SelectionError(
            "musica_no_disponible",
            "No se pudo verificar la pista con el proveedor. Intenta de nuevo.",
        ) from None

    if found is None:
        raise SelectionError(
            "musica_no_verificada", "La pista no aparece en el catalogo del proveedor."
        )
    if not found.get("allowed", True):
        raise SelectionError(
            "licencia_no_permitida",
            "Esa pista no permite uso comercial dentro de GRIID.",
        )

    duration = int(found.get("duration_seconds") or 0)
    start, end = _fragment(music, duration)
    return _legal_payload(found, start, end)


def verify_track(track_id: str, *, title: str = "") -> dict[str, Any] | None:
    """Confirma que la pista existe en el catalogo de Epidemic Sound."""
    wanted = (track_id or "").strip()
    term = (title or "").strip()
    if not wanted or not term:
        return None
    payload = epidemic.get("/v0/tracks/search", {"term": term[:80], "limit": MAX_LIMIT})
    for item in payload.get("tracks") or []:
        if isinstance(item, dict) and str(item.get("id") or "").strip() == wanted:
            return normalise_track(item)
    return None


def status() -> dict[str, Any]:
    which = provider()
    key_present = uncommon_ear.configured()
    return {
        "configured": bool(which),
        "provider": which or "none",
        # Diagnostico de despliegue sin revelar la credencial: solo presencia,
        # nombre de la variable y base efectiva (nunca el valor).
        "auth": {
            "key_present": key_present,
            "env_var": "UNCOMMON_EAR_API_KEY",
            "base_url": uncommon_ear.base_url() if key_present else "",
            "missing_reason": "" if key_present else "uncommon_ear_api_key_ausente",
        },
        "preview_playback": "provider_dependent",
        "genres_hint": list(GENRE_HINTS),
        "moods_hint": list(MOOD_HINTS),
        "uses_hint": list(USE_HINTS),
        "license_policy": {
            "commercial_only": True,
            "allow_share_alike": False,
            "verified_only": True,
            "allowed_licenses": sorted(licenses.ALLOWED_LICENSE_IDS),
            "credit_required": sorted(licenses.CREDIT_REQUIRED_IDS),
        },
        "rate_limit": {"per_minute": 20, "per_day": 300} if which == "uncommon_ear" else None,
    }
