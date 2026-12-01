#!/usr/bin/env python3
"""Prueba real de la biblioteca musical (Uncommon Ear) sin exponer la clave.

Uso (con el entorno del backend):

    docker exec likes999-backend python scripts/music_probe.py
    UNCOMMON_EAR_API_KEY=... python backend/scripts/music_probe.py "epic"

Comprueba presencia de la clave, ``/v1/meta``, una busqueda real, la politica
de licencias local y que la URL de preview responda (HEAD). Nunca imprime la
clave ni la incluye en errores.

Codigo de salida: 0 todo bien, 2 falta la clave, 3 error del proveedor,
4 ninguna pista publicable.
"""

from __future__ import annotations

import sys
import urllib.error
import urllib.request

from app.music import licenses, service, uncommon_ear


def _preview_status(url: str) -> str:
    if not url.lower().startswith("https://"):
        return "url_no_https"
    request = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # nosec B310
            return f"{response.status} {response.headers.get('Content-Type', '')}".strip()
    except urllib.error.HTTPError as exc:
        return f"http_{exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError):
        return "sin_respuesta"


def main() -> int:
    term = sys.argv[1] if len(sys.argv) > 1 else "epic"
    status = service.status()
    print(f"provider={status['provider']} key_present={status['auth']['key_present']}")
    if not status["auth"]["key_present"]:
        print("FALLO: falta UNCOMMON_EAR_API_KEY en el entorno del backend.")
        return 2
    try:
        meta = uncommon_ear.meta()
        music = (meta.get("facets") or {}).get("music") or {}
        print("meta_ok generos=", len(music.get("genre") or []), "estados=", len(music.get("mood") or []))
        page = service.search_page(term, limit=5)
    except service.MusicError as exc:
        print(f"FALLO proveedor: {type(exc).__name__}: {exc}")
        return 3
    print(f"busqueda='{term}' pistas={len(page['tracks'])} filtradas_por_licencia={page['filtered_out']}")
    for track in page["tracks"][:3]:
        verdict = licenses.evaluate(
            {
                "license": track["license"],
                "terms": track["terms"],
                "credit_line": track["credit_line"],
                "attribution": track["attribution"],
                "source_page": track["source_page"],
                "page_url": track["page_url"],
            }
        )
        preview = track.get("preview_url") or ""
        print(
            f"- {track['title']} | {', '.join(track['artists']) or 'artista no informado'} | "
            f"licencia={track['license']['id']} permitida={verdict['allowed']} "
            f"preview={'si' if preview else 'no'} head={_preview_status(preview) if preview else '-'}"
        )
    if not page["tracks"]:
        print("FALLO: ninguna pista paso la politica de licencias.")
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
