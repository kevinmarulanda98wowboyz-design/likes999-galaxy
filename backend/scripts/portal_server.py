#!/usr/bin/env python3
"""Minimal, loopback-only HTTP runner for the public portal (Termux/Android).

Why this exists
---------------
The full application (``app.main``) needs FastAPI and pydantic. ``pydantic-core``
is a native extension and publishes only glibc (manylinux) and musl (musllinux)
wheels, so it cannot be installed from a wheel on Android, whose libc is Bionic.
That rules out the full stack on a phone without a heavy source build.

The *public portal*, however, does not touch FastAPI or pydantic at all: its
import closure is ``app.public_portal`` -> ``app.service`` -> ``app.db`` /
``app.privacy`` / ``app.providers`` / ``app.validation`` / ``app.views``, which
depend only on SQLAlchemy. SQLAlchemy ships a pure-Python wheel
(``py3-none-any``) and its C extensions are optional, so it installs and runs on
Android as-is.

This runner therefore provides the HTTP glue with the standard library
(``http.server``) and calls the *real* project modules for everything that
matters: validation, consent, token creation and hashing, lookup isolation,
withdrawal and erasure, provider honesty and the page templates. It re-implements
only the thin request/response wiring, and it exposes **only** the public routes.
The admin panel, the data API and the API docs are not merely blocked: they are
not registered, so they cannot be reached.

Security properties (enforced here, not by convention)
------------------------------------------------------
* Binds ``127.0.0.1`` only, with no opt-out: any other host is refused. The
  mobile test server must never expose a public interface.
* Forces ``LIKES999_DRY_RUN=true`` and the ``simulated`` provider. It overrides
  the environment rather than trusting it, so no shell setting can enable a real
  send.
* Uses a disposable SQLite file under a temporary directory.
* Applies the same public rate limits as the full app.
* Registers no admin, API or docs route.

Usage::

    python portal_server.py --port 8000
    python portal_server.py --port 8000 --db /tmp/likes999-termux.db
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import sys
import tempfile
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# --------------------------------------------------------------------------- #
# Environment must be fixed *before* app.config is imported: settings is built
# at import time.
# --------------------------------------------------------------------------- #
ALLOWED_REGIONS_DEFAULT = "BR,SAC,US,NA"


def _configure_environment(db_path: str) -> None:
    os.environ.setdefault("LIKES999_ENV", "dev")
    # Forced, not merely defaulted: whatever the caller's shell says, this
    # runner can never dispatch a real send nor select a real provider.
    os.environ["LIKES999_DRY_RUN"] = "true"
    os.environ["LIKES999_PROVIDER"] = "simulated"
    os.environ.setdefault("LIKES999_ALLOWED_REGIONS", ALLOWED_REGIONS_DEFAULT)
    os.environ.setdefault("LIKES999_ENABLE_API_DOCS", "false")
    os.environ.setdefault("LIKES999_TRUST_FORWARDED_FOR", "false")
    os.environ["LIKES999_DATABASE_URL"] = f"sqlite:///{db_path}"
    # No admin credentials are set on purpose: this runner has no admin surface.
    for var in ("LIKES999_ADMIN_USERNAME", "LIKES999_ADMIN_PASSWORD",
                "LIKES999_ADMIN_PASSWORD_HASH", "LIKES999_BOOTSTRAP_API_KEY"):
        os.environ.pop(var, None)


def _form_true(value: str | None) -> bool:
    """Interpret the consent checkbox exactly as the full app does.

    Only the literal ``"true"`` counts; ``"on"``/``"1"``/``"yes"`` do not, so a
    crafted post cannot turn absence of consent into consent.
    """
    return value == "true"


class PortalApp:
    """Thin HTTP-independent layer over the real portal modules."""

    def __init__(self) -> None:
        # Imported here so _configure_environment() has already run.
        from app import db as db_module
        from app import public_portal, ratelimit, views
        from app.config import settings
        from app.domain import PublicStatus

        self.db = db_module
        self.public_portal = public_portal
        self.ratelimit = ratelimit
        self.views = views
        self.settings = settings
        self.PublicStatus = PublicStatus

        if not settings.dry_run:
            raise SystemExit("Refusing to start: LIKES999_DRY_RUN must be true.")
        if settings.active_provider != "simulated":
            raise SystemExit(
                "Refusing to start: only the 'simulated' provider is allowed here."
            )

        db_module.reset_engine(settings.database_url)
        db_module.init_db()

    # -- helpers ---------------------------------------------------------- #

    def _limit(self, ip: str, *, write: bool):
        allowed, retry = (
            self.ratelimit.check_public_write(ip)
            if write
            else self.ratelimit.check_public_read(ip)
        )
        if allowed:
            return None
        return (
            429,
            self.views.error_page(
                title="Demasiadas solicitudes",
                message=f"Has superado el limite temporal. Reintenta en {retry} segundos.",
                status=429,
                show_admin_link=False,
                test_notice=True,
            ),
        )

    def _provider_available(self) -> bool:
        return self.public_portal.has_authorized_provider()

    # -- routes ----------------------------------------------------------- #

    def landing(self) -> tuple[int, str]:
        return 200, self.views.landing(
            provider_available=self._provider_available(),
            allowed_regions=list(self.settings.allowed_regions),
        )

    def privacy(self) -> tuple[int, str]:
        return 200, self.views.privacy_page(
            controller_name=self.settings.privacy_controller_name,
            controller_contact=self.settings.privacy_controller_contact,
            provider_available=self._provider_available(),
        )

    def portal_home(self) -> tuple[int, str]:
        return 200, self.views.portal_home(
            allowed_regions=list(self.settings.allowed_regions),
            provider_available=self._provider_available(),
        )

    def status_form(self, message: str = "", kind: str = "", code: int = 200):
        return code, self.views.portal_status_form(message=message, message_kind=kind)

    def submit(self, form: dict[str, str], ip: str):
        limited = self._limit(ip, write=True)
        if limited:
            return limited
        session = self.db.SessionLocal()
        try:
            row, token = self.public_portal.create_submission(
                session,
                uid=form.get("uid", ""),
                region=form.get("region", ""),
                consent=_form_true(form.get("consent")),
                client_ip=ip,
                idempotency_key=form.get("idempotency_key", ""),
            )
        except self.public_portal.PublicError as exc:
            if exc.status_code == 400:
                return exc.status_code, self.views.portal_home(
                    allowed_regions=list(self.settings.allowed_regions),
                    provider_available=self._provider_available(),
                    message=exc.message,
                    message_kind="bad",
                )
            return exc.status_code, self.views.portal_rejection(message=exc.message)
        finally:
            session.close()
        return 200, self._submission_page(row, token)

    def lookup(self, form: dict[str, str], ip: str):
        limited = self._limit(ip, write=False)
        if limited:
            return limited
        session = self.db.SessionLocal()
        try:
            row = self.public_portal.get_by_token(session, form.get("token", ""))
            if row is None:
                return 404, self.views.portal_status_form(
                    message="No se encontro ninguna solicitud con ese token.",
                    message_kind="bad",
                )
            return 200, self._submission_page(row, form.get("token", ""))
        finally:
            session.close()

    def withdraw(self, form: dict[str, str], ip: str):
        limited = self._limit(ip, write=True)
        if limited:
            return limited
        session = self.db.SessionLocal()
        try:
            row = self.public_portal.withdraw(session, form.get("token", ""))
            if row is None:
                return 404, self.views.portal_status_form(
                    message="No se encontro ninguna solicitud con ese token.",
                    message_kind="bad",
                )
            return 200, self.views.portal_status_form(
                message="Consentimiento retirado. Tus datos han sido borrados.",
                message_kind="ok",
            )
        finally:
            session.close()

    def _submission_page(self, row, token: str) -> str:
        return self.views.portal_submission(
            token=token,
            uid=row.uid,
            region=row.declared_region,
            status=row.status,
            likes_before=row.likes_before,
            likes_after=row.likes_after,
            likes_added=row.likes_added,
            created_at=(row.created_at.isoformat() if row.created_at else "")[:19],
            confirmed=row.status == self.PublicStatus.CONFIRMADA.value,
            provider=row.provider,
            rejection_reason=row.error_message,
        )

    def health(self) -> tuple[int, str]:
        payload = {
            "status": "ok",
            "app": "LIKES 999",
            "version": self.settings.version,
            "provider": self.settings.active_provider,
            "dry_run": self.settings.dry_run,
            "surface": "public-portal-only",
            "database": "<oculto>",
        }
        return 200, json.dumps(payload)


# --------------------------------------------------------------------------- #
# HTTP wiring
# --------------------------------------------------------------------------- #
GET_ROUTES = {
    "/": "landing",
    "/privacidad": "privacy",
    "/portal": "portal_home",
    "/portal/consulta": "status_form",
    "/health": "health",
}
POST_ROUTES = {
    "/portal/solicitud": "submit",
    "/portal/consulta": "lookup",
    "/portal/retirar": "withdraw",
}


def _make_handler(app: PortalApp):
    class Handler(BaseHTTPRequestHandler):
        server_version = "LIKES999Portal/0.1"
        sys_version = ""

        def _ip(self) -> str:
            return self.client_address[0] if self.client_address else ""

        def _send(self, code: int, body: str, ctype: str = "text/html; charset=utf-8"):
            raw = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            # The portal has no scripts and loads nothing external: every page is
            # self-contained (inline <style>, no <script>, no <img>). A deny-all
            # CSP is therefore free to apply and blocks clickjacking and any
            # injected markup from fetching or executing anything.
            self.send_header("X-Frame-Options", "DENY")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; "
                "img-src 'self' data:; form-action 'self'; "
                "base-uri 'none'; frame-ancestors 'none'",
            )
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(raw)

        def _not_found(self):
            # No route table entry: includes /admin, /api, /docs, /redoc,
            # /openapi.json. They are not registered here at all.
            self._send(
                404,
                app.views.error_page(
                    title="No encontrado",
                    message="Esta ruta no existe en el servidor de prueba publico.",
                    status=404,
                    show_admin_link=False,
                    test_notice=True,
                ),
            )

        def do_GET(self):  # noqa: N802 - stdlib naming
            path = urllib.parse.urlparse(self.path).path
            name = GET_ROUTES.get(path)
            if name is None:
                return self._not_found()
            code, body = getattr(app, name)()
            self._send(code, body)

        def do_HEAD(self):  # noqa: N802
            self.do_GET()

        def do_POST(self):  # noqa: N802
            path = urllib.parse.urlparse(self.path).path
            name = POST_ROUTES.get(path)
            if name is None:
                return self._not_found()
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length > 64 * 1024:
                return self._send(413, "Solicitud demasiado grande.")
            raw = self.rfile.read(length) if length else b""
            parsed = urllib.parse.parse_qs(raw.decode("utf-8", "replace"))
            form = {k: v[0] for k, v in parsed.items() if v}
            code, body = getattr(app, name)(form, self._ip())
            self._send(code, body)

        def log_message(self, fmt, *args):  # quieter, no PII
            # Log the path only, never the query string: a tracking token can
            # arrive as ``?token=...`` on a mistyped or prefilled URL, and writing
            # it to the log file would persist a credential in plaintext. The
            # route and method are enough to diagnose a problem.
            path = urllib.parse.urlparse(self.path).path
            sys.stderr.write(f"[portal] {self._ip()} {self.command} {path}\n")

    return Handler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LIKES 999 public portal (test).")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--db", default="")
    args = parser.parse_args(argv)

    # The backend package lives one level up from scripts/. Running this file
    # from any directory must still find `app`.
    backend_root = Path(__file__).resolve().parent.parent
    if str(backend_root) not in sys.path:
        sys.path.insert(0, str(backend_root))

    # Loopback only, with no opt-out. The mobile test server must never bind a
    # public interface: exposing it would contradict the whole point of running
    # the test locally on the phone.
    host = args.host
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise SystemExit(
            "Refusing non-loopback host. This test server listens on 127.0.0.1 "
            "only; there is no option to expose it."
        )

    db_path = args.db or str(Path(tempfile.gettempdir()) / "likes999-termux.db")
    _configure_environment(db_path)

    app = PortalApp()
    handler = _make_handler(app)

    sep = "=" * 62
    # Note: build with explicit `+` between the sep lines. Relying on implicit
    # literal concatenation next to `sep` would re-bind the `*` and repeat the
    # whole title block instead of the separator.
    banner = (
        "\n" + sep + "\n"
        + " LIKES 999 - PORTAL PUBLICO (prueba, solo lectura/registro)\n"
        + sep + "\n"
        + f" Escucha en:     {host}:{args.port}\n"
        + f" Base de datos:  {db_path} (desechable)\n"
        + " Envio real:     DESACTIVADO (dry-run, proveedor simulado)\n"
        + " Superficie:     SOLO portal publico (sin /admin, /api ni /docs)\n"
        + "-" * 62 + "\n"
        + f" Abre:           http://127.0.0.1:{args.port}/\n"
        + " Deten:          Ctrl+C\n"
        + sep + "\n"
    )
    sys.stderr.write(banner)

    httpd = ThreadingHTTPServer((host, args.port), handler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        sys.stderr.write("\nDetenido.\n")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
