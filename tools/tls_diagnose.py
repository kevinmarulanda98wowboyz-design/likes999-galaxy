#!/usr/bin/env python3
"""T-56 — ¿por qué la captura no trae tráfico útil?

    python3 tools/tls_diagnose.py --har captura.har
    python3 tools/tls_diagnose.py --curl comandos.txt
    python3 tools/tls_diagnose.py --har captura.har --json

Cuenta las peticiones **completas** (método + URL + código HTTP) frente a las
**fallidas** (host sin método, estado ``Failed``/``-1``, error de handshake TLS,
``CONNECT`` sin respuesta). Agrupa por host, marca los de Garena y emite un
veredicto:

* ``routing_roto``      — no llegó ninguna petición de Garena: el proxy no está
  enviando el tráfico del juego.
* ``tls_bloqueado``     — se intentó conectar pero el túnel TLS nunca se abrió.
* ``pinning_probable``  — los demás hosts completan TLS y los de Garena no:
  apunta a certificate pinning dentro de la app.
* ``captura_util``      — hay al menos una petición de Garena completa.

Nunca imprime URLs, cuerpos, cabeceras ni valores de cabecera: solo nombres de
host, conteos y el tipo de fallo. Un token en la query o en una cabecera no
puede acabar en la salida.

Salida: ``0`` captura utilizable, ``1`` bloqueada, ``2`` el fichero no se lee.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

EXIT_OK = 0
EXIT_BLOCKED = 1
EXIT_USAGE = 2

#: Un host es de Garena si su nombre contiene alguna de estas pistas.
GARENA_HINTS = ("garena", "freefire", "garenanow", "ggpolarbear")

#: Marcas de que el handshake TLS no llegó a completarse.
TLS_MARKERS = ("tls handshake", "ssl handshake", "handshake failure")

#: Marcas de que la conexión ni se abrió.
CONNECT_MARKERS = (
    "connection refused",
    "failed to connect",
    "could not resolve",
    "no route to host",
    "curl: (6)",
    "curl: (7)",
)

_URL = re.compile(r"https?://[^\s'\"]+")
_CURL_CODE = re.compile(r"curl: \((\d+)\)")
_METHOD = re.compile(r"(?:-X|--request)\s+([A-Za-z]+)")

VERDICT_GUIDANCE = {
    "routing_roto": (
        "No llegó ninguna petición de Garena al archivo. El proxy o la VPN no "
        "están enviando el tráfico del juego: activa la captura antes de abrir "
        "Free Fire y comprueba que el teléfono usa ese proxy."
    ),
    "tls_bloqueado": (
        "El teléfono lo intentó, pero el túnel TLS con Garena nunca se abrió. "
        "La red o el proxy están cortando el handshake. Prueba otra red (datos "
        "móviles) o un proxy que no inspeccione TLS; sin handshake no hay "
        "captura."
    ),
    "pinning_probable": (
        "Los hosts que no son de Garena sí completaron TLS y los de Garena no. "
        "Eso apunta a certificate pinning dentro de la app: por este camino no "
        "vas a obtener la captura, así que no insistas con este método."
    ),
    "captura_util": (
        "Hay al menos una petición de Garena completa. La captura sirve: pásala "
        "a tools/capture_analyze.py para ver qué se puede reutilizar."
    ),
}


@dataclass
class Entry:
    host: str
    method: str
    status: int | None
    kind: str  # completa | tls | conexion | sin_respuesta | fallida | sin_metodo


@dataclass
class Report:
    entries: list[Entry] = field(default_factory=list)

    @property
    def completas(self) -> int:
        return sum(1 for e in self.entries if e.kind == "completa")

    @property
    def fallidas(self) -> int:
        return len(self.entries) - self.completas

    @property
    def garena(self) -> list[Entry]:
        return [e for e in self.entries if is_garena(e.host)]

    @property
    def bloqueados(self) -> list[str]:
        return sorted({e.host for e in self.garena if e.kind != "completa"})

    def por_host(self) -> dict[str, dict]:
        grouped: dict[str, dict] = {}
        for entry in self.entries:
            row = grouped.setdefault(
                entry.host,
                {"completas": 0, "fallidas": 0, "tipos": set(), "garena": is_garena(entry.host)},
            )
            if entry.kind == "completa":
                row["completas"] += 1
            else:
                row["fallidas"] += 1
                row["tipos"].add(entry.kind)
        return grouped

    def veredicto(self) -> str:
        if not self.entries or not self.garena:
            return "routing_roto"
        if any(e.kind == "completa" for e in self.garena):
            return "captura_util"
        otros_completos = any(
            e.kind == "completa" and not is_garena(e.host) for e in self.entries
        )
        if otros_completos and any(e.kind == "tls" for e in self.garena):
            return "pinning_probable"
        return "tls_bloqueado"

    def to_dict(self) -> dict:
        return {
            "veredicto": self.veredicto(),
            "peticiones": len(self.entries),
            "completas": self.completas,
            "fallidas": self.fallidas,
            "bloqueados": self.bloqueados,
            "hosts": [
                {
                    "host": host,
                    "garena": row["garena"],
                    "completas": row["completas"],
                    "fallidas": row["fallidas"],
                    "tipos": sorted(row["tipos"]),
                }
                for host, row in sorted(self.por_host().items())
            ],
        }


def is_garena(host: str) -> bool:
    text = str(host or "").lower()
    return any(hint in text for hint in GARENA_HINTS)


def _host_of(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def _kind_from_status(entry: dict) -> str:
    response = entry.get("response") or {}
    status = response.get("status")
    text = " ".join(
        str(value or "")
        for value in (
            entry.get("_error"),
            entry.get("error"),
            response.get("statusText"),
            entry.get("comment"),
        )
    ).lower()
    if isinstance(status, int) and status > 0:
        return "completa"
    if any(marker in text for marker in TLS_MARKERS):
        return "tls"
    if "connect" in text and not any(marker in text for marker in CONNECT_MARKERS):
        return "sin_respuesta"
    return "fallida"


def parse_har(text: str) -> Report:
    data = json.loads(text)
    log = data.get("log") if isinstance(data, dict) else None
    entries = (log or {}).get("entries")
    if not isinstance(entries, list):
        raise ValueError("el HAR no tiene log.entries")
    report = Report()
    for raw in entries:
        if not isinstance(raw, dict):
            continue
        request = raw.get("request") or {}
        url = str(request.get("url") or "")
        host = _host_of(url)
        if not host:
            continue
        method = str(request.get("method") or "").strip().upper()
        status = (raw.get("response") or {}).get("status")
        kind = "sin_metodo" if not method else _kind_from_status(raw)
        if method == "CONNECT" and kind != "completa":
            kind = "sin_respuesta"
        report.entries.append(
            Entry(
                host=host,
                method=method,
                status=status if isinstance(status, int) else None,
                kind=kind,
            )
        )
    return report


def parse_curl(text: str) -> Report:
    """Una línea por intento; un ``curl: (N)`` suelto se pega al anterior."""
    report = Report()
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        url = _URL.search(line)
        if url is None:
            code = _CURL_CODE.search(line)
            if code and report.entries:
                number = int(code.group(1))
                report.entries[-1].kind = (
                    "tls" if number == 35 else "conexion"
                )
            continue
        low = line.lower()
        if any(marker in low for marker in TLS_MARKERS) or "curl: (35)" in low:
            kind = "tls"
        elif any(marker in low for marker in CONNECT_MARKERS):
            kind = "conexion"
        elif _CURL_CODE.search(low):
            kind = "fallida"
        else:
            kind = "completa"
        method_match = _METHOD.search(line)
        report.entries.append(
            Entry(
                host=_host_of(url.group(0)),
                method=(method_match.group(1).upper() if method_match else "GET"),
                status=200 if kind == "completa" else None,
                kind=kind,
            )
        )
    return report


def render(report: Report) -> str:
    verdict = report.veredicto()
    lines = [
        "T-56 · diagnóstico de captura",
        f"Peticiones: {len(report.entries)} "
        f"(completas {report.completas}, fallidas {report.fallidas})",
        "Hosts:",
    ]
    for host, row in sorted(report.por_host().items()):
        mark = "*" if row["garena"] else "-"
        suffix = " [GARENA]" if row["garena"] else ""
        kinds = f" tipos: {', '.join(sorted(row['tipos']))}" if row["tipos"] else ""
        lines.append(
            f"  {mark} {host}  completas={row['completas']} "
            f"fallidas={row['fallidas']}{suffix}{kinds}"
        )
    lines.append(f"Veredicto: {verdict}")
    lines.append(f"Qué hacer: {VERDICT_GUIDANCE[verdict]}")
    if report.bloqueados:
        lines.append("Hosts bloqueados: " + ", ".join(report.bloqueados))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--har", help="archivo HAR de la captura")
    source.add_argument("--curl", help="archivo con comandos o salida de curl")
    parser.add_argument("--json", action="store_true", help="salida para máquinas")
    args = parser.parse_args(argv)

    target = Path(args.har or args.curl)
    try:
        text = target.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"No se pudo leer {target}: {exc.strerror or exc}", file=sys.stderr)
        return EXIT_USAGE

    try:
        report = parse_har(text) if args.har else parse_curl(text)
    except (json.JSONDecodeError, ValueError) as exc:
        print(f"Archivo no utilizable: {exc}", file=sys.stderr)
        return EXIT_USAGE

    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(render(report))
    return EXIT_OK if report.veredicto() == "captura_util" else EXIT_BLOCKED


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
