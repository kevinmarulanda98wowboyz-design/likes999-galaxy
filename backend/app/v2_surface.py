"""Serve the GRIID 2.0 SPA at ``/v2`` without touching the legacy HTML app.

The React build lives in ``frontend/dist`` and is mounted at ``/v2/assets``.
Every other ``/v2/...`` path returns the SPA shell so React Router can resolve
the 17 screens. The legacy ``/`` routes are not registered here and remain
byte-for-byte under their original handlers.
"""

from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import adsense

_HERE = Path(__file__).resolve()
ROOT = _HERE.parents[1] if (_HERE.parents[1] / "frontend" / "dist").exists() else _HERE.parents[2]
DIST = ROOT / "frontend" / "dist"
ASSETS = DIST / "assets"

V2_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self'; "
    # El visor reproduce el preview de musica de Uncommon Ear. Se abre solo ese
    # host exacto; el audio no se descarga ni se mezcla en el servidor.
    "media-src 'self' https://media.uncommonear.com; "
    "connect-src 'self'; "
    "form-action 'self'; "
    "frame-src 'self'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'"
)

router = APIRouter()


def _v2_csp(nonce: str) -> str:
    """CSP for the React shell with the AdSense loader's exact hosts."""
    ad_hosts = " ".join(adsense.ADSENSE_CSP_SOURCES)
    nonce_part = f" 'nonce-{nonce}'" if nonce else ""
    return (
        V2_CSP.replace(
            "script-src 'self';",
            f"script-src 'self'{nonce_part} {ad_hosts};",
        )
        .replace(
            "img-src 'self' data: blob:;",
            f"img-src 'self' data: blob: {ad_hosts};",
        )
        .replace("connect-src 'self';", f"connect-src 'self' {ad_hosts};")
        .replace("frame-src 'self';", f"frame-src 'self' {ad_hosts};")
    )


def _shell() -> HTMLResponse:
    index = DIST / "index.html"
    if not index.exists():
        return HTMLResponse(
            "<h1>GRIID 2.0 aun no compilado</h1>"
            "<p>Ejecuta <code>npm install &amp;&amp; npm run build</code> en "
            "<code>frontend/</code>.</p>",
            status_code=503,
            headers={"Content-Security-Policy": _v2_csp(""), "Cache-Control": "no-store"},
        )
    nonce = secrets.token_urlsafe(16)
    body = index.read_text(encoding="utf-8").replace("__CSP_NONCE__", nonce)
    return HTMLResponse(
        body,
        headers={"Content-Security-Policy": _v2_csp(nonce), "Cache-Control": "no-store"},
    )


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
