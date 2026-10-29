"""Normalized, honest readings for the profile observer (M52).

A :class:`Reading` is one attempt to read the *target* player's profile counter,
reduced to the fields a forensic log needs. It is built from a
:class:`~app.player_profile.ProfileFetch` by :func:`reading_from_fetch`, which
copies only what the source actually provided: a missing nickname is ``None``,
never ``""`` pretending to be an answer, and a missing counter is ``None``, never
``0``.

Honesty rules, mirroring the M45-M51 line
-----------------------------------------
* **A successful HTTP call is not a valid reading.** ``status`` is
  ``VALIDA`` only when the fetch carried a usable profile *and* the counter
  field was available. A 200 with an error body, a partial profile, or a
  counter the source did not expose are all ``PARCIAL``/``SIN_DATO``/``ERROR``.
* **Identity is data, not an assumption.** ``reported_uid`` and its issuer come
  from the payload. A reading whose reported identity differs from the target
  is flagged ``identity_mismatch`` and can never count as a valid reading of
  that UID.
* **Provenance is explicit.** ``ReadingProvenance`` says where the bytes came
  from: a real authorized API, a cache, a sample fixture, a local sandbox, or a
  human. Nothing is inferred from the value.
* **Freshness travels with the reading.** ``observed_at`` is when the *data* was
  read (the fetch's ``fetched_at``), not when this module ran, so a cached
  reading ages honestly.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import Enum

from .player_profile import (
    FieldStatus,
    ProfileErrorCode,
    ProfileFetch,
    ProfileFetchStatus,
)


class ReadingProvenance(str, Enum):
    """Where a reading's bytes came from. Never inferred from the value."""

    #: A real, authorized remote source returned a profile.
    REAL = "real"
    #: Served from a local cache; may be older than it looks.
    CACHE = "cache"
    #: A development sample / fixture. Never a real player.
    SAMPLE = "sample"
    #: A local loopback test double (the read-only profile sandbox).
    SANDBOX = "sandbox"
    #: A human transcribed it (screenshot, manual check).
    MANUAL = "manual"


class ReadingStatus(str, Enum):
    """What this reading actually is, in one field."""

    #: A usable profile with an available counter.
    VALIDA = "valida"
    #: A profile came back but something about it is incomplete.
    PARCIAL = "parcial"
    #: A profile came back but carried no usable counter.
    SIN_DATO = "sin_dato"
    #: The source reported an error (auth, rate limit, timeout, 5xx...).
    ERROR = "error"
    #: The source was never consulted (not configured, region missing).
    NO_CONSULTADO = "no_consultado"


#: How old a reading may be before it is flagged stale, in seconds.
DEFAULT_STALE_AFTER_SECONDS = 900


@dataclass(frozen=True)
class Reading:
    """One counter reading of the target profile, with its provenance."""

    #: The UID the observer was asked to watch.
    target_uid: str
    #: The account id the *payload* reported, and its issuer. Empty when the
    #: source did not say.
    reported_uid: str = ""
    reported_uid_issuer: str = ""
    #: The region the payload declared, and the one the caller asked for.
    region: str = ""
    requested_region: str = ""
    #: The counter, or ``None`` when it could not be read. Never 0 by default.
    likes: int | None = None
    nickname: str | None = None
    level: int | None = None
    #: When the *data* was read (UTC).
    observed_at: dt.datetime = field(
        default_factory=lambda: dt.datetime.now(dt.timezone.utc)
    )
    status: ReadingStatus = ReadingStatus.NO_CONSULTADO
    provenance: ReadingProvenance = ReadingProvenance.SAMPLE
    #: The source key and the documented endpoint that was used, if any.
    source: str = ""
    endpoint: str = ""
    #: Transport facts.
    http_status: int | None = None
    latency_ms: int | None = None
    error_code: str = ""
    #: Honest flags.
    identity_mismatch: bool = False
    region_mismatch: bool = False
    stale: bool = False
    incomplete: bool = False
    inconsistent: bool = False
    #: True when the value came from the source's own cache rather than a live
    #: read. Informational; never used to *deny* a reading by itself.
    from_cache: bool = False
    #: Short, human note. Already safe to display; contains no secret.
    note: str = ""

    @property
    def is_usable(self) -> bool:
        """A valid reading of the target: identity matches, counter present.

        A sample/sandbox reading can still be *usable for the lab* (it exercises
        the pipeline), but it is never usable as real evidence. Callers that need
        real evidence must additionally check :attr:`is_real`.
        """
        return (
            self.status is ReadingStatus.VALIDA
            and self.likes is not None
            and not self.identity_mismatch
        )

    @property
    def is_real(self) -> bool:
        """True only for a reading from a real, authorized remote source."""
        return self.provenance is ReadingProvenance.REAL and self.is_usable

    def age_seconds(self, now: dt.datetime | None = None) -> float:
        ref = now or dt.datetime.now(dt.timezone.utc)
        observed = self.observed_at
        if observed.tzinfo is None:
            observed = observed.replace(tzinfo=dt.timezone.utc)
        return (ref - observed).total_seconds()

    def to_dict(self) -> dict:
        return {
            "target_uid": self.target_uid,
            "reported_uid": self.reported_uid,
            "reported_uid_issuer": self.reported_uid_issuer,
            "region": self.region,
            "requested_region": self.requested_region,
            "likes": self.likes,
            "nickname": self.nickname,
            "level": self.level,
            "observed_at": self.observed_at.astimezone(dt.timezone.utc).isoformat(),
            "status": self.status.value,
            "provenance": self.provenance.value,
            "source": self.source,
            "endpoint": self.endpoint,
            "http_status": self.http_status,
            "latency_ms": self.latency_ms,
            "error_code": self.error_code,
            "identity_mismatch": self.identity_mismatch,
            "region_mismatch": self.region_mismatch,
            "stale": self.stale,
            "incomplete": self.incomplete,
            "inconsistent": self.inconsistent,
            "from_cache": self.from_cache,
            "note": self.note,
        }


#: Error codes that mean "we could not consult", not "the source failed".
_NOT_CONSULTED_CODES = frozenset(
    {
        ProfileErrorCode.FUENTE_NO_CONFIGURADA.value,
        ProfileErrorCode.REGION_REQUERIDA.value,
    }
)


def _provenance_for(returns_real_data: bool, from_cache: bool, source_key: str) -> ReadingProvenance:
    """Decide a reading's provenance from the *source*, never from its value."""
    key = (source_key or "").lower()
    if "sandbox" in key:
        return ReadingProvenance.SANDBOX
    if not returns_real_data:
        return ReadingProvenance.SAMPLE
    if from_cache:
        return ReadingProvenance.CACHE
    return ReadingProvenance.REAL


def reading_from_fetch(
    fetch: ProfileFetch,
    *,
    target_uid: str,
    returns_real_data: bool,
    now: dt.datetime | None = None,
    stale_after_seconds: int = DEFAULT_STALE_AFTER_SECONDS,
    from_cache: bool = False,
    endpoint: str = "",
) -> Reading:
    """Build a :class:`Reading` from a fetch, copying only what it provided.

    ``returns_real_data`` is the *source's* declared capability and must be
    passed explicitly, so a sample source can never be relabelled real by
    accident. ``from_cache`` is likewise explicit.
    """
    when = now or dt.datetime.now(dt.timezone.utc)
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    profile = fetch.profile
    source_key = profile.source if profile is not None else ""
    provenance = _provenance_for(returns_real_data, from_cache, source_key)

    # The moment the data was read, not the moment we interpreted it.
    observed_at = when
    if profile is not None and profile.fetched_at is not None:
        observed_at = profile.fetched_at
        if observed_at.tzinfo is None:
            observed_at = observed_at.replace(tzinfo=dt.timezone.utc)

    reported_uid = ""
    issuer = ""
    region = ""
    likes: int | None = None
    nickname: str | None = None
    level: int | None = None
    if profile is not None:
        reported_uid = str(getattr(profile, "reported_uid", "") or "").strip()
        issuer = str(getattr(profile, "reported_uid_issuer", "") or "").strip().lower()
        if profile.region is not None and profile.region.known:
            region = str(profile.region.value).strip().upper()[:8]
        if profile.likes is not None and profile.likes.status is FieldStatus.DISPONIBLE:
            value = profile.likes.value
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                likes = value
        if profile.nickname is not None and profile.nickname.known:
            nickname = str(profile.nickname.value)[:64]
        if profile.level is not None and profile.level.known:
            value = profile.level.value
            if isinstance(value, int) and not isinstance(value, bool):
                level = value

    requested_region = (fetch.requested_region or fetch.region or "").strip().upper()[:8]
    identity_mismatch = bool(
        reported_uid and reported_uid != str(target_uid).strip()
    )
    region_mismatch = bool(
        requested_region and region and requested_region != region
    )

    # Status: derived from what actually came back, not from the HTTP code.
    #
    # A partial *profile* is not a partial *counter* (see app/counter_source.py):
    # the like counter is a single field, and when it is available the reading
    # is complete even if unrelated sections (clan, pet...) were missing. What
    # *does* make a reading partial is an identity problem: we cannot attribute
    # the value to the target UID.
    identity_unknown = returns_real_data and not reported_uid
    if fetch.error_code in _NOT_CONSULTED_CODES:
        status = ReadingStatus.NO_CONSULTADO
    elif fetch.status in (ProfileFetchStatus.NO_ENCONTRADO, ProfileFetchStatus.ERROR):
        status = ReadingStatus.ERROR
    elif profile is None:
        status = ReadingStatus.SIN_DATO
    elif likes is None:
        status = ReadingStatus.SIN_DATO
    elif identity_mismatch or identity_unknown:
        status = ReadingStatus.PARCIAL
    else:
        status = ReadingStatus.VALIDA

    age = (when - observed_at).total_seconds()
    stale = age > stale_after_seconds
    incomplete = fetch.status is ProfileFetchStatus.PARCIAL
    inconsistent = identity_mismatch or identity_unknown

    note = _note_for(status, fetch, identity_mismatch, region_mismatch, stale)
    return Reading(
        target_uid=str(target_uid).strip(),
        reported_uid=reported_uid,
        reported_uid_issuer=issuer,
        region=region,
        requested_region=requested_region,
        likes=likes,
        nickname=nickname,
        level=level,
        observed_at=observed_at,
        status=status,
        provenance=provenance,
        source=source_key,
        endpoint=endpoint,
        http_status=fetch.http_status,
        latency_ms=fetch.latency_ms,
        error_code=fetch.error_code or "",
        identity_mismatch=identity_mismatch,
        region_mismatch=region_mismatch,
        stale=stale,
        incomplete=incomplete,
        inconsistent=inconsistent,
        from_cache=from_cache,
        note=note,
    )


def _note_for(
    status: ReadingStatus,
    fetch: ProfileFetch,
    identity_mismatch: bool,
    region_mismatch: bool,
    stale: bool,
) -> str:
    """A short, honest note. Explains the status; never invents data."""
    bits: list[str] = []
    if status is ReadingStatus.NO_CONSULTADO:
        bits.append("La fuente no se consulto (sin configurar o sin region).")
    elif status is ReadingStatus.ERROR:
        bits.append(f"La fuente devolvio un error ({fetch.error_code or fetch.status.value}).")
    elif status is ReadingStatus.SIN_DATO:
        bits.append("La respuesta no trae un contador utilizable.")
    elif status is ReadingStatus.PARCIAL:
        bits.append("La identidad de la lectura no se puede atribuir al UID objetivo.")
    else:
        bits.append("Lectura valida del contador.")
    if identity_mismatch:
        bits.append("La identidad reportada no coincide con el UID objetivo.")
    if region_mismatch:
        bits.append("La region reportada difiere de la solicitada (informativo).")
    if stale:
        bits.append("La lectura es antigua.")
    return " ".join(bits)


__all__ = [
    "DEFAULT_STALE_AFTER_SECONDS",
    "Reading",
    "ReadingProvenance",
    "ReadingStatus",
    "reading_from_fetch",
]
