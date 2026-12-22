"""Serve the GRIID 2.0 SPA at ``/v2`` without touching the legacy HTML app.

The React build lives in ``frontend/dist`` and is mounted at ``/v2/assets``.
Every other ``/v2/...`` path returns the SPA shell so React Router can resolve
the 17 screens. The legacy ``/`` routes are not registered here and remain
byte-for-byte under their original handlers.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from . import adsense

_HERE = Path(__file__).resolve()
ROOT = _HERE.parents[1] if (_HERE.parents[1] / "frontend" / "dist").exists() else _HERE.parents[2]
DIST = ROOT / "frontend" / "dist"
ASSETS = DIST / "assets"
#: APK y manifiesto de actualización. En produccion el volumen /data es
#: persistente; en desarrollo se acepta ``frontend/releases``.
DOWNLOADS = Path(os.environ.get("LIKES999_APP_DOWNLOADS_DIR", "/data/downloads"))
DEV_RELEASES = ROOT / "frontend" / "releases"

#: Hash del script inline de `frontend/index.html` que fija el tema antes de
#: hidratar. Sin el hash, `script-src 'self'` bloquea el arranque del tema.
_THEME_BOOT_HASH = "sha256-LA45tvckG99FVktsMi71sEs554VcgsxIUfLn9P8WGH0="

_ADSENSE_SOURCES = " ".join(adsense.ADSENSE_CSP_SOURCES)

V2_CSP = (
    "default-src 'self'; "
    # La unica superficie del SPA que carga AdSense es el feed publico de
    # videos. La CSP debe permitir los hosts desde la respuesta inicial porque
    # la navegacion es cliente y no vuelve a pedir cabeceras.
    f"script-src 'self' '{_THEME_BOOT_HASH}' {_ADSENSE_SOURCES}; "
    "style-src 'self' 'unsafe-inline'; "
    f"img-src 'self' data: blob: {_ADSENSE_SOURCES}; "
    "font-src 'self'; "
    # El visor reproduce el preview de musica de Uncommon Ear. Se abre solo ese
    # host exacto; el audio no se descarga ni se mezcla en el servidor.
    "media-src 'self' https://media.uncommonear.com; "
    f"connect-src 'self' {_ADSENSE_SOURCES}; "
    "form-action 'self'; "
    f"frame-src 'self' {_ADSENSE_SOURCES}; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)

router = APIRouter()


class _ImmutableAssets(StaticFiles):
    """Los assets de Vite llevan hash en el nombre: pueden cachearse para siempre."""

    async def get_response(self, path: str, scope):  # type: ignore[no-untyped-def]
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def _shell() -> Response:
    index = DIST / "index.html"
    if not index.exists():
        return HTMLResponse(
            "<h1>GRIID 2.0 aun no compilado</h1>"
            "<p>Ejecuta <code>npm install &amp;&amp; npm run build</code> en "
            "<code>frontend/</code>.</p>",
            status_code=503,
            headers={"Content-Security-Policy": V2_CSP, "Cache-Control": "no-store"},
        )
    response = FileResponse(index, media_type="text/html")
    response.headers["Content-Security-Policy"] = V2_CSP
    response.headers["Cache-Control"] = "no-store"
    return response


def _root_file(name: str, media_type: str) -> Response:
    path = DIST / name
    if not path.exists():
        return Response(status_code=404)
    response = FileResponse(path, media_type=media_type)
    response.headers["Cache-Control"] = "no-cache"
    return response


@router.api_route("/v2", methods=["GET", "HEAD"], include_in_schema=False)
def v2_root() -> Response:
    return _shell()


@router.api_route("/v2/sw.js", methods=["GET", "HEAD"], include_in_schema=False)
def v2_service_worker() -> Response:
    response = _root_file("sw.js", "text/javascript")
    if response.status_code == 200:
        response.headers["Service-Worker-Allowed"] = "/v2/"
    return response


@router.api_route(
    "/v2/manifest.webmanifest", methods=["GET", "HEAD"], include_in_schema=False
)
def v2_manifest() -> Response:
    return _root_file("manifest.webmanifest", "application/manifest+json")


@router.api_route("/v2/polyfills.js", methods=["GET", "HEAD"], include_in_schema=False)
def v2_polyfills() -> Response:
    return _root_file("polyfills.js", "text/javascript")


@router.api_route("/v2/offline.html", methods=["GET", "HEAD"], include_in_schema=False)
def v2_offline() -> Response:
    return _root_file("offline.html", "text/html")


@router.api_route("/v2/boot.js", methods=["GET", "HEAD"], include_in_schema=False)
def v2_boot() -> Response:
    return _root_file("boot.js", "text/javascript")


def _release_file(name: str) -> Path | None:
    for directory in (DOWNLOADS, DEV_RELEASES):
        path = directory / name
        if path.is_file():
            return path
    return None


@router.api_route("/v2/app-update.json", methods=["GET", "HEAD"], include_in_schema=False)
def v2_app_update() -> Response:
    path = _release_file("app-update.json")
    if path is None:
        return Response(status_code=404)
    response = FileResponse(path, media_type="application/json")
    response.headers["Cache-Control"] = "no-store"
    return response


APK_FILES = frozenset({"griid.apk", "griid-galaxy.apk"})


@router.api_route("/v2/downloads/{name}", methods=["GET", "HEAD"], include_in_schema=False)
def v2_apk(name: str) -> Response:
    if name not in APK_FILES:
        return Response(status_code=404)
    path = _release_file(name)
    if path is None:
        return Response(status_code=404)
    response = FileResponse(
        path,
        media_type="application/vnd.android.package-archive",
        filename=name,
    )
    response.headers["Cache-Control"] = "no-cache"
    return response


@router.api_route("/v2/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
def v2_catch_all(path: str) -> Response:
    # ``assets`` is mounted before this route; anything else is a client route.
    return _shell()


def install(app: FastAPI) -> None:
    """Mount assets when the build exists and register the SPA fallback."""
    if ASSETS.exists():
        app.mount("/v2/assets", _ImmutableAssets(directory=ASSETS), name="griid2-assets")
    app.include_router(router)
