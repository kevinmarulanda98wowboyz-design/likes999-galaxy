"""M61 — Discrepancy classifier.

One place that names the *kind* of a discrepancy, keeps different causes apart,
and refuses to pick a cause the evidence cannot distinguish.

Each finding carries: a code, a kind, a technical severity, the evidence it was
built from, the alternative explanations that remain open, a confidence level,
and the next test that would separate those alternatives.

This module **decides nothing about Free Fire**. It only organises what we
observed in our own modules and in the operator's declared actions. A cause is
never asserted; it is listed as an alternative until a test rules the others out.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.profile_anomalies import Severity

#: The twelve discrepancy kinds this classifier keeps apart.
KINDS = (
    "contador_visual_difiere",
    "lectura_posiblemente_antigua",
    "region_declarada_distinta",
    "uid_identidad_inconsistente",
    "lectura_independiente_vs_derivada",
    "http_ok_con_error_aplicacion",
    "timeout_resultado_incierto",
    "proceso_activo_sin_sesion",
    "evento_ui_sin_cambio_contador",
    "conexion_sin_atribucion",
    "fuente_real_no_configurada",
    "inconcluso_por_falta_evidencia",
)

#: Confidence vocabulary. Never "confirmado": a discrepancy is never a fact about
#: the remote side, only about what our evidence can support.
CONFIDENCES = ("alta", "media", "baja")


@dataclass(frozen=True)
class Discrepancy:
    """One classified discrepancy, with its open alternatives."""

    code: str
    kind: str
    severity: Severity
    title: str
    rule: str
    evidence: dict = field(default_factory=dict)
    alternatives: tuple[str, ...] = ()
    confidence: str = "baja"
    next_test: str = ""

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "kind": self.kind,
            "severity": self.severity.value,
            "title": self.title,
            "rule": self.rule,
            "evidence": self.evidence,
            "alternatives": list(self.alternatives),
            "confidence": self.confidence,
            "next_test": self.next_test,
        }


@dataclass
class DiscrepancyContext:
    """Everything the classifier may look at. All fields are optional.

    ``None`` means "not measured": the classifier stays silent rather than
    guessing. This is deliberate — an absent fact must not become a finding.
    """

    # contador / lecturas
    visual_likes: int | None = None
    reading_likes: int | None = None
    reading_age_seconds: float | None = None
    stale_after_seconds: float = 900.0
    reading_provenance: str | None = None       # real | cache | sample | sandbox | manual
    reading_source_key: str | None = None
    independent_reading: bool | None = None     # is this a second, independent read?

    # identidad / region
    declared_region: str | None = None
    returned_region: str | None = None
    requested_uid: str | None = None
    returned_uid: str | None = None

    # transporte
    http_status: int | None = None
    app_error: str | None = None
    outcome_uncertain: bool | None = None

    # cliente / dispositivo
    process_running: bool | None = None
    session_evidence: bool | None = None
    ui_event: bool | None = None
    counter_changed: bool | None = None

    # red
    connection_attributed: bool | None = None

    # fuente / evidencia
    real_source_configured: bool | None = None
    usable_evidence_count: int | None = None


def _blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


# --------------------------------------------------------------------------- #
# Individual detectors (pure functions: context -> list[Discrepancy])
# --------------------------------------------------------------------------- #
def detect_counter_mismatch(ctx: DiscrepancyContext) -> list[Discrepancy]:
    """A visual counter differs from a later reading."""
    if ctx.visual_likes is None or ctx.reading_likes is None:
        return []
    if ctx.visual_likes == ctx.reading_likes:
        return []
    return [
        Discrepancy(
            code="D01_CONTADOR_VISUAL_DIFIERE",
            kind="contador_visual_difiere",
            severity=Severity.MEDIA,
            title="El contador visual no coincide con la lectura posterior",
            rule="visual_likes != reading_likes",
            evidence={"visual_likes": ctx.visual_likes, "reading_likes": ctx.reading_likes},
            alternatives=(
                "Retraso de propagacion entre lo mostrado y la fuente.",
                "La lectura es de un instante distinto al de la captura visual.",
                "Una de las dos cifras se transcribio mal.",
                "La fuente devolvio un valor derivado (redondeo, cache parcial).",
            ),
            confidence="baja",
            next_test=(
                "Repetir lectura y captura visual en el mismo minuto, con la misma "
                "fuente, y registrar ambas con timestamp."
            ),
        )
    ]


def detect_stale_reading(ctx: DiscrepancyContext) -> list[Discrepancy]:
    """A reading that may be older than it looks (cache or long delay)."""
    old_by_age = (
        ctx.reading_age_seconds is not None
        and ctx.reading_age_seconds > ctx.stale_after_seconds
    )
    cached = ctx.reading_provenance == "cache"
    if not (old_by_age or cached):
        return []
    reasons = []
    if old_by_age:
        reasons.append(f"antiguedad {ctx.reading_age_seconds:.0f}s > {ctx.stale_after_seconds:.0f}s")
    if cached:
        reasons.append("procedencia 'cache'")
    return [
        Discrepancy(
            code="D02_LECTURA_POSIBLEMENTE_ANTIGUA",
            kind="lectura_posiblemente_antigua",
            severity=Severity.MEDIA,
            title="La lectura puede ser mas antigua de lo que aparenta",
            rule="age > stale_after or provenance == cache",
            evidence={
                "reading_age_seconds": ctx.reading_age_seconds,
                "stale_after_seconds": ctx.stale_after_seconds,
                "provenance": ctx.reading_provenance,
                "reasons": reasons,
            },
            alternatives=(
                "La fuente sirve una copia en cache.",
                "El valor es correcto pero se obtuvo hace tiempo.",
            ),
            confidence="media" if cached else "baja",
            next_test="Forzar una lectura fresca de la misma fuente e identidad y comparar.",
        )
    ]


def detect_region_mismatch(ctx: DiscrepancyContext) -> list[Discrepancy]:
    """Declared region differs from the region the source returned."""
    if _blank(ctx.declared_region) or _blank(ctx.returned_region):
        return []
    if str(ctx.declared_region).strip().upper() == str(ctx.returned_region).strip().upper():
        return []
    return [
        Discrepancy(
            code="D03_REGION_DECLARADA_DISTINTA",
            kind="region_declarada_distinta",
            severity=Severity.ALTA,
            title="La region declarada no coincide con la devuelta",
            rule="declared_region != returned_region",
            evidence={"declared_region": ctx.declared_region, "returned_region": ctx.returned_region},
            alternatives=(
                "El UID pertenece a otra region que la asumida.",
                "El servidor redirige a una region por defecto.",
                "El codigo de region declarado no es valido para ese proveedor.",
            ),
            confidence="media",
            next_test="Consultar el mismo UID con cada region candidata y comparar identidad y contador.",
        )
    ]


def detect_identity_mismatch(ctx: DiscrepancyContext) -> list[Discrepancy]:
    """The UID we asked for is not the UID the source returned."""
    if _blank(ctx.requested_uid) or _blank(ctx.returned_uid):
        return []
    if str(ctx.requested_uid).strip() == str(ctx.returned_uid).strip():
        return []
    return [
        Discrepancy(
            code="D04_UID_IDENTIDAD_INCONSISTENTE",
            kind="uid_identidad_inconsistente",
            severity=Severity.ALTA,
            title="El UID devuelto no es el UID solicitado",
            rule="requested_uid != returned_uid",
            evidence={"requested_uid": ctx.requested_uid, "returned_uid": ctx.returned_uid},
            alternatives=(
                "La fuente resolvio el UID a otro registro (alias, region equivocada).",
                "La respuesta es de otra consulta (desalineacion de peticion/respuesta).",
                "Error de transcripcion del UID.",
            ),
            confidence="media",
            next_test="Repetir la misma peticion y comprobar que el UID devuelto es estable.",
        )
    ]


def detect_derived_vs_independent(ctx: DiscrepancyContext) -> list[Discrepancy]:
    """A value presented as a measurement that is really derived or unverified."""
    if ctx.independent_reading is None:
        return []
    if ctx.independent_reading:
        return []
    return [
        Discrepancy(
            code="D05_LECTURA_DERIVADA",
            kind="lectura_independiente_vs_derivada",
            severity=Severity.MEDIA,
            title="El dato no proviene de una lectura independiente",
            rule="independent_reading is False",
            evidence={"independent_reading": ctx.independent_reading, "source_key": ctx.reading_source_key},
            alternatives=(
                "El valor se derivo de otra lectura en vez de medirse.",
                "Solo hay una fuente, asi que no es verificable de forma cruzada.",
            ),
            confidence="media",
            next_test="Obtener una segunda lectura de una fuente distinta y comparar.",
        )
    ]


def detect_http_ok_app_error(ctx: DiscrepancyContext) -> list[Discrepancy]:
    """HTTP success that carries an application-level error."""
    if ctx.http_status is None or not (200 <= ctx.http_status < 300):
        return []
    if _blank(ctx.app_error):
        return []
    return [
        Discrepancy(
            code="D06_HTTP_OK_CON_ERROR_APLICACION",
            kind="http_ok_con_error_aplicacion",
            severity=Severity.ALTA,
            title="Respuesta HTTP correcta con error de aplicacion",
            rule="2xx and app_error present",
            evidence={"http_status": ctx.http_status, "app_error": ctx.app_error},
            alternatives=(
                "El servicio usa el cuerpo para senalar errores logicos.",
                "El error es del negocio (limite, cuenta, region), no del transporte.",
            ),
            confidence="alta",
            next_test="Registrar el cuerpo completo (redactado) y tratar 'success' del cuerpo, no el codigo HTTP.",
        )
    ]


def detect_uncertain_outcome(ctx: DiscrepancyContext) -> list[Discrepancy]:
    """A timeout or an external result we cannot know."""
    if ctx.outcome_uncertain is not True:
        return []
    return [
        Discrepancy(
            code="D07_RESULTADO_INCIERTO",
            kind="timeout_resultado_incierto",
            severity=Severity.ALTA,
            title="El resultado externo es incierto",
            rule="outcome_uncertain is True",
            evidence={"outcome_uncertain": True, "http_status": ctx.http_status},
            alternatives=(
                "La operacion pudo completarse en el servidor aunque no vimos la respuesta.",
                "La operacion no llego a ejecutarse.",
            ),
            confidence="baja",
            next_test=(
                "No reintentar a ciegas: leer el contador de una fuente independiente "
                "antes de cualquier nuevo intento."
            ),
        )
    ]


def detect_process_without_session(ctx: DiscrepancyContext) -> list[Discrepancy]:
    """A running process is not proof of an authenticated session."""
    if ctx.process_running is not True or ctx.session_evidence is not False:
        return []
    return [
        Discrepancy(
            code="D08_PROCESO_SIN_SESION",
            kind="proceso_activo_sin_sesion",
            severity=Severity.BAJA,
            title="Proceso activo sin evidencia de sesion",
            rule="process_running and not session_evidence",
            evidence={"process_running": True, "session_evidence": False},
            alternatives=(
                "La app esta abierta pero sin sesion iniciada.",
                "La sesion existe pero no es observable sin leer datos internos (que no hacemos).",
            ),
            confidence="media",
            next_test="Pedir al operador que confirme visualmente la sesion; no inferirla del proceso.",
        )
    ]


def detect_ui_without_counter_change(ctx: DiscrepancyContext) -> list[Discrepancy]:
    """A UI event was declared, but the counter did not move."""
    if ctx.ui_event is not True or ctx.counter_changed is not False:
        return []
    return [
        Discrepancy(
            code="D09_EVENTO_UI_SIN_CAMBIO",
            kind="evento_ui_sin_cambio_contador",
            severity=Severity.MEDIA,
            title="Evento de interfaz declarado sin cambio de contador",
            rule="ui_event and not counter_changed",
            evidence={"ui_event": True, "counter_changed": False},
            alternatives=(
                "El evento fue declarado por el usuario, no observado de forma independiente.",
                "El cambio no se reflejo en la fuente consultada (o tarda).",
                "El evento no produjo ningun efecto externo.",
            ),
            confidence="baja",
            next_test=(
                "Repetir con marca temporal y lectura de contador antes/despues de una "
                "fuente independiente, y comprobar si el cambio aparece con retraso."
            ),
        )
    ]


def detect_unattributed_connection(ctx: DiscrepancyContext) -> list[Discrepancy]:
    """A network connection seen, but not attributable to a specific action."""
    if ctx.connection_attributed is not False:
        return []
    return [
        Discrepancy(
            code="D10_CONEXION_SIN_ATRIBUCION",
            kind="conexion_sin_atribucion",
            severity=Severity.BAJA,
            title="Conexion de red sin atribucion demostrada",
            rule="connection_attributed is False",
            evidence={"connection_attributed": False},
            alternatives=(
                "La conexion es de otra app o del sistema.",
                "Es de la app, pero no de la accion declarada (ruido de fondo).",
                "El contenido esta cifrado y no permite atribucion.",
            ),
            confidence="media",
            next_test="Repetir control y accion y comprobar si la conexion solo aparece en la accion.",
        )
    ]


def detect_real_source_missing(ctx: DiscrepancyContext) -> list[Discrepancy]:
    """No authorized real source is configured: nothing could be measured."""
    if ctx.real_source_configured is not False:
        return []
    return [
        Discrepancy(
            code="D11_FUENTE_REAL_NO_CONFIGURADA",
            kind="fuente_real_no_configurada",
            severity=Severity.CRITICA,
            title="No hay fuente real autorizada configurada",
            rule="real_source_configured is False",
            evidence={"real_source_configured": False},
            alternatives=(
                "Falta configuracion tecnica (URL/clave de un proveedor autorizado).",
                "Falta la autorizacion de uso del proveedor.",
            ),
            confidence="alta",
            next_test="Completar la preparacion de integracion (M58) antes de cualquier medicion real.",
        )
    ]


def detect_inconclusive_evidence(ctx: DiscrepancyContext) -> list[Discrepancy]:
    """Too little usable evidence to conclude anything."""
    if ctx.usable_evidence_count is None or ctx.usable_evidence_count >= 2:
        return []
    return [
        Discrepancy(
            code="D12_INCONCLUSO_FALTA_EVIDENCIA",
            kind="inconcluso_por_falta_de_evidencia",
            severity=Severity.INFO,
            title="Resultado inconcluso por falta de evidencia",
            rule="usable_evidence_count < 2",
            evidence={"usable_evidence_count": ctx.usable_evidence_count},
            alternatives=(
                "Solo se dispone de una lectura (no hay linea base y cierre).",
                "Las lecturas disponibles no son utilizables (error, sin dato, no consultado).",
            ),
            confidence="alta",
            next_test="Registrar al menos una lectura de linea base y una de cierre de la misma fuente.",
        )
    ]


#: Order matters only for stable reporting; each detector is independent.
_DETECTORS = (
    detect_counter_mismatch,
    detect_stale_reading,
    detect_region_mismatch,
    detect_identity_mismatch,
    detect_derived_vs_independent,
    detect_http_ok_app_error,
    detect_uncertain_outcome,
    detect_process_without_session,
    detect_ui_without_counter_change,
    detect_unattributed_connection,
    detect_real_source_missing,
    detect_inconclusive_evidence,
)


def classify(ctx: DiscrepancyContext) -> list[Discrepancy]:
    """Run every detector and return the discrepancies it can justify.

    Detectors are independent: one cannot suppress another, so two different
    causes stay visible side by side instead of being merged into one.
    """
    found: list[Discrepancy] = []
    for detector in _DETECTORS:
        found.extend(detector(ctx))
    return found


def summarize(discrepancies: list[Discrepancy]) -> dict:
    """A compact, honest summary: counts by kind, severity and confidence."""
    by_kind: dict[str, int] = {}
    by_severity: dict[str, int] = {}
    by_confidence: dict[str, int] = {}
    for d in discrepancies:
        by_kind[d.kind] = by_kind.get(d.kind, 0) + 1
        by_severity[d.severity.value] = by_severity.get(d.severity.value, 0) + 1
        by_confidence[d.confidence] = by_confidence.get(d.confidence, 0) + 1
    return {
        "total": len(discrepancies),
        "by_kind": by_kind,
        "by_severity": by_severity,
        "by_confidence": by_confidence,
        "note": (
            "Una discrepancia describe lo que NUESTRA evidencia puede sostener, no "
            "una causa remota. Las alternativas siguen abiertas hasta una prueba."
        ),
    }


__all__ = [
    "CONFIDENCES",
    "KINDS",
    "Discrepancy",
    "DiscrepancyContext",
    "classify",
    "summarize",
]
