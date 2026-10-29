"""M57 — observation ledger: an append-only, hash-chained record of one
observational experiment, plus a classifier that speaks the M57 vocabulary.

This is *not* another simulator. It reuses the M52/M55 readings
(:class:`~app.profile_readings.Reading`) and the M56 provenance model
(:class:`~app.event_trace.Provenance`). What it adds is:

* **A tamper-evident chain.** Every record carries the hash of the previous one,
  so an edited or reordered entry breaks :meth:`ObservationLedger.verify`. The
  chain is what makes the evidence *verifiable* rather than merely asserted.
* **The M57 verdicts.** ``sin_datos``, ``cambio_observado``, ``correlacion_temporal``,
  ``discrepancia``, ``inconcluso`` and ``error`` — including ``error``, which the
  M54 engine does not have, and the ``cambio_observado`` vs ``correlacion_temporal``
  distinction (a change with no claim vs a change that merely *coincides* with one).

It never dispatches a like, never opens a socket and holds no credentials. It only
records what a legitimate read observed.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum

from app.event_trace import Provenance
from app.profile_readings import Reading, ReadingProvenance

#: The M57 verdict vocabulary.
LEDGER_STATES = (
    "sin_datos",
    "cambio_observado",
    "correlacion_temporal",
    "discrepancia",
    "inconcluso",
    "error",
)


class RecordKind(str, Enum):
    """What a ledger entry represents."""

    BASELINE = "baseline"      # the opening read of the target counter
    EVENT = "event"            # a declared provider message (a claim, not proof)
    CLOSING = "closing"        # the closing read of the target counter
    ERROR = "error"            # a failed read, with its error code
    NOTE = "note"              # a free observation the operator adds by hand


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _canonical(payload: dict) -> bytes:
    """Deterministic JSON: the exact bytes a hash is taken over."""
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


@dataclass(frozen=True)
class ObservationRecord:
    """One entry in the chain. ``hash`` commits to the record *and* the previous hash."""

    seq: int
    kind: RecordKind
    at: dt.datetime
    uid: str
    region: str
    provenance: Provenance
    likes: int | None = None
    source: str = ""
    error_code: str = ""
    note: str = ""
    declared_added: int | None = None
    prev_hash: str = ""
    hash: str = ""

    def _hashable(self) -> dict:
        return {
            "seq": self.seq,
            "kind": self.kind.value,
            "at": self.at.isoformat(),
            "uid": self.uid,
            "region": self.region,
            "provenance": self.provenance.value,
            "likes": self.likes,
            "source": self.source,
            "error_code": self.error_code,
            "note": self.note,
            "declared_added": self.declared_added,
            "prev_hash": self.prev_hash,
        }

    def compute_hash(self) -> str:
        return hashlib.sha256(_canonical(self._hashable())).hexdigest()

    def to_dict(self) -> dict:
        payload = self._hashable()
        payload["hash"] = self.hash
        return payload


#: Provenance that may back a real conclusion. A sandbox/sample/cache read may
#: not, however internally consistent the numbers look.
_CONCLUSIVE_PROVENANCE = frozenset({Provenance.REAL})


def provenance_for(reading: Reading) -> Provenance:
    """Map a reading's provenance onto the M56 provenance model."""
    return {
        ReadingProvenance.REAL: Provenance.REAL,
        ReadingProvenance.CACHE: Provenance.CACHE,
        ReadingProvenance.SANDBOX: Provenance.SANDBOX,
        ReadingProvenance.SAMPLE: Provenance.SAMPLE,
    }.get(reading.provenance, Provenance.SAMPLE)


@dataclass
class LedgerVerdict:
    """The classification of a whole ledger."""

    state: str
    labels: tuple[str, ...]
    measured_before: int | None = None
    measured_after: int | None = None
    measured_delta: int | None = None
    declared_added: int | None = None
    limitations: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "state": self.state,
            "labels": list(self.labels),
            "measured_before": self.measured_before,
            "measured_after": self.measured_after,
            "measured_delta": self.measured_delta,
            "declared_added": self.declared_added,
            "limitations": list(self.limitations),
        }


@dataclass
class ObservationLedger:
    """An append-only, hash-chained ledger of one observational experiment."""

    uid: str
    region: str = ""
    records: list[ObservationRecord] = field(default_factory=list)

    # ------------------------------------------------------------------ #
    # Appending
    # ------------------------------------------------------------------ #
    def _append(
        self,
        kind: RecordKind,
        *,
        provenance: Provenance,
        likes: int | None = None,
        source: str = "",
        error_code: str = "",
        note: str = "",
        declared_added: int | None = None,
        at: dt.datetime | None = None,
    ) -> ObservationRecord:
        prev = self.records[-1].hash if self.records else ""
        draft = ObservationRecord(
            seq=len(self.records),
            kind=kind,
            at=at or _utcnow(),
            uid=self.uid,
            region=self.region,
            provenance=provenance,
            likes=likes,
            source=source,
            error_code=error_code,
            note=note,
            declared_added=declared_added,
            prev_hash=prev,
        )
        record = ObservationRecord(**{**draft.__dict__, "hash": draft.compute_hash()})
        self.records.append(record)
        return record

    def add_reading(self, reading: Reading, *, kind: RecordKind = RecordKind.BASELINE) -> ObservationRecord:
        """Append a reading as a baseline or closing entry."""
        if kind not in (RecordKind.BASELINE, RecordKind.CLOSING):
            raise ValueError("una lectura solo puede ser baseline o closing")
        return self._append(
            kind,
            provenance=provenance_for(reading),
            likes=reading.likes,
            source=reading.source or reading.endpoint,
            note=reading.note,
            at=reading.observed_at,
        )

    def add_event(self, *, declared_added: int, note: str = "", at: dt.datetime | None = None) -> ObservationRecord:
        """Append a declared provider message. A *claim*, never proof."""
        return self._append(
            RecordKind.EVENT,
            provenance=Provenance.SAMPLE,
            declared_added=declared_added,
            note=note,
            at=at,
        )

    def add_error(self, *, error_code: str, note: str = "", at: dt.datetime | None = None) -> ObservationRecord:
        """Append a failed read."""
        return self._append(RecordKind.ERROR, provenance=Provenance.SAMPLE, error_code=error_code, note=note, at=at)

    def add_note(self, note: str, *, at: dt.datetime | None = None) -> ObservationRecord:
        """Append a free observation (e.g. "the in-game counter showed N")."""
        return self._append(RecordKind.NOTE, provenance=Provenance.SAMPLE, note=note, at=at)

    # ------------------------------------------------------------------ #
    # Integrity
    # ------------------------------------------------------------------ #
    def verify(self) -> tuple[bool, str]:
        """Recompute the chain. Returns ``(ok, reason)``.

        Detects an edited field, a broken link, a wrong sequence number, or a
        reordered/removed entry.
        """
        prev_hash = ""
        for i, rec in enumerate(self.records):
            if rec.seq != i:
                return False, f"secuencia rota en el registro {i}: seq={rec.seq}"
            if rec.prev_hash != prev_hash:
                return False, f"enlace roto en el registro {i}"
            if rec.compute_hash() != rec.hash:
                return False, f"hash invalido en el registro {i} (contenido alterado)"
            prev_hash = rec.hash
        return True, "cadena integra"

    def to_dict(self) -> dict:
        ok, reason = self.verify()
        return {
            "uid": self.uid,
            "region": self.region,
            "chain_ok": ok,
            "chain_reason": reason,
            "records": [r.to_dict() for r in self.records],
        }

    # ------------------------------------------------------------------ #
    # Classification
    # ------------------------------------------------------------------ #
    def _usable(self, kind: RecordKind) -> list[ObservationRecord]:
        return [r for r in self.records if r.kind is kind and r.likes is not None]

    def classify(self) -> LedgerVerdict:
        """Classify the ledger into the M57 vocabulary. Never claims causality."""
        ok, reason = self.verify()
        if not ok:
            return LedgerVerdict(state="error", labels=("cadena_de_evidencia_rota",), limitations=(reason,))

        events = [r for r in self.records if r.kind is RecordKind.EVENT]
        declared = events[-1].declared_added if events else None

        baselines = self._usable(RecordKind.BASELINE)
        closings = self._usable(RecordKind.CLOSING)
        errors = [r for r in self.records if r.kind is RecordKind.ERROR]

        real = [r for r in (baselines + closings) if r.provenance in _CONCLUSIVE_PROVENANCE]

        if not real and errors:
            return LedgerVerdict(
                state="error",
                labels=("lecturas_fallidas",),
                declared_added=declared,
                limitations=("Todas las lecturas fallaron; no hay medicion.",),
            )

        if not real:
            state = "sin_datos" if not (baselines or closings) else "inconcluso"
            labels = ("sin_lecturas_reales",) if state == "sin_datos" else ("fuente_no_real",)
            return LedgerVerdict(
                state=state,
                labels=labels,
                declared_added=declared,
                limitations=(
                    "No hay lecturas de una fuente real y autorizada; los numeros "
                    "disponibles son sinteticos y no sostienen ninguna conclusion.",
                ),
            )

        if not baselines or not closings:
            return LedgerVerdict(
                state="inconcluso",
                labels=("lecturas_insuficientes",),
                declared_added=declared,
                limitations=("Se necesitan al menos una lectura inicial y una final reales.",),
            )

        before = baselines[0].likes
        after = closings[-1].likes
        delta = after - before
        limitations = ["La coincidencia en el tiempo es correlacion, no causalidad."]

        if delta == 0:
            if declared and declared > 0:
                return LedgerVerdict(
                    state="discrepancia",
                    labels=("declara_envio_sin_cambio_medido",),
                    measured_before=before,
                    measured_after=after,
                    measured_delta=0,
                    declared_added=declared,
                    limitations=tuple(limitations) + ("El contador medido no se movio aunque se declaro un envio.",),
                )
            return LedgerVerdict(
                state="sin_datos",
                labels=("contador_sin_movimiento",),
                measured_before=before,
                measured_after=after,
                measured_delta=0,
                declared_added=declared,
            )

        if declared is None:
            return LedgerVerdict(
                state="cambio_observado",
                labels=("cambio_sin_declaracion",),
                measured_before=before,
                measured_after=after,
                measured_delta=delta,
                declared_added=None,
                limitations=tuple(limitations) + ("No hay mensaje de proveedor con el que comparar.",),
            )

        if delta != declared:
            return LedgerVerdict(
                state="discrepancia",
                labels=("discrepancia_contador_declarado",),
                measured_before=before,
                measured_after=after,
                measured_delta=delta,
                declared_added=declared,
                limitations=tuple(limitations)
                + (f"Se declaro {declared} y el contador se movio {delta}; la medicion manda.",),
            )

        return LedgerVerdict(
            state="correlacion_temporal",
            labels=("coincide_con_lo_declarado",),
            measured_before=before,
            measured_after=after,
            measured_delta=delta,
            declared_added=declared,
            limitations=tuple(limitations) + ("Coincide con lo declarado, pero eso no prueba que lo causara.",),
        )


__all__ = [
    "LEDGER_STATES",
    "RecordKind",
    "ObservationRecord",
    "ObservationLedger",
    "LedgerVerdict",
    "provenance_for",
]
