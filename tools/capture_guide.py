#!/usr/bin/env python3
"""T-46 — guía de captura v2 del pool (orden: refresh → like x2 → profile).

No captura nada: no abre sockets, no lee ficheros del teléfono. Solo dice qué
petición provocar, en qué orden y qué comparar para que ``capture_analyze.py``
y ``cipher_key_check.py`` puedan decidir.

    python tools/capture_guide.py           # guía legible
    python tools/capture_guide.py --json    # la misma guía, para un script

Por qué este orden (y no el de T-28)
------------------------------------
El ``refresh`` va **primero** porque es el paso que puede invalidar todo el
camino de backup: si Garena pide ``uid`` + ``password`` en vez de un
``refreshToken``, un backup del teléfono **no sirve** (un backup guarda tokens,
nunca la contraseña) y hay que pasar a Frida para leer la respuesta del login.
Descubrirlo en el paso 1 evita gastar un like en el paso 2 y volver a empezar.

Los **dos likes idénticos** van después: mismo invitado, mismo destino, misma
petición. Si los bytes del cuerpo coinciden, el cifrado es estático (se puede
repetir); si cambian, hay un nonce o un timestamp y hay que generarlo. Un solo
like no permite distinguirlo.

El ``profile`` va al final porque no consume nada y solo hace falta para tener
la lectura del contador con la que se mide la entrega.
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

#: Campos cuyo nombre delata un login por credenciales en el refresco.
CREDENTIAL_FIELDS = ("password", "passwd", "clave", "secret")

STEPS: tuple[dict, ...] = (
    {
        "n": 1,
        "endpoint": "refresh",
        "accion": (
            "Fuerza la renovación del token del invitado: cierra sesión y vuelve "
            "a entrar, o deja que el access token caduque y provoca una llamada."
        ),
        "mirar": (
            "En el CUERPO y en la QUERY de esa petición busca si viaja "
            "`refreshToken` o si viaja `uid` + `password` (o `passwd`). "
            "Apunta cuál de los dos."
        ),
        "aviso": (
            "Si pide uid+password, el camino de backup se acaba: un backup "
            "guarda tokens, nunca la contraseña. Hay que ir a Frida (leer la "
            "respuesta del login) y declarar `refresh.modo: credencial` con "
            "`--password` en tools/import_guests.py. No sigas con los likes "
            "hasta saberlo."
        ),
        "no_hacer": "No pegues el token ni la contraseña en el chat, en un issue ni en un .txt.",
    },
    {
        "n": 2,
        "endpoint": "like",
        "accion": (
            "Da UN like a un UID ajeno (nunca al tuyo). Mismo invitado, mismo "
            "destino que el like siguiente: la comparación necesita dos."
        ),
        "mirar": (
            "Guarda la petición completa (cabeceras y cuerpo). Si el cuerpo es "
            "ilegible (base64/hex), no lo toques: se compara byte a byte en el "
            "paso 3."
        ),
        "aviso": (
            "La ruta del like y la del perfil deben tener host y ruta "
            "DISTINTOS. Si coinciden, el contador no es una lectura "
            "independiente y el canario lo rechaza."
        ),
        "no_hacer": "No repitas el like con otro destino: la comparación de bytes exige el mismo par.",
    },
    {
        "n": 3,
        "endpoint": "like",
        "accion": (
            "Repite el like: mismo invitado, mismo destino, misma petición, sin "
            "cambiar nada a mano."
        ),
        "mirar": (
            "Compara los bytes de los dos cuerpos. Idénticos → cifrado "
            "estático (se puede reenviar la plantilla). Distintos → nonce o "
            "timestamp (cifrado dinámico: hay que generarlo)."
        ),
        "aviso": (
            "Cada like consume el par invitado→destino. El segundo intento puede "
            "devolver un 4xx de negocio (rechazo): eso NO invalida la captura, "
            "y desde T-40 tampoco quema al invitado."
        ),
        "no_hacer": "No cambies de invitado entre los dos likes: entonces se comparan cosas distintas.",
    },
    {
        "n": 4,
        "endpoint": "profile",
        "accion": (
            "Abre el perfil del UID que vas a potenciar (el destino del like) "
            "desde la app oficial."
        ),
        "mirar": (
            "En la respuesta busca el número de likes y el UID del jugador. "
            "Apunta la ruta exacta del campo (por ejemplo data.likes)."
        ),
        "aviso": (
            "El perfil DEBE traer la región y el UID numérico del juego en el "
            "árbol de respuesta: son los dos datos que copia a la fila del "
            "invitado. Sin ellos la fila queda sin región y no es reclamable."
        ),
        "no_hacer": "No uses una pantalla de ajustes: la región tiene que venir de la respuesta, no de un menú.",
    },
)

WHY_ORDER = (
    "refresh primero: si pide uid+password, el backup no sirve y hay que ir a "
    "Frida. Saberlo antes evita gastar un like.",
    "like x2 después: dos peticiones idénticas son la única forma de "
    "distinguir cifrado estático de dinámico.",
    "profile al final: no consume nada y solo se necesita para la lectura "
    "independiente del contador.",
)

GENERAL_NOTES = (
    "El host debe ser https (http solo se acepta en 127.0.0.1 para el Garena falso).",
    "Las cabeceras y el cuerpo se convierten en plantillas: {access_token}, "
    "{refresh_token}, {uid}, {region}, {target_uid}. Cualquier otro marcador "
    "hace fallar el despacho.",
    "Ningún token real se escribe en config/garena.yaml: los valores de la "
    "captura van a config/garena.secrets.yaml, que está en .gitignore.",
    "Analiza la captura con tools/capture_analyze.py (veredictos cifrado_estatico "
    "/ cifrado_dinamico / refresh_pide_password) y verifica la clave con "
    "tools/cipher_key_check.py antes de dar el pool por listo.",
    "El perfil debe traer la región y el UID numérico del juego (T-27): sin "
    "esos dos datos el pool no se puede usar.",
    "Si el perfil exige región sí o sí y la fila aún no la tiene, siembra la "
    "región con tools/resolve_identity.py --uid <openId> --region BR antes de "
    "resolver (ver T-29).",
)


def guide_text() -> str:
    """Guía numerada en texto plano. Determinista y sin secretos."""
    lines: list[str] = [
        "GUÍA DE CAPTURA DEL POOL v2 (T-46) — orden: refresh → like x2 → profile",
        "=" * 72,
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
    lines.append("Por qué este orden:")
    for reason in WHY_ORDER:
        lines.append(f"  * {reason}")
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
        "version": 2,
        "order": [step["endpoint"] for step in STEPS],
        "steps": [dict(step) for step in STEPS],
        "why_order": list(WHY_ORDER),
        "required_response_fields": {k: list(v) for k, v in REQUIRED_RESPONSE_FIELDS.items()},
        "acceptance_alternatives": list(ACCEPTANCE_ALTERNATIVES),
        "credential_fields": list(CREDENTIAL_FIELDS),
        "notes": list(GENERAL_NOTES),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Guía de captura del pool v2 (T-46)")
    parser.add_argument("--json", action="store_true", help="salida JSON")
    args = parser.parse_args(argv)
    print(json.dumps(guide_dict(), ensure_ascii=False, indent=2) if args.json else guide_text(), end="")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
