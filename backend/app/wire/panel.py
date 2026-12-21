"""Captura autenticada del backend de un panel (ADR-0011).

La credencial es del operador: una cookie de sesión de su propio panel o una
``api_key`` emitida para su cuenta. Nunca se imprime ni se escribe en claro.
Los ``GET`` de lectura no consumen cupo; un envío por prueba se controla con
``PanelCaptureSession.send`` y la ``Quota`` de la superficie.
"""

from __future__ import annotations

import hashlib
import http.cookiejar
import json
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote, urlencode, urlsplit

from .contracts import SurfaceContract
from .quota import Quota, quota_key

Transport = Callable[..., Any]

SENSITIVE_HEADERS = {
    "authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-auth-token",
    "x-session-token",
    "x-xsrf-token",
    "x-csrf-token",
    "apikey",
}
REDACTED = "<REDACTADO>"

_JSON_SECRET = re.compile(
    r'(?i)("(?:[^"]*(?:token|cookie|session|password|passwd|secret|csrf|'
    r'api[_-]?key|authorization)[^"]*)"\s*:\s*")([^"]*)(")'
)
_PAIR_SECRET = re.compile(
    r"(?i)((?:token|cookie|session|password|passwd|secret|csrf|api[_-]?key|"
    r"authorization)=)([^&;\s\"']+)"
)
_INPUT_TAG = re.compile(r"<input\b[^>]*>", re.IGNORECASE)
_META_TAG = re.compile(r"<meta\b[^>]*>", re.IGNORECASE)
_ATTR = re.compile(
    r"""([a-zA-Z_:][-a-zA-Z0-9_:.]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))"""
)
_CSRF_FIELDS = {"_csrf", "_token", "csrf_token", "csrf"}
_HEADER_SECRET = re.compile(
    r"(?i)((?:Cookie|Authorization|X-Api-Key|X-XSRF-Token|X-CSRF-Token|apikey)"
    r"\s*:\s*)([^\r\n\"']+)"
)
_CSRF_COOKIE = re.compile(r"(?:^|;\s*)XSRF-TOKEN=([^;]+)", re.IGNORECASE)
_HTML_CSRF_INPUT = re.compile(
    r"(?is)(<input\b[^>]*\bname\s*=\s*[\"']?(?:_csrf|_token|csrf_token|csrf)"
    r"[\"']?[^>]*\bvalue\s*=\s*[\"'])([^\"']+)([\"'])"
)
_HTML_CSRF_VALUE_FIRST = re.compile(
    r"(?is)(<input\b[^>]*\bvalue\s*=\s*[\"'])([^\"']+)"
    r"([\"'][^>]*\bname\s*=\s*[\"']?(?:_csrf|_token|csrf_token|csrf)[\"']?)"
)
_HTML_CSRF_META = re.compile(
    r"(?is)(<meta\b[^>]*\bname\s*=\s*[\"']csrf-token[\"'][^>]*"
    r"\bcontent\s*=\s*[\"'])([^\"']+)([\"'])"
)


class PanelAuthError(RuntimeError):
    """Falta la credencial o la sesión pide re-vincular."""

    def __init__(self, code: str, detail: str = "") -> None:
        self.code = code
        self.detail = detail
        super().__init__(code)


@dataclass(frozen=True)
class PanelAuth:
    kind: str
    value: str = ""
    source: str = ""

    def header_name(self) -> str:
        return "Cookie" if self.kind == "session_cookie" else "X-Api-Key"

    def headers(self) -> dict[str, str]:
        if not self.value or self.kind == "none":
            return {}
        return {self.header_name(): self.value}


@dataclass
class PanelCapture:
    surface: str
    method: str
    url: str
    status: int = 0
    error: str = ""
    body: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    auth_kind: str = "none"
    auth_source: str = ""
    request_curl: str = ""
    evidence_dir: str = ""

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300 and not self.error

    @property
    def needs_relink(self) -> bool:
        return self.error == "needs_relink"

    @property
    def cooldown(self) -> bool:
        return self.error == "cooldown_24h"

    @property
    def csrf_error(self) -> bool:
        return self.error == "csrf_419"

    def to_dict(self) -> dict[str, Any]:
        return {
            "surface": self.surface,
            "method": self.method,
            "url": self.url,
            "status": self.status,
            "ok": self.ok,
            "error": self.error,
            "needs_relink": self.needs_relink,
            "cooldown": self.cooldown,
            "csrf": self.csrf_error,
            "body": self.body,
            "body_sha256": hashlib.sha256(self.body.encode("utf-8")).hexdigest()
            if self.body
            else "",
            "headers": dict(self.headers),
            "auth": {"kind": self.auth_kind, "source": self.auth_source},
            "request_curl": self.request_curl,
            "evidence_dir": self.evidence_dir,
        }


def redact_headers(headers: dict[str, str]) -> dict[str, str]:
    return {
        str(name): (REDACTED if str(name).lower() in SENSITIVE_HEADERS else str(value))
        for name, value in (headers or {}).items()
    }


def redact_text(text: str) -> str:
    """Quita tokens, cookies y claves de una respuesta antes de guardarla."""
    value = str(text or "")
    value = _JSON_SECRET.sub(r"\1" + REDACTED + r"\3", value)
    value = _PAIR_SECRET.sub(r"\1" + REDACTED, value)
    value = _HEADER_SECRET.sub(r"\1" + REDACTED, value)
    value = _HTML_CSRF_INPUT.sub(r"\1" + REDACTED + r"\3", value)
    value = _HTML_CSRF_VALUE_FIRST.sub(r"\1" + REDACTED + r"\3", value)
    value = _HTML_CSRF_META.sub(r"\1" + REDACTED + r"\3", value)
    return value


def _tag_attrs(tag: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for match in _ATTR.finditer(tag):
        value = match.group(2)
        if value is None:
            value = match.group(3)
        if value is None:
            value = match.group(4) or ""
        attrs[match.group(1).lower()] = value
    return attrs


def extract_csrf_token(html: str) -> tuple[str, str]:
    """Devuelve ``(token, nombre_del_campo)`` de un formulario o meta."""
    text = str(html or "")
    for tag in _INPUT_TAG.findall(text):
        attrs = _tag_attrs(tag)
        name = str(attrs.get("name") or "").strip()
        value = str(attrs.get("value") or "").strip()
        if name in _CSRF_FIELDS and value:
            return value, name
    for tag in _META_TAG.findall(text):
        attrs = _tag_attrs(tag)
        if str(attrs.get("name") or "").lower() in ("csrf-token", "csrf_token"):
            value = str(attrs.get("content") or "").strip()
            if value:
                return value, "csrf-token"
    return "", ""


def fetch_csrf_token(
    surface: SurfaceContract,
    auth: PanelAuth,
    *,
    url: str = "",
    transport: Transport | None = None,
    timeout: float = 45.0,
) -> tuple[str, str]:
    """Hace un GET libre para leer el token CSRF del panel."""
    target = _base_url(surface, url)
    if target.startswith("/"):
        target = join_url(_base_url(surface), target)
    headers = {"Accept": "text/html,application/xhtml+xml"}
    headers.update(auth.headers())
    try:
        response = (transport or _default_transport)(
            "GET", target, headers=headers, params={}, timeout=timeout
        )
    except Exception as exc:
        raise PanelAuthError(f"red:{type(exc).__name__}") from exc
    status = int(getattr(response, "status_code", 0) or 0)
    if status == 401 and auth.kind == "session_cookie":
        raise PanelAuthError("needs_relink")
    if status != 200:
        raise PanelAuthError(f"http_{status}")
    token, field_name = extract_csrf_token(str(getattr(response, "text", "") or ""))
    if not token:
        raise PanelAuthError("sin_csrf")
    return token, field_name


def _default_transport(method: str, url: str, **kwargs: Any) -> Any:
    import httpx

    return httpx.request(method, url, **kwargs)


def _base_url(surface: SurfaceContract, url: str = "") -> str:
    target = str(url or surface.url or "").strip()
    if not target:
        raise PanelAuthError("sin_host_url")
    return target


def join_url(base: str, path: str) -> str:
    """Une la base del panel con una ruta, sin arrastrar su path."""
    path = str(path or "").strip()
    if path.startswith(("http://", "https://")):
        return path
    if not path:
        return base
    if not path.startswith("/"):
        path = "/" + path
    parts = urlsplit(base)
    return f"{parts.scheme}://{parts.netloc}{path}"


def cookie_header_from_file(path: str) -> str:
    """Lee un ``cookies.txt`` Netscape o un header ``Cookie:`` en crudo."""
    file = Path(path).expanduser()
    text = file.read_text(encoding="utf-8")
    if "Netscape HTTP Cookie File" in text or "\t" in text:
        jar = http.cookiejar.MozillaCookieJar(str(file))
        jar.load(ignore_discard=True, ignore_expires=True)
        return "; ".join(f"{cookie.name}={cookie.value}" for cookie in jar)
    return text.strip()


def csrf_from_cookie(cookie: str) -> str:
    """Extrae ``XSRF-TOKEN`` del header Cookie; Laravel lo URL-encodea."""
    match = _CSRF_COOKIE.search(str(cookie or ""))
    return unquote(match.group(1)) if match else ""


def auth_for_surface(
    surface: SurfaceContract,
    *,
    vault: Any | None = None,
    cookie: str = "",
    api_key: str = "",
) -> PanelAuth:
    """Resuelve la credencial del operador sin exponerla en el error."""
    explicit_cookie = str(cookie or "").strip()
    explicit_key = str(api_key or "").strip()
    kind = str(surface.auth or "none").strip().lower()
    if explicit_cookie:
        return PanelAuth("session_cookie", explicit_cookie, "explicita")
    if explicit_key:
        return PanelAuth("api_key", explicit_key, "explicita")
    if kind == "none":
        return PanelAuth("none")
    if vault is None:
        raise PanelAuthError("sin_auth", "falta vault")
    if kind == "session_cookie":
        status = vault.session_cookie_status(surface.name)
        if status == "needs_relink":
            raise PanelAuthError("needs_relink", "cookie caducada")
        if status != "activo":
            raise PanelAuthError("sin_auth", "sin cookie")
        value = vault.get_session_cookie(surface.name)
        if not value:
            raise PanelAuthError("sin_auth", "sin cookie")
        return PanelAuth("session_cookie", value, "vault")
    if kind == "api_key":
        value = vault.get_api_key(surface.name)
        if not value:
            raise PanelAuthError("sin_auth", "sin api_key")
        return PanelAuth("api_key", value, "vault")
    value = vault.get_auth_secret(kind, surface.name) or vault.get_refresh_token(
        surface.name
    )
    if not value:
        raise PanelAuthError("sin_auth", kind)
    return PanelAuth(kind, value, "vault")


def _request_curl(
    method: str,
    url: str,
    headers: dict[str, str],
    body: Any = None,
    *,
    form: bool = False,
) -> str:
    safe_headers = redact_headers(headers)
    lines = ["curl -sS -X " + method, "  " + shlex.quote(url)]
    for name, value in safe_headers.items():
        lines.append("  -H " + shlex.quote(f"{name}: {value}"))
    if body is not None:
        raw = urlencode(body) if form else json.dumps(body, ensure_ascii=False)
        lines.append("  --data-raw " + shlex.quote(redact_text(raw)))
    return " \\\n".join(lines)


def _classify_capture(
    result: PanelCapture,
    surface: SurfaceContract,
    vault: Any | None,
) -> PanelCapture:
    """Traduce códigos del panel a estados accionables, sin reintentar."""
    if result.error:
        return result
    if 200 <= result.status < 300:
        return result
    if result.status == 401 and result.auth_kind == "session_cookie":
        # La sesión murió o se abrió en otro dispositivo: no se reintenta.
        result.error = "needs_relink"
        if vault is not None:
            try:
                vault.mark_session_cookie_relink(surface.name)
            except Exception:
                pass
    elif result.status == 401:
        result.error = "auth_invalida"
    elif result.status == 409:
        result.error = "cooldown_24h"
    elif result.status == 419:
        result.error = "csrf_419"
    else:
        result.error = f"http_{result.status}" if result.status else "red"
    return result


def capture(
    surface: SurfaceContract,
    auth: PanelAuth,
    *,
    url: str = "",
    method: str = "",
    params: dict[str, Any] | None = None,
    json_body: Any = None,
    form_body: dict[str, Any] | None = None,
    csrf: str = "",
    transport: Transport | None = None,
    timeout: float = 45.0,
    evidence_root: str = "",
    operador: str = "operador",
    region: str = "",
    write_evidence: bool = False,
    vault: Any | None = None,
) -> PanelCapture:
    """Hace una petición autenticada y devuelve el resultado redactado."""
    target = _base_url(surface, url)
    verb = str(method or surface.method or "GET").strip().upper() or "GET"
    headers = {"Accept": "application/json, text/html;q=0.9, */*;q=0.8"}
    headers.update(auth.headers())
    token = str(csrf or "").strip()
    if not token and auth.kind == "session_cookie":
        token = csrf_from_cookie(auth.value)
    if token and verb != "GET":
        # Laravel rechaza el POST con 419 si falta X-XSRF-TOKEN.
        headers["X-XSRF-TOKEN"] = token
    body = form_body if form_body is not None else json_body
    request_curl = _request_curl(
        verb, target, headers, body, form=form_body is not None
    )
    safe_headers = redact_headers(headers)
    try:
        response = (transport or _default_transport)(
            verb,
            target,
            headers=headers,
            params=params or {},
            json=json_body if form_body is None else None,
            data=form_body,
            timeout=timeout,
            follow_redirects=True,
        )
    except Exception as exc:  # un fallo de red no filtra la credencial
        return PanelCapture(
            surface=surface.name,
            method=verb,
            url=target,
            error=f"red:{type(exc).__name__}",
            headers=safe_headers,
            auth_kind=auth.kind,
            auth_source=auth.source,
            request_curl=request_curl,
        )
    status = int(getattr(response, "status_code", 0) or 0)
    body = str(getattr(response, "text", "") or "")
    evidence_dir = ""
    if write_evidence and status > 0 and evidence_root:
        from . import evidence

        try:
            folder = evidence.record(
                root=evidence_root,
                surface=surface.name,
                request=request_curl,
                response=redact_text(body),
                status=status,
                region=region
                or (surface.region_soportada[0] if surface.region_soportada else ""),
                operador=operador,
                require_delta=False,
            )
            evidence_dir = str(folder)
        except Exception:
            evidence_dir = ""
    return _classify_capture(
        PanelCapture(
            surface=surface.name,
            method=verb,
            url=target,
            status=status,
            body=redact_text(body),
            headers=safe_headers,
            auth_kind=auth.kind,
            auth_source=auth.source,
            request_curl=request_curl,
            evidence_dir=evidence_dir,
        ),
        surface,
        vault,
    )


class PanelCaptureSession:
    """Varias lecturas ``GET`` y **un solo** envío por instancia."""

    def __init__(
        self,
        surface: SurfaceContract,
        auth: PanelAuth,
        *,
        quota: Quota | None = None,
        account: str = "",
        transport: Transport | None = None,
        timeout: float = 45.0,
        evidence_root: str = "",
        write_evidence: bool = False,
        region: str = "",
        csrf: str = "",
        vault: Any | None = None,
        operador: str = "operador",
    ) -> None:
        self.surface = surface
        self.auth = auth
        self.quota = quota
        self.account = str(account or "").strip()
        self.transport = transport
        self.timeout = timeout
        self.evidence_root = evidence_root
        self.write_evidence = write_evidence
        self.region = region
        self.csrf = str(csrf or "").strip()
        self.vault = vault
        self.operador = str(operador or "operador")
        self._sent = False

    def get(
        self, path: str = "", *, params: dict[str, Any] | None = None
    ) -> PanelCapture:
        return capture(
            self.surface,
            self.auth,
            url=join_url(_base_url(self.surface), path),
            method="GET",
            params=params,
            transport=self.transport,
            timeout=self.timeout,
            evidence_root=self.evidence_root,
            region=self.region,
            write_evidence=self.write_evidence,
            vault=self.vault,
            operador=self.operador,
        )

    def send(
        self,
        path: str = "",
        *,
        method: str = "GET",
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        form_body: dict[str, Any] | None = None,
        csrf: str = "",
    ) -> PanelCapture:
        if self._sent:
            return PanelCapture(
                surface=self.surface.name,
                method=str(method or "GET").upper(),
                url=join_url(_base_url(self.surface), path),
                error="un_envio_por_prueba",
                auth_kind=self.auth.kind,
                auth_source=self.auth.source,
            )
        limit = int(self.surface.limite_dia or 0)
        if limit <= 0:
            return PanelCapture(
                surface=self.surface.name,
                method=str(method or "GET").upper(),
                url=join_url(_base_url(self.surface), path),
                error="sin_limite_declarado",
                auth_kind=self.auth.kind,
                auth_source=self.auth.source,
            )
        if self.quota is not None and self.quota.remaining(
            quota_key(self.surface.name, self.account), limit
        ) == 0:
            return PanelCapture(
                surface=self.surface.name,
                method=str(method or "GET").upper(),
                url=join_url(_base_url(self.surface), path),
                error="limite_dia_alcanzado",
                auth_kind=self.auth.kind,
                auth_source=self.auth.source,
            )
        self._sent = True
        result = capture(
            self.surface,
            self.auth,
            url=join_url(_base_url(self.surface), path),
            method=method,
            params=params,
            json_body=json_body,
            form_body=form_body,
            csrf=str(csrf or self.csrf).strip(),
            transport=self.transport,
            timeout=self.timeout,
            evidence_root=self.evidence_root,
            region=self.region,
            write_evidence=self.write_evidence,
            vault=self.vault,
            operador=self.operador,
        )
        if self.quota is not None:
            self.quota.consume(quota_key(self.surface.name, self.account))
        return result


__all__ = [
    "REDACTED",
    "PanelAuth",
    "PanelAuthError",
    "PanelCapture",
    "PanelCaptureSession",
    "auth_for_surface",
    "capture",
    "cookie_header_from_file",
    "csrf_from_cookie",
    "extract_csrf_token",
    "fetch_csrf_token",
    "join_url",
    "redact_headers",
    "redact_text",
]
