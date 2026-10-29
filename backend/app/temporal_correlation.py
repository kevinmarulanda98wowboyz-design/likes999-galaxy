"""Temporal correlation engine for the profile observer (M52).

Given the readings a session captured, plus the moment the user marked the start
and the end of their own test, this module answers the *narrow* question an
observer can honestly answer: **did the counter move, when, and how close was
that movement to the marked window?** It does not answer "did *we* cause it",
because nothing in a read-only observation can.

The five labels the mission requires are computed as *separate* facts, never
collapsed into one another:

* ``CAMBIO_OBSERVADO``          — the counter differs between readings.
* ``CORRELACION_TEMPORAL``      — the change happened near the marked window.
* ``EVIDENCIA_DE_PROVEEDOR``    — a provider response with verifiable
  provenance exists for this operation.
* ``CONFIRMACION_INDEPENDIENTE``— an independent, authorized source confirms.
* ``CAUSALIDAD_NO_DEMOSTRADA``  — the change cannot be linked to any operation.

The primary verdict is the strongest claim the evidence supports, and it is
deliberately hard to reach: a movement near the window is ``CORRELACION_TEMPORAL``
and never ``EVIDENCIA_DE_PROVEEDOR``; only a validated provider acknowledgement
(and, for independent confirmation, a second independent source agreeing) can
raise the claim. ``near the window`` is a correlation, not a cause, and the
result says so in its limitations.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import Enum
from typing import Sequence

from .profile_readings import Reading, ReadingStatus

#: How close to the marked window a change must be to count as temporally
#: correlated. Deliberately generous; correlation is a weak claim.
DEFAULT_CORRELATION_WINDOW_SECONDS = 600

#: A gap between readings longer than this many times the expected interval is
#: recorded as an interval with no observations.
DEFAULT_GAP_FACTOR = 3.0


class TemporalVerdict(str, Enum):
    """The strongest claim the evidence supports. Never auto-elevated."""

    CAMBIO_OBSERVADO = "cambio_observado"
    CORRELACION_TEMPORAL = "correlacion_temporal"
    EVIDENCIA_DE_PROVEEDOR = "evidencia_de_proveedor"
    CONFIRMACION_INDEPENDIENTE = "confirmacion_independiente"
    CAUSALIDAD_NO_DEMOSTRADA = "causalidad_no_demostrada"
    #: Nothing to compare (no usable readings).
    SIN_DATOS = "sin_datos"


@dataclass(frozen=True)
class Correlation:
    """The temporal analysis of one observation session."""

    verdict: TemporalVerdict
    labels: tuple[str, ...]
    counter_initial: int | None
    counter_final: int | None
    net_delta: int | None
    intermediate_variations: tuple[tuple[str, int], ...] = ()
    first_increase_at: dt.datetime | None = None
    #: Seconds from MARK_END to the first increase. Negative means the increase
    #: was seen *before* the user marked the end.
    seconds_from_mark_end_to_first_increase: float | None = None
    #: Seconds from MARK_START to the first increase.
    seconds_from_mark_start_to_first_increase: float | None = None
    #: Seconds the counter kept moving (last change minus first change).
    seconds_to_stabilization: float | None = None
    #: Intervals where no reading could be obtained, as (from, to) ISO strings.
    gaps: tuple[tuple[str, str], ...] = ()
    readings_total: int = 0
    readings_valid: int = 0
    readings_repeated: int = 0
    readings_failed: int = 0
    readings_partial: int = 0
    #: Per-source first/last counters, when more than one source was used.
    source_deltas: tuple[tuple[str, int], ...] = ()
    confidence: str = "baja"
    limitations: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict.value,
            "labels": list(self.labels),
            "counter_initial": self.counter_initial,
            "counter_final": self.counter_final,
            "net_delta": self.net_delta,
            "intermediate_variations": [list(v) for v in self.intermediate_variations],
            "first_increase_at": self.first_increase_at.isoformat()
            if self.first_increase_at
            else None,
            "seconds_from_mark_end_to_first_increase": self.seconds_from_mark_end_to_first_increase,
            "seconds_from_mark_start_to_first_increase": self.seconds_from_mark_start_to_first_increase,
            "seconds_to_stabilization": self.seconds_to_stabilization,
            "gaps": [list(g) for g in self.gaps],
            "readings_total": self.readings_total,
            "readings_valid": self.readings_valid,
            "readings_repeated": self.readings_repeated,
            "readings_failed": self.readings_failed,
            "readings_partial": self.readings_partial,
            "source_deltas": [list(s) for s in self.source_deltas],
            "confidence": self.confidence,
            "limitations": list(self.limitations),
            "reasons": list(self.reasons),
        }


def _sorted_readings(readings: Sequence[Reading]) -> list[Reading]:
    return sorted(readings, key=lambda r: r.observed_at)


def _usable(readings: Sequence[Reading]) -> list[Reading]:
    return [r for r in readings if r.is_usable]


def correlate(
    readings: Sequence[Reading],
    *,
    mark_start: dt.datetime | None = None,
    mark_end: dt.datetime | None = None,
    provider_evidence_valid: bool = False,
    independent_source_confirms: bool = False,
    correlation_window_seconds: int = DEFAULT_CORRELATION_WINDOW_SECONDS,
    expected_interval_seconds: float | None = None,
    gap_factor: float = DEFAULT_GAP_FACTOR,
) -> Correlation:
    """Compute the temporal correlation for a session's readings.

    ``provider_evidence_valid`` and ``independent_source_confirms`` are *inputs*
    the caller must have established elsewhere (the M51 evidence contract and the
    source comparison). This function never invents them: it will not raise a
    verdict to ``EVIDENCIA_DE_PROVEEDOR`` or ``CONFIRMACION_INDEPENDIENTE`` on
    its own.
    """
    ordered = _sorted_readings(readings)
    usable = _usable(ordered)

    total = len(ordered)
    valid = len(usable)
    failed = sum(1 for r in ordered if r.status is ReadingStatus.ERROR)
    partial = sum(1 for r in ordered if r.status is ReadingStatus.PARCIAL)
    not_consulted = sum(1 for r in ordered if r.status is ReadingStatus.NO_CONSULTADO)
    repeated = _count_repeated(usable)

    if not usable:
        return Correlation(
            verdict=TemporalVerdict.SIN_DATOS,
            labels=(),
            counter_initial=None,
            counter_final=None,
            net_delta=None,
            readings_total=total,
            readings_valid=0,
            readings_repeated=0,
            readings_failed=failed,
            readings_partial=partial,
            confidence="nula",
            limitations=(
                "No hubo ninguna lectura valida; no se puede afirmar nada sobre el contador.",
            ),
            reasons=(f"Lecturas: {total} total, 0 validas, {failed} con error, {partial} parciales.",),
        )

    initial = usable[0]
    final = usable[-1]
    counter_initial = initial.likes
    counter_final = final.likes
    net_delta = (
        None
        if counter_initial is None or counter_final is None
        else counter_final - counter_initial
    )

    # Every change between consecutive usable readings, with its timestamp.
    variations: list[tuple[str, int]] = []
    first_increase_at: dt.datetime | None = None
    last_change_at: dt.datetime | None = None
    first_change_at: dt.datetime | None = None
    for prev, cur in zip(usable, usable[1:]):
        if prev.likes is None or cur.likes is None:
            continue
        delta = cur.likes - prev.likes
        if delta != 0:
            variations.append((cur.observed_at.isoformat(), delta))
            if first_change_at is None:
                first_change_at = cur.observed_at
            last_change_at = cur.observed_at
            if delta > 0 and first_increase_at is None:
                first_increase_at = cur.observed_at

    gaps = _find_gaps(ordered, expected_interval_seconds, gap_factor)

    seconds_to_stabilization: float | None = None
    if first_change_at is not None and last_change_at is not None:
        seconds_to_stabilization = (last_change_at - first_change_at).total_seconds()

    secs_from_end: float | None = None
    secs_from_start: float | None = None
    if first_increase_at is not None and mark_end is not None:
        secs_from_end = (first_increase_at - _aware(mark_end)).total_seconds()
    if first_increase_at is not None and mark_start is not None:
        secs_from_start = (first_increase_at - _aware(mark_start)).total_seconds()

    # Per-source deltas, so a divergence between sources is visible here too.
    source_deltas = _source_deltas(usable)

    # --- labels: each computed independently, never collapsed ------------- #
    labels: list[str] = []
    reasons: list[str] = []

    change_observed = net_delta is not None and net_delta != 0
    if change_observed:
        labels.append(TemporalVerdict.CAMBIO_OBSERVADO.value)
        reasons.append(f"El contador paso de {counter_initial} a {counter_final} ({net_delta:+d}).")

    temporal = False
    if first_increase_at is not None and (mark_start is not None or mark_end is not None):
        window = correlation_window_seconds
        after_start = mark_start is None or first_increase_at >= _aware(mark_start) - dt.timedelta(seconds=window)
        near_end = (
            mark_end is None
            or abs((first_increase_at - _aware(mark_end)).total_seconds()) <= window
        )
        if after_start and near_end:
            temporal = True
            labels.append(TemporalVerdict.CORRELACION_TEMPORAL.value)
            reasons.append(
                "El primer incremento ocurrio dentro de la ventana marcada "
                f"(±{window}s del fin marcado)."
            )
    if change_observed and not temporal:
        labels.append(TemporalVerdict.CAUSALIDAD_NO_DEMOSTRADA.value)
        reasons.append(
            "Hubo un cambio en el contador, pero no se puede vincular a ninguna "
            "operacion concreta."
        )

    if provider_evidence_valid:
        labels.append(TemporalVerdict.EVIDENCIA_DE_PROVEEDOR.value)
        reasons.append("Existe evidencia de proveedor valida vinculada a la operacion.")
    if independent_source_confirms:
        labels.append(TemporalVerdict.CONFIRMACION_INDEPENDIENTE.value)
        reasons.append("Una fuente independiente autorizada confirma el resultado.")

    # --- primary verdict: the strongest supported claim ------------------- #
    if independent_source_confirms and provider_evidence_valid:
        verdict = TemporalVerdict.CONFIRMACION_INDEPENDIENTE
        confidence = "alta"
    elif provider_evidence_valid and change_observed:
        verdict = TemporalVerdict.EVIDENCIA_DE_PROVEEDOR
        confidence = "media"
    elif temporal:
        verdict = TemporalVerdict.CORRELACION_TEMPORAL
        confidence = "baja"
    elif change_observed:
        verdict = TemporalVerdict.CAMBIO_OBSERVADO
        confidence = "baja"
    else:
        verdict = TemporalVerdict.CAUSALIDAD_NO_DEMOSTRADA
        confidence = "baja"

    limitations = _limitations(
        change_observed=change_observed,
        temporal=temporal,
        provider_evidence_valid=provider_evidence_valid,
        independent_source_confirms=independent_source_confirms,
        gaps=gaps,
        failed=failed,
        partial=partial,
        not_consulted=not_consulted,
        source_deltas=source_deltas,
        secs_from_end=secs_from_end,
    )

    reasons.append(
        f"Lecturas: {total} total, {valid} validas, {repeated} repetidas, "
        f"{failed} con error, {partial} parciales."
    )
    return Correlation(
        verdict=verdict,
        labels=tuple(dict.fromkeys(labels)),
        counter_initial=counter_initial,
        counter_final=counter_final,
        net_delta=net_delta,
        intermediate_variations=tuple(variations),
        first_increase_at=first_increase_at,
        seconds_from_mark_end_to_first_increase=secs_from_end,
        seconds_from_mark_start_to_first_increase=secs_from_start,
        seconds_to_stabilization=seconds_to_stabilization,
        gaps=gaps,
        readings_total=total,
        readings_valid=valid,
        readings_repeated=repeated,
        readings_failed=failed,
        readings_partial=partial,
        source_deltas=source_deltas,
        confidence=confidence,
        limitations=limitations,
        reasons=tuple(reasons),
    )


def _aware(moment: dt.datetime) -> dt.datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=dt.timezone.utc)
    return moment


def _count_repeated(usable: Sequence[Reading]) -> int:
    """How many usable readings repeat the previous value (no change)."""
    repeats = 0
    for prev, cur in zip(usable, usable[1:]):
        if prev.likes is not None and prev.likes == cur.likes:
            repeats += 1
    return repeats


def _find_gaps(
    ordered: Sequence[Reading],
    expected_interval_seconds: float | None,
    gap_factor: float,
) -> tuple[tuple[str, str], ...]:
    """Intervals between readings that are too long, plus runs of failed reads.

    A gap is reported as a pair of ISO timestamps. It is *not* filled in: the
    session honestly shows where it has no data.
    """
    gaps: list[tuple[str, str]] = []
    if expected_interval_seconds is None or expected_interval_seconds <= 0:
        # Fall back to flagging a gap only across a run of failed readings.
        run_start: dt.datetime | None = None
        for r in ordered:
            if r.status in (ReadingStatus.ERROR, ReadingStatus.NO_CONSULTADO):
                if run_start is None:
                    run_start = r.observed_at
            else:
                if run_start is not None:
                    gaps.append((run_start.isoformat(), r.observed_at.isoformat()))
                    run_start = None
        if run_start is not None:
            gaps.append((run_start.isoformat(), ordered[-1].observed_at.isoformat()))
        return tuple(gaps)

    threshold = expected_interval_seconds * gap_factor
    for prev, cur in zip(ordered, ordered[1:]):
        span = (cur.observed_at - prev.observed_at).total_seconds()
        if span > threshold:
            gaps.append((prev.observed_at.isoformat(), cur.observed_at.isoformat()))
    return tuple(gaps)


def _source_deltas(usable: Sequence[Reading]) -> tuple[tuple[str, int], ...]:
    """The net delta per source, when a session used more than one source."""
    by_source: dict[str, list[int]] = {}
    for r in usable:
        if r.likes is None or not r.source:
            continue
        by_source.setdefault(r.source, []).append(r.likes)
    out: list[tuple[str, int]] = []
    for source, values in sorted(by_source.items()):
        out.append((source, values[-1] - values[0]))
    return tuple(out)


def _limitations(
    *,
    change_observed: bool,
    temporal: bool,
    provider_evidence_valid: bool,
    independent_source_confirms: bool,
    gaps: Sequence[tuple[str, str]],
    failed: int,
    partial: int,
    not_consulted: int,
    source_deltas: Sequence[tuple[str, int]],
    secs_from_end: float | None,
) -> tuple[str, ...]:
    """The honest caveats attached to whatever verdict was reached."""
    out: list[str] = []
    if change_observed and not provider_evidence_valid:
        out.append(
            "El cambio observado no tiene evidencia de proveedor que lo vincule a "
            "una operacion; la causa no esta demostrada."
        )
    if temporal and not provider_evidence_valid:
        out.append(
            "La correlacion temporal es proximidad en el tiempo, no causalidad."
        )
    if not independent_source_confirms:
        out.append(
            "Ninguna fuente independiente autorizada ha confirmado el resultado."
        )
    if gaps:
        out.append(
            f"Hay {len(gaps)} intervalo(s) sin observaciones; no se reconstruyeron datos."
        )
    if failed:
        out.append(f"{failed} lectura(s) fallaron y no cuentan como medicion.")
    if partial:
        out.append(f"{partial} lectura(s) fueron parciales.")
    if not_consulted:
        out.append(f"{not_consulted} lectura(s) no consultaron la fuente.")
    if secs_from_end is not None and secs_from_end < 0:
        out.append(
            "El primer incremento se observo antes del fin marcado; el orden "
            "temporal no respalda la ventana."
        )
    if len(source_deltas) > 1:
        deltas = {d for _s, d in source_deltas}
        if len(deltas) > 1:
            out.append(
                "Las fuentes no coinciden en su delta; no se puede concluir cual es "
                "autoritativa."
            )
    if not out:
        out.append("Sin limitaciones registradas para este resultado.")
    return tuple(out)


__all__ = [
    "Correlation",
    "DEFAULT_CORRELATION_WINDOW_SECONDS",
    "TemporalVerdict",
    "correlate",
]
