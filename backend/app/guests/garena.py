"""Garena endpoint map + HTTP client (T-08 input).

The client never hardcodes a host, path or body: everything comes from
``config/garena.yaml`` (see ``docs/garena/CAPTURA.md``). An endpoint marked
``pendiente`` raises :class:`EndpointPending` *before* any socket is opened, so
the adapter fails closed instead of guessing a request.
"""

from __future__ import annotations

import os
import string
import time
from dataclasses import dataclass, field
from pathlib import Path

GARENA_ENDPOINTS = (
    "login",
    "refresh",
    "like",
    "profile",
    "register",
    "choose_region",
    "logindata",
    "update_profile",
)

#: Markers a template may use. Anything else is a typo and fails closed.
ALLOWED_MARKERS = frozenset(
    {
        "access_token",
        "refresh_token",
        "uid",
        "region",
        "target_uid",
        "password",
        "open_id",
        "open_id_type",
        "login_token",
        "orign_platform_type",
        "origin_platform_type",  # alias tolerado; el canónico es sin 'i'
        "timestamp",
    }
)

#: T-48: estrategias de refresco declaradas en el YAML.
REFRESH_MODOS = ("token", "credencial")

#: T-57: de donde salio la forma del endpoint. ``capturado`` = trafico propio
#: observado; ``repos`` = forma publica copiada de repos de referencia, sin
#: verificar. Un endpoint ``repos`` sirve para prueba, nunca para cobrar.
PROCEDENCIAS = ("capturado", "repos")

#: Endpoints cuya procedencia decide la puerta de cobro.
PAYMENT_ENDPOINTS = ("refresh", "like")


class EndpointPending(RuntimeError):
    """The endpoint has not been captured yet: nothing may be sent."""

    def __init__(self, endpoint: str, missing: list[str]):
        self.endpoint = endpoint
        self.missing = tuple(missing)
        super().__init__(
            f"endpoint '{endpoint}' PENDIENTE: falta {', '.join(missing)}"
        )


class EndpointTemplateError(ValueError):
    """A template used an unknown marker or an unfilled placeholder."""


class GarenaAuthError(RuntimeError):
    """4xx: credenciales invalidas (401/403) o rechazo de negocio (otro 4xx).

    ``status_code`` permite distinguir "cuenta quemada" de "limite del
    servicio" sin leer el texto del mensaje (T-33).
    """

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class GarenaRejectedError(RuntimeError):
    """4xx de negocio (no 401/403): el servicio rechaza la peticion.

    T-40: este rechazo **no** es una credencial invalida. Quemar al invitado
    por un 400 convertiria un error de formato en perdida de pool.
    """

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class GarenaTransportError(RuntimeError):
    """Timeout or network failure: the outcome is unknown."""


class GarenaServerError(RuntimeError):
    """5xx after the retries: the outcome is unknown."""


@dataclass(frozen=True)
class Endpoint:
    name: str
    estado: str
    host: str
    method: str
    path: str
    headers: dict = field(default_factory=dict)
    body: dict = field(default_factory=dict)
    response_fields: tuple[str, ...] = ()
    #: T-40: ``json`` (plantilla, por defecto) o ``cifrado`` (protobuf+AES).
    cuerpo: str = "json"
    #: T-48: ``token`` (refreshToken) o ``credencial`` (uid + password).
    modo: str = "token"
    #: T-57: ``capturado`` | ``repos`` | "" (sin declarar).
    procedencia: str = ""
    #: T-57: fecha ISO del primer 2xx real. Vacio = nunca verificado.
    verificado_en: str = ""

    @property
    def captured(self) -> bool:
        return not self.missing()

    @property
    def verified(self) -> bool:
        """Solo un endpoint verificado puede sostener un cobro (T-57).

        Se verifica con una llamada real: o hay ``verificado_en`` con el primer
        2xx, o se declara ``capturado`` (la forma salio de nuestro trafico).
        ``repos`` sin fecha **no** verifica.

        Compatibilidad: un YAML capturado antes de T-57 no declara
        ``procedencia`` y la unica forma de llenarlo entonces era capturar, asi
        que ``estado: capturado`` sin procedencia se hereda como capturado.
        Exigir la etiqueta nueva cerraria el cobro de un pool que ya funcionaba.
        """
        if str(self.verificado_en or "").strip():
            return True
        procedencia = str(self.procedencia or "").strip().lower()
        if procedencia == "capturado":
            return True
        return not procedencia and str(self.estado or "").strip().lower() == "capturado"

    def missing(self) -> list[str]:
        """Fields still pending. Empty means the endpoint can be called."""
        missing: list[str] = []
        if str(self.estado or "").strip().lower() != "capturado":
            missing.append("estado:capturado")
        if not _host_allowed(self.host):
            missing.append("host(https)")
        if not str(self.method or "").strip():
            missing.append("method")
        if not str(self.path or "").startswith("/"):
            missing.append("path")
        if not self.response_fields:
            missing.append("response_fields")
        return missing


#: Hosts de bucle local permitidos **solo** para el Garena falso de T-16.
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _host_allowed(host: str) -> bool:
    """https en cualquier host; http solo en loopback (laboratorio local)."""
    text = str(host or "").strip()
    if not text:
        return False
    if text.startswith("https://"):
        return True
    if not text.startswith("http://"):
        return False
    from urllib.parse import urlsplit

    try:
        parts = urlsplit(text)
        hostname = (parts.hostname or "").strip()
    except ValueError:
        return False
    return hostname in LOOPBACK_HOSTS


def default_path() -> Path:
    """Ruta del YAML activo (``LIKES999_GARENA_CONFIG`` o ``config/garena.yaml``)."""
    return _default_path()


def _default_path() -> Path:
    override = os.environ.get("LIKES999_GARENA_CONFIG", "").strip()
    if override:
        return Path(override)
    here = Path(__file__).resolve()
    # repo layout:  backend/app/guests/garena.py -> parents[3]/config
    # image layout: /app/app/guests/garena.py      -> parents[2]/config
    for base in (here.parents[3], here.parents[2]):
        candidate = base / "config" / "garena.yaml"
        if candidate.exists():
            return candidate
    return here.parents[3] / "config" / "garena.yaml"


def _load_yaml(path: Path) -> dict:
    try:
        import yaml  # provided by uvicorn[standard]; pinned in requirements.txt
    except ImportError as exc:  # pragma: no cover - environment guard
        raise RuntimeError(
            "PyYAML es necesario para leer config/garena.yaml"
        ) from exc
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError("config/garena.yaml debe ser un mapa")
    return data


def load_endpoints(path: str | Path | None = None) -> dict[str, Endpoint]:
    """Reads the endpoint map. A missing file means *every* endpoint pending."""
    target = Path(path) if path else _default_path()
    if not target.exists():
        return {
            name: Endpoint(name=name, estado="pendiente", host="", method="", path="")
            for name in GARENA_ENDPOINTS
        }
    raw = (_load_yaml(target).get("endpoints") or {})
    endpoints: dict[str, Endpoint] = {}
    for name in GARENA_ENDPOINTS:
        item = raw.get(name) or {}
        if not isinstance(item, dict):
            raise ValueError(f"endpoints.{name} debe ser un mapa")
        cuerpo = str(item.get("cuerpo", "json") or "json").strip().lower()
        if cuerpo not in ("json", "cifrado", "form"):
            raise ValueError(f"endpoints.{name}.cuerpo debe ser json, cifrado o form")
        modo = str(item.get("modo", "token") or "token").strip().lower()
        if modo not in REFRESH_MODOS:
            raise ValueError(f"endpoints.{name}.modo debe ser token o credencial")
        procedencia = str(item.get("procedencia", "") or "").strip().lower()
        if procedencia not in PROCEDENCIAS and procedencia:
            raise ValueError(
                f"endpoints.{name}.procedencia debe ser capturado, repos o vacio"
            )
        endpoints[name] = Endpoint(
            name=name,
            estado=str(item.get("estado", "pendiente")),
            host=str(item.get("host", "") or ""),
            method=str(item.get("method", "") or ""),
            path=str(item.get("path", "") or ""),
            headers=dict(item.get("headers") or {}),
            body=dict(item.get("body") or {}),
            response_fields=tuple(item.get("response_fields") or ()),
            cuerpo=cuerpo,
            modo=modo,
            procedencia=procedencia,
            verificado_en=str(item.get("verificado_en", "") or "").strip(),
        )
    return endpoints


def endpoint(name: str, *, path: str | Path | None = None) -> Endpoint:
    """Returns a captured endpoint or raises :class:`EndpointPending`."""
    endpoints = load_endpoints(path)
    item = endpoints.get(name)
    if item is None:
        raise EndpointPending(name, ["endpoint_desconocido"])
    missing = item.missing()
    if missing:
        raise EndpointPending(name, missing)
    if "@" in item.host.split("://", 1)[-1]:
        raise EndpointPending(name, ["host_sin_credenciales"])
    return item


class _Strict(dict):
    def __missing__(self, key):  # pragma: no cover - defensive
        raise EndpointTemplateError(f"marcador no permitido: {key}")


def render_template(
    value,
    values: dict[str, str],
    *,
    keep_unfilled: tuple[str, ...] = (),
):
    """Fills ``{marker}`` placeholders. Unknown or missing markers fail closed.

    ``keep_unfilled`` (T-29) deja el marcador **literal** cuando su valor está
    vacío, en vez de sustituirlo por la cadena vacía. Solo se usa para resolver
    la región de un invitado recién importado: el operador ve ``{region}`` en la
    petición en lugar de un parámetro vacío que el servidor rechazaría sin
    explicar por qué. Para cualquier otro endpoint la regla no cambia.
    """
    if isinstance(value, dict):
        return {k: render_template(v, values, keep_unfilled=keep_unfilled) for k, v in value.items()}
    if isinstance(value, list):
        return [render_template(v, values, keep_unfilled=keep_unfilled) for v in value]
    if not isinstance(value, str):
        return value
    for _, field_name, _, _ in string.Formatter().parse(value):
        if field_name is None:
            continue
        if field_name not in ALLOWED_MARKERS:
            raise EndpointTemplateError(f"marcador no permitido: {field_name}")
        if field_name in keep_unfilled and not str(values.get(field_name, "")).strip():
            continue
        if field_name not in values:
            raise EndpointTemplateError(f"marcador sin valor: {field_name}")
    mapping = dict(values)
    for name in keep_unfilled:
        if not str(mapping.get(name, "")).strip():
            # ``format_map`` convierte ``{{region}}`` en el texto ``{region}``.
            mapping[name] = "{{" + name + "}}"
    return value.format_map(_Strict(mapping))


@dataclass(frozen=True)
class GarenaResponse:
    status_code: int
    data: dict
    raw: bytes = b""

    def field(self, name: str, default=None):
        return self.data.get(name, default)


class GarenaClient:
    """Thin httpx client driven by the YAML map.

    Retries: **2** extra attempts, only on 5xx and transport errors. A 4xx is
    returned immediately (a 401 must burn the guest, not be retried).
    """

    def __init__(
        self,
        *,
        endpoints_path: str | Path | None = None,
        timeout: float = 15.0,
        retries: int = 2,
        transport=None,
        proxy: str | None = None,
    ) -> None:
        self._path = endpoints_path
        self._timeout = float(timeout)
        self._retries = max(0, int(retries))
        self._transport = transport
        self._proxy = str(proxy or "").strip() or None
        #: Ultimo endpoint usado (para leer su ``response_fields``).
        self.last_endpoint = None
        #: Host del ``server_url`` del login; si vacio, el del YAML.
        self.base_url = ""

    # -- plumbing ------------------------------------------------------ #
    def _client_kwargs(self) -> dict:
        kwargs = {"timeout": self._timeout, "transport": self._transport}
        if self._proxy:
            kwargs["proxy"] = self._proxy
        return kwargs

    def _call(
        self,
        name: str,
        values: dict[str, str],
        *,
        keep_unfilled: tuple[str, ...] = (),
        payload_builder=None,
    ) -> GarenaResponse:
        import httpx

        ep = endpoint(name, path=self._path)
        self.last_endpoint = ep
        host = (self.base_url or ep.host).rstrip("/")
        url = f"{host}{ep.path}"
        values = {**values, "timestamp": str(int(time.time()))}
        headers = render_template(ep.headers, values, keep_unfilled=keep_unfilled)
        body = render_template(ep.body, values, keep_unfilled=keep_unfilled)
        encrypted: bytes | None = None
        if ep.cuerpo == "cifrado":
            if payload_builder is None:
                raise EndpointTemplateError(
                    f"{name}: cuerpo cifrado sin constructor de payload"
                )
            encrypted = payload_builder(values)
            if not isinstance(encrypted, (bytes, bytearray)) or not encrypted:
                raise EndpointTemplateError(f"{name}: payload cifrado vacio")
            headers = dict(headers)
            headers.setdefault("Content-Type", "application/octet-stream")
        attempt = 0
        while True:
            try:
                with httpx.Client(**self._client_kwargs()) as client:
                    if ep.method.upper() == "GET":
                        response = client.get(url, headers=headers, params=body or None)
                    elif encrypted is not None:
                        response = client.request(
                            ep.method.upper(), url, headers=headers, content=encrypted
                        )
                    elif ep.cuerpo == "form":
                        from urllib.parse import urlencode

                        headers = dict(headers)
                        headers["Content-Type"] = "application/x-www-form-urlencoded"
                        response = client.request(
                            ep.method.upper(),
                            url,
                            headers=headers,
                            content=urlencode(body or {}).encode("utf-8"),
                        )
                    else:
                        response = client.request(
                            ep.method.upper(), url, headers=headers, json=body or None
                        )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt < self._retries:
                    attempt += 1
                    time.sleep(0.05 * attempt)
                    continue
                raise GarenaTransportError(
                    f"{name}: fallo de transporte tras {attempt + 1} intento(s)"
                ) from exc
            if response.status_code in (401, 403):
                raise GarenaAuthError(
                    f"{name}: HTTP {response.status_code}",
                    status_code=response.status_code,
                )
            if response.status_code >= 500:
                if attempt < self._retries:
                    attempt += 1
                    time.sleep(0.05 * attempt)
                    continue
                raise GarenaServerError(
                    f"{name}: HTTP {response.status_code} tras {attempt + 1} intento(s)"
                )
            if response.status_code >= 400:
                raise GarenaRejectedError(
                    f"{name}: HTTP {response.status_code}",
                    status_code=response.status_code,
                )
            try:
                data = response.json()
            except ValueError:
                data = {}
            return GarenaResponse(
                status_code=response.status_code,
                data=data if isinstance(data, dict) else {"value": data},
                raw=response.content,
            )

    # -- operations ---------------------------------------------------- #
    def refresh(self, refresh_token: str) -> GarenaResponse:
        return self._call("refresh", {"refresh_token": refresh_token})

    def refresh_with_password(self, uid: str, password: str) -> GarenaResponse:
        """T-48: refresco por credenciales (``refresh.modo: credencial``)."""
        import os

        secret = str(os.environ.get("GARENA_CLIENT_SECRET") or "").strip()
        if not secret:
            raise EndpointTemplateError("refresh: falta GARENA_CLIENT_SECRET")
        return self._call(
            "refresh",
            {"uid": uid, "password": password, "client_secret": secret},
        )

    def send_like(self, access_token: str, target_uid: str, region: str) -> GarenaResponse:
        from . import cipher

        return self._call(
            "like",
            {"access_token": access_token, "target_uid": target_uid, "region": region},
            payload_builder=lambda values: cipher.like_payload(
                values.get("target_uid", ""), values.get("region", "")
            ),
        )

    def probe_like(self, access_token: str, region: str) -> int:
        """Comprueba la ruta de like sin acreditar un like real.

        Primero prueba un GET libre. En 1.135.5 el GET devuelve 500 aunque el
        POST funcione, así que un 5xx cae a **un único** POST con un UID
        inexistente (``0``): el servidor responde 200 sin mover ningún
        contador. 4xx sigue siendo una ruta viva que rechaza la petición.
        """
        import httpx

        ep = endpoint("like", path=self._path)
        host = (self.base_url or ep.host).rstrip("/")
        url = f"{host}{ep.path}"
        values = {
            "access_token": access_token,
            "target_uid": "",
            "region": region,
            "timestamp": str(int(time.time())),
        }
        headers = render_template(ep.headers, values)

        def classify(status: int) -> int:
            if status in (401, 403):
                raise GarenaAuthError(
                    f"like: HTTP {status}", status_code=status
                )
            if status >= 500:
                raise GarenaServerError(f"like: HTTP {status} en la sonda")
            if status >= 400:
                raise GarenaRejectedError(
                    f"like: HTTP {status}", status_code=status
                )
            return status

        try:
            with httpx.Client(**self._client_kwargs()) as client:
                response = client.get(url, headers=headers)
                if response.status_code < 500:
                    return classify(response.status_code)
                # El GET no es una sonda fiable en 1.135.5: un solo POST a un
                # UID inexistente confirma que el cuerpo cifrado se acepta.
                from . import cipher

                body = cipher.like_payload("0", region)
                response = client.post(url, headers=headers, content=body)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise GarenaTransportError("like: sonda de transporte") from exc
        return classify(response.status_code)

    def read_profile(
        self, uid: str, region: str, *, access_token: str = "", keep_unfilled_region: bool = False
    ) -> GarenaResponse:
        """Lee el perfil. Sin región (T-29) el marcador se deja literal.

        ``keep_unfilled_region`` solo tiene efecto con ``region`` vacía: es el
        caso de una fila recién importada de un backup, donde el perfil es la
        única fuente de la región. Con región conocida se sustituye siempre.
        """
        from . import cipher, login

        return self._call(
            "profile",
            {"uid": uid, "region": region, "access_token": access_token},
            keep_unfilled=("region",) if keep_unfilled_region and not str(region).strip() else (),
            payload_builder=lambda values: cipher.profile_payload(
                values.get("uid", ""), key=login.LOGIN_KEY, iv=login.LOGIN_IV
            ),
        )

    def choose_region(self, access_token: str, region: str) -> GarenaResponse:
        from . import cipher, register

        body = register.encode_fields({1: [str(region).encode()]})
        return self._call(
            "choose_region",
            {"access_token": access_token, "region": region},
            payload_builder=lambda values: cipher.encrypt(body),
        )

    def logindata(self, access_token: str, region: str = "") -> GarenaResponse:
        from . import cipher, register

        body = register.encode_fields({1: [str(region).encode()]}) if region else b""
        return self._call(
            "logindata",
            {"access_token": access_token, "region": region},
            payload_builder=lambda values: cipher.encrypt(body),
        )

    def update_profile(self, access_token: str, nickname: str) -> GarenaResponse:
        from . import cipher, register

        body = register.encode_fields({1: [str(nickname).encode()]})
        return self._call(
            "update_profile",
            {"access_token": access_token, "nickname": nickname},
            payload_builder=lambda values: cipher.encrypt(body),
        )

    def register(self, access_token: str, uid: str, region: str) -> GarenaResponse:
        """Alta/verificacion de la cuenta en el servicio. **No** envia likes."""
        return self._call(
            "register",
            {"access_token": access_token, "uid": uid, "region": region},
        )

    def login_available(self) -> bool:
        """¿El endpoint ``login`` está capturado y es llamable?"""
        try:
            endpoint("login", path=self._path)
        except (EndpointPending, EndpointTemplateError, KeyError):
            return False
        return True

    def major_login(
        self,
        *,
        open_id: str,
        login_token: str,
        access_token: str = "",
        open_id_type: str | None = None,
        platform_type: str | None = None,
        ob56: bool = False,
        region: str = "US",
        ob56_sign: str | None = None,
        ob56_version: str | None = None,
        ob56_version_code: str | None = None,
        ob56_host: str | None = None,
        release_version: str | None = None,
        device_id: str = "",
        client_ip: str = "",
        classic_marker: bool = False,
        client_using: str | None = None,
    ) -> "login.LoginSession":
        """MajorLogin: cambia ``login_token`` por un JWT de sesión.

        La respuesta es protobuf (o ``SignError``), no JSON, así que no pasa por
        :meth:`_call`. 401/403 son credenciales; 408/425/429/5xx son
        transitorios (nunca queman la cuenta); ``SignError`` es de firma
        (host-wide). Un endpoint ``login`` pendiente es ``LoginConfigError``.

        ``open_id_type`` identifica el proveedor del ``open_id``; ``platform_type``
        es el campo de plataforma del cliente (77/99). En SSO suelen coincidir,
        pero no siempre: Facebook usa ``3`` en ambos.
        """
        from . import login

        type_value = str(open_id_type or login.PLATFORM_VALUE)
        platform_value = str(platform_type or type_value)
        full_body = b""
        if ob56:
            # GET libre: el contrato de ver.php alimenta los campos 106/107 y
            # X-GA-SV. Con transporte inyectado (tests) no se abre red.
            vercfg = None
            if self._transport is None:
                vercfg = login.fetch_vercfg(
                    region, ob56_version or login.OB56_VERSION
                )
            vercfg_raw = None
            if vercfg:
                vercfg_raw = login.build_vercfg_field(
                    vercfg["cdn_url"],
                    vercfg["abhotupdate_cdn_url"],
                    vercfg["gamevar"],
                )
                ob56_sign = vercfg["vercfg_sign"]
                ob56_version = vercfg["remote_version"] or ob56_version
                release_version = (
                    release_version
                    or vercfg["release_version"]
                    or login.OB56_RELEASE
                )
                ob56_host = ob56_host or vercfg["server_url"]
            full_body = login.build_login_request_ob56(
                open_id=open_id,
                login_token=login_token,
                open_id_type=type_value,
                platform_type=platform_value,
                region=region,
                client_ip=client_ip,
                device_id=device_id,
                sign=ob56_sign,
                vercfg_raw=vercfg_raw,
                vercfg_sign=vercfg["vercfg_sign"] if vercfg else None,
                client_version=ob56_version,
                client_version_code=ob56_version_code,
                client_using=client_using,
            )
            # El cliente oficial envía el LoginReq completo (1872 bytes en la
            # captura) y deja el token en el campo 29, no en Authorization.
            body = full_body
            host = (ob56_host or login.ob56_host(region)).rstrip("/")
            url = f"{host}/MajorLogin"
            method = "POST"
            headers = {
                "Host": host.split("://", 1)[-1],
                "Accept": "*/*",
                "Accept-Encoding": "gzip",
                "Content-Type": "application/x-www-form-urlencoded",
                "ReleaseVersion": release_version or login.OB56_RELEASE,
                "User-Agent": login.OB56_UA,
                "X-GA": "v1 1",
                # X-GA-SV es el timestamp Unix actual, no la firma.
                "X-GA-SV": str(int(time.time())),
                "Expect": "100-continue",
                "Keep-Alive": "timeout=5",
                "Connection": "keep-alive",
                "X-Unity-Version": login.OB56_UNITY,
                # El cliente oficial manda el esquema Bearer vacío; el token
                # viaja en el cuerpo.
                "Authorization": "Bearer",
            }
        else:
            try:
                ep = endpoint("login", path=self._path)
            except (EndpointPending, EndpointTemplateError, KeyError) as exc:
                raise login.LoginConfigError(
                    f"endpoint login no usable: {exc}"
                ) from exc
            body = login.build_login_request(
                open_id=open_id,
                login_token=login_token,
                open_id_type=type_value,
                platform_type=platform_value,
                include_platform_marker=classic_marker,
            )
            url = f"{ep.host.rstrip('/')}{ep.path}"
            method = ep.method.upper()
            headers = {
                "Host": ep.host.split("://", 1)[-1],
                "Accept": "*/*",
                "Accept-Encoding": "gzip",
                "Content-Type": "application/octet-stream",
                "ReleaseVersion": release_version or ob56_version or "OB55",
                "User-Agent": login.OB56_UA,
                "X-GA": "v1 1",
                "X-GA-SV": str(int(time.time())),
                "Expect": "100-continue",
                "Keep-Alive": "timeout=5",
                "Connection": "keep-alive",
                "X-Unity-Version": "2018.4.11f1",
            }
            if login_token:
                headers["Authorization"] = f"Bearer {login_token}"

        import httpx

        bodies = [body]
        if full_body and full_body != body:
            bodies.append(full_body)
        body_index = 0
        attempt = 0
        while True:
            current_body = bodies[body_index]
            try:
                with httpx.Client(**self._client_kwargs()) as client:
                    response = client.request(
                        method, url, headers=headers, content=current_body
                    )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt < self._retries:
                    attempt += 1
                    time.sleep(0.05 * attempt)
                    continue
                raise login.LoginTransientError(
                    f"MajorLogin transporte: {exc}"
                ) from exc

            status = response.status_code
            raw = response.content
            # El gate de firma/version llega como 400 con cuerpo ``SignErrorN``.
            # Es host-wide: se detecta antes del mapeo de estado.
            if raw[:9] == b"SignError":
                raise login.LoginSignError(raw.decode("ascii", "replace"))
            # El OAuth token del guest caducó/está revocado: es por cuenta,
            # no host-wide, así que el pool debe quemarla e iterar.
            auth_codes = (
                b"BR_GOP_TOKEN_AUTH_FAILED",
                b"BR_GOP_TOKEN_EXPIRED",
                b"BR_TOKEN_AUTH_FAILED",
            )
            if status in (401, 403) or any(c in raw for c in auth_codes):
                code = next(
                    (c.decode("ascii") for c in auth_codes if c in raw),
                    raw[:60].decode("ascii", "replace").strip(),
                )
                raise login.LoginAuthError(f"MajorLogin HTTP {status}: {code}")
            if status in (408, 425, 429) or status >= 500:
                if attempt < self._retries:
                    attempt += 1
                    time.sleep(0.05 * attempt)
                    continue
                if body_index == 0:
                    bodies.append(b"\x00" * 64 + body)
                    if len(raw) >= 64:
                        bodies.append(raw[:64] + body)
                if body_index + 1 < len(bodies):
                    body_index += 1
                    attempt = 0
                    continue
                detail = login.decrypt_error_body(raw)
                suffix = f": {detail}" if detail else ""
                error = login.LoginTransientError(
                    f"MajorLogin HTTP {status}{suffix}",
                    status=status,
                    body=raw,
                )
                error.frame = login.describe_error_frame(raw)
                raise error
            if status != 200:
                raise login.LoginTransientError(
                    f"MajorLogin HTTP {status}: {raw[:120]!r}",
                    status=status,
                    body=raw,
                )
            return login.parse_login_response(raw)

    def register_available(self) -> bool:
        """¿El endpoint ``register`` está capturado y es llamable?"""
        try:
            endpoint("register", path=self._path)
        except (EndpointPending, EndpointTemplateError, KeyError):
            return False
        return True

    def major_register(
        self,
        *,
        open_id: str,
        access_token: str,
        nickname: str,
        region: str,
        ip: str = "",
    ) -> None:
        """MajorRegister: crea la cuenta de juego del guest OAuth.

        Debe llamarse una vez por guest nuevo; después MajorLogin devuelve JWT.
        """
        from . import cipher, login, register

        try:
            ep = endpoint("register", path=self._path)
        except (EndpointPending, EndpointTemplateError, KeyError) as exc:
            raise login.LoginConfigError(f"endpoint register no usable: {exc}") from exc

        key, iv = cipher.main_key(), cipher.main_iv()
        if key is None or iv is None:
            raise login.LoginConfigError("faltan claves AES para MajorRegister")

        payload = register.build_register_payload(
            open_id=open_id,
            access_token=access_token,
            nickname=nickname,
            region=region,
            ip=ip,
        )
        body = cipher.encrypt_cbc(payload, key, iv)
        values = {
            "access_token": str(access_token),
            "open_id": str(open_id),
            "region": str(region),
            "timestamp": str(int(time.time())),
        }
        url = f"{ep.host.rstrip('/')}{ep.path}"
        headers = dict(render_template(ep.headers, values))

        import httpx

        attempt = 0
        while True:
            try:
                with httpx.Client(**self._client_kwargs()) as client:
                    response = client.request(
                        ep.method.upper(), url, headers=headers, content=body
                    )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt < self._retries:
                    attempt += 1
                    time.sleep(0.05 * attempt)
                    continue
                raise login.LoginTransientError(
                    f"MajorRegister transporte: {exc}"
                ) from exc

            status = response.status_code
            raw = response.content
            if status == 200:
                return
            if raw[:9] == b"SignError":
                raise login.LoginSignError(raw.decode("ascii", "replace"))
            if status in (401, 403):
                raise login.LoginAuthError(f"MajorRegister HTTP {status}")
            if status in (408, 425, 429) or status >= 500:
                if attempt < self._retries:
                    attempt += 1
                    time.sleep(0.05 * attempt)
                    continue
                raise login.LoginTransientError(f"MajorRegister HTTP {status}")
            raise login.LoginTransientError(
                f"MajorRegister HTTP {status}: {raw[:120]!r}"
            )


def endpoints_status(path: str | Path | None = None) -> dict[str, dict]:
    """Read-only summary for diagnostics (never includes tokens).

    ``estado`` dice si la forma esta completa (se puede llamar); ``procedencia``
    y ``verificado_en`` dicen si esa forma se ha comprobado con una llamada real
    (T-57). Un endpoint ``repos`` sin verificar es llamable pero no cobrable.
    """
    result: dict[str, dict] = {}
    for name, ep in load_endpoints(path).items():
        result[name] = {
            "estado": "capturado" if ep.captured else "pendiente",
            "missing": ep.missing(),
            "procedencia": ep.procedencia or "desconocida",
            "verificado_en": ep.verificado_en,
            "verificado": ep.verified,
        }
    return result


def unverified_endpoints(
    status: dict[str, dict], names: tuple[str, ...] = PAYMENT_ENDPOINTS
) -> list[str]:
    """Endpoints llamables cuya forma no se ha verificado (T-57).

    Un ``repos`` sin ``verificado_en`` aparece aqui: permite despacho de prueba,
    nunca un cobro.
    """
    return [
        name
        for name in names
        if name in status and not bool(status[name].get("verificado"))
    ]


__all__ = [
    "ALLOWED_MARKERS",
    "PAYMENT_ENDPOINTS",
    "PROCEDENCIAS",
    "REFRESH_MODOS",
    "Endpoint",
    "EndpointPending",
    "EndpointTemplateError",
    "GARENA_ENDPOINTS",
    "GarenaAuthError",
    "GarenaRejectedError",
    "GarenaClient",
    "GarenaResponse",
    "GarenaServerError",
    "GarenaTransportError",
    "endpoint",
    "endpoints_status",
    "LOOPBACK_HOSTS",
    "default_path",
    "load_endpoints",
    "render_template",
    "unverified_endpoints",
]
