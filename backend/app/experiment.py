"""Controlled experiment engine (M54).

A reproducible method to test what a Hyperlikes bot *claims* against what an
independent profile read *measures*, for one's own account.

The engine keeps three things strictly apart
--------------------------------------------
1. **The provider message** — the raw card text, stored verbatim (redacted) with
   its SHA-256. It is what the bot said.
2. **The declared values** — the numbers parsed out of that card. They are the
   bot's *claim*, never a measurement.
3. **The independent readings** — counter values read from a real, authorized
   profile source before and after. Only these can move the state past
   ``EVENTO_RECIBIDO``.

The central forensic rule
-------------------------
When a card's "after" equals its "before" plus its "sent", the after was
*derivable by arithmetic* and is **not** a second counter read. The engine marks
that explicitly (``after_is_derived``) and refuses to let it count as a change.

States are explicit and never over-claimed
------------------------------------------
``PREPARADO`` → ``OBSERVANDO`` → ``EVENTO_RECIBIDO`` → one of
``CAMBIO_OBSERVADO`` / ``DISCREPANCIA`` / ``INCONCLUSO``. The engine never emits
a "confirmed" state: the strongest honest outcome from one event plus two
readings is an observed change with a temporal correlation, not proof.

Nothing here performs network I/O, dispatch, or account creation.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import Enum

from .discord_events import DiscordEvent, DiscordEventProvenance, check_arithmetic
from .profile_anomalies import Anomaly, Severity
from .profile_readings import Reading, ReadingStatus


class ExperimentState(str, Enum):
    """The explicit state of a single controlled experiment."""

    #: Built; no baseline read yet.
    PREPARADO = "PREPARADO"
    #: A baseline reading exists; the window is open.
    OBSERVANDO = "OBSERVANDO"
    #: A provider message was recorded; still waiting for the closing read.
    EVENTO_RECIBIDO = "EVENTO_RECIBIDO"
    #: The measured counter moved between baseline and closing read.
    CAMBIO_OBSERVADO = "CAMBIO_OBSERVADO"
    #: The claim and the measurement disagree (or the claim is unfounded).
    DISCREPANCIA = "DISCREPANCIA"
    #: The claim said something was sent, but the counter did not move at all.
    SIN_CAMBIO = "SIN_CAMBIO"
    #: Not enough usable, real data to say anything.
    INCONCLUSO = "INCONCLUSO"
    #: No real, authorized read source is configured. Distinct from INCONCLUSO:
    #: the experiment never had a chance to measure.
    FUENTE_NO_CONFIGURADA = "FUENTE_NO_CONFIGURADA"


#: States that end an experiment.
TERMINAL_STATES = frozenset(
    {
        ExperimentState.CAMBIO_OBSERVADO,
        ExperimentState.DISCREPANCIA,
        ExperimentState.SIN_CAMBIO,
        ExperimentState.INCONCLUSO,
        ExperimentState.FUENTE_NO_CONFIGURADA,
    }
)


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso(when: dt.datetime) -> str:
    return when.astimezone(dt.timezone.utc).isoformat()


@dataclass(frozen=True)
class ExperimentStep:
    """One timestamped step of the experiment, in order."""

    kind: str
    at: str
    detail: str
    payload: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "at": self.at, "detail": self.detail, "payload": self.payload}


@dataclass(frozen=True)
class ExperimentReport:
    """The result of one experiment: state, evidence, and what it does not prove."""

    experiment_id: str
    uid: str
    region: str
    state: ExperimentState
    verdict: str
    labels: tuple[str, ...]
    steps: tuple[ExperimentStep, ...]
    #: The provider message (verbatim, redacted) and its digest.
    provider_message: str
    provider_message_sha256: str
    #: Declared values from the card.
    declared_before: int | None
    declared_added: int | None
    declared_after: int | None
    after_is_derived: bool | None
    #: Independent readings.
    measured_before: int | None
    measured_after: int | None
    measured_delta: int | None
    baseline_at: str
    closing_at: str
    anomalies: tuple[Anomaly, ...]
    limitations: tuple[str, ...]
    honesty: dict

    def to_dict(self) -> dict:
        return {
            "experiment_id": self.experiment_id,
            "uid": self.uid,
            "region": self.region,
            "state": self.state.value,
            "verdict": self.verdict,
            "labels": list(self.labels),
            "steps": [s.to_dict() for s in self.steps],
            "provider_message": self.provider_message,
            "provider_message_sha256": self.provider_message_sha256,
            "declared_before": self.declared_before,
            "declared_added": self.declared_added,
            "declared_after": self.declared_after,
            "after_is_derived": self.after_is_derived,
            "measured_before": self.measured_before,
            "measured_after": self.measured_after,
            "measured_delta": self.measured_delta,
            "baseline_at": self.baseline_at,
            "closing_at": self.closing_at,
            "anomalies": [a.to_dict() for a in self.anomalies],
            "limitations": list(self.limitations),
            "honesty": self.honesty,
        }


# --------------------------------------------------------------------------- #
# Anomalies specific to the experiment
# --------------------------------------------------------------------------- #
def detect_experiment_anomalies(
    readings: list[Reading],
    *,
    source_is_real: bool,
) -> list[Anomaly]:
    """Data-quality findings that would make a result unsafe to trust.

    Covers the cases the mission calls out: stale readings, duplicates,
    inconsistent counters, provider errors, and ambiguous identity.
    """
    found: list[Anomaly] = []
    usable = [r for r in readings if r.is_usable and r.likes is not None]

    if not source_is_real:
        found.append(
            Anomaly(
                code="A50_SOURCE_NOT_REAL",
                severity=Severity.ALTA,
                title="La fuente de lectura no es real",
                rule="not source_is_real",
                detail=(
                    "Las lecturas provienen de una fuente simulada o de "
                    "laboratorio. No pueden sostener ninguna conclusion sobre "
                    "una cuenta real."
                ),
                evidence={"source_is_real": source_is_real},
                steps=("Configurar una fuente de perfil autorizada antes de concluir.",),
            )
        )

    stale = [r for r in readings if r.stale]
    if stale:
        found.append(
            Anomaly(
                code="A51_STALE_READINGS",
                severity=Severity.MEDIA,
                title="Hay lecturas atrasadas",
                rule="any(reading.stale)",
                detail=(
                    f"{len(stale)} lectura(s) superan la antiguedad maxima; un "
                    "contador viejo puede leerse como si fuera actual."
                ),
                evidence={"stale_count": len(stale)},
                steps=("Repetir la lectura y usar la mas reciente.",),
            )
        )

    errors = [r for r in readings if r.status in (ReadingStatus.ERROR, ReadingStatus.NO_CONSULTADO)]
    if errors:
        found.append(
            Anomaly(
                code="A52_PROVIDER_ERRORS",
                severity=Severity.MEDIA,
                title="La fuente reporto errores",
                rule="any(status in {error, no_consultado})",
                detail=f"{len(errors)} lectura(s) no llegaron a buen termino.",
                evidence={"error_count": len(errors), "codes": sorted({r.error_code for r in errors})},
                steps=("Revisar el codigo de error antes de reintentar.",),
            )
        )

    ambiguous = [r for r in readings if r.inconsistent]
    if ambiguous:
        found.append(
            Anomaly(
                code="A53_AMBIGUOUS_IDENTITY",
                severity=Severity.ALTA,
                title="Identidad ambigua en alguna lectura",
                rule="any(reading.inconsistent)",
                detail=(
                    "Alguna lectura no confirma que el perfil pertenezca al UID "
                    "objetivo; no se puede atribuir el contador."
                ),
                evidence={"inconsistent_count": len(ambiguous)},
                steps=("Verificar el UID y la region de la fuente.",),
            )
        )

    # Duplicates: two usable readings at the same counter value with no time
    # gap of interest. A repeated value is fine (a counter can be static), but a
    # *duplicated record* (same observed_at) is a data bug, not a measurement.
    seen: set[str] = set()
    duplicates = 0
    for r in usable:
        key = _iso(r.observed_at)
        if key in seen:
            duplicates += 1
        seen.add(key)
    if duplicates:
        found.append(
            Anomaly(
                code="A54_DUPLICATE_READINGS",
                severity=Severity.MEDIA,
                title="Lecturas duplicadas",
                rule="two readings share observed_at",
                detail=f"{duplicates} lectura(s) comparten instante de observacion.",
                evidence={"duplicate_count": duplicates},
                steps=("Deduplicar por instante de observacion.",),
            )
        )

    # Inconsistent counters: a decrease between ordered readings.
    if len(usable) >= 2:
        ordered = sorted(usable, key=lambda r: r.observed_at)
        for prev, cur in zip(ordered, ordered[1:]):
            if prev.likes is not None and cur.likes is not None and cur.likes < prev.likes:
                found.append(
                    Anomaly(
                        code="A55_COUNTER_DECREASE",
                        severity=Severity.MEDIA,
                        title="El contador disminuyo",
                        rule="later.likes < earlier.likes",
                        detail=(
                            f"De {prev.likes} a {cur.likes}. Un contador de likes "
                            "no deberia bajar; puede ser una fuente distinta o un "
                            "dato corrupto."
                        ),
                        evidence={"from": prev.likes, "to": cur.likes},
                        steps=("Comprobar que ambas lecturas son del mismo perfil.",),
                    )
                )
                break

    return found


# --------------------------------------------------------------------------- #
# The engine
# --------------------------------------------------------------------------- #
class ExperimentEngine:
    """Drive one controlled experiment through explicit states.

    Usage::

        eng = ExperimentEngine(uid="...", region="BR", source_is_real=True)
        eng.begin()                       # PREPARADO -> OBSERVANDO
        eng.add_reading(baseline)         # baseline counter
        eng.add_event(event)              # OBSERVANDO -> EVENTO_RECIBIDO
        eng.add_reading(closing)          # closing counter
        report = eng.finalize()           # CAMBIO_OBSERVADO / DISCREPANCIA / INCONCLUSO
    """

    def __init__(
        self,
        *,
        uid: str,
        region: str = "",
        source_is_real: bool,
        experiment_id: str = "",
    ) -> None:
        self.uid = uid
        self.region = region
        self.source_is_real = source_is_real
        self.experiment_id = experiment_id or f"exp-{_utcnow().strftime('%Y%m%dT%H%M%S%f')}"
        self._steps: list[ExperimentStep] = []
        self._readings: list[Reading] = []
        self._event: DiscordEvent | None = None
        self._baseline_at = ""
        self._closing_at = ""
        self._begun = False
        self._final: ExperimentReport | None = None

    # ------------------------------------------------------------------ #
    # Building
    # ------------------------------------------------------------------ #
    def _record(self, kind: str, detail: str, payload: dict | None = None) -> None:
        self._steps.append(
            ExperimentStep(kind=kind, at=_iso(_utcnow()), detail=detail, payload=payload or {})
        )

    def begin(self, *, at: dt.datetime | None = None) -> str:
        """Open the experiment. Moves ``PREPARADO`` → ``OBSERVANDO``."""
        if self._begun:
            raise ValueError("el experimento ya se inicio")
        self._begun = True
        self._baseline_at = _iso(at or _utcnow())
        self._record("begin", "Ventana abierta; se espera la lectura base.", {"state": "OBSERVANDO"})
        return self._baseline_at

    def add_reading(self, reading: Reading, *, role: str = "auto") -> None:
        """Add an independent counter reading (baseline or closing)."""
        if not self._begun:
            raise ValueError("inicia el experimento con begin() antes de leer")
        self._readings.append(reading)
        self._record(
            "reading",
            f"Lectura independiente ({role}): {reading.likes}",
            {
                "likes": reading.likes,
                "status": reading.status.value,
                "provenance": reading.provenance.value,
                "is_real": reading.is_real,
                "observed_at": _iso(reading.observed_at),
                "role": role,
            },
        )

    def add_event(self, event: DiscordEvent) -> None:
        """Record the provider message. Moves ``OBSERVANDO`` → ``EVENTO_RECIBIDO``."""
        if not self._begun:
            raise ValueError("inicia el experimento con begin() antes del evento")
        self._event = event
        self._record(
            "event",
            "Mensaje del proveedor registrado.",
            {
                "provenance": event.provenance.value,
                "sha256": event.source_sha256,
                "declared_before": event.fields.likes_before,
                "declared_added": event.fields.likes_added,
                "declared_after": event.fields.likes_after,
            },
        )

    def close(self, *, at: dt.datetime | None = None) -> str:
        """Close the window after the closing read."""
        self._closing_at = _iso(at or _utcnow())
        self._record("close", "Ventana cerrada.", {})
        return self._closing_at

    # ------------------------------------------------------------------ #
    # State and result
    # ------------------------------------------------------------------ #
    @property
    def state(self) -> ExperimentState:
        """The current state, derived from what has actually been supplied."""
        if self._final is not None:
            return self._final.state
        if not self._begun:
            return ExperimentState.PREPARADO
        if self._event is not None:
            return ExperimentState.EVENTO_RECIBIDO
        if self._readings:
            return ExperimentState.OBSERVANDO
        return ExperimentState.PREPARADO

    def _usable_real(self) -> list[Reading]:
        return [r for r in self._readings if r.is_real and r.likes is not None]

    def finalize(self) -> ExperimentReport:
        """Compute the terminal state and build the exportable report."""
        anomalies = list(detect_experiment_anomalies(self._readings, source_is_real=self.source_is_real))
        declared_before = declared_added = declared_after = None
        after_is_derived: bool | None = None
        if self._event is not None:
            f = self._event.fields
            declared_before, declared_added, declared_after = (
                f.likes_before, f.likes_added, f.likes_after,
            )
            after_is_derived = check_arithmetic(f).derived_after

        labels: list[str] = []
        limitations: list[str] = []
        verdict = "sin_datos"

        # Independent, real readings, ordered by observation time.
        real = sorted(self._usable_real(), key=lambda r: r.observed_at)
        measured_before = measured_after = measured_delta = None

        if not self.source_is_real:
            state = ExperimentState.FUENTE_NO_CONFIGURADA
            labels.append("fuente_real_no_configurada")
            limitations.append(
                "No hay fuente de perfil real y autorizada. Las lecturas son "
                "simuladas o de laboratorio y no sostienen ninguna conclusion."
            )
        elif self._event is None:
            state = ExperimentState.INCONCLUSO
            labels.append("sin_evento")
            limitations.append("No se registro ningun mensaje del proveedor.")
        elif len(real) < 2:
            state = ExperimentState.INCONCLUSO
            labels.append("lecturas_insuficientes")
            limitations.append(
                "Se necesitan al menos dos lecturas reales (antes y despues) para "
                "comparar con lo declarado."
            )
        else:
            measured_before = real[0].likes
            measured_after = real[-1].likes
            measured_delta = measured_after - measured_before
            limitations.append("La correlacion temporal es proximidad en el tiempo, no causalidad.")

            # Ambiguous identity breaks attribution: if any reading used cannot
            # confirm it belongs to the target, the result is inconclusive.
            ambiguous = any(r.inconsistent for r in (real[0], real[-1]))
            if ambiguous:
                state = ExperimentState.INCONCLUSO
                labels.append("identidad_ambigua")
                limitations.append(
                    "Alguna lectura no confirma que el perfil sea del UID objetivo; "
                    "no se puede atribuir el contador."
                )
                return self._build_report(
                    state=state, verdict="inconcluso", labels=labels,
                    limitations=limitations, anomalies=anomalies,
                    declared_before=declared_before, declared_added=declared_added,
                    declared_after=declared_after, after_is_derived=after_is_derived,
                    measured_before=measured_before, measured_after=measured_after,
                    measured_delta=measured_delta,
                )

            if measured_delta != 0:
                labels.append("cambio_observado")

            state = ExperimentState.CAMBIO_OBSERVADO
            if declared_added is not None:
                if measured_delta == 0:
                    state = ExperimentState.SIN_CAMBIO
                    labels.append("declara_envio_sin_cambio_medido")
                    limitations.append(
                        "El contador medido no se movio aunque la tarjeta declara "
                        "un envio."
                    )
                elif measured_delta != declared_added:
                    claim_unfounded = True
                    state = ExperimentState.DISCREPANCIA
                    labels.append("discrepancia_contador_declarado")
                    limitations.append(
                        f"La tarjeta declara {declared_added} y el contador se movio "
                        f"{measured_delta}; la medicion manda."
                    )
                else:
                    labels.append("coincide_con_lo_declarado")

            if after_is_derived:
                labels.append("despues_derivado")
                limitations.append(
                    "El 'despues' de la tarjeta es ANTES + ENVIADOS, un valor "
                    "calculado; no es una segunda lectura del contador."
                )

            verdict = (
                "correlacion_temporal"
                if state is ExperimentState.CAMBIO_OBSERVADO
                else ("sin_cambio" if state is ExperimentState.SIN_CAMBIO else "discrepancia")
            )

        return self._build_report(
            state=state, verdict=verdict, labels=labels, limitations=limitations,
            anomalies=anomalies, declared_before=declared_before,
            declared_added=declared_added, declared_after=declared_after,
            after_is_derived=after_is_derived, measured_before=measured_before,
            measured_after=measured_after, measured_delta=measured_delta,
        )

    def _build_report(
        self,
        *,
        state: ExperimentState,
        verdict: str,
        labels: list[str],
        limitations: list[str],
        anomalies: list[Anomaly],
        declared_before: int | None,
        declared_added: int | None,
        declared_after: int | None,
        after_is_derived: bool | None,
        measured_before: int | None,
        measured_after: int | None,
        measured_delta: int | None,
    ) -> ExperimentReport:
        """Assemble the final report, always appending the honesty caveats."""
        if verdict == "sin_datos":
            verdict = state.value.lower()
        labels = list(labels)
        if "causalidad_no_demostrada" not in labels:
            labels.append("causalidad_no_demostrada")
        limitations = list(limitations)
        limitations.append(
            "Ninguna fuente independiente autorizada ha confirmado el resultado; "
            "un cambio observado no demuestra que el envio lo causara."
        )
        honesty = {
            "dispatch_performed": False,
            "source_is_real": self.source_is_real,
            "note": (
                "El motor solo compara una afirmacion con lecturas independientes. "
                "No envia nada y no declara una entrega."
            ),
        }
        report = ExperimentReport(
            experiment_id=self.experiment_id,
            uid=self.uid,
            region=self.region,
            state=state,
            verdict=verdict,
            labels=tuple(labels),
            steps=tuple(self._steps),
            provider_message=(self._event.source_excerpt if self._event else ""),
            provider_message_sha256=(self._event.source_sha256 if self._event else ""),
            declared_before=declared_before,
            declared_added=declared_added,
            declared_after=declared_after,
            after_is_derived=after_is_derived,
            measured_before=measured_before,
            measured_after=measured_after,
            measured_delta=measured_delta,
            baseline_at=self._baseline_at,
            closing_at=self._closing_at,
            anomalies=tuple(anomalies),
            limitations=tuple(limitations),
            honesty=honesty,
        )
        self._final = report
        return report


def render_experiment_markdown(report: ExperimentReport) -> str:
    """A readable, exportable report a human can open on a phone."""
    lines = [
        f"# Experimento controlado — {report.experiment_id}",
        "",
        f"- UID: `{report.uid}`",
        f"- Region: `{report.region}`",
        f"- Estado: **{report.state.value}**",
        f"- Veredicto: `{report.verdict}`",
        f"- Etiquetas: {', '.join(report.labels) or 'ninguna'}",
        f"- Ventana: `{report.baseline_at}` → `{report.closing_at}`",
        "",
        "## Mensaje del proveedor",
        "",
        f"- SHA-256: `{report.provider_message_sha256 or 'no registrado'}`",
        f"- Extracto: {report.provider_message or 'no registrado'}",
        "",
        "## Declarado por el proveedor (afirmacion)",
        "",
        f"- Antes: {report.declared_before}",
        f"- Enviados: {report.declared_added}",
        f"- Despues: {report.declared_after}",
        f"- Despues derivado (ANTES + ENVIADOS): {report.after_is_derived}",
        "",
        "## Medido de forma independiente",
        "",
        f"- Antes: {report.measured_before}",
        f"- Despues: {report.measured_after}",
        f"- Delta: {report.measured_delta}",
        "",
        "## Anomalias",
        "",
    ]
    if not report.anomalies:
        lines.append("Ninguna anomalia detectada.")
    else:
        for a in report.anomalies:
            hyp = " (hipotesis)" if a.hypothesis else ""
            lines.append(f"- **{a.code}** [{a.severity.value}]{hyp}: {a.title}")
    lines += ["", "## Limitaciones", ""]
    for lim in report.limitations:
        lines.append(f"- {lim}")
    lines += [
        "",
        "## Pasos (cronologia)",
        "",
    ]
    for step in report.steps:
        lines.append(f"- `{step.at}` **{step.kind}**: {step.detail}")
    lines += [
        "",
        "> Una suma aritmetica, una simulacion o un mensaje de Discord no prueban "
        "una entrega. Solo una lectura independiente del contador, antes y despues, "
        "y de una fuente real autorizada, aporta evidencia.",
        "",
    ]
    return "\n".join(lines)


__all__ = [
    "ExperimentEngine",
    "ExperimentReport",
    "ExperimentState",
    "ExperimentStep",
    "TERMINAL_STATES",
    "detect_experiment_anomalies",
    "render_experiment_markdown",
]
