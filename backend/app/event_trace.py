"""Client trace lab: a secret-free event tracer for the like flow (M50).

The mission asks for a tool that records what happened, honestly labelled, and
never records credentials. This module is that tool. It is pure and offline: it
builds an ordered trace of events, each tagged with:

* when it happened and what kind of event it is;
* a correlation id, so events of one operation can be grouped;
* the state transition (from -> to), when there is one;
* the result and the duration;
* **where the data came from** -- a sample, the cache, the sandbox or a real
  source. This is the field that stops a simulated run from being read as a
  real integration: provenance is explicit and travels with every event.

No event ever carries a password, cookie, token or a body that could contain
one: the tracer only accepts the fields below, and the free-text ``detail`` is
passed through :func:`app.validation.redact_text` so a credential that slipped
into a message is masked before it is stored.

The tracer stores nothing on disk by itself; it is an in-memory ring an operator
or a test can read. Persisting a trace is the caller's decision.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from enum import Enum

from .validation import redact, redact_text

#: Characters that can forge a new line in a log. Beyond ASCII CR/LF/TAB this
#: covers the Unicode line separators U+0085 (NEL), U+2028 (LINE SEPARATOR) and
#: U+2029 (PARAGRAPH SEPARATOR): ``str.splitlines()``, Java's ``readLine`` and
#: several log viewers all break on them, so leaving them in would let a
#: caller-controlled value fabricate a trace line even after the ASCII fix.
#: U+FEFF (BOM) is stripped too, since it can hide a prefix from a reader.
#: A caller-controlled value -- a UID, an error message -- must not be able to
#: inject a fake trace line, so every run of them collapses to one space.
_CONTROL_RE = re.compile("[\x00-\x1f\x7f\x85\u2028\u2029\ufeff]+")


class Provenance(str, Enum):
    """Where a piece of data actually came from. Never inferred, always stated."""

    SAMPLE = "sample"      # a development sample; never real
    CACHE = "cache"        # a previously fetched value, possibly stale
    SANDBOX = "sandbox"    # a local test double on loopback
    REAL = "real"          # a real, remote source


class EventKind(str, Enum):
    """The kinds of step the like flow can report."""

    PROFILE_READ = "profile_read"
    CACHE_LOOKUP = "cache_lookup"
    IDENTITY_CHECK = "identity_check"
    DISPATCH = "dispatch"
    COUNTER_READ = "counter_read"
    VERIFICATION = "verification"
    ERROR = "error"


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _sanitise(value: str) -> str:
    """Collapse control characters so a value cannot forge a new log line."""
    return _CONTROL_RE.sub(" ", value).strip()


@dataclass(frozen=True)
class TraceEvent:
    """One recorded step. Immutable, and safe to serialise."""

    kind: EventKind
    correlation_id: str
    provenance: Provenance
    at: dt.datetime
    #: State transition, when the step changes state. Empty means "no change".
    from_state: str = ""
    to_state: str = ""
    #: A short, already-redacted human note. Never a credential or a body.
    detail: str = ""
    #: Outcome label for this step (e.g. ``ok``, ``accepted``, ``timeout``).
    result: str = ""
    duration_ms: int | None = None
    #: Free-form, non-sensitive labels (e.g. ``region=BR``, ``hit=true``).
    labels: tuple[tuple[str, str], ...] = ()

    def to_dict(self) -> dict:
        return {
            "kind": self.kind.value,
            "correlation_id": self.correlation_id,
            "provenance": self.provenance.value,
            "at": self.at.isoformat(),
            "from_state": self.from_state,
            "to_state": self.to_state,
            "detail": self.detail,
            "result": self.result,
            "duration_ms": self.duration_ms,
            "labels": {k: v for k, v in self.labels},
        }


@dataclass
class EventTracer:
    """An in-memory, bounded trace of one or more operations.

    ``correlation_id`` groups the events of a single operation. ``provenance``
    is required on every record so a reader can never mistake a sandbox run for
    a real one.
    """

    correlation_id: str
    max_events: int = 500
    _events: list[TraceEvent] = field(default_factory=list)

    def record(
        self,
        kind: EventKind,
        *,
        provenance: Provenance,
        from_state: str = "",
        to_state: str = "",
        detail: str = "",
        result: str = "",
        duration_ms: int | None = None,
        labels: dict[str, str] | None = None,
        at: dt.datetime | None = None,
    ) -> TraceEvent:
        """Append one event, redacting the free-text detail and the labels.

        Every caller-controlled string (detail, result, states and label
        values) is first collapsed to a single line: an embedded newline would
        let a UID or an error body forge a fake trace entry.
        """
        safe_detail = _sanitise(redact_text(detail, limit=400)) if detail else ""
        safe_result = _sanitise(result)
        safe_from = _sanitise(from_state)
        safe_to = _sanitise(to_state)
        # A label *key* can itself name a secret (``api_key``, ``token``): the
        # structural redactor masks the value of a credential-named key, so a
        # caller cannot smuggle a secret through the labels dict.
        safe_labels = tuple(
            sorted(
                (_sanitise(str(k)), _sanitise(str(redact({str(k): str(v)})[str(k)])))
                for k, v in (labels or {}).items()
            )
        )
        event = TraceEvent(
            kind=kind,
            correlation_id=self.correlation_id,
            provenance=provenance,
            at=at or _utcnow(),
            from_state=safe_from,
            to_state=safe_to,
            detail=safe_detail,
            result=safe_result,
            duration_ms=duration_ms,
            labels=safe_labels,
        )
        self._events.append(event)
        if len(self._events) > self.max_events:
            del self._events[0 : len(self._events) - self.max_events]
        return event

    @property
    def events(self) -> tuple[TraceEvent, ...]:
        return tuple(self._events)

    def to_list(self) -> list[dict]:
        return [e.to_dict() for e in self._events]

    def provenance_of_run(self) -> Provenance:
        """The strongest provenance seen: REAL only if every event is REAL.

        A trace that mixes a sandbox read with a real dispatch is *not* a real
        run; reporting the weakest link is the honest choice.
        """
        if not self._events:
            return Provenance.SAMPLE
        order = [
            Provenance.SAMPLE,
            Provenance.CACHE,
            Provenance.SANDBOX,
            Provenance.REAL,
        ]
        return min((e.provenance for e in self._events), key=order.index)


__all__ = [
    "EventKind",
    "EventTracer",
    "Provenance",
    "TraceEvent",
]
