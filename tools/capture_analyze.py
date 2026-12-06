#!/usr/bin/env python3
"""T-39 — ¿la captura basta? Analiza un HAR **antes** de implementar nada.

    python3 tools/capture_analyze.py --har captura.har --labels etiquetas.txt

Por cada endpoint etiquetado informa el content-type, si el cuerpo es JSON
legible u opaco, su longitud y si dos peticiones iguales producen cuerpos
idénticos (estático) o distintos (hay nonce/timestamp). Veredicto por endpoint:

* ``json_estatico`` — cuerpo JSON y siempre igual: la plantilla del YAML basta.
* ``json_dinamico`` — JSON pero cambia entre peticiones: hace falta generar
  algún campo (timestamp, nonce) antes de enviar.
* ``opaco``          — base64/hex/binario o JSON ilegible: hay que ir a T-40.
* ``sin_cuerpo``     — la petición no lleva cuerpo (GET).
* ``sin_captura``    — la etiqueta no casa con ninguna petición del HAR.

Sale **1** si ``like`` o ``refresh`` son ``opaco``/``json_dinamico``/
``sin_captura``: con la captura sola no se puede implementar y hay que pasar a
T-40 (cifrado). Nunca imprime cuerpos ni tokens: solo longitudes, tipo y claves.

``etiquetas.txt``: una por línea, ``nombre = trozo-de-url`` (si se omite el
``=``, el nombre se usa como trozo). Ejemplo::

    like = /LikeProfile
    refresh = /RefreshToken
    profile = /GetPlayerPersonalShow
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

EXIT_OK = 0
EXIT_NEEDS_CIPHER = 1
EXIT_USAGE = 2

#: Endpoints cuya respuesta decide el veredicto global.
DECISIVE = ("like", "refresh")
NEEDS_WORK = ("opaco", "json_dinamico", "sin_captura")

_HEX = re.compile(r"^[0-9a-fA-F]+$")
_BASE64 = re.compile(r"^[A-Za-z0-9+/]+={0,2}$")


def parse_labels(text: str) -> dict[str, str]:
    labels: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if "=" in line:
            name, pattern = line.split("=", 1)
            name, pattern = name.strip(), pattern.strip()
        else:
            name = pattern = line
        if name:
            labels[name] = pattern or name
    return labels


def load_har(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"HAR ilegible: {exc}") from exc
    entries = ((data or {}).get("log") or {}).get("entries")
    if not isinstance(entries, list):
        raise ValueError("HAR sin log.entries")
    return [entry for entry in entries if isinstance(entry, dict)]


def _url(entry: dict) -> str:
    return str(((entry.get("request") or {}).get("url")) or "")


def _post_data(entry: dict) -> dict:
    post = (entry.get("request") or {}).get("postData") or {}
    return post if isinstance(post, dict) else {}


def _body_text(entry: dict) -> str | None:
    text = _post_data(entry).get("text")
    if text is None:
        params = _post_data(entry).get("params") or []
        if params:
            return "&".join(
                f"{p.get('name')}={p.get('value')}" for p in params if isinstance(p, dict)
            )
        return None
    return str(text)


def _content_type(entry: dict) -> str:
    declared = str(_post_data(entry).get("mimeType") or "").strip()
    if declared:
        return declared
    for header in ((entry.get("request") or {}).get("headers") or []):
        if isinstance(header, dict) and str(header.get("name", "")).lower() == "content-type":
            return str(header.get("value") or "").strip()
    return ""


def _json_keys(text: str) -> list[str] | None:
    try:
        parsed = json.loads(text)
    except ValueError:
        return None
    if isinstance(parsed, dict):
        return sorted(str(key) for key in parsed)
    if isinstance(parsed, list):
        return ["[lista]"]
    return []


def _looks_opaque(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return False
    if _HEX.match(stripped) and len(stripped) >= 32 and len(stripped) % 2 == 0:
        return True
    if _BASE64.match(stripped) and len(stripped) >= 24 and len(stripped) % 4 == 0:
        # Un JSON corto no llega aquí; un blob base64 sí.
        return not stripped.startswith("{")
    return False


def classify(bodies: list[str | None]) -> str:
    if not bodies:
        return "sin_captura"
    present = [body for body in bodies if body is not None and body.strip()]
    if not present:
        return "sin_cuerpo"
    if any(_json_keys(body) is None for body in present):
        return "opaco"
    if len(present) > 1 and len(set(present)) > 1:
        return "json_dinamico"
    return "json_estatico"


def _nonce(bodies: list[str | None]) -> str:
    present = [body for body in bodies if body is not None and body.strip()]
    if len(present) < 2:
        return "desconocido"
    return "si" if len(set(present)) > 1 else "no"


def analyze(har_entries: list[dict], labels: dict[str, str]) -> dict:
    report: dict[str, dict] = {}
    for name, pattern in labels.items():
        needle = pattern.lower()
        matches = [entry for entry in har_entries if needle in _url(entry).lower()]
        bodies = [_body_text(entry) for entry in matches]
        verdict = classify(bodies)
        keys: list[str] = []
        for body in bodies:
            if body and _json_keys(body) is not None:
                keys = _json_keys(body) or []
                break
        lengths = [len(body.encode("utf-8")) for body in bodies if body is not None]
        report[name] = {
            "veredicto": verdict,
            "peticiones": len(matches),
            "content_type": _content_type(matches[0]) if matches else "",
            "longitud": lengths[0] if lengths else 0,
            "nonce_detectado": _nonce(bodies),
            "claves": keys,
        }
    decisive = {
        name: report[name]["veredicto"] for name in DECISIVE if name in report
    }
    needs = [name for name, verdict in decisive.items() if verdict in NEEDS_WORK]
    return {
        "endpoints": report,
        "decisivos": decisive,
        "necesita_t40": needs,
        "salida": EXIT_NEEDS_CIPHER if needs else EXIT_OK,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analiza un HAR (T-39)")
    parser.add_argument("--har", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        entries = load_har(args.har)
        labels = parse_labels(args.labels.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if not labels:
        print("error: el fichero de etiquetas esta vacio", file=sys.stderr)
        return EXIT_USAGE
    report = analyze(entries, labels)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    if report["necesita_t40"]:
        print(
            "La captura NO basta para: " + ", ".join(report["necesita_t40"])
            + ". Pasa a T-40 (protobuf + AES-CBC).",
            file=sys.stderr,
        )
    return int(report["salida"])


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
