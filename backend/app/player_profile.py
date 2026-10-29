"""Normalized player profile.

Why this module exists
----------------------
Public Free Fire profile services disagree on field names and casing: one
returns ``basicInfo.nickname``, another ``PlayerNickname``; one nests the
equipped clothes under ``profileInfo.clothes``, another flattens them. Code
that reads those payloads directly ends up with a different bug for every
provider.

So we normalize once, here, into a structure that is *explicit about what we
actually know*. Every field carries a :class:`FieldStatus`:

* ``disponible``    — the source returned a usable value.
* ``ausente``       — the source returned nothing for this field.
* ``privado``       — the player or the game withholds it.
* ``no_consultado`` — we did not ask (no source for it, or lookup aborted).
* ``desactualizado``— the value exists but is older than our freshness window.

That last distinction matters more than it looks. "No likes" and "we could not
read the likes" are different facts, and a UI that shows ``0`` for both is
lying to the operator. Nothing in this module ever invents a value.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field as dc_field
from enum import Enum

#: Marks a value the source did not provide, as opposed to a real ``None``.
MISSING = object()


class FieldStatus(str, Enum):
    """Whether we actually know a field, and why not when we do not."""

    DISPONIBLE = "disponible"
    AUSENTE = "ausente"
    PRIVADO = "privado"
    NO_CONSULTADO = "no_consultado"
    DESACTUALIZADO = "desactualizado"


@dataclass
class Field:
    """One profile value plus the honest status of that value."""

    value: object | None = None
    status: FieldStatus = FieldStatus.NO_CONSULTADO
    note: str = ""

    @property
    def known(self) -> bool:
        return self.status is FieldStatus.DISPONIBLE and self.value is not None

    def to_dict(self) -> dict:
        return {"value": self.value, "status": self.status.value, "note": self.note}


def _field(value: object, note: str = "") -> Field:
    """Build a :class:`Field`, marking missing values as ``ausente``."""
    if value is MISSING or value is None:
        return Field(None, FieldStatus.AUSENTE, note)
    if isinstance(value, str) and not value.strip():
        return Field(None, FieldStatus.AUSENTE, note)
    return Field(value, FieldStatus.DISPONIBLE, note)


def _not_queried(note: str = "") -> Field:
    return Field(None, FieldStatus.NO_CONSULTADO, note)


def _private(note: str = "") -> Field:
    return Field(None, FieldStatus.PRIVADO, note)


# --------------------------------------------------------------------------- #
# Case/alias-tolerant lookup
# --------------------------------------------------------------------------- #
def pick(source: object, *names: str, default=MISSING) -> object:
    """Return the first present value among ``names``, ignoring case and case style.

    Accepts ``basicInfo``, ``basic_info`` and ``BASICINFO`` as the same key, so
    a provider that changes casing does not silently blank the profile.
    """
    if not isinstance(source, dict):
        return default
    normalized = {_fold(k): v for k, v in source.items()}
    for name in names:
        if name in source:
            return source[name]
        folded = _fold(name)
        if folded in normalized:
            return normalized[folded]
    return default


def _fold(key: object) -> str:
    return "".join(ch for ch in str(key).lower() if ch.isalnum())


def pick_int(source: object, *names: str) -> object:
    """Like :func:`pick`, but coerces numeric strings and drops junk."""
    raw = pick(source, *names)
    if raw is MISSING or raw is None:
        return MISSING
    if isinstance(raw, bool):
        return MISSING
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        if text.isdigit() or (text.startswith("-") and text[1:].isdigit()):
            return int(text)
    return MISSING


# --------------------------------------------------------------------------- #
# Equipment slots
# --------------------------------------------------------------------------- #
class Slot(str, Enum):
    """Equipment slot. Derived from the public catalog, not guessed per item."""

    CABEZA = "cabeza"
    ROSTRO = "rostro"
    TORSO = "torso"
    PIERNAS = "piernas"
    ZAPATOS = "zapatos"
    ACCESORIO = "accesorio"
    MOCHILA = "mochila"
    PARACAIDAS = "paracaidas"
    TABLA = "tabla"
    ARMA = "arma"
    MASCOTA = "mascota"
    BANNER = "banner"
    AVATAR = "avatar"
    TITULO = "titulo"
    EMOTE = "emote"
    CONJUNTO = "conjunto"
    OTRO = "otro"


#: Icon-name substrings that identify a slot, checked in order. These come from
#: the naming actually used by the public catalog (``Icon_avatar_headadditive_``,
#: ``Icon_Avatar_shoe_``, ``Icon_face_`` ...), so they are evidence-based rather
#: than invented.
_ICON_SLOT_HINTS: tuple[tuple[str, Slot], ...] = (
    ("headadditive", Slot.ROSTRO),
    ("facepaint", Slot.ROSTRO),
    ("mask", Slot.ROSTRO),
    ("head", Slot.CABEZA),
    ("hair", Slot.CABEZA),
    ("shoe", Slot.ZAPATOS),
    ("bottom", Slot.PIERNAS),
    ("jeans", Slot.PIERNAS),
    ("ballpants", Slot.PIERNAS),
    ("pants", Slot.PIERNAS),
    ("short", Slot.PIERNAS),
    ("top", Slot.TORSO),
    ("tshirt", Slot.TORSO),
    ("undershirt", Slot.TORSO),
    ("shirt", Slot.TORSO),
    ("vest", Slot.TORSO),
    ("jacket", Slot.TORSO),
    ("backpack", Slot.MOCHILA),
    ("parachute", Slot.PARACAIDAS),
    ("accessory", Slot.ACCESORIO),
    ("bandana", Slot.ACCESORIO),
)

#: ``collectionType`` values from the public catalog mapped to a slot.
_COLLECTION_SLOT: dict[str, Slot] = {
    "BANNER": Slot.BANNER,
    "HEADPIC": Slot.AVATAR,
    "EMOTE": Slot.EMOTE,
    "SKATE": Slot.TABLA,
    "WEAPON_SKIN": Slot.ARMA,
    "GAMEBAG": Slot.MOCHILA,
    "LOOTBOX": Slot.MOCHILA,
}

#: ``itemType`` values from the public catalog mapped to a slot.
_TYPE_SLOT: dict[str, Slot] = {
    "PET": Slot.MASCOTA,
    "AVATAR": Slot.AVATAR,
    "BUNDLE": Slot.CONJUNTO,
    "OPTIONAL_BUNDLE": Slot.CONJUNTO,
}


def infer_slot(
    *,
    item_type: str | None = None,
    collection_type: str | None = None,
    icon_name: str | None = None,
) -> Slot:
    """Best-effort slot for an item, using catalog metadata only.

    Returns :attr:`Slot.OTRO` when nothing matches — the honest answer, since
    the catalog does not label every item with a slot.
    """
    collection = (collection_type or "").strip().upper()
    if collection in _COLLECTION_SLOT:
        return _COLLECTION_SLOT[collection]

    item_type_upper = (item_type or "").strip().upper()
    if item_type_upper in _TYPE_SLOT:
        return _TYPE_SLOT[item_type_upper]

    icon = (icon_name or "").lower()
    if icon.startswith("icon_pet"):
        return Slot.MASCOTA
    if icon.startswith("icon_face"):
        return Slot.AVATAR
    for hint, slot in _ICON_SLOT_HINTS:
        if hint in icon:
            return slot
    if item_type_upper == "CLOTHES":
        return Slot.CONJUNTO
    return Slot.OTRO


@dataclass
class EquippedItem:
    """One item a player has equipped, optionally enriched from the catalog."""

    slot: str
    item_id: str
    #: Catalog enrichment. ``None`` until (and unless) the catalog knows the id.
    name: str | None = None
    category: str | None = None
    rarity: str | None = None
    icon: str | None = None
    #: ``disponible`` when a usable image URL is known, ``ausente`` otherwise.
    image_status: str = "desconocida"
    catalog_known: bool = False

    def to_dict(self) -> dict:
        return {
            "slot": self.slot,
            "item_id": self.item_id,
            "name": self.name,
            "category": self.category,
            "rarity": self.rarity,
            "icon": self.icon,
            "image_status": self.image_status,
            "catalog_known": self.catalog_known,
        }


# --------------------------------------------------------------------------- #
# The profile itself
# --------------------------------------------------------------------------- #
@dataclass
class PlayerProfile:
    """A normalized Free Fire profile.

    Sections mirror what the public services actually expose. Anything we did
    not receive is marked ``no_consultado``/``ausente`` rather than filled in.
    """

    uid: str
    source: str = ""
    fetched_at: dt.datetime | None = None

    #: The account id the *service reported* in its payload, when it differs
    #: from the requested ``uid`` or when the payload carried one. Kept separate
    #: from :attr:`uid` (what we asked for) so an identity mismatch is visible
    #: and can block a reading, instead of being silently overwritten.
    reported_uid: str = ""

    #: Which issuer the reported account id belongs to. ``free_fire`` for the
    #: game's own UID; a third-party issuer (e.g. ``facebook``) when the payload
    #: only carried a linked social account id. This is what stops a Facebook
    #: account id from being mistaken for a Free Fire UID: they are different
    #: identifiers from different issuers, and a reading is only comparable when
    #: both the value *and* the issuer match.
    reported_uid_issuer: str = ""

    #: Basic information.
    nickname: Field = dc_field(default_factory=_not_queried)
    region: Field = dc_field(default_factory=_not_queried)
    level: Field = dc_field(default_factory=_not_queried)
    exp: Field = dc_field(default_factory=_not_queried)
    likes: Field = dc_field(default_factory=_not_queried)
    account_created_at: Field = dc_field(default_factory=_not_queried)
    last_login_at: Field = dc_field(default_factory=_not_queried)
    release_version: Field = dc_field(default_factory=_not_queried)
    #: Prime subscription detail, when the service exposes it. A raw code with
    #: no confirmed catalog meaning; rendered as a secondary label.
    prime_privilege: Field = dc_field(default_factory=_not_queried)

    #: Social.
    signature: Field = dc_field(default_factory=_not_queried)
    language: Field = dc_field(default_factory=_not_queried)
    gender: Field = dc_field(default_factory=_not_queried)
    rank_show: Field = dc_field(default_factory=_not_queried)

    #: Ranks and stats.
    br_rank: Field = dc_field(default_factory=_not_queried)
    br_points: Field = dc_field(default_factory=_not_queried)
    br_max_rank: Field = dc_field(default_factory=_not_queried)
    cs_rank: Field = dc_field(default_factory=_not_queried)
    cs_points: Field = dc_field(default_factory=_not_queried)
    cs_max_rank: Field = dc_field(default_factory=_not_queried)
    season_id: Field = dc_field(default_factory=_not_queried)
    #: Whether the profile *displays* each rank, from ``showRank``/``showBrRank``/
    #: ``showCsRank``. These are presentation flags the game returns; we surface
    #: them instead of guessing visibility.
    show_rank: Field = dc_field(default_factory=_not_queried)
    show_br_rank: Field = dc_field(default_factory=_not_queried)
    show_cs_rank: Field = dc_field(default_factory=_not_queried)
    #: Match statistics. Only a source that exposes a stats endpoint can fill
    #: these; the profile endpoint does not, so they stay ``no_consultado``.
    matches: Field = dc_field(default_factory=_not_queried)
    wins: Field = dc_field(default_factory=_not_queried)
    kills: Field = dc_field(default_factory=_not_queried)

    #: Cosmetics and identity.
    avatar_id: Field = dc_field(default_factory=_not_queried)
    banner_id: Field = dc_field(default_factory=_not_queried)
    title_id: Field = dc_field(default_factory=_not_queried)
    pin_id: Field = dc_field(default_factory=_not_queried)
    badge_count: Field = dc_field(default_factory=_not_queried)
    weapon_skin_ids: Field = dc_field(default_factory=_not_queried)

    #: Clan.
    clan_id: Field = dc_field(default_factory=_not_queried)
    clan_name: Field = dc_field(default_factory=_not_queried)
    clan_level: Field = dc_field(default_factory=_not_queried)
    clan_members: Field = dc_field(default_factory=_not_queried)
    clan_capacity: Field = dc_field(default_factory=_not_queried)

    #: Pet.
    pet_id: Field = dc_field(default_factory=_not_queried)
    pet_level: Field = dc_field(default_factory=_not_queried)
    pet_skin_id: Field = dc_field(default_factory=_not_queried)
    pet_skill_id: Field = dc_field(default_factory=_not_queried)

    #: Credit score / reputation, only when the service returns it.
    credit_score: Field = dc_field(default_factory=_not_queried)

    #: The region the caller *asked for*, kept separate from :attr:`region`
    #: (which is what the service returned). A mismatch is data, not noise: we
    #: never silently overwrite one with the other.
    requested_region: Field = dc_field(default_factory=_not_queried)

    #: Equipped cosmetics, enriched from the catalog when available.
    equipped: list[EquippedItem] = dc_field(default_factory=list)

    #: Section -> status, so a UI can say "clan: no consultado" in one line.
    sections: dict[str, str] = dc_field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "uid": self.uid,
            "source": self.source,
            "fetched_at": self.fetched_at.isoformat() if self.fetched_at else None,
            "reported_uid": self.reported_uid,
            "reported_uid_issuer": self.reported_uid_issuer,
            "basic": {
                "nickname": self.nickname.to_dict(),
                "region": self.region.to_dict(),
                "requested_region": self.requested_region.to_dict(),
                "level": self.level.to_dict(),
                "exp": self.exp.to_dict(),
                "likes": self.likes.to_dict(),
                "account_created_at": self.account_created_at.to_dict(),
                "last_login_at": self.last_login_at.to_dict(),
                "release_version": self.release_version.to_dict(),
                "prime_privilege": self.prime_privilege.to_dict(),
            },
            "social": {
                "signature": self.signature.to_dict(),
                "language": self.language.to_dict(),
                "gender": self.gender.to_dict(),
                "rank_show": self.rank_show.to_dict(),
            },
            "ranks": {
                "br_rank": self.br_rank.to_dict(),
                "br_points": self.br_points.to_dict(),
                "br_max_rank": self.br_max_rank.to_dict(),
                "cs_rank": self.cs_rank.to_dict(),
                "cs_points": self.cs_points.to_dict(),
                "cs_max_rank": self.cs_max_rank.to_dict(),
                "season_id": self.season_id.to_dict(),
                "show_rank": self.show_rank.to_dict(),
                "show_br_rank": self.show_br_rank.to_dict(),
                "show_cs_rank": self.show_cs_rank.to_dict(),
                "matches": self.matches.to_dict(),
                "wins": self.wins.to_dict(),
                "kills": self.kills.to_dict(),
            },
            "cosmetics": {
                "avatar_id": self.avatar_id.to_dict(),
                "banner_id": self.banner_id.to_dict(),
                "title_id": self.title_id.to_dict(),
                "pin_id": self.pin_id.to_dict(),
                "badge_count": self.badge_count.to_dict(),
                "weapon_skin_ids": self.weapon_skin_ids.to_dict(),
            },
            "clan": {
                "clan_id": self.clan_id.to_dict(),
                "clan_name": self.clan_name.to_dict(),
                "clan_level": self.clan_level.to_dict(),
                "clan_members": self.clan_members.to_dict(),
                "clan_capacity": self.clan_capacity.to_dict(),
            },
            "pet": {
                "pet_id": self.pet_id.to_dict(),
                "pet_level": self.pet_level.to_dict(),
                "pet_skin_id": self.pet_skin_id.to_dict(),
                "pet_skill_id": self.pet_skill_id.to_dict(),
            },
            "credit": {
                "credit_score": self.credit_score.to_dict(),
            },
            "equipped": [item.to_dict() for item in self.equipped],
            "sections": dict(self.sections),
        }


#: Status of the whole profile fetch, mirroring ``ResolutionStatus``.
class ProfileFetchStatus(str, Enum):
    COMPLETA = "completa"
    PARCIAL = "parcial"
    NO_ENCONTRADO = "no_encontrado"
    NO_CONSULTADO = "no_consultado"
    ERROR = "error"


class ProfileErrorCode(str, Enum):
    """Machine-readable reason a fetch did not yield a profile.

    ``status`` alone is too coarse: "error" covers a refused credential, a rate
    limit and a timeout, and a client that shows the same message for all three
    tells the operator nothing actionable. This code is the finer half of the
    pair ``(status, error_code)``, which together name one of the distinct
    outcomes the mission requires us to keep apart.

    It is ``None`` on a successful fetch (and on the "region ambiguous" case,
    which is not an error but a request for the caller to choose).
    """

    FUENTE_NO_CONFIGURADA = "fuente_no_configurada"
    UID_INVALIDO = "uid_invalido"
    REGION_REQUERIDA = "region_requerida"
    REGION_INVALIDA = "region_invalida"
    SOLICITUD_INVALIDA = "solicitud_invalida"
    NO_ENCONTRADO = "no_encontrado"
    AUTENTICACION = "autenticacion"
    LIMITE_ALCANZADO = "limite_alcanzado"
    SATURADO = "saturado"
    TIMEOUT = "timeout"
    ERROR_TEMPORAL = "error_temporal"
    RESPUESTA_MALFORMADA = "respuesta_malformada"
    RESPUESTA_EXCESIVA = "respuesta_excesiva"
    FUENTE_ERROR = "fuente_error"


class ProfileDataStatus(str, Enum):
    """What kind of data the response carries, in one field.

    A client should not have to combine ``is_real_data`` with a source key to
    answer "is this a real player, a sample, or nothing?" — that inference is
    easy to get wrong. This is the single explicit answer.

    * ``real_verificado`` — a real source returned a usable profile.
    * ``simulado``        — the source is a development sample, labelled as such.
    * ``no_disponible``   — no profile at all (error, not found, not configured).
    """

    REAL_VERIFICADO = "real_verificado"
    SIMULADO = "simulado"
    NO_DISPONIBLE = "no_disponible"


@dataclass
class ProfileFetch:
    """A fetch attempt: the profile (if any) plus how complete it is."""

    uid: str
    status: ProfileFetchStatus
    profile: PlayerProfile | None = None
    region: str | None = None
    detail: str = ""
    http_status: int | None = None
    latency_ms: int | None = None
    #: The region code the caller asked for, when one was supplied. Kept apart
    #: from :attr:`region` (what the service reported) so a mismatch can be
    #: surfaced instead of silently resolved.
    requested_region: str | None = None
    #: Finer reason for a non-success outcome; see :class:`ProfileErrorCode`.
    error_code: str | None = None

    @property
    def found(self) -> bool:
        return self.status in (
            ProfileFetchStatus.COMPLETA,
            ProfileFetchStatus.PARCIAL,
        )

    @property
    def has_real_profile(self) -> bool:
        """True only when a usable profile actually came back from the source.

        Being *capable* of returning real data (``ProfileSource.returns_real_data``)
        is not the same as having returned it. An authentication failure, a
        timeout, a rate limit or a 404 leaves us with no profile at all, so the
        answer must not be labelled real. This ties "real" to the response we
        actually received, not to the adapter's intent.
        """
        return self.found and self.profile is not None

    @property
    def region_mismatch(self) -> bool:
        """True only when both regions are known and disagree.

        This is *evidence*, not an error: the game can answer a query sent to
        one regional endpoint with a profile that lives on another. We report
        the discrepancy rather than overwriting either value.
        """
        if not self.requested_region or not self.region:
            return False
        return self.requested_region.strip().upper() != self.region.strip().upper()

    def data_status(self, *, returns_real_data: bool) -> str:
        """Classify what this fetch carries, from the adapter's capability plus
        whether a profile actually came back.

        A real adapter that was refused, timed out or 404'd produced no profile,
        so the answer is ``no_disponible`` — never ``real_verificado``. And a
        sample adapter can never be ``real_verificado``, whatever it returned.
        """
        if self.profile is None:
            return ProfileDataStatus.NO_DISPONIBLE.value
        if returns_real_data and self.has_real_profile:
            return ProfileDataStatus.REAL_VERIFICADO.value
        return ProfileDataStatus.SIMULADO.value

    def to_dict(self) -> dict:
        return {
            "uid": self.uid,
            "status": self.status.value,
            "region": self.region,
            "requested_region": self.requested_region,
            "region_mismatch": self.region_mismatch,
            "detail": self.detail,
            "http_status": self.http_status,
            "latency_ms": self.latency_ms,
            "error_code": self.error_code,
            "profile": self.profile.to_dict() if self.profile else None,
        }
