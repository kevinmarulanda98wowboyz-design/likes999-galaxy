"""Bridge from a read-only profile fetch to a counter observation (M46).

The verification engine (``app/verification.py``) can confirm a delivery only
from two *independent* counter readings. Until now nothing turned a profile read
into such a reading: the operator had to POST an observation by hand. This module
closes that gap with pure, offline logic: given a :class:`ProfileFetch` it
produces a :class:`CounterObservationCandidate`, honestly labelled.

Why this is the legitimate half of the mechanism
-------------------------------------------------
Reading a profile counter is a **read**. It changes nothing, needs no player
credential and no guest farm, and is exactly the independent channel the engine
requires. The *write* half —making the counter move— is the part that has no
authorized interface today (M45). So this bridge makes the half we *can* do
legitimately fully automatic, and leaves the write half fail-closed.

Honesty rules encoded here
--------------------------
* A candidate is **eligible for confirmation** only when the fetch is complete
  (or explicitly partial), the profile carries a known like counter, and the
  source declares it returns **real** data. A sample/offline source is never
  eligible, so it can never masquerade as a real reading.
* A missing counter yields ``likes=None`` and ``eligible=False`` — never ``0``.
* Nothing here performs network I/O or dispatch; it only interprets an object.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .player_profile import FieldStatus, ProfileFetch, ProfileFetchStatus
from .verification import Observation, ObservationSource

#: Sources whose readings the engine treats as independent of the dispatch path.
INDEPENDENT_SOURCE = ObservationSource.PROFILE_READ


@dataclass(frozen=True)
class CounterObservationCandidate:
    """A counter reading derived from a profile fetch, with its honest status."""

    uid: str
    region: str
    #: The region the caller *asked* for, kept apart from :attr:`region` (what
    #: the profile itself reported). They are different facts; only the profile's
    #: own region is authoritative, so a mismatch is surfaced, never resolved.
    requested_region: str
    #: True when the profile reported a different region than the one requested.
    #: Informational: the reading still belongs to the matched UID.
    region_mismatch: bool
    #: The measured counter, or ``None`` when it could not be read.
    likes: int | None
    #: Always ``profile_read``: the only independent source this bridge produces.
    source: str
    source_detail: str
    #: True only when this reading may take part in a *confirmation*.
    eligible_for_confirmation: bool
    #: True when the *counter reading itself* is partial. A counter whose field
    #: is ``disponible`` is complete, so this is normally ``False`` even when
    #: unrelated profile sections are missing.
    partial: bool
    #: True when the underlying fetch was flagged partial (other sections
    #: missing). Informational: a partial *profile* is not a partial *counter*,
    #: so this never blocks a reading by itself. It is surfaced for audit.
    fetch_partial: bool
    observed_at: dt.datetime
    reason: str

    def to_observation(self) -> Observation | None:
        """Return an :class:`Observation`, or ``None`` when there is none.

        Returns ``None`` unless the candidate is eligible for confirmation and
        carries a value. This is the fail-closed rule: an ineligible reading
        (sample source, missing counter) can never become an observation that
        the engine might later treat as evidence.
        """
        if not self.eligible_for_confirmation or self.likes is None:
            return None
        return Observation(
            uid=self.uid,
            region=self.region,
            likes=self.likes,
            source=INDEPENDENT_SOURCE,
            source_detail=self.source_detail,
            observed_at=self.observed_at,
            partial=self.partial,
        )


def observe_counter(
    fetch: ProfileFetch,
    *,
    uid: str,
    region: str = "",
    now: dt.datetime | None = None,
    returns_real_data: bool = True,
) -> CounterObservationCandidate:
    """Turn a profile fetch into a counter observation candidate.

    ``returns_real_data`` must reflect the *source*: pass ``False`` for a sample
    or offline source. It is an explicit argument (not inferred) so a caller
    cannot silently promote sample data into a real reading.

    Identity is checked, not assumed: the reading is only eligible when the
    profile the source returned actually belongs to the ``uid`` we asked about.
    A source that answers with a different account's profile is refused, so a
    reading can never be attributed to the wrong player.

    Freshness is preserved, not reset: the reading is timestamped with when the
    *profile was read* (``fetched_at``), not when this function ran. A cached or
    delayed fetch therefore ages honestly and cannot be presented as a fresh
    reading that confirms a delivery.
    """
    when = now or dt.datetime.now(dt.timezone.utc)
    requested = (region or "").upper()[:8]
    detail = ""
    profile = fetch.profile
    if profile is not None:
        detail = f"{profile.source or 'desconocida'}"
    detail = f"{detail}; estado={fetch.status.value}"[:128]

    # The profile's own region is authoritative; the requested one is kept apart.
    profile_region = ""
    if profile is not None and profile.region is not None:
        value = profile.region.value
        if isinstance(value, str) and value.strip():
            profile_region = value.strip().upper()[:8]
    effective_region = profile_region or (fetch.region or "").upper()[:8]
    region_mismatch = bool(requested and profile_region and requested != profile_region)

    # The moment the *data* was read, not the moment we interpreted it. Falling
    # back to ``when`` only when the source did not timestamp its fetch.
    observed_at = when
    if profile is not None and profile.fetched_at is not None:
        observed_at = profile.fetched_at
        if observed_at.tzinfo is None:
            observed_at = observed_at.replace(tzinfo=dt.timezone.utc)

    def _reject(reason: str, likes: int | None = None, partial: bool = False):
        return CounterObservationCandidate(
            uid=uid,
            region=effective_region,
            requested_region=requested,
            region_mismatch=region_mismatch,
            likes=likes,
            source=INDEPENDENT_SOURCE.value,
            source_detail=detail,
            eligible_for_confirmation=False,
            partial=partial,
            fetch_partial=fetch.status is ProfileFetchStatus.PARCIAL,
            observed_at=observed_at,
            reason=reason,
        )

    if fetch.status in (ProfileFetchStatus.NO_ENCONTRADO, ProfileFetchStatus.ERROR):
        return _reject(f"La consulta de perfil no devolvio datos ({fetch.status.value}).")
    if profile is None:
        return _reject("La consulta no incluye un perfil.")

    # Identity check: the profile must be the one we asked for. The parser keeps
    # the service-reported account id in ``reported_uid``; comparing it (not the
    # requested ``uid``, which is what the parser used to overwrite) is what
    # actually catches a source answering about a different account. Without
    # this, a delivery to one player could be "confirmed" by another's counter.
    reported = str(getattr(profile, "reported_uid", "") or "").strip()
    issuer = str(getattr(profile, "reported_uid_issuer", "") or "").strip().lower()

    # A linked social account id is not a Free Fire UID. They come from
    # different issuers, so a reading whose reported identity belongs to another
    # issuer cannot speak about this UID -- linking or logging in is not
    # evidence about the game account. Refuse it explicitly.
    if reported and issuer and issuer != "free_fire":
        return _reject(
            "La identidad reportada pertenece a otro emisor "
            f"({issuer}); no identifica al UID de Free Fire."
        )

    if reported and reported != str(uid).strip():
        return _reject(
            "El perfil devuelto pertenece a otro UID; no se puede atribuir a esta consulta."
        )

    # Fail closed on absent identity: a source that claims real data must be
    # able to say *which* account it answered about. Without a verifiable
    # identity the reading may be recorded, but it must never confirm a
    # delivery -- that is exactly how an unverifiable value could otherwise be
    # mistaken for proof.
    if returns_real_data and not reported:
        return _reject(
            "La fuente declara datos reales pero no reporta la identidad del "
            "perfil; la lectura no es confirmable."
        )

    likes_field = profile.likes
    if likes_field is None or likes_field.status is not FieldStatus.DISPONIBLE:
        status = likes_field.status.value if likes_field is not None else "ausente"
        return _reject(f"El contador no esta disponible en la fuente ({status}).")
    value = likes_field.value
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        return _reject("El contador leido no es un entero no negativo utilizable.")

    # The counter field being ``disponible`` is what makes the *reading*
    # complete. A partial *profile* (other sections missing) does not make the
    # counter value itself partial, so it is recorded separately and does not
    # block confirmation.
    if not returns_real_data:
        return _reject(
            "La fuente declara datos de muestra/offline; no puede confirmar una entrega real.",
            likes=value,
        )

    return CounterObservationCandidate(
        uid=uid,
        region=effective_region,
        requested_region=requested,
        region_mismatch=region_mismatch,
        likes=value,
        source=INDEPENDENT_SOURCE.value,
        source_detail=detail,
        eligible_for_confirmation=True,
        partial=False,
        fetch_partial=fetch.status is ProfileFetchStatus.PARCIAL,
        observed_at=observed_at,
        reason="Lectura de perfil independiente; utilizable para verificar.",
    )
