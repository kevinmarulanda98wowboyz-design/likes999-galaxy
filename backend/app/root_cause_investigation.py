"""M61 — Root-cause investigation.

A structured, reproducible investigation across layers A–F (interface, network,
counter, our backend, compatibility, integration sources) and a root-cause matrix
that separates *our* defects from external limits.

The point is discipline, not drama:

* A hypothesis is a *guess*. It is never a conclusion.
* Every hypothesis carries the observation that motivated it, the alternative
  explanations, the minimal test that would tell them apart, and what each
  outcome would mean.
* Our own reproducible defects are named as ours. We never label a behaviour of
  Free Fire from something we only saw in our own modules.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from app.config import settings
from app.discrepancy_classifier import DiscrepancyContext, classify
from app.integration_readiness import assess_readiness

#: Layers of the investigation (Fase 4).
LAYERS = {
    "A": "Interfaz y estado del cliente",
    "B": "Red",
    "C": "Contador y lecturas",
    "D": "Nuestro backend",
    "E": "Compatibilidad y configuracion",
    "F": "Fuentes de integracion",
}

#: States of the root-cause matrix (Fase 6).
STATES = ("reproducido", "evidencia_parcial", "no_reproducido", "bloqueado", "desconocido")

#: The eight matrix categories (Fase 6), kept apart on purpose.
CATEGORIES = (
    "errores_propios",              # 1. our project's defects
    "limites_android_termux",       # 2. platform limits
    "cifrado_observacion",          # 3. incomplete observation due to encryption
    "discrepancias_identidad",      # 4. identity / region / counter
    "fallos_de_red",                # 5. network failures
    "falta_fuente_lectura",         # 6. no authorized read source
    "falta_interfaz_escritura",     # 7. no authorized write interface
    "hipotesis_no_demostradas",     # 8. hypotheses still open
)


@dataclass
class Hypothesis:
    """One hypothesis, with everything needed to falsify it."""

    code: str
    layer: str
    observation: str
    statement: str
    alternatives: tuple[str, ...]
    minimal_test: str
    expected_if_true: str
    expected_if_false: str
    result: str = "pendiente"
    limitations: str = ""
    conclusion: str = ""
    confidence: str = "baja"
    state: str = "desconocido"

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "layer": self.layer,
            "layer_name": LAYERS.get(self.layer, self.layer),
            "observation": self.observation,
            "statement": self.statement,
            "alternatives": list(self.alternatives),
            "minimal_test": self.minimal_test,
            "expected_if_true": self.expected_if_true,
            "expected_if_false": self.expected_if_false,
            "result": self.result,
            "limitations": self.limitations,
            "conclusion": self.conclusion,
            "confidence": self.confidence,
            "state": self.state,
        }


@dataclass
class MatrixEntry:
    """One row of the root-cause matrix."""

    category: str
    code: str
    detail: str
    state: str
    evidence: str = ""
    ours: bool = False

    def to_dict(self) -> dict:
        return {
            "category": self.category,
            "code": self.code,
            "detail": self.detail,
            "state": self.state,
            "evidence": self.evidence,
            "ours": self.ours,
        }


# --------------------------------------------------------------------------- #
# Hypotheses (Fase 5)
# --------------------------------------------------------------------------- #
def hypotheses() -> list[Hypothesis]:
    """The hypotheses under investigation, with their minimal tests.

    ``result`` is filled from what our tests actually showed; nothing is asserted
    beyond the evidence.
    """
    return [
        Hypothesis(
            code="H1",
            layer="C",
            observation=(
                "El contador visual puede diferir de una lectura posterior (clasificador D01)."
            ),
            statement="La discrepancia se explica por un retraso de propagacion, no por un fallo.",
            alternatives=(
                "Retraso de propagacion entre lo mostrado y la fuente.",
                "La lectura y lo visual son de instantes distintos.",
                "Transcripcion erronea de una de las cifras.",
                "La fuente devuelve un valor derivado.",
            ),
            minimal_test=(
                "Leer el contador de la MISMA fuente dos veces separadas 60 s y comparar; "
                "repetir con dos fuentes independientes."
            ),
            expected_if_true="El valor converge con el tiempo y coincide al repetir.",
            expected_if_false="El valor no converge aunque la fuente sea la misma.",
            result="no ejecutado (requiere fuente real autorizada)",
            limitations="Sin fuente real configurada no hay valor que comparar.",
            conclusion="No se puede distinguir retraso de error de transcripcion sin fuente real.",
            confidence="baja",
            state="bloqueado",
        ),
        Hypothesis(
            code="H2",
            layer="C",
            observation="La region declarada puede no coincidir con la devuelta (D03).",
            statement="Un UID puede resolverse en una region distinta a la declarada.",
            alternatives=(
                "El UID pertenece a otra region.",
                "El servidor usa una region por defecto.",
                "El codigo de region no es valido para ese proveedor.",
            ),
            minimal_test="Consultar el mismo UID con cada region candidata (BR/SAC/US/NA) y comparar identidad.",
            expected_if_true="La identidad o el contador cambian segun la region.",
            expected_if_false="La identidad es la misma con cualquier region.",
            result="no ejecutado (requiere fuente real autorizada)",
            limitations="Sin fuente real no se puede consultar ninguna region.",
            conclusion="La clasificacion D03 es correcta como discrepancia, pero la causa queda abierta.",
            confidence="baja",
            state="bloqueado",
        ),
        Hypothesis(
            code="H3",
            layer="D",
            observation="El backend distingue 'exito HTTP' de 'exito de aplicacion'.",
            statement="Nuestro backend no confunde un 2xx con una operacion lograda.",
            alternatives=("El backend trata el cuerpo y el estado por separado.",),
            minimal_test="Enviar un 2xx con app_error y comprobar que el resultado queda 'incierto'.",
            expected_if_true="El resultado no se marca como confirmado.",
            expected_if_false="El resultado se marca como confirmado con solo el 2xx.",
            result="reproducido en pruebas (ver test_m61 y M57/M58)",
            limitations="Prueba sobre nuestro codigo, no sobre un proveedor real.",
            conclusion="Defecto propio descartado en este punto: el backend separa ambos niveles.",
            confidence="alta",
            state="no_reproducido",
        ),
        Hypothesis(
            code="H4",
            layer="D",
            observation="Una tarea con efecto externo desconocido puede reintentarse por error.",
            statement="La cola reintenta una tarea 'incierta', duplicando un posible efecto.",
            alternatives=("La cola nunca reintenta 'incierta'.", "La cola reintenta cualquier fallo."),
            minimal_test="Marcar una tarea como incierta y llamar a recover(); comprobar que no se reencola.",
            expected_if_true="La tarea incierta vuelve a 'pendiente'.",
            expected_if_false="La tarea incierta permanece incierta.",
            result="reproducido en pruebas (test_m59_task_queue)",
            limitations="Prueba local de la cola.",
            conclusion="Comportamiento seguro confirmado: 'incierta' no se reintenta.",
            confidence="alta",
            state="no_reproducido",
        ),
        Hypothesis(
            code="H5",
            layer="B",
            observation="El trafico de la app es TLS/QUIC y opaco.",
            statement="El contenido de las conexiones puede inspeccionarse sin clave.",
            alternatives=("El contenido esta cifrado.", "Existe una via autorizada de inspeccion."),
            minimal_test="Analizar una captura y comprobar cuantas tramas son interpretables.",
            expected_if_true="Se leen nombres de dominio y contenido util.",
            expected_if_false="Solo se ven IP/puerto/volumen y el contenido queda opaco.",
            result="reproducido en pruebas: el laboratorio marca los flujos como cifrados",
            limitations="No se descifra TLS ni se hace bypass.",
            conclusion="Sin via autorizada, el contenido es opaco; el laboratorio lo declara.",
            confidence="alta",
            state="reproducido",
        ),
        Hypothesis(
            code="H6",
            layer="A",
            observation="Un proceso activo no implica sesion autenticada.",
            statement="Se puede inferir la sesion desde el estado del proceso.",
            alternatives=("El proceso corre sin sesion.", "La sesion no es observable sin leer datos internos."),
            minimal_test="Observar el proceso con el agente y comprobar que no afirma sesion.",
            expected_if_true="El agente deduce 'autenticado' del proceso.",
            expected_if_false="El agente mantiene proceso y sesion como hechos separados.",
            result="reproducido en pruebas (test_m60)",
            limitations="Prueba del agente, no del cliente real.",
            conclusion="El agente no infiere sesion; separa proceso, sesion y entrega.",
            confidence="alta",
            state="reproducido",
        ),
        Hypothesis(
            code="H7",
            layer="F",
            observation="No hay fuente real autorizada configurada.",
            statement="La falta de resultado se debe a la ausencia de autorizacion, no a un fallo tecnico.",
            alternatives=("Falta configuracion tecnica.", "Falta autorizacion de uso."),
            minimal_test="Ejecutar assess_readiness() y separar requisitos tecnicos de los de autorizacion.",
            expected_if_true="El bloqueo es de autorizacion (tercero).",
            expected_if_false="El bloqueo es solo tecnico y se resuelve con configuracion.",
            result="reproducido: el bloqueo es de AUTORIZACION (clave + referencia)",
            limitations="Ninguna: es una lectura de configuracion.",
            conclusion=(
                "La causa raiz externa es la falta de una fuente autorizada; ningun "
                "cambio de codigo la resuelve."
            ),
            confidence="alta",
            state="reproducido",
        ),
        Hypothesis(
            code="H8",
            layer="E",
            observation="Un fallo de red o de compatibilidad podria parecerse a un rechazo del servicio.",
            statement="Un error de red/entorno es lo mismo que un rechazo del servicio remoto.",
            alternatives=("Es un fallo local de red/permisos.", "Es un rechazo del servicio."),
            minimal_test="Distinguir el error por su origen (transporte local vs. respuesta del servicio).",
            expected_if_true="No se puede separar el origen del error.",
            expected_if_false="El error se clasifica por su origen sin mezclarlos.",
            result="reproducido en pruebas: el laboratorio separa transporte de aplicacion (D06/D07)",
            limitations="Sin servicio real, la prueba es sobre nuestro propio codigo.",
            conclusion="Nuestro codigo separa ambos origenes; no confunde entorno con rechazo.",
            confidence="media",
            state="no_reproducido",
        ),
    ]


# --------------------------------------------------------------------------- #
# Root-cause matrix (Fase 6)
# --------------------------------------------------------------------------- #
def root_cause_matrix() -> list[MatrixEntry]:
    """The eight categories, each with a state grounded in what we can show."""
    readiness = assess_readiness()
    entries: list[MatrixEntry] = []

    # 1. Our own defects
    entries.append(
        MatrixEntry(
            category="errores_propios",
            code="C1_COLA_INCIERTA",
            detail="La cola no reintenta tareas con efecto externo incierto.",
            state="no_reproducido",
            evidence="test_m59_task_queue: 'incierta' permanece incierta tras recover().",
            ours=True,
        )
    )
    entries.append(
        MatrixEntry(
            category="errores_propios",
            code="C2_HTTP_VS_APLICACION",
            detail="El backend separa exito de transporte de exito de aplicacion.",
            state="no_reproducido",
            evidence="test_m57/m58 + clasificador D06.",
            ours=True,
        )
    )

    # 2. Android / Termux limits
    entries.append(
        MatrixEntry(
            category="limites_android_termux",
            code="C3_CAPTURA_SIN_ROOT",
            detail="La captura sin root se limita al espacio de red de Termux.",
            state="evidencia_parcial",
            evidence="Documentado en el README de Termux; no se probo en un dispositivo real.",
        )
    )
    entries.append(
        MatrixEntry(
            category="limites_android_termux",
            code="C4_PS_OCULTA_PROCESOS",
            detail="'ps -A' puede ocultar procesos ajenos en Android moderno.",
            state="evidencia_parcial",
            evidence="El agente reporta 'no disponible' en vez de adivinar (M59/M60).",
        )
    )

    # 3. Encryption
    entries.append(
        MatrixEntry(
            category="cifrado_observacion",
            code="C5_TLS_OPACO",
            detail="El contenido TLS/QUIC es opaco sin via autorizada.",
            state="reproducido",
            evidence="test_m60_traffic_lab: flujos cifrados contados y declarados.",
        )
    )

    # 4. Identity / region / counter
    entries.append(
        MatrixEntry(
            category="discrepancias_identidad",
            code="C6_REGION_CONTADOR",
            detail="Regiones y contadores no verificables sin fuente real.",
            state="bloqueado",
            evidence="assess_readiness(): sin fuente real, no hay lectura que comparar.",
        )
    )

    # 5. Network failures
    entries.append(
        MatrixEntry(
            category="fallos_de_red",
            code="C7_TRANSPORTE_VS_SERVICIO",
            detail="Los errores de transporte se separan de los del servicio.",
            state="no_reproducido",
            evidence="Clasificador D06/D07; sin servicio real no hay caso vivo.",
        )
    )

    # 6. No authorized read source
    entries.append(
        MatrixEntry(
            category="falta_fuente_lectura",
            code="C8_LECTURA",
            detail="No hay fuente autorizada de LECTURA del contador.",
            state="bloqueado",
            evidence=f"readiness.blocking_reason: {readiness.blocking_reason[:80]}",
        )
    )

    # 7. No authorized write interface
    entries.append(
        MatrixEntry(
            category="falta_interfaz_escritura",
            code="C9_ESCRITURA",
            detail="No hay interfaz autorizada de ESCRITURA (envio).",
            state="bloqueado",
            evidence="dispatch_allowed() es falso por falta de autorizacion (M58).",
        )
    )

    # 8. Undemonstrated hypotheses
    for h in hypotheses():
        if h.state in ("bloqueado", "desconocido", "evidencia_parcial"):
            entries.append(
                MatrixEntry(
                    category="hipotesis_no_demostradas",
                    code=h.code,
                    detail=h.statement,
                    state=h.state,
                    evidence=h.result,
                )
            )

    return entries


def build_report() -> dict:
    """The full investigation report, ready to serialise."""
    readiness = assess_readiness()
    entries = root_cause_matrix()
    by_state: dict[str, int] = {}
    for e in entries:
        by_state[e.state] = by_state.get(e.state, 0) + 1
    return {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "layers": LAYERS,
        "hypotheses": [h.to_dict() for h in hypotheses()],
        "matrix": [e.to_dict() for e in entries],
        "matrix_by_state": by_state,
        "invariants": {
            "dry_run": settings.dry_run,
            "active_provider": settings.active_provider,
            "provider_base_url_set": bool(settings.provider_base_url),
            "provider_dispatch_path_set": bool(settings.provider_dispatch_path),
            "profile_api_base_url_set": bool(settings.profile_api_base_url),
        },
        "readiness": readiness.to_dict(),
        "conclusion": (
            "La evidencia sostiene que los defectos propios probados estan descartados "
            "(cola incierta, HTTP vs aplicacion, separacion de hechos). Lo que queda es "
            "un bloqueo EXTERNO: falta una fuente autorizada de lectura y escritura. "
            "Sin ella no se puede identificar una causa remota ni demostrar likes."
        ),
    }


def render_markdown(report: dict) -> str:
    lines = ["# M61 — Informe de causa raiz", ""]
    lines.append(f"- Generado: {report['generated_at']}")
    inv = report["invariants"]
    lines.append(
        f"- Invariantes: dry_run={inv['dry_run']}, provider={inv['active_provider']}, "
        f"urls_reales_configuradas={inv['provider_base_url_set'] or inv['profile_api_base_url_set']}"
    )
    lines.append("")
    lines.append("## Hipotesis")
    for h in report["hypotheses"]:
        lines.append(f"### {h['code']} ({h['layer']}) — {h['state']}")
        lines.append(f"- Observacion: {h['observation']}")
        lines.append(f"- Hipotesis: {h['statement']}")
        lines.append(f"- Prueba minima: {h['minimal_test']}")
        lines.append(f"- Resultado: {h['result']}")
        lines.append(f"- Conclusion: {h['conclusion']} (confianza {h['confidence']})")
        lines.append("")
    lines.append("## Matriz de causa raiz")
    lines.append("| Categoria | Codigo | Estado | Propio |")
    lines.append("|---|---|---|---|")
    for e in report["matrix"]:
        lines.append(f"| {e['category']} | {e['code']} | {e['state']} | {'si' if e['ours'] else 'no'} |")
    lines.append("")
    lines.append("## Conclusion")
    lines.append(report["conclusion"])
    lines.append("")
    return "\n".join(lines)


def classify_current() -> list[dict]:
    """Classify the current, real context of this project (no invented values)."""
    readiness = assess_readiness()
    ctx = DiscrepancyContext(
        real_source_configured=readiness.ready_for_real_dispatch,
        declared_region=None,
        returned_region=None,
    )
    return [d.to_dict() for d in classify(ctx)]


__all__ = [
    "CATEGORIES",
    "LAYERS",
    "STATES",
    "Hypothesis",
    "MatrixEntry",
    "build_report",
    "classify_current",
    "hypotheses",
    "render_markdown",
    "root_cause_matrix",
]
