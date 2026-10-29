"""API versioning: canonical ``/api/v1`` prefix with a deprecated legacy alias.

Every endpoint this application exposes today lives under ``/api/...``. M67 makes
``/api/v1/...`` the canonical prefix **without** rewriting sixty route decorators
and **without** breaking the callers that still use the old paths:

* ``/api/v1/<rest>`` is routed to the existing ``/api/<rest>`` handler. That is
  the canonical form and gets no warning.
* ``/api/<rest>`` keeps working, but the response carries
  ``Warning: 299 - "Endpoint legacy obsoleto, migre a /api/v1/"`` and the call is
  written to the log as an audit trace.

The rewrite happens once, at the ASGI layer, before routing. Non-API paths are
never touched: the public portal and the admin panel are HTML surfaces, not
versioned API.

Nothing here changes what any endpoint *does*: it only decides which URL reaches
it and what header and log line the caller gets back.
"""

from __future__ import annotations

import logging
from copy import deepcopy
from typing import Any

from starlette.datastructures import MutableHeaders

logger = logging.getLogger("likes999.api_versioning")

#: Canonical prefix. New clients must use this one.
CANONICAL_PREFIX = "/api/v1"

#: Legacy prefix, still served for backwards compatibility.
LEGACY_PREFIX = "/api"

#: ``Warning`` header value mandated for legacy calls. ``299`` is the RFC 7234
#: code for a persistent warning; ``-`` is the warn-agent pseudonym.
LEGACY_WARNING = '299 - "Endpoint legacy obsoleto, migre a /api/v1/"'

#: Appended to the OpenAPI description of every deprecated operation.
LEGACY_DEPRECATION_NOTE = (
    "Endpoint legacy. Use el prefijo canonico /api/v1/ en su lugar."
)

#: HTTP methods that carry an OpenAPI operation object.
_OPERATION_KEYS = frozenset(
    {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
)


def _is_under(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix + "/")


def canonical_target(path: str) -> str | None:
    """Return the underlying ``/api/...`` path for a ``/api/v1/...`` request.

    ``None`` when the path is not a canonical v1 path, so the caller can tell
    "already canonical" from "leave it alone".
    """
    if not _is_under(path, CANONICAL_PREFIX):
        return None
    return LEGACY_PREFIX + path[len(CANONICAL_PREFIX):]


def is_legacy_path(path: str) -> bool:
    """True for an old ``/api/...`` call that is not the canonical ``/api/v1/``."""
    return _is_under(path, LEGACY_PREFIX) and not _is_under(path, CANONICAL_PREFIX)


def replacement_path(path: str) -> str:
    """The canonical URL a legacy caller should migrate to."""
    return CANONICAL_PREFIX + path[len(LEGACY_PREFIX):]


class ApiV1AliasMiddleware:
    """Pure-ASGI middleware: canonical alias in, deprecation warning out.

    Pure ASGI (not ``BaseHTTPMiddleware``) on purpose: it must rewrite
    ``scope["path"]`` before routing and it must be cheap, since it runs on every
    request including the unauthenticated public portal.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        target = canonical_target(path)

        if target is not None:
            # Canonical call: rewrite and hand off. A fresh dict keeps the
            # original scope untouched for anything holding a reference.
            rewritten = dict(scope)
            rewritten["path"] = target
            raw_path = scope.get("raw_path")
            if raw_path:
                rewritten["raw_path"] = target.encode("utf-8")
            await self.app(rewritten, receive, send)
            return

        if not is_legacy_path(path):
            await self.app(scope, receive, send)
            return

        observed: dict[str, Any] = {"status": 0}

        async def send_with_warning(message) -> None:
            if message.get("type") == "http.response.start":
                observed["status"] = message.get("status", 0)
                # ``setdefault`` semantics: never clobber a Warning a handler
                # set on purpose.
                headers = MutableHeaders(scope=message)
                if "warning" not in headers:
                    headers["Warning"] = LEGACY_WARNING
            await send(message)

        await self.app(scope, receive, send_with_warning)

        client = scope.get("client") or ()
        # Audit trace. The raw socket peer is logged (never a client-supplied
        # ``X-Forwarded-For``, which can be spoofed), and no header or body is
        # recorded, so no credential can reach the log.
        logger.warning(
            "Uso de endpoint legacy: method=%s path=%s reemplazo=%s status=%s origen=%s",
            scope.get("method", ""),
            path,
            replacement_path(path),
            observed["status"],
            client[0] if client else "",
        )


def add_v1_paths(schema: dict) -> dict:
    """Mirror every legacy OpenAPI path under ``/api/v1`` and mark it deprecated.

    This makes the canonical prefix real in the generated documentation instead
    of a runtime-only alias. ``operationId`` is suffixed on the copy because
    OpenAPI requires it to be unique across the document.
    """
    paths = schema.get("paths")
    if not paths:
        return schema

    additions: dict[str, Any] = {}
    for path, item in paths.items():
        if not path.startswith(LEGACY_PREFIX + "/"):
            continue
        if _is_under(path, CANONICAL_PREFIX):
            continue
        v1_path = CANONICAL_PREFIX + path[len(LEGACY_PREFIX):]
        if v1_path in paths or v1_path in additions:
            continue

        copy = deepcopy(item)
        for method, operation in copy.items():
            if method.lower() not in _OPERATION_KEYS or not isinstance(operation, dict):
                continue
            operation.pop("deprecated", None)
            operation_id = operation.get("operationId")
            if operation_id:
                operation["operationId"] = f"{operation_id}_v1"
        additions[v1_path] = copy

        for method, operation in item.items():
            if method.lower() not in _OPERATION_KEYS or not isinstance(operation, dict):
                continue
            operation["deprecated"] = True
            description = operation.get("description") or ""
            if LEGACY_DEPRECATION_NOTE not in description:
                operation["description"] = (
                    f"{description}\n\n{LEGACY_DEPRECATION_NOTE}".strip()
                )

    if additions:
        paths.update(additions)
        schema["paths"] = dict(sorted(paths.items()))
    return schema


def install(app) -> None:
    """Wire the alias middleware and the OpenAPI mirror into ``app``.

    Idempotent on both halves. Double-wrapping the middleware would be a real
    bug, not just noise: the second instance would see the already-rewritten
    ``/api/...`` path and label a canonical call as legacy.
    """
    already_wrapped = any(
        middleware.cls is ApiV1AliasMiddleware for middleware in app.user_middleware
    )
    if not already_wrapped:
        app.add_middleware(ApiV1AliasMiddleware)

    if getattr(app, "_likes999_v1_openapi", False):
        return
    original_openapi = app.openapi

    def openapi_with_v1() -> dict:
        return add_v1_paths(original_openapi())

    app.openapi = openapi_with_v1
    app._likes999_v1_openapi = True
