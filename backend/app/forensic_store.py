"""Append-only forensic store for the profile observer (M52).

Design
------
JSONL is the **single source of truth**. Every observation session writes one
append-only file of newline-delimited JSON records; there is no second copy in a
database that could drift from it. The format is deliberately boring so a human
can read it with ``tail`` on a phone and so a partial final line is obviously
partial.

Properties this module guarantees
---------------------------------
* **Monotonic sequence.** Each record carries ``seq`` starting at 1, assigned by
  the store, never by the caller.
* **Integrity chain.** Each record carries ``prev_hash`` (the ``hash`` of the
  record before it) and ``hash`` (over the record's canonical JSON with the
  ``hash`` field removed). Editing, reordering or dropping a line breaks the
  chain and :func:`verify` reports the first broken record.
* **Crash tolerance.** A torn final line (a crash mid-write) is detected and
  quarantined, not parsed and not silently dropped: :func:`recover` reports it
  and keeps every intact record.
* **Injection resistance.** Free-text fields are collapsed to a single line --
  including the Unicode line separators U+0085/U+2028/U+2029 and U+FEFF, the
  same class M51 had to close -- so a UID or an error body cannot forge a
  record. Secrets are redacted before the value is hashed, so the file never
  holds a credential and the hash never covers one.
* **No rewriting of history.** There is no update or delete. A correction is a
  new record, so the previous state stays auditable.

The store knows nothing about profiles, providers or HTTP; it stores records and
proves they were not altered. Interpretation lives in
:mod:`app.profile_observer`.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from .validation import _SENSITIVE_KEY_RE, redact_text

#: Schema version of a record. Bump only on an incompatible field change; a
#: reader must refuse a record whose major version it does not understand.
SCHEMA_VERSION = 1

#: Characters that can forge a new line, including the Unicode separators that
#: ``str.splitlines()`` and Java's ``readLine`` break on. Same class as M51.
_CONTROL_RE = re.compile("[\x00-\x1f\x7f\x85\u2028\u2029\ufeff]+")

#: The genesis link: the ``prev_hash`` of the first record.
GENESIS_HASH = "0" * 64


def _sanitise(value: object) -> str:
    """Collapse a value to one line and redact it. Never raises."""
    if value is None:
        return ""
    text = _CONTROL_RE.sub(" ", str(value)).strip()
    return _sanitise_redacted(text)


def _sanitise_redacted(text: str) -> str:
    """Redact then re-collapse: redaction can itself introduce whitespace."""
    return _CONTROL_RE.sub(" ", redact_text(text, limit=2000)).strip()


def _canonical(payload: dict) -> bytes:
    """Canonical bytes for hashing: sorted keys, no NaN, UTF-8, no spaces."""
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _digest(prev_hash: str, payload: dict) -> str:
    h = hashlib.sha256()
    h.update(prev_hash.encode("ascii"))
    h.update(b"\n")
    h.update(_canonical(payload))
    return h.hexdigest()


@dataclass(frozen=True)
class StoreRecord:
    """One persisted record, as read back from disk."""

    seq: int
    event_type: str
    at: str
    session_id: str
    prev_hash: str
    hash: str
    payload: dict

    def to_dict(self) -> dict:
        return {
            "seq": self.seq,
            "event_type": self.event_type,
            "at": self.at,
            "session_id": self.session_id,
            "prev_hash": self.prev_hash,
            "hash": self.hash,
            **self.payload,
        }


@dataclass(frozen=True)
class VerifyReport:
    """The result of walking a store's hash chain."""

    ok: bool
    records: int
    first_bad_seq: int | None = None
    reason: str = ""
    quarantined_lines: tuple[int, ...] = ()

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "records": self.records,
            "first_bad_seq": self.first_bad_seq,
            "reason": self.reason,
            "quarantined_lines": list(self.quarantined_lines),
        }


class ForensicStore:
    """An append-only JSONL record log with an integrity chain.

    One instance owns one file. It is safe to open the same file from one
    process at a time; concurrent writers are *not* supported, which is fine for
    an observer whose single job is to write its own readings. The file is
    opened in append mode and flushed after every record, so a crash loses at
    most the record being written -- and :func:`recover` names it.
    """

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self._seq = 0
        self._last_hash = GENESIS_HASH
        self._loaded = False

    # ------------------------------------------------------------------ #
    # Opening
    # ------------------------------------------------------------------ #
    def open(self, *, recover: bool = True) -> VerifyReport:
        """Load the tail of an existing file, or start a new one.

        When the file exists it is verified and the sequence/hash are resumed
        from its last intact record, so a restarted observer continues the same
        chain instead of overwriting it. A torn final line is left in place (it
        is evidence of the crash) but is not parsed.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        report = self.verify() if self.path.exists() else VerifyReport(True, 0)
        if not report.ok and not recover:
            raise ValueError(f"cadena de integridad rota: {report.reason}")
        # Resume from the last *intact* record. A broken chain does not stop the
        # observer from appending (the operator needs to keep capturing); it is
        # reported loudly and the chain continues from the last good link.
        records, _quarantined = self._read_records()
        if records:
            self._seq = records[-1].seq
            self._last_hash = records[-1].hash
        self._loaded = True
        return report

    # ------------------------------------------------------------------ #
    # Writing
    # ------------------------------------------------------------------ #
    def append(
        self,
        event_type: str,
        *,
        session_id: str,
        at: str,
        payload: dict | None = None,
    ) -> StoreRecord:
        """Append one record and flush it. Returns the record as stored.

        Every string in ``payload`` is sanitised and redacted first, so no
        credential reaches the file and no newline can forge a record.
        """
        if not self._loaded:
            self.open()
        clean_payload = _sanitise_payload(payload or {})
        seq = self._seq + 1
        body = {
            "schema": SCHEMA_VERSION,
            "seq": seq,
            "event_type": _sanitise(event_type)[:48],
            "at": _sanitise(at),
            "session_id": _sanitise(session_id)[:64],
            **clean_payload,
        }
        prev_hash = self._last_hash
        record_hash = _digest(prev_hash, body)
        line = json.dumps(
            {**body, "prev_hash": prev_hash, "hash": record_hash},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        self._seq = seq
        self._last_hash = record_hash
        return StoreRecord(
            seq=seq,
            event_type=body["event_type"],
            at=body["at"],
            session_id=body["session_id"],
            prev_hash=prev_hash,
            hash=record_hash,
            payload=clean_payload,
        )

    # ------------------------------------------------------------------ #
    # Reading
    # ------------------------------------------------------------------ #
    def _read_records(self) -> tuple[list[StoreRecord], list[int]]:
        """Read intact records plus the line numbers of unusable ones."""
        records: list[StoreRecord] = []
        quarantined: list[int] = []
        if not self.path.exists():
            return records, quarantined
        with open(self.path, "r", encoding="utf-8") as fh:
            for lineno, raw in enumerate(fh, start=1):
                stripped = raw.rstrip("\n")
                if not stripped.strip():
                    continue
                try:
                    obj = json.loads(stripped)
                except (ValueError, TypeError):
                    # A torn or corrupt line. Keep it on disk as evidence but do
                    # not pretend it parsed.
                    quarantined.append(lineno)
                    continue
                if not isinstance(obj, dict) or "seq" not in obj or "hash" not in obj:
                    quarantined.append(lineno)
                    continue
                payload = {
                    k: v
                    for k, v in obj.items()
                    if k
                    not in ("schema", "seq", "event_type", "at", "session_id", "prev_hash", "hash")
                }
                records.append(
                    StoreRecord(
                        seq=int(obj["seq"]),
                        event_type=str(obj.get("event_type", "")),
                        at=str(obj.get("at", "")),
                        session_id=str(obj.get("session_id", "")),
                        prev_hash=str(obj.get("prev_hash", "")),
                        hash=str(obj["hash"]),
                        payload=payload,
                    )
                )
        return records, quarantined

    def records(self) -> list[StoreRecord]:
        return self._read_records()[0]

    def verify(self) -> VerifyReport:
        """Recompute the chain and report the first break, if any."""
        records, quarantined = self._read_records()
        expected_prev = GENESIS_HASH
        expected_seq = 1
        for rec in records:
            if rec.seq != expected_seq:
                return VerifyReport(
                    False, len(records), rec.seq,
                    f"secuencia no monotona: se esperaba {expected_seq}, llego {rec.seq}",
                    tuple(quarantined),
                )
            if rec.prev_hash != expected_prev:
                return VerifyReport(
                    False, len(records), rec.seq,
                    "el eslabon prev_hash no coincide con el registro anterior",
                    tuple(quarantined),
                )
            body = {
                "schema": SCHEMA_VERSION,
                "seq": rec.seq,
                "event_type": rec.event_type,
                "at": rec.at,
                "session_id": rec.session_id,
                **rec.payload,
            }
            if _digest(rec.prev_hash, body) != rec.hash:
                return VerifyReport(
                    False, len(records), rec.seq,
                    "el hash del registro no coincide con su contenido",
                    tuple(quarantined),
                )
            expected_prev = rec.hash
            expected_seq += 1
        return VerifyReport(True, len(records), None, "", tuple(quarantined))

    def manifest(self) -> dict:
        """An integrity manifest: counts, first/last hash, verification result."""
        records, quarantined = self._read_records()
        report = self.verify()
        return {
            "path": str(self.path),
            "schema_version": SCHEMA_VERSION,
            "records": len(records),
            "first_seq": records[0].seq if records else None,
            "last_seq": records[-1].seq if records else None,
            "last_hash": records[-1].hash if records else GENESIS_HASH,
            "chain_ok": report.ok,
            "chain_reason": report.reason,
            "quarantined_lines": list(quarantined),
        }


#: Keys the store itself owns. A caller-supplied payload may not use them, or it
#: could overwrite the sequence/hash fields and forge a record.
RESERVED_KEYS = frozenset(
    {"schema", "seq", "event_type", "at", "session_id", "prev_hash", "hash"}
)

#: Keys that hold an *integrity digest* rather than a credential. A 64-hex
#: SHA-256 looks exactly like an opaque secret to the shape-based redactor, so
#: without this a digest of public evidence would be hidden -- and the whole
#: point of recording it is that it can be re-checked later.
_INTEGRITY_KEY_RE = re.compile(
    r"(sha1|sha256|sha512|md5|digest|checksum|integrity|hash)", re.IGNORECASE
)

#: A pure hexadecimal digest of a plausible length.
_HEX_DIGEST_RE = re.compile(r"^[0-9a-fA-F]{32,128}$")


def _is_integrity_digest(key: object, value: object) -> bool:
    """True when ``value`` is a hex digest stored under an integrity key.

    Redaction by sensitive *key name* is applied first elsewhere, so a field
    named ``api_key_hash`` is still hidden; only a genuinely integrity-named
    hex digest is preserved.
    """
    if not isinstance(value, str):
        return False
    return bool(_INTEGRITY_KEY_RE.search(str(key)) and _HEX_DIGEST_RE.match(value))


def _sanitise_payload(value: object, _depth: int = 0) -> object:
    """Recursively sanitise a payload: collapse lines and redact secrets.

    Depth is bounded so a hostile, deeply nested structure cannot exhaust the
    stack; past the limit the value is replaced by a marker rather than followed.
    A reserved key is renamed so it cannot clobber the store's own fields.
    """
    if _depth > 12:
        return "<demasiado profundo>"
    if isinstance(value, dict):
        out: dict = {}
        for k, v in value.items():
            key = _sanitise(k)[:64]
            if key in RESERVED_KEYS:
                key = f"campo_{key}"
            # Redact by *key name* first: a value under ``api_key``/``token``/
            # ``secret``... is a credential whatever it looks like, so it must
            # not survive just because it lacks a recognisable shape.
            if _SENSITIVE_KEY_RE.search(str(k)):
                out[key] = "<redactado>"
            elif _is_integrity_digest(k, v):
                # A hex digest under an integrity key is evidence, not a secret.
                out[key] = v
            else:
                out[key] = _sanitise_payload(v, _depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        return [_sanitise_payload(v, _depth + 1) for v in value]
    if isinstance(value, bool) or isinstance(value, int) or isinstance(value, float):
        return value
    if value is None:
        return None
    # A string (or anything else) becomes a single redacted line.
    return _sanitise_redacted(str(value))


def verify_file(path: str | os.PathLike[str]) -> VerifyReport:
    """Convenience: verify a store file without opening it for writing."""
    store = ForensicStore(path)
    return store.verify()


def sanitise_payload(value: object) -> object:
    """Public alias for the store's payload sanitiser (used by callers/tests)."""
    return _sanitise_payload(value)


__all__ = [
    "ForensicStore",
    "GENESIS_HASH",
    "RESERVED_KEYS",
    "SCHEMA_VERSION",
    "StoreRecord",
    "VerifyReport",
    "sanitise_payload",
    "verify_file",
]
