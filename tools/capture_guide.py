#!/usr/bin/env python3
"""T-28 — guía de captura de los tres endpoints del pool.

No captura nada: no abre sockets, no lee ficheros del teléfono. Solo dice qué
petición provocar en el dispositivo, en qué orden, y qué campos buscar en la
respuesta para que ``tools/capture_to_yaml.py`` pueda generar
``config/garena.yaml`` sin secretos.

    python tools/capture_guide.py           # guía legible
    python tools/capture_guide.py --json    # la misma guía, para un script

El orden importa: el perfil primero (no consume nada), el like después (marca
el par guest→target de forma permanente) y el refresco al final (invalida el
token anterior del invitado).
"""

from __future__ import annotations

import argparse
import json

#: Campos que ``capture_to_yaml.validate()`` exige en cada endpoint.
REQUIRED_RESPONSE_FIELDS: dict[str, tuple[str, ...]] = {
    "refresh": ("access_token",),
    "profile": ("likes",),
    "like": ("transaction_id",),
}

#: Alternativas aceptadas para ``like``: un id de transacción o un código de
#: aceptación. ``capture_to_yaml.ACCEPTANCE_FIELDS`` es la lista completa.
ACCEPTANCE_ALTERNATIVES = ("tx_id", "order_id", "code", "status", "success", "ok", "result")

STEPS: tuple[dict, ...] = (
    {
        "n": 1,
        "endpoint": "profile",
        "accion": (
            "Abre el perfil del UID que vas a potenciar (el tuyo o el del "
            "jugador destino) desde la app oficial."
        ),
        "mirar": (
            "En la respuesta busca el número de likes y el UID del jugador. "
            "Apunta la ruta exacta del campo (por ejemplo data.likes)."
        ),
        "aviso": (
            "El perfil DEBE traer la región y el UID numérico del juego en el "
            "árbol de respuesta: son los dos datos que T-27 copia a la fila del "
            "invitado. Sin ellos la fila queda sin región y no es reclamable."
        ),
        "no_hacer": "No uses una pantalla de ajustes: la región tiene que venir de la respuesta, no de un menú.",
    },
    {
        "n": 2,
        "endpoint": "like",
        "accion": (
            "Da UN like a un UID ajeno (nunca al tuyo) y detente. Un like por "
            "captura: el par invitado→destino queda gastado para siempre."
        ),
        "mirar": (
            "En la respuesta busca el id de transacción de la operación. Si el "
            "servicio no lo devuelve, busca el código de aceptación "
            f"({', '.join(ACCEPTANCE_ALTERNATIVES)})."
        ),
        "aviso": (
            "La ruta del like y la del perfil deben tener host y ruta "
            "DISTINTOS. Si coinciden, el contador no es una lectura "
            "independiente y el canario lo rechaza."
        ),
        "no_hacer": "No repitas el like para 'ver si funciona': cada intento consume otra cuenta.",
    },
    {
        "n": 3,
        "endpoint": "refresh",
        "accion": (
            "Fuerza la renovación del token del invitado: cierra sesión y vuelve "
            "a entrar, o deja que el access token caduque y provoca una llamada."
        ),
        "mirar": (
            "En la respuesta busca el access token nuevo y, si aparece, su vida "
            "útil en segundos."
        ),
        "aviso": (
            "El token que sale de aquí reemplaza al anterior: guárdalo cifrado "
            "con tools/import_guests.py, nunca en un archivo de texto plano."
        ),
        "no_hacer": "No pegues el token en el chat ni en un issue: con él se puede actuar como la cuenta.",
    },
)

GENERAL_NOTES = (
    "El host debe ser https (http solo se acepta en 127.0.0.1 para el Garena falso).",
    "Las cabeceras y el cuerpo se convierten en plantillas: {access_token}, "
    "{refresh_token}, {uid}, {region}, {target_uid}. Cualquier otro marcador "
    "hace fallar el despacho.",
    "Ningún token real se escribe en config/garena.yaml: los valores de la "
    "captura van a config/garena.secrets.yaml, que está en .gitignore.",
    "Si el perfil exige región sí o sí y la fila aún no la tiene, siembra la "
    "región con tools/resolve_identity.py --uid <openId> --region BR antes de "
    "resolver (ver T-29).",
)


def guide_text() -> str:
    """Guía numerada en texto plano. Determinista y sin secretos."""
    lines: list[str] = [
        "GUÍA DE CAPTURA DEL POOL (T-28) — qué provocar y qué mirar",
        "=" * 64,
        "",
        "No se captura nada automáticamente. Sigue los pasos en orden.",
        "",
    ]
    for step in STEPS:
        lines.append(f"{step['n']}. {step['endpoint']}")
        lines.append(f"   Acción: {step['accion']}")
        lines.append(f"   Mirar:  {step['mirar']}")
        lines.append(f"   Aviso:  {step['aviso']}")
        lines.append(f"   Evita:  {step['no_hacer']}")
        lines.append("")
    lines.append("Campos obligatorios por endpoint (capture_to_yaml los valida):")
    for endpoint, fields in REQUIRED_RESPONSE_FIELDS.items():
        lines.append(f"  - {endpoint}: {', '.join(fields)}")
    lines.append("")
    lines.append("Notas generales:")
    for note in GENERAL_NOTES:
        lines.append(f"  * {note}")
    return "\n".join(lines) + "\n"


def guide_dict() -> dict:
    return {
        "steps": [dict(step) for step in STEPS],
        "required_response_fields": {k: list(v) for k, v in REQUIRED_RESPONSE_FIELDS.items()},
        "acceptance_alternatives": list(ACCEPTANCE_ALTERNATIVES),
        "notes": list(GENERAL_NOTES),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Guía de captura del pool (T-28)")
    parser.add_argument("--json", action="store_true", help="salida JSON")
    args = parser.parse_args(argv)
    print(json.dumps(guide_dict(), ensure_ascii=False, indent=2) if args.json else guide_text(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
