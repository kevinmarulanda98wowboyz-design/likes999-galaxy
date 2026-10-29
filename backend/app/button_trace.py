"""Button Trace Lab (M55, Fase 4).

Local instrumentation for a *controlled* test. It records the observable events
of one experiment with an explicit provenance on every step, and it never claims
more than it observed.

What it captures
----------------
* a unique experiment id, UTC time and a monotonic clock (so a wall-clock change
  cannot reorder events);
* the state before, a manual "action started" mark, the visible message, the
  independent profile reads and their source and time, the state after, the
  counter difference, errors and waits;
* the provenance and digest of evidence actually processed.

What it does **not** do
-----------------------
* It does not inject code into Free Fire, modify its libraries, or write to
  Garena's database. There is no supported, documented way to observe an in-game
  button's internal write, so this lab records what is *externally* observable:
  the provider message and independent profile reads. If the client exposes no
  legitimate internal signal, that limitation is recorded as such — it is not
  faked into a "captured request".
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import time
from dataclasses import dataclass, field

from .event_trace import EventKind, EventTracer, Provenance

#: Marks every trace produced by this lab. A reader must never mistake a lab
#: trace for a real capture.
LAB_TAG = "button_trace_lab"


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass
class EvidenceRef:
    """A piece of evidence the lab actually processed, with its digest."""

    label: str
    provenance: str
    sha256: str
    note: str = ""

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "provenance": self.provenance,
            "sha256": self.sha256,
            "note": self.note,
        }


@dataclass
class ButtonTrace:
    """One instrumented run: a timeline plus the evidence it touched."""

    experiment_id: str
    uid: str
    region: str
    synthetic: bool = True
    started_at: dt.datetime = field(default_factory=_utcnow)
    _monotonic_origin: float = field(default_factory=time.monotonic)
    tracer: EventTracer = field(init=False)
    evidence: list[EvidenceRef] = field(default_factory=list)
    _state: str = "PREPARADO"

    def __post_init__(self) -> None:
        self.tracer = EventTracer(correlation_id=self.experiment_id)

    # ------------------------------------------------------------------ #
    # Timeline
    # ------------------------------------------------------------------ #
    def _elapsed_ms(self) -> int:
        return int((time.monotonic() - self._monotonic_origin) * 1000)

    def _record(
        self,
        kind: EventKind,
        *,
        provenance: Provenance,
        to_state: str,
        detail: str,
        result: str = "",
        duration_ms: int | None = None,
        labels: dict[str, str] | None = None,
    ) -> None:
        merged = {"tag": LAB_TAG}
        merged.update(labels or {})
        self.tracer.record(
            kind,
            provenance=provenance,
            from_state=self._state,
            to_state=to_state,
            detail=detail,
            result=result,
            duration_ms=duration_ms if duration_ms is not None else self._elapsed_ms(),
            labels=merged,
        )
        self._state = to_state

    def mark_action_start(self) -> None:
        """The manual mark: the user is about to press the real button."""
        self._record(
            EventKind.IDENTITY_CHECK,
            provenance=Provenance.REAL if not self.synthetic else Provenance.SANDBOX,
            to_state="ACCION_MARCADA",
            detail="Marca manual: el usuario inicia la accion.",
            result="marked",
        )

    def record_visible_message(self, text: str, *, source: str = "provider_message") -> EvidenceRef:
        """Record the message the provider showed, with its digest."""
        ref = EvidenceRef(label=source, provenance="provider_declared", sha256=_sha256(text))
        self.evidence.append(ref)
        self._record(
            EventKind.DISPATCH,
            provenance=Provenance.SANDBOX if self.synthetic else Provenance.REAL,
            to_state="EVENTO_RECIBIDO",
            detail="Mensaje visible del proveedor registrado.",
            result="recorded",
            labels={"sha256_prefix": ref.sha256[:16]},
        )
        return ref

    def record_profile_read(
        self,
        likes: int | None,
        *,
        source: str,
        is_real: bool,
        at: dt.datetime | None = None,
    ) -> None:
        """Record an independent profile read and where it came from."""
        when = at or _utcnow()
        self._record(
            EventKind.COUNTER_READ,
            provenance=Provenance.REAL if is_real else Provenance.SANDBOX,
            to_state="LECTURA_REGISTRADA",
            detail=f"Lectura independiente del perfil desde {source}.",
            result="ok" if likes is not None else "sin_contador",
            labels={
                "source": source,
                "likes": "" if likes is None else str(likes),
                "observed_at": when.astimezone(dt.timezone.utc).isoformat(),
                "is_real": "true" if is_real else "false",
            },
        )

    def record_error(self, message: str, *, kind: EventKind = EventKind.ERROR) -> None:
        self._record(
            kind,
            provenance=Provenance.SANDBOX if self.synthetic else Provenance.REAL,
            to_state="ERROR",
            detail=message,
            result="error",
        )

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #
    def to_dict(self) -> dict:
        return {
            "experiment_id": self.experiment_id,
            "uid": self.uid,
            "region": self.region,
            "synthetic": self.synthetic,
            "started_at": self.started_at.astimezone(dt.timezone.utc).isoformat(),
            "provenance_of_run": self.tracer.provenance_of_run().value,
            "events": self.tracer.to_list(),
            "evidence": [e.to_dict() for e in self.evidence],
            "limitations": [
                "No se capturo ninguna peticion de red del juego ni escritura del "
                "servidor: no existe una via legitima y documentada para observarla.",
                "El laboratorio registra lo observable externamente (mensaje del "
                "proveedor y lecturas independientes del perfil).",
            ],
        }

    def export(self, path: str) -> str:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, ensure_ascii=False, indent=2)
        return path


__all__ = ["ButtonTrace", "EvidenceRef", "LAB_TAG"]
