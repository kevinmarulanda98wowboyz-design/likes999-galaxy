#!/usr/bin/env python3
"""T-19 — de una captura del dueño a ``config/garena.yaml``.

El dueño captura tres peticiones desde su teléfono (refresh, like y profile) y
las guarda como HAR o como un archivo de comandos ``curl``. Este programa las
convierte en la configuración que lee el adaptador, **sin secretos**: los
valores reales de cabeceras y cuerpos se mueven a
``config/garena.secrets.yaml`` (ignorado por git) y el YAML versionado solo
lleva plantillas.

Etiquetas
---------
Cada petición se identifica con una línea ``# etiqueta: refresh|like|profile``.

* En modo ``--curl`` la etiqueta va encima de su comando, en el mismo archivo.
* En modo ``--har`` se usa un archivo aparte (``--labels``) con pares
  ``# etiqueta: <rol>`` + patrón ``MÉTODO URL``::

      # etiqueta: refresh
      POST https://host-a/refresh
      # etiqueta: like
      POST https://host-b/like
      # etiqueta: profile
      GET https://host-c/profile

Marcadores
----------
El adaptador (``app/guests/garena.py``) sustituye marcadores con **una** llave:
``{access_token}``, ``{refresh_token}``, ``{uid}``, ``{region}``,
``{target_uid}``. Por eso este programa escribe ``{access_token}`` y no
``{{access_token}}``: dos llaves serían un error de plantilla y el adaptador
fallaría cerrado. La lista de marcadores permitidos no se amplía aquí.

Reglas de salida
----------------
* Nunca se imprime un token: solo nombres de cabecera y conteos.
* ``like`` y ``profile`` deben diferir en host+ruta (la lectura del contador
  tiene que ser independiente del despacho).
* ``refresh`` necesita ``access_token`` en ``response_fields``, ``profile``
  necesita ``likes`` y ``like`` necesita ``transaction_id`` o un campo de
  aceptación. Si falta algo se escribe igual el YAML y se sale con **1**.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "config" / "garena.yaml"
DEFAULT_SECRETS = ROOT / "config" / "garena.secrets.yaml"

ROLES = ("refresh", "like", "profile")
ACCEPTANCE_FIELDS = ("transaction_id", "tx_id", "order_id", "code", "status", "success", "ok", "result")

#: Marcadores que el cliente acepta (no se amplía sin tocar ``garena.py``).
MARKER_BY_HEADER = {"authorization": "{access_token}", "cookie": "{access_token}"}
SECRET_NAME = re.compile(r"(?i)(token|password|passwd|secret|session|cookie|signature|sign)")
SECRET_HEADER = re.compile(r"(?i)^(authorization|cookie|x-[a-z0-9-]+)$")
IDENT_FIELD = re.compile(r"(?i)^(uid|player_id|playerid|account_id|accountid|target_uid|target)$")
TOKENISH = re.compile(r"^[A-Za-z0-9._\-+/=:~]{20,}$")


@dataclass
class Captured:
    role: str
    method: str
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    body: object = None
    response: dict = field(default_factory=dict)


@dataclass
class Report:
    written: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    templated: dict[str, list[str]] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.problems


# --------------------------------------------------------------------------- #
# Etiquetas
# --------------------------------------------------------------------------- #
def parse_labels(text: str) -> list[tuple[str, str]]:
    """``[("# etiqueta: like", "POST https://...")]`` en orden de aparición."""
    labels: list[tuple[str, str]] = []
    pending: str | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        match = re.match(r"^#\s*etiqueta\s*:\s*([A-Za-z_]+)\s*$", line)
        if match:
            role = match.group(1).lower()
            if role not in ROLES:
                raise ValueError(f"etiqueta desconocida: {role}")
            if pending is not None:
                labels.append((pending, ""))
            pending = role
            continue
        if line.startswith("#"):
            continue
        if pending is None:
            continue
        labels.append((pending, line))
        pending = None
    if pending is not None:
        labels.append((pending, ""))
    return labels


def _split_url(url: str) -> tuple[str, str, str]:
    match = re.match(r"^(https?)://([^/]+)(/.*)?$", url.strip())
    if not match:
        raise ValueError(f"URL no valida: {url}")
    scheme, host, path = match.group(1), match.group(2), match.group(3) or "/"
    return f"{scheme}://{host}", path


# --------------------------------------------------------------------------- #
# HAR
# --------------------------------------------------------------------------- #
def from_har(path: Path, labels: list[tuple[str, str]]) -> list[Captured]:
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = data.get("log", {}).get("entries", [])
    found: list[Captured] = []
    used: set[int] = set()
    for role, pattern in labels:
        method, url_fragment = "", ""
        if pattern:
            parts = pattern.split(None, 1)
            if len(parts) == 2 and parts[0].upper() in {
                "GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"
            }:
                method, url_fragment = parts[0].upper(), parts[1]
            else:
                url_fragment = pattern
        for index, entry in enumerate(entries):
            if index in used:
                continue
            request = entry.get("request", {})
            url = str(request.get("url", ""))
            if url_fragment and url_fragment not in url:
                continue
            if method and str(request.get("method", "")).upper() != method:
                continue
            used.add(index)
            headers = {
                str(h.get("name")): str(h.get("value"))
                for h in request.get("headers", [])
                if h.get("name")
            }
            body = None
            post = request.get("postData") or {}
            if post.get("text"):
                try:
                    body = json.loads(post["text"])
                except (TypeError, ValueError):
                    body = post["text"]
            response: dict = {}
            content = (entry.get("response") or {}).get("content") or {}
            if content.get("text"):
                try:
                    parsed = json.loads(content["text"])
                    if isinstance(parsed, dict):
                        response = parsed
                except (TypeError, ValueError):
                    pass
            found.append(
                Captured(
                    role=role,
                    method=str(request.get("method", "")).upper(),
                    url=url,
                    headers=headers,
                    body=body,
                    response=response,
                )
            )
            break
    return found


# --------------------------------------------------------------------------- #
# curl
# --------------------------------------------------------------------------- #
def _curl_blocks(text: str) -> list[tuple[str, str]]:
    """``[(etiqueta, comando)]``: la etiqueta es la última ``# etiqueta:`` vista."""
    blocks: list[tuple[str, str]] = []
    role = ""
    buffer: list[str] = []
    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        match = re.match(r"^#\s*etiqueta\s*:\s*([A-Za-z_]+)\s*$", stripped)
        if match:
            role = match.group(1).lower()
            continue
        if stripped.startswith("#") or not stripped:
            if buffer:
                blocks.append((role, "\n".join(buffer)))
                buffer = []
            continue
        buffer.append(line)
        if not line.endswith("\\"):
            blocks.append((role, "\n".join(buffer)))
            buffer = []
    if buffer:
        blocks.append((role, "\n".join(buffer)))
    return blocks


def from_curl(path: Path) -> list[Captured]:
    captured: list[Captured] = []
    for role, block in _curl_blocks(path.read_text(encoding="utf-8")):
        if not role:
            continue
        command = block.replace("\\\n", " ")
        try:
            tokens = shlex.split(command)
        except ValueError as exc:
            raise ValueError(f"comando curl ilegible: {exc}") from exc
        if not tokens or tokens[0] != "curl":
            continue
        method, url, headers, body = "GET", "", {}, None
        index = 1
        while index < len(tokens):
            token = tokens[index]
            if token in ("-X", "--request") and index + 1 < len(tokens):
                method = tokens[index + 1].upper()
                index += 2
                continue
            if token in ("-H", "--header") and index + 1 < len(tokens):
                name, _, value = tokens[index + 1].partition(":")
                if name:
                    headers[name.strip()] = value.strip()
                index += 2
                continue
            if token in ("-b", "--cookie") and index + 1 < len(tokens):
                headers["Cookie"] = tokens[index + 1]
                index += 2
                continue
            if token in ("--data", "--data-raw", "--data-binary", "-d") and index + 1 < len(tokens):
                raw_body = tokens[index + 1]
                try:
                    body = json.loads(raw_body)
                except (TypeError, ValueError):
                    body = raw_body
                index += 2
                continue
            if token == "--url" and index + 1 < len(tokens):
                url = tokens[index + 1]
                index += 2
                continue
            if not token.startswith("-") and not url:
                url = token
            index += 1
        if not url:
            continue
        captured.append(
            Captured(role=role, method=method, url=url, headers=headers, body=body)
        )
    return captured


# --------------------------------------------------------------------------- #
# Templatización
# --------------------------------------------------------------------------- #
def _marker_for_header(name: str, value: str) -> str | None:
    lowered = name.lower()
    if lowered in MARKER_BY_HEADER:
        return MARKER_BY_HEADER[lowered]
    if SECRET_HEADER.match(name) and TOKENISH.match(value.strip()):
        return "{access_token}"
    if TOKENISH.match(value.strip()) and any(k in lowered for k in ("auth", "key", "token")):
        return "{access_token}"
    return None


def _marker_for_field(role: str, name: str, value: object) -> str | None:
    lowered = name.lower()
    if "refresh" in lowered and SECRET_NAME.search(name):
        return "{refresh_token}"
    if SECRET_NAME.search(name):
        return "{access_token}"
    if IDENT_FIELD.match(name) and isinstance(value, (str, int)):
        return "{target_uid}" if role == "like" else "{uid}"
    if lowered in {"region", "zone"}:
        return "{region}"
    return None


def templatize(captured: Captured, report: Report) -> tuple[dict, dict, dict, dict]:
    """Devuelve ``(headers, body, secret_headers, secret_body)``."""
    headers: dict[str, str] = {}
    secret_headers: dict[str, str] = {}
    for name, value in captured.headers.items():
        marker = _marker_for_header(name, value)
        if marker:
            headers[name] = marker
            secret_headers[name] = value
        else:
            headers[name] = value
    body: object = captured.body
    secret_body: dict = {}
    if isinstance(captured.body, dict):
        body = {}
        for name, value in captured.body.items():
            marker = _marker_for_field(captured.role, name, value)
            if marker:
                body[name] = marker
                secret_body[name] = value
            else:
                body[name] = value
    moved = list(secret_headers) + list(secret_body)
    if moved:
        report.templated[captured.role] = moved
    return headers, body, secret_headers, secret_body


def _infer_fields(captured: Captured) -> list[str]:
    return [str(key) for key in (captured.response or {})]


# --------------------------------------------------------------------------- #
# Validación y escritura
# --------------------------------------------------------------------------- #
def validate(entries: dict[str, dict]) -> list[str]:
    problems: list[str] = []
    for role in ROLES:
        entry = entries.get(role)
        if entry is None:
            problems.append(f"{role}: no se encontro ninguna peticion etiquetada")
            continue
        if not entry["host"].startswith("https://"):
            problems.append(f"{role}: host debe ser https")
        if not entry["method"]:
            problems.append(f"{role}: falta method")
        if not entry["path"].startswith("/"):
            problems.append(f"{role}: falta path")
        if not entry["response_fields"]:
            problems.append(f"{role}: faltan response_fields")

    refresh = entries.get("refresh", {})
    if refresh and "access_token" not in refresh.get("response_fields", []):
        problems.append("refresh: response_fields debe traer access_token")

    profile = entries.get("profile", {})
    if profile and "likes" not in profile.get("response_fields", []):
        problems.append("profile: response_fields debe traer likes")

    like = entries.get("like", {})
    if like and not any(f in like.get("response_fields", []) for f in ACCEPTANCE_FIELDS):
        problems.append(
            "like: response_fields debe traer transaction_id o un codigo de aceptacion"
        )

    if like and profile:
        same = (like["host"], like["path"]) == (profile["host"], profile["path"])
        if same:
            problems.append(
                "like y profile comparten host y ruta: el contador no seria una "
                "lectura independiente"
            )
    return problems


def _quote(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def render_yaml(entries: dict[str, dict], *, procedencia: str = "capturado") -> str:
    """T-57: ``procedencia`` etiqueta el origen de la forma.

    ``capturado`` cuando sale de nuestro propio trafico; ``repos`` cuando se
    copia de repos de referencia (permite prueba, no cobro). En ambos casos
    ``verificado_en`` nace vacio: solo una llamada real lo rellena.
    """
    if procedencia not in ("capturado", "repos"):
        raise ValueError("procedencia debe ser capturado o repos")
    lines = [
        "# Garena — mapa de endpoints generado por tools/capture_to_yaml.py.",
        "#",
        "# Los valores secretos NO viven aqui: este archivo solo lleva plantillas",
        "# ({access_token}, {refresh_token}, {uid}, {region}, {target_uid}).",
        "version: 1",
        "",
        "endpoints:",
    ]
    for role in (*ROLES, "register"):
        entry = entries.get(role)
        lines.append(f"  {role}:")
        if entry is None:
            lines += [
                "    estado: pendiente",
                '    procedencia: ""',
                '    verificado_en: ""',
                '    host: ""',
                '    method: ""',
                '    path: ""',
                "    headers: {}",
                "    body: {}",
                "    response_fields: []",
            ]
            continue
        lines.append("    estado: capturado")
        lines.append(f"    procedencia: {_quote(procedencia)}")
        lines.append('    verificado_en: ""')
        lines.append(f"    host: {_quote(entry['host'])}")
        lines.append(f"    method: {_quote(entry['method'])}")
        lines.append(f"    path: {_quote(entry['path'])}")
        if entry["headers"]:
            lines.append("    headers:")
            for name, value in entry["headers"].items():
                lines.append(f"      {_quote(name)}: {_quote(value)}")
        else:
            lines.append("    headers: {}")
        if isinstance(entry["body"], dict) and entry["body"]:
            lines.append("    body:")
            for name, value in entry["body"].items():
                lines.append(f"      {_quote(name)}: {_quote(value)}")
        elif isinstance(entry["body"], str) and entry["body"]:
            lines.append(f"    body: {_quote(entry['body'])}")
        else:
            lines.append("    body: {}")
        lines.append(f"    response_fields: {_quote(entry['response_fields'])}")
    return "\n".join(lines) + "\n"


def render_secrets(secrets: dict[str, dict]) -> str:
    lines = [
        "# Valores REALES de la captura. No se versiona (ver .gitignore).",
        "# Permisos 600. No lo compartas ni lo pegues en un chat.",
        "version: 1",
        "",
    ]
    for role, payload in secrets.items():
        if not payload:
            continue
        lines.append(f"{role}:")
        for section in ("headers", "body"):
            values = payload.get(section) or {}
            if not values:
                continue
            lines.append(f"  {section}:")
            for name, value in values.items():
                lines.append(f"    {_quote(name)}: {_quote(value)}")
    return "\n".join(lines) + "\n"


def build(requests: list[Captured], report: Report) -> tuple[dict, dict]:
    entries: dict[str, dict] = {}
    secrets: dict[str, dict] = {}
    for captured in requests:
        host, path = _split_url(captured.url)
        headers, body, secret_headers, secret_body = templatize(captured, report)
        fields = _infer_fields(captured)
        entries[captured.role] = {
            "host": host,
            "method": captured.method,
            "path": path,
            "headers": headers,
            "body": body,
            "response_fields": fields,
        }
        secrets[captured.role] = {"headers": secret_headers, "body": secret_body}
    return entries, secrets


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Captura -> config/garena.yaml")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--har", type=Path, help="archivo .har")
    source.add_argument("--curl", type=Path, help="archivo con comandos curl")
    parser.add_argument("--labels", type=Path, help="etiquetas para el HAR")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--secrets", type=Path, default=DEFAULT_SECRETS)
    parser.add_argument("--dry-run", action="store_true", help="no escribe nada")
    parser.add_argument(
        "--procedencia",
        choices=("capturado", "repos"),
        default="capturado",
        help="origen de la forma (T-57): capturado = trafico propio, "
        "repos = copiado de repos de referencia",
    )
    args = parser.parse_args(argv)

    report = Report()
    try:
        if args.har:
            if args.labels is None:
                print("falta --labels para el HAR", file=sys.stderr)
                return 2
            labels = parse_labels(args.labels.read_text(encoding="utf-8"))
            requests = from_har(args.har, labels)
        else:
            requests = from_curl(args.curl)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"captura ilegible: {exc}", file=sys.stderr)
        return 2

    entries, secrets = build(requests, report)
    problems = validate(entries)
    yaml_text = render_yaml(entries, procedencia=args.procedencia)
    secrets_text = render_secrets(secrets)

    if args.dry_run:
        sys.stdout.write(yaml_text)
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(yaml_text, encoding="utf-8")
        report.written.append(str(args.out))
        if any(secrets.values()):
            args.secrets.parent.mkdir(parents=True, exist_ok=True)
            args.secrets.write_text(secrets_text, encoding="utf-8")
            try:
                os.chmod(args.secrets, 0o600)
            except OSError:
                pass
            report.written.append(str(args.secrets))

    for role, moved in sorted(report.templated.items()):
        print(f"{role}: templatizados {', '.join(moved)} (valores en {args.secrets.name})")
    for path in report.written:
        print(f"escrito: {path}")
    if problems:
        print("faltan cosas para poder despachar:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    print("captura completa: refresh, like y profile listos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
