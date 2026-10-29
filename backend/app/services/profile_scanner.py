"""Free Fire UID scanner: a clean, read-only profile view.

The product promise is "type only a UID and see who that is". This service
turns the existing read-only profile pipeline into the small, flat structure a
premium web/mobile client wants to render — nickname, level, region, equipped
cosmetics — **without** inventing a single value.

Rules it inherits and must not break
------------------------------------
* **Read-only.** It issues reads through the active profile source; it never
  dispatches a like and never sends a player credential.
* **Never guess.** A region is ``confirmada`` only when a resolver returned a
  single code. Otherwise it is ``declarada`` (the caller supplied it),
  ``ambigua`` (a cluster holds several codes) or ``desconocida``. It is never
  defaulted to ``BR``.
* **Never invent data.** A field the source did not return is ``None`` with an
  explicit status, not a plausible-looking placeholder.
* **Label sample data.** When the active source returns sample data (the
  offline source does), ``data_status`` says ``simulado`` and ``is_real_data``
  is ``False``; a client must not present it as a real player.

The service performs no I/O of its own: it delegates to
:class:`app.galaxy.GalaxyService`, which owns the source, the cache and the
concurrency cap.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from ..galaxy import GalaxyService, get_galaxy_service
from ..player_profile import ProfileErrorCode, ProfileFetch, ProfileFetchStatus
from ..providers import active_resolver
from ..providers.profile import ResolutionStatus
from ..validation import ValidationError, normalize_region, normalize_uid

#: Region provenance labels. Kept identical to the public portal's vocabulary so
#: the two surfaces never disagree about what "confirmada" means.
REGION_CONFIRMADA = "confirmada"
REGION_DECLARADA = "declarada"
REGION_AMBIGUA = "ambigua"
REGION_DESCONOCIDA = "desconocida"

#: Validation-error code -> profile error code. Mirrors ``main._VALIDATION_ERROR_CODE``
#: so a malformed UID is reported the same way on every surface.
_VALIDATION_ERROR_CODE: dict[str, str] = {
    "uid_invalido": ProfileErrorCode.UID_INVALIDO.value,
    "region_invalida": ProfileErrorCode.REGION_INVALIDA.value,
}


def _validation_error_code(exc: ValidationError) -> str:
    return _VALIDATION_ERROR_CODE.get(
        getattr(exc, "code", ""), ProfileErrorCode.SOLICITUD_INVALIDA.value
    )


@dataclass
class EquippedView:
    """One equipped item, as the client should render it."""

    slot: str
    item_id: str
    name: str | None = None
    category: str | None = None
    rarity: str | None = None
    catalog_known: bool = False
    #: Catalog reference image URL, when the id is known. ``None`` means the
    #: client must render its fallback icon — never a broken image.
    image_url: str | None = None

    def to_dict(self) -> dict:
        return {
            "slot": self.slot,
            "item_id": self.item_id,
            "name": self.name,
            "category": self.category,
            "rarity": self.rarity,
            "catalog_known": self.catalog_known,
            "image_url": self.image_url,
        }


@dataclass
class ScanResult:
    """A flat, honest view of one UID.

    Every "unknown" is explicit. ``nickname``/``level`` are ``None`` when the
    source did not return them, and ``data_status`` says whether the whole
    payload is real, sample, or absent.
    """

    uid: str
    region: str | None = None
    region_status: str = REGION_DESCONOCIDA
    region_note: str = ""
    candidate_regions: tuple[str, ...] = ()
    #: Whether a usable profile actually came back.
    found: bool = False
    #: ``real_verificado`` | ``simulado`` | ``no_disponible`` (see ProfileDataStatus).
    data_status: str = "no_disponible"
    nickname: str | None = None
    level: int | None = None
    likes: int | None = None
    #: A small, honest rank summary for the premium card. Only keys the source
    #: actually answered are present; a hidden rank is reported as ``oculto``
    #: rather than shown, and a missing one is simply absent (never ``0``).
    ranks: dict[str, str] = field(default_factory=dict)
    equipped: list[EquippedView] = field(default_factory=list)
    sections: dict[str, str] = field(default_factory=dict)
    source: str = ""
    is_real_data: bool = False
    detail: str = ""
    error_code: str | None = None
    cache: dict = field(default_factory=dict)
    consulted_at: str | None = None

    def to_dict(self) -> dict:
        return {
            "uid": self.uid,
            "region": self.region,
            "region_status": self.region_status,
            "region_note": self.region_note,
            "candidate_regions": list(self.candidate_regions),
            "found": self.found,
            "data_status": self.data_status,
            "nickname": self.nickname,
            "level": self.level,
            "likes": self.likes,
            "ranks": dict(self.ranks),
            "equipped": [item.to_dict() for item in self.equipped],
            "sections": dict(self.sections),
            "source": self.source,
            "is_real_data": self.is_real_data,
            "detail": self.detail,
            "error_code": self.error_code,
            "cache": dict(self.cache),
            "consulted_at": self.consulted_at,
        }


def _field_value(field_obj) -> object | None:
    """The value of a :class:`Field`, or ``None`` when it is not known.

    ``Field.known`` already requires ``status == disponible`` *and* a non-None
    value, so an absent/private/not-queried field yields ``None`` here rather
    than a misleading empty value.
    """
    if field_obj is None or not getattr(field_obj, "known", False):
        return None
    return field_obj.value


def _as_int(value: object) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return None


def _rank_summary(profile) -> dict[str, str]:
    """A tiny, honest BR/CS rank summary for the premium card.

    Three rules, all inherited from the GALAXY phase:

    * A field the source did not answer is **omitted**, never rendered as ``0``
      or as a placeholder rank.
    * When the game says a rank is hidden (``showBrRank``/``showCsRank`` is a
      falsy code), the value is ``oculto``: we say the player conceals it
      instead of printing a rank they chose not to show.
    * Rank values are raw game codes (the numeric rank index). They are shown
      as-is because the code -> name mapping is not confirmed by official
      documentation; we do not invent labels like "Heroico".
    """
    show_br = _field_value(getattr(profile, "show_br_rank", None))
    show_cs = _field_value(getattr(profile, "show_cs_rank", None))

    def _flag_hidden(flag: object) -> bool:
        # The game returns 0/False for "hidden"; a missing flag is not "hidden",
        # it is simply unknown, so only an explicit falsy code hides the rank.
        return flag is not None and not flag

    out: dict[str, str] = {}
    br = _as_int(_field_value(getattr(profile, "br_rank", None)))
    if br is not None:
        out["br"] = "oculto" if _flag_hidden(show_br) else str(br)
    cs = _as_int(_field_value(getattr(profile, "cs_rank", None)))
    if cs is not None:
        out["cs"] = "oculto" if _flag_hidden(show_cs) else str(cs)
    return out


def _empty_cache() -> dict:
    return {"hit": False, "ttl_seconds": 0}


class ProfileScanner:
    """Read-only UID scanner over a :class:`GalaxyService`."""

    def __init__(self, galaxy: GalaxyService | None = None) -> None:
        self._galaxy = galaxy

    @property
    def galaxy(self) -> GalaxyService:
        return self._galaxy if self._galaxy is not None else get_galaxy_service()

    # ------------------------------------------------------------------ #
    # Region resolution
    # ------------------------------------------------------------------ #
    def _resolve_region(
        self, uid: str, declared: str
    ) -> tuple[str, str, str, tuple[str, ...]]:
        """Return ``(region, region_status, note, candidates)``.

        A caller-supplied region is ``declarada``, never ``confirmada``. With no
        caller input, the active resolver is consulted; its verdict is reported
        as-is and never overridden by a guess.
        """
        if declared:
            return (
                declared,
                REGION_DECLARADA,
                "Region indicada por el solicitante; no verificada por una fuente.",
                (),
            )

        result = active_resolver().resolve(uid)
        if result.status is ResolutionStatus.RESUELTA and result.region:
            return (
                result.region,
                REGION_CONFIRMADA,
                f"Region resuelta por una fuente de deteccion ({result.source}).",
                tuple(result.candidate_regions),
            )
        if result.status is ResolutionStatus.AMBIGUA:
            return (
                "",
                REGION_AMBIGUA,
                result.detail,
                tuple(result.candidate_regions),
            )
        return (
            "",
            REGION_DESCONOCIDA,
            result.detail or "No se pudo determinar la region a partir del UID.",
            tuple(result.candidate_regions),
        )

    # ------------------------------------------------------------------ #
    # Scanning
    # ------------------------------------------------------------------ #
    def scan(self, uid: object, region: object = "") -> ScanResult:
        """Scan one UID. Never raises for an expected condition.

        A malformed UID, an ambiguous region and an unreachable source are all
        normal outcomes and come back as a :class:`ScanResult` with an explicit
        status, so the caller can render them without a try/except.
        """
        now = dt.datetime.now(dt.timezone.utc).isoformat()

        try:
            norm_uid = normalize_uid(uid)
        except ValidationError as exc:
            return ScanResult(
                uid=str(uid)[:32],
                region=None,
                region_status=REGION_DESCONOCIDA,
                region_note="UID invalido: no se consulto ninguna fuente.",
                found=False,
                data_status="no_disponible",
                detail=exc.message,
                error_code=_validation_error_code(exc),
                cache=_empty_cache(),
                consulted_at=now,
            )

        declared = ""
        if region not in (None, ""):
            try:
                declared = normalize_region(region)
            except ValidationError as exc:
                return ScanResult(
                    uid=norm_uid,
                    region=None,
                    region_status=REGION_DESCONOCIDA,
                    region_note=exc.message,
                    found=False,
                    data_status="no_disponible",
                    detail=exc.message,
                    error_code=_validation_error_code(exc),
                    cache=_empty_cache(),
                    consulted_at=now,
                )

        resolved_region, region_status, region_note, candidates = self._resolve_region(
            norm_uid, declared
        )

        fetch, cache_info = self.galaxy.fetch_profile(norm_uid, resolved_region)
        return self._build(
            norm_uid,
            resolved_region,
            region_status,
            region_note,
            candidates,
            fetch,
            cache_info,
            consulted_at=now,
        )

    # ------------------------------------------------------------------ #
    # Shaping
    # ------------------------------------------------------------------ #
    def _build(
        self,
        uid: str,
        region: str,
        region_status: str,
        region_note: str,
        candidates: tuple[str, ...],
        fetch: ProfileFetch,
        cache_info: dict,
        *,
        consulted_at: str,
    ) -> ScanResult:
        source = self.galaxy.source
        profile = fetch.profile
        is_real = bool(source.returns_real_data and fetch.has_real_profile)

        equipped: list[EquippedView] = []
        sections: dict[str, str] = {}
        nickname = None
        level = None
        likes = None
        ranks: dict[str, str] = {}

        if profile is not None:
            nickname = _field_value(profile.nickname)
            level = _as_int(_field_value(profile.level))
            likes = _as_int(_field_value(profile.likes))
            ranks = _rank_summary(profile)
            sections = dict(profile.sections)
            for item in profile.equipped:
                data = self.galaxy.catalog.enrich(item.item_id, slot=item.slot)
                equipped.append(
                    EquippedView(
                        slot=item.slot,
                        item_id=item.item_id,
                        name=item.name,
                        category=item.category,
                        rarity=item.rarity,
                        catalog_known=item.catalog_known,
                        image_url=(
                            data.get("image_url") if item.catalog_known else None
                        ),
                    )
                )

        # The region we report is the one the scan actually used (declared or
        # resolved). A region we could not confirm must never surface as a code:
        # a sample payload carries a demo region, and without real evidence we
        # drop it so no client can mistake it for a detected answer. This mirrors
        # the public portal's rule.
        region_value: str | None = region or None
        if region_status in (REGION_AMBIGUA, REGION_DESCONOCIDA) and not is_real:
            region_value = None

        note = region_note
        # A mismatch between the region used and the region the source reported
        # is evidence, not noise: state it instead of overwriting either value.
        if region and fetch.region and region.strip().upper() != fetch.region.strip().upper():
            note = (
                (note + " " if note else "")
                + f"La fuente reporto la region '{fetch.region}', distinta de la "
                f"usada '{region}'. No se sustituye una por otra."
            )

        return ScanResult(
            uid=fetch.uid or uid,
            region=region_value,
            region_status=region_status,
            region_note=note,
            candidate_regions=candidates,
            found=fetch.found,
            data_status=fetch.data_status(returns_real_data=source.returns_real_data),
            nickname=nickname,
            level=level,
            likes=likes,
            ranks=ranks,
            equipped=equipped,
            sections=sections,
            source=source.key,
            is_real_data=is_real,
            detail=fetch.detail,
            error_code=fetch.error_code,
            cache=dict(cache_info or _empty_cache()),
            consulted_at=consulted_at,
        )


def scan_uid(uid: object, region: object = "", *, galaxy: GalaxyService | None = None) -> ScanResult:
    """Convenience wrapper: scan ``uid`` with a fresh :class:`ProfileScanner`."""
    return ProfileScanner(galaxy).scan(uid, region)


__all__ = [
    "REGION_AMBIGUA",
    "REGION_CONFIRMADA",
    "REGION_DECLARADA",
    "REGION_DESCONOCIDA",
    "EquippedView",
    "ProfileScanner",
    "ScanResult",
    "scan_uid",
]
