"""GRIID 2.0 API (``/api/v2``).

A thin, additive BFF over the existing SQLite schema. It does not duplicate the
old HTML routes: it reuses ``accounts``, ``social_feed``, ``social_graph``,
``missions``, ``credits``, ``plans`` and ``notifications`` and exposes JSON for
the new React application served at ``/v2``.

Security posture
----------------
* Same-origin only. The account cookie is HttpOnly and SameSite=Lax.
* Every mutation requires ``X-CSRF-Token`` derived from the signed session.
* Admin routes use a separate signed cookie issued by ``POST /admin/login``.
* Writes are rate-limited per IP. Destructive/economy operations additionally
  use database uniqueness constraints and ``BEGIN IMMEDIATE`` where needed.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import re
import secrets
from dataclasses import dataclass
from typing import Iterator
from urllib.parse import quote, urlparse

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import BigInteger, and_, cast, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import accounts, ad_rewards, app_config as app_config_mod, boost, commands as commands_mod, credits, missions, mod_ops, moderation, notifications as notifications_mod, password_reset, referrals
from . import history as history_mod
from . import operators
from . import plans, presence, push as push_mod, ranks, reseller, rewarded_ads, social_feed, social_graph, uploads
from .config import settings
from .seed import OFFICIAL_EMAIL

from .db import (
    AdminOperator,
    ApiClient,
    AppNotification,
    ChatMessage,
    CommunitySpace,
    CommunityTool,
    CommunityToolRating,
    CommunityToolReport,
    ContentReport,
    Conversation,
    ConversationParticipant,
    CreditLedger,
    CryptoDevice,
    Follow,
    LikeRequest,
    PhotoView,
    PlatformAudit,
    PostMedia,
    PushDevice,
    PushSubscription,
    PostMusic,
    PostComment,
    PostLike,
    PostSave,
    PostShare,
    PostView,
    RewardItem,
    RewardRedemption,
    SocialPost,
    SpaceApplication,
    SpaceMember,
    SpaceMessage,
    SpacePost,
    Story,
    StoryHighlight,
    StoryHighlightItem,
    StoryMusic,
    StoryReaction,
    StoryView,
    SupportMessage,
    SupportTicket,
    Tournament,
    TournamentParticipant,
    User,
    begin_immediate,
    get_session,
)
from .rate_limiter import check_ip
from .security import hash_password, verify_password
from .sessions import (
    SESSION_COOKIE,
    create_session,
    csrf_token,
    revoke_session,
    verify_csrf,
    verify_session,
)

logger = logging.getLogger(__name__)

ACCOUNT_COOKIE = "likes999_user"
UPLOADS_DIR = uploads.UPLOADS_DIR
STORY_UPLOADS_DIR = uploads.STORY_UPLOADS_DIR
STORY_MEDIA_URL = "/api/v2/stories/{story_id}/media"
STORY_POSTER_URL = "/api/v2/stories/{story_id}/poster"
STORY_TTL = dt.timedelta(hours=24)
STORY_VISIBILITIES = {"public", "followers", "private"}
STORY_LAYER_KINDS = {"text", "sticker", "time", "location"}
STORY_HIGHLIGHTS = 7
STORY_MAX_LAYERS = 20
STORY_MAX_TEXT = 240
STORY_REACTION_KINDS = {"heart", "fire", "clap", "wow"}
TOURNAMENT_STATUSES = {"draft", "open", "closed", "live", "finished", "cancelled"}
TICKET_STATUSES = {"open", "pending", "resolved", "closed"}
REPORT_STATUSES = {"open", "resolved", "dismissed"}


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _aware(value: dt.datetime | None) -> dt.datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=dt.timezone.utc)


def _iso(value: dt.datetime | None) -> str | None:
    moment = _aware(value)
    return moment.isoformat() if moment else None


def _client_ip(request: Request) -> str:
    return getattr(getattr(request, "client", None), "host", "") or "unknown"


def _limit(request: Request, bucket: str, amount: int) -> None:
    allowed, retry = check_ip(f"v2:{bucket}:{_client_ip(request)}", amount)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Demasiadas solicitudes. Reintenta en {retry} segundos.",
            headers={"Retry-After": str(retry)},
        )


def _error(code: str, message: str, status: int = 400) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


def _valid_upload_url(value: str) -> bool:
    """Acepta solo una URL plana servida por ``/static/uploads``.

    No se confia en el cliente: el nombre debe existir en el directorio de
    subidas y no puede contener separadores ni ``..``.
    """
    if not value.startswith("/static/uploads/"):
        return False
    name = value.rsplit("/", 1)[-1]
    if not name or name in {".", ".."} or "/" in name or "\\" in name:
        return False
    return (UPLOADS_DIR / name).is_file()


def _valid_audio_url(value: str) -> bool:
    """Acepta solo una nota de voz real dentro de ``/static/uploads``."""
    if not _valid_upload_url(value):
        return False
    name = value.rsplit("/", 1)[-1]
    try:
        with (UPLOADS_DIR / name).open("rb") as handle:
            head = handle.read(12)
    except OSError:
        return False
    return uploads.detect_audio_type(head) is not None


def _valid_image_url(value: str) -> bool:
    """Acepta solo una imagen real dentro de ``/static/uploads``."""
    if not _valid_upload_url(value):
        return False
    name = value.rsplit("/", 1)[-1]
    try:
        with (UPLOADS_DIR / name).open("rb") as handle:
            head = handle.read(12)
    except OSError:
        return False
    return uploads.detect_image_type(head) is not None


def _message_image(
    image_url: object, image_width: object, image_height: object
) -> tuple[str, int, int]:
    """Normaliza la imagen declarada por el cliente. Vacio = sin imagen."""
    url = str(image_url or "").strip()
    if not url:
        return "", 0, 0
    if not _valid_image_url(url):
        raise _error("imagen_invalida", "La imagen no es valida.", 422)

    def dimension(raw: object) -> int:
        try:
            value = int(raw or 0)
        except (TypeError, ValueError):
            return 0
        return max(0, min(value, 12_000))

    return url[:255], dimension(image_width), dimension(image_height)


def _message_audio(audio_url: object, audio_duration_ms: object) -> tuple[str, int]:
    """Normaliza el audio declarado por el cliente. Vacio = mensaje de texto."""
    url = str(audio_url or "").strip()
    if not url:
        return "", 0
    if not _valid_audio_url(url):
        raise _error("audio_invalido", "La nota de voz no es valida.", 422)
    try:
        duration = int(audio_duration_ms or 0)
    except (TypeError, ValueError):
        duration = 0
    return url[:255], max(0, min(duration, 300_000))


def _valid_story_media(value: str, *, owner_id: int) -> bool:
    filename = uploads.parse_story_media_key(value, owner_id=owner_id)
    if filename is None:
        return False
    path = uploads.story_media_path(value, owner_id=owner_id)
    return bool(path and path.is_file())


STORY_MUSIC_PER_DAY = 12


def _verify_story_music(session: Session, user_id: int, music: dict) -> dict:
    """Revalida la seleccion musical y aplica la cuota diaria de la cuenta."""
    from .music import service as music_service

    since = _utcnow() - dt.timedelta(days=1)
    used = session.execute(
        select(StoryMusic.story_id).where(
            StoryMusic.user_id == user_id, StoryMusic.created_at >= since
        )
    ).all()
    if len(used) >= STORY_MUSIC_PER_DAY:
        raise _error(
            "musica_limite_diario",
            f"Cada cuenta puede asociar musica a {STORY_MUSIC_PER_DAY} historias al dia.",
            422,
        )
    try:
        return music_service.verify_selection(music)
    except music_service.SelectionError as exc:
        raise _error(exc.code, exc.message, 503 if exc.code == "musica_no_configurada" else 422) from None


def _clean_text(
    raw: object, *, limit: int, label: str = "El texto", allow_empty: bool = False
) -> str:
    text = " ".join(str(raw or "").split()).strip()
    if not text:
        if allow_empty:
            return ""
        raise _error("vacio", f"{label} no puede estar vacio.", 422)
    if len(text) > limit:
        raise _error("largo", f"{label} no puede pasar de {limit} caracteres.", 422)
    blocked = moderation.enforce(text)
    if blocked is not None:
        raise _error(blocked, moderation.BLOCK_MESSAGES[blocked], 422)
    return text


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def _normalize_story_layers(raw_layers: list[StoryLayerIn]) -> list[dict]:
    if len(raw_layers) > STORY_MAX_LAYERS:
        raise _error("capas_limite", f"Una historia admite {STORY_MAX_LAYERS} capas como maximo.", 422)
    normalized: list[dict] = []
    seen: set[str] = set()
    for layer in raw_layers:
        layer_id = str(layer.id or "").strip()
        if not layer_id or layer_id in seen:
            raise _error("capa_invalida", "Cada capa necesita un id unico.", 422)
        seen.add(layer_id)
        kind = str(layer.kind or "").strip().lower()
        if kind not in STORY_LAYER_KINDS:
            raise _error("capa_invalida", "Tipo de capa no admitido.", 422)
        item = {
            "id": layer_id,
            "kind": kind,
            "x": _clamp(layer.x, -0.2, 1.2),
            "y": _clamp(layer.y, -0.2, 1.2),
            "scale": _clamp(layer.scale, 0.35, 4),
            "rotate": _clamp(layer.rotate, -6.2832, 6.2832),
        }
        if kind == "text":
            text = _clean_text(layer.text, limit=STORY_MAX_TEXT, label="El texto de la capa")
            item.update(
                {
                    "text": text,
                    "style": int(_clamp(layer.style, 0, 2)),
                    "highlight": int(_clamp(layer.highlight, 0, STORY_HIGHLIGHTS - 1)),
                    "align": layer.align if layer.align in {"left", "center", "right"} else "center",
                }
            )
        elif kind == "sticker":
            sticker = str(layer.sticker or "").strip()
            if not sticker or len(sticker) > 16:
                raise _error("capa_invalida", "El sticker no es valido.", 422)
            item["sticker"] = sticker
        elif kind == "location":
            label = _clean_text(layer.label, limit=80, label="La ubicacion")
            item["label"] = label
        normalized.append(item)
    return normalized


def _audio_host_allowed(host: str, provider: str) -> bool:
    host = (host or "").lower()
    if provider == "itunes":
        return host.endswith(".mzstatic.com") or host.endswith(".apple.com")
    if provider == "deezer":
        return host.endswith(".dzcdn.net") or host.endswith(".deezer.com")
    return False


def _normalize_story_audio(raw: StoryAudioIn) -> dict:
    provider = str(raw.provider or "").strip().lower()
    if provider not in {"itunes", "deezer"}:
        raise _error("audio_invalido", "Proveedor de musica no admitido.", 422)
    parsed = urlparse(raw.previewUrl)
    if parsed.scheme != "https" or not _audio_host_allowed(parsed.hostname or "", provider):
        raise _error("audio_invalido", "El preview musical no pertenece al proveedor.", 422)
    artwork = str(raw.artwork or "").strip()
    if artwork:
        art = urlparse(artwork)
        if art.scheme != "https" or not _audio_host_allowed(art.hostname or "", provider):
            raise _error("audio_invalido", "El artwork musical no pertenece al proveedor.", 422)
    title = " ".join(str(raw.title or "").split())[:200]
    artist = " ".join(str(raw.artist or "").split())[:200]
    return {
        "provider": provider,
        "trackId": str(raw.trackId).strip()[:80],
        "previewUrl": str(raw.previewUrl).strip(),
        "startMs": int(_clamp(raw.startMs, 0, 30_000)),
        "title": title,
        "artist": artist,
        "artwork": artwork,
        "store": str(raw.store or "").strip()[:500],
    }


def _public_user(user: User) -> dict:
    return {
        "id": int(user.id),
        "display_name": accounts.display_name_for(user),
        "handle": accounts.public_handle_for(user),
        "avatar": user.avatar or "",
        "cover": user.cover or "",
        "frame": accounts.visible_frame(user.frame or "", bool(user.is_verified)),
        "bio": user.bio or "",
        "country": user.country or "",
        "play_style": user.play_style or "",
        "main_mode": user.main_mode or "",
        "squad": user.squad or "",
        "game_uid": user.game_uid or "",
        "is_verified": bool(user.is_verified),
        "is_moderator": bool(user.is_moderator),
        "is_private": bool(user.is_private),
        "is_online": presence.is_online(user),
        "followers_count": int(user.followers_count or 0),
        "following_count": int(user.following_count or 0),
        "likes_received_count": int(user.likes_received_count or 0),
        "created_at": _iso(user.created_at),
    }


def _self_user(user: User) -> dict:
    data = _public_user(user)
    data.update(
        {
            "email": user.email or "",
            "credits_balance": int(user.credits_balance or 0),
            "first_name": user.first_name or "",
            "last_name": user.last_name or "",
            "handle_updated_at": _iso(user.handle_updated_at),
            "handle_next_change_at": _iso(accounts.handle_change_available_at(user)),
            "muted_until": _iso(user.muted_until),
            "mute_reason": user.mute_reason or "",
        }
    )
    return data


def _actor_card(session: Session, user_id: int | None) -> dict:
    if not user_id:
        return {"id": 0, "display_name": "GRIID", "avatar": "", "is_verified": True, "is_online": False}
    user = session.get(User, int(user_id))
    if user is None:
        return {"id": 0, "display_name": "Cuenta retirada", "avatar": "", "is_verified": False, "is_online": False}
    return {
        "id": int(user.id),
        "display_name": accounts.display_name_for(user),
        "avatar": user.avatar or "",
        "frame": accounts.visible_frame(user.frame or "", bool(user.is_verified)),
        "is_verified": bool(user.is_verified),
        "is_online": presence.is_online(user),
    }


def _notify(
    session: Session,
    *,
    user_id: int,
    kind: str,
    title: str,
    body: str = "",
    link: str = "",
    actor_id: int | None = None,
    dedupe_key: str = "",
) -> None:
    """Create a central notification, idempotently when a key is supplied."""
    if int(user_id) <= 0:
        return
    key = dedupe_key or f"{kind}:{secrets.token_hex(10)}"
    exists = session.execute(
        select(AppNotification.id).where(
            AppNotification.user_id == int(user_id),
            AppNotification.dedupe_key == key,
        )
    ).scalar_one_or_none()
    if exists is not None:
        return
    session.add(
        AppNotification(
            user_id=int(user_id),
            kind=kind[:32],
            title=title[:120],
            body=body[:280],
            link=link[:255],
            actor_id=actor_id,
            dedupe_key=key[:120],
        )
    )
    push_mod.queue_notification(
        session,
        int(user_id),
        kind=kind,
        title=title,
        body=body,
        link=link,
        tag=key,
    )


def _audit(
    session: Session,
    *,
    actor_id: int | None,
    action: str,
    target_type: str = "",
    target_id: int | None = None,
    detail: str = "",
    operator_id: int | None = None,
) -> None:
    session.add(
        PlatformAudit(
            actor_id=actor_id,
            operator_id=operator_id,
            action=action[:48],
            target_type=target_type[:24],
            target_id=target_id,
            detail=detail[:500],
        )
    )


def _set_account_cookie(response: Response, user: User) -> str:
    token = create_session(
        accounts.subject_for(user),
        ttl_seconds=settings.account_session_ttl_seconds,
    )
    response.set_cookie(
        ACCOUNT_COOKIE,
        token,
        max_age=settings.account_session_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )
    return token


def _set_admin_cookie(
    response: Response, username: str, *, subject: str | None = None
) -> str:
    token = create_session(
        subject or username, ttl_seconds=settings.session_ttl_seconds
    )
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )
    return token


@dataclass
class Auth:
    user: User
    token: str


@dataclass
class AdminAuth:
    username: str
    token: str
    operator_id: int | None = None
    role: str = operators.ROLE_OWNER
    display_name: str = ""
    must_change_password: bool = False


# The operator must be able to inspect the session, change the password and
# log out while the mandatory password change is still pending. Everything
# else is blocked centrally so a new endpoint cannot accidentally bypass it.
_ADMIN_PASSWORD_CHANGE_ALLOWED = frozenset(
    {
        "/api/v2/admin/session",
        "/api/v2/admin/password",
        "/api/v2/admin/logout",
    }
)
# Password and logout are self-service operations available to every active
# role. All other CSRF-protected admin routes require a write role.
_ADMIN_SELF_SERVICE = frozenset(
    {"/api/v2/admin/password", "/api/v2/admin/logout"}
)


def _admin_from_token(session: Session, token: str) -> AdminAuth | None:
    subject = verify_session(token)
    if not subject:
        return None
    if subject.startswith(operators.SUBJECT_PREFIX):
        operator = operators.get_by_subject(session, subject)
        if operator is None:
            return None
        return AdminAuth(
            username=operator.username,
            token=token,
            operator_id=int(operator.id),
            role=operator.role,
            display_name=operator.display_name or operator.username,
            must_change_password=bool(operator.must_change_password),
        )
    # Compatibility with an environment-configured bootstrap administrator.
    # New owner/editor accounts use the operator table above.
    if subject == settings.admin_username:
        return AdminAuth(
            username=subject,
            token=token,
            operator_id=None,
            role=operators.ROLE_OWNER,
            display_name=subject,
        )
    return None


def optional_user(request: Request, session: Session = Depends(get_session)) -> Auth | None:
    token = request.cookies.get(ACCOUNT_COOKIE) or ""
    subject = verify_session(token)
    user_id = accounts.user_id_from_subject(subject)
    if user_id is None:
        return None
    user = accounts.get_user(session, user_id)
    if user is None:
        return None
    presence.touch(session, user)
    return Auth(user=user, token=token)


def auth_required(request: Request, session: Session = Depends(get_session)) -> Auth:
    auth = optional_user(request, session)
    if auth is None:
        raise _error("sin_sesion", "Inicia sesion para continuar.", 401)
    return auth


def csrf_required(request: Request, auth: Auth = Depends(auth_required)) -> Auth:
    presented = request.headers.get("X-CSRF-Token", "")
    if not verify_csrf(auth.token, presented):
        raise _error("csrf", "Token CSRF invalido o ausente.", 403)
    return auth


def admin_required(
    request: Request, session: Session = Depends(get_session)
) -> AdminAuth:
    token = request.cookies.get(SESSION_COOKIE) or ""
    auth = _admin_from_token(session, token)
    if auth is None:
        raise _error("admin_sin_sesion", "Sesion de administracion requerida.", 401)
    if (
        auth.must_change_password
        and request.url.path not in _ADMIN_PASSWORD_CHANGE_ALLOWED
    ):
        raise _error(
            "cambio_password_requerido",
            "Debes cambiar la contraseña inicial antes de usar esta función.",
            403,
        )
    return auth


def require_owner(auth: AdminAuth = Depends(admin_required)) -> AdminAuth:
    if auth.role != operators.ROLE_OWNER:
        raise _error("permiso_denegado", "Solo un owner puede realizar esta accion.", 403)
    return auth


def require_publisher(auth: AdminAuth = Depends(admin_required)) -> AdminAuth:
    if auth.role not in operators.PUBLISH_ROLES:
        raise _error("permiso_denegado", "Este operador no puede publicar contenido oficial.", 403)
    return auth


def admin_csrf(request: Request, auth: AdminAuth = Depends(admin_required)) -> AdminAuth:
    presented = request.headers.get("X-CSRF-Token", "")
    if not verify_csrf(auth.token, presented):
        raise _error("csrf", "Token CSRF invalido o ausente.", 403)
    if (
        request.url.path not in _ADMIN_SELF_SERVICE
        and auth.role not in operators.WRITE_ROLES
    ):
        raise _error(
            "permiso_denegado",
            "Este rol de operador no puede modificar datos administrativos.",
            403,
        )
    return auth


# --------------------------------------------------------------------------- #
# Schemas
# --------------------------------------------------------------------------- #
class RegisterIn(BaseModel):
    email: str
    password: str
    first_name: str = ""
    last_name: str = ""
    display_name: str = ""
    referral_code: str = Field("", max_length=16)


class LoginIn(BaseModel):
    email: str
    password: str


class PasswordResetRequestIn(BaseModel):
    email: str = Field(max_length=320)


class PasswordResetVerifyIn(BaseModel):
    email: str = Field(max_length=320)
    code: str = Field(max_length=16)


class PasswordResetConfirmIn(BaseModel):
    token: str = Field(max_length=128)
    new_password: str = Field(max_length=256)


class AdminLoginIn(BaseModel):
    username: str
    password: str


class AdminPasswordIn(BaseModel):
    current_password: str
    new_password: str


class OperatorCreateIn(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    email: str = ""
    password: str = Field(min_length=16, max_length=256)
    display_name: str = ""
    role: str = operators.ROLE_EDITOR
    must_change_password: bool = True


class OperatorUpdateIn(BaseModel):
    role: str | None = None
    active: bool | None = None
    display_name: str | None = None


class OperatorPasswordIn(BaseModel):
    new_password: str = Field(min_length=16, max_length=256)


class PostMusicIn(BaseModel):
    track_id: str = ""
    title: str = ""
    artists: str = ""
    start_seconds: int = 0
    end_seconds: int = 0


class PostIn(BaseModel):
    body: str = ""
    game_uid: str = ""
    region: str = ""
    media_url: str = ""
    # Acepta la forma antigua (cadena) y la nueva (url + dimensiones).
    media_urls: list[object] = Field(default_factory=list)
    music: PostMusicIn | None = None
    clip_url: str = ""
    clip_poster_url: str = ""
    clip_seconds: int = 0
    allow_feed_publish: bool = True
    #: M123: el autor declara tener autorizacion para el video y su musica.
    rights_declared: bool = False


class CommandEntryIn(BaseModel):
    label: str = ""
    text: str
    note: str = ""


class CommandIn(BaseModel):
    title: str
    summary: str = ""
    category: str = "other"
    format: str = ""
    risk: str = "advanced"
    requirements: list[str] = Field(default_factory=list)
    revert_text: str = ""
    tested_on: str = ""
    android_min: str = ""
    android_max: str = ""
    source_url: str = ""
    cover_url: str = ""
    entries: list[CommandEntryIn] = Field(default_factory=list)
    allow_feed_publish: bool = True


class ReactionIn(BaseModel):
    kind: str = "like"


class RewardedAdCallbackIn(BaseModel):
    provider: str
    event_id: str
    user_id: int
    unit_id: str
    completed_at: dt.datetime
    signature: str


class CommentIn(BaseModel):
    body: str


class StoryLayerIn(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    kind: str
    x: float = 0.5
    y: float = 0.5
    scale: float = 1
    rotate: float = 0
    text: str = ""
    style: int = 0
    highlight: int = 0
    align: str = "center"
    sticker: str = ""
    label: str = ""


class StoryAudioIn(BaseModel):
    provider: str
    trackId: str = Field(min_length=1, max_length=80)
    previewUrl: str = Field(min_length=8, max_length=500)
    startMs: int = 0
    title: str = ""
    artist: str = ""
    artwork: str = ""
    store: str = ""


class StoryReactionIn(BaseModel):
    kind: str = "heart"


class StoryIn(BaseModel):
    body: str = ""
    media_url: str = ""
    poster_url: str = ""
    media_kind: str = "image"
    layers: list[StoryLayerIn] = Field(default_factory=list)
    audio: StoryAudioIn | None = None
    visibility: str = "public"
    music: dict | None = None
    rights_declared: bool = False


class StoryHighlightIn(BaseModel):
    title: str = ""
    story_ids: list[int] = Field(default_factory=list)


class StoryHighlightPatchIn(BaseModel):
    title: str | None = None
    story_ids: list[int] | None = None


class MessageIn(BaseModel):
    body: str = ""
    body_cipher: str = ""
    audio_url: str = ""
    audio_duration_ms: int = 0
    image_url: str = ""
    image_width: int = 0
    image_height: int = 0
    reply_to_id: int | None = None


class ConversationIn(BaseModel):
    user_id: int


class ConversationPreferencesIn(BaseModel):
    pinned: bool | None = None
    archived: bool | None = None
    muted: bool | None = None
    deleted: bool = False


class ReportIn(BaseModel):
    target_type: str
    target_id: int
    reason: str = "otro"
    details: str = ""


class RedeemIn(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=80)


class TournamentIn(BaseModel):
    slug: str
    name: str
    description: str = ""
    mode: str = "squad"
    max_participants: int = 16
    starts_at: str = ""
    status: str = "draft"


class TournamentUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    mode: str | None = None
    max_participants: int | None = None
    starts_at: str | None = None
    status: str | None = None


class TicketIn(BaseModel):
    subject: str
    category: str = "general"
    priority: str = "normal"
    body: str


class TicketMessageIn(BaseModel):
    body: str


class TicketStatusIn(BaseModel):
    status: str


class ModerateIn(BaseModel):
    action: str
    hours: int = 0
    reason: str = ""


class ResolveReportIn(BaseModel):
    status: str = "resolved"
    resolution: str = ""


class RewardIn(BaseModel):
    key: str
    name: str
    description: str = ""
    cost_credits: int = 0
    kind: str = "badge"
    payload: str = ""
    stock: int = -1
    active: bool = True


class ResellerKeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)


class ResellerLicenseIn(BaseModel):
    user_id: int
    plan_code: str
    days: int = Field(default=365, ge=1, le=3650)


router = APIRouter(prefix="/api/v2", tags=["griid2"])


# --------------------------------------------------------------------------- #
# Serializers
# --------------------------------------------------------------------------- #
def _post_card(session: Session, post: SocialPost | dict, viewer: User | None) -> dict:
    if isinstance(post, dict):
        data = dict(post)
        post_id = int(data["id"])
        user_id = int(data.get("user_id") or 0)
    else:
        data = post.to_dict()
        post_id = int(post.id)
        user_id = int(post.user_id)
    data["views"] = int(data.get("views") or data.get("view_count") or 0)
    author = session.get(User, user_id)
    data["author"] = data.get("author") or (
        _public_user(author) if author else _actor_card(session, None)
    )
    data["likes"] = social_graph.like_count(session, post_id)
    data["comments_count"] = social_graph.count_comments(session, post_id)
    data["shares"] = social_graph.share_count(session, post_id)
    data["my_reaction"] = (
        social_graph.my_reaction(session, post_id=post_id, user_id=viewer.id)
        if viewer
        else ""
    )
    data["saved"] = bool(
        viewer
        and session.execute(
            select(PostSave.id).where(
                PostSave.post_id == post_id, PostSave.user_id == viewer.id
            )
        ).scalar_one_or_none()
    )
    data["comments_preview"] = social_graph.comments_for(
        session, post_id, limit=3, viewer_id=viewer.id if viewer else None
    )
    data["reactions"] = social_graph.reaction_breakdown(session, post_id)
    data["media"] = _post_media(session, post_id, data.get("media_url") or "")
    data["music"] = _post_music(session, post_id)
    command = commands_mod.command_for_post(session, post_id)
    data["kind"] = "command" if command is not None else "post"
    data["command"] = command
    return data


def _post_media(session: Session, post_id: int, fallback: str) -> list[dict]:
    """Galeria de la publicacion, con compatibilidad hacia atras.

    Las publicaciones anteriores a M120 no tienen filas en ``post_media``: se
    devuelve su ``media_url`` como unica pieza para que el feed las pinte igual.
    """
    rows = session.execute(
        select(PostMedia).where(PostMedia.post_id == post_id).order_by(PostMedia.position)
    ).scalars().all()
    items = [
        {
            "url": row.url,
            "kind": row.kind or "image",
            "position": int(row.position or 0),
            "width": row.width,
            "height": row.height,
            "blurhash": row.blurhash or "",
        }
        for row in rows
        if row.url
    ]
    if not items and fallback:
        items = [
            {
                "url": str(fallback),
                "kind": "image",
                "position": 0,
                "width": None,
                "height": None,
                "blurhash": "",
            }
        ]
    return items


LEGAL_FIELDS = (
    "license_id",
    "license_name",
    "license_url",
    "terms_commercial",
    "terms_credit",
    "terms_share_alike",
    "attribution",
    "credit_line",
    "source_page",
    "page_url",
    "preview_url",
    "original_url",
)


def _legal_fields(row: object) -> dict:
    """Datos de licencia y atribucion tal como se guardaron (nunca recalculados)."""
    return {name: getattr(row, name, None) for name in LEGAL_FIELDS}


def _post_music(session: Session, post_id: int) -> dict | None:
    row = session.execute(
        select(PostMusic).where(PostMusic.post_id == post_id)
    ).scalar_one_or_none()
    if row is None:
        return None
    return {
        "provider": row.provider,
        "track_id": row.track_id,
        "title": row.title,
        "artists": row.artists,
        "start_seconds": int(row.start_seconds or 0),
        "end_seconds": int(row.end_seconds or 0),
        "license_status": row.license_status,
        "usage_scope": row.usage_scope,
        **_legal_fields(row),
    }


def _feed_cards(session: Session, viewer: User | None, *, limit: int = 30) -> list[dict]:
    return [
        _post_card(session, post, viewer)
        for post in social_feed.feed(session, limit=limit)
    ]


def _is_official_video(card: dict) -> bool:
    """Un vídeo de una cuenta verificada pertenece a Explorar, no a la portada."""
    author = card.get("author") or {}
    return bool(card.get("clip_url")) and bool(author.get("is_verified"))


def _home_feed_cards(session: Session, viewer: User | None, *, limit: int = 20) -> list[dict]:
    cards = _feed_cards(session, viewer, limit=max(limit, 40))
    return [card for card in cards if not _is_official_video(card)][:limit]


def _story_audio_card(session: Session, story: Story) -> dict | None:
    if isinstance(story.audio, dict) and story.audio:
        return dict(story.audio)
    music = session.get(StoryMusic, int(story.id))
    if music is None:
        return None
    return {
        "provider": music.provider,
        "trackId": music.track_id,
        "previewUrl": music.preview_url,
        "startMs": int(music.start_seconds or 0) * 1000,
        "endMs": int(music.end_seconds or 0) * 1000,
        "credit_line": music.credit_line or "",
        "title": music.title,
        "artist": music.artists,
        "artwork": "",
        "store": music.page_url or music.original_url or "",
        "license": {
            "status": music.license_status,
            "scope": music.usage_scope,
            **_legal_fields(music),
        },
    }


def _story_reaction_summary(
    session: Session, story_id: int, viewer: User | None
) -> tuple[dict[str, int], str | None]:
    counts = {kind: 0 for kind in STORY_REACTION_KINDS}
    for kind, total in session.execute(
        select(StoryReaction.kind, func.count())
        .where(StoryReaction.story_id == story_id)
        .group_by(StoryReaction.kind)
    ):
        if kind in counts:
            counts[kind] = int(total)
    mine = None
    if viewer is not None:
        reaction = session.get(StoryReaction, (story_id, viewer.id))
        mine = reaction.kind if reaction else None
    return counts, mine


def _story_card(session: Session, story: Story, viewer: User | None) -> dict:
    author = session.get(User, story.user_id)
    viewed = bool(
        viewer
        and session.execute(
            select(StoryView.story_id).where(
                StoryView.story_id == story.id, StoryView.user_id == viewer.id
            )
        ).scalar_one_or_none()
    )
    media = str(story.media_url or "")
    if media.startswith(uploads.STORY_MEDIA_PREFIX) or media.startswith(
        f"{uploads.PUBLIC_UPLOADS_URL}/"
    ):
        media = STORY_MEDIA_URL.format(story_id=int(story.id))
    poster = str(story.poster_url or "")
    if poster.startswith(uploads.STORY_MEDIA_PREFIX):
        poster = STORY_POSTER_URL.format(story_id=int(story.id))
    audio = _story_audio_card(session, story)
    reactions, my_reaction = _story_reaction_summary(session, int(story.id), viewer)
    viewers_count = int(
        session.scalar(
            select(func.count()).select_from(StoryView).where(
                StoryView.story_id == story.id
            )
        )
        or 0
    )
    legacy_music = None
    if audio:
        start_seconds = int(audio.get("startMs") or 0) // 1000
        end_seconds = int(audio.get("endMs") or 0) // 1000
        if end_seconds <= start_seconds:
            end_seconds = start_seconds + 15
        legacy_music = {
            "track_id": audio.get("trackId") or "",
            "title": audio.get("title") or "",
            "artists": audio.get("artist") or "",
            "start_seconds": start_seconds,
            "end_seconds": end_seconds,
            "license_status": "provider_preview",
            "usage_scope": "preview",
            "preview_url": audio.get("previewUrl") or "",
            "credit_line": audio.get("credit_line")
            or (audio.get("license") or {}).get("credit_line")
            or "",
            "provider": audio.get("provider") or "",
        }
    return {
        "id": int(story.id),
        "body": story.body or "",
        "media_url": media,
        "poster_url": poster,
        "media_kind": story.media_kind or "image",
        "layers": list(story.layers or []),
        "audio": audio,
        "visibility": story.visibility or "public",
        "views": max(int(story.views or 0), viewers_count),
        "viewers_count": viewers_count,
        "expired": _story_expired(story),
        "highlighted": _story_in_highlight(session, story),
        "can_manage": bool(viewer and int(viewer.id) == int(story.user_id)),
        "reactions": reactions,
        "my_reaction": my_reaction,
        "music": legacy_music,
        "created_at": _iso(story.created_at),
        "expires_at": _iso(story.expires_at),
        "viewed": viewed,
        "author": _public_user(author) if author else _actor_card(session, None),
    }


def _story_highlight_card(
    session: Session, highlight: StoryHighlight, viewer: User | None
) -> dict:
    stories = [
        _story_card(session, story, viewer)
        for story in session.execute(
            select(Story)
            .join(StoryHighlightItem, StoryHighlightItem.story_id == Story.id)
            .where(
                StoryHighlightItem.highlight_id == highlight.id,
                Story.deleted_at.is_(None),
            )
            .order_by(StoryHighlightItem.position.asc(), Story.created_at.desc())
        ).scalars()
    ]
    cover = next(
        (
            story["poster_url"] or story["media_url"]
            for story in stories
            if story["poster_url"] or story["media_url"]
        ),
        "",
    )
    return {
        "id": int(highlight.id),
        "title": highlight.title or "",
        "cover": cover,
        "stories": stories,
        "count": len(stories),
        "created_at": _iso(highlight.created_at),
        "updated_at": _iso(highlight.updated_at),
    }


def _story_expired(story: Story) -> bool:
    expires = _aware(story.expires_at)
    return bool(expires and expires <= _utcnow())


def _story_in_highlight(session: Session, story: Story) -> bool:
    """Una historia caducada sigue viva si su autor la fijo en una destacada."""
    return bool(
        session.execute(
            select(StoryHighlightItem.highlight_id)
            .join(StoryHighlight, StoryHighlight.id == StoryHighlightItem.highlight_id)
            .where(
                StoryHighlightItem.story_id == story.id,
                StoryHighlight.user_id == story.user_id,
                StoryHighlight.deleted_at.is_(None),
            )
        ).first()
    )


def _story_available(session: Session, story: Story | None, viewer: User | None) -> bool:
    if story is None or story.deleted_at is not None:
        return False
    if viewer is not None and int(story.user_id) == int(viewer.id):
        return True
    if not _story_expired(story):
        return _can_view_story(session, story, viewer)
    if not _story_in_highlight(session, story):
        return False
    return _can_view_story(session, story, viewer)


def _can_view_story(session: Session, story: Story, viewer: User | None) -> bool:
    author = session.get(User, story.user_id)
    if author is None:
        return False
    if viewer is not None and author.id == viewer.id:
        return True
    visibility = story.visibility or "public"
    if visibility == "private":
        return False
    follows = bool(
        viewer
        and social_graph.is_following(
            session, follower_id=viewer.id, followee_id=author.id
        )
    )
    if visibility == "followers":
        return follows
    if not author.is_private:
        return True
    return follows


def _active_stories(session: Session, viewer: User | None, *, limit: int = 40) -> list[dict]:
    now = _utcnow()
    conditions = [Story.deleted_at.is_(None), Story.expires_at > now]
    if viewer is None:
        conditions.append(Story.visibility == "public")
        conditions.append(User.is_private.is_(False))
    else:
        conditions.append(
            or_(
                Story.visibility == "public",
                Story.user_id == viewer.id,
                and_(
                    Story.visibility == "followers",
                    Story.user_id.in_(
                        select(Follow.followee_id).where(Follow.follower_id == viewer.id)
                    ),
                ),
            )
        )
        conditions.append(
            or_(
                User.is_private.is_(False),
                User.id == viewer.id,
                User.id.in_(
                    select(Follow.followee_id).where(Follow.follower_id == viewer.id)
                ),
            )
        )
    rows = session.execute(
        select(Story)
        .join(User, User.id == Story.user_id)
        .where(*conditions)
        .order_by(Story.created_at.desc())
        .limit(max(1, min(int(limit), 100)))
    ).scalars()
    return [_story_card(session, story, viewer) for story in rows]


def _reply_payload(session: Session, target: ChatMessage | SpaceMessage, sender_id: int) -> dict:
    """Resumen de un mensaje citado, sin arrastrar el hilo completo."""
    return {
        "id": int(target.id),
        "body": target.body or "",
        "body_cipher": getattr(target, "body_cipher", "") or "",
        "audio_url": target.audio_url or "",
        "audio_duration_ms": int(target.audio_duration_ms or 0),
        "image_url": target.image_url or "",
        "image_width": int(target.image_width or 0),
        "image_height": int(target.image_height or 0),
        "sender_id": int(sender_id),
        "sender": _actor_card(session, sender_id),
    }


def _chat_reply_target(
    session: Session, conversation_id: int, raw_id: int | None
) -> ChatMessage | None:
    """Valida que la cita pertenezca a esta conversacion y siga visible."""
    if not raw_id:
        return None
    target = session.get(ChatMessage, int(raw_id))
    if (
        target is None
        or int(target.conversation_id) != int(conversation_id)
        or target.deleted_at is not None
    ):
        raise _error(
            "respuesta_invalida",
            "El mensaje al que intentas responder ya no esta disponible en este chat.",
            422,
        )
    return target


def _space_reply_target(
    session: Session, space_id: int, raw_id: int | None
) -> SpaceMessage | None:
    """Valida que la cita pertenezca a este espacio y siga visible."""
    if not raw_id:
        return None
    target = session.get(SpaceMessage, int(raw_id))
    if (
        target is None
        or int(target.space_id) != int(space_id)
        or target.deleted_at is not None
    ):
        raise _error(
            "respuesta_invalida",
            "El mensaje al que intentas responder ya no esta disponible en este grupo.",
            422,
        )
    return target


def _chat_reply_payload(
    session: Session, row: ChatMessage, target: ChatMessage | None = None
) -> dict | None:
    if not row.reply_to_id:
        return None
    quoted = target if target is not None else session.get(ChatMessage, int(row.reply_to_id))
    if (
        quoted is None
        or quoted.deleted_at is not None
        or int(quoted.conversation_id) != int(row.conversation_id)
    ):
        return None
    return _reply_payload(session, quoted, int(quoted.sender_id))


def _space_reply_payload(
    session: Session, row: SpaceMessage, target: SpaceMessage | None = None
) -> dict | None:
    if not row.reply_to_id:
        return None
    quoted = target if target is not None else session.get(SpaceMessage, int(row.reply_to_id))
    if (
        quoted is None
        or quoted.deleted_at is not None
        or int(quoted.space_id) != int(row.space_id)
    ):
        return None
    return _reply_payload(session, quoted, int(quoted.user_id))


def _conversation_card(session: Session, conv: Conversation, viewer_id: int) -> dict:
    participants = session.execute(
        select(ConversationParticipant).where(
            ConversationParticipant.conversation_id == conv.id
        )
    ).scalars().all()
    other_id = next((p.user_id for p in participants if p.user_id != viewer_id), 0)
    other = session.get(User, other_id) if other_id else None
    me = next((p for p in participants if p.user_id == viewer_id), None)
    last = session.execute(
        select(ChatMessage)
        .where(ChatMessage.conversation_id == conv.id, ChatMessage.deleted_at.is_(None))
        .order_by(ChatMessage.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    since = _aware(me.last_read_at) if me else None
    unread = 0
    if since is not None:
        unread = int(
            session.execute(
                select(func.count())
                .select_from(ChatMessage)
                .where(
                    ChatMessage.conversation_id == conv.id,
                    ChatMessage.deleted_at.is_(None),
                    ChatMessage.sender_id != viewer_id,
                    ChatMessage.created_at > since,
                )
            ).scalar_one()
        )
    else:
        unread = int(
            session.execute(
                select(func.count())
                .select_from(ChatMessage)
                .where(
                    ChatMessage.conversation_id == conv.id,
                    ChatMessage.deleted_at.is_(None),
                    ChatMessage.sender_id != viewer_id,
                )
            ).scalar_one()
        )
    hidden_at = _aware(me.hidden_at) if me else None
    hidden = bool(
        hidden_at is not None
        and (last is None or _aware(last.created_at) <= hidden_at)
    )
    return {
        "id": int(conv.id),
        "other": _public_user(other) if other else _actor_card(session, None),
        "pinned": bool(me and me.pinned_at),
        "archived": bool(me and me.archived_at),
        "muted": bool(me and me.muted_until and _aware(me.muted_until) > _utcnow()),
        "hidden": hidden,
        "last_message": (
            {
                "id": int(last.id),
                "body": last.body or "",
                "body_cipher": last.body_cipher or "",
                "audio_url": last.audio_url or "",
                "audio_duration_ms": int(last.audio_duration_ms or 0),
                "image_url": last.image_url or "",
                "image_width": int(last.image_width or 0),
                "image_height": int(last.image_height or 0),
                "sender_id": int(last.sender_id),
                "created_at": _iso(last.created_at),
            }
            if last
            else None
        ),
        "unread": unread,
        "updated_at": _iso(conv.updated_at),
    }


def _ticket_card(session: Session, ticket: SupportTicket, *, detail: bool = False) -> dict:
    author = session.get(User, ticket.user_id)
    data = {
        "id": int(ticket.id),
        "subject": ticket.subject or "",
        "category": ticket.category or "general",
        "priority": ticket.priority or "normal",
        "status": ticket.status or "open",
        "created_at": _iso(ticket.created_at),
        "updated_at": _iso(ticket.updated_at),
        "author": _public_user(author) if author else _actor_card(session, None),
    }
    if detail:
        data["messages"] = [
            {
                "id": int(msg.id),
                "body": msg.body or "",
                "is_staff": bool(msg.is_staff),
                "author": _actor_card(session, msg.author_id),
                "created_at": _iso(msg.created_at),
            }
            for msg in session.execute(
                select(SupportMessage)
                .where(SupportMessage.ticket_id == ticket.id)
                .order_by(SupportMessage.created_at.asc(), SupportMessage.id.asc())
            ).scalars()
        ]
    return data


def _tournament_card(session: Session, tournament: Tournament, viewer: User | None) -> dict:
    count = int(
        session.execute(
            select(func.count())
            .select_from(TournamentParticipant)
            .where(
                TournamentParticipant.tournament_id == tournament.id,
                TournamentParticipant.status != "cancelled",
            )
        ).scalar_one()
    )
    mine = bool(
        viewer
        and session.execute(
            select(TournamentParticipant.id).where(
                TournamentParticipant.tournament_id == tournament.id,
                TournamentParticipant.user_id == viewer.id,
                TournamentParticipant.status != "cancelled",
            )
        ).scalar_one_or_none()
    )
    return {
        "id": int(tournament.id),
        "slug": tournament.slug or "",
        "name": tournament.name or "",
        "description": tournament.description or "",
        "mode": tournament.mode or "squad",
        "max_participants": int(tournament.max_participants or 0),
        "participants": count,
        "starts_at": _iso(tournament.starts_at),
        "status": tournament.status or "draft",
        "registered": mine,
        "created_at": _iso(tournament.created_at),
    }


def _reward_card(item: RewardItem) -> dict:
    return {
        "id": int(item.id),
        "key": item.key or "",
        "name": item.name or "",
        "description": item.description or "",
        "cost_credits": int(item.cost_credits or 0),
        "kind": item.kind or "badge",
        "payload": item.payload or "",
        "stock": int(item.stock if item.stock is not None else -1),
        "active": bool(item.active),
    }


def _ensure_reward_catalog(session: Session) -> None:
    """Create the default catalog once. It is product configuration, not user data."""
    if session.execute(select(RewardItem.id).limit(1)).scalar_one_or_none() is not None:
        return
    defaults = (
        RewardItem(
            key="marco-alpha",
            name="Marco Alpha",
            description="Marco de perfil exclusivo de la temporada Alpha.",
            cost_credits=250,
            kind="frame",
            payload="v2-gold",
            stock=-1,
        ),
        RewardItem(
            key="marco-leyenda",
            name="Marco Leyenda",
            description="Marco dorado para perfiles con historia.",
            cost_credits=500,
            kind="frame",
            payload="v2-legend",
            stock=-1,
        ),
        RewardItem(
            key="insignia-fundador",
            name="Insignia Fundador",
            description="Distintivo de la primera generacion de GRIID 2.0.",
            cost_credits=400,
            kind="badge",
            payload="founder",
            stock=100,
        ),
        RewardItem(
            key="tema-noir",
            name="Tema Noir",
            description="Tema oscuro desbloqueable para la interfaz.",
            cost_credits=300,
            kind="theme",
            payload="noir",
            stock=-1,
        ),
    )
    session.add_all(defaults)
    session.commit()


# --------------------------------------------------------------------------- #
# Session and auth
# --------------------------------------------------------------------------- #
@router.get("/session")
def session_state(
    request: Request, session: Session = Depends(get_session)
) -> dict:
    auth = optional_user(request, session)
    if auth is None:
        return {"authenticated": False, "user": None, "csrf": "", "unread": 0, "unread_messages": 0}
    unread = notifications_mod.unread_count(session, auth.user.id) + int(
        session.execute(
            select(func.count())
            .select_from(AppNotification)
            .where(
                AppNotification.user_id == auth.user.id,
                AppNotification.read_at.is_(None),
            )
        ).scalar_one()
    )
    unread_messages = int(
        session.execute(
            select(func.count())
            .select_from(ChatMessage)
            .join(
                ConversationParticipant,
                ConversationParticipant.conversation_id == ChatMessage.conversation_id,
            )
            .where(
                ConversationParticipant.user_id == auth.user.id,
                ChatMessage.sender_id != auth.user.id,
                ChatMessage.deleted_at.is_(None),
                or_(
                    ConversationParticipant.last_read_at.is_(None),
                    ChatMessage.created_at > ConversationParticipant.last_read_at,
                ),
            )
        ).scalar_one()
    ) + int(
        session.execute(
            select(func.count())
            .select_from(SpaceMessage)
            .join(SpaceMember, SpaceMember.space_id == SpaceMessage.space_id)
            .where(
                SpaceMember.user_id == auth.user.id,
                SpaceMessage.user_id != auth.user.id,
                SpaceMessage.deleted_at.is_(None),
                or_(
                    SpaceMember.last_read_at.is_(None),
                    SpaceMessage.created_at > SpaceMember.last_read_at,
                ),
            )
        ).scalar_one()
    )
    return {
        "authenticated": True,
        "user": _self_user(auth.user),
        "csrf": csrf_token(auth.token),
        "unread": unread,
        "unread_messages": unread_messages,
    }


@router.get("/app-config")
def app_config(response: Response) -> dict:
    """Configuración remota pública: textos, flags, tema y anuncios.

    Es GET y no toca datos de la cuenta. El cliente la cachea y la vuelve a
    pedir al recuperar foco; así un cambio operativo no exige desplegar el
    bundle ni publicar un APK.
    """
    response.headers["Cache-Control"] = "public, max-age=30, stale-while-revalidate=120"
    return app_config_mod.load()


@router.get("/presence")
def presence_heartbeat(auth: Auth = Depends(auth_required), session: Session = Depends(get_session)) -> dict:
    """Latido de presencia. ``optional_user`` ya toca la marca; aqui se confirma.

    Es GET porque solo mantiene viva una sesion ya autenticada y no crea
    contenido. El cliente lo llama cada minuto mientras la pestana esta abierta.
    """
    presence.touch(session, auth.user, force=True)
    return {
        "ok": True,
        "online": True,
        "window_seconds": int(presence.ONLINE_WINDOW.total_seconds()),
    }


@router.get("/account/options")
def account_options(auth: Auth = Depends(auth_required)) -> dict:
    from . import profile_page as pp
    from .griid_assets import v2_url

    verified = bool(auth.user.is_verified)
    return {
        "avatars": [{"key": item.key, "label": item.label} for item in pp.AVATARS],
        "frames": [
            {
                "key": item.key,
                "label": item.label,
                "art": v2_url(item.art) if item.art else "",
                "requires_verified": bool(item.requires_verified),
                "selectable": pp.is_selectable_frame(item.key, verified=verified),
            }
            for item in pp.FRAMES
        ],
        "covers": [{"key": item.key, "label": item.label} for item in pp.COVERS],
        "countries": [{"key": key, "label": label} for key, label in pp.COUNTRIES],
        "play_styles": [{"key": key, "label": label} for key, label in pp.PLAY_STYLES],
        "main_modes": [{"key": key, "label": label} for key, label in pp.MAIN_MODES],
    }


@router.patch("/account")
def update_account(
    payload: AccountUpdate,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    from . import profile_page as pp

    user = auth.user
    if payload.handle is not None:
        try:
            accounts.set_handle(session, user, payload.handle)
        except accounts.AccountError as exc:
            session.rollback()
            raise _error(exc.code, exc.message, exc.status_code) from exc
    if payload.display_name is not None:
        nick = accounts.normalise_name(payload.display_name, field="apodo", label="El nombre publico")
        taken = session.execute(
            select(User.id).where(User.display_name == nick, User.id != user.id)
        ).scalar_one_or_none()
        if taken is not None:
            raise _error("apodo_ocupado", "Ese nombre publico ya esta en uso.", 409)
        user.display_name = nick
    if payload.bio is not None:
        accounts.set_bio(session, user, payload.bio)
    if payload.country is not None or payload.play_style is not None or payload.main_mode is not None or payload.squad is not None or payload.game_uid is not None:
        try:
            accounts.set_player_card(
                session,
                user,
                country=payload.country if payload.country is not None else user.country,
                play_style=payload.play_style if payload.play_style is not None else user.play_style,
                main_mode=payload.main_mode if payload.main_mode is not None else user.main_mode,
                squad=payload.squad if payload.squad is not None else user.squad,
                game_uid=payload.game_uid if payload.game_uid is not None else user.game_uid,
            )
        except accounts.AccountError as exc:
            session.rollback()
            raise _error(exc.code, exc.message, exc.status_code) from exc
    if payload.is_private is not None:
        accounts.set_private(session, user, payload.is_private)
    if payload.avatar is not None:
        if not pp.is_valid_avatar(payload.avatar):
            raise _error("avatar_invalido", "Ese avatar no esta en el catalogo.", 422)
        user.avatar = payload.avatar
    if payload.cover is not None:
        if not pp.is_valid_cover(payload.cover):
            raise _error("portada_invalida", "Esa portada no esta en el catalogo.", 422)
        user.cover = payload.cover
    if payload.avatar_url is not None:
        value = payload.avatar_url.strip()
        if value and not _valid_upload_url(value):
            raise _error("avatar_invalido", "La imagen de perfil no es una subida valida.", 422)
        user.avatar = value
    if payload.cover_url is not None:
        value = payload.cover_url.strip()
        if value and not _valid_upload_url(value):
            raise _error("portada_invalida", "La portada no es una subida valida.", 422)
        user.cover = value
    if payload.frame is not None:
        if payload.frame and not pp.is_valid_frame(payload.frame):
            raise _error("marco_invalido", "Ese marco no esta en el catalogo.", 422)
        if payload.frame and pp.frame_requires_verification(payload.frame) and not user.is_verified:
            raise _error(
                "marco_solo_verificados",
                "Solo las cuentas verificadas pueden usar este marco.",
                403,
            )
        if not pp.is_selectable_frame(payload.frame, verified=bool(user.is_verified)):
            raise _error(
                "marco_no_elegible",
                "Ese marco se gana con una mision y no se elige a mano.",
                422,
            )
        user.frame = payload.frame
    _audit(session, actor_id=user.id, action="account.update", target_type="user", target_id=user.id)
    session.commit()
    return {"ok": True, "user": _self_user(user)}


@router.post("/account/password")
def change_password(
    payload: PasswordChange,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    if not verify_password(payload.current_password, auth.user.password_hash):
        raise _error("clave_actual", "La contrasena actual no coincide.", 403)
    if len(payload.new_password) < accounts.MIN_PASSWORD_LENGTH:
        raise _error("clave_corta", f"La contrasena debe tener al menos {accounts.MIN_PASSWORD_LENGTH} caracteres.", 422)
    auth.user.password_hash = hash_password(payload.new_password)
    _audit(session, actor_id=auth.user.id, action="account.password", target_type="user", target_id=auth.user.id)
    session.commit()
    return {"ok": True}


@router.post("/auth/register", status_code=201)
def register(
    payload: RegisterIn,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "register", 5)
    try:
        user, bonus = accounts.register(
            session,
            email=payload.email,
            password=payload.password,
            first_name=payload.first_name,
            last_name=payload.last_name,
            display_name=payload.display_name,
            welcome=True,
        )
        _audit(session, actor_id=user.id, action="account.register", target_type="user", target_id=user.id)
        if payload.referral_code.strip():
            try:
                with session.begin_nested():
                    referrals.register_signup(
                        session,
                        user=user,
                        code=payload.referral_code,
                        device_fingerprint=request.headers.get("X-Device-Fingerprint", "")[:64],
                    )
            except Exception:
                logger.exception("No se pudo aplicar el referido; el alta continua.")
        session.commit()
    except accounts.AccountError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, exc.status_code) from exc
    presence.touch(session, user, force=True)
    token = _set_account_cookie(response, user)
    return {"ok": True, "user": _self_user(user), "csrf": csrf_token(token), "bonus": bonus}


@router.get("/referrals")
def referrals_panel(
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    """Panel real de referidos: código, invitados, pendientes y comisión."""
    return {"ok": True, **referrals.stats_for(session, auth.user)}


@router.post("/auth/password-reset/request", status_code=202)
def password_reset_request(
    payload: PasswordResetRequestIn,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> dict:
    """Solicita un código. La respuesta es genérica para no enumerar cuentas."""
    response.headers["Cache-Control"] = "no-store"
    _limit(request, "password_reset_request", 5)
    try:
        result = password_reset.request_reset(session, email=payload.email)
    except password_reset.ResetUnavailable as exc:
        raise _error(exc.code, exc.message, exc.status_code) from exc
    except password_reset.ResetError as exc:
        raise _error(exc.code, exc.message, exc.status_code) from exc
    if result.user_id and result.sent:
        _audit(
            session,
            actor_id=result.user_id,
            action="account.password_reset_request",
            target_type="user",
            target_id=result.user_id,
        )
        session.commit()
    return {
        "ok": True,
        "message": result.message,
        "expires_in": result.expires_in,
        "resend_after": result.resend_after,
    }


@router.post("/auth/password-reset/verify")
def password_reset_verify(
    payload: PasswordResetVerifyIn,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    _limit(request, "password_reset_verify", 10)
    try:
        result = password_reset.verify_code(
            session, email=payload.email, code=payload.code
        )
    except password_reset.ResetError as exc:
        raise _error(exc.code, exc.message, exc.status_code) from exc
    _audit(
        session,
        actor_id=result.user_id,
        action="account.password_reset_verify",
        target_type="user",
        target_id=result.user_id,
    )
    session.commit()
    return {"ok": True, "token": result.token, "expires_in": result.expires_in}


@router.post("/auth/password-reset/confirm")
def password_reset_confirm(
    payload: PasswordResetConfirmIn,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    _limit(request, "password_reset_confirm", 10)
    try:
        result = password_reset.confirm_reset(
            session, token=payload.token, new_password=payload.new_password
        )
    except password_reset.ResetError as exc:
        raise _error(exc.code, exc.message, exc.status_code) from exc
    _audit(
        session,
        actor_id=result.user_id,
        action="account.password_reset_complete",
        target_type="user",
        target_id=result.user_id,
    )
    session.commit()
    return {"ok": True}


@router.post("/auth/login")
def login(
    payload: LoginIn,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "login", 10)
    user = accounts.authenticate(session, email=payload.email, password=payload.password)
    if user is None:
        session.rollback()
        raise _error("credenciales", "Email o contrasena incorrectos.", 401)
    presence.touch(session, user, force=True)
    token = _set_account_cookie(response, user)
    return {"ok": True, "user": _self_user(user), "csrf": csrf_token(token)}


@router.post("/auth/logout")
def logout(
    request: Request,
    response: Response,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    revoke_session(auth.token)
    _audit(session, actor_id=auth.user.id, action="account.logout", target_type="user", target_id=auth.user.id)
    session.commit()
    response.delete_cookie(ACCOUNT_COOKIE, path="/")
    return {"ok": True}


@router.post("/admin/login")
def admin_login(
    payload: AdminLoginIn,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "admin_login", 5)
    operator = operators.authenticate(session, payload.username, payload.password)
    if operator is not None:
        token = _set_admin_cookie(
            response, operator.username, subject=operators.subject_for(operator)
        )
        _audit(
            session,
            actor_id=None,
            operator_id=int(operator.id),
            action="admin.login",
            target_type="admin",
            target_id=int(operator.id),
        )
        session.commit()
        return {
            "ok": True,
            "csrf": csrf_token(token),
            "username": operator.username,
            "role": operator.role,
            "display_name": operator.display_name,
            "operator_id": int(operator.id),
            "must_change_password": bool(operator.must_change_password),
        }

    # Compatibility path for an environment-configured bootstrap administrator.
    expected = settings.admin_username
    stored = settings.admin_password_hash or settings.admin_password
    if payload.username != expected or not verify_password(payload.password, stored):
        session.rollback()
        raise _error("credenciales", "Credenciales de administracion invalidas.", 401)
    token = _set_admin_cookie(response, payload.username)
    _audit(session, actor_id=None, action="admin.login", target_type="admin")
    session.commit()
    return {
        "ok": True,
        "csrf": csrf_token(token),
        "username": payload.username,
        "role": operators.ROLE_OWNER,
    }


@router.get("/admin/app-config")
def admin_app_config(auth: AdminAuth = Depends(admin_required)) -> dict:
    return {"config": app_config_mod.load()}


@router.put("/admin/app-config")
def admin_save_app_config(
    payload: dict = Body(...),
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    try:
        saved = app_config_mod.save(payload)
    except ValueError as exc:
        raise _error("config_invalida", str(exc), 422) from exc
    except OSError as exc:
        logger.warning("No se pudo escribir app-config: %s", exc)
        raise _error("config_no_escribible", "No se pudo guardar la configuración.", 500) from exc
    _audit(
        session,
        actor_id=None,
        operator_id=auth.operator_id,
        action="admin.app_config",
        target_type="config",
        detail="Configuración remota actualizada.",
    )
    session.commit()
    return {"ok": True, "config": saved}


@router.post("/admin/logout")
def admin_logout(
    response: Response,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    revoke_session(auth.token)
    _audit(
        session,
        actor_id=None,
        operator_id=auth.operator_id,
        action="admin.logout",
        target_type="admin",
        target_id=auth.operator_id,
    )
    session.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/admin/session")
def admin_session(auth: AdminAuth = Depends(admin_required)) -> dict:
    return {
        "authenticated": True,
        "csrf": csrf_token(auth.token),
        "username": auth.username,
        "display_name": auth.display_name,
        "role": auth.role,
        "operator_id": auth.operator_id,
        "must_change_password": auth.must_change_password,
    }


@router.post("/admin/password")
def admin_change_password(
    payload: AdminPasswordIn,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    if auth.operator_id is None:
        raise _error(
            "operador_requerido",
            "El cambio de contraseña requiere una cuenta de operador.",
            400,
        )
    operator = session.get(AdminOperator, auth.operator_id)
    if operator is None or not operator.active:
        raise _error("operador_inactivo", "La cuenta no está activa.", 403)
    if not verify_password(payload.current_password, operator.password_hash or ""):
        raise _error("clave_actual", "La contraseña actual no coincide.", 403)
    try:
        operators.change_password(
            session, operator=operator, new_password=payload.new_password
        )
    except operators.OperatorError as exc:
        raise _error(exc.code, exc.message, 422) from exc
    _audit(
        session,
        actor_id=None,
        operator_id=int(operator.id),
        action="admin.password",
        target_type="operator",
        target_id=int(operator.id),
    )
    session.commit()
    return {"ok": True}


def _operator_payload(operator: AdminOperator) -> dict:
    return operator.to_dict()


@router.get("/admin/operators")
def admin_list_operators(
    auth: AdminAuth = Depends(require_owner),
    session: Session = Depends(get_session),
) -> dict:
    return {"items": [_operator_payload(item) for item in operators.list_operators(session)]}


@router.post("/admin/operators", status_code=201)
def admin_create_operator(
    payload: OperatorCreateIn,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    if auth.role != operators.ROLE_OWNER:
        raise _error("permiso_denegado", "Solo un owner puede crear operadores.", 403)
    try:
        operator = operators.create_operator(
            session,
            username=payload.username,
            email=payload.email,
            password=payload.password,
            role=payload.role,
            display_name=payload.display_name,
            created_by_operator_id=auth.operator_id,
            must_change_password=payload.must_change_password,
        )
    except operators.OperatorError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, 422) from exc
    _audit(
        session,
        actor_id=None,
        operator_id=auth.operator_id,
        action="admin.operator.create",
        target_type="operator",
        target_id=int(operator.id),
        detail=f"username={operator.username} role={operator.role}",
    )
    session.commit()
    return {"ok": True, "operator": _operator_payload(operator)}


@router.patch("/admin/operators/{operator_id}")
def admin_update_operator(
    operator_id: int,
    payload: OperatorUpdateIn,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    if auth.role != operators.ROLE_OWNER:
        raise _error("permiso_denegado", "Solo un owner puede modificar operadores.", 403)
    operator = session.get(AdminOperator, int(operator_id))
    if operator is None:
        raise _error("operador_inexistente", "Ese operador no existe.", 404)
    try:
        operators.update_operator(
            session,
            operator=operator,
            role=payload.role,
            active=payload.active,
            display_name=payload.display_name,
        )
    except operators.OperatorError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, 422) from exc
    _audit(
        session,
        actor_id=None,
        operator_id=auth.operator_id,
        action="admin.operator.update",
        target_type="operator",
        target_id=int(operator.id),
        detail=f"role={operator.role} active={operator.active}",
    )
    session.commit()
    return {"ok": True, "operator": _operator_payload(operator)}


@router.post("/admin/operators/{operator_id}/password")
def admin_reset_operator_password(
    operator_id: int,
    payload: OperatorPasswordIn,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    if auth.role != operators.ROLE_OWNER:
        raise _error("permiso_denegado", "Solo un owner puede cambiar contraseñas.", 403)
    operator = session.get(AdminOperator, int(operator_id))
    if operator is None:
        raise _error("operador_inexistente", "Ese operador no existe.", 404)
    try:
        operators.change_password(
            session, operator=operator, new_password=payload.new_password
        )
    except operators.OperatorError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, 422) from exc
    _audit(
        session,
        actor_id=None,
        operator_id=auth.operator_id,
        action="admin.operator.password",
        target_type="operator",
        target_id=int(operator.id),
    )
    session.commit()
    return {"ok": True, "operator": _operator_payload(operator)}


@router.post("/admin/official/publish", status_code=201)
def admin_publish_official(
    payload: PostIn,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    """Publish as the GRIID brand account with an explicit operator audit trail.

    The operator never becomes the public author. The server resolves the
    official ``users`` row and records ``auth.operator_id`` in the audit ledger.
    """
    if auth.role not in operators.PUBLISH_ROLES:
        raise _error("permiso_denegado", "Este operador no puede publicar como GRIID Oficial.", 403)
    from . import video_rights

    try:
        video_rights.ensure_declared(
            declared=payload.rights_declared, clip_url=payload.clip_url
        )
        video_rights.ensure_length(
            clip_url=payload.clip_url or "", clip_seconds=payload.clip_seconds
        )
    except video_rights.RightsError as exc:
        raise _error(exc.code, exc.message, exc.status) from None
    official = session.execute(
        select(User).where(User.email == OFFICIAL_EMAIL)
    ).scalar_one_or_none()
    if official is None:
        raise _error("cuenta_oficial_ausente", "La cuenta oficial no existe.", 500)
    try:
        post = social_feed.publish(
            session,
            user=official,
            body=payload.body,
            game_uid=payload.game_uid,
            region=payload.region,
            media_url=payload.media_url,
            media_urls=list(payload.media_urls or []),
            music=(payload.music.model_dump() if payload.music else None),
            clip_url=payload.clip_url,
            clip_poster_url=payload.clip_poster_url,
            clip_seconds=payload.clip_seconds,
            allow_feed_publish=payload.allow_feed_publish,
            is_official=True,
            commit=False,
        )
    except social_feed.SocialError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, 422) from exc
    _audit(
        session,
        actor_id=None,
        operator_id=auth.operator_id,
        action="admin.official.publish",
        target_type="post",
        target_id=int(post.id),
        detail=f"official_user={official.id}",
    )
    session.commit()
    return {"ok": True, "post": _post_card(session, post, None)}


class RewardUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    cost_credits: int | None = None
    kind: str | None = None
    payload: str | None = None
    stock: int | None = None
    active: bool | None = None


class UidIn(BaseModel):
    uid: str
    region: str = ""



class AccountUpdate(BaseModel):
    handle: str | None = None
    display_name: str | None = None
    bio: str | None = None
    country: str | None = None
    play_style: str | None = None
    main_mode: str | None = None
    squad: str | None = None
    game_uid: str | None = None
    is_private: bool | None = None
    avatar: str | None = None
    cover: str | None = None
    avatar_url: str | None = None
    cover_url: str | None = None
    frame: str | None = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str


def _notification_list(session: Session, user: User) -> list[dict]:
    items: list[dict] = []
    for index, row in enumerate(notifications_mod.collect(session, user.id)):
        at = _iso(row.get("at"))
        items.append(
            {
                "id": f"social-{index}-{at or ''}",
                "kind": row.get("kind") or "social",
                "title": (row.get("actor") or {}).get("display_name") or "GRIID",
                "body": row.get("text") or "",
                "link": row.get("href") or "/v2/comunidad",
                "actor": row.get("actor"),
                "created_at": at,
                "read": bool(row.get("seen")),
                "source": "social",
            }
        )
    rows = session.execute(
        select(AppNotification)
        .where(AppNotification.user_id == user.id)
        .order_by(AppNotification.created_at.desc(), AppNotification.id.desc())
        .limit(60)
    ).scalars()
    for row in rows:
        items.append(
            {
                "id": f"app-{row.id}",
                "kind": row.kind or "sistema",
                "title": row.title or "GRIID",
                "body": row.body or "",
                "link": row.link or "",
                "actor": _actor_card(session, row.actor_id),
                "created_at": _iso(row.created_at),
                "read": row.read_at is not None,
                "source": "app",
            }
        )
    items.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    return items[:80]


@router.get("/home")
def home(
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    auth = optional_user(request, session)
    viewer = auth.user if auth else None
    wallet = None
    mission_data = None
    notices: list[dict] = []
    if viewer is not None:
        wallet = {
            "balance": int(viewer.credits_balance or 0),
            "followers": int(viewer.followers_count or 0),
            "following": int(viewer.following_count or 0),
        }
        mission_data = missions.snapshot(session, viewer.id)
        notices = _notification_list(session, viewer)
    return {
        "viewer": _self_user(viewer) if viewer else None,
        "feed": _home_feed_cards(session, viewer, limit=20),
        "stories": _active_stories(session, viewer),
        "wallet": wallet,
        "missions": mission_data,
        "notifications": notices,
    }


@router.get("/feed")
def feed(
    request: Request,
    limit: int = Query(30, ge=1, le=60),
    scope: str = Query("all", pattern="^(all|official|videos|following)$"),
    session: Session = Depends(get_session),
) -> dict:
    auth = optional_user(request, session)
    viewer = auth.user if auth else None
    if scope == "videos":
        items = [
            _post_card(session, post, viewer)
            for post in social_feed.feed(session, limit=limit, videos_only=True)
        ]
    else:
        items = _feed_cards(session, viewer, limit=limit)
    if scope == "official":
        items = [item for item in items if bool((item.get("author") or {}).get("is_verified"))]
    elif scope == "following":
        if viewer is None:
            raise _error("sin_sesion", "Inicia sesion para ver el contenido que sigues.", 401)
        followed = {int(row["id"]) for row in social_graph.following_of(session, viewer.id, limit=200)}
        items = [item for item in items if int(item.get("user_id") or 0) in followed]
    return {"items": items, "scope": scope}


@router.get("/posts/{post_id}")
def post_detail(
    post_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    auth = optional_user(request, session)
    post = session.get(SocialPost, int(post_id))
    if post is None or post.deleted_at is not None:
        raise _error("no_encontrada", "Esa publicacion no existe.", 404)
    return {"post": _post_card(session, post, auth.user if auth else None)}


@router.post("/posts/{post_id}/view")
def view_post(
    post_id: int,
    request: Request,
    auth: Auth | None = Depends(optional_user),
    session: Session = Depends(get_session),
) -> dict:
    """Cuenta una reproduccion unica por visitante y publicacion.

    El cliente no envia el total: solo pide registrar que vio la publicacion.
    La respuesta devuelve el contador real, incluso cuando la visita ya estaba
    contada. Para anonimos se usa un hash de IP y user-agent, sin guardar la IP.
    """
    _limit(request, "post_view", 240)
    post = session.get(SocialPost, int(post_id))
    if post is None or post.deleted_at is not None:
        raise _error("no_encontrada", "Esa publicacion no existe.", 404)
    if auth is not None:
        viewer_key = f"u:{auth.user.id}"
        user_id: int | None = int(auth.user.id)
    else:
        user_agent = request.headers.get("user-agent", "")
        digest = hashlib.sha256(
            f"{_client_ip(request)}|{user_agent}".encode("utf-8")
        ).hexdigest()[:40]
        viewer_key = f"a:{digest}"
        user_id = None
    exists = session.execute(
        select(PostView.id).where(
            PostView.post_id == int(post.id),
            PostView.viewer_key == viewer_key,
        )
    ).scalar_one_or_none()
    if exists is not None:
        return {"views": int(post.view_count or 0), "counted": False}
    session.add(PostView(post_id=int(post.id), viewer_key=viewer_key, user_id=user_id))
    post.view_count = int(post.view_count or 0) + 1
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        current = session.get(SocialPost, int(post.id))
        return {"views": int(current.view_count or 0) if current else 0, "counted": False}
    return {"views": int(post.view_count or 0), "counted": True}


@router.post("/posts/{post_id}/photo-view")
def view_photo(
    post_id: int,
    request: Request,
    photo_index: int = Query(0, ge=0, le=9, alias="index"),
    auth: Auth | None = Depends(optional_user),
    session: Session = Depends(get_session),
) -> dict:
    """Cuenta una apertura por foto, visitante y dia UTC.

    El visor guarda una marca en ``sessionStorage`` por foto para no repetir la
    llamada durante la misma sesion; el backend vuelve a deduplicar por dia.
    ``social_posts.view_count`` suma todas las fotos y alimenta el contador del
    feed; ``views`` es la visita concreta de la foto y ``post_views`` el total.
    """
    _limit(request, "photo_view", 240)
    post = session.get(SocialPost, int(post_id))
    if post is None or post.deleted_at is not None:
        raise _error("no_encontrada", "Esa publicacion no existe.", 404)
    if (post.visibility or "public") == "private" and (
        auth is None or int(auth.user.id) != int(post.user_id)
    ):
        raise _error("no_encontrada", "Esa publicacion no existe.", 404)
    media_count = int(
        session.execute(
            select(func.count(PostMedia.id)).where(
                PostMedia.post_id == int(post.id),
                PostMedia.kind == "image",
            )
        ).scalar_one()
        or 0
    )
    if media_count == 0 and (post.media_url or "").strip():
        media_count = 1
    if photo_index >= media_count:
        raise _error("no_encontrada", "Esa foto no existe.", 404)

    if auth is not None:
        viewer_key = f"u:{auth.user.id}"
        user_id: int | None = int(auth.user.id)
    else:
        user_agent = request.headers.get("user-agent", "")
        digest = hashlib.sha256(
            f"{_client_ip(request)}|{user_agent}".encode("utf-8")
        ).hexdigest()[:40]
        viewer_key = f"a:{digest}"
        user_id = None
    day = _utcnow().date()
    filters = (
        PhotoView.post_id == int(post.id),
        PhotoView.photo_index == photo_index,
    )
    exists = session.execute(
        select(PhotoView.id).where(
            *filters,
            PhotoView.viewer_key == viewer_key,
            PhotoView.day == day,
        )
    ).scalar_one_or_none()
    views = int(
        session.execute(
            select(func.count(PhotoView.id)).where(*filters)
        ).scalar_one()
        or 0
    )
    if exists is not None:
        return {"views": views, "counted": False, "post_views": int(post.view_count or 0)}
    session.add(
        PhotoView(
            post_id=int(post.id),
            photo_index=photo_index,
            viewer_key=viewer_key,
            user_id=user_id,
            day=day,
        )
    )
    post.view_count = int(post.view_count or 0) + 1
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        views = int(
            session.execute(
                select(func.count(PhotoView.id)).where(*filters)
            ).scalar_one()
            or 0
        )
        current = session.get(SocialPost, int(post.id))
        return {
            "views": views,
            "counted": False,
            "post_views": int(current.view_count or 0) if current else 0,
        }
    return {"views": views + 1, "counted": True, "post_views": int(post.view_count or 0)}


@router.post("/posts", status_code=201)
def create_post(
    payload: PostIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "post", 20)
    from . import video_rights

    try:
        video_rights.ensure_declared(
            declared=payload.rights_declared, clip_url=payload.clip_url
        )
        video_rights.ensure_length(
            clip_url=payload.clip_url or "", clip_seconds=payload.clip_seconds
        )
    except video_rights.RightsError as exc:
        raise _error(exc.code, exc.message, exc.status) from None
    try:
        post = social_feed.publish(
            session,
            user=auth.user,
            body=payload.body,
            game_uid=payload.game_uid,
            region=payload.region,
            allow_feed_publish=payload.allow_feed_publish,
            media_url=payload.media_url,
            media_urls=list(payload.media_urls or []),
            music=(payload.music.model_dump() if payload.music else None),
            clip_url=payload.clip_url,
            clip_poster_url=payload.clip_poster_url,
            clip_seconds=payload.clip_seconds,
        )
        referrals.activate(session, user=auth.user)
        followers = session.execute(
            select(Follow.follower_id).where(Follow.followee_id == auth.user.id)
        ).scalars().all()
        for follower_id in followers:
            _notify(
                session,
                user_id=int(follower_id),
                kind="publicacion",
                title=accounts.display_name_for(auth.user),
                body=(
                    "publico un video nuevo en GRIID."
                    if payload.clip_url
                    else "publico algo nuevo en GRIID."
                ),
                link=f"/v2/u/{auth.user.id}",
                actor_id=auth.user.id,
                dedupe_key=f"post:{post.id}:{follower_id}",
            )
        if video_rights.requires_declaration(clip_url=payload.clip_url):
            post.rights_declared_at = _utcnow()
            video_rights.record_declaration(
                session, user_id=auth.user.id, target_type="post", target_id=post.id
            )
        _audit(session, actor_id=auth.user.id, action="post.create", target_type="post", target_id=post.id)
        session.commit()
    except social_feed.SocialError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, 422) from exc
    return {"ok": True, "post": _post_card(session, post, auth.user)}


@router.post("/commands", status_code=201)
def create_command(
    payload: CommandIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "command", 10)
    try:
        post = commands_mod.create_command(
            session,
            user=auth.user,
            title=payload.title,
            summary=payload.summary,
            category=payload.category,
            format=payload.format,
            risk=payload.risk,
            requirements=payload.requirements,
            revert_text=payload.revert_text,
            tested_on=payload.tested_on,
            android_min=payload.android_min,
            android_max=payload.android_max,
            source_url=payload.source_url,
            cover_url=payload.cover_url,
            entries=[entry.model_dump() for entry in payload.entries],
            allow_feed_publish=payload.allow_feed_publish,
        )
        followers = session.execute(
            select(Follow.follower_id).where(Follow.followee_id == auth.user.id)
        ).scalars().all()
        for follower_id in followers:
            _notify(
                session,
                user_id=int(follower_id),
                kind="publicacion",
                title=accounts.display_name_for(auth.user),
                body="publico un comando nuevo en GRIID.",
                link=f"/v2/u/{auth.user.id}",
                actor_id=auth.user.id,
                dedupe_key=f"command:{post.id}:{follower_id}",
            )
        _audit(session, actor_id=auth.user.id, action="command.create", target_type="post", target_id=post.id)
        session.commit()
    except commands_mod.CommandError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, exc.status) from exc
    except social_feed.SocialError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, 422) from exc
    return {"ok": True, "post": _post_card(session, post, auth.user)}


@router.get("/commands")
def list_commands(
    request: Request,
    category: str = Query("", max_length=16),
    limit: int = Query(30, ge=1, le=60),
    session: Session = Depends(get_session),
) -> dict:
    auth = optional_user(request, session)
    viewer = auth.user if auth else None
    posts = commands_mod.list_commands(session, limit=limit, category=category)
    return {
        "items": [_post_card(session, post, viewer) for post in posts],
        "category": category,
    }


@router.post("/commands/{post_id}/copy")
def copy_command(
    post_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "command-copy", 120)
    try:
        count = commands_mod.increment_copy(session, post_id)
    except commands_mod.CommandError as exc:
        raise _error(exc.code, exc.message, exc.status) from exc
    return {"ok": True, "copy_count": count}


@router.delete("/posts/{post_id}")
def delete_post(
    post_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    if not social_feed.delete_post(session, user=auth.user, post_id=post_id):
        raise _error("no_permitido", "No puedes borrar esa publicacion.", 404)
    _audit(session, actor_id=auth.user.id, action="post.delete", target_type="post", target_id=post_id)
    session.commit()
    return {"ok": True}


@router.post("/posts/{post_id}/reaction")
def react(
    post_id: int,
    payload: ReactionIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    try:
        state = social_graph.toggle_like(
            session, user=auth.user, post_id=post_id, kind=payload.kind
        )
        post = session.get(SocialPost, int(post_id))
        if post is not None and post.user_id != auth.user.id:
            _notify(
                session,
                user_id=post.user_id,
                kind="reaccion",
                title=accounts.display_name_for(auth.user),
                body="reacciono a tu publicacion.",
                link=f"/v2/posts/{post.id}",
                actor_id=auth.user.id,
                dedupe_key=f"react:{post.id}:{auth.user.id}:{payload.kind}",
            )
        _audit(session, actor_id=auth.user.id, action="post.react", target_type="post", target_id=post_id, detail=payload.kind)
        session.commit()
    except social_graph.SocialGraphError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, 422) from exc
    return {"ok": True, "state": state}


@router.post("/posts/{post_id}/likes")
def like_post(
    post_id: int,
    request: Request,
    payload: ReactionIn | None = None,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    """Crea o fija un like. Dos POST del mismo usuario no suman dos filas."""
    _limit(request, "post_like", 60)
    try:
        state = social_graph.like_post(
            session,
            user=auth.user,
            post_id=post_id,
            kind=(payload.kind if payload else "like"),
        )
        referrals.activate(session, user=auth.user)
        _audit(
            session,
            actor_id=auth.user.id,
            action="post.like",
            target_type="post",
            target_id=post_id,
        )
        session.commit()
    except social_graph.SocialGraphError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, 422) from exc
    return {"ok": True, "state": state}


@router.delete("/posts/{post_id}/likes")
def unlike_post(
    post_id: int,
    request: Request,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    """Retira el like. Es idempotente: borrar dos veces no falla."""
    _limit(request, "post_unlike", 60)
    try:
        state = social_graph.unlike_post(session, user=auth.user, post_id=post_id)
        _audit(
            session,
            actor_id=auth.user.id,
            action="post.unlike",
            target_type="post",
            target_id=post_id,
        )
        session.commit()
    except social_graph.SocialGraphError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, 422) from exc
    return {"ok": True, "state": state}


@router.get("/posts/{post_id}/likes")
def like_status(
    post_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    """Contador real y estado del visitante, sin exigir sesión."""
    auth = optional_user(request, session)
    post = session.get(SocialPost, int(post_id))
    if post is None or post.deleted_at is not None:
        raise _error("no_encontrada", "Esa publicacion no existe.", 404)
    viewer_id = auth.user.id if auth else 0
    return {
        "post_id": int(post_id),
        "likes": social_graph.like_count(session, post_id),
        "liked": bool(viewer_id and social_graph.has_liked(
            session, post_id=post_id, user_id=viewer_id
        )),
        "reaction": (
            social_graph.my_reaction(session, post_id=post_id, user_id=viewer_id)
            if viewer_id
            else ""
        ),
        "breakdown": social_graph.reaction_breakdown(session, post_id),
    }


@router.get("/me/likes")
def my_likes(
    request: Request,
    limit: int = Query(50, ge=1, le=100),
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    """Publicaciones a las que la cuenta reaccionó, con el mismo contrato del feed."""
    _limit(request, "my_likes", 60)
    posts = social_graph.liked_posts(session, auth.user.id, limit=limit)
    return {"items": [_post_card(session, post, auth.user) for post in posts]}


@router.get("/me/following/ids")
def my_following_ids(
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    """IDs de las cuentas que sigue el usuario, para pintar botones sin N+1."""
    rows = session.execute(
        select(Follow.followee_id).where(Follow.follower_id == auth.user.id)
    ).scalars().all()
    return {"items": [int(value) for value in rows]}


@router.post("/posts/{post_id}/save")
def save_post(
    post_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    try:
        state = social_graph.toggle_save(session, user=auth.user, post_id=post_id)
    except social_graph.SocialGraphError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, 422) from exc
    return {"ok": True, "state": state}


@router.post("/posts/{post_id}/share")
def share_post(
    post_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    post = session.get(SocialPost, int(post_id))
    if post is None or post.deleted_at is not None:
        raise _error("no_encontrada", "Esa publicacion no existe.", 404)
    session.add(PostShare(post_id=post.id, user_id=auth.user.id, created_at=_utcnow()))
    _audit(session, actor_id=auth.user.id, action="post.share", target_type="post", target_id=post.id)
    session.commit()
    return {"ok": True}


@router.get("/posts/{post_id}/comments")
def comments(
    post_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    post = session.get(SocialPost, int(post_id))
    if post is None or post.deleted_at is not None:
        raise _error("no_encontrada", "Esa publicacion no existe.", 404)
    auth = optional_user(request, session)
    return {
        "items": social_graph.comments_for(
            session,
            post.id,
            limit=100,
            viewer_id=auth.user.id if auth else None,
        )
    }


@router.post("/comments/{comment_id}/like")
def like_comment(
    comment_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    try:
        state = social_graph.toggle_comment_like(
            session, user=auth.user, comment_id=comment_id
        )
    except social_graph.SocialGraphError as exc:
        raise _error(exc.code, exc.message, 404) from exc
    return {"ok": True, "state": state}


@router.post("/posts/{post_id}/comments", status_code=201)
def create_comment(
    post_id: int,
    payload: CommentIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    try:
        comment = social_graph.add_comment(
            session, user=auth.user, post_id=post_id, body=payload.body
        )
        referrals.activate(session, user=auth.user)
        post = session.get(SocialPost, int(post_id))
        if post is not None and post.user_id != auth.user.id:
            _notify(
                session,
                user_id=post.user_id,
                kind="comentario",
                title=accounts.display_name_for(auth.user),
                body="comento tu publicacion.",
                link=f"/v2/posts/{post.id}?comment={comment.id}",
                actor_id=auth.user.id,
                dedupe_key=f"comment:{comment.id}",
            )
        _audit(session, actor_id=auth.user.id, action="comment.create", target_type="post", target_id=post_id)
        session.commit()
    except social_graph.SocialGraphError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, 422) from exc
    return {"ok": True, "comment": comment.id}


@router.delete("/comments/{comment_id}")
def delete_comment(
    comment_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    if not social_graph.delete_comment(session, user=auth.user, comment_id=comment_id):
        raise _error("no_permitido", "No puedes borrar ese comentario.", 404)
    _audit(session, actor_id=auth.user.id, action="comment.delete", target_type="comment", target_id=comment_id)
    session.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Stories and uploads
# --------------------------------------------------------------------------- #
@router.get("/stories")
def stories(request: Request, session: Session = Depends(get_session)) -> dict:
    auth = optional_user(request, session)
    return {"items": _active_stories(session, auth.user if auth else None)}


@router.get("/stories/archive")
def story_archive(
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    """Historial propio: activas y caducadas, sin inventar retencion."""
    rows = session.execute(
        select(Story)
        .where(Story.user_id == auth.user.id, Story.deleted_at.is_(None))
        .order_by(Story.created_at.desc())
        .limit(100)
    ).scalars()
    return {"items": [_story_card(session, story, auth.user) for story in rows]}


@router.get("/stories/highlights")
def story_highlights(
    user_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    auth = optional_user(request, session)
    viewer = auth.user if auth else None
    person = session.get(User, int(user_id))
    if person is None:
        raise _error("no_encontrada", "Ese perfil no existe.", 404)
    if person.is_private and not (
        viewer
        and (
            int(viewer.id) == int(person.id)
            or social_graph.is_following(
                session, follower_id=viewer.id, followee_id=person.id
            )
        )
    ):
        return {"items": []}
    rows = session.execute(
        select(StoryHighlight)
        .where(
            StoryHighlight.user_id == person.id,
            StoryHighlight.deleted_at.is_(None),
        )
        .order_by(StoryHighlight.created_at.desc())
        .limit(30)
    ).scalars()
    return {
        "items": [
            card
            for highlight in rows
            if (card := _story_highlight_card(session, highlight, viewer))["stories"]
        ]
    }


def _highlight_stories(
    session: Session, user_id: int, story_ids: list[int]
) -> list[Story]:
    ids = list(dict.fromkeys(int(value) for value in story_ids))
    if not ids:
        raise _error("vacia", "Elige al menos una historia.", 422)
    if len(ids) > 50:
        raise _error("limite", "Una destacada admite 50 historias como maximo.", 422)
    rows = session.execute(
        select(Story).where(
            Story.id.in_(ids),
            Story.user_id == int(user_id),
            Story.deleted_at.is_(None),
        )
    ).scalars().all()
    by_id = {int(story.id): story for story in rows}
    if len(by_id) != len(ids):
        raise _error("historia_invalida", "Alguna historia no pertenece a esta cuenta.", 422)
    return [by_id[value] for value in ids]


def _replace_highlight_items(
    session: Session, highlight: StoryHighlight, stories: list[Story]
) -> None:
    session.execute(
        delete(StoryHighlightItem).where(
            StoryHighlightItem.highlight_id == highlight.id
        )
    )
    for position, story in enumerate(stories):
        session.add(
            StoryHighlightItem(
                highlight_id=highlight.id,
                story_id=story.id,
                position=position,
            )
        )


@router.post("/stories/highlights", status_code=201)
def create_story_highlight(
    payload: StoryHighlightIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    title = _clean_text(payload.title, limit=40, label="El titulo")
    stories = _highlight_stories(session, auth.user.id, payload.story_ids)
    total = int(
        session.scalar(
            select(func.count()).select_from(StoryHighlight).where(
                StoryHighlight.user_id == auth.user.id,
                StoryHighlight.deleted_at.is_(None),
            )
        )
        or 0
    )
    if total >= 30:
        raise _error("limite", "Ya tienes el maximo de historias destacadas.", 422)
    highlight = StoryHighlight(
        user_id=auth.user.id,
        title=title,
        created_at=_utcnow(),
        updated_at=_utcnow(),
    )
    session.add(highlight)
    session.flush()
    _replace_highlight_items(session, highlight, stories)
    _audit(
        session,
        actor_id=auth.user.id,
        action="story.highlight.create",
        target_type="story_highlight",
        target_id=highlight.id,
    )
    session.commit()
    return {"ok": True, "highlight": _story_highlight_card(session, highlight, auth.user)}


@router.patch("/stories/highlights/{highlight_id}")
def update_story_highlight(
    highlight_id: int,
    payload: StoryHighlightPatchIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    highlight = session.get(StoryHighlight, int(highlight_id))
    if highlight is None or highlight.deleted_at is not None:
        raise _error("no_encontrada", "Esa destacada no existe.", 404)
    if int(highlight.user_id) != int(auth.user.id):
        raise _error("no_permitido", "No puedes editar esa destacada.", 403)
    if payload.title is not None:
        highlight.title = _clean_text(payload.title, limit=40, label="El titulo")
    if payload.story_ids is not None:
        _replace_highlight_items(
            session,
            highlight,
            _highlight_stories(session, auth.user.id, payload.story_ids),
        )
    highlight.updated_at = _utcnow()
    session.commit()
    return {"ok": True, "highlight": _story_highlight_card(session, highlight, auth.user)}


@router.delete("/stories/highlights/{highlight_id}")
def delete_story_highlight(
    highlight_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    highlight = session.get(StoryHighlight, int(highlight_id))
    if highlight is None or highlight.deleted_at is not None:
        raise _error("no_encontrada", "Esa destacada no existe.", 404)
    if int(highlight.user_id) != int(auth.user.id):
        raise _error("no_permitido", "No puedes borrar esa destacada.", 403)
    session.execute(
        delete(StoryHighlightItem).where(
            StoryHighlightItem.highlight_id == highlight.id
        )
    )
    highlight.deleted_at = _utcnow()
    highlight.updated_at = _utcnow()
    session.commit()
    return {"ok": True}


@router.get("/stories/{story_id}/viewers")
def story_viewers(
    story_id: int,
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    story = session.get(Story, int(story_id))
    if story is None or story.deleted_at is not None:
        raise _error("no_encontrada", "La historia no existe.", 404)
    if int(story.user_id) != int(auth.user.id) and not auth.user.is_moderator:
        raise _error("no_permitido", "Solo el autor puede ver quien vio la historia.", 403)
    rows = session.execute(
        select(StoryView, User)
        .join(User, User.id == StoryView.user_id)
        .where(StoryView.story_id == story.id, StoryView.user_id != auth.user.id)
        .order_by(StoryView.viewed_at.desc(), StoryView.user_id.asc())
    ).all()
    items = []
    for view, viewer in rows:
        follows_you = social_graph.is_following(
            session, follower_id=viewer.id, followee_id=auth.user.id
        )
        you_follow = social_graph.is_following(
            session, follower_id=auth.user.id, followee_id=viewer.id
        )
        items.append(
            {
                "user": _public_user(viewer),
                "viewed_at": _iso(view.viewed_at),
                "follows_you": follows_you,
                "you_follow": you_follow,
            }
        )
    return {"items": items, "total": len(items), "views": len(items)}


@router.post("/stories", status_code=201)
def create_story(
    payload: StoryIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "story", 10)
    body = " ".join(str(payload.body or "").split()).strip()
    media = str(payload.media_url or "").strip()
    poster = str(payload.poster_url or "").strip()
    layers = _normalize_story_layers(payload.layers)
    if not body and not media and not layers:
        raise _error("vacia", "La historia necesita texto, una imagen o una capa.", 422)
    if body:
        body = _clean_text(body, limit=280, label="La historia")
    if media and not _valid_story_media(media, owner_id=auth.user.id):
        raise _error(
            "media_invalida",
            "La imagen debe ser una subida privada de historia de esta cuenta.",
            422,
        )
    if poster and not _valid_story_media(poster, owner_id=auth.user.id):
        raise _error(
            "poster_invalido",
            "El poster debe ser una subida privada de historia de esta cuenta.",
            422,
        )
    visibility = str(payload.visibility or "public").strip().lower()
    if visibility not in STORY_VISIBILITIES:
        raise _error("visibilidad_invalida", "Visibilidad no admitida.", 422)
    audio = _normalize_story_audio(payload.audio) if payload.audio else None
    verified_music = None
    if payload.music and not audio:
        verified_music = _verify_story_music(session, auth.user.id, payload.music)
    media_kind = "image"
    if media:
        kind = uploads.detect_story_media_from_path(
            uploads.story_media_path(media, owner_id=auth.user.id)
        )
        media_kind = kind or "image"
    from . import video_rights

    try:
        video_rights.ensure_declared(
            declared=payload.rights_declared, media_kind=media_kind
        )
    except video_rights.RightsError as exc:
        raise _error(exc.code, exc.message, exc.status) from None
    story = Story(
        user_id=auth.user.id,
        body=body,
        media_url=media,
        poster_url=poster,
        media_kind=media_kind,
        layers=layers,
        audio=audio,
        visibility=visibility,
        created_at=_utcnow(),
        expires_at=_utcnow() + STORY_TTL,
    )
    session.add(story)
    session.flush()
    if verified_music:
        session.add(
            StoryMusic(
                story_id=story.id,
                user_id=auth.user.id,
                provider=verified_music.get("provider") or "epidemic_sound",
                track_id=verified_music["track_id"],
                title=verified_music["title"],
                artists=verified_music["artists"],
                start_seconds=verified_music["start_seconds"],
                end_seconds=verified_music["end_seconds"],
                license_status=verified_music["license_status"],
                usage_scope=verified_music["usage_scope"],
                license_id=verified_music.get("license_id") or "",
                license_name=verified_music.get("license_name") or "",
                license_url=verified_music.get("license_url") or "",
                terms_commercial=verified_music.get("terms_commercial"),
                terms_credit=verified_music.get("terms_credit") or "",
                terms_share_alike=verified_music.get("terms_share_alike"),
                attribution=verified_music.get("attribution") or "",
                credit_line=verified_music.get("credit_line") or "",
                source_page=verified_music.get("source_page") or "",
                page_url=verified_music.get("page_url") or "",
                preview_url=verified_music.get("preview_url") or "",
                original_url=verified_music.get("original_url") or "",
            )
        )
    if video_rights.requires_declaration(media_kind=media_kind):
        story.rights_declared_at = _utcnow()
        video_rights.record_declaration(
            session, user_id=auth.user.id, target_type="story", target_id=story.id
        )
    _audit(session, actor_id=auth.user.id, action="story.create", target_type="story")
    session.commit()
    return {"ok": True, "story": _story_card(session, story, auth.user)}


@router.post("/stories/{story_id}/view")
def view_story(
    story_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    story = session.get(Story, int(story_id))
    if not _story_available(session, story, auth.user):
        raise _error("no_encontrada", "La historia ya no esta disponible.", 404)
    existing = session.get(StoryView, (story.id, auth.user.id))
    if existing is None:
        session.add(StoryView(story_id=story.id, user_id=auth.user.id, viewed_at=_utcnow()))
        story.views = int(story.views or 0) + 1
        session.commit()
    return {"ok": True, "views": int(story.views or 0)}


@router.get("/stories/{story_id}/media")
def story_media(
    story_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> FileResponse:
    story = session.get(Story, int(story_id))
    auth = optional_user(request, session)
    viewer = auth.user if auth else None
    if not _story_available(session, story, viewer):
        raise _error("no_encontrada", "La historia ya no esta disponible.", 404)
    media = str(story.media_url or "")
    path = uploads.story_media_path(media, owner_id=story.user_id)
    if not media or path is None or not path.is_file():
        raise _error("no_encontrada", "La historia ya no esta disponible.", 404)
    media_type = uploads.media_type_for_path(path)
    return FileResponse(
        path,
        media_type=media_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/stories/{story_id}/poster")
def story_poster(
    story_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> FileResponse:
    story = session.get(Story, int(story_id))
    auth = optional_user(request, session)
    viewer = auth.user if auth else None
    if not _story_available(session, story, viewer):
        raise _error("no_encontrada", "La historia ya no esta disponible.", 404)
    poster = str(story.poster_url or "")
    path = uploads.story_media_path(poster, owner_id=story.user_id)
    if not poster or path is None or not path.is_file():
        raise _error("no_encontrada", "La historia no tiene poster.", 404)
    return FileResponse(
        path,
        media_type=uploads.media_type_for_path(path),
        headers={
            "Cache-Control": "private, max-age=60",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _story_for_reaction(story_id: int, auth: Auth, session: Session) -> Story:
    story = session.get(Story, int(story_id))
    if not _story_available(session, story, auth.user):
        raise _error("no_encontrada", "La historia ya no esta disponible.", 404)
    return story


@router.post("/stories/{story_id}/reaction")
def react_story(
    story_id: int,
    payload: StoryReactionIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    story = _story_for_reaction(story_id, auth, session)
    kind = str(payload.kind or "heart").strip().lower()
    if kind not in STORY_REACTION_KINDS:
        raise _error("reaccion_invalida", "Reaccion no admitida.", 422)
    reaction = session.get(StoryReaction, (story.id, auth.user.id))
    if reaction is None:
        session.add(
            StoryReaction(story_id=story.id, user_id=auth.user.id, kind=kind)
        )
    else:
        reaction.kind = kind
        reaction.created_at = _utcnow()
    session.commit()
    counts, mine = _story_reaction_summary(session, int(story.id), auth.user)
    return {"ok": True, "reactions": counts, "my_reaction": mine}


@router.delete("/stories/{story_id}/reaction")
def unreact_story(
    story_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    story = _story_for_reaction(story_id, auth, session)
    reaction = session.get(StoryReaction, (story.id, auth.user.id))
    if reaction is not None:
        session.delete(reaction)
        session.commit()
    counts, mine = _story_reaction_summary(session, int(story.id), auth.user)
    return {"ok": True, "reactions": counts, "my_reaction": mine}


@router.delete("/stories/{story_id}")
def delete_story(
    story_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    story = session.get(Story, int(story_id))
    if story is None:
        raise _error("no_encontrada", "La historia no existe.", 404)
    if story.user_id != auth.user.id and not auth.user.is_moderator:
        if not _can_view_story(session, story, auth.user):
            raise _error("no_encontrada", "La historia no existe.", 404)
        raise _error("no_permitido", "No puedes borrar esa historia.", 403)
    story.deleted_at = _utcnow()
    _audit(session, actor_id=auth.user.id, action="story.delete", target_type="story", target_id=story.id)
    session.commit()
    return {"ok": True}


@router.post("/uploads/image")
async def upload_image(
    request: Request,
    file: UploadFile = File(...),
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "upload", 20)
    data = await file.read()
    try:
        url = uploads.store_image(data, raw_name=file.filename or "", upload_dir=UPLOADS_DIR)
    except uploads.StorageError:
        raise _error("almacenamiento", "No se pudo guardar el archivo.", 503)
    except uploads.UploadError as exc:
        raise _error(exc.code, exc.message, 422) from exc
    return {"ok": True, "url": url}


@router.post("/uploads/story-image")
async def upload_story_image(
    request: Request,
    file: UploadFile = File(...),
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "upload", 20)
    data = await file.read()
    try:
        media_key = uploads.store_story_image(
            data,
            raw_name=file.filename or "",
            owner_id=auth.user.id,
            upload_dir=STORY_UPLOADS_DIR,
        )
    except uploads.StorageError:
        raise _error("almacenamiento", "No se pudo guardar el archivo.", 503)
    except uploads.UploadError as exc:
        raise _error(exc.code, exc.message, 422) from exc
    return {"ok": True, "media_key": media_key}


@router.post("/uploads/story-media")
async def upload_story_media(
    request: Request,
    file: UploadFile = File(...),
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    """Subida privada de historia: imagen o video, con magic bytes."""
    _limit(request, "upload", 20)
    data = await file.read()
    try:
        media_key, kind = uploads.store_story_media(
            data,
            raw_name=file.filename or "",
            owner_id=auth.user.id,
            upload_dir=STORY_UPLOADS_DIR,
        )
    except uploads.StorageError:
        raise _error("almacenamiento", "No se pudo guardar el archivo.", 503)
    except uploads.UploadError as exc:
        raise _error(exc.code, exc.message, 422) from exc
    return {"ok": True, "media_key": media_key, "media_kind": kind}


@router.post("/uploads/video")
async def upload_video(
    request: Request,
    file: UploadFile = File(...),
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "upload", 10)
    data = await file.read()
    try:
        url = await run_in_threadpool(
            uploads.store_video,
            data,
            raw_name=file.filename or "",
            upload_dir=UPLOADS_DIR,
        )
    except uploads.StorageError:
        raise _error("almacenamiento", "No se pudo guardar el archivo.", 503)
    except uploads.UploadError as exc:
        raise _error(exc.code, exc.message, 422) from exc
    return {"ok": True, "url": url}


@router.post("/uploads/audio")
async def upload_audio(
    request: Request,
    file: UploadFile = File(...),
    duration_ms: int = Form(0),
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    """Sube una nota de voz y devuelve su URL publica.

    La duracion la declara el cliente porque el servidor no decodifica audio;
    se acota para que un valor absurdo no rompa la interfaz.
    """
    _limit(request, "upload", 20)
    data = await file.read()
    try:
        url = uploads.store_audio(
            data, raw_name=file.filename or "nota-de-voz", upload_dir=UPLOADS_DIR
        )
    except uploads.StorageError:
        raise _error("almacenamiento", "No se pudo guardar el archivo.", 503)
    except uploads.UploadError as exc:
        raise _error(exc.code, exc.message, 422) from exc
    return {
        "ok": True,
        "url": url,
        "duration_ms": max(0, min(int(duration_ms or 0), 300_000)),
    }


# --------------------------------------------------------------------------- #
# Profiles, directory and search
# --------------------------------------------------------------------------- #
@router.get("/profiles/{user_id}")
def profile(
    user_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    auth = optional_user(request, session)
    viewer = auth.user if auth else None
    person = session.get(User, int(user_id))
    if person is None:
        raise _error("no_encontrada", "Ese perfil no existe.", 404)
    is_owner = bool(viewer and viewer.id == person.id)
    following = bool(
        viewer
        and viewer.id != person.id
        and social_graph.is_following(session, follower_id=viewer.id, followee_id=person.id)
    )
    restricted = bool(person.is_private and not is_owner and not following)
    data = {
        "profile": _public_user(person),
        "is_owner": is_owner,
        "is_following": following,
        "restricted": restricted,
        "posts": [] if restricted else [
            _post_card(session, post, viewer)
            for post in social_feed.posts_for_user(
                session, person.id, limit=20, include_commands=False
            )
        ],
        "commands": [] if restricted else [
            _post_card(session, post, viewer)
            for post in commands_mod.list_commands(
                session, limit=20, author_id=person.id
            )
        ],
        "stories": [] if restricted else [
            _story_card(session, story, viewer)
            for story in session.execute(
                select(Story).where(
                    Story.user_id == person.id,
                    Story.deleted_at.is_(None),
                    Story.expires_at > _utcnow(),
                ).order_by(Story.created_at.desc()).limit(20)
            ).scalars()
        ],
        "highlights": [] if restricted else [
            card
            for highlight in session.execute(
                select(StoryHighlight)
                .where(
                    StoryHighlight.user_id == person.id,
                    StoryHighlight.deleted_at.is_(None),
                )
                .order_by(StoryHighlight.created_at.desc())
                .limit(30)
            ).scalars()
            if (card := _story_highlight_card(session, highlight, viewer))["stories"]
        ],
        "stats": social_feed.counts_for_user(session, person.id),
        "activity": ranks.activity_for_user(session, person.id),
    }
    if restricted:
        data["profile"] = {
            "id": int(person.id),
            "display_name": accounts.display_name_for(person),
            "avatar": person.avatar or "",
            "frame": accounts.visible_frame(person.frame or "", bool(person.is_verified)),
            "is_private": True,
            "is_online": presence.is_online(person),
        }
    return data


@router.get("/profiles/{user_id}/commands")
def profile_commands(
    user_id: int,
    request: Request,
    category: str = Query("", max_length=16),
    limit: int = Query(30, ge=1, le=60),
    session: Session = Depends(get_session),
) -> dict:
    auth = optional_user(request, session)
    viewer = auth.user if auth else None
    person = session.get(User, int(user_id))
    if person is None:
        raise _error("no_encontrada", "Ese perfil no existe.", 404)
    is_owner = bool(viewer and viewer.id == person.id)
    following = bool(
        viewer
        and viewer.id != person.id
        and social_graph.is_following(session, follower_id=viewer.id, followee_id=person.id)
    )
    if person.is_private and not is_owner and not following:
        return {"items": [], "restricted": True}
    posts = commands_mod.list_commands(
        session, limit=limit, category=category, author_id=person.id
    )
    return {
        "items": [_post_card(session, post, viewer) for post in posts],
        "restricted": False,
    }


@router.post("/profiles/{user_id}/follow")
def follow(
    user_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    try:
        created = social_graph.follow(session, follower=auth.user, followee_id=user_id)
        if created:
            _notify(
                session,
                user_id=user_id,
                kind="seguidor",
                title=accounts.display_name_for(auth.user),
                body="empezo a seguirte.",
                link=f"/v2/u/{auth.user.id}",
                actor_id=auth.user.id,
                dedupe_key=f"follow:{auth.user.id}:{user_id}",
            )
            _audit(session, actor_id=auth.user.id, action="follow.create", target_type="user", target_id=user_id)
            session.commit()
    except social_graph.SocialGraphError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, 422) from exc
    return {"ok": True, "following": True}


@router.delete("/profiles/{user_id}/follow")
def unfollow(
    user_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    changed = social_graph.unfollow(session, follower=auth.user, followee_id=user_id)
    if changed:
        _audit(session, actor_id=auth.user.id, action="follow.delete", target_type="user", target_id=user_id)
        session.commit()
    return {"ok": True, "following": False}


@router.get("/profiles/{user_id}/followers")
def profile_followers(
    user_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    auth = optional_user(request, session)
    viewer = auth.user if auth else None
    person = session.get(User, int(user_id))
    if person is None:
        raise _error("no_encontrada", "Ese perfil no existe.", 404)
    is_owner = bool(viewer and viewer.id == person.id)
    following = bool(
        viewer
        and viewer.id != person.id
        and social_graph.is_following(session, follower_id=viewer.id, followee_id=person.id)
    )
    if person.is_private and not is_owner and not following:
        raise _error("perfil_privado", "Ese perfil es privado.", 403)
    return {"items": social_graph.followers_of(session, person.id, limit=100)}


@router.get("/profiles/{user_id}/following")
def profile_following(
    user_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    auth = optional_user(request, session)
    viewer = auth.user if auth else None
    person = session.get(User, int(user_id))
    if person is None:
        raise _error("no_encontrada", "Ese perfil no existe.", 404)
    is_owner = bool(viewer and viewer.id == person.id)
    following = bool(
        viewer
        and viewer.id != person.id
        and social_graph.is_following(session, follower_id=viewer.id, followee_id=person.id)
    )
    if person.is_private and not is_owner and not following:
        raise _error("perfil_privado", "Ese perfil es privado.", 403)
    return {"items": social_graph.following_of(session, person.id, limit=100)}


@router.get("/leaderboard")
def leaderboard(
    metric: str = Query("activity", pattern="^(activity|followers|likes)$"),
    limit: int = Query(50, ge=1, le=100),
    session: Session = Depends(get_session),
) -> dict:
    users = session.execute(select(User).limit(300)).scalars().all()
    rows = []
    for user in users:
        activity = ranks.activity_for_user(session, user.id)
        score = ranks.activity_score(**activity)
        rows.append(
            {
                "user": _public_user(user),
                "score": score,
                "activity": activity,
                "followers": int(user.followers_count or 0),
                "likes": int(user.likes_received_count or 0),
            }
        )
    key = {"activity": "score", "followers": "followers", "likes": "likes"}[metric]
    rows.sort(key=lambda row: (-int(row[key]), row["user"]["id"]))
    return {"metric": metric, "items": rows[:limit]}


@router.get("/directory")
def directory(
    q: str = Query("", max_length=80),
    verified: bool = False,
    sort: str = Query("recent", pattern="^(recent|oldest|newest|random)$"),
    seed: int = Query(0, ge=0, le=999_999),
    limit: int = Query(40, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
) -> dict:
    stmt = select(User).where(User.is_private.is_(False))
    if q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                User.display_name.ilike(term),
                User.first_name.ilike(term),
                User.squad.ilike(term),
                User.handle.ilike(term),
                User.email.ilike(term),
            )
        )
    if verified:
        stmt = stmt.where(User.is_verified.is_(True))
    total = int(
        session.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    )
    effective_seed = (seed or 1) if sort == "random" else 0
    order = {
        "oldest": (User.id.asc(),),
        "newest": (User.id.desc(),),
        "random": (
            (
                (
                    (cast(User.id, BigInteger) * cast(User.id, BigInteger))
                    % 1_000_003
                )
                * 1_103_515_245
                + effective_seed * 1_234_567_891
            )
            % 2_147_483_647,
            User.id.asc(),
        ),
        "recent": (User.followers_count.desc(), User.id.asc()),
    }[sort]
    users = session.execute(
        stmt.order_by(*order).offset(offset).limit(limit)
    ).scalars().all()
    return {
        "items": [_public_user(user) for user in users],
        "total": total,
        "offset": offset,
        "limit": limit,
        "sort": sort,
        "seed": effective_seed,
    }


@router.get("/directory/online")
def directory_online(
    limit: int = Query(20, ge=1, le=50),
    scope: str = Query("all", pattern="^(all|contacts)$"),
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    """Personas con presencia vigente para la fila de historias.

    ``scope=contacts`` limita la fila de Mensajes a cuentas que el usuario ya
    sigue o con las que ya tiene una conversación. En Inicio se usa ``all``.

    Se ordena por la última señal y se filtra en Python porque SQLite guarda
    ``last_seen_at`` sin zona; comparar texto contra un instante consciente
    daría resultados distintos que Postgres. El límite de lectura es acotado.
    """
    query = select(User).where(
        User.is_private.is_(False), User.last_seen_at.is_not(None)
    )
    if scope == "contacts":
        followed = select(Follow.followee_id).where(
            Follow.follower_id == auth.user.id
        )
        conversations = select(ConversationParticipant.conversation_id).where(
            ConversationParticipant.user_id == auth.user.id
        )
        chatted = select(ConversationParticipant.user_id).where(
            ConversationParticipant.conversation_id.in_(conversations),
            ConversationParticipant.user_id != auth.user.id,
        )
        query = query.where(or_(User.id.in_(followed), User.id.in_(chatted)))
    candidates = session.execute(
        query.order_by(User.last_seen_at.desc()).limit(100)
    ).scalars().all()
    items = [
        _public_user(user)
        for user in candidates
        if user.id != auth.user.id and presence.is_online(user)
    ]
    return {"items": items[:limit]}


@router.get("/search")
def search(
    q: str = Query("", max_length=80),
    limit: int = Query(20, ge=1, le=50),
    session: Session = Depends(get_session),
) -> dict:
    term = q.strip()
    if len(term) < 2:
        return {"users": [], "posts": [], "rewards": []}
    like = f"%{term}%"
    users = session.execute(
        select(User)
        .where(
            User.is_private.is_(False),
            or_(
                User.display_name.ilike(like),
                User.first_name.ilike(like),
                User.squad.ilike(like),
                User.handle.ilike(like),
            ),
        )
        .order_by(User.followers_count.desc())
        .limit(limit)
    ).scalars().all()
    posts = session.execute(
        select(SocialPost)
        .where(
            SocialPost.deleted_at.is_(None),
            SocialPost.allow_feed_publish.is_(True),
            SocialPost.body.ilike(like),
        )
        .order_by(SocialPost.created_at.desc())
        .limit(limit)
    ).scalars().all()
    _ensure_reward_catalog(session)
    rewards = session.execute(
        select(RewardItem).where(
            RewardItem.active.is_(True),
            or_(RewardItem.name.ilike(like), RewardItem.description.ilike(like)),
        ).limit(limit)
    ).scalars().all()
    return {
        "users": [_public_user(user) for user in users],
        "posts": [_post_card(session, post, None) for post in posts],
        "rewards": [_reward_card(item) for item in rewards],
    }


# --------------------------------------------------------------------------- #
# Notifications
# --------------------------------------------------------------------------- #
@router.get("/notifications")
def notifications(
    auth: Auth = Depends(auth_required), session: Session = Depends(get_session)
) -> dict:
    items = _notification_list(session, auth.user)
    return {"items": items, "unread": sum(1 for item in items if not item["read"])}


@router.post("/notifications/seen")
def notifications_seen(
    auth: Auth = Depends(csrf_required), session: Session = Depends(get_session)
) -> dict:
    notifications_mod.mark_seen(session, auth.user.id)
    for row in session.execute(
        select(AppNotification).where(
            AppNotification.user_id == auth.user.id,
            AppNotification.read_at.is_(None),
        )
    ).scalars():
        row.read_at = _utcnow()
    session.commit()
    return {"ok": True}


class PushSubscriptionIn(BaseModel):
    endpoint: str = Field(..., min_length=1, max_length=500)
    p256dh: str = Field(..., min_length=1, max_length=200)
    auth: str = Field(..., min_length=1, max_length=100)


class PushUnsubscribeIn(BaseModel):
    endpoint: str = Field(..., min_length=1, max_length=500)


class PushDeviceIn(BaseModel):
    token: str = Field(..., min_length=10, max_length=512)
    platform: str = Field("android", max_length=16)
    app_version: str = Field("", max_length=32)


class PushDeviceRemoveIn(BaseModel):
    token: str = Field(..., min_length=10, max_length=512)


@router.get("/push/public-key")
def push_public_key(auth: Auth = Depends(auth_required)) -> dict:
    # `fcm_enabled` queda apagado para las APK 1.0.31 y anteriores: su JS
    # llamaba PushNotifications.register() sin google-services.json y el
    # plugin cerraba la app. Las APK nuevas leen `fcm_client_enabled`.
    return {
        "enabled": push_mod.enabled(),
        "public_key": push_mod.public_key() if push_mod.enabled() else "",
        "fcm_enabled": False,
        "fcm_client_enabled": push_mod.fcm.enabled(),
    }


@router.post("/push/subscribe")
def push_subscribe(
    payload: PushSubscriptionIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    endpoint = payload.endpoint.strip()
    parsed = urlparse(endpoint)
    if parsed.scheme != "https" or not parsed.netloc:
        raise _error("suscripcion_invalida", "El endpoint de push no es valido.", 422)
    row = session.execute(
        select(PushSubscription).where(PushSubscription.endpoint == endpoint)
    ).scalar_one_or_none()
    if row is None:
        row = PushSubscription(user_id=auth.user.id, endpoint=endpoint)
        session.add(row)
    else:
        row.user_id = auth.user.id
    row.p256dh = payload.p256dh.strip()[:200]
    row.auth = payload.auth.strip()[:100]
    row.user_agent = (request.headers.get("user-agent") or "")[:255]
    row.updated_at = _utcnow()
    session.commit()
    return {"ok": True}


@router.post("/push/unsubscribe")
def push_unsubscribe(
    payload: PushUnsubscribeIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    session.execute(
        delete(PushSubscription).where(
            PushSubscription.user_id == auth.user.id,
            PushSubscription.endpoint == payload.endpoint.strip(),
        )
    )
    session.commit()
    return {"ok": True}


@router.post("/push/device")
def push_device(
    payload: PushDeviceIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    token = payload.token.strip()
    row = session.execute(
        select(PushDevice).where(PushDevice.token == token)
    ).scalar_one_or_none()
    if row is None:
        row = PushDevice(user_id=auth.user.id, token=token)
        session.add(row)
    else:
        row.user_id = auth.user.id
    row.platform = (payload.platform.strip() or "android")[:16]
    row.app_version = payload.app_version.strip()[:32]
    row.updated_at = _utcnow()
    session.commit()
    return {"ok": True}


@router.post("/push/device/remove")
def push_device_remove(
    payload: PushDeviceRemoveIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    session.execute(
        delete(PushDevice).where(
            PushDevice.user_id == auth.user.id,
            PushDevice.token == payload.token.strip(),
        )
    )
    session.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Missions, wallet, plans and rewards
# --------------------------------------------------------------------------- #
@router.get("/missions")
def mission_state(
    auth: Auth = Depends(auth_required), session: Session = Depends(get_session)
) -> dict:
    return {
        "snapshot": missions.snapshot(session, auth.user.id),
        "balance": int(auth.user.credits_balance or 0),
    }


@router.post("/missions/{mission_key}/claim")
def claim_mission(
    mission_key: str,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    try:
        amount = missions.claim(session, auth.user.id, mission_key)
        _notify(
            session,
            user_id=auth.user.id,
            kind="mision",
            title="Mision cobrada",
            body=f"Ganaste {amount} creditos.",
            link="/v2/misiones",
            dedupe_key=f"mission:{mission_key}:{_utcnow().date()}",
        )
        _audit(session, actor_id=auth.user.id, action="mission.claim", target_type="mission", detail=mission_key)
        session.commit()
    except missions.MissionError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, exc.status_code) from exc
    session.refresh(auth.user)
    return {"ok": True, "credits": amount, "balance": int(auth.user.credits_balance or 0)}


@router.get("/wallet")
def wallet(
    auth: Auth = Depends(auth_required), session: Session = Depends(get_session)
) -> dict:
    ledger = session.execute(
        select(CreditLedger)
        .where(CreditLedger.user_id == auth.user.id)
        .order_by(CreditLedger.id.desc())
        .limit(40)
    ).scalars()
    earned_total = int(
        session.execute(
            select(func.coalesce(func.sum(CreditLedger.amount), 0)).where(
                CreditLedger.user_id == auth.user.id,
                CreditLedger.amount > 0,
            )
        ).scalar_one()
        or 0
    )
    spent_total = abs(
        int(
            session.execute(
                select(func.coalesce(func.sum(CreditLedger.amount), 0)).where(
                    CreditLedger.user_id == auth.user.id,
                    CreditLedger.amount < 0,
                )
            ).scalar_one()
            or 0
        )
    )
    ledger_count = int(
        session.execute(
            select(func.count()).select_from(CreditLedger).where(
                CreditLedger.user_id == auth.user.id
            )
        ).scalar_one()
    )
    claimed_today = int(credits.ads_claimed_today(auth.user.id))
    ad_cap = max(0, int(settings.ad_max_per_day))
    ad_provider = rewarded_ads.provider_status()
    return {
        "balance": int(auth.user.credits_balance or 0),
        "earned_total": earned_total,
        "spent_total": spent_total,
        "ledger_count": ledger_count,
        "policy": {
            "currency_name": "GRIID",
            "welcome_bonus_credits": int(settings.welcome_bonus_credits),
            "ad_reward_credits": int(settings.ad_reward_credits),
            "ad_max_per_day": ad_cap,
            "ad_min_watch_seconds": max(1, int(settings.ad_min_watch_seconds)),
            "send_cost_credits": int(settings.send_cost_credits),
            "send_likes": int(settings.send_likes),
            "send_cooldown_seconds": int(settings.send_cooldown_seconds),
            "max_sends_per_day": int(settings.max_sends_per_day),
        },
        "ads": {
            "claimed_today": claimed_today,
            "remaining_today": max(0, ad_cap - claimed_today),
            "reward_credits": int(settings.ad_reward_credits),
            "max_per_day": ad_cap,
            "min_watch_seconds": max(1, int(settings.ad_min_watch_seconds)),
            "mode": ad_provider["mode"] if ad_provider["configured"] else "simulated",
            "provider_configured": ad_provider["configured"],
            # El cliente Android ya reproduce el anuncio y devuelve el token
            # como custom_data; la UI web sigue exigiendo el plugin nativo.
            "provider_flow_ready": bool(ad_provider["configured"]),
            "provider": ad_provider["provider"],
            "provider_missing": ad_provider["missing"],
            "provider_note": (
                "Proveedor externo configurado. La recompensa solo se acredita "
                "tras verificar el callback firmado."
                if ad_provider["configured"]
                else (
                    "No hay proveedor externo de anuncios recompensados "
                    "configurado. No se acreditan monedas por anuncios."
                )
            ),
        },
        "ledger": [
            {
                "id": int(row.id),
                "reason": row.reason or "",
                "amount": int(row.amount or 0),
                "balance_after": int(row.balance_after or 0),
                "reference": _mask_uid(row.reference or ""),
                "created_at": _iso(row.created_at),
            }
            for row in ledger
        ],
    }


@router.get("/wallet/ledger/{entry_id}")
def wallet_ledger_entry(
    entry_id: int,
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    """Detalle de un movimiento propio; nunca expone el de otra cuenta."""
    row = session.get(CreditLedger, int(entry_id))
    if row is None or int(row.user_id) != int(auth.user.id):
        raise _error("no_encontrada", "Ese movimiento no existe.", 404)
    return {
        "id": int(row.id),
        "reason": row.reason or "",
        "amount": int(row.amount or 0),
        "balance_after": int(row.balance_after or 0),
        "reference": _mask_uid(row.reference or ""),
        "created_at": _iso(row.created_at),
    }


@router.get("/ads/rewarded/availability")
def rewarded_ads_availability(
    request: Request, auth: Auth = Depends(auth_required)
) -> dict:
    """Estado real del proveedor; nunca presenta un anuncio simulado como real."""
    _limit(request, "rewarded_ad_availability", 60)
    return rewarded_ads.provider_status()


@router.post("/ads/rewarded/session")
def rewarded_ads_session(
    request: Request,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    """Emite un token de sesión que el proveedor debe devolver en custom_data."""
    _limit(request, "rewarded_ad_session", 20)
    try:
        return rewarded_ads.issue_session(session, auth.user)
    except rewarded_ads.RewardedAdsError as exc:
        raise _error(exc.code, exc.message, exc.status_code) from exc


@router.get("/ads/rewarded/status")
def rewarded_ads_status(
    request: Request,
    transaction_id: str = Query(..., min_length=1, max_length=128),
    provider: str | None = Query(None),
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    """Estado de una transacción de la propia cuenta (pending/confirmed)."""
    _limit(request, "rewarded_ad_status", 120)
    try:
        return rewarded_ads.status_for(
            session, auth.user, transaction_id=transaction_id, provider=provider
        )
    except rewarded_ads.RewardedAdsError as exc:
        raise _error(exc.code, exc.message, exc.status_code) from exc


@router.get("/ads/rewarded/history")
def rewarded_ads_history(
    request: Request,
    limit: int = Query(50, ge=1, le=100),
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    """Historial de recompensas publicitarias confirmadas de la cuenta."""
    _limit(request, "rewarded_ad_history", 60)
    return {"items": rewarded_ads.history(session, auth.user, limit=limit)}


@router.get("/ads/rewarded/ssv")
def rewarded_ads_gam_ssv(
    request: Request, session: Session = Depends(get_session)
) -> dict:
    """Callback SSV de Google Ad Manager. La firma ECDSA es la autenticación."""
    _limit(request, "rewarded_ad_ssv", 120)
    raw_query = request.scope.get("query_string", b"").decode("latin-1")
    try:
        return rewarded_ads.claim_gam_callback(session, raw_query)
    except rewarded_ads.RewardedAdsError as exc:
        raise _error(exc.code, exc.message, exc.status_code) from exc


@router.post("/ads/rewarded/callback")
def rewarded_ads_callback(
    payload: RewardedAdCallbackIn,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    """Callback HMAC de un intermediario autorizado; no acepta al navegador."""
    _limit(request, "rewarded_ad_callback", 60)
    event = ad_rewards.AdCompletionEvent(
        provider=payload.provider,
        event_id=payload.event_id,
        user_id=payload.user_id,
        unit_id=payload.unit_id,
        completed_at=payload.completed_at,
        signature=payload.signature,
    )
    try:
        return rewarded_ads.claim_hmac_callback(session, event)
    except rewarded_ads.RewardedAdsError as exc:
        raise _error(exc.code, exc.message, exc.status_code) from exc


@router.get("/plans")
def plan_list() -> dict:
    return {
        "items": [plan.to_dict() for plan in plans.current_plans()],
        "checkout_enabled": plans.checkout_enabled(),
        "payment_mode": plans.payment_mode(),
        "provider_authorized": plans.provider_authorized(),
    }


@router.post("/plans/{code}/checkout")
def plan_checkout(code: str, auth: Auth = Depends(csrf_required)) -> dict:
    plan = plans.get_plan(code)
    if plan is None:
        raise _error("plan_desconocido", "Ese plan no existe.", 404)
    if not plans.checkout_enabled():
        raise _error(
            "pagos_desactivados",
            "Los pagos no estan activos: falta configurar una pasarela y un proveedor de entrega autorizado.",
            409,
        )
    url = plans.checkout_url(code)
    if not url:
        raise _error("pasarela_sin_url", "La pasarela no devolvio una URL de cobro.", 503)
    return {"ok": True, "url": url}


# --------------------------------------------------------------------------- #
# API Reventa (M115): licencia, claves, pedidos y consumo reales
# --------------------------------------------------------------------------- #
def _reseller_clients(session: Session, user_id: int) -> list[ApiClient]:
    return list(
        session.execute(
            select(ApiClient)
            .where(ApiClient.owner_user_id == int(user_id))
            .order_by(ApiClient.id.asc())
        ).scalars()
    )


def _reseller_primary(clients: list[ApiClient]) -> ApiClient | None:
    for client in clients:
        if client.active and client.revoked_at is None and client.license_status == "active":
            return client
    return clients[-1] if clients else None


def _reseller_actor_condition(clients: list[ApiClient]):
    """Pedidos del titular aunque haya rotado el nombre de la clave.

    ``LikeRequest.actor`` guarda el nombre del cliente en el momento del
    pedido, y ese nombre cambia al emitir una nueva clave. El prefijo estable
    por ``owner_user_id`` conserva el historial anterior.
    """
    names = {client.name for client in clients if client.name}
    patterns: list[str] = []
    for client in clients:
        if client.owner_user_id:
            names.add(f"reseller-user-{client.owner_user_id}")
            patterns.append(f"reseller-{client.owner_user_id}-%")
    clauses = []
    if names:
        clauses.append(LikeRequest.actor.in_(names))
    clauses.extend(LikeRequest.actor.like(pattern) for pattern in patterns)
    return or_(*clauses) if clauses else None


def _mask_uid(uid: str) -> str:
    value = str(uid or "")
    return f"UID ••••{value[-4:]}" if value else "UID no declarado"


def _reseller_order_rows(
    session: Session,
    clients: list[ApiClient],
    *,
    q: str = "",
    status: str = "",
    limit: int = 100,
) -> list[dict]:
    from .domain import public_status_for

    actor_condition = _reseller_actor_condition(clients)
    if actor_condition is None:
        return []
    rows = list(
        session.execute(
            select(LikeRequest)
            .where(actor_condition)
            .order_by(LikeRequest.created_at.desc(), LikeRequest.id.desc())
            .limit(max(1, min(int(limit), 200)))
        ).scalars()
    )
    query = str(q or "").strip().lower()
    wanted = str(status or "").strip().lower()
    out: list[dict] = []
    for row in rows:
        public = public_status_for(row.status).value
        if query and query not in str(row.id).lower() and query not in str(row.uid).lower():
            continue
        if wanted and public != wanted:
            continue
        out.append(
            {
                "id": int(row.id),
                "reference": f"#ORD-{int(row.id):06d}",
                "service": "Likes Free Fire",
                "uid": _mask_uid(row.uid),
                "region": row.region or "",
                "created_at": _iso(row.created_at),
                "amount": int(row.requested_amount or 0),
                "status": public,
                "status_text": history_mod.status_label(public),
                "tone": history_mod.status_tone(public),
                "confirmed": bool(row.is_confirmed),
                "simulated": str(row.provenance or "").lower() in {"sample", "sandbox"},
                "error_code": row.error_code or "",
                "response": row.error_message or "",
            }
        )
    return out


def _reseller_stats(
    session: Session, clients: list[ApiClient], *, days: int = 7
) -> dict:
    from .licenses import license_view

    actor_condition = _reseller_actor_condition(clients)
    now = _utcnow()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    rows = []
    if actor_condition is not None:
        earliest = start - dt.timedelta(days=max(0, min(int(days), 30)) - 1)
        rows = list(
            session.execute(
                select(LikeRequest)
                .where(
                    actor_condition,
                    LikeRequest.created_at >= earliest,
                )
                .order_by(LikeRequest.created_at.asc())
            ).scalars()
        )
    hours = [
        {"hour": hour, "label": f"{hour:02d}:00", "orders": 0, "amount": 0}
        for hour in range(24)
    ]
    daily: dict[str, dict] = {}
    for row in rows:
        moment = _aware(row.created_at)
        if moment is None:
            continue
        key = moment.date().isoformat()
        bucket = daily.setdefault(key, {"date": key, "orders": 0, "amount": 0})
        bucket["orders"] += 1
        bucket["amount"] += int(row.requested_amount or 0)
        if moment.date() == now.date():
            hours[moment.hour]["orders"] += 1
            hours[moment.hour]["amount"] += int(row.requested_amount or 0)

    primary = _reseller_primary(clients)
    view = license_view(primary).to_dict() if primary else None
    return {
        "generated_at": now.isoformat(),
        "hours": hours,
        "daily": [daily[key] for key in sorted(daily)],
        "orders_total": len(rows),
        "orders_today": sum(1 for row in rows if _aware(row.created_at) and _aware(row.created_at).date() == now.date()),
        "quota_reserved_today": int((view or {}).get("reserved_today", 0)),
        "remaining_today": int((view or {}).get("remaining_today", 0)),
        "daily_limit": int((view or {}).get("daily_limit", 0)),
        "empty": not rows,
    }


def _reseller_payload(session: Session, auth: Auth) -> dict:
    clients = _reseller_clients(session, auth.user.id)
    primary = _reseller_primary(clients)
    license_data = reseller.license_payload(primary) if primary else None
    plans_data = [
        {
            **plan.to_dict(),
            "current": bool(primary and primary.plan_tier == plan.code),
            "checkout_enabled": False,
            "checkout_note": "La contratacion mayorista aun no tiene pasarela habilitada.",
        }
        for plan in reseller.RESELLER_PLANS
    ]
    return {
        "license": license_data,
        "keys": [reseller.license_payload(client) for client in clients],
        "plans": plans_data,
        "orders": _reseller_order_rows(session, clients, limit=50),
        "stats": _reseller_stats(session, clients),
        "payment_enabled": False,
        "contract_note": "Solicita la activacion a soporte. No se simula ningun cobro ni activacion.",
    }


@router.get("/reseller")
def reseller_portal(
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    return _reseller_payload(session, auth)


@router.get("/reseller/orders")
def reseller_orders(
    q: str = Query(""),
    status: str = Query(""),
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    clients = _reseller_clients(session, auth.user.id)
    return {"items": _reseller_order_rows(session, clients, q=q, status=status)}


@router.get("/reseller/stats")
def reseller_stats(
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    return _reseller_stats(session, _reseller_clients(session, auth.user.id))


@router.post("/reseller/keys")
def reseller_key_create(
    payload: ResellerKeyIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    clients = _reseller_clients(session, auth.user.id)
    primary = _reseller_primary(clients)
    if primary is None:
        raise _error(
            "sin_licencia",
            "No tienes una licencia mayorista. Solicita la activacion a soporte.",
            409,
        )
    rotated = primary.key_issued_at is not None
    try:
        full_key, license_data = reseller.issue_key_for_license(
            session, primary, name=payload.name
        )
    except reseller.ResellerError as exc:
        raise _error(exc.code, exc.message, exc.status_code) from exc
    return {
        "ok": True,
        "api_key": full_key,
        "rotated": rotated,
        "license": license_data,
    }


@router.post("/reseller/keys/{license_id}/revoke")
def reseller_key_revoke(
    license_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    client = session.get(ApiClient, int(license_id))
    if client is None or client.owner_user_id != auth.user.id:
        raise _error("no_existe", "Esa clave no pertenece a tu cuenta.", 404)
    return {"ok": True, "license": reseller.revoke_key_for_license(session, client)}


@router.post("/admin/reseller/license")
def admin_reseller_license(
    payload: ResellerLicenseIn,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    try:
        license_data = reseller.assign_license_to_user(
            session,
            user_id=payload.user_id,
            plan_code=payload.plan_code,
            days=payload.days,
        )
    except reseller.ResellerError as exc:
        raise _error(exc.code, exc.message, exc.status_code) from exc
    return {"ok": True, "license": license_data}


@router.get("/history")
def account_history(
    auth: Auth = Depends(auth_required),
    limit: int = Query(50, ge=1, le=history_mod.MAX_HISTORY),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
) -> dict:
    requests = history_mod.for_user(
        session, auth.user, limit=limit, offset=offset
    )
    for row in requests:
        row["uid"] = _mask_uid(row.get("uid", ""))
    ledger_rows = list(
        session.execute(
            select(CreditLedger)
            .where(CreditLedger.user_id == auth.user.id)
            .order_by(CreditLedger.id.desc())
            .offset(offset)
            .limit(limit)
        ).scalars()
    )
    counts = social_feed.counts_for_user(session, int(auth.user.id))
    return {
        "balance": int(auth.user.credits_balance or 0),
        "requests": requests,
        "ledger": [
            {
                "id": int(row.id),
                "reason": row.reason or "",
                "amount": int(row.amount or 0),
                "balance_after": int(row.balance_after or 0),
                "reference": _mask_uid(row.reference or ""),
                "created_at": _iso(row.created_at),
            }
            for row in ledger_rows
        ],
        "stats": {
            **counts,
            "credits": int(auth.user.credits_balance or 0),
            "movements": len(ledger_rows),
            "requests": len(requests),
        },
        "page": {"limit": limit, "offset": offset, "has_more": len(ledger_rows) == limit},
    }


class BoostIn(BaseModel):
    """Solicitud de «Potenciar cuenta». El servidor decide coste y limites."""

    uid: str = Field("", max_length=32)
    idempotency_key: str = Field("", max_length=40)


@router.get("/likes/boost")
def likes_boost_state(
    request: Request,
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    """Estado real de «Potenciar cuenta» para la cuenta autenticada.

    Saldo, UID guardada, region detectada, coste, limites, cooldown e historial
    salen de las fuentes canonicas. Nada se calcula en el cliente.
    """
    _limit(request, "likes_boost_state", 60)
    payload = boost.state(session, auth.user)
    for row in payload["history"]:
        row["uid"] = _mask_uid(row.get("uid", ""))
    return payload


@router.post("/likes/boost")
def likes_boost_send(
    payload: BoostIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    """Cobra creditos y registra la solicitud con la maquinaria existente.

    Un fallo definitivo del proveedor reembolsa (lo hace ``credits``); un
    resultado incierto no se reembolsa ni se presenta como entregado. La
    respuesta nunca afirma una entrega: ``confirmed`` solo lo pone el motor
    cuando hay evidencia medida.
    """
    _limit(request, "likes_boost_send", 10)
    try:
        result = boost.send(
            session,
            auth.user,
            uid=payload.uid,
            idempotency_key=payload.idempotency_key,
        )
    except credits.CreditError as exc:
        session.rollback()
        if exc.code in {"envio_fallido", "entrega_no_disponible", "envio_rechazado"}:
            _notify(
                session,
                user_id=auth.user.id,
                kind="likes",
                title="Envío de likes no completado",
                body=exc.message,
                link="/v2/perfil/potenciador",
                dedupe_key=f"boost-fail:{auth.user.id}:{int(_utcnow().timestamp())}",
            )
            session.commit()
        raise _error(exc.code, exc.message, exc.status_code) from exc
    state = boost.state(session, auth.user)
    for row in state["history"]:
        row["uid"] = _mask_uid(row.get("uid", ""))
    status = str(result.get("status") or "")
    if result.get("confirmed"):
        title = "Likes enviados y confirmados"
        body = f"{int(result.get('delivered_likes') or 0)} likes medidos en el perfil."
    elif status == "simulado":
        title = "Envío de likes simulado"
        body = "El servidor está en modo simulado: no se envió nada a Free Fire."
    elif result.get("uncertain"):
        title = "Envío de likes en revisión"
        body = "El proveedor no confirmó el resultado. No se marca como entregado."
    elif result.get("refunded"):
        title = "Envío de likes no confirmado"
        body = "No se midió la entrega y los créditos fueron reembolsados."
    else:
        title = "Solicitud de likes registrada"
        body = f"Estado: {status or 'pendiente'}."
    _notify(
        session,
        user_id=auth.user.id,
        kind="likes",
        title=title,
        body=body,
        link="/v2/perfil/potenciador",
        dedupe_key=f"boost:{result.get('operation_id') or auth.user.id}",
    )
    session.commit()
    return {"result": result, "state": state}


@router.get("/rewards")
def reward_list(
    request: Request, session: Session = Depends(get_session)
) -> dict:
    _ensure_reward_catalog(session)
    auth = optional_user(request, session)
    items = session.execute(
        select(RewardItem).where(RewardItem.active.is_(True)).order_by(RewardItem.cost_credits.asc())
    ).scalars().all()
    redemptions = []
    if auth:
        redemptions = [
            {
                "id": int(row.id),
                "item_id": int(row.item_id),
                "cost_credits": int(row.cost_credits or 0),
                "status": row.status or "",
                "created_at": _iso(row.created_at),
            }
            for row in session.execute(
                select(RewardRedemption)
                .where(RewardRedemption.user_id == auth.user.id)
                .order_by(RewardRedemption.id.desc())
                .limit(30)
            ).scalars()
        ]
    return {
        "items": [_reward_card(item) for item in items],
        "redemptions": redemptions,
        "balance": int(auth.user.credits_balance or 0) if auth else None,
    }


@router.post("/rewards/{item_id}/redeem")
def redeem(
    item_id: int,
    payload: RedeemIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "redeem", 10)
    begin_immediate(session)
    try:
        user = session.get(User, auth.user.id)
        item = session.get(RewardItem, int(item_id))
        if user is None or item is None or not item.active:
            session.rollback()
            raise _error("no_disponible", "Esa recompensa no esta disponible.", 404)
        existing = session.execute(
            select(RewardRedemption).where(
                RewardRedemption.user_id == user.id,
                RewardRedemption.idempotency_key == payload.idempotency_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            session.rollback()
            return {
                "ok": True,
                "already_processed": True,
                "redemption_id": existing.id,
                "balance": int(user.credits_balance or 0),
            }
        cost = int(item.cost_credits or 0)
        if int(user.credits_balance or 0) < cost:
            session.rollback()
            raise _error("saldo_insuficiente", "No tienes creditos suficientes.", 409)
        if int(item.stock) == 0:
            session.rollback()
            raise _error("agotado", "Esa recompensa esta agotada.", 409)
        user.credits_balance = int(user.credits_balance or 0) - cost
        if int(item.stock) > 0:
            item.stock = int(item.stock) - 1
        redemption = RewardRedemption(
            user_id=user.id,
            item_id=item.id,
            cost_credits=cost,
            status="completed",
            idempotency_key=payload.idempotency_key,
            created_at=_utcnow(),
            fulfilled_at=_utcnow(),
        )
        session.add(redemption)
        session.add(
            CreditLedger(
                user_id=user.id,
                reason="reward_redemption",
                amount=-cost,
                balance_after=int(user.credits_balance or 0),
                reference=item.key[:64],
            )
        )
        if item.kind == "frame" and item.payload:
            from .profile_page import is_selectable_frame

            if is_selectable_frame(item.payload):
                user.frame = item.payload
        _notify(
            session,
            user_id=user.id,
            kind="recompensa",
            title="Recompensa canjeada",
            body=f"Canjeaste {item.name}.",
            link="/v2/recompensas",
            dedupe_key=f"redeem:{redemption.idempotency_key}",
        )
        _audit(session, actor_id=user.id, action="reward.redeem", target_type="reward", target_id=item.id, detail=item.key)
        session.flush()
        session.commit()
    except HTTPException:
        raise
    except IntegrityError:
        session.rollback()
        raise _error("duplicado", "Ese canje ya fue procesado.", 409)
    except Exception:
        session.rollback()
        raise
    return {
        "ok": True,
        "redemption_id": redemption.id,
        "balance": int(user.credits_balance or 0),
        "item": _reward_card(item),
    }


class TournamentRegisterIn(BaseModel):
    team_name: str = ""


# --------------------------------------------------------------------------- #
# Direct messages
# --------------------------------------------------------------------------- #
def _conversation_for_user(
    session: Session, conversation_id: int, user_id: int
) -> Conversation:
    participant = session.get(ConversationParticipant, (int(conversation_id), int(user_id)))
    conversation = session.get(Conversation, int(conversation_id))
    if participant is None or conversation is None:
        raise _error("no_encontrada", "Esa conversacion no existe.", 404)
    return conversation


@router.get("/conversations")
def conversations(
    q: str = Query("", max_length=60),
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.execute(
        select(Conversation)
        .join(
            ConversationParticipant,
            ConversationParticipant.conversation_id == Conversation.id,
        )
        .where(ConversationParticipant.user_id == auth.user.id)
        .order_by(
            ConversationParticipant.pinned_at.is_(None),
            ConversationParticipant.pinned_at.desc(),
            Conversation.updated_at.desc(),
        )
        .limit(60)
    ).scalars().all()
    items = [_conversation_card(session, row, auth.user.id) for row in rows]
    items = [item for item in items if not item["hidden"]]
    term = q.strip().lower()
    if term:
        items = [
            item
            for item in items
            if term in str(item["other"].get("display_name", "")).lower()
            or term in str(item["other"].get("handle", "")).lower()
            or term in str(item["last_message"]["body"] if item["last_message"] else "").lower()
        ]
    return {"items": items}


@router.post("/conversations", status_code=201)
def start_conversation(
    payload: ConversationIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    if int(payload.user_id) == int(auth.user.id):
        raise _error("a_ti_mismo", "No puedes abrir un chat contigo mismo.", 422)
    other = session.get(User, int(payload.user_id))
    if other is None:
        raise _error("no_existe", "Esa cuenta no existe.", 404)
    key = ":".join(str(x) for x in sorted((int(auth.user.id), int(other.id))))
    conv = session.execute(
        select(Conversation).where(Conversation.direct_key == key)
    ).scalar_one_or_none()
    if conv is None:
        conv = Conversation(direct_key=key, created_at=_utcnow(), updated_at=_utcnow())
        session.add(conv)
        session.flush()
        session.add_all(
            [
                ConversationParticipant(conversation_id=conv.id, user_id=auth.user.id),
                ConversationParticipant(conversation_id=conv.id, user_id=other.id),
            ]
        )
        _audit(session, actor_id=auth.user.id, action="chat.create", target_type="conversation", target_id=conv.id)
        session.commit()
    return {"ok": True, "conversation": _conversation_card(session, conv, auth.user.id)}


@router.patch("/conversations/{conversation_id}/preferences")
def update_conversation_preferences(
    conversation_id: int,
    payload: ConversationPreferencesIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    conv = _conversation_for_user(session, conversation_id, auth.user.id)
    participant = session.get(ConversationParticipant, (conv.id, auth.user.id))
    if participant is None:
        raise _error("sin_acceso", "No participas en esta conversación.", 403)
    now = _utcnow()
    if payload.pinned is not None:
        participant.pinned_at = now if payload.pinned else None
    if payload.archived is not None:
        participant.archived_at = now if payload.archived else None
    if payload.muted is not None:
        participant.muted_until = now + dt.timedelta(days=365) if payload.muted else None
    if payload.deleted:
        participant.hidden_at = now
        participant.archived_at = None
        participant.pinned_at = None
    _audit(
        session,
        actor_id=auth.user.id,
        action="chat.preferences",
        target_type="conversation",
        target_id=conv.id,
    )
    session.commit()
    return {"ok": True, "conversation": _conversation_card(session, conv, auth.user.id)}


@router.get("/conversations/{conversation_id}/messages")
def conversation_messages(
    conversation_id: int,
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    conv = _conversation_for_user(session, conversation_id, auth.user.id)
    other_participant = session.execute(
        select(ConversationParticipant).where(
            ConversationParticipant.conversation_id == conv.id,
            ConversationParticipant.user_id != auth.user.id,
        )
    ).scalar_one_or_none()
    other_read_at = _aware(other_participant.last_read_at) if other_participant else None
    other_delivered_at = (
        _aware(other_participant.last_delivered_at) if other_participant else None
    )
    other_user = (
        session.get(User, other_participant.user_id) if other_participant else None
    )
    other_online = presence.is_online(other_user)
    rows = session.execute(
        select(ChatMessage)
        .where(
            ChatMessage.conversation_id == conv.id,
            ChatMessage.deleted_at.is_(None),
        )
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        .limit(200)
    ).scalars().all()

    # El GET del hilo es la prueba de que el visor recibio los mensajes del otro.
    # Se guarda el instante para que el emisor siga viendo "entregado" aunque el
    # receptor cierre la sesion antes del siguiente sondeo.
    me = session.get(ConversationParticipant, (conv.id, auth.user.id))
    incoming = [row for row in rows if int(row.sender_id) != int(auth.user.id)]
    if me is not None and incoming:
        latest_incoming = max(_aware(row.created_at) for row in incoming)
        delivered_at = _aware(me.last_delivered_at)
        if delivered_at is None or delivered_at < latest_incoming:
            me.last_delivered_at = _utcnow()
            session.commit()

    def delivered(row: ChatMessage) -> bool:
        created = _aware(row.created_at)
        if other_read_at and created <= other_read_at:
            return True
        if other_online:
            return True
        return bool(other_delivered_at and created <= other_delivered_at)

    reply_ids = {int(row.reply_to_id) for row in rows if row.reply_to_id}
    quoted = {}
    if reply_ids:
        quoted = {
            int(item.id): item
            for item in session.execute(
                select(ChatMessage).where(
                    ChatMessage.id.in_(reply_ids),
                    ChatMessage.conversation_id == conv.id,
                )
            ).scalars().all()
        }

    return {
        "conversation": _conversation_card(session, conv, auth.user.id),
        "items": [
            {
                "id": int(row.id),
                "body": row.body or "",
                "body_cipher": row.body_cipher or "",
                "audio_url": row.audio_url or "",
                "audio_duration_ms": int(row.audio_duration_ms or 0),
                "image_url": row.image_url or "",
                "image_width": int(row.image_width or 0),
                "image_height": int(row.image_height or 0),
                "sender_id": int(row.sender_id),
                "mine": int(row.sender_id) == int(auth.user.id),
                "delivered": delivered(row),
                "read": bool(other_read_at and _aware(row.created_at) <= other_read_at),
                "created_at": _iso(row.created_at),
                "reply_to": _chat_reply_payload(
                    session, row, quoted.get(int(row.reply_to_id or 0))
                ),
            }
            for row in rows
        ],
    }


class CryptoDeviceIn(BaseModel):
    device_id: str = Field(..., min_length=8, max_length=80)
    public_key: str = Field(..., min_length=20, max_length=4000)


@router.post("/crypto/devices")
def crypto_device_register(
    payload: CryptoDeviceIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    device_id = payload.device_id.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,80}", device_id):
        raise _error("dispositivo_invalido", "El identificador del dispositivo no es valido.", 422)
    try:
        public_key = json.loads(payload.public_key)
    except ValueError:
        raise _error("clave_invalida", "La clave publica no es JSON valido.", 422)
    if not isinstance(public_key, dict) or public_key.get("kty") != "EC" or public_key.get("crv") != "P-256":
        raise _error("clave_invalida", "La clave publica debe ser ECDH P-256.", 422)
    if "d" in public_key:
        raise _error(
            "clave_privada",
            "El dispositivo no debe enviar la clave privada.",
            422,
        )
    x = public_key.get("x")
    y = public_key.get("y")
    if not isinstance(x, str) or not isinstance(y, str) or len(x) != 43 or len(y) != 43:
        raise _error("clave_invalida", "La clave publica esta incompleta.", 422)
    public_key = {"kty": "EC", "crv": "P-256", "x": x, "y": y, "ext": True, "key_ops": []}
    row = session.execute(
        select(CryptoDevice).where(
            CryptoDevice.user_id == auth.user.id,
            CryptoDevice.device_id == device_id,
        )
    ).scalar_one_or_none()
    if row is None:
        row = CryptoDevice(user_id=auth.user.id, device_id=device_id)
        session.add(row)
    row.public_key = json.dumps(public_key, separators=(",", ":"))
    row.updated_at = _utcnow()
    session.commit()
    return {"ok": True}


@router.get("/crypto/devices/{user_id}")
def crypto_devices(
    user_id: int,
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.execute(
        select(CryptoDevice).where(CryptoDevice.user_id == int(user_id))
    ).scalars().all()
    return {
        "items": [
            {"device_id": row.device_id, "public_key": row.public_key}
            for row in rows
        ]
    }


@router.delete("/crypto/devices/{device_id}")
def crypto_device_remove(
    device_id: str,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    session.execute(
        delete(CryptoDevice).where(
            CryptoDevice.user_id == auth.user.id,
            CryptoDevice.device_id == device_id,
        )
    )
    session.commit()
    return {"ok": True}


@router.post("/conversations/{conversation_id}/messages", status_code=201)
def send_message(
    conversation_id: int,
    payload: MessageIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "message", 40)
    conv = _conversation_for_user(session, conversation_id, auth.user.id)
    body = _clean_text(payload.body, limit=2000, label="El mensaje", allow_empty=True)
    body_cipher = payload.body_cipher.strip()
    if body_cipher:
        if body:
            raise _error("cifrado_invalido", "Un mensaje no puede llevar texto y sobre a la vez.", 422)
        if not body_cipher.startswith("griid:e2e:v1:") or len(body_cipher) > 20000:
            raise _error("cifrado_invalido", "El sobre cifrado no es valido.", 422)
    audio_url, audio_duration_ms = _message_audio(
        payload.audio_url, payload.audio_duration_ms
    )
    image_url, image_width, image_height = _message_image(
        payload.image_url, payload.image_width, payload.image_height
    )
    if not body and not body_cipher and not audio_url and not image_url:
        raise _error("vacio", "El mensaje no puede estar vacio.", 422)
    reply_target = _chat_reply_target(session, conv.id, payload.reply_to_id)
    message = ChatMessage(
        conversation_id=conv.id,
        sender_id=auth.user.id,
        body=body,
        body_cipher=body_cipher,
        audio_url=audio_url,
        audio_duration_ms=audio_duration_ms,
        image_url=image_url,
        image_width=image_width,
        image_height=image_height,
        reply_to_id=reply_target.id if reply_target else None,
        created_at=_utcnow(),
    )
    session.add(message)
    session.flush()
    conv.updated_at = _utcnow()
    referrals.activate(session, user=auth.user)
    other_participant = session.execute(
        select(ConversationParticipant).where(
            ConversationParticipant.conversation_id == conv.id,
            ConversationParticipant.user_id != auth.user.id,
        )
    ).scalar_one_or_none()
    delivered = False
    if other_participant:
        other_user = session.get(User, other_participant.user_id)
        if presence.is_online(other_user):
            other_participant.last_delivered_at = _utcnow()
            delivered = True
        muted = bool(
            other_participant.muted_until
            and _aware(other_participant.muted_until) > _utcnow()
        )
        if not muted:
            _notify(
                session,
                user_id=int(other_participant.user_id),
                kind="mensaje",
                title=accounts.display_name_for(auth.user),
                body=(
                    "Mensaje cifrado"
                    if body_cipher
                    else (body or ("Foto" if image_url else "Nota de voz"))[:140]
                ),
                link=f"/v2/chat/{conv.id}",
                actor_id=auth.user.id,
                dedupe_key=f"message:{message.id}",
            )
    _audit(session, actor_id=auth.user.id, action="chat.message", target_type="conversation", target_id=conv.id)
    session.commit()
    return {
        "ok": True,
        "message": {
            "id": message.id,
            "body": message.body,
            "body_cipher": message.body_cipher or "",
            "audio_url": message.audio_url or "",
            "audio_duration_ms": int(message.audio_duration_ms or 0),
            "image_url": message.image_url or "",
            "image_width": int(message.image_width or 0),
            "image_height": int(message.image_height or 0),
            "sender_id": auth.user.id,
            "mine": True,
            "delivered": delivered,
            "read": False,
            "created_at": _iso(message.created_at),
            "reply_to": _chat_reply_payload(session, message, reply_target),
        },
    }


@router.post("/conversations/{conversation_id}/read")
def read_conversation(
    conversation_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    conv = _conversation_for_user(session, conversation_id, auth.user.id)
    participant = session.get(ConversationParticipant, (conv.id, auth.user.id))
    if participant is not None:
        now = _utcnow()
        participant.last_read_at = now
        participant.last_delivered_at = now
        session.commit()
    return {"ok": True}


@router.get("/users/search")
def user_search(
    q: str = Query("", max_length=60),
    session: Session = Depends(get_session),
) -> dict:
    term = q.strip()
    if len(term) < 2:
        return {"items": []}
    like = f"%{term}%"
    users = session.execute(
        select(User)
        .where(
            User.is_private.is_(False),
            or_(
                User.display_name.ilike(like),
                User.first_name.ilike(like),
                User.handle.ilike(like),
                User.email.ilike(like),
            ),
        )
        .order_by(User.followers_count.desc())
        .limit(20)
    ).scalars().all()
    return {"items": [_public_user(user) for user in users]}


# --------------------------------------------------------------------------- #
# Grupos sociales y clanes competitivos
# --------------------------------------------------------------------------- #
SPACE_KINDS = {"group", "clan"}
SPACE_VISIBILITY = {"public", "private"}
SPACE_JOIN_MODES = {"open", "request", "invite"}
GROUP_ROLES = {"owner", "moderator", "member"}
CLAN_ROLES = {"leader", "officer", "member", "recruit"}
SPACE_ROLE_LABELS = {
    "owner": "Propietario",
    "leader": "Líder",
    "moderator": "Moderador",
    "officer": "Oficial",
    "member": "Miembro",
    "recruit": "Recluta",
}
SPACE_DEFAULT_ASSETS = {
    "group": (
        "/v2/assets/stitch/spaces/group-banner.jpg",
        "/v2/assets/stitch/spaces/group-emblem.jpg",
    ),
    "clan": (
        "/v2/assets/stitch/spaces/clan-banner.jpg",
        "/v2/assets/stitch/spaces/clan-emblem.jpg",
    ),
}


class SpaceCreateIn(BaseModel):
    kind: str = "group"
    name: str
    description: str = ""
    tag: str = ""
    category: str = "comunidad"
    visibility: str = "public"
    join_mode: str = ""
    region: str = ""
    min_kd: float = 0
    schedule: str = ""
    rules: str = ""
    member_limit: int = 150
    emblem: str = ""
    banner: str = ""


class SpaceUpdateIn(BaseModel):
    name: str | None = None
    description: str | None = None
    tag: str | None = None
    category: str | None = None
    visibility: str | None = None
    join_mode: str | None = None
    region: str | None = None
    min_kd: float | None = None
    schedule: str | None = None
    rules: str | None = None
    member_limit: int | None = None


class SpacePostIn(BaseModel):
    body: str
    media_url: str = ""


class SpaceMessageIn(BaseModel):
    body: str = ""
    audio_url: str = ""
    audio_duration_ms: int = 0
    image_url: str = ""
    image_width: int = 0
    image_height: int = 0
    reply_to_id: int | None = None


class SpaceJoinIn(BaseModel):
    invite_code: str = ""


class SpaceApplicationIn(BaseModel):
    user_id: int | None = None
    direction: str = "request"
    message: str = ""


class SpaceResolveIn(BaseModel):
    status: str
    role: str = ""


class SpaceRoleIn(BaseModel):
    role: str


class CommunityToolUpdateIn(BaseModel):
    name: str | None = None
    description: str | None = None
    category: str | None = None
    version: str | None = None
    tags: str | None = None


class CommunityToolRatingIn(BaseModel):
    score: int


class CommunityToolReportIn(BaseModel):
    reason: str = "otro"
    details: str = ""


def _space_owner_role(kind: str) -> str:
    return "leader" if kind == "clan" else "owner"


def _space_default_join_mode(kind: str) -> str:
    return "request" if kind == "clan" else "open"


def _space_path(space: CommunitySpace) -> str:
    prefix = "clanes" if space.kind == "clan" else "grupos"
    return f"/v2/{prefix}/{int(space.id)}"


def _slugify_space(name: str, kind: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or kind
    return f"{base}-{secrets.token_hex(3)}"


def _new_space_invite_code(session: Session) -> str:
    for _ in range(8):
        code = secrets.token_hex(12)
        taken = session.execute(
            select(CommunitySpace.id).where(CommunitySpace.invite_code == code)
        ).scalar_one_or_none()
        if taken is None:
            return code
    raise _error(
        "invitacion_no_disponible",
        "No se pudo generar el enlace de invitación. Inténtalo de nuevo.",
        503,
    )


def _space_invite_matches(space: CommunitySpace, code: str | None) -> bool:
    candidate = (code or "").strip()
    expected = space.invite_code or ""
    return bool(candidate and expected and secrets.compare_digest(candidate, expected))


def _space_member(session: Session, space_id: int, user_id: int | None) -> SpaceMember | None:
    if not user_id:
        return None
    return session.execute(
        select(SpaceMember).where(
            SpaceMember.space_id == int(space_id),
            SpaceMember.user_id == int(user_id),
        )
    ).scalar_one_or_none()


def _space_pending_application(
    session: Session, space_id: int, user_id: int | None
) -> SpaceApplication | None:
    if not user_id:
        return None
    return session.execute(
        select(SpaceApplication)
        .where(
            SpaceApplication.space_id == int(space_id),
            SpaceApplication.user_id == int(user_id),
            SpaceApplication.status == "pending",
        )
        .order_by(SpaceApplication.created_at.desc())
    ).scalars().first()


def _space_role(space: CommunitySpace, member: SpaceMember | None) -> str:
    if member is not None:
        return member.role or ""
    return ""


def _space_can_manage(space: CommunitySpace, role: str) -> bool:
    if space.kind == "clan":
        return role in {"leader", "officer"}
    return role in {"owner", "moderator"}


def _space_can_admin(space: CommunitySpace, role: str) -> bool:
    return role == _space_owner_role(space.kind)


def _space_member_count(session: Session, space_id: int) -> int:
    return int(
        session.execute(
            select(func.count())
            .select_from(SpaceMember)
            .where(SpaceMember.space_id == int(space_id))
        ).scalar_one()
    )


def _space_post_payload(session: Session, row: SpacePost) -> dict:
    return {
        "id": int(row.id),
        "body": row.body or "",
        "media_url": row.media_url or "",
        "created_at": _iso(row.created_at),
        "author": _actor_card(session, row.user_id),
    }


def _space_message_payload(
    session: Session,
    row: SpaceMessage,
    viewer_id: int | None,
    quoted: SpaceMessage | None = None,
) -> dict:
    return {
        "id": int(row.id),
        "body": row.body or "",
        "audio_url": row.audio_url or "",
        "audio_duration_ms": int(row.audio_duration_ms or 0),
        "image_url": row.image_url or "",
        "image_width": int(row.image_width or 0),
        "image_height": int(row.image_height or 0),
        "sender_id": int(row.user_id),
        "mine": bool(viewer_id and int(row.user_id) == int(viewer_id)),
        "created_at": _iso(row.created_at),
        "sender": _actor_card(session, row.user_id),
        "reply_to": _space_reply_payload(session, row, quoted),
    }


def _space_member_payload(session: Session, row: SpaceMember) -> dict:
    user = session.get(User, int(row.user_id))
    return {
        "user": _public_user(user) if user is not None else _actor_card(session, row.user_id),
        "role": row.role or "member",
        "role_label": SPACE_ROLE_LABELS.get(row.role or "member", row.role or "Miembro"),
        "joined_at": _iso(row.joined_at),
    }


def _space_application_payload(session: Session, row: SpaceApplication) -> dict:
    user = session.get(User, int(row.user_id))
    return {
        "id": int(row.id),
        "direction": row.direction,
        "status": row.status,
        "message": row.message or "",
        "created_at": _iso(row.created_at),
        "user": _public_user(user) if user is not None else _actor_card(session, row.user_id),
    }


def _space_payload(
    session: Session,
    space: CommunitySpace,
    viewer_id: int | None = None,
    *,
    detail: bool = False,
    invite_code: str = "",
) -> dict:
    member = _space_member(session, int(space.id), viewer_id)
    application = _space_pending_application(session, int(space.id), viewer_id)
    role = _space_role(space, member)
    if member is not None:
        membership_status = "active"
    elif application is not None:
        membership_status = "pending" if application.direction == "request" else "invited"
    else:
        membership_status = "none"
    owner = session.get(User, int(space.owner_id))
    data = {
        "id": int(space.id),
        "kind": space.kind,
        "kind_label": "Clan" if space.kind == "clan" else "Grupo",
        "slug": space.slug,
        "name": space.name,
        "tag": space.tag or "",
        "description": space.description or "",
        "category": space.category or "",
        "visibility": space.visibility,
        "join_mode": space.join_mode,
        "invite_valid": _space_invite_matches(space, invite_code),
        "region": space.region or "",
        "min_kd": float(space.min_kd or 0),
        "schedule": space.schedule or "",
        "rules": space.rules or "",
        "emblem": space.emblem or SPACE_DEFAULT_ASSETS[space.kind][1],
        "banner": space.banner or SPACE_DEFAULT_ASSETS[space.kind][0],
        "member_limit": int(space.member_limit or 150),
        "member_count": _space_member_count(session, int(space.id)),
        "post_count": int(
            session.execute(
                select(func.count())
                .select_from(SpacePost)
                .where(SpacePost.space_id == int(space.id), SpacePost.deleted_at.is_(None))
            ).scalar_one()
        ),
        "online_count": presence.online_members_count(session, int(space.id)),
        "owner": _actor_card(session, space.owner_id),
        "owner_id": int(space.owner_id),
        "my_role": role,
        "my_role_label": SPACE_ROLE_LABELS.get(role, ""),
        "membership_status": membership_status,
        "can_manage": _space_can_manage(space, role),
        "can_admin": _space_can_admin(space, role),
        "is_member": member is not None,
        "created_at": _iso(space.created_at),
    }
    if owner is not None:
        data["owner"]["display_name"] = accounts.display_name_for(owner)
    if _space_can_manage(space, role):
        data["invite_code"] = space.invite_code or ""
    if detail:
        member_rows = session.execute(
            select(SpaceMember)
            .where(SpaceMember.space_id == int(space.id))
            .order_by(SpaceMember.joined_at.asc(), SpaceMember.id.asc())
            .limit(120)
        ).scalars().all()
        post_rows = session.execute(
            select(SpacePost)
            .where(SpacePost.space_id == int(space.id), SpacePost.deleted_at.is_(None))
            .order_by(SpacePost.created_at.desc(), SpacePost.id.desc())
            .limit(30)
        ).scalars().all()
        message_rows = session.execute(
            select(SpaceMessage)
            .where(SpaceMessage.space_id == int(space.id), SpaceMessage.deleted_at.is_(None))
            .order_by(SpaceMessage.created_at.asc(), SpaceMessage.id.asc())
            .limit(80)
        ).scalars().all()
        data["members"] = [_space_member_payload(session, row) for row in member_rows]
        data["posts"] = [_space_post_payload(session, row) for row in post_rows]
        data["messages"] = [
            _space_message_payload(session, row, viewer_id) for row in message_rows
        ]
        if _space_can_manage(space, role):
            applications = session.execute(
                select(SpaceApplication)
                .where(
                    SpaceApplication.space_id == int(space.id),
                    SpaceApplication.status == "pending",
                )
                .order_by(SpaceApplication.created_at.asc())
                .limit(60)
            ).scalars().all()
            data["applications"] = [
                _space_application_payload(session, row) for row in applications
            ]
        else:
            data["applications"] = []
    return data


def _space_or_404(session: Session, space_id: int) -> CommunitySpace:
    space = session.get(CommunitySpace, int(space_id))
    if space is None or space.archived_at is not None:
        raise _error("no_encontrado", "Ese grupo o clan no existe.", 404)
    return space


def _space_view(
    session: Session,
    space: CommunitySpace,
    viewer_id: int | None,
    invite_code: str = "",
) -> None:
    if (
        space.visibility != "private"
        or _space_member(session, int(space.id), viewer_id) is not None
        or _space_invite_matches(space, invite_code)
    ):
        return
    pending = _space_pending_application(session, int(space.id), viewer_id)
    if pending is None or pending.direction != "invite":
        raise _error("privado", "Este espacio es privado. Solicita acceso para verlo.", 403)


def _space_member_required(session: Session, space: CommunitySpace, viewer_id: int | None) -> SpaceMember:
    member = _space_member(session, int(space.id), viewer_id)
    if member is None:
        raise _error("sin_membresia", "Únete al espacio para continuar.", 403)
    return member


def _space_manager_required(session: Session, space: CommunitySpace, viewer_id: int | None) -> SpaceMember:
    member = _space_member_required(session, space, viewer_id)
    if not _space_can_manage(space, member.role):
        raise _error("sin_permiso", "Solo la administración puede hacer esto.", 403)
    return member


def _space_owner_required(session: Session, space: CommunitySpace, viewer_id: int | None) -> SpaceMember:
    member = _space_member_required(session, space, viewer_id)
    if not _space_can_admin(space, member.role):
        raise _error("sin_permiso", "Solo la propiedad del espacio puede hacer esto.", 403)
    return member


def _validate_space_role(kind: str, role: str, *, allow_owner: bool = False) -> str:
    allowed = CLAN_ROLES if kind == "clan" else GROUP_ROLES
    if role not in allowed:
        raise _error("rol_invalido", "Ese rol no pertenece a este tipo de espacio.", 422)
    if not allow_owner and role == _space_owner_role(kind):
        raise _error("rol_reservado", "El rol de propiedad no se puede asignar desde aquí.", 422)
    return role


@router.get("/spaces")
def list_spaces(
    kind: str = Query("", max_length=8),
    q: str = Query("", max_length=60),
    category: str = Query("", max_length=32),
    limit: int = Query(40, ge=1, le=100),
    auth: Auth | None = Depends(optional_user),
    session: Session = Depends(get_session),
) -> dict:
    viewer_id = auth.user.id if auth else None
    conditions = [CommunitySpace.archived_at.is_(None)]
    if kind:
        if kind not in SPACE_KINDS:
            raise _error("tipo_invalido", "El tipo debe ser group o clan.", 422)
        conditions.append(CommunitySpace.kind == kind)
    if category:
        conditions.append(CommunitySpace.category == category)
    if q.strip():
        like = f"%{q.strip()}%"
        conditions.append(
            or_(
                CommunitySpace.name.ilike(like),
                CommunitySpace.tag.ilike(like),
                CommunitySpace.description.ilike(like),
                CommunitySpace.region.ilike(like),
            )
        )
    rows = session.execute(
        select(CommunitySpace)
        .where(*conditions)
        .order_by(CommunitySpace.created_at.desc(), CommunitySpace.id.desc())
        .limit(limit)
    ).scalars().all()
    return {"items": [_space_payload(session, row, viewer_id) for row in rows]}


@router.get("/spaces/invitations")
def space_invitations(
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.execute(
        select(SpaceApplication)
        .where(
            SpaceApplication.user_id == auth.user.id,
            SpaceApplication.direction == "invite",
            SpaceApplication.status == "pending",
        )
        .order_by(SpaceApplication.created_at.desc())
        .limit(50)
    ).scalars().all()
    items = []
    for row in rows:
        space = session.get(CommunitySpace, int(row.space_id))
        if space is not None:
            items.append(
                {
                    "application": _space_application_payload(session, row),
                    "space": _space_payload(session, space, auth.user.id),
                }
            )
    return {"items": items}


@router.post("/spaces", status_code=201)
def create_space(
    payload: SpaceCreateIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "space-create", 10)
    kind = (payload.kind or "group").strip().lower()
    if kind not in SPACE_KINDS:
        raise _error("tipo_invalido", "El tipo debe ser group o clan.", 422)
    name = _clean_text(payload.name, limit=80, label="El nombre")
    if len(name) < 3:
        raise _error("nombre_corto", "El nombre debe tener al menos 3 caracteres.", 422)
    description = _clean_text(payload.description, limit=600, label="La descripción") if payload.description.strip() else ""
    tag = (payload.tag or "").strip().upper()
    if kind == "clan" and not tag:
        raise _error("tag_requerido", "El clan necesita un TAG oficial.", 422)
    if tag and (len(tag) > 8 or not re.fullmatch(r"[A-Z0-9]+", tag)):
        raise _error("tag_invalido", "El TAG solo admite letras y números, máximo 8.", 422)
    if kind == "clan" and tag:
        taken = session.execute(
            select(CommunitySpace.id).where(CommunitySpace.kind == "clan", CommunitySpace.tag == tag)
        ).scalar_one_or_none()
        if taken is not None:
            raise _error("tag_ocupado", "Ese TAG de clan ya está en uso.", 409)
    visibility = (payload.visibility or "public").strip().lower()
    if visibility not in SPACE_VISIBILITY:
        raise _error("privacidad_invalida", "La privacidad debe ser public o private.", 422)
    join_mode = (payload.join_mode or _space_default_join_mode(kind)).strip().lower()
    if join_mode not in SPACE_JOIN_MODES:
        raise _error("ingreso_invalido", "El modo de ingreso no es válido.", 422)
    member_limit = int(payload.member_limit or (80 if kind == "clan" else 150))
    if member_limit < 2 or member_limit > 500:
        raise _error("limite_invalido", "El límite debe estar entre 2 y 500 miembros.", 422)
    category = (payload.category or "comunidad").strip().lower()[:32]
    emblem = (payload.emblem or "").strip()
    banner = (payload.banner or "").strip()
    if emblem and not _valid_upload_url(emblem):
        raise _error("emblema_invalido", "El emblema no es una subida válida.", 422)
    if banner and not _valid_upload_url(banner):
        raise _error("portada_invalida", "La portada no es una subida válida.", 422)
    space = CommunitySpace(
        kind=kind,
        slug=_slugify_space(name, kind),
        name=name,
        tag=tag,
        description=description,
        category=category,
        visibility=visibility,
        join_mode=join_mode,
        invite_code=_new_space_invite_code(session),
        region=(payload.region or "").strip()[:32],
        min_kd=max(0.0, float(payload.min_kd or 0)),
        schedule=(payload.schedule or "").strip()[:120],
        rules=(payload.rules or "").strip()[:2000],
        emblem=emblem or SPACE_DEFAULT_ASSETS[kind][1],
        banner=banner or SPACE_DEFAULT_ASSETS[kind][0],
        member_limit=member_limit,
        owner_id=auth.user.id,
        created_at=_utcnow(),
        updated_at=_utcnow(),
    )
    session.add(space)
    session.flush()
    session.add(
        SpaceMember(
            space_id=space.id,
            user_id=auth.user.id,
            role=_space_owner_role(kind),
            joined_at=_utcnow(),
            last_read_at=_utcnow(),
        )
    )
    _audit(
        session,
        actor_id=auth.user.id,
        action="space.create",
        target_type=kind,
        target_id=space.id,
        detail=name,
    )
    session.commit()
    return {"space": _space_payload(session, space, auth.user.id, detail=True)}


@router.get("/spaces/{space_id}")
def get_space(
    space_id: int,
    invite: str = Query("", max_length=64),
    auth: Auth | None = Depends(optional_user),
    session: Session = Depends(get_session),
) -> dict:
    viewer_id = auth.user.id if auth else None
    space = _space_or_404(session, space_id)
    _space_view(session, space, viewer_id, invite)
    return {
        "space": _space_payload(
            session, space, viewer_id, detail=True, invite_code=invite
        )
    }


@router.patch("/spaces/{space_id}")
def update_space(
    space_id: int,
    payload: SpaceUpdateIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    space = _space_or_404(session, space_id)
    _space_manager_required(session, space, auth.user.id)
    if payload.name is not None:
        name = _clean_text(payload.name, limit=80, label="El nombre")
        if len(name) < 3:
            raise _error("nombre_corto", "El nombre debe tener al menos 3 caracteres.", 422)
        space.name = name
    if payload.description is not None:
        space.description = _clean_text(payload.description, limit=600, label="La descripción") if payload.description.strip() else ""
    if payload.tag is not None:
        tag = payload.tag.strip().upper()
        if tag and (len(tag) > 8 or not re.fullmatch(r"[A-Z0-9]+", tag)):
            raise _error("tag_invalido", "El TAG solo admite letras y números, máximo 8.", 422)
        if space.kind == "clan" and tag:
            taken = session.execute(
                select(CommunitySpace.id).where(
                    CommunitySpace.kind == "clan",
                    CommunitySpace.tag == tag,
                    CommunitySpace.id != space.id,
                )
            ).scalar_one_or_none()
            if taken is not None:
                raise _error("tag_ocupado", "Ese TAG de clan ya está en uso.", 409)
        space.tag = tag
    if payload.category is not None:
        space.category = (payload.category or "comunidad").strip().lower()[:32]
    if payload.visibility is not None:
        if payload.visibility not in SPACE_VISIBILITY:
            raise _error("privacidad_invalida", "La privacidad no es válida.", 422)
        space.visibility = payload.visibility
    if payload.join_mode is not None:
        if payload.join_mode not in SPACE_JOIN_MODES:
            raise _error("ingreso_invalido", "El modo de ingreso no es válido.", 422)
        space.join_mode = payload.join_mode
    if payload.region is not None:
        space.region = payload.region.strip()[:32]
    if payload.min_kd is not None:
        space.min_kd = max(0.0, float(payload.min_kd))
    if payload.schedule is not None:
        space.schedule = payload.schedule.strip()[:120]
    if payload.rules is not None:
        space.rules = payload.rules.strip()[:2000]
    if payload.member_limit is not None:
        limit = int(payload.member_limit)
        if limit < _space_member_count(session, int(space.id)) or limit > 500:
            raise _error("limite_invalido", "El límite no puede ser menor que los miembros actuales.", 422)
        space.member_limit = limit
    space.updated_at = _utcnow()
    _audit(session, actor_id=auth.user.id, action="space.update", target_type=space.kind, target_id=space.id)
    session.commit()
    return {"space": _space_payload(session, space, auth.user.id, detail=True)}


@router.post("/spaces/{space_id}/invite")
def space_invite_link(
    space_id: int,
    rotate: bool = Query(False),
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    """Devuelve el codigo del enlace de invitacion, generandolo si falta.

    Solo la administracion puede leerlo o rotarlo: el codigo es una credencial
    portadora que permite entrar al espacio, no un dato publico.
    """
    space = _space_or_404(session, space_id)
    _space_manager_required(session, space, auth.user.id)
    if rotate or not space.invite_code:
        space.invite_code = _new_space_invite_code(session)
        space.updated_at = _utcnow()
        _audit(
            session,
            actor_id=auth.user.id,
            action="space.invite_rotate" if rotate else "space.invite_create",
            target_type=space.kind,
            target_id=space.id,
        )
        session.commit()
    return {
        "invite_code": space.invite_code,
        "space_id": int(space.id),
        "kind": space.kind,
    }


@router.delete("/spaces/{space_id}")
def delete_space(
    space_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    space = _space_or_404(session, space_id)
    _space_owner_required(session, space, auth.user.id)
    for model in (SpaceMessage, SpacePost, SpaceApplication, SpaceMember):
        session.execute(delete(model).where(model.space_id == space.id))
    _audit(
        session,
        actor_id=auth.user.id,
        action="space.delete",
        target_type=space.kind,
        target_id=space.id,
        detail=space.name,
    )
    session.delete(space)
    session.commit()
    return {"ok": True}


@router.post("/spaces/{space_id}/join")
def join_space(
    space_id: int,
    payload: SpaceJoinIn | None = None,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    space = _space_or_404(session, space_id)
    invite_code = payload.invite_code if payload else ""
    invite_ok = _space_invite_matches(space, invite_code)
    member = _space_member(session, int(space.id), auth.user.id)
    if member is not None:
        return {"status": "active", "space": _space_payload(session, space, auth.user.id, detail=True)}
    if _space_member_count(session, int(space.id)) >= int(space.member_limit or 150):
        raise _error("lleno", "Este espacio ya alcanzó su límite de miembros.", 409)
    pending = _space_pending_application(session, int(space.id), auth.user.id)
    if pending is not None and (pending.direction == "invite" or invite_ok):
        role = "recruit" if space.kind == "clan" else "member"
        session.add(
            SpaceMember(
                space_id=space.id,
                user_id=auth.user.id,
                role=role,
                joined_at=_utcnow(),
                last_read_at=_utcnow(),
            )
        )
        pending.status = "accepted"
        pending.resolved_by_id = auth.user.id
        pending.resolved_at = _utcnow()
        _notify(
            session,
            user_id=int(space.owner_id),
            kind="espacio",
            title=f"Invitación aceptada en {space.name}",
            body=accounts.display_name_for(auth.user),
            link=_space_path(space),
            actor_id=auth.user.id,
        )
        _audit(
            session,
            actor_id=auth.user.id,
            action="space.invite_accept" if pending.direction == "invite" else "space.join_invite",
            target_type=space.kind,
            target_id=space.id,
        )
        session.commit()
        return {"status": "active", "space": _space_payload(session, space, auth.user.id, detail=True)}
    if space.join_mode == "invite" and not invite_ok:
        raise _error("solo_invitacion", "Este espacio solo acepta invitaciones.", 403)
    if space.join_mode == "open" or invite_ok:
        role = "recruit" if space.kind == "clan" else "member"
        session.add(
            SpaceMember(
                space_id=space.id,
                user_id=auth.user.id,
                role=role,
                joined_at=_utcnow(),
                last_read_at=_utcnow(),
            )
        )
        _notify(
            session,
            user_id=int(space.owner_id),
            kind="espacio",
            title=f"Nuevo miembro en {space.name}",
            body=accounts.display_name_for(auth.user),
            link=_space_path(space),
            actor_id=auth.user.id,
        )
        _audit(
            session,
            actor_id=auth.user.id,
            action="space.join_invite" if invite_ok else "space.join",
            target_type=space.kind,
            target_id=space.id,
        )
        session.commit()
        return {"status": "active", "space": _space_payload(session, space, auth.user.id, detail=True)}
    existing = _space_pending_application(session, int(space.id), auth.user.id)
    if existing is None:
        session.add(
            SpaceApplication(
                space_id=space.id,
                user_id=auth.user.id,
                direction="request",
                status="pending",
                message="",
                created_by_id=auth.user.id,
                created_at=_utcnow(),
            )
        )
        _notify(
            session,
            user_id=int(space.owner_id),
            kind="espacio",
            title=f"Solicitud para {space.name}",
            body=accounts.display_name_for(auth.user),
            link=_space_path(space),
            actor_id=auth.user.id,
        )
        _audit(session, actor_id=auth.user.id, action="space.request", target_type=space.kind, target_id=space.id)
        session.commit()
    return {"status": "pending", "space": _space_payload(session, space, auth.user.id, detail=True)}


@router.post("/spaces/{space_id}/leave")
def leave_space(
    space_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    space = _space_or_404(session, space_id)
    member = _space_member_required(session, space, auth.user.id)
    if _space_can_admin(space, member.role):
        raise _error("propietario", "La propiedad no puede abandonar el espacio sin transferirlo.", 409)
    session.delete(member)
    _audit(session, actor_id=auth.user.id, action="space.leave", target_type=space.kind, target_id=space.id)
    session.commit()
    return {"status": "none", "space": _space_payload(session, space, auth.user.id, detail=True)}


@router.get("/spaces/{space_id}/members")
def space_members(
    space_id: int,
    auth: Auth | None = Depends(optional_user),
    session: Session = Depends(get_session),
) -> dict:
    viewer_id = auth.user.id if auth else None
    space = _space_or_404(session, space_id)
    _space_view(session, space, viewer_id)
    rows = session.execute(
        select(SpaceMember)
        .where(SpaceMember.space_id == int(space.id))
        .order_by(SpaceMember.joined_at.asc(), SpaceMember.id.asc())
        .limit(200)
    ).scalars().all()
    return {"items": [_space_member_payload(session, row) for row in rows]}


@router.patch("/spaces/{space_id}/members/{user_id}")
def update_space_member(
    space_id: int,
    user_id: int,
    payload: SpaceRoleIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    space = _space_or_404(session, space_id)
    _space_owner_required(session, space, auth.user.id)
    if int(user_id) == int(space.owner_id):
        raise _error("propietario", "No puedes cambiar el rol de la propiedad.", 422)
    member = _space_member(session, int(space.id), user_id)
    if member is None:
        raise _error("no_miembro", "Ese usuario no pertenece al espacio.", 404)
    member.role = _validate_space_role(space.kind, payload.role)
    _audit(session, actor_id=auth.user.id, action="space.role", target_type=space.kind, target_id=space.id, detail=f"{user_id}:{member.role}")
    session.commit()
    return {"member": _space_member_payload(session, member)}


@router.delete("/spaces/{space_id}/members/{user_id}")
def remove_space_member(
    space_id: int,
    user_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    space = _space_or_404(session, space_id)
    _space_manager_required(session, space, auth.user.id)
    if int(user_id) == int(space.owner_id):
        raise _error("propietario", "No puedes expulsar a la propiedad.", 422)
    member = _space_member(session, int(space.id), user_id)
    if member is None:
        raise _error("no_miembro", "Ese usuario no pertenece al espacio.", 404)
    session.delete(member)
    _audit(session, actor_id=auth.user.id, action="space.kick", target_type=space.kind, target_id=space.id, detail=str(user_id))
    session.commit()
    return {"ok": True}


@router.get("/spaces/{space_id}/applications")
def list_space_applications(
    space_id: int,
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    space = _space_or_404(session, space_id)
    _space_manager_required(session, space, auth.user.id)
    rows = session.execute(
        select(SpaceApplication)
        .where(
            SpaceApplication.space_id == int(space.id),
            SpaceApplication.status == "pending",
        )
        .order_by(SpaceApplication.created_at.asc())
        .limit(100)
    ).scalars().all()
    return {"items": [_space_application_payload(session, row) for row in rows]}


@router.post("/spaces/{space_id}/applications", status_code=201)
def create_space_application(
    space_id: int,
    payload: SpaceApplicationIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    space = _space_or_404(session, space_id)
    direction = (payload.direction or "request").strip().lower()
    if direction not in {"request", "invite"}:
        raise _error("direccion_invalida", "La dirección debe ser request o invite.", 422)
    if direction == "request":
        target_id = int(auth.user.id)
        if space.join_mode != "request":
            raise _error("sin_solicitud", "Este espacio no usa solicitudes de ingreso.", 409)
    else:
        _space_manager_required(session, space, auth.user.id)
        target_id = int(payload.user_id or 0)
        if target_id <= 0:
            raise _error("usuario_requerido", "Indica el usuario a invitar.", 422)
    if _space_member(session, int(space.id), target_id) is not None:
        raise _error("ya_miembro", "Ese usuario ya pertenece al espacio.", 409)
    existing = _space_pending_application(session, int(space.id), target_id)
    if existing is not None:
        return {"application": _space_application_payload(session, existing), "already_pending": True}
    application = SpaceApplication(
        space_id=space.id,
        user_id=target_id,
        direction=direction,
        status="pending",
        message=(payload.message or "").strip()[:280],
        created_by_id=auth.user.id,
        created_at=_utcnow(),
    )
    session.add(application)
    session.flush()
    if direction == "request":
        _notify(
            session,
            user_id=int(space.owner_id),
            kind="espacio",
            title=f"Solicitud para {space.name}",
            body=accounts.display_name_for(auth.user),
            link=_space_path(space),
            actor_id=auth.user.id,
        )
    else:
        _notify(
            session,
            user_id=target_id,
            kind="espacio",
            title=f"Invitación a {space.name}",
            body=f"{accounts.display_name_for(auth.user)} te invitó.",
            link=_space_path(space),
            actor_id=auth.user.id,
        )
    _audit(session, actor_id=auth.user.id, action=f"space.{direction}", target_type=space.kind, target_id=space.id, detail=str(target_id))
    session.commit()
    return {"application": _space_application_payload(session, application)}


@router.post("/spaces/{space_id}/applications/{application_id}/resolve")
def resolve_space_application(
    space_id: int,
    application_id: int,
    payload: SpaceResolveIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    space = _space_or_404(session, space_id)
    _space_manager_required(session, space, auth.user.id)
    status = (payload.status or "").strip().lower()
    if status not in {"accepted", "rejected"}:
        raise _error("estado_invalido", "La resolución debe ser accepted o rejected.", 422)
    application = session.get(SpaceApplication, int(application_id))
    if application is None or int(application.space_id) != int(space.id):
        raise _error("no_encontrada", "Esa solicitud no existe.", 404)
    if application.status != "pending":
        raise _error("resuelta", "Esa solicitud ya fue resuelta.", 409)
    application.status = status
    application.resolved_by_id = auth.user.id
    application.resolved_at = _utcnow()
    if status == "accepted":
        if _space_member_count(session, int(space.id)) >= int(space.member_limit or 150):
            raise _error("lleno", "El espacio ya está lleno.", 409)
        if _space_member(session, int(space.id), application.user_id) is None:
            role = payload.role or "member"
            _validate_space_role(space.kind, role)
            session.add(
                SpaceMember(
                    space_id=space.id,
                    user_id=application.user_id,
                    role=role,
                    joined_at=_utcnow(),
                    invited_by_id=auth.user.id if application.direction == "invite" else None,
                    last_read_at=_utcnow(),
                )
            )
        _notify(
            session,
            user_id=int(application.user_id),
            kind="espacio",
            title=f"Acceso aprobado a {space.name}",
            body="Ya puedes entrar al chat y ver la comunidad.",
            link=_space_path(space),
            actor_id=auth.user.id,
        )
    else:
        _notify(
            session,
            user_id=int(application.user_id),
            kind="espacio",
            title=f"Solicitud rechazada en {space.name}",
            body="La administración revisó tu solicitud.",
            link=_space_path(space),
            actor_id=auth.user.id,
        )
    _audit(session, actor_id=auth.user.id, action=f"space.application.{status}", target_type=space.kind, target_id=space.id, detail=str(application.user_id))
    session.commit()
    return {"application": _space_application_payload(session, application), "space": _space_payload(session, space, auth.user.id, detail=True)}


@router.get("/spaces/{space_id}/posts")
def space_posts(
    space_id: int,
    auth: Auth | None = Depends(optional_user),
    session: Session = Depends(get_session),
) -> dict:
    viewer_id = auth.user.id if auth else None
    space = _space_or_404(session, space_id)
    _space_view(session, space, viewer_id)
    rows = session.execute(
        select(SpacePost)
        .where(SpacePost.space_id == int(space.id), SpacePost.deleted_at.is_(None))
        .order_by(SpacePost.created_at.desc(), SpacePost.id.desc())
        .limit(60)
    ).scalars().all()
    return {"items": [_space_post_payload(session, row) for row in rows]}


@router.post("/spaces/{space_id}/posts", status_code=201)
def create_space_post(
    space_id: int,
    payload: SpacePostIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "space-post", 30)
    space = _space_or_404(session, space_id)
    _space_member_required(session, space, auth.user.id)
    body = _clean_text(payload.body, limit=2000, label="La publicación")
    post = SpacePost(
        space_id=space.id,
        user_id=auth.user.id,
        body=body,
        media_url=(payload.media_url or "").strip()[:255],
        created_at=_utcnow(),
    )
    session.add(post)
    _audit(session, actor_id=auth.user.id, action="space.post", target_type=space.kind, target_id=space.id)
    session.commit()
    return {"post": _space_post_payload(session, post)}


@router.get("/spaces/{space_id}/messages")
def space_messages(
    space_id: int,
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    space = _space_or_404(session, space_id)
    member = _space_member_required(session, space, auth.user.id)
    rows = session.execute(
        select(SpaceMessage)
        .where(SpaceMessage.space_id == int(space.id), SpaceMessage.deleted_at.is_(None))
        .order_by(SpaceMessage.created_at.asc(), SpaceMessage.id.asc())
        .limit(200)
    ).scalars().all()
    member.last_read_at = _utcnow()
    session.commit()
    reply_ids = {int(row.reply_to_id) for row in rows if row.reply_to_id}
    quoted = {}
    if reply_ids:
        quoted = {
            int(item.id): item
            for item in session.execute(
                select(SpaceMessage).where(
                    SpaceMessage.id.in_(reply_ids),
                    SpaceMessage.space_id == space.id,
                )
            ).scalars().all()
        }
    return {
        "space": _space_payload(session, space, auth.user.id, detail=False),
        "items": [
            _space_message_payload(
                session, row, auth.user.id, quoted.get(int(row.reply_to_id or 0))
            )
            for row in rows
        ],
    }


@router.post("/spaces/{space_id}/messages", status_code=201)
def send_space_message(
    space_id: int,
    payload: SpaceMessageIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "space-message", 60)
    space = _space_or_404(session, space_id)
    member = _space_member_required(session, space, auth.user.id)
    body = _clean_text(payload.body, limit=2000, label="El mensaje", allow_empty=True)
    audio_url, audio_duration_ms = _message_audio(
        payload.audio_url, payload.audio_duration_ms
    )
    image_url, image_width, image_height = _message_image(
        payload.image_url, payload.image_width, payload.image_height
    )
    if not body and not audio_url and not image_url:
        raise _error("vacio", "El mensaje no puede estar vacio.", 422)
    reply_target = _space_reply_target(session, space.id, payload.reply_to_id)
    message = SpaceMessage(
        space_id=space.id,
        user_id=auth.user.id,
        body=body,
        audio_url=audio_url,
        audio_duration_ms=audio_duration_ms,
        image_url=image_url,
        image_width=image_width,
        image_height=image_height,
        reply_to_id=reply_target.id if reply_target else None,
        created_at=_utcnow(),
    )
    session.add(message)
    session.flush()
    member.last_read_at = _utcnow()
    recipients = session.execute(
        select(SpaceMember.user_id).where(
            SpaceMember.space_id == int(space.id),
            SpaceMember.user_id != auth.user.id,
        )
    ).scalars().all()
    for recipient_id in recipients:
        _notify(
            session,
            user_id=int(recipient_id),
            kind="mensaje",
            title=accounts.display_name_for(auth.user),
            body=(body or ("Foto" if image_url else "Nota de voz"))[:140],
            link=f"{_space_path(space)}/chat",
            actor_id=auth.user.id,
            dedupe_key=f"space-message:{message.id}:{recipient_id}",
        )
    _audit(session, actor_id=auth.user.id, action="space.message", target_type=space.kind, target_id=space.id)
    session.commit()
    return {
        "message": _space_message_payload(
            session, message, auth.user.id, reply_target
        )
    }


@router.post("/spaces/{space_id}/read")
def read_space(
    space_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    space = _space_or_404(session, space_id)
    member = _space_member_required(session, space, auth.user.id)
    member.last_read_at = _utcnow()
    session.commit()
    return {"ok": True}

# --------------------------------------------------------------------------- #
# Herramientas de la comunidad
# --------------------------------------------------------------------------- #
TOOL_CATEGORIES = ("apps", "comandos", "sensibilidad", "configuracion", "mapas", "otros")
TOOL_CATEGORY_LABELS = {
    "apps": "Aplicaciones",
    "comandos": "Packs de comandos",
    "sensibilidad": "Sensibilidad",
    "configuracion": "Configuración",
    "mapas": "Mapas y recursos",
    "otros": "Otras herramientas",
}
TOOL_REPORT_REASONS = {"malware", "spam", "copyright", "roto", "otro"}


def _tool_clean_name(raw: object, *, limit: int = 120, label: str = "El nombre") -> str:
    text = " ".join(str(raw or "").split()).strip()
    if not text:
        raise _error("vacio", f"{label} no puede estar vacío.", 422)
    if len(text) > limit:
        raise _error("largo", f"{label} no puede pasar de {limit} caracteres.", 422)
    blocked = moderation.screen_name(text)
    if blocked is not None:
        raise _error(blocked, moderation.BLOCK_MESSAGES[blocked], 422)
    return text


def _tool_clean_description(raw: object, *, limit: int = 2000) -> str:
    text = str(raw or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return ""
    if len(text) > limit:
        raise _error("largo", f"La descripción no puede pasar de {limit} caracteres.", 422)
    blocked = moderation.enforce(text)
    if blocked is not None:
        raise _error(blocked, moderation.BLOCK_MESSAGES[blocked], 422)
    return text


def _tool_clean_tags(raw: object) -> str:
    values: list[str] = []
    for part in str(raw or "").split(","):
        value = " ".join(part.split()).strip()
        if not value:
            continue
        if len(value) > 24:
            raise _error("largo", "Cada etiqueta puede tener máximo 24 caracteres.", 422)
        blocked = moderation.screen_name(value)
        if blocked is not None:
            raise _error(blocked, moderation.BLOCK_MESSAGES[blocked], 422)
        if value.lower() not in {item.lower() for item in values}:
            values.append(value)
    if len(values) > 6:
        raise _error("largo", "Puedes usar hasta 6 etiquetas.", 422)
    return ",".join(values)


def _tool_clean_category(raw: object) -> str:
    value = str(raw or "otros").strip().lower()
    if value not in TOOL_CATEGORIES:
        raise _error("categoria_invalida", "Esa categoría no existe.", 422)
    return value


def _tool_clean_version(raw: object) -> str:
    return _tool_clean_name(raw, limit=32, label="La versión") if str(raw or "").strip() else ""


def _tool_file_name(raw: object, extension: str) -> str:
    name = str(raw or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name[:160] or f"herramienta.{extension}"


def _tool_storage(session: Session, user_id: int | None) -> dict:
    active = (CommunityTool.deleted_at.is_(None), CommunityTool.status == "published")
    used = int(
        session.scalar(
            select(func.coalesce(func.sum(CommunityTool.size_bytes), 0)).where(*active)
        )
        or 0
    )
    user_used = 0
    user_files = 0
    user_today = 0
    if user_id:
        user_used = int(
            session.scalar(
                select(func.coalesce(func.sum(CommunityTool.size_bytes), 0)).where(
                    *active, CommunityTool.user_id == int(user_id)
                )
            )
            or 0
        )
        user_files = int(
            session.scalar(
                select(func.count()).select_from(CommunityTool).where(
                    *active, CommunityTool.user_id == int(user_id)
                )
            )
            or 0
        )
        user_today = int(
            session.scalar(
                select(func.count()).select_from(CommunityTool).where(
                    *active,
                    CommunityTool.user_id == int(user_id),
                    CommunityTool.created_at >= _utcnow() - dt.timedelta(days=1),
                )
            )
            or 0
        )
    return {
        "used_bytes": used,
        "global_limit_bytes": settings.tool_global_quota_bytes,
        "user_used_bytes": user_used,
        "user_limit_bytes": settings.tool_user_quota_bytes,
        "user_files": user_files,
        "user_max_files": settings.tool_user_max_files,
        "user_uploads_today": user_today,
        "daily_uploads": settings.tool_daily_uploads,
        "max_file_bytes": settings.tool_max_bytes,
    }


def _tool_quota_check(session: Session, user_id: int, incoming: int) -> None:
    storage = _tool_storage(session, user_id)
    if storage["user_files"] >= settings.tool_user_max_files:
        raise _error(
            "limite_archivos",
            f"Puedes tener hasta {settings.tool_user_max_files} herramientas publicadas.",
            422,
        )
    if storage["user_uploads_today"] >= settings.tool_daily_uploads:
        raise _error(
            "limite_diario",
            f"Has alcanzado el límite de {settings.tool_daily_uploads} subidas por día.",
            429,
        )
    if storage["user_used_bytes"] + incoming > settings.tool_user_quota_bytes:
        raise _error(
            "cuota_usuario",
            "No tienes espacio suficiente. Borra una herramienta antigua o pide ampliación.",
            422,
        )
    if storage["used_bytes"] + incoming > settings.tool_global_quota_bytes:
        raise _error(
            "cuota_global",
            "El almacenamiento de herramientas está lleno. Inténtalo más tarde.",
            503,
        )


def _tool_payload(
    session: Session,
    tool: CommunityTool,
    *,
    viewer_id: int | None = None,
    include_personal: bool = False,
) -> dict:
    my_rating = 0
    my_report = False
    if include_personal and viewer_id:
        rating = session.scalar(
            select(CommunityToolRating).where(
                CommunityToolRating.tool_id == int(tool.id),
                CommunityToolRating.user_id == int(viewer_id),
            )
        )
        if rating is not None:
            my_rating = int(rating.score)
        my_report = bool(
            session.scalar(
                select(CommunityToolReport.id).where(
                    CommunityToolReport.tool_id == int(tool.id),
                    CommunityToolReport.user_id == int(viewer_id),
                )
            )
        )
    return {
        "id": int(tool.id),
        "name": tool.name,
        "description": tool.description or "",
        "category": tool.category,
        "category_label": TOOL_CATEGORY_LABELS.get(tool.category, "Otras herramientas"),
        "version": tool.version or "",
        "tags": [tag for tag in (tool.tags or "").split(",") if tag],
        "file_name": tool.file_name or "",
        "extension": tool.extension or "",
        "mime_type": tool.mime_type or "application/octet-stream",
        "size_bytes": int(tool.size_bytes or 0),
        "sha256": tool.sha256 or "",
        "downloads": int(tool.download_count or 0),
        "rating": round((tool.rating_sum or 0) / tool.rating_count, 1) if tool.rating_count else 0,
        "rating_count": int(tool.rating_count or 0),
        "report_count": int(tool.report_count or 0),
        "analysis_status": tool.analysis_status,
        "analysis_note": tool.analysis_note or "",
        "status": tool.status,
        "created_at": _iso(tool.created_at),
        "updated_at": _iso(tool.updated_at),
        "author": _actor_card(session, int(tool.user_id)),
        "is_owner": bool(viewer_id and int(tool.user_id) == int(viewer_id)),
        "my_rating": my_rating,
        "my_report": my_report,
        "download_url": f"/api/v2/community-tools/{int(tool.id)}/download",
    }


def _tool_or_404(session: Session, tool_id: int) -> CommunityTool:
    tool = session.get(CommunityTool, int(tool_id))
    if tool is None or tool.deleted_at is not None or tool.status != "published":
        raise _error("no_encontrada", "Esa herramienta no existe o ya no está publicada.", 404)
    return tool


async def _read_tool_upload(file: UploadFile) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > settings.tool_max_bytes:
            raise _error(
                "demasiado_grande",
                f"El archivo supera {settings.tool_max_bytes // (1024 * 1024)} MB.",
                413,
            )
        chunks.append(chunk)
    if total == 0:
        raise _error("vacio", "El archivo llegó vacío.", 422)
    return b"".join(chunks)


@router.get("/community-tools")
def list_community_tools(
    request: Request,
    q: str = "",
    category: str = "",
    sort: str = "recent",
    mine: bool = False,
    limit: int = 50,
    offset: int = 0,
    session: Session = Depends(get_session),
) -> dict:
    auth = optional_user(request, session)
    viewer = auth.user if auth else None
    if mine and viewer is None:
        raise _error("sin_sesion", "Inicia sesión para ver tus herramientas.", 401)
    conditions = [
        CommunityTool.deleted_at.is_(None),
        CommunityTool.status == "published",
    ]
    if category:
        conditions.append(CommunityTool.category == _tool_clean_category(category))
    if mine and viewer is not None:
        conditions.append(CommunityTool.user_id == int(viewer.id))
    term = " ".join(q.split()).strip()[:80]
    if term:
        like = f"%{term}%"
        conditions.append(
            or_(
                CommunityTool.name.ilike(like),
                CommunityTool.description.ilike(like),
                CommunityTool.tags.ilike(like),
                CommunityTool.version.ilike(like),
            )
        )
    total = int(
        session.scalar(
            select(func.count()).select_from(CommunityTool).where(*conditions)
        )
        or 0
    )
    limit = max(1, min(int(limit), 60))
    offset = max(0, int(offset))
    if sort == "downloads":
        order = (CommunityTool.download_count.desc(), CommunityTool.created_at.desc())
    elif sort == "rating":
        rating_expr = func.coalesce(
            CommunityTool.rating_sum * 1.0 / func.nullif(CommunityTool.rating_count, 0), 0
        )
        order = (
            rating_expr.desc(),
            CommunityTool.rating_count.desc(),
            CommunityTool.created_at.desc(),
        )
    elif sort == "oldest":
        order = (CommunityTool.created_at.asc(), CommunityTool.id.asc())
    else:
        order = (CommunityTool.created_at.desc(), CommunityTool.id.desc())
    rows = session.scalars(
        select(CommunityTool)
        .where(*conditions)
        .order_by(*order)
        .limit(limit)
        .offset(offset)
    ).all()
    return {
        "items": [
            _tool_payload(session, tool, viewer_id=viewer.id if viewer else None)
            for tool in rows
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
        "categories": [
            {"key": key, "label": TOOL_CATEGORY_LABELS[key]} for key in TOOL_CATEGORIES
        ],
        "storage": _tool_storage(session, viewer.id if viewer else None),
    }


@router.get("/community-tools/{tool_id}")
def get_community_tool(
    tool_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    tool = _tool_or_404(session, tool_id)
    auth = optional_user(request, session)
    viewer = auth.user if auth else None
    return {
        "tool": _tool_payload(
            session,
            tool,
            viewer_id=viewer.id if viewer else None,
            include_personal=True,
        ),
        "storage": _tool_storage(session, viewer.id if viewer else None),
    }


@router.post("/community-tools", status_code=201)
async def create_community_tool(
    request: Request,
    file: UploadFile = File(...),
    name: str = Form(...),
    description: str = Form(""),
    category: str = Form("otros"),
    version: str = Form(""),
    tags: str = Form(""),
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "tool_upload", 10)
    data = await _read_tool_upload(file)
    clean_name = _tool_clean_name(name)
    clean_description = _tool_clean_description(description)
    clean_category = _tool_clean_category(category)
    clean_version = _tool_clean_version(version)
    clean_tags = _tool_clean_tags(tags)
    raw_name = file.filename or ""
    try:
        uploads.analyze_tool(data, raw_name=raw_name)
    except uploads.UploadError as exc:
        raise _error(exc.code, exc.message, 422) from exc

    begin_immediate(session)
    try:
        _tool_quota_check(session, auth.user.id, len(data))
        stored = uploads.store_tool(data, raw_name=raw_name)
    except HTTPException:
        session.rollback()
        raise
    except uploads.StorageError:
        session.rollback()
        raise _error("almacenamiento", "No se pudo guardar el archivo.", 503) from None
    except uploads.UploadError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, 422) from exc

    storage_name, extension, sha256, analysis_status, analysis_note, mime_type = stored
    tool = CommunityTool(
        user_id=auth.user.id,
        name=clean_name,
        description=clean_description,
        category=clean_category,
        version=clean_version,
        tags=clean_tags,
        file_name=_tool_file_name(raw_name, extension),
        storage_name=storage_name,
        extension=extension,
        mime_type=mime_type,
        size_bytes=len(data),
        sha256=sha256,
        analysis_status=analysis_status,
        analysis_note=analysis_note,
        status="published",
    )
    try:
        session.add(tool)
        session.flush()
        _audit(
            session,
            actor_id=auth.user.id,
            action="community_tool.create",
            target_type="community_tool",
            target_id=tool.id,
        )
        session.commit()
    except Exception:
        session.rollback()
        uploads.delete_tool_file(storage_name)
        raise
    return {
        "tool": _tool_payload(
            session, tool, viewer_id=auth.user.id, include_personal=True
        )
    }


@router.patch("/community-tools/{tool_id}")
def update_community_tool(
    tool_id: int,
    payload: CommunityToolUpdateIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    tool = _tool_or_404(session, tool_id)
    if tool.user_id != auth.user.id and not auth.user.is_moderator:
        raise _error("no_permitido", "No puedes editar esa herramienta.", 403)
    fields = payload.model_fields_set
    if "name" in fields:
        tool.name = _tool_clean_name(payload.name)
    if "description" in fields:
        tool.description = _tool_clean_description(payload.description)
    if "category" in fields:
        tool.category = _tool_clean_category(payload.category)
    if "version" in fields:
        tool.version = _tool_clean_version(payload.version)
    if "tags" in fields:
        tool.tags = _tool_clean_tags(payload.tags)
    tool.updated_at = _utcnow()
    _audit(
        session,
        actor_id=auth.user.id,
        action="community_tool.update",
        target_type="community_tool",
        target_id=tool.id,
    )
    session.commit()
    return {
        "tool": _tool_payload(
            session, tool, viewer_id=auth.user.id, include_personal=True
        )
    }


@router.delete("/community-tools/{tool_id}")
def delete_community_tool(
    tool_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    tool = _tool_or_404(session, tool_id)
    if tool.user_id != auth.user.id and not auth.user.is_moderator:
        raise _error("no_permitido", "No puedes borrar esa herramienta.", 403)
    tool.deleted_at = _utcnow()
    tool.status = "removed"
    uploads.delete_tool_file(tool.storage_name)
    _audit(
        session,
        actor_id=auth.user.id,
        action="community_tool.delete",
        target_type="community_tool",
        target_id=tool.id,
    )
    session.commit()
    return {"ok": True}


@router.post("/community-tools/{tool_id}/rating")
def rate_community_tool(
    tool_id: int,
    payload: CommunityToolRatingIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    if payload.score < 1 or payload.score > 5:
        raise _error("puntuacion_invalida", "La puntuación debe estar entre 1 y 5.", 422)
    begin_immediate(session)
    tool = _tool_or_404(session, tool_id)
    existing = session.scalar(
        select(CommunityToolRating).where(
            CommunityToolRating.tool_id == tool.id,
            CommunityToolRating.user_id == auth.user.id,
        )
    )
    if existing is None:
        session.add(
            CommunityToolRating(
                tool_id=tool.id, user_id=auth.user.id, score=int(payload.score)
            )
        )
        tool.rating_count = int(tool.rating_count or 0) + 1
        tool.rating_sum = int(tool.rating_sum or 0) + int(payload.score)
    else:
        tool.rating_sum = (
            int(tool.rating_sum or 0) - int(existing.score) + int(payload.score)
        )
        existing.score = int(payload.score)
        existing.updated_at = _utcnow()
    session.commit()
    return {
        "tool": _tool_payload(
            session, tool, viewer_id=auth.user.id, include_personal=True
        )
    }


@router.post("/community-tools/{tool_id}/reports")
def report_community_tool(
    tool_id: int,
    payload: CommunityToolReportIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    reason = str(payload.reason or "otro").strip().lower()
    if reason not in TOOL_REPORT_REASONS:
        raise _error("motivo_invalido", "Ese motivo de reporte no existe.", 422)
    details = _tool_clean_description(payload.details, limit=500)
    begin_immediate(session)
    tool = _tool_or_404(session, tool_id)
    existing = session.scalar(
        select(CommunityToolReport).where(
            CommunityToolReport.tool_id == tool.id,
            CommunityToolReport.user_id == auth.user.id,
        )
    )
    if existing is not None:
        return {
            "already_reported": True,
            "tool": _tool_payload(
                session, tool, viewer_id=auth.user.id, include_personal=True
            ),
        }
    session.add(
        CommunityToolReport(
            tool_id=tool.id,
            user_id=auth.user.id,
            reason=reason,
            details=details,
        )
    )
    tool.report_count = int(tool.report_count or 0) + 1
    if tool.report_count >= 3 and tool.analysis_status != "blocked":
        tool.analysis_status = "reported"
        tool.analysis_note = (
            "Varios usuarios reportaron esta herramienta. Revísala antes de usarla."
        )
    _audit(
        session,
        actor_id=auth.user.id,
        action="community_tool.report",
        target_type="community_tool",
        target_id=tool.id,
        detail=reason,
    )
    session.commit()
    return {
        "already_reported": False,
        "tool": _tool_payload(
            session, tool, viewer_id=auth.user.id, include_personal=True
        ),
    }


@router.get("/community-tools/{tool_id}/download")
def download_community_tool(
    tool_id: int,
    request: Request,
    session: Session = Depends(get_session),
) -> FileResponse:
    _limit(request, "tool_download", 60)
    tool = _tool_or_404(session, tool_id)
    if tool.analysis_status == "blocked":
        raise _error("bloqueada", "Esta herramienta está bloqueada y no se puede descargar.", 423)
    path = uploads.tool_file_path(tool.storage_name)
    if path is None or not path.is_file():
        raise _error("no_encontrada", "El archivo ya no está disponible.", 404)
    tool.download_count = int(tool.download_count or 0) + 1
    session.commit()
    return FileResponse(
        path,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(tool.file_name or 'herramienta')}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


# --------------------------------------------------------------------------- #
# Tournaments
# --------------------------------------------------------------------------- #
@router.get("/tournaments")
def tournaments(
    request: Request, session: Session = Depends(get_session)
) -> dict:
    auth = optional_user(request, session)
    viewer = auth.user if auth else None
    rows = session.execute(
        select(Tournament)
        .where(Tournament.status != "draft")
        .order_by(Tournament.starts_at.asc().nulls_last(), Tournament.id.desc())
        .limit(50)
    ).scalars().all()
    return {"items": [_tournament_card(session, row, viewer) for row in rows]}


@router.post("/tournaments/{tournament_id}/register")
def register_tournament(
    tournament_id: int,
    payload: TournamentRegisterIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    tournament = session.get(Tournament, int(tournament_id))
    if tournament is None or tournament.status != "open":
        raise _error("no_abierto", "El torneo no esta abierto para inscripcion.", 409)
    count = int(
        session.execute(
            select(func.count())
            .select_from(TournamentParticipant)
            .where(
                TournamentParticipant.tournament_id == tournament.id,
                TournamentParticipant.status != "cancelled",
            )
        ).scalar_one()
    )
    if count >= int(tournament.max_participants or 0):
        raise _error("lleno", "El torneo ya esta completo.", 409)
    existing = session.execute(
        select(TournamentParticipant).where(
            TournamentParticipant.tournament_id == tournament.id,
            TournamentParticipant.user_id == auth.user.id,
        )
    ).scalar_one_or_none()
    if existing is not None and existing.status != "cancelled":
        raise _error("ya_inscrito", "Ya estas inscrito en este torneo.", 409)
    if existing is None:
        existing = TournamentParticipant(
            tournament_id=tournament.id,
            user_id=auth.user.id,
            team_name=" ".join(str(payload.team_name or "").split())[:60],
            status="registered",
            created_at=_utcnow(),
        )
        session.add(existing)
    else:
        existing.status = "registered"
        existing.team_name = " ".join(str(payload.team_name or "").split())[:60]
    _notify(
        session,
        user_id=auth.user.id,
        kind="torneo",
        title="Inscripcion confirmada",
        body=f"Quedaste inscrito en {tournament.name}.",
        link="/v2/torneos",
        dedupe_key=f"tournament:{tournament.id}:{auth.user.id}",
    )
    _audit(session, actor_id=auth.user.id, action="tournament.register", target_type="tournament", target_id=tournament.id)
    session.commit()
    return {"ok": True, "tournament": _tournament_card(session, tournament, auth.user)}


@router.delete("/tournaments/{tournament_id}/register")
def unregister_tournament(
    tournament_id: int,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    row = session.execute(
        select(TournamentParticipant).where(
            TournamentParticipant.tournament_id == int(tournament_id),
            TournamentParticipant.user_id == auth.user.id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise _error("no_inscrito", "No estas inscrito.", 404)
    row.status = "cancelled"
    _audit(session, actor_id=auth.user.id, action="tournament.unregister", target_type="tournament", target_id=tournament_id)
    session.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Support tickets
# --------------------------------------------------------------------------- #
@router.get("/support/tickets")
def my_tickets(
    auth: Auth = Depends(auth_required), session: Session = Depends(get_session)
) -> dict:
    rows = session.execute(
        select(SupportTicket)
        .where(SupportTicket.user_id == auth.user.id)
        .order_by(SupportTicket.updated_at.desc())
        .limit(50)
    ).scalars().all()
    return {"items": [_ticket_card(session, row) for row in rows]}


@router.post("/support/tickets", status_code=201)
def create_ticket(
    payload: TicketIn,
    request: Request,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "ticket", 5)
    subject = _clean_text(payload.subject, limit=120, label="El asunto")
    body = _clean_text(payload.body, limit=2000, label="El mensaje")
    ticket = SupportTicket(
        user_id=auth.user.id,
        subject=subject,
        category=(payload.category or "general")[:32],
        priority=(payload.priority or "normal")[:16],
        status="open",
        created_at=_utcnow(),
        updated_at=_utcnow(),
    )
    session.add(ticket)
    session.flush()
    session.add(
        SupportMessage(
            ticket_id=ticket.id,
            author_id=auth.user.id,
            body=body,
            is_staff=False,
            created_at=_utcnow(),
        )
    )
    _notify(
        session,
        user_id=auth.user.id,
        kind="soporte",
        title="Ticket recibido",
        body=f"Recibimos tu solicitud #{ticket.id}.",
        link="/v2/soporte",
        dedupe_key=f"ticket-open:{ticket.id}",
    )
    _audit(session, actor_id=auth.user.id, action="support.create", target_type="ticket", target_id=ticket.id)
    session.commit()
    return {"ok": True, "ticket": _ticket_card(session, ticket, detail=True)}


@router.get("/support/tickets/{ticket_id}")
def ticket_detail(
    ticket_id: int,
    auth: Auth = Depends(auth_required),
    session: Session = Depends(get_session),
) -> dict:
    ticket = session.get(SupportTicket, int(ticket_id))
    if ticket is None or ticket.user_id != auth.user.id:
        raise _error("no_encontrada", "Ese ticket no existe.", 404)
    return {"ticket": _ticket_card(session, ticket, detail=True)}


@router.post("/support/tickets/{ticket_id}/messages", status_code=201)
def ticket_message(
    ticket_id: int,
    payload: TicketMessageIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    ticket = session.get(SupportTicket, int(ticket_id))
    if ticket is None or ticket.user_id != auth.user.id:
        raise _error("no_encontrada", "Ese ticket no existe.", 404)
    if ticket.status == "closed":
        raise _error("cerrado", "El ticket esta cerrado.", 409)
    body = _clean_text(payload.body, limit=2000, label="El mensaje")
    session.add(
        SupportMessage(
            ticket_id=ticket.id,
            author_id=auth.user.id,
            body=body,
            is_staff=False,
            created_at=_utcnow(),
        )
    )
    ticket.status = "open"
    ticket.updated_at = _utcnow()
    session.commit()
    return {"ok": True, "ticket": _ticket_card(session, ticket, detail=True)}


@router.get("/support/status")
def support_status(session: Session = Depends(get_session)) -> dict:
    open_tickets = int(
        session.execute(
            select(func.count())
            .select_from(SupportTicket)
            .where(SupportTicket.status.in_(("open", "pending")))
        ).scalar_one()
    )
    return {
        "status": "ok",
        "open_tickets": open_tickets,
        "channels": [
            {"key": "tickets", "label": "Tickets", "available": True},
            {"key": "faq", "label": "Preguntas frecuentes", "available": True},
            {"key": "chat", "label": "Chat en vivo", "available": False, "reason": "Requiere un proveedor de mensajeria externo."},
        ],
    }


# --------------------------------------------------------------------------- #
# Tools, services and reports
# --------------------------------------------------------------------------- #
@router.get("/tools")
def tools() -> dict:
    return {
        "items": [
            {
                "key": "uid",
                "name": "Consultar UID",
                "description": "Consulta el perfil publico de Free Fire con la fuente configurada.",
                "available": True,
                "mode": "server",
            },
            {
                "key": "nick",
                "name": "Generador de nicks",
                "description": "Combina nombre, estilo y sufijo; se ejecuta en el navegador.",
                "available": True,
                "mode": "client",
            },
            {
                "key": "latency",
                "name": "Latencia del servidor",
                "description": "Mide el tiempo de respuesta de GRIID, no el ping del juego.",
                "available": True,
                "mode": "server",
            },
            {
                "key": "cache",
                "name": "Limpiar cache local",
                "description": "Borra datos temporales de la SPA en este navegador.",
                "available": True,
                "mode": "client",
            },
        ]
    }


@router.post("/tools/uid")
def uid_lookup(
    payload: UidIn,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _limit(request, "uid", 20)
    from .galaxy import get_galaxy_service
    from .validation import (
        ValidationError,
        normalize_profile_region_optional,
        normalize_uid,
    )

    try:
        uid = normalize_uid(payload.uid)
    except ValidationError as exc:
        raise _error("uid_invalido", exc.message, 422) from exc
    try:
        region = normalize_profile_region_optional(payload.region)
    except ValidationError as exc:
        raise _error("region_invalida", exc.message, 422) from exc
    service = get_galaxy_service()
    try:
        fetch, cache_info = service.fetch_profile(uid, region)
    except Exception as exc:
        raise _error("fuente_error", f"La fuente no respondio: {type(exc).__name__}.", 503) from exc
    return {
        "uid": uid,
        "source": service.source.describe(),
        "cache": cache_info,
        "fetch": fetch.to_dict(),
    }


@router.get("/tools/ping")
def tools_ping() -> dict:
    now = _utcnow()
    return {"ok": True, "server_time": now.isoformat(), "timezone": "UTC"}


@router.get("/services")
def services() -> dict:
    return {
        "items": [
            {
                "key": "portal",
                "name": "Portal de servicios",
                "description": "Solicitudes, consultas y retiros del portal publico.",
                "href": "/portal",
                "status": "available",
            },
            {
                "key": "vendedores",
                "name": "Vendedores verificados",
                "description": "Acceso profesional para revendedores con clave propia.",
                "href": "/vendedores",
                "status": "available",
            },
            {
                "key": "torneos",
                "name": "Torneos",
                "description": "Inscripciones y gestion de torneos desde GRIID 2.0.",
                "href": "/v2/torneos",
                "status": "available",
            },
            {
                "key": "soporte",
                "name": "Soporte",
                "description": "Tickets con seguimiento y respuesta administrativa.",
                "href": "/v2/soporte",
                "status": "available",
            },
            {
                "key": "herramientas",
                "name": "Herramientas del jugador",
                "description": "Consulta UID, generador de nicks y utilidades locales.",
                "href": "/v2/herramientas",
                "status": "available",
            },
        ]
    }


@router.post("/reports", status_code=201)
def create_report(
    payload: ReportIn,
    auth: Auth = Depends(csrf_required),
    session: Session = Depends(get_session),
) -> dict:
    target_type = str(payload.target_type or "").strip().lower()
    if target_type not in {"post", "user", "message", "story"}:
        raise _error("tipo_invalido", "Tipo de reporte no soportado.", 422)
    details = " ".join(str(payload.details or "").split())[:500]
    report = ContentReport(
        reporter_id=auth.user.id,
        target_type=target_type,
        target_id=int(payload.target_id),
        reason=str(payload.reason or "otro")[:40],
        details=details,
        status="open",
        created_at=_utcnow(),
    )
    session.add(report)
    _audit(session, actor_id=auth.user.id, action="report.create", target_type=target_type, target_id=report.target_id)
    session.commit()
    return {"ok": True, "report_id": report.id}


# --------------------------------------------------------------------------- #
# Administration
# --------------------------------------------------------------------------- #
def _parse_dt(raw: str | None) -> dt.datetime | None:
    if not raw:
        return None
    try:
        value = dt.datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError as exc:
        raise _error("fecha_invalida", "La fecha no tiene formato ISO.", 422) from exc
    return value if value.tzinfo else value.replace(tzinfo=dt.timezone.utc)


def _count(session: Session, model) -> int:
    return int(session.execute(select(func.count()).select_from(model)).scalar_one())


@router.get("/admin/metrics")
def admin_metrics(
    auth: AdminAuth = Depends(admin_required),
    session: Session = Depends(get_session),
) -> dict:
    credits_total = int(
        session.execute(select(func.coalesce(func.sum(User.credits_balance), 0))).scalar_one()
    )
    return {
        "users": _count(session, User),
        "posts": _count(session, SocialPost),
        "comments": _count(session, PostComment),
        "stories": _count(session, Story),
        "conversations": _count(session, Conversation),
        "messages": _count(session, ChatMessage),
        "tournaments": _count(session, Tournament),
        "tickets": _count(session, SupportTicket),
        "open_tickets": int(
            session.execute(
                select(func.count())
                .select_from(SupportTicket)
                .where(SupportTicket.status.in_(("open", "pending")))
            ).scalar_one()
        ),
        "rewards": _count(session, RewardItem),
        "redemptions": _count(session, RewardRedemption),
        "reports": _count(session, ContentReport),
        "open_reports": int(
            session.execute(
                select(func.count())
                .select_from(ContentReport)
                .where(ContentReport.status == "open")
            ).scalar_one()
        ),
        "credits_total": credits_total,
        "payments": plans.payment_mode(),
        "checkout_enabled": plans.checkout_enabled(),
    }


@router.get("/admin/users")
def admin_users(
    q: str = Query("", max_length=80),
    limit: int = Query(100, ge=1, le=300),
    auth: AdminAuth = Depends(admin_required),
    session: Session = Depends(get_session),
) -> dict:
    stmt = select(User)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                User.email.ilike(like),
                User.display_name.ilike(like),
                User.handle.ilike(like),
                User.squad.ilike(like),
            )
        )
    rows = session.execute(stmt.order_by(User.id.desc()).limit(limit)).scalars().all()
    return {
        "items": [
            {
                **_self_user(row),
                "is_moderator": bool(row.is_moderator),
                "muted_until": _iso(row.muted_until),
            }
            for row in rows
        ]
    }


@router.post("/admin/users/{user_id}/moderate")
def admin_moderate_user(
    user_id: int,
    payload: ModerateIn,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    target = session.get(User, int(user_id))
    if target is None:
        raise _error("no_existe", "Esa cuenta no existe.", 404)
    action = str(payload.action or "").strip().lower()
    reason = " ".join(str(payload.reason or "").split())[:200]
    if action == "mute":
        if int(payload.hours) <= 0:
            raise _error("duracion", "Indica una duracion positiva.", 422)
        target.muted_until = _utcnow() + dt.timedelta(hours=int(payload.hours))
        target.mute_reason = reason or "Sin motivo declarado"
    elif action == "unmute":
        target.muted_until = None
        target.mute_reason = ""
    elif action == "verify":
        target.is_verified = True
    elif action == "unverify":
        target.is_verified = False
    elif action == "moderator":
        target.is_moderator = True
    elif action == "unmoderator":
        target.is_moderator = False
    else:
        raise _error("accion_invalida", "Accion de moderacion no soportada.", 422)
    _audit(
        session,
        actor_id=None,
        operator_id=auth.operator_id,
        action=f"admin.user.{action}",
        target_type="user",
        target_id=target.id,
        detail=reason,
    )
    _notify(
        session,
        user_id=target.id,
        kind="moderacion",
        title="Actualizacion de tu cuenta",
        body=f"Moderacion aplico: {action}.",
        link="/v2/cuenta",
        dedupe_key=f"mod:{target.id}:{action}:{int(_utcnow().timestamp())}",
    )
    session.commit()
    return {"ok": True, "user": _self_user(target)}


@router.get("/admin/reports")
def admin_reports(
    status: str = Query("", max_length=16),
    auth: AdminAuth = Depends(admin_required),
    session: Session = Depends(get_session),
) -> dict:
    stmt = select(ContentReport)
    if status:
        stmt = stmt.where(ContentReport.status == status)
    rows = session.execute(
        stmt.order_by(ContentReport.created_at.desc()).limit(200)
    ).scalars().all()
    return {
        "items": [
            {
                "id": int(row.id),
                "target_type": row.target_type,
                "target_id": int(row.target_id),
                "reason": row.reason,
                "details": row.details or "",
                "status": row.status,
                "created_at": _iso(row.created_at),
                "reporter": _actor_card(session, row.reporter_id),
                "resolution": row.resolution or "",
            }
            for row in rows
        ]
    }


@router.post("/admin/reports/{report_id}/resolve")
def admin_resolve_report(
    report_id: int,
    payload: ResolveReportIn,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    report = session.get(ContentReport, int(report_id))
    if report is None:
        raise _error("no_existe", "Ese reporte no existe.", 404)
    status = str(payload.status or "resolved").lower()
    if status not in REPORT_STATUSES:
        raise _error("estado_invalido", "Estado de reporte no soportado.", 422)
    report.status = status
    report.resolution = " ".join(str(payload.resolution or "").split())[:280]
    report.resolved_at = _utcnow()
    _audit(
        session,
        actor_id=None,
        operator_id=auth.operator_id,
        action="admin.report.resolve",
        target_type="report",
        target_id=report.id,
        detail=report.resolution,
    )
    session.commit()
    return {"ok": True}


@router.get("/admin/rewards")
def admin_rewards(
    auth: AdminAuth = Depends(admin_required),
    session: Session = Depends(get_session),
) -> dict:
    _ensure_reward_catalog(session)
    rows = session.execute(select(RewardItem).order_by(RewardItem.id.asc())).scalars().all()
    return {"items": [_reward_card(row) for row in rows]}


@router.post("/admin/rewards", status_code=201)
def admin_create_reward(
    payload: RewardIn,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    key = "".join(ch for ch in str(payload.key or "").lower() if ch.isalnum() or ch in "-_")[:48]
    if not key:
        raise _error("clave_invalida", "La clave es obligatoria.", 422)
    if session.execute(select(RewardItem.id).where(RewardItem.key == key)).scalar_one_or_none() is not None:
        raise _error("duplicada", "Ya existe una recompensa con esa clave.", 409)
    item = RewardItem(
        key=key,
        name=_clean_text(payload.name, limit=80, label="El nombre"),
        description=" ".join(str(payload.description or "").split())[:280],
        cost_credits=max(0, int(payload.cost_credits)),
        kind=str(payload.kind or "badge")[:24],
        payload=str(payload.payload or "")[:120],
        stock=int(payload.stock),
        active=bool(payload.active),
    )
    session.add(item)
    _audit(
        session,
        actor_id=None,
        operator_id=auth.operator_id,
        action="admin.reward.create",
        target_type="reward",
        detail=key,
    )
    session.commit()
    return {"ok": True, "item": _reward_card(item)}


@router.patch("/admin/rewards/{item_id}")
def admin_update_reward(
    item_id: int,
    payload: RewardUpdate,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    item = session.get(RewardItem, int(item_id))
    if item is None:
        raise _error("no_existe", "Esa recompensa no existe.", 404)
    for field in ("name", "description", "kind", "payload", "active", "cost_credits", "stock"):
        value = getattr(payload, field)
        if value is not None:
            setattr(item, field, value)
    _audit(
        session,
        actor_id=None,
        operator_id=auth.operator_id,
        action="admin.reward.update",
        target_type="reward",
        target_id=item.id,
    )
    session.commit()
    return {"ok": True, "item": _reward_card(item)}


@router.get("/admin/tournaments")
def admin_tournaments(
    auth: AdminAuth = Depends(admin_required),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.execute(
        select(Tournament).order_by(Tournament.id.desc()).limit(100)
    ).scalars().all()
    return {"items": [_tournament_card(session, row, None) for row in rows]}


@router.post("/admin/tournaments", status_code=201)
def admin_create_tournament(
    payload: TournamentIn,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    slug = "".join(
        ch for ch in str(payload.slug or "").lower() if ch.isalnum() or ch == "-"
    )[:64]
    if not slug:
        raise _error("slug_invalido", "El slug es obligatorio.", 422)
    if payload.status not in TOURNAMENT_STATUSES:
        raise _error("estado_invalido", "Estado de torneo no soportado.", 422)
    if session.execute(
        select(Tournament.id).where(Tournament.slug == slug)
    ).scalar_one_or_none() is not None:
        raise _error("duplicado", "Ya existe un torneo con ese slug.", 409)
    tournament = Tournament(
        slug=slug,
        name=_clean_text(payload.name, limit=120, label="El nombre"),
        description=" ".join(str(payload.description or "").split())[:1000],
        mode=str(payload.mode or "squad")[:32],
        max_participants=max(1, int(payload.max_participants)),
        starts_at=_parse_dt(payload.starts_at),
        status=payload.status,
        created_by_id=None,
        created_at=_utcnow(),
    )
    session.add(tournament)
    _audit(
        session,
        actor_id=None,
        operator_id=auth.operator_id,
        action="admin.tournament.create",
        target_type="tournament",
        detail=slug,
    )
    session.commit()
    return {"ok": True, "tournament": _tournament_card(session, tournament, None)}


@router.patch("/admin/tournaments/{tournament_id}")
def admin_update_tournament(
    tournament_id: int,
    payload: TournamentUpdate,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    tournament = session.get(Tournament, int(tournament_id))
    if tournament is None:
        raise _error("no_existe", "Ese torneo no existe.", 404)
    if payload.name is not None:
        tournament.name = _clean_text(payload.name, limit=120, label="El nombre")
    if payload.description is not None:
        tournament.description = " ".join(payload.description.split())[:1000]
    if payload.mode is not None:
        tournament.mode = payload.mode[:32]
    if payload.max_participants is not None:
        tournament.max_participants = max(1, int(payload.max_participants))
    if payload.starts_at is not None:
        tournament.starts_at = _parse_dt(payload.starts_at)
    if payload.status is not None:
        if payload.status not in TOURNAMENT_STATUSES:
            raise _error("estado_invalido", "Estado de torneo no soportado.", 422)
        tournament.status = payload.status
    _audit(
        session,
        actor_id=None,
        operator_id=auth.operator_id,
        action="admin.tournament.update",
        target_type="tournament",
        target_id=tournament.id,
    )
    session.commit()
    return {"ok": True, "tournament": _tournament_card(session, tournament, None)}


@router.get("/admin/tickets")
def admin_tickets(
    status: str = Query("", max_length=16),
    auth: AdminAuth = Depends(admin_required),
    session: Session = Depends(get_session),
) -> dict:
    stmt = select(SupportTicket)
    if status:
        stmt = stmt.where(SupportTicket.status == status)
    rows = session.execute(
        stmt.order_by(SupportTicket.updated_at.desc()).limit(100)
    ).scalars().all()
    return {"items": [_ticket_card(session, row) for row in rows]}


@router.get("/admin/tickets/{ticket_id}")
def admin_ticket_detail(
    ticket_id: int,
    auth: AdminAuth = Depends(admin_required),
    session: Session = Depends(get_session),
) -> dict:
    ticket = session.get(SupportTicket, int(ticket_id))
    if ticket is None:
        raise _error("no_existe", "Ese ticket no existe.", 404)
    return {"ticket": _ticket_card(session, ticket, detail=True)}


@router.post("/admin/tickets/{ticket_id}/reply", status_code=201)
def admin_ticket_reply(
    ticket_id: int,
    payload: TicketMessageIn,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    ticket = session.get(SupportTicket, int(ticket_id))
    if ticket is None:
        raise _error("no_existe", "Ese ticket no existe.", 404)
    body = _clean_text(payload.body, limit=2000, label="La respuesta")
    session.add(
        SupportMessage(
            ticket_id=ticket.id,
            author_id=None,
            body=body,
            is_staff=True,
            created_at=_utcnow(),
        )
    )
    ticket.status = "pending"
    ticket.updated_at = _utcnow()
    _notify(
        session,
        user_id=ticket.user_id,
        kind="soporte",
        title="Respuesta de soporte",
        body=f"Tu ticket #{ticket.id} tiene una respuesta.",
        link="/v2/soporte",
        dedupe_key=f"ticket-reply:{ticket.id}:{int(_utcnow().timestamp())}",
    )
    _audit(
        session,
        actor_id=None,
        operator_id=auth.operator_id,
        action="admin.ticket.reply",
        target_type="ticket",
        target_id=ticket.id,
    )
    session.commit()
    return {"ok": True, "ticket": _ticket_card(session, ticket, detail=True)}


@router.patch("/admin/tickets/{ticket_id}")
def admin_ticket_status(
    ticket_id: int,
    payload: TicketStatusIn,
    auth: AdminAuth = Depends(admin_csrf),
    session: Session = Depends(get_session),
) -> dict:
    ticket = session.get(SupportTicket, int(ticket_id))
    if ticket is None:
        raise _error("no_existe", "Ese ticket no existe.", 404)
    status = str(payload.status or "").lower()
    if status not in TICKET_STATUSES:
        raise _error("estado_invalido", "Estado de ticket no soportado.", 422)
    ticket.status = status
    ticket.updated_at = _utcnow()
    _audit(
        session,
        actor_id=None,
        operator_id=auth.operator_id,
        action="admin.ticket.status",
        target_type="ticket",
        target_id=ticket.id,
        detail=status,
    )
    session.commit()
    return {"ok": True}


@router.get("/admin/audit")
def admin_audit(
    auth: AdminAuth = Depends(admin_required),
    session: Session = Depends(get_session),
) -> dict:
    rows = session.execute(
        select(PlatformAudit).order_by(PlatformAudit.id.desc()).limit(200)
    ).scalars().all()
    return {
        "items": [
            {
                "id": int(row.id),
                "actor_id": row.actor_id,
                "operator_id": row.operator_id,
                "action": row.action,
                "target_type": row.target_type,
                "target_id": row.target_id,
                "detail": row.detail,
                "created_at": _iso(row.created_at),
            }
            for row in rows
        ]
    }




# --- M120: biblioteca musical (Epidemic Sound, solo metadatos) --- #


@router.get("/music/status")
def music_status() -> dict:
    """Estado de la integracion. No expone credenciales ni valores parciales."""
    from .music import service as music_service

    return music_service.status()


def _music_error(exc: object) -> HTTPException:
    """Traduce errores del proveedor a respuestas estables, sin filtrar secretos."""
    from .music import service as music_service

    if isinstance(exc, music_service.MusicNotConfigured):
        return _error(
            "musica_no_configurada",
            "La biblioteca musical no esta configurada en este despliegue.",
            503,
        )
    if isinstance(exc, music_service.MusicUnauthorized):
        return _error(
            "musica_no_autorizada",
            "El proveedor musical rechazo la credencial configurada.",
            502,
        )
    if isinstance(exc, music_service.MusicRateLimited):
        retry_after = getattr(exc, "retry_after", None)
        seconds = int(max(1, retry_after)) if isinstance(retry_after, (int, float)) else 30
        error = _error(
            "musica_limite",
            f"El proveedor musical limito las solicitudes. Reintenta en {seconds} s.",
            429,
        )
        error.headers = {"Retry-After": str(seconds)}
        return error
    if isinstance(exc, music_service.MusicNotFound):
        return _error("no_encontrada", "La pista no existe en el catalogo.", 404)
    return _error(
        "musica_no_disponible",
        "No se pudo consultar la biblioteca musical.",
        502,
    )


@router.get("/music/search")
def music_search(
    request: Request,
    q: str = Query("", max_length=80),
    genre: str = Query("", max_length=40),
    mood: str = Query("", max_length=40),
    energy: str = Query("", max_length=40),
    tone: str = Query("", max_length=40),
    use: str = Query("", max_length=40),
    cursor: str = Query("", max_length=20),
    limit: int = Query(20, ge=1, le=30),
    session: Session = Depends(get_session),
) -> dict:
    """Busca pistas en el catalogo del proveedor, ya filtradas por licencia.

    La credencial vive en el backend: el navegador solo ve metadatos. Si la
    integracion no esta configurada, responde 503 con un codigo claro en vez de
    inventar resultados.
    """
    from .music import service as music_service

    auth = optional_user(request, session)
    if auth is None:
        raise _error("sin_sesion", "Inicia sesion para usar la biblioteca musical.", 401)
    _limit(request, "music", 60)
    try:
        page = music_service.search_page(
            q,
            limit=limit,
            cursor=cursor,
            genre=genre,
            mood=mood,
            energy=energy,
            tone=tone,
            use=use,
        )
    except music_service.MusicError as exc:
        raise _music_error(exc) from None
    return {
        "query": q,
        "provider": page["provider"],
        "tracks": page["tracks"],
        "cursor": page["cursor"],
        "more": page["more"],
        "total": page["total"],
        "filtered_out": page["filtered_out"],
        "preview_playback": any(track.get("preview_available") for track in page["tracks"]),
    }


@router.get("/music/filters")
def music_filters(
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    """Categorias y facetas reales del catalogo (no una lista inventada)."""
    from .music import service as music_service

    auth = optional_user(request, session)
    if auth is None:
        raise _error("sin_sesion", "Inicia sesion para usar la biblioteca musical.", 401)
    _limit(request, "music", 60)
    try:
        return music_service.filters()
    except music_service.MusicError as exc:
        raise _music_error(exc) from None


@router.get("/music/tracks/{track_id}")
def music_track(
    track_id: str,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    """Detalle de una pista con su licencia y atribucion."""
    from .music import service as music_service

    auth = optional_user(request, session)
    if auth is None:
        raise _error("sin_sesion", "Inicia sesion para usar la biblioteca musical.", 401)
    _limit(request, "music", 60)
    try:
        track = music_service.track_detail(track_id)
    except music_service.MusicError as exc:
        raise _music_error(exc) from None
    if track is None:
        raise _error("no_encontrada", "La pista no existe en el catalogo.", 404)
    return {"track": track}


@router.get("/music/tracks/{track_id}/similar")
def music_track_similar(
    track_id: str,
    request: Request,
    limit: int = Query(20, ge=1, le=30),
    cursor: str = Query("", max_length=20),
    session: Session = Depends(get_session),
) -> dict:
    """Pistas parecidas, con el mismo filtro de licencia."""
    from .music import service as music_service

    auth = optional_user(request, session)
    if auth is None:
        raise _error("sin_sesion", "Inicia sesion para usar la biblioteca musical.", 401)
    _limit(request, "music", 60)
    try:
        return music_service.similar(track_id, limit=limit, cursor=cursor)
    except music_service.MusicError as exc:
        raise _music_error(exc) from None


@router.get("/music/genres")
def music_genres(
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    from .music import service as music_service

    auth = optional_user(request, session)
    if auth is None:
        raise _error("sin_sesion", "Inicia sesion para usar la biblioteca musical.", 401)
    _limit(request, "music", 60)
    try:
        return {"genres": music_service.genres()}
    except music_service.MusicError as exc:
        raise _music_error(exc) from None


# --- M123: derechos de autor sobre video propio --------------------------- #


class CopyrightClaimIn(BaseModel):
    target_type: str = "post"
    target_id: int = 0
    claimant_name: str = ""
    claimant_contact: str = ""
    reason: str = ""
    good_faith: bool = False


class ClaimResolutionIn(BaseModel):
    action: str = ""
    note: str = ""


@router.get("/copyright/policy")
def copyright_policy() -> dict:
    """Politica publica: texto de la declaracion, tope de video y vias de reclamacion."""
    from . import video_rights

    return video_rights.policy()


@router.post("/copyright/claims", status_code=201)
def create_copyright_claim(
    payload: CopyrightClaimIn,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    """Presenta una reclamacion. No retira nada por si sola: la revisa una persona."""
    from . import video_rights

    _limit(request, "claim", 10)
    try:
        claim = video_rights.file_claim(
            session,
            target_type=payload.target_type,
            target_id=payload.target_id,
            claimant_name=payload.claimant_name,
            claimant_contact=payload.claimant_contact,
            reason=payload.reason,
            good_faith=payload.good_faith,
        )
    except video_rights.RightsError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, exc.status) from None
    session.commit()
    return {"ok": True, "claim": video_rights.claim_dict(claim)}


@router.get("/admin/copyright/claims")
def admin_copyright_claims(
    status: str = Query("", max_length=24),
    limit: int = Query(50, ge=1, le=100),
    auth: AdminAuth = Depends(admin_required),
    session: Session = Depends(get_session),
) -> dict:
    from . import video_rights

    return {"claims": video_rights.claims_for(session, status=status, limit=limit)}


@router.post("/admin/copyright/claims/{claim_id}/resolve")
def admin_resolve_claim(
    claim_id: int,
    payload: ClaimResolutionIn,
    auth: AdminAuth = Depends(admin_required),
    session: Session = Depends(get_session),
) -> dict:
    """Desestima, silencia, restringe o retira. Cada decision queda registrada."""
    from . import video_rights

    try:
        claim = video_rights.resolve_claim(
            session,
            claim_id=claim_id,
            action=payload.action,
            actor_id=getattr(auth, "user_id", None) or getattr(getattr(auth, "user", None), "id", None),
            note=payload.note,
        )
    except video_rights.RightsError as exc:
        session.rollback()
        raise _error(exc.code, exc.message, exc.status) from None
    _audit(
        session,
        actor_id=getattr(auth, "user_id", None),
        action=f"copyright.{payload.action}",
        target_type="claim",
        target_id=claim_id,
    )
    session.commit()
    return {"ok": True, "claim": claim}
