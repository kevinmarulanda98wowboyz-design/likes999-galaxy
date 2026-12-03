"""Serve the GRIID 2.0 SPA at ``/v2`` without touching the legacy HTML app.

The React build lives in ``frontend/dist`` and is mounted at ``/v2/assets``.
Every other ``/v2/...`` path returns the SPA shell so React Router can resolve
the 17 screens. The legacy ``/`` routes are not registered here and remain
byte-for-byte under their original handlers.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

_HERE = Path(__file__).resolve()
ROOT = _HERE.parents[1] if (_HERE.parents[1] / "frontend" / "dist").exists() else _HERE.parents[2]
DIST = ROOT / "frontend" / "dist"
ASSETS = DIST / "assets"

#: Loader oficial de AdSense: verifica la propiedad de ``griid.online``. No se
#: declara ninguna unidad ni auto-ads, asi que solo se abre el host del loader.
#: Los hosts de frames publicitarios siguen cerrados.
ADSENSE_SCRIPT_ORIGIN = "https://pagead2.googlesyndication.com"

V2_CSP = (
    "default-src 'self'; "
    f"script-src 'self' {ADSENSE_SCRIPT_ORIGIN}; "
    "style-src 'self' 'unsafe-inline'; "
    f"img-src 'self' data: blob: {ADSENSE_SCRIPT_ORIGIN}; "
    "font-src 'self'; "
    # El visor reproduce el preview de musica de Uncommon Ear. Se abre solo ese
    # host exacto; el audio no se descarga ni se mezcla en el servidor.
    "media-src 'self' https://media.uncommonear.com; "
    f"connect-src 'self' {ADSENSE_SCRIPT_ORIGIN}; "
    "form-action 'self'; "
    f"frame-src 'self' {ADSENSE_SCRIPT_ORIGIN}; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)

router = APIRouter()


def _shell() -> HTMLResponse:
    index = DIST / "index.html"
    if not index.exists():
        return HTMLResponse(
            "<h1>GRIID 2.0 aun no compilado</h1>"
            "<p>Ejecuta <code>npm install &amp;&amp; npm run build</code> en "
            "<code>frontend/</code>.</p>",
            status_code=503,
            headers={"Content-Security-Policy": V2_CSP, "Cache-Control": "no-store"},
        )
    response = FileResponse(index)
    response.headers["Content-Security-Policy"] = V2_CSP
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/v2", include_in_schema=False)
def v2_root() -> HTMLResponse:
    return _shell()


@router.get("/v2/{path:path}", include_in_schema=False)
def v2_catch_all(path: str) -> HTMLResponse:
    # ``assets`` is mounted before this route; anything else is a client route.
    return _shell()


def install(app: FastAPI) -> None:
    """Mount assets when the build exists and register the SPA fallback."""
    if ASSETS.exists():
        app.mount("/v2/assets", StaticFiles(directory=ASSETS), name="griid2-assets")
    app.include_router(router)
