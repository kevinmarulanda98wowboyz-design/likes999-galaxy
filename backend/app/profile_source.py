"""Read-only profile *sources* and the service that normalizes them.

A "source" is a read-only profile provider. The shipped ones are:

* :class:`OfflineSampleProfileSource` — deterministic sample data for tests and
  offline demos. It is labelled as sample data everywhere it surfaces and it is
  the default, so nothing hits the network by accident.
* :class:`HttpProfileSource` — a real HTTP client for a *documented*,
  read-only profile endpoint. It ships **disabled**: it does nothing until both
  a base URL and an API key are configured, and it only ever issues ``GET``.

Both are parsed by :func:`parse_documented_profile`, which understands the
field names used by the public Free Fire profile APIs we audited
(``basicInfo``/``profileInfo``/``clanBasicInfo``/``petInfo``/``socialInfo``).
Because those names are third-party and can change, the parser is tolerant of
case and snake_case, and every field it cannot find is reported as missing
rather than defaulted.
"""

from __future__ import annotations

import abc
import datetime as dt
import json
import time

from .catalog import ItemCatalog
from .player_profile import (
    EquippedItem,
    Field,
    FieldStatus,
    MISSING,
    PlayerProfile,
    ProfileErrorCode,
    ProfileFetch,
    ProfileFetchStatus,
    Slot,
    _field,
    _not_queried,
    infer_slot,
    pick,
    pick_int,
)

#: Player profile sections a source may expose.
SECTION_BASIC = "basico"
SECTION_SOCIAL = "social"
SECTION_RANKS = "ranks"
SECTION_CLAN = "clan"
SECTION_PET = "mascota"
SECTION_EQUIPMENT = "equipamiento"
SECTION_CREDIT = "credito"


class ProfileSourceError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _is_timeout(exc: BaseException) -> bool:
    """Best-effort check for a timeout across HTTP libraries.

    We do not import httpx here (it is optional), so the check is by class name
    and the standard ``TimeoutError``. A timeout is worth naming separately
    because it is transient and the caller may retry, unlike a refused
    credential.
    """
    if isinstance(exc, TimeoutError):
        return True
    return any("timeout" in klass.__name__.lower() for klass in type(exc).__mro__)


class ProfileSource(abc.ABC):
    """Interface for a read-only player profile source."""

    key: str = "abstract"
    display_name: str = "Abstract source"
    version: str = "0"
    #: True when the source performs network calls.
    is_remote: bool = False
    #: True when the source can return a *real* player's data.
    returns_real_data: bool = False
    #: True when the source needs the region as an input (documented APIs do).
    requires_region: bool = True

    @abc.abstractmethod
    def fetch(self, uid: str, region: str = "") -> ProfileFetch:
        """Return a normalized profile. Must not raise for expected failures."""

    @property
    def configured(self) -> bool:
        """True when the source is ready to answer right now.

        A remote source with no base URL/key is *real* by design but not
        *usable*: it can only report ``fuente_no_configurada``. The two facts are
        distinct, and a UI that conflates them would advertise a live profile
        feed while serving nothing.
        """
        return True

    def describe(self) -> dict:
        return {
            "key": self.key,
            "display_name": self.display_name,
            "version": self.version,
            "is_remote": self.is_remote,
            "returns_real_data": self.returns_real_data,
            "requires_region": self.requires_region,
            "configured": self.configured,
        }


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #
def _epoch_to_iso(raw: object) -> object:
    """Convert an epoch-seconds value (str or int) to an ISO-8601 UTC string."""
    value = raw
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return MISSING
        if not (text.isdigit() or (text.startswith("-") and text[1:].isdigit())):
            return MISSING
        value = int(text)
    if not isinstance(value, int) or isinstance(value, bool):
        return MISSING
    # Guard against values that are obviously not timestamps (e.g. a level).
    if value <= 0 or value > 4102444800:  # year 2100
        return MISSING
    try:
        return dt.datetime.fromtimestamp(value, tz=dt.timezone.utc).isoformat()
    except (OverflowError, OSError, ValueError):
        return MISSING


def _strip_prefix(raw: object, prefix: str) -> object:
    """``Gender_MALE`` -> ``MALE``. Leaves other values untouched."""
    if not isinstance(raw, str):
        return raw if raw is not None else MISSING
    text = raw.strip()
    if text.startswith(prefix):
        return text[len(prefix) :] or MISSING
    return text or MISSING


def _provider_error_envelope(payload: dict) -> tuple[str, str] | None:
    """Detect a provider *error* body served with an HTTP 200 status.

    A 2xx only means the transport succeeded. Providers in this ecosystem
    (Free Fire Community API among them) answer some failures with ``200`` and a
    body like ``{"success": false, "error": "...", "code": "AUTH_001"}``. Parsing
    such a body as a profile would surface an empty, invented profile — exactly
    what the pipeline must never do. We turn it into an explicit error instead.

    Returns ``(error_code, message)`` when the body is an error envelope, or
    ``None`` when it looks like a real profile payload.
    """
    if payload.get("success") is True or payload.get("status") == "success":
        return None
    if payload.get("success") is not False and "error" not in payload:
        return None
    if not any(key in payload for key in ("error", "code", "message", "detail")):
        return None
    # A real profile always carries an identifiable player section.
    if any(key in payload for key in ("basicInfo", "basic_info", "accountId", "nickname")):
        return None

    raw_code = str(payload.get("code") or payload.get("error") or "").upper()
    if "AUTH" in raw_code or "401" in raw_code or "403" in raw_code:
        code = ProfileErrorCode.AUTENTICACION.value
    elif "429" in raw_code or "LIMIT" in raw_code or "RATE" in raw_code:
        code = ProfileErrorCode.LIMITE_ALCANZADO.value
    elif "NOT_FOUND" in raw_code or "404" in raw_code or "NOT FOUND" in raw_code:
        code = ProfileErrorCode.NO_ENCONTRADO.value
    else:
        code = ProfileErrorCode.FUENTE_ERROR.value

    message = str(
        payload.get("message")
        or payload.get("error")
        or "El servicio respondio con un error en el cuerpo."
    )
    return code, message[:300]


def parse_documented_profile(
    uid: str,
    payload: object,
    *,
    source_key: str,
    region_hint: str = "",
    catalog: ItemCatalog | None = None,
) -> ProfileFetch:
    """Normalize a documented profile payload into a :class:`PlayerProfile`.

    The parser never guesses. A section the payload does not contain is marked
    ``no_consultado``; a field present but empty is ``ausente``.
    """
    if not isinstance(payload, dict):
        return ProfileFetch(
            uid=uid,
            status=ProfileFetchStatus.ERROR,
            error_code=ProfileErrorCode.RESPUESTA_MALFORMADA.value,
            detail="La respuesta del perfil no tiene la forma esperada.",
        )

    envelope = _provider_error_envelope(payload)
    if envelope is not None:
        code, message = envelope
        return ProfileFetch(
            uid=uid,
            status=ProfileFetchStatus.ERROR,
            error_code=code,
            requested_region=region_hint or None,
            detail=message,
        )

    basic = pick(payload, "basicInfo", "basic_info", default=MISSING)
    basic = basic if isinstance(basic, dict) else payload
    profile_info = pick(payload, "profileInfo", "profile_info", default={})
    profile_info = profile_info if isinstance(profile_info, dict) else {}
    clan = pick(payload, "clanBasicInfo", "clan_basic_info", default={})
    clan = clan if isinstance(clan, dict) else {}
    pet = pick(payload, "petInfo", "pet_info", default={})
    pet = pet if isinstance(pet, dict) else {}
    social = pick(payload, "socialInfo", "social_info", default={})
    social = social if isinstance(social, dict) else {}

    profile = PlayerProfile(
        uid=uid,
        source=source_key,
        fetched_at=dt.datetime.now(dt.timezone.utc),
    )

    # The account id the service *reported*, kept apart from the one we asked
    # for. Overwriting ``uid`` with the requested value (as before) destroyed
    # the only evidence that could catch a service answering about a different
    # account, so it is preserved here instead.
    #
    # The *issuer* is recorded too. A Free Fire account id and a linked social
    # account id are different identifiers from different namespaces; treating
    # one as the other is exactly the confusion this mission hunts. The game's
    # own id always wins when present; a social-only payload is labelled with
    # its issuer so it can never masquerade as a Free Fire UID.
    reported = pick(basic, "accountId", "account_id", "uid", default=MISSING)
    if reported is not MISSING and reported is not None and str(reported).strip():
        profile.reported_uid = str(reported).strip()[:32]
        profile.reported_uid_issuer = "free_fire"
    else:
        social_id = pick(
            social,
            "facebookId",
            "facebook_id",
            "fbId",
            "fb_id",
            "openId",
            "open_id",
            default=MISSING,
        )
        if social_id is not MISSING and social_id is not None and str(social_id).strip():
            profile.reported_uid = str(social_id).strip()[:32]
            profile.reported_uid_issuer = "facebook"

    # --- basic -------------------------------------------------------- #
    nickname = pick(basic, "nickname", "PlayerNickname", "name")
    profile.nickname = _field(nickname)
    # The region the *service returned* is the primary value; ``region_hint``
    # (what the caller asked for) is only a fallback when the payload is silent,
    # and it is recorded separately so a mismatch is visible, never hidden.
    region_value = pick(basic, "region", "server", default=MISSING)
    profile.region = _field(region_value if region_value is not MISSING else (region_hint or MISSING))
    profile.requested_region = _field(region_hint or MISSING)
    profile.level = _field(pick_int(basic, "level"))
    profile.exp = _field(pick_int(basic, "exp", "experience"))
    likes = pick_int(basic, "liked", "Likes", "likes")
    profile.likes = _field(likes)
    profile.account_created_at = _field(
        _epoch_to_iso(pick(basic, "createAt", "created_at"))
    )
    profile.last_login_at = _field(
        _epoch_to_iso(pick(basic, "lastLoginAt", "last_login_at"))
    )
    profile.release_version = _field(pick(basic, "releaseVersion", "release_version"))
    profile.prime_privilege = _field(
        pick(basic, "primePrivilegeDetail", "prime_privilege_detail")
    )

    # --- social ------------------------------------------------------- #
    profile.signature = _field(pick(social, "signature", "sign"))
    profile.language = _field(_strip_prefix(pick(social, "language"), "Language_"))
    profile.gender = _field(_strip_prefix(pick(social, "gender"), "Gender_"))
    profile.rank_show = _field(_strip_prefix(pick(social, "rankShow"), "RankShow_"))

    # --- ranks -------------------------------------------------------- #
    profile.br_rank = _field(pick_int(basic, "rank", "brRank"))
    profile.br_points = _field(pick_int(basic, "rankingPoints", "brRankingPoints"))
    profile.br_max_rank = _field(pick_int(basic, "maxRank", "brMaxRank"))
    profile.cs_rank = _field(pick_int(basic, "csRank"))
    profile.cs_points = _field(pick_int(basic, "csRankingPoints", "csPoints"))
    profile.cs_max_rank = _field(pick_int(basic, "csMaxRank"))
    profile.season_id = _field(pick_int(basic, "seasonId", "season_id"))
    # Presentation flags: the game returns whether the player shows each rank.
    # We surface them verbatim; a missing flag is "not queried", not "hidden".
    profile.show_rank = _field(pick(basic, "showRank"))
    profile.show_br_rank = _field(pick(basic, "showBrRank"))
    profile.show_cs_rank = _field(pick(basic, "showCsRank"))
    # The profile endpoint does not expose match statistics. Marking them
    # ``no_consultado`` (not ``ausente``) is the honest distinction: nobody
    # asked for them yet.
    profile.matches = _not_queried("El endpoint de perfil no expone partidas.")
    profile.wins = _not_queried("El endpoint de perfil no expone victorias.")
    profile.kills = _not_queried("El endpoint de perfil no expone eliminaciones.")

    # --- cosmetics ---------------------------------------------------- #
    profile.avatar_id = _field(pick(profile_info, "avatarId") or pick(basic, "headPic"))
    profile.banner_id = _field(pick(basic, "bannerId"))
    profile.title_id = _field(pick(basic, "title"))
    profile.pin_id = _field(pick(basic, "pinId"))
    profile.badge_count = _field(pick_int(basic, "badgeCnt", "badgeCount"))
    weapon_skins = pick(basic, "weaponSkinShows", "weapon_skin_shows")
    profile.weapon_skin_ids = (
        _field([str(x) for x in weapon_skins])
        if isinstance(weapon_skins, list) and weapon_skins
        else _field(MISSING)
    )

    # --- clan --------------------------------------------------------- #
    clan_id = pick(clan, "clanId", "clan_id")
    if clan_id is MISSING and not clan:
        profile.clan_id = _not_queried("El payload no incluye seccion de clan.")
        profile.clan_name = _not_queried("El payload no incluye seccion de clan.")
        profile.clan_level = _not_queried("El payload no incluye seccion de clan.")
        profile.clan_members = _not_queried("El payload no incluye seccion de clan.")
        profile.clan_capacity = _not_queried("El payload no incluye seccion de clan.")
    else:
        profile.clan_id = _field(clan_id)
        profile.clan_name = _field(pick(clan, "clanName", "clan_name"))
        profile.clan_level = _field(pick_int(clan, "clanLevel"))
        profile.clan_members = _field(pick_int(clan, "memberNum"))
        profile.clan_capacity = _field(pick_int(clan, "capacity"))

    # --- pet ---------------------------------------------------------- #
    pet_id = pick(pet, "id", "petId")
    if pet_id is MISSING and not pet:
        profile.pet_id = _not_queried("El payload no incluye seccion de mascota.")
        profile.pet_level = _not_queried("El payload no incluye seccion de mascota.")
        profile.pet_skin_id = _not_queried("El payload no incluye seccion de mascota.")
        profile.pet_skill_id = _not_queried("El payload no incluye seccion de mascota.")
    else:
        profile.pet_id = _field(pet_id)
        profile.pet_level = _field(pick_int(pet, "level"))
        profile.pet_skin_id = _field(pick(pet, "skinId"))
        profile.pet_skill_id = _field(pick(pet, "selectedSkillId"))

    # --- credit score ------------------------------------------------- #
    # Only present when the service returns ``creditScoreInfo``. When the whole
    # section is missing we mark it "not queried" (nobody asked), matching how
    # clan and pet are handled, rather than "absent" (asked, came back empty).
    credit = pick(payload, "creditScoreInfo", "credit_score_info", default=MISSING)
    credit = credit if isinstance(credit, dict) else {}
    if not credit:
        profile.credit_score = _not_queried(
            "El payload no incluye seccion de credito."
        )
    else:
        profile.credit_score = _field(pick_int(credit, "creditScore", "credit_score"))

    # --- equipment ---------------------------------------------------- #
    profile.equipped = _build_equipped(profile, profile_info, pet, catalog)

    # --- section status ----------------------------------------------- #
    profile.sections = _section_status(profile, profile_info, clan, pet, social)
    status = (
        ProfileFetchStatus.COMPLETA
        if all(s == FieldStatus.DISPONIBLE.value for s in profile.sections.values())
        else ProfileFetchStatus.PARCIAL
    )
    return ProfileFetch(
        uid=uid,
        status=status,
        profile=profile,
        region=str(region_value) if isinstance(region_value, str) else None,
        requested_region=region_hint or None,
        detail="Perfil normalizado desde el payload documentado.",
    )


def _build_equipped(
    profile: PlayerProfile,
    profile_info: dict,
    pet: dict,
    catalog: ItemCatalog | None,
) -> list[EquippedItem]:
    """Turn raw equipped ids into slot-labelled, catalog-enriched items.

    Slot labels come from the catalog (its icon/collection metadata), and only
    fall back to a coarse guess when the catalog does not know the id. The item
    is always emitted — an unknown id still belongs in the list, flagged
    ``catalog_known=False``, so the UI can show "objeto desconocido" instead of
    silently dropping a piece of the player's outfit.
    """
    items: list[EquippedItem] = []

    def add(item_id: object, fallback_slot: Slot) -> None:
        if item_id is MISSING or item_id is None:
            return
        text = str(item_id).strip()
        if not text or text.upper() in {"0", "NONE"}:
            return
        items.append(_enrich(text, fallback_slot, catalog))

    clothes = pick(profile_info, "clothes", "clothesIds", default=[])
    if isinstance(clothes, list):
        for entry in clothes:
            add(entry, Slot.OTRO)

    add(profile.avatar_id.value, Slot.AVATAR)
    add(profile.banner_id.value, Slot.BANNER)
    add(profile.title_id.value, Slot.TITULO)
    add(profile.pin_id.value, Slot.OTRO)
    if isinstance(profile.weapon_skin_ids.value, list):
        for skin in profile.weapon_skin_ids.value:
            add(skin, Slot.ARMA)
    add(pick(pet, "skinId"), Slot.MASCOTA)
    add(pick(pet, "id"), Slot.MASCOTA)

    # De-duplicate by (slot, item_id) but keep first occurrence order.
    seen: set[tuple[str, str]] = set()
    unique: list[EquippedItem] = []
    for item in items:
        key = (item.slot, item.item_id)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def _enrich(item_id: str, fallback_slot: Slot, catalog: ItemCatalog | None) -> EquippedItem:
    slot = fallback_slot.value
    if catalog is None:
        return EquippedItem(slot=slot, item_id=item_id)

    entry = catalog.get(item_id)
    if entry is None:
        return EquippedItem(slot=slot, item_id=item_id, image_status="ausente")

    # The catalog's slot is more specific than our positional fallback, so it
    # wins when it has an opinion.
    resolved_slot = entry.slot if entry.slot and entry.slot != Slot.OTRO.value else slot
    return EquippedItem(
        slot=resolved_slot,
        item_id=item_id,
        name=entry.name,
        category=entry.category,
        rarity=entry.rarity,
        icon=entry.icon,
        image_status="referencia",
        catalog_known=True,
    )


def _section_status(
    profile: PlayerProfile,
    profile_info: dict,
    clan: dict,
    pet: dict,
    social: dict,
) -> dict[str, str]:
    def worst(*fields: Field) -> str:
        statuses = [f.status for f in fields]
        for candidate in (
            FieldStatus.PRIVADO,
            FieldStatus.NO_CONSULTADO,
            FieldStatus.AUSENTE,
            FieldStatus.DESACTUALIZADO,
        ):
            if candidate in statuses:
                return candidate.value
        return FieldStatus.DISPONIBLE.value

    return {
        SECTION_BASIC: worst(
            profile.nickname, profile.level, profile.likes, profile.region
        ),
        SECTION_SOCIAL: (
            worst(profile.signature, profile.gender, profile.language)
            if social
            else FieldStatus.NO_CONSULTADO.value
        ),
        SECTION_RANKS: worst(profile.br_rank, profile.cs_rank, profile.season_id),
        SECTION_CLAN: (
            worst(profile.clan_name, profile.clan_level)
            if clan
            else FieldStatus.NO_CONSULTADO.value
        ),
        SECTION_PET: (
            worst(profile.pet_id, profile.pet_level)
            if pet
            else FieldStatus.NO_CONSULTADO.value
        ),
        SECTION_EQUIPMENT: (
            FieldStatus.DISPONIBLE.value
            if profile.equipped
            else FieldStatus.AUSENTE.value
        ),
        # Credit is a whole section the payload may or may not carry, so it is
        # "not queried" (not "absent") when the payload had no creditScoreInfo.
        SECTION_CREDIT: worst(profile.credit_score),
    }


# --------------------------------------------------------------------------- #
# Sources
# --------------------------------------------------------------------------- #
#: Deterministic sample payload used by the offline source. Field names match
#: the documented public shape so the parser path is exercised for real.
_SAMPLE_PAYLOAD: dict = {
    "basicInfo": {
        "accountId": "100000001",
        "nickname": "JugadorDemo",
        "region": "BR",
        "level": 65,
        "exp": 1200000,
        "bannerId": 901000011,
        "headPic": 902028017,
        "rank": 318,
        "rankingPoints": 3097,
        "maxRank": 320,
        "badgeCnt": 8,
        "seasonId": 51,
        "liked": 1234,
        "lastLoginAt": "1777636197",
        "csRank": 322,
        "csRankingPoints": 117,
        "csMaxRank": 322,
        "pinId": 910000009,
        "createAt": "1606659627",
        "title": 904090025,
        "releaseVersion": "OB53",
        "weaponSkinShows": [907193902, 912037001],
        "primePrivilegeDetail": "Prime_Level_2",
        "showRank": 1,
        "showBrRank": 1,
        "showCsRank": 0,
    },
    "profileInfo": {
        "avatarId": 102000022,
        "clothes": [205000051, 211000579, 214000022, 203000001, 204000001],
    },
    "clanBasicInfo": {
        "clanId": "3048889605",
        "clanName": "Clan Demo",
        "clanLevel": 5,
        "capacity": 45,
        "memberNum": 32,
    },
    "petInfo": {
        "id": 1300000126,
        "level": 4,
        "skinId": 1310000262,
        "selectedSkillId": 1315000001,
    },
    "socialInfo": {
        "gender": "Gender_MALE",
        "language": "Language_ES",
        "signature": "Demo",
        "rankShow": "RankShow_BR",
    },
    "creditScoreInfo": {"creditScore": 92},
}


class OfflineSampleProfileSource(ProfileSource):
    """Deterministic, offline source returning *sample* data.

    It is the default so nothing touches the network by accident, and it is
    explicit that its data is a sample: ``returns_real_data`` is ``False`` and
    the source key carries ``sample``. A UI must label it as such.

    It answers only :data:`DEMO_UIDS`. Answering *every* UID with a fabricated
    ``Muestra-XXXX`` nickname is what made one console show a fake profile while
    the other reported the same UID as not found; a UID with no entry here is
    reported as ``NO_ENCONTRADO``, exactly as a real source would answer a 404.
    """

    key = "offline-sample"
    display_name = "Muestra offline (datos de ejemplo, sin red)"
    version = "1.0.0"
    is_remote = False
    returns_real_data = False
    requires_region = False

    #: The only UIDs this source answers. Kept in step with
    #: :attr:`OfflineCatalogResolver.DEFAULT_CATALOG` so the region resolver and
    #: the profile source never disagree about which UIDs exist.
    DEMO_UIDS: frozenset[str] = frozenset(
        {"100000001", "200000002", "300000003"}
    )

    def __init__(self, catalog: ItemCatalog | None = None, *, payload: dict | None = None):
        self._catalog = catalog
        self._payload = payload or _SAMPLE_PAYLOAD

    def fetch(self, uid: str, region: str = "") -> ProfileFetch:
        if uid not in self.DEMO_UIDS:
            return ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.NO_ENCONTRADO,
                error_code=ProfileErrorCode.NO_ENCONTRADO.value,
                detail=(
                    "El UID no figura en la fuente de ejemplo y no hay ninguna "
                    "fuente real conectada, asi que no se inventa un perfil."
                ),
            )

        payload = dict(self._payload)
        basic = dict(payload.get("basicInfo", {}))
        basic["accountId"] = uid
        basic["nickname"] = f"Muestra-{uid[-4:]}"
        if region:
            basic["region"] = region
        payload["basicInfo"] = basic
        fetch = parse_documented_profile(
            uid,
            payload,
            source_key=f"{self.key}:{self.version}",
            region_hint=region,
            catalog=self._catalog,
        )
        fetch.detail = (
            "Datos de EJEMPLO de la fuente offline; no son el perfil real de este UID."
        )
        return fetch


class PublicProfileSource(ProfileSource):
    """Read-only source backed by a public JSON profile endpoint.

    Unlike :class:`HttpProfileSource`, this one needs no credential: the
    endpoint answers ``GET /player-info?uid=...`` with the same
    ``basicInfo``/``clanBasicInfo``/``petInfo`` shape the documented parser
    already understands. It still issues exactly one ``GET`` and never sends
    player credentials, so it cannot change state.
    """

    key = "public-http"
    display_name = "API publica de perfil Free Fire (solo lectura)"
    version = "1.0.0"
    is_remote = True
    returns_real_data = True
    requires_region = False

    DEFAULT_URL = "https://api2.nftoken.info/player-info"

    def __init__(
        self,
        base_url: str = "",
        *,
        catalog: ItemCatalog | None = None,
        client=None,
        timeout: float = 10.0,
        user_agent: str = "LIKES999/0.4 (+https://griid.online)",
        max_response_bytes: int = 512_000,
    ) -> None:
        self.base_url = (base_url or self.DEFAULT_URL).rstrip("/")
        self._catalog = catalog
        self._client = client
        self._timeout = timeout
        self._user_agent = user_agent
        self.max_response_bytes = max(1024, int(max_response_bytes))

    @property
    def configured(self) -> bool:
        return bool(self.base_url)

    def _failure(
        self,
        uid: str,
        *,
        code: ProfileErrorCode,
        detail: str,
        status: int | None = None,
        latency_ms: int | None = None,
        region: str = "",
    ) -> ProfileFetch:
        return ProfileFetch(
            uid=uid,
            status=(
                ProfileFetchStatus.NO_ENCONTRADO
                if code == ProfileErrorCode.NO_ENCONTRADO
                else ProfileFetchStatus.ERROR
            ),
            error_code=code.value,
            http_status=status,
            latency_ms=latency_ms,
            requested_region=region or None,
            detail=detail,
        )

    def fetch(self, uid: str, region: str = "") -> ProfileFetch:
        started = time.monotonic()
        try:
            response = self._get(uid)
        except Exception as exc:  # noqa: BLE001 - transport failure is "unknown"
            code = (
                ProfileErrorCode.TIMEOUT
                if _is_timeout(exc)
                else ProfileErrorCode.ERROR_TEMPORAL
            )
            return self._failure(
                uid,
                code=code,
                detail=f"Fallo de red al consultar el perfil: {type(exc).__name__}.",
                region=region,
            )
        latency_ms = int((time.monotonic() - started) * 1000)
        status = getattr(response, "status_code", 0)

        if status == 400:
            return self._failure(
                uid,
                code=ProfileErrorCode.SOLICITUD_INVALIDA,
                status=status,
                latency_ms=latency_ms,
                region=region,
                detail="El servicio rechazo el UID como invalido (HTTP 400).",
            )
        if status == 404:
            return self._failure(
                uid,
                code=ProfileErrorCode.NO_ENCONTRADO,
                status=status,
                latency_ms=latency_ms,
                region=region,
                detail="El servicio no encontro el UID.",
            )
        if status == 429:
            return self._failure(
                uid,
                code=ProfileErrorCode.LIMITE_ALCANZADO,
                status=status,
                latency_ms=latency_ms,
                region=region,
                detail="El servicio aplico un limite de peticiones (HTTP 429).",
            )
        if status in (500, 502, 503, 504):
            return self._failure(
                uid,
                code=ProfileErrorCode.ERROR_TEMPORAL,
                status=status,
                latency_ms=latency_ms,
                region=region,
                detail=f"El servicio respondio HTTP {status} (error temporal).",
            )
        if status != 200:
            return self._failure(
                uid,
                code=ProfileErrorCode.FUENTE_ERROR,
                status=status,
                latency_ms=latency_ms,
                region=region,
                detail=f"El servicio respondio HTTP {status}.",
            )

        body = getattr(response, "content", b"")
        if isinstance(body, (bytes, bytearray)) and len(body) > self.max_response_bytes:
            return self._failure(
                uid,
                code=ProfileErrorCode.RESPUESTA_EXCESIVA,
                status=status,
                latency_ms=latency_ms,
                region=region,
                detail=(
                    "La respuesta del servicio excede el tamano maximo aceptado "
                    f"({self.max_response_bytes} bytes)."
                ),
            )

        try:
            payload = response.json()
        except (ValueError, json.JSONDecodeError):
            return self._failure(
                uid,
                code=ProfileErrorCode.RESPUESTA_MALFORMADA,
                status=status,
                latency_ms=latency_ms,
                region=region,
                detail="Respuesta no interpretable como JSON.",
            )

        fetch = parse_documented_profile(
            uid,
            payload,
            source_key=f"{self.key}:{self.version}",
            region_hint=region,
            catalog=self._catalog,
        )
        fetch.http_status = status
        fetch.latency_ms = latency_ms
        fetch.requested_region = region or None
        return fetch

    def _get(self, uid: str):
        headers = {
            "Accept": "application/json",
            "User-Agent": self._user_agent,
        }
        params = {"uid": uid}
        if self._client is not None:
            return self._client.get(
                self.base_url, headers=headers, params=params, timeout=self._timeout
            )
        import httpx

        with httpx.Client(timeout=self._timeout) as client:
            return client.get(self.base_url, headers=headers, params=params)


class HttpProfileSource(ProfileSource):
    """Read-only HTTP source for a documented profile endpoint.

    Disabled until configured. It issues exactly one ``GET`` to
    ``{base_url}/info?uid=&region=`` and never any other verb, so it cannot
    change state even if pointed at the wrong host. The HTTP client is injected
    so tests exercise the real parsing and error paths against a local server.
    """

    key = "remote-http"
    display_name = "HTTP remoto (solo lectura, requiere configuracion)"
    version = "1.0.0"
    is_remote = True
    returns_real_data = True
    requires_region = True

    #: Region codes the audited provider documents for its ``/info`` endpoint
    #: (``sg``, ``ind``, ``br``). We do not enforce this list: the provider has
    #: been observed answering a ``br`` query with a profile whose own region is
    #: ``US``, so the request region and the profile region are different facts
    #: and only the latter is authoritative. Kept here as documentation.
    documented_regions = ("sg", "ind", "br")

    def __init__(
        self,
        base_url: str = "",
        api_key: str = "",
        *,
        catalog: ItemCatalog | None = None,
        client=None,
        timeout: float = 10.0,
        user_agent: str = "LIKES999/0.4 (+https://example.invalid/likes999)",
        max_response_bytes: int = 512_000,
    ) -> None:
        self.base_url = (base_url or "").rstrip("/")
        self._api_key = api_key or ""
        self._catalog = catalog
        self._client = client
        self._timeout = timeout
        self._user_agent = user_agent
        #: Reject a provider body larger than this before parsing it. A profile
        #: is a few KB; the ceiling exists so a broken or hostile provider cannot
        #: make us buffer an unbounded response.
        self.max_response_bytes = max(1024, int(max_response_bytes))

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self._api_key)

    def fetch(self, uid: str, region: str = "") -> ProfileFetch:
        if not self.configured:
            return ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.NO_CONSULTADO,
                error_code=ProfileErrorCode.FUENTE_NO_CONFIGURADA.value,
                detail=(
                    "La fuente HTTP no esta configurada. No hay ningun servicio de "
                    "perfil verificado y autorizado activo; ver docs/PROVIDER-AUTHORIZATION.md."
                ),
            )
        if not region:
            return ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.NO_CONSULTADO,
                error_code=ProfileErrorCode.REGION_REQUERIDA.value,
                detail=(
                    "La fuente HTTP exige la region como parametro; no puede "
                    "detectarla por si sola."
                ),
            )

        started = time.monotonic()
        try:
            response = self._get(uid, region)
        except Exception as exc:  # noqa: BLE001 - any transport failure is "unknown"
            # A timeout is a *transient* outcome, not a permanent one: the caller
            # may retry later. Anything else transport-shaped is equally
            # non-committal about the profile, so it is classified the same way
            # but named for what it is.
            code = (
                ProfileErrorCode.TIMEOUT.value
                if _is_timeout(exc)
                else ProfileErrorCode.ERROR_TEMPORAL.value
            )
            return ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.ERROR,
                error_code=code,
                requested_region=region or None,
                detail=f"Fallo de red al consultar el perfil: {type(exc).__name__}.",
            )
        latency_ms = int((time.monotonic() - started) * 1000)
        status = getattr(response, "status_code", 0)

        if status == 400:
            return ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.ERROR,
                error_code=ProfileErrorCode.SOLICITUD_INVALIDA.value,
                http_status=status,
                latency_ms=latency_ms,
                requested_region=region or None,
                detail=(
                    "El servicio rechazo la solicitud por invalida (HTTP 400): "
                    "revisa el UID y el codigo de region."
                ),
            )
        if status == 404:
            return ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.NO_ENCONTRADO,
                error_code=ProfileErrorCode.NO_ENCONTRADO.value,
                http_status=status,
                latency_ms=latency_ms,
                requested_region=region or None,
                detail="El servicio no encontro el UID en esa region.",
            )
        if status in (401, 403):
            # Authentication/authorization failure. Distinct from "not found":
            # the UID may well exist, but we were not allowed to look it up.
            return ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.ERROR,
                error_code=ProfileErrorCode.AUTENTICACION.value,
                http_status=status,
                latency_ms=latency_ms,
                requested_region=region or None,
                detail=(
                    "El servicio rechazo la credencial de consulta "
                    f"(HTTP {status}). Revisa la configuracion de la clave."
                ),
            )
        if status == 429:
            return ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.ERROR,
                error_code=ProfileErrorCode.LIMITE_ALCANZADO.value,
                http_status=status,
                latency_ms=latency_ms,
                requested_region=region or None,
                detail="El servicio aplico un limite de peticiones (HTTP 429).",
            )
        if status in (500, 502, 503, 504):
            return ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.ERROR,
                error_code=ProfileErrorCode.ERROR_TEMPORAL.value,
                http_status=status,
                latency_ms=latency_ms,
                requested_region=region or None,
                detail=f"El servicio respondio HTTP {status} (error temporal).",
            )
        if status != 200:
            return ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.ERROR,
                error_code=ProfileErrorCode.FUENTE_ERROR.value,
                http_status=status,
                latency_ms=latency_ms,
                requested_region=region or None,
                detail=f"El servicio respondio HTTP {status}.",
            )

        # Bound the body before parsing: a hostile or broken provider must not be
        # able to make us buffer an unbounded response. The limit is generous
        # (a profile is a few KB), so a legitimate profile is never truncated.
        body = getattr(response, "content", b"")
        if isinstance(body, (bytes, bytearray)) and len(body) > self.max_response_bytes:
            return ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.ERROR,
                error_code=ProfileErrorCode.RESPUESTA_EXCESIVA.value,
                http_status=status,
                latency_ms=latency_ms,
                requested_region=region or None,
                detail=(
                    "La respuesta del servicio excede el tamano maximo aceptado "
                    f"({self.max_response_bytes} bytes)."
                ),
            )

        try:
            payload = response.json()
        except (ValueError, json.JSONDecodeError):
            return ProfileFetch(
                uid=uid,
                status=ProfileFetchStatus.ERROR,
                error_code=ProfileErrorCode.RESPUESTA_MALFORMADA.value,
                http_status=status,
                latency_ms=latency_ms,
                requested_region=region or None,
                detail="Respuesta no interpretable como JSON.",
            )

        fetch = parse_documented_profile(
            uid,
            payload,
            source_key=f"{self.key}:{self.version}",
            region_hint=region,
            catalog=self._catalog,
        )
        fetch.http_status = status
        fetch.latency_ms = latency_ms
        fetch.requested_region = region or None
        return fetch

    def _get(self, uid: str, region: str):
        url = f"{self.base_url}/info"
        headers = {
            "x-api-key": self._api_key,
            "User-Agent": self._user_agent,
        }
        params = {"uid": uid, "region": region.lower()}
        if self._client is not None:
            return self._client.get(
                url, headers=headers, params=params, timeout=self._timeout
            )
        import httpx

        with httpx.Client(timeout=self._timeout) as client:
            return client.get(url, headers=headers, params=params)


# --------------------------------------------------------------------------- #
# Service
# --------------------------------------------------------------------------- #
class ProfileService:
    """Fetches a profile from a source and enriches its equipment from the catalog.

    Separating this from the resolver keeps two different jobs apart: the
    resolver answers "which region?", the service answers "what does this
    profile look like?". They use different sources and fail differently.
    """

    def __init__(self, source: ProfileSource, catalog: ItemCatalog) -> None:
        self._source = source
        self._catalog = catalog

    @property
    def source(self) -> ProfileSource:
        return self._source

    def describe(self) -> dict:
        return {"source": self._source.describe(), "catalog": self._catalog.stats().to_dict()}

    def fetch(self, uid: str, region: str = "") -> ProfileFetch:
        return self._source.fetch(uid, region)
