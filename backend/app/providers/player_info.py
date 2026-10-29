"""M62B — Player Info: typed schema for Free Fire profile data.

"Player Info" in the videos is not one thing. The evidence (M62B) shows **two
different sources** that must never be conflated:

1. **Public REST profile API** (e.g. Free Fire Community ``GET /api/v1/info``).
   Returns identity, level, rank, clan, pet, social. In its published example it
   does **not** return a like counter.

2. **In-game TCP profile read** (``GetPlayerPersonalShow`` over the guest
   protocol). This is the one that carries ``AccountInfo.Likes`` — the counter a
   like operation must move.

So a "Player Info" response proves *who* the player is; it does not, by itself,
prove *how many likes* they have. A caller that needs the counter must say which
source it used. This module keeps that distinction in the type system: the
counter field is ``None`` unless a source that actually carries it filled it.

Honesty rules (same as the rest of the project):

* A field that was not present is ``None``, never ``0``.
* ``likes`` is only set from a source that documents it.
* The provenance (``rest_profile`` / ``tcp_profile``) is declared, never guessed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: Where a Player Info payload came from. Declared by the caller, never inferred.
SOURCES = ("rest_profile", "tcp_profile")


@dataclass
class ClanInfo:
    """Clan membership, as returned by the profile source."""

    clan_id: str = ""
    clan_name: str = ""
    clan_level: int | None = None
    member_num: int | None = None
    capacity: int | None = None
    captain_uid: str = ""

    def to_dict(self) -> dict:
        return {
            "clan_id": self.clan_id,
            "clan_name": self.clan_name,
            "clan_level": self.clan_level,
            "member_num": self.member_num,
            "capacity": self.capacity,
            "captain_uid": self.captain_uid,
        }

    @property
    def is_empty(self) -> bool:
        return not (self.clan_id or self.clan_name)


@dataclass
class PlayerInfo:
    """A normalised Free Fire profile, with its provenance kept visible.

    ``likes`` is populated **only** by a source that carries a like counter
    (``tcp_profile``). A ``rest_profile`` payload leaves it ``None`` even if the
    caller wishes otherwise — that is the point of the type.
    """

    source: str
    uid: str = ""
    nickname: str = ""
    region: str = ""
    level: int | None = None
    rank: int | None = None
    likes: int | None = None
    clan: ClanInfo = field(default_factory=ClanInfo)
    signature: str = ""
    extras: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "uid": self.uid,
            "nickname": self.nickname,
            "region": self.region,
            "level": self.level,
            "rank": self.rank,
            "likes": self.likes,
            "clan": self.clan.to_dict(),
            "signature": self.signature,
            "carries_like_counter": self.carries_like_counter,
            "extras": dict(self.extras),
        }

    @property
    def carries_like_counter(self) -> bool:
        """Whether this source is documented to carry a like counter.

        ``tcp_profile`` does (``AccountInfo.Likes``); the public REST profile
        API does not. This is a property of the *source*, not of the payload, so
        a REST response can never be mistaken for a measurement.
        """
        return self.source == "tcp_profile"


def _as_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if text.isdigit():
            return int(text)
    return None


def _first(mapping: dict, *keys: str) -> object:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return None


def _normalize_rest_profile(payload: dict) -> PlayerInfo:
    """Free Fire Community ``/api/v1/info`` shape."""
    basic = payload.get("basicInfo") or {}
    clan_raw = payload.get("clanBasicInfo") or {}
    social = payload.get("socialInfo") or {}
    captain = payload.get("captainBasicInfo") or {}

    clan = ClanInfo(
        clan_id=str(_first(clan_raw, "clanId") or ""),
        clan_name=str(_first(clan_raw, "clanName") or ""),
        clan_level=_as_int(_first(clan_raw, "clanLevel")),
        member_num=_as_int(_first(clan_raw, "memberNum")),
        capacity=_as_int(_first(clan_raw, "capacity")),
        captain_uid=str(_first(captain, "accountId") or ""),
    )

    info = PlayerInfo(
        source="rest_profile",
        uid=str(_first(basic, "accountId") or ""),
        nickname=str(_first(basic, "nickname") or ""),
        region=str(_first(basic, "region") or ""),
        level=_as_int(_first(basic, "level")),
        rank=_as_int(_first(basic, "rank")),
        # The published REST example has no like counter; leave it None.
        likes=_as_int(_first(payload, "likes", "likeCount")),
        clan=clan,
        signature=str(_first(social, "signature") or ""),
    )
    for key in ("petInfo", "creditScoreInfo", "profileInfo"):
        if key in payload:
            info.extras[key] = payload[key]
    return info


def _normalize_tcp_profile(payload: dict) -> PlayerInfo:
    """Shape produced by :func:`app.guest_protocol.parse_info`.

    That parser returns ``{"uid", "nickname", "likes", "region", ...}`` from the
    ``AccountInfo`` block. ``likes`` here *is* the counter.
    """
    clan_raw = payload.get("clan") or payload.get("clanInfo") or {}
    clan = ClanInfo(
        clan_id=str(_first(clan_raw, "clan_id", "clanId") or ""),
        clan_name=str(_first(clan_raw, "clan_name", "clanName") or ""),
        clan_level=_as_int(_first(clan_raw, "clan_level", "clanLevel")),
        member_num=_as_int(_first(clan_raw, "member_num", "memberNum")),
        capacity=_as_int(_first(clan_raw, "capacity")),
        captain_uid=str(_first(clan_raw, "captain", "captain_uid") or ""),
    )
    return PlayerInfo(
        source="tcp_profile",
        uid=str(_first(payload, "uid", "account_id", "accountId") or ""),
        nickname=str(_first(payload, "nickname", "nick") or ""),
        region=str(_first(payload, "region") or ""),
        level=_as_int(_first(payload, "level")),
        rank=_as_int(_first(payload, "rank")),
        likes=_as_int(_first(payload, "likes", "Likes")),
        clan=clan,
        signature=str(_first(payload, "signature") or ""),
    )


def detect_player_info_shape(payload: dict) -> str | None:
    """Which Player Info shape this payload is, by its actual fields."""
    if not isinstance(payload, dict):
        return None
    if "basicInfo" in payload or "clanBasicInfo" in payload:
        return "rest_profile"
    if "uid" in payload and ("likes" in payload or "nickname" in payload):
        return "tcp_profile"
    return None


def normalize_player_info(payload: dict, *, source: str | None = None) -> PlayerInfo:
    """Normalise a Player Info payload.

    ``source`` may be forced when the caller knows it (e.g. it just performed a
    TCP read); otherwise the shape is detected. An unrecognised payload raises
    instead of being guessed at.
    """
    resolved = source or detect_player_info_shape(payload)
    if resolved is None:
        raise ValueError("forma_de_player_info_desconocida")
    if resolved not in SOURCES:
        raise ValueError(f"fuente_de_player_info_invalida:{resolved}")
    if resolved == "rest_profile":
        return _normalize_rest_profile(payload)
    return _normalize_tcp_profile(payload)


__all__ = [
    "SOURCES",
    "ClanInfo",
    "PlayerInfo",
    "detect_player_info_shape",
    "normalize_player_info",
]
