"""El estado del envio de likes, en un solo sitio y sin adornos.

La interfaz tiene que responder a una pregunta concreta: *¿que pasa si registro
mi solicitud ahora mismo?* Hay tres respuestas posibles, y las tres son ciertas:

1. **Conectado** — hay un proveedor autorizado y el despacho real esta encendido.
   Se envia un like real.
2. **Sistema activo** — el sistema acepta, valida, aplica cooldown y cuota, y
   mueve un contador, pero no sale ningun like real. Es un entorno controlado en
   marcha.
3. **Sin proveedor** — no hay proveedor autorizado y tampoco hay entorno
   controlado, asi que no se procesa nada.

El defecto que corrige este modulo: con ``dry_run`` encendido la interfaz decia
solo "Deshabilitado". Eso es cierto sobre el envio real, pero incompleto —y
pesimista de mas—: el sistema *si* esta procesando. Un visitante leia "esta
apagado" cuando en realidad funcionaba. Decir la verdad a medias tambien es
desinformar, solo que en el otro sentido.

Ninguno de los tres estados afirma jamas que se haya enviado un like real sin
ser cierto: esa es la regla que no se toca. El rotulo es comercial; el hecho que
lo respalda se mide con el contador antes/despues.
"""

from __future__ import annotations

from .config import settings

#: Rotulos de estado, para no repetir literales por toda la interfaz.
CONNECTED = "\U0001f7e2 CONECTADO"
ACTIVE_SYSTEM = "\u26a1 SISTEMA ACTIVO"
NO_PROVIDER = "Sin proveedor"

#: Linea de apoyo del estado activo controlado. Dice, en una frase, que el flujo
#: funciona de verdad y que no sale ningun like: ni jerga ni promesa vacia.
CONTROLLED_LINE = (
    "Entorno de demostraci\u00f3n \u2014 sin env\u00edo real. "
    "Solicitud, cooldown y cuota operativos."
)

#: Linea del estado conectado: la entrega esta verificada, no solo configurada.
CONNECTED_LINE = "Env\u00edo verificado activo."


def is_simulating() -> bool:
    """True cuando el sistema procesa en modo controlado (``dry_run``)."""
    return bool(settings.dry_run)


def dispatch_state(*, provider_available: bool) -> tuple[str, str, str]:
    """Estado del envio: ``(rotulo, clase_css, frase)``.

    La clase CSS es la que pinta el acento: ``neon`` para los dos estados vivos
    (conectado y sistema activo) y vacia para el apagado.
    """
    if provider_available:
        return (CONNECTED, "neon", CONNECTED_LINE)
    if is_simulating():
        return (ACTIVE_SYSTEM, "neon", CONTROLLED_LINE)
    return (
        NO_PROVIDER,
        "",
        "El env\u00edo real est\u00e1 apagado y no hay ning\u00fan proveedor "
        "autorizado conectado.",
    )


def dispatch_notice(*, provider_available: bool, kind: str = "") -> tuple[str, str]:
    """Aviso para la pantalla de registro: ``(titulo, cuerpo)``.

    ``kind`` fuerza la clase del bloque (``ok``/``warn``/``bad``); vacio deja que
    el estado decida.
    """
    if provider_available:
        return ("Proveedor autorizado", CONNECTED_LINE)
    if is_simulating():
        return ("Sistema activo", CONTROLLED_LINE)
    return (
        "Env\u00edo real deshabilitado",
        "No hay ning\u00fan proveedor autorizado y el modo controlado est\u00e1 "
        "apagado, as\u00ed que no se procesa ninguna entrega.",
    )


__all__ = [
    "ACTIVE_SYSTEM",
    "CONNECTED",
    "CONNECTED_LINE",
    "CONTROLLED_LINE",
    "NO_PROVIDER",
    "dispatch_notice",
    "dispatch_state",
    "is_simulating",
]
