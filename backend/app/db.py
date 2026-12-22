"""Persistence layer (SQLAlchemy 2.x).

Deliberately stores no player credentials of any kind. The only identifier kept
is the numeric UID, which is public in-game data. Every state transition is
also appended to ``AuditEvent`` so history cannot be silently rewritten.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
from typing import Iterator

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)

from .config import settings

logger = logging.getLogger(__name__)


class UnsupportedDatabaseError(RuntimeError):
    """A DSN this project does not implement was configured.

    Raised at engine-build time so a misconfigured ``LIKES999_DATABASE_URL``
    fails with a sentence an operator can act on, instead of a driver import
    error from inside SQLAlchemy.
    """


#: Name of the partial unique index that makes ``idempotency_key`` authoritative
#: at the database level. Kept in a constant so the model, the migration and the
#: tests all agree on one spelling.
IDEMPOTENCY_INDEX_NAME = "uq_requests_idempotency_key"

#: How long a blocked writer waits for a lock before SQLite gives up, in ms.
SQLITE_BUSY_TIMEOUT_MS = 5000


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Base(DeclarativeBase):
    pass


class LikeRequest(Base):
    __tablename__ = "like_requests"

    id: Mapped[int] = mapped_column(primary_key=True)

    uid: Mapped[str] = mapped_column(String(32), index=True)
    region: Mapped[str] = mapped_column(String(8), index=True)

    status: Mapped[str] = mapped_column(String(24), index=True)
    provider: Mapped[str] = mapped_column(String(64))
    provider_version: Mapped[str] = mapped_column(String(32), default="")
    source: Mapped[str] = mapped_column(String(24), default="api_client")

    requested_amount: Mapped[int] = mapped_column(Integer, default=0)
    likes_before: Mapped[int | None] = mapped_column(Integer, nullable=True)
    likes_after: Mapped[int | None] = mapped_column(Integer, nullable=True)
    likes_added: Mapped[int | None] = mapped_column(Integer, nullable=True)

    provider_outcome: Mapped[str] = mapped_column(String(24), default="")
    verification_outcome: Mapped[str] = mapped_column(String(24), default="")
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    #: The provider's own identifier for the operation, when it returns one.
    #: Lets a support ticket or a status query refer to the *same* operation
    #: instead of a re-sent one. Empty when the provider gave none.
    provider_request_id: Mapped[str] = mapped_column(String(64), default="")
    #: The amount the provider *claims* it delivered. A claim, never a
    #: measurement: it is stored for audit and for the "provider says X, we
    #: measured Y" comparison, and never moves a request to ``confirmado``.
    reported_likes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: Strength of the dispatch evidence (see ``app.evidence.EvidenceKind``):
    #: ``none`` / ``caller_claim`` / ``provider_ack`` / ``signed``. Stored so the
    #: UI can say *why* a result is or is not confirmed, instead of guessing.
    evidence_kind: Mapped[str] = mapped_column(String(24), default="none")
    #: Where the data came from: ``sample`` / ``cache`` / ``sandbox`` / ``real``.
    #: Stored per request so a simulated run can never be read as a real one.
    provenance: Mapped[str] = mapped_column(String(16), default="")

    error_code: Mapped[str] = mapped_column(String(64), default="")
    error_message: Mapped[str] = mapped_column(Text, default="")

    #: Raw provider payload with secrets redacted before storage.
    response_excerpt: Mapped[str] = mapped_column(Text, default="")

    client_ip: Mapped[str] = mapped_column(String(64), default="")
    #: Caller-supplied idempotency key. Scope is *global* across all requests:
    #: a key identifies one operation, whoever sends it. An empty string means
    #: "no key supplied" and is explicitly excluded from the uniqueness
    #: constraint below, because there can be many keyless requests.
    idempotency_key: Mapped[str] = mapped_column(String(64), default="", index=True)

    #: Name of the authenticated API client that created this request. Lets us
    #: attribute traffic without storing the client's key.
    actor: Mapped[str] = mapped_column(String(64), default="")

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    events: Mapped[list["AuditEvent"]] = relationship(
        back_populates="request", cascade="all, delete-orphan", order_by="AuditEvent.id"
    )

    __table_args__ = (
        Index("ix_requests_uid_region_created", "uid", "region", "created_at"),
        # Uniqueness of the idempotency key lives in the database, not in a
        # process lock, so it holds across connections *and* across workers.
        # The index is partial: rows with an empty key are keyless requests and
        # must not collide with each other. SQLite and PostgreSQL both support
        # partial indexes with this exact predicate.
        Index(
            IDEMPOTENCY_INDEX_NAME,
            "idempotency_key",
            unique=True,
            sqlite_where=text("idempotency_key != ''"),
            postgresql_where=text("idempotency_key != ''"),
        ),
    )

    @property
    def is_confirmed(self) -> bool:
        """True only when verified evidence exists. Never inferred from outcome."""
        return (
            self.status == "confirmado"
            and self.likes_before is not None
            and self.likes_after is not None
            and self.likes_after > self.likes_before
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "uid": self.uid,
            "region": self.region,
            "status": self.status,
            "provider": self.provider,
            "provider_version": self.provider_version,
            "source": self.source,
            "requested_amount": self.requested_amount,
            "likes_before": self.likes_before,
            "likes_after": self.likes_after,
            "likes_added": self.likes_added,
            "provider_outcome": self.provider_outcome,
            "verification_outcome": self.verification_outcome,
            "provider_request_id": self.provider_request_id,
            "reported_likes": self.reported_likes,
            "evidence_kind": self.evidence_kind,
            "provenance": self.provenance,
            "http_status": self.http_status,
            "latency_ms": self.latency_ms,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "response_excerpt": self.response_excerpt,
            "actor": self.actor,
            "is_confirmed": self.is_confirmed,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ApiClient(Base):
    """An authenticated API consumer.

    Only the HMAC digest of the key is stored (``key_hash``); the plaintext
    secret is shown exactly once at creation time and never persisted.

    M65 extends this row into a **commercial license**: a plan tier, a daily
    quota, the credits reserved so far today, and an explicit UTC expiry. The
    daily counter is named ``likes_reserved_today`` on purpose: it counts
    *quota consumed by an accepted order*, never confirmed likes. The simulated
    engine confirms nothing, so a single counter must not be read as
    "likes delivered".
    """

    __tablename__ = "api_clients"

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(16), default="operator")

    #: Public, non-secret identifier embedded in the key prefix (``k999_<prefix>``).
    key_prefix: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    #: HMAC-SHA256(pepper, secret) hex digest. Never the secret itself.
    key_hash: Mapped[str] = mapped_column(String(64), index=True)

    active: Mapped[bool] = mapped_column(default=True)

    # --- M65: license ----------------------------------------------------- #
    #: Commercial plan. Empty means "use the configured policy default".
    plan_tier: Mapped[str] = mapped_column(String(32), default="")
    #: License state: ``active`` / ``suspended`` / ``revoked``. ``expired`` is
    #: derived from ``expires_at``, never stored, so it cannot drift.
    license_status: Mapped[str] = mapped_column(String(16), default="active")
    #: Maximum credits usable per UTC day. 0 means "use the policy default".
    daily_limit: Mapped[int] = mapped_column(Integer, default=0)
    #: Credits reserved by accepted orders during ``quota_day``. Not confirmed likes.
    likes_reserved_today: Mapped[int] = mapped_column(Integer, default=0)
    #: UTC date (``YYYY-MM-DD``) the counter above belongs to.
    quota_day: Mapped[str] = mapped_column(String(10), default="")
    #: UTC instant the license stops being valid. Null means "no expiry set".
    expires_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )
    last_used_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # --- Portal API Reventa (M115) --------------------------------------- #
    #: Cuenta web propietaria de esta licencia mayorista. ``NULL`` para las
    #: claves administrativas o de API creadas antes de existir el portal.
    owner_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, index=True
    )
    #: Instante en que el titular recibio una clave visible. ``NULL`` en una
    #: licencia aprovisionada pero aun sin clave emitida al usuario. La clave
    #: en claro nunca se guarda; este campo solo distingue "sin emitir" de
    #: "emitida y solo conocida por su titular".
    key_issued_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Integrity for freshly created databases. Existing databases keep working
    # (``create_all`` never alters a table) and are enforced in
    # ``app.licenses`` instead; that gap is documented, not hidden.
    __table_args__ = (
        CheckConstraint("daily_limit >= 0", name="ck_api_clients_daily_limit_non_negative"),
        CheckConstraint(
            "likes_reserved_today >= 0", name="ck_api_clients_reserved_non_negative"
        ),
    )

    def to_dict(self) -> dict:
        """Serialize without ever exposing ``key_hash`` or any secret."""
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role,
            "key_prefix": self.key_prefix,
            "active": self.active,
            "plan_tier": self.plan_tier,
            "license_status": self.license_status,
            "daily_limit": self.daily_limit,
            #: Quota consumed by accepted orders today. NOT confirmed likes.
            "likes_reserved_today": self.likes_reserved_today,
            "quota_day": self.quota_day,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "last_used_at": self.last_used_at.isoformat() if self.last_used_at else None,
            "revoked_at": self.revoked_at.isoformat() if self.revoked_at else None,
            "owner_user_id": self.owner_user_id,
            "key_issued_at": self.key_issued_at.isoformat() if self.key_issued_at else None,
        }


class User(Base):
    """Cuenta de usuario final de la web (M86).

    Credenciales minimas: email + hash PBKDF2-SHA256 de la contrasena. Nunca se
    guarda la contrasena. ``credits_balance`` es el saldo de la economia de
    creditos: se otorga un bono de bienvenida de 20 y se gasta en envios.

    ``welcome_bonus_granted`` existe para que el bono sea **idempotente**: un
    reintento del registro (o un doble POST) no puede acreditar 40 en vez de 20.
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    #: ``pbkdf2_sha256$rounds$salt$hash``. Nunca la contrasena en claro.
    password_hash: Mapped[str] = mapped_column(String(255), default="")

    #: Saldo de creditos. No puede ser negativo (ver CHECK abajo).
    credits_balance: Mapped[int] = mapped_column(Integer, default=0)
    #: Bono de bienvenida ya entregado. Garantiza que solo se acredita una vez.
    welcome_bonus_granted: Mapped[bool] = mapped_column(default=False)

    # --- Envios gratuitos: cooldown de 1 h y tope diario --- #
    #: UTC del ultimo envio aceptado. Base del cooldown de 1 hora.
    last_send_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    #: Envios aceptados durante ``send_day``.
    sends_today: Mapped[int] = mapped_column(Integer, default=0)
    #: UTC date (``YYYY-MM-DD``) al que pertenece ``sends_today``.
    send_day: Mapped[str] = mapped_column(String(10), default="")

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )
    last_login_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    #: Clave del avatar elegido (ver ``app.profile_page.AVATARS``). Vacio = el
    #: primero de la coleccion. Es una clave, no una ruta: no se guarda ningun
    #: fichero subido ni dato de imagen, solo el nombre de un dibujo del tema.
    avatar: Mapped[str] = mapped_column(String(255), default="")
    #: Identidad declarada en el alta. ``display_name`` es el nombre publico que
    #: el jugador quiere que se vea; si lo deja vacio se usa el de pila. No son
    #: credenciales ni se usan para autenticar: solo para saludar y firmar.
    first_name: Mapped[str] = mapped_column(String(60), default="")
    last_name: Mapped[str] = mapped_column(String(60), default="")
    display_name: Mapped[str] = mapped_column(String(60), default="")
    #: Descripcion corta del perfil. Vacia = se muestra la de fabrica, que el
    #: usuario puede sustituir cuando quiera desde su propio panel.
    bio: Mapped[str] = mapped_column(String(280), default="")
    #: Clave de la portada elegida (ver ``app.profile_page.COVERS``). Vacio = la
    #: primera del catalogo. Igual que ``avatar``: es una clave del tema, no una
    #: imagen subida, asi que no se guarda ningun fichero del usuario.
    cover: Mapped[str] = mapped_column(String(255), default="")
    #: Ficha de jugador que el usuario rellena a mano: pais, estilo, modo,
    #: escuadra y UID declarado. Son datos de presentacion, nunca la consulta
    #: real a la fuente. Vacio = el campo no se muestra en el perfil.
    country: Mapped[str] = mapped_column(String(2), default="")
    play_style: Mapped[str] = mapped_column(String(16), default="")
    main_mode: Mapped[str] = mapped_column(String(12), default="")
    squad: Mapped[str] = mapped_column(String(40), default="")
    game_uid: Mapped[str] = mapped_column(String(12), default="")
    #: Clave del marco de avatar elegido (ver ``app.profile_page.FRAMES``).
    #: Vacio = sin marco. Como ``avatar``: es una clave de una coleccion cerrada,
    #: no una imagen subida ni un dato de negocio.
    frame: Mapped[str] = mapped_column(String(32), default="")

    # --- M131: identidad publica editable --- #
    #: ``@`` visible, independiente del correo. Se guarda en minusculas y es
    #: unico entre las cuentas que ya lo tienen (indice parcial: las vacias no
    #: compiten). Vacio = cuenta antigua a la que aun no se le asigno.
    handle: Mapped[str] = mapped_column(String(24), default="")
    #: UTC del ultimo cambio manual del ``@``. ``NULL`` = nunca lo cambio; la
    #: primera eleccion es libre y a partir de ahi rige la espera de 30 dias.
    handle_updated_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # --- M94: referidos --- #
    #: Codigo de referido propio, unico. Se deriva del id de forma determinista
    #: y se guarda para poder buscarlo con un indice. Vacio = aun no asignado
    #: (se rellena al primer ingreso, no en el alta, para no bloquear el registro).
    referral_code: Mapped[str] = mapped_column(String(16), default="", index=True)
    #: Quien invito a esta cuenta. ``NULL`` = se registro sin codigo.
    referred_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, index=True
    )
    #: La comision al referente ya se pago. Evita que un reintento pague dos
    #: veces: la primera interaccion real del invitado solo acredita una vez.
    referral_credited: Mapped[bool] = mapped_column(default=False)
    #: ``True`` cuando el invitado ya hizo su primera interaccion (reaccionar,
    #: comentar, publicar o enviar). El bono de bienvenida del invitado no
    #: depende de esto; la comision del referente, si.
    referral_activated: Mapped[bool] = mapped_column(default=False)

    # --- M94: pase de clips --- #
    #: UTC hasta el que esta cuenta tiene el pase de clips (sin tope diario).
    #: Lo concede ganar la semana de clips. ``None`` = sin pase.
    clip_pass_until: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # --- M94: anti-fraude de referidos --- #
    #: Huella de dispositivo declarada por el cliente (una cabecera opaca, no un
    #: dato biometrico). Sirve para no acreditar dos cuentas desde el mismo
    #: dispositivo. Vacio = el cliente no la mando; entonces no se aplica.
    device_fingerprint: Mapped[str] = mapped_column(String(64), default="", index=True)

    #: IP de origen de la ultima alta de esta cuenta. Sirve al tope antifraude
    #: de registros por IP y dia. No es un dato de perfil ni se muestra nunca;
    #: se guarda para poder contar altas recientes por host.
    signup_ip: Mapped[str] = mapped_column(String(64), default="", index=True)

    #: Cuenta oficial verificada. Solo se activa por un operador (panel de
    #: administracion), nunca por el propio usuario: una insignia que el
    #: usuario pudiera concederse no significaria nada. Por defecto en falso.
    is_verified: Mapped[bool] = mapped_column(default=False, index=True)

    #: Identificador estable de Google (``sub``) cuando la cuenta se creo o se
    #: vinculo con "Entrar con Google" (M101). Es la clave con la que se
    #: reconoce a la persona en cada acceso: el email de Google puede cambiar,
    #: el ``sub`` no. Vacio = cuenta solo con contrasena. Indexado y unico en
    #: la practica: el alta comprueba colision antes de escribir.
    google_sub: Mapped[str] = mapped_column(String(64), default="", index=True)
    #: M105: permiso de moderacion. Lo concede otro moderador o el operador;
    #: nunca se autoconcede, y nace en falso para toda cuenta existente.
    is_moderator: Mapped[bool] = mapped_column(default=False, index=True)
    #: M105: fin del silencio, en UTC. ``NULL`` = la cuenta puede publicar. Un
    #: silencio vencido deja de contar sin que nadie tenga que borrar la fila.
    muted_until: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    #: M105: motivo declarado del silencio, para que la sancion sea explicable.
    mute_reason: Mapped[str] = mapped_column(String(200), default="")

    #: Perfil privado. Oculta la ficha del jugador en las superficies publicas
    #: (``/consulta``). No es una promesa de cifrado: los datos siguen en la
    #: base, solo dejan de pintarse para terceros.
    is_private: Mapped[bool] = mapped_column(default=False)

    #: Contadores de la capa social. Se mantienen como columnas enteras y no
    #: como ``COUNT(*)`` por peticion: la cabecera de perfil los pinta en cada
    #: carga y un recuento por consulta convertiria una vista en N+1. Nacen en
    #: cero y solo los mueve una accion real del usuario (seguir, publicar).
    followers_count: Mapped[int] = mapped_column(Integer, default=0)
    following_count: Mapped[int] = mapped_column(Integer, default=0)
    likes_received_count: Mapped[int] = mapped_column(Integer, default=0)

    #: UTC de la ultima vez que el usuario abrio el centro de notificaciones.
    #: Es una marca de tiempo y no un ``flag`` por alerta: las alertas se derivan
    #: de filas ajenas (un follow, un comentario), y marcarlas una a una seria
    #: escribir en el registro de otra persona.
    notifications_seen_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    #: UTC de la ultima senal de actividad de la cuenta. La presencia no se
    #: guarda como booleano: se deriva de esta marca con una ventana corta.
    last_seen_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        CheckConstraint("credits_balance >= 0", name="ck_users_credits_non_negative"),
        CheckConstraint("sends_today >= 0", name="ck_users_sends_non_negative"),
        CheckConstraint("followers_count >= 0", name="ck_users_followers_non_negative"),
        CheckConstraint("following_count >= 0", name="ck_users_following_non_negative"),
        CheckConstraint(
            "likes_received_count >= 0", name="ck_users_likes_received_non_negative"
        ),
        Index(
            "uq_users_referral_code",
            "referral_code",
            unique=True,
            sqlite_where=text("referral_code <> ''"),
            postgresql_where=text("referral_code <> ''"),
        ),
        Index(
            "uq_users_handle",
            "handle",
            unique=True,
            sqlite_where=text("handle <> ''"),
            postgresql_where=text("handle <> ''"),
        ),
    )

    def to_dict(self) -> dict:
        """Serializa sin exponer nunca el hash de la contrasena."""
        from .accounts import visible_frame

        return {
            "id": self.id,
            "email": self.email,
            "credits_balance": int(self.credits_balance or 0),
            "sends_today": int(self.sends_today or 0),
            "send_day": self.send_day or "",
            "last_send_at": self.last_send_at.isoformat() if self.last_send_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_login_at": self.last_login_at.isoformat() if self.last_login_at else None,
            "last_seen_at": self.last_seen_at.isoformat() if self.last_seen_at else None,
            "avatar": self.avatar or "",
            "first_name": self.first_name or "",
            "last_name": self.last_name or "",
            "display_name": self.display_name or "",
            "bio": self.bio or "",
            "cover": self.cover or "",
            "country": self.country or "",
            "play_style": self.play_style or "",
            "main_mode": self.main_mode or "",
            "squad": self.squad or "",
            "game_uid": self.game_uid or "",
            "frame": visible_frame(self.frame or "", bool(self.is_verified)),
            "handle": self.handle or "",
            "handle_updated_at": (
                self.handle_updated_at.isoformat() if self.handle_updated_at else None
            ),
            "is_verified": bool(self.is_verified),
            "is_moderator": bool(self.is_moderator),
            "muted_until": self.muted_until.isoformat() if self.muted_until else None,
            "mute_reason": self.mute_reason or "",
            "is_private": bool(self.is_private),
            "followers_count": int(self.followers_count or 0),
            "following_count": int(self.following_count or 0),
            "likes_received_count": int(self.likes_received_count or 0),
        }


class PasswordResetChallenge(Base):
    """Solicitud de recuperación de contraseña por correo.

    Nunca guarda el código ni el token en claro:

    * ``code_hash`` es HMAC-SHA256(pepper, ``public_id:code``). Un volcado de
      SQLite sin el pepper no permite probar los 10^6 códigos offline.
    * ``token_hash`` es SHA-256 del token de alta entropía emitido tras verificar
      el código; se consume una sola vez.

    ``consumed_at`` invalida tanto un código reemplazado como un token ya usado.
    La tabla se limpia por retención en ``app.password_reset``.
    """

    __tablename__ = "password_reset_challenges"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    #: Identificador aleatorio que entra en el HMAC; no se envía al cliente.
    public_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    token_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    token_expires_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    consumed_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    last_sent_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    send_count: Mapped[int] = mapped_column(Integer, default=0)

    __table_args__ = (
        CheckConstraint("attempts >= 0", name="ck_password_reset_attempts_non_negative"),
        CheckConstraint("send_count >= 0", name="ck_password_reset_sends_non_negative"),
    )


class SocialPost(Base):
    """Publicacion del feed social de la portada (M89).

    Contenido que el propio usuario publica en su perfil: texto corto y, si
    quiere, un UID de Free Fire al que se refiere. No es una promesa de envio
    ni un comprobante: es lo que la persona escribio, y se muestra como tal.

    El autor puede borrar su propia publicacion (``deleted_at``), que se marca
    en vez de borrarse para que la moderacion siga siendo auditable. ``body``
    se guarda ya recortado y sin saltos de linea, y se escapa al pintarlo.
    """

    __tablename__ = "social_posts"

    id: Mapped[int] = mapped_column(primary_key=True)
    #: Autor. ``SET NULL`` no aplica en SQLite sin reconstruir la tabla, asi que
    #: el borrado de cuenta se resuelve en la capa de servicio; la FK deja el
    #: vinculo explicito y el ``index`` hace barato el feed por autor.
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    #: Texto de la publicacion, ya normalizado. Nunca HTML: se escapa al pintar.
    body: Mapped[str] = mapped_column(String(500), default="")
    #: UID de Free Fire al que alude la publicacion, si lo hay. Solo numeros.
    game_uid: Mapped[str] = mapped_column(String(32), default="")
    #: Region declarada por el autor. Vacia = no la indico.
    region: Mapped[str] = mapped_column(String(8), default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    #: Marcada cuando el autor la retira. El feed filtra ``IS NULL``.
    deleted_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    #: Likes que esta publicacion certifica haber entregado, si nace de una
    #: orden. ``None`` cuando es una publicacion de texto libre: la vista debe
    #: distinguir "cero likes" de "no habla de likes".
    likes_added: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: Total acumulado que el autor declara. Solo lo mueve un incremento real.
    current_likes: Mapped[int] = mapped_column(Integer, default=0)
    #: Icono de rango al que alude la publicacion, si lo hay.
    rank_icon_url: Mapped[str] = mapped_column(String(255), default="")
    #: Publicacion de la propia plataforma. Lo pinta la vista con el sello
    #: corporativo; nunca lo activa el autor desde el formulario.
    is_official: Mapped[bool] = mapped_column(default=False, index=True)
    #: Permiso por publicacion para aparecer en el feed publico. Nace en falso:
    #: publicar en tu panel no equivale a difundirlo a todo el sitio.
    allow_feed_publish: Mapped[bool] = mapped_column(default=False)
    #: Audiencia declarada de la publicacion. ``public`` es el unico valor que
    #: usa el composer hoy; ``private`` queda reservado para "solo amigos" y la
    #: vista lo muestra con candado sin inventar una audiencia distinta.
    visibility: Mapped[str] = mapped_column(String(12), default="public")

    # --- M123: derechos de autor sobre video propio --- #
    #: Momento en que el autor declaro tener autorizacion para el video y su
    #: musica. ``None`` = no lo declaro (solo valido para contenido sin video).
    rights_declared_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    #: Silenciado por moderacion tras una reclamacion. No se borra el video.
    audio_muted: Mapped[bool] = mapped_column(default=False)
    #: Restringido por moderacion (visible solo para el autor y moderacion).
    restricted: Mapped[bool] = mapped_column(default=False)

    # --- M94: media y clips --- #
    #: URL de la imagen adjunta (``/static/uploads/...``). Vacia = sin imagen.
    #: El feed la pinta a sangre (full-bleed) para separar visualmente los posts.
    media_url: Mapped[str] = mapped_column(String(255), default="")
    #: URL del clip de video corto (``/static/uploads/...``). Vacia = sin clip.
    clip_url: Mapped[str] = mapped_column(String(255), default="")
    #: Duracion declarada del clip en segundos. Solo se aceptan clips cortos
    #: (``CLIP_MAX_SECONDS``); el valor se guarda para poder auditarlo.
    clip_seconds: Mapped[int] = mapped_column(Integer, default=0)
    #: Marca del clip, con su mini-portada. Vacio = sin miniatura.
    clip_poster_url: Mapped[str] = mapped_column(String(255), default="")
    #: Semana ISO (``YYYY-Www``) a la que pertenece la publicacion para el
    #: concurso de clips. Vacia = no participa. El reseteo semanal no borra
    #: nada: la semana nueva empieza con la columna vacia para todos.
    clip_week: Mapped[str] = mapped_column(String(8), default="", index=True)
    #: Ganador de su semana de clips. Lo marca el cierre semanal, una sola vez.
    clip_winner: Mapped[bool] = mapped_column(default=False, index=True)
    #: Reproducciones contadas de forma unica por visitante. Se incrementa con
    #: la fila de ``post_views``; nunca lo escribe el cliente.
    view_count: Mapped[int] = mapped_column(Integer, default=0)

    # --- M105: moderacion --- #
    #: Archivo por moderacion: la publicacion sigue existiendo (y siendo
    #: auditable) pero deja de pintarse en el feed. Se distingue de
    #: ``deleted_at``, que es el autor retirando lo suyo: aqui manda un
    #: moderador, y el motivo queda en ``archived_reason``.
    archived_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    #: Quien archivo la publicacion, para poder rendir cuentas.
    archived_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    #: Motivo declarado del archivado. Vacio = archivada sin motivo escrito.
    archived_reason: Mapped[str] = mapped_column(String(200), default="")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "body": self.body or "",
            "game_uid": self.game_uid or "",
            "region": self.region or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "likes_added": None if self.likes_added is None else int(self.likes_added),
            "current_likes": int(self.current_likes or 0),
            "rank_icon_url": self.rank_icon_url or "",
            "is_official": bool(self.is_official),
            "allow_feed_publish": bool(self.allow_feed_publish),
            "visibility": self.visibility or "public",
            "media_url": self.media_url or "",
            "clip_url": self.clip_url or "",
            "clip_seconds": int(self.clip_seconds or 0),
            "clip_poster_url": self.clip_poster_url or "",
            "clip_week": self.clip_week or "",
            "clip_winner": bool(self.clip_winner),
            "views": int(self.view_count or 0),
            "rights_declared_at": (
                self.rights_declared_at.isoformat() if self.rights_declared_at else None
            ),
            "audio_muted": bool(self.audio_muted),
            "restricted": bool(self.restricted),
            "archived_at": self.archived_at.isoformat() if self.archived_at else None,
            "archived_by_id": self.archived_by_id,
            "archived_reason": self.archived_reason or "",
        }


class PostMedia(Base):
    """Una pieza multimedia de una publicacion (M120).

    Las publicaciones antiguas guardan su imagen en ``social_posts.media_url``;
    esta tabla es aditiva, de modo que el feed puede leer las dos formas sin
    migrar ni reescribir filas. ``position`` fija el orden de presentacion y
    ``position == 0`` es la portada, que es la que se copia a ``media_url`` para
    los consumidores que aun no conocen la lista.
    """

    __tablename__ = "post_media"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("social_posts.id"), index=True)
    #: Ruta interna (``/static/uploads/...``). Nunca una URL externa.
    url: Mapped[str] = mapped_column(String(255), default="")
    #: ``image`` o ``video``. El feed elige el reproductor segun este campo.
    kind: Mapped[str] = mapped_column(String(16), default="image")
    #: Orden estable dentro de la publicacion. 0 = portada.
    position: Mapped[int] = mapped_column(Integer, default=0)
    #: Dimensiones reales en pixeles. Nulas en filas antiguas: el feed las
    #: mide al cargar en vez de inventar una proporcion.
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: Blurhash calculado en el navegador al subir la foto. Vacio = sin previo.
    blurhash: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    __table_args__ = (
        Index("uq_post_media_position", "post_id", "position", unique=True),
    )


class CommandPost(Base):
    """Ficha de una publicacion de comandos (ADB, Brevent, SetEdit o preset).

    La publicacion sigue viviendo en ``social_posts`` para reutilizar feed,
    reacciones, comentarios, privacidad y moderacion. Esta tabla solo guarda lo
    que no tiene sentido en un post normal. Un comando unico y un pack usan la
    misma fila: el numero de entradas es lo que cambia.
    """

    __tablename__ = "command_posts"

    post_id: Mapped[int] = mapped_column(
        ForeignKey("social_posts.id"), primary_key=True
    )
    category: Mapped[str] = mapped_column(String(16), default="other", index=True)
    format: Mapped[str] = mapped_column(String(16), default="shell")
    risk: Mapped[str] = mapped_column(String(12), default="advanced", index=True)
    requirements: Mapped[str] = mapped_column(String(120), default="")
    summary: Mapped[str] = mapped_column(String(300), default="")
    revert_text: Mapped[str] = mapped_column(Text, default="")
    tested_on: Mapped[str] = mapped_column(String(120), default="")
    android_min: Mapped[str] = mapped_column(String(16), default="")
    android_max: Mapped[str] = mapped_column(String(16), default="")
    source_url: Mapped[str] = mapped_column(String(255), default="")
    copy_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class CommandEntry(Base):
    """Una linea copiable de una publicacion de comandos."""

    __tablename__ = "command_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(
        ForeignKey("social_posts.id"), index=True
    )
    label: Mapped[str] = mapped_column(String(80), default="")
    text: Mapped[str] = mapped_column(Text, default="")
    note: Mapped[str] = mapped_column(String(200), default="")
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    __table_args__ = (
        Index("uq_command_entries_position", "post_id", "position", unique=True),
    )


class PostMusic(Base):
    """Uso musical declarado por una publicacion (M120).

    Se guarda el identificador del proveedor y la ventana elegida para poder
    rendir cuentas de la licencia. ``license_status`` solo pasa a
    ``catalog_verified`` cuando el backend confirmo la pista contra el catalogo;
    no se marca como autorizada por el simple hecho de que el cliente la envie.
    """

    __tablename__ = "post_music"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(
        ForeignKey("social_posts.id"), index=True, unique=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(32), default="epidemic_sound")
    track_id: Mapped[str] = mapped_column(String(64), default="")
    title: Mapped[str] = mapped_column(String(200), default="")
    artists: Mapped[str] = mapped_column(String(200), default="")
    start_seconds: Mapped[int] = mapped_column(Integer, default=0)
    end_seconds: Mapped[int] = mapped_column(Integer, default=0)
    #: ``catalog_verified`` (el backend encontro la pista) o ``unverified``.
    license_status: Mapped[str] = mapped_column(String(24), default="unverified")
    #: ``preview_only`` cuando el proveedor no autoriza descarga ni uso completo.
    usage_scope: Mapped[str] = mapped_column(String(24), default="metadata_only")
    license_id: Mapped[str] = mapped_column(String(32), default="")
    license_name: Mapped[str] = mapped_column(String(64), default="")
    license_url: Mapped[str] = mapped_column(String(255), default="")
    terms_commercial: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    terms_credit: Mapped[str] = mapped_column(String(16), default="")
    terms_share_alike: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    attribution: Mapped[str] = mapped_column(String(32), default="")
    credit_line: Mapped[str] = mapped_column(String(255), default="")
    source_page: Mapped[str] = mapped_column(String(255), default="")
    page_url: Mapped[str] = mapped_column(String(255), default="")
    preview_url: Mapped[str] = mapped_column(String(500), default="")
    original_url: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )


class Follow(Base):
    """Una relacion de seguimiento entre dos cuentas (M92).

    ``follower_id`` sigue a ``followee_id``. Es una tabla de aristas y no una
    lista en ``users`` porque el grafo se recorre en los dos sentidos: quien me
    sigue y a quien sigo son consultas distintas sobre la misma fila.

    La pareja es unica: seguir dos veces a la misma cuenta es la misma arista, y
    sin este indice un doble POST dejaria el contador de seguidores en 2 sin que
    nadie haya ganado un seguidor. Nadie puede seguirse a si mismo: lo impide el
    ``CHECK``, no solo el codigo, porque el codigo puede olvidarse.
    """

    __tablename__ = "follows"

    id: Mapped[int] = mapped_column(primary_key=True)
    follower_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    followee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    __table_args__ = (
        Index("uq_follows_pair", "follower_id", "followee_id", unique=True),
        CheckConstraint("follower_id != followee_id", name="ck_follows_not_self"),
    )


class PostComment(Base):
    """Comentario de una publicacion del feed (M92).

    Igual que la publicacion, el texto se guarda normalizado y se escapa al
    pintar. Pasa por el mismo filtro de moderacion en el servidor. El autor o el
    dueno de la publicacion pueden retirarlo marcando ``deleted_at``.
    """

    __tablename__ = "post_comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("social_posts.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    body: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class CommentLike(Base):
    """Me gusta de una cuenta sobre un comentario.

    Una fila por pareja (comentario, cuenta). El total que se muestra es
    ``COUNT(*)`` de estas filas; volver a pulsar el mismo boton retira el like.
    """

    __tablename__ = "post_comment_likes"

    id: Mapped[int] = mapped_column(primary_key=True)
    comment_id: Mapped[int] = mapped_column(
        ForeignKey("post_comments.id"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    __table_args__ = (
        Index("uq_post_comment_likes_pair", "comment_id", "user_id", unique=True),
    )


class PostLike(Base):
    """Reaccion de una cuenta sobre una publicacion (M92, ampliada en M100).

    Una fila por pareja (publicacion, cuenta): el contador que ve el visitante
    es ``COUNT(*)`` de estas filas, no un numero que el autor declare. Volver a
    pulsar la misma reaccion no suma, y por eso el indice unico es sobre el par.

    ``kind`` guarda que reaccion se eligio ("like", "love", "fire"...). El
    indice unico sigue siendo el par (publicacion, cuenta) y no incluye ``kind``:
    una cuenta tiene **una** reaccion por publicacion, y cambiar de reaccion
    reescribe la fila en vez de anadir otra. Asi el total de reacciones es
    siempre el numero de personas que reaccionaron, que es lo que muestra la
    interfaz, y no puede inflarse pulsando varios emotes seguidos.
    """

    __tablename__ = "post_likes"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("social_posts.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    #: Reaccion elegida. Vacio en las filas anteriores a M100: se leen como
    #: "like", que es la unica reaccion que existia entonces.
    kind: Mapped[str] = mapped_column(String(16), default="like")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    __table_args__ = (
        Index("uq_post_likes_pair", "post_id", "user_id", unique=True),
    )


class PostSave(Base):
    """Una publicacion guardada por una cuenta (M101).

    Mismo contrato que :class:`PostLike`: la pareja ``(post_id, user_id)`` es
    unica, asi que guardar dos veces es la misma fila y el contador no se infla
    con un doble POST. Se guarda *que* se guardo y *cuando*, no solo el total:
    un numero sin la fila que lo respalda seria un contador inventado.
    """

    __tablename__ = "post_saves"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("social_posts.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    __table_args__ = (
        Index("uq_post_saves_pair", "post_id", "user_id", unique=True),
    )


class PostShare(Base):
    """Un compartido de una publicacion (M101).

    A diferencia del "me gusta", compartir no tiene estado que alternar: cada
    gesto es un hecho consumado, asi que no hay indice unico por pareja. Se
    guarda la cuenta que comparte (vacia para un visitante) para poder contar
    personas distintas, no solo toques: el contador que se pinta es de gestos
    reales, y por eso lleva ``created_at``.
    """

    __tablename__ = "post_shares"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("social_posts.id"), index=True)
    #: ``NULL`` cuando comparte un visitante sin sesion: el hecho cuenta igual,
    #: pero no se le atribuye a ninguna cuenta.
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class PostView(Base):
    """Una reproduccion contada de una publicacion (M130).

    La pareja ``(post_id, viewer_key)`` es unica: recargar el feed no infla el
    contador. Para una cuenta, la clave es ``u:<id>``; para un visitante, un
    hash de IP y user-agent, sin guardar la IP cruda.
    """

    __tablename__ = "post_views"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("social_posts.id"), index=True)
    viewer_key: Mapped[str] = mapped_column(String(80), index=True)
    #: ``NULL`` cuando la reproduccion es anonima.
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    __table_args__ = (
        Index("uq_post_views_viewer", "post_id", "viewer_key", unique=True),
    )


class PhotoView(Base):
    """Apertura unica del visor de fotos por visitante y dia (ADR-0011).

    ``social_posts.view_count`` suma las visitas de todas las fotos y alimenta
    el contador del feed; la visita concreta se cuenta por ``photo_index``. La
    clave del visitante reutiliza el contrato de :class:`PostView` (``u:<id>``
    para cuentas, hash de IP y user-agent para anonimos) y ``day`` limita la
    deduplicacion a la fecha UTC.
    """

    __tablename__ = "photo_views"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("social_posts.id"), index=True)
    #: Posicion de la foto dentro de la galeria; 0 es la portada.
    photo_index: Mapped[int] = mapped_column(Integer, default=0)
    viewer_key: Mapped[str] = mapped_column(String(80), index=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=True
    )
    day: Mapped[dt.date] = mapped_column(Date, index=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    __table_args__ = (
        Index(
            "uq_photo_views_photo_day",
            "post_id",
            "photo_index",
            "viewer_key",
            "day",
            unique=True,
        ),
    )


class CreditLedger(Base):
    """Libro mayor de creditos: cada movimiento, con su motivo.

    Existe porque un saldo sin historial no es auditable. El saldo de
    :class:`User` es la verdad operativa; este libro permite reconstruirlo y
    explicar de donde salio cada credito. ``amount`` es positivo al acreditar y
    negativo al gastar; ``balance_after`` fija el saldo resultante.
    """

    __tablename__ = "credit_ledger"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    #: ``welcome_bonus`` / ``ad_reward`` / ``free_send``.
    reason: Mapped[str] = mapped_column(String(32), default="")
    amount: Mapped[int] = mapped_column(Integer, default=0)
    balance_after: Mapped[int] = mapped_column(Integer, default=0)
    #: Referencia externa (por ejemplo el UID del envio). Sin datos personales.
    reference: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class PromoCampaign(Base):
    """Campana del Motor GRIID de Promocion (M1).

    ``budget_credits`` es el maximo autorizado para la campana. El dinero se
    aparta por adelantado en ``reserved_credits`` (escrow): al reservar sale del
    saldo del usuario. La liquidacion mueve reservado a ``spent_credits`` sin
    volver a tocar el saldo, y el reembolso devuelve al saldo lo reservado y no
    gastado. La suma ``reserved + spent + refunded`` nunca supera el
    presupuesto, y toda transicion con dinero deja fila en ``promo_settlements``
    y en ``CreditLedger``.
    """

    __tablename__ = "promo_campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    #: ``descubrimiento`` / ``creador`` / ``comunidad`` / ``ff_likes``.
    kind: Mapped[str] = mapped_column(String(24), default="comunidad")
    #: ``draft`` / ``active`` / ``paused`` / ``closed`` / ``cancelled``.
    status: Mapped[str] = mapped_column(String(24), default="draft", index=True)
    title: Mapped[str] = mapped_column(String(120), default="")
    budget_credits: Mapped[int] = mapped_column(Integer, default=0)
    reserved_credits: Mapped[int] = mapped_column(Integer, default=0)
    spent_credits: Mapped[int] = mapped_column(Integer, default=0)
    refunded_credits: Mapped[int] = mapped_column(Integer, default=0)
    #: Clave del llamante para que un reintento no cree una segunda campana.
    idempotency_key: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        Index(
            "uq_promo_campaigns_idempotency",
            "idempotency_key",
            unique=True,
            sqlite_where=text("idempotency_key != ''"),
            postgresql_where=text("idempotency_key != ''"),
        ),
        CheckConstraint("budget_credits >= 0", name="ck_promo_campaigns_budget"),
        CheckConstraint("reserved_credits >= 0", name="ck_promo_campaigns_reserved"),
        CheckConstraint("spent_credits >= 0", name="ck_promo_campaigns_spent"),
        CheckConstraint("refunded_credits >= 0", name="ck_promo_campaigns_refunded"),
    )


class PromoSettlement(Base):
    """Movimiento economico de una campana: reserva, liquidacion o reembolso.

    Es la traza propia de la campana y apunta a la fila de ``CreditLedger`` que
    produjo (``ledger_id``). La clave de idempotencia es unica por movimiento,
    asi que repetir la peticion devuelve el movimiento original en lugar de
    mover dinero otra vez.
    """

    __tablename__ = "promo_settlements"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("promo_campaigns.id"), index=True)
    #: ``reserve`` / ``settle`` / ``refund``.
    kind: Mapped[str] = mapped_column(String(16), default="")
    amount: Mapped[int] = mapped_column(Integer, default=0)
    #: ``cancelled`` / ``definite_failure`` / ``overpayment`` para reembolsos.
    reason: Mapped[str] = mapped_column(String(32), default="")
    balance_after: Mapped[int] = mapped_column(Integer, default=0)
    ledger_id: Mapped[int | None] = mapped_column(
        ForeignKey("credit_ledger.id"), nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        Index(
            "uq_promo_settlements_idempotency",
            "idempotency_key",
            unique=True,
            sqlite_where=text("idempotency_key != ''"),
            postgresql_where=text("idempotency_key != ''"),
        ),
        CheckConstraint("amount > 0", name="ck_promo_settlements_amount"),
    )


class MissionClaim(Base):
    """Reclamacion de la recompensa de una mision, de un solo uso por periodo.

    Cada fila es un hecho consumado: "esta cuenta ya cobro la mision X en el
    periodo P". La clave primaria es ``(user_id, mission_key, period)``, de modo
    que un doble POST no puede pagar dos veces la misma mision en el mismo dia,
    la misma semana o el mismo mes. El ``period`` es la etiqueta del periodo
    (``2026-10-29`` / ``2026-W44`` / ``2026-10``), no una fecha: el reseteo se
    calcula, no se almacena, asi que no hay un trabajo de limpieza que mantener.
    """

    __tablename__ = "mission_claims"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    mission_key: Mapped[str] = mapped_column(String(40), primary_key=True)
    period: Mapped[str] = mapped_column(String(12), primary_key=True)
    credits: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )


class AdClaim(Base):
    """Reclamacion de un anuncio recompensado, de un solo uso.

    El token de anuncio es firmado y sin estado, asi que por si solo podria
    reenviarse para acumular creditos infinitos desde un unico anuncio. Esta
    tabla es la que lo impide: la clave primaria es el SHA-256 del token, y la
    insercion ocurre en la misma transaccion que acredita los creditos. Un
    segundo intento con el mismo token choca con la clave y se rechaza.
    """

    __tablename__ = "ad_claims"

    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    credits: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class OrderEventRow(Base):
    """Persistent outbox row (M64 schema) written inside the order transaction.

    This mirrors the table :class:`app.order_events.OutboxStore` creates, column
    for column, so both can read the same file. The difference is *when* it is
    written: this model is inserted through the caller's SQLAlchemy session, so
    the ``order.queued`` event commits in the **same transaction** as the order
    that produced it. ``OutboxStore`` remains the standalone, file-based writer
    used by the M64 lab path.
    """

    __tablename__ = "order_events"

    event_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    event: Mapped[str] = mapped_column(String(64), index=True)
    correlation_id: Mapped[str] = mapped_column(String(64), index=True)
    order_id: Mapped[str] = mapped_column(String(64), index=True)
    at: Mapped[str] = mapped_column(String(40))
    payload: Mapped[str] = mapped_column(Text, default="{}")
    delivered: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str] = mapped_column(Text, default="")

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "event": self.event,
            "correlation_id": self.correlation_id,
            "order_id": self.order_id,
            "at": self.at,
            "payload": json.loads(self.payload or "{}"),
            "delivered": bool(self.delivered),
            "attempts": self.attempts,
            "note": self.note,
        }


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("like_requests.id"), index=True)

    from_status: Mapped[str] = mapped_column(String(24), default="")
    to_status: Mapped[str] = mapped_column(String(24))
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    request: Mapped[LikeRequest] = relationship(back_populates="events")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "request_id": self.request_id,
            "from_status": self.from_status,
            "to_status": self.to_status,
            "detail": self.detail,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Follower(Base):
    """A voluntarily registered participant (FOLLOWER LAB).

    Privacy posture: the only identifier stored is the public in-game UID. No
    password, cookie, session token or personal data is ever requested or kept.
    ``declared_region`` is what the person told us; ``verified_region`` is what
    an authorized read-only source confirmed. They are separate columns on
    purpose so the two are never confused.

    Consent is recorded with a timestamp and can be withdrawn, which clears
    every identifying field and moves the row to ``deleted`` state (see
    ``app/followers.py``). The row itself is kept so the withdrawal stays
    auditable.
    """

    __tablename__ = "followers"

    id: Mapped[int] = mapped_column(primary_key=True)

    uid: Mapped[str] = mapped_column(String(32), index=True)
    #: What the participant said. Uppercase, from our allowlist.
    declared_region: Mapped[str] = mapped_column(String(8), default="", index=True)
    #: What an authorized source confirmed. Empty until confirmed; never guessed.
    verified_region: Mapped[str] = mapped_column(String(8), default="")

    nickname: Mapped[str] = mapped_column(String(64), default="")

    #: UID validation state: pendiente | validado | invalido | no_encontrado.
    validation_state: Mapped[str] = mapped_column(String(24), default="pendiente")
    validation_detail: Mapped[str] = mapped_column(String(200), default="")

    #: active | paused | deleted. Withdrawal sets ``deleted`` and clears consent.
    state: Mapped[str] = mapped_column(String(16), default="active", index=True)

    __table_args__ = (
        Index("ix_followers_uid_region", "uid", "declared_region"),
        # Enforce one active record per (uid, region) at the database level.
        # Application-level dedup alone loses a race: two concurrent requests
        # both read "not present" and both insert. The index excludes deleted
        # rows, whose uid is blanked, so they never collide with each other.
        Index(
            "uq_followers_active_uid_region",
            "uid",
            "declared_region",
            unique=True,
            sqlite_where=text("state != 'deleted'"),
            postgresql_where=text("state != 'deleted'"),
        ),
    )

    #: Consent is explicit and timestamped; there is no default "true".
    consent_given: Mapped[bool] = mapped_column(default=False)
    consent_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    consent_reference: Mapped[str] = mapped_column(String(64), default="")

    #: Last counter value *observed* (never declared by a provider) and where.
    last_likes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_likes_source: Mapped[str] = mapped_column(String(64), default="")
    last_observed_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "uid": self.uid,
            "declared_region": self.declared_region,
            "verified_region": self.verified_region,
            "nickname": self.nickname,
            "validation_state": self.validation_state,
            "validation_detail": self.validation_detail,
            "state": self.state,
            "consent_given": self.consent_given,
            "consent_at": self.consent_at.isoformat() if self.consent_at else None,
            "last_likes": self.last_likes,
            "last_likes_source": self.last_likes_source,
            "last_observed_at": (
                self.last_observed_at.isoformat() if self.last_observed_at else None
            ),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class FollowerEvent(Base):
    """Append-only history of relevant changes to a follower record."""

    __tablename__ = "follower_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    follower_id: Mapped[int] = mapped_column(ForeignKey("followers.id"), index=True)

    kind: Mapped[str] = mapped_column(String(32))
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "follower_id": self.follower_id,
            "kind": self.kind,
            "detail": self.detail,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class CounterObservation(Base):
    """A stored counter reading (LIKE VERIFICATION ENGINE).

    Deliberately keeps the *source* of every value. A reading produced by the
    same provider that dispatched likes is stored as ``provider_dispatch`` and
    can never be used to confirm anything.
    """

    __tablename__ = "counter_observations"

    id: Mapped[int] = mapped_column(primary_key=True)

    uid: Mapped[str] = mapped_column(String(32), index=True)
    region: Mapped[str] = mapped_column(String(8), default="")

    likes: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(32), index=True)
    source_detail: Mapped[str] = mapped_column(String(128), default="")

    #: Link to the request this observation helps evaluate, when applicable.
    request_id: Mapped[int | None] = mapped_column(
        ForeignKey("like_requests.id"), nullable=True, index=True
    )

    validity: Mapped[str] = mapped_column(String(16), default="valida")
    notes: Mapped[str] = mapped_column(Text, default="")

    #: Set when this row has already been used as a baseline, to prevent a
    #: single reading from being counted twice in different comparisons.
    used_as_baseline_for: Mapped[int | None] = mapped_column(Integer, nullable=True)

    observed_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    __table_args__ = (
        Index("ix_observations_uid_source_observed", "uid", "source", "observed_at"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "uid": self.uid,
            "region": self.region,
            "likes": self.likes,
            "source": self.source,
            "source_detail": self.source_detail,
            "request_id": self.request_id,
            "validity": self.validity,
            "notes": self.notes,
            "observed_at": self.observed_at.isoformat() if self.observed_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class PublicSubmission(Base):
    """A like request created by an unauthenticated participant (PUBLIC PORTAL).

    A visitor has no account, so the request is addressed by an opaque tracking
    token instead of an id. Only the *hash* of that token is stored: the token
    itself is shown once, at creation. A leaked database therefore cannot be
    used to enumerate or read anyone's submissions.

    Consent is explicit and timestamped, exactly as in the Follower Lab, and can
    be withdrawn, which blanks the UID and moves the row to ``deleted``.
    """

    __tablename__ = "public_submissions"

    id: Mapped[int] = mapped_column(primary_key=True)

    #: SHA-256 of the tracking token. Indexed for lookup; never reversible.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)

    #: Public in-game UID. Blanked on withdrawal.
    uid: Mapped[str] = mapped_column(String(32), index=True)
    declared_region: Mapped[str] = mapped_column(String(8), default="")

    #: Lifecycle status, using the public vocabulary (recibida, en_cola, ...).
    status: Mapped[str] = mapped_column(String(24), default="recibida", index=True)

    requested_amount: Mapped[int] = mapped_column(Integer, default=0)
    provider: Mapped[str] = mapped_column(String(64), default="")
    provider_outcome: Mapped[str] = mapped_column(String(24), default="")
    verification_outcome: Mapped[str] = mapped_column(String(24), default="")
    likes_before: Mapped[int | None] = mapped_column(Integer, nullable=True)
    likes_after: Mapped[int | None] = mapped_column(Integer, nullable=True)
    likes_added: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str] = mapped_column(String(64), default="")
    error_message: Mapped[str] = mapped_column(Text, default="")

    #: Link to the internal request this submission produced, when applicable.
    request_id: Mapped[int | None] = mapped_column(
        ForeignKey("like_requests.id"), nullable=True, index=True
    )

    consent_given: Mapped[bool] = mapped_column(default=False)
    consent_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    consent_reference: Mapped[str] = mapped_column(String(64), default="")

    #: active | deleted. Withdrawal sets ``deleted`` and clears the UID.
    state: Mapped[str] = mapped_column(String(16), default="active", index=True)

    client_ip: Mapped[str] = mapped_column(String(64), default="")

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "uid": self.uid,
            "declared_region": self.declared_region,
            "status": self.status,
            "requested_amount": self.requested_amount,
            "provider": self.provider,
            "provider_outcome": self.provider_outcome,
            "verification_outcome": self.verification_outcome,
            "likes_before": self.likes_before,
            "likes_after": self.likes_after,
            "likes_added": self.likes_added,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "request_id": self.request_id,
            "consent_given": self.consent_given,
            "consent_at": self.consent_at.isoformat() if self.consent_at else None,
            "state": self.state,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class RevokedSession(Base):
    """A session token that logout invalidated (M21).

    Sessions stay stateless and signed; this table is the *shared* record that a
    specific token was closed, so a captured cookie cannot be replayed after the
    victim logs out. It lives in the same database the application already uses,
    so the revocation is visible to every worker and survives a restart, which
    the previous in-process set did not.

    Only the SHA-256 of the token is stored, never the token itself, so a leak of
    this table cannot be replayed as a session. ``expires_at`` mirrors the token's
    own expiry so rows can be pruned once the token would have expired anyway.
    """

    __tablename__ = "revoked_sessions"

    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[int] = mapped_column(Integer, index=True)
    revoked_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class RateLimitCounter(Base):
    """A fixed-window request counter (M21).

    Replaces the in-process sliding window that was reset by every restart and
    multiplied by the number of workers. One row per ``(bucket, window_start)``;
    the window is one hour, aligned to the epoch, so the row set is bounded by
    the number of active buckets per hour and old rows are pruned.

    The bucket string is caller-composed (``admin-read:<client>``,
    ``admin-login:<ip>``, ``public-read:<ip>`` ...). No IP or client name beyond
    that opaque string is stored.
    """

    __tablename__ = "rate_limit_counters"

    bucket: Mapped[str] = mapped_column(String(160), primary_key=True)
    window_start: Mapped[int] = mapped_column(Integer, primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)


class WhatsappIdentity(Base):
    """M66 — Vinculacion explicita entre un numero y un cliente autorizado.

    Un numero de WhatsApp **no** hereda los permisos de una licencia por el mero
    hecho de escribir al bot. Solo un numero registrado aqui (y con
    ``active=True``) puede ejecutar comandos protegidos, y siempre opera como el
    cliente al que esta vinculado: nunca puede elegir un ``client_id``.

    No se guarda el numero completo en claro en ningun log; la columna almacena
    el numero normalizado (solo digitos) porque es la clave de la vinculacion.
    La vinculacion la crea un administrador; el bot no puede auto-vincularse.
    """

    __tablename__ = "whatsapp_identities"

    id: Mapped[int] = mapped_column(primary_key=True)
    #: Numero normalizado (solo digitos, sin ``+`` ni espacios). Unico.
    wa_number: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    #: Cliente al que queda vinculado este numero.
    client_id: Mapped[int] = mapped_column(ForeignKey("api_clients.id"), index=True)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    revoked_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class WhatsappEvent(Base):
    """M66 — Idempotencia de eventos del webhook de WhatsApp.

    Los proveedores de mensajeria reenvian eventos. Se registra el ``event_id``
    fiable del proveedor (``entry[].changes[].value.messages[].id``) **antes** de
    ejecutar el comando, para que un reenvio no cree una segunda orden ni consuma
    cuota dos veces.

    No se guarda el texto del mensaje ni el numero: solo el id del evento, su
    resultado y el instante. La clave primaria es el propio ``event_id``.
    """

    __tablename__ = "whatsapp_events"

    event_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    #: ``procesado`` / ``rechazado`` / ``duplicado``.
    outcome: Mapped[str] = mapped_column(String(16), default="")
    #: Codigo de resultado del comando, sin datos personales.
    result_code: Mapped[str] = mapped_column(String(48), default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ReferralEvent(Base):
    """M94 — Libro mayor de referidos.

    Cada fila es un hecho ya consumado, no una promesa: ``signup`` cuando el
    invitado se registro con un codigo valido, ``commission`` cuando el
    referente cobro por la primera interaccion del invitado. Se guarda aparte
    del ``CreditLedger`` porque el referido tiene su propia pregunta ("cuantos
    invitados activos trae cada cuenta") que el libro de creditos no responde
    sin agregar por motivo.

    ``referred_id`` es unico para ``signup``: un invitado no puede registrarse
    dos veces, y la restriccion lo hace cumplir en la base, no solo en el codigo.
    """

    __tablename__ = "referral_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    #: Cuenta que invito (cobra la comision).
    referrer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    #: Cuenta invitada.
    referred_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    #: ``signup`` / ``commission``.
    kind: Mapped[str] = mapped_column(String(16), default="")
    #: Creditos movidos por este hecho. 0 en ``signup`` (el bono va al invitado).
    credits: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )

    __table_args__ = (
        Index("uq_referral_signup", "referred_id", "kind", unique=True),
    )


class ClipWeekWinner(Base):
    """M94 — Cierre semanal del concurso de clips.

    Una fila por semana cerrada. Guarda el ganador y el pase que se le
    concedio, para que el cierre sea **idempotente**: si el proceso corre dos
    veces la misma semana (un reinicio, dos workers), la segunda vez ve la fila
    y no vuelve a conceder el premio. La semana es la clave primaria, que es la
    forma mas simple de que no se cierre dos veces.
    """

    __tablename__ = "clip_week_winners"

    #: Semana ISO, ``YYYY-Www``. Clave primaria: una semana se cierra una vez.
    week: Mapped[str] = mapped_column(String(8), primary_key=True)
    #: Publicacion ganadora. ``NULL`` si la semana no tuvo clips.
    post_id: Mapped[int | None] = mapped_column(
        ForeignKey("social_posts.id"), nullable=True
    )
    winner_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    #: Likes que acumulo el ganador en su semana.
    likes: Mapped[int] = mapped_column(Integer, default=0)
    #: UTC hasta el que se le concedio el pase.
    pass_until: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class ModerationAction(Base):
    """M105 — una decision de moderacion, registrada.

    Cada silencio, archivado o reporte resuelto deja una fila. Existe porque una
    sancion sin rastro no es auditable: si un moderador silencia a alguien, tiene
    que poder explicarse quien, cuando, a quien y por que. Es un libro de solo
    anadir: no se edita ni se borra, ni siquiera cuando la sancion se levanta
    (el levantamiento es, en si, otra accion registrada).

    ``actor_id`` es quien actua; ``target_user_id`` la cuenta afectada y
    ``post_id`` la publicacion, cuando la accion va sobre una (un archivado) en
    vez de sobre una persona (un silencio). Los tres son anulables a proposito:
    una accion del sistema no tiene actor humano, y un silencio no tiene
    publicacion.
    """

    __tablename__ = "moderation_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    #: Tipo de accion: ``mute``, ``unmute``, ``archive``, ``unarchive``,
    #: ``report``, ``report_resolved``. Se guarda como texto y se valida contra
    #: el catalogo de :mod:`app.moderation` antes de escribir.
    kind: Mapped[str] = mapped_column(String(24), index=True)
    #: Cuenta que ejecuta la accion. ``NULL`` para acciones del sistema.
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, index=True
    )
    #: Cuenta afectada por la accion (a quien se silencia, de quien es el
    #: reporte). ``NULL`` si la accion no apunta a una persona.
    target_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, index=True
    )
    #: Publicacion afectada (un archivado o un reporte sobre un post).
    post_id: Mapped[int | None] = mapped_column(
        ForeignKey("social_posts.id"), nullable=True, index=True
    )
    #: Motivo declarado. Vacio = se actuo sin motivo escrito, y se dice.
    reason: Mapped[str] = mapped_column(String(200), default="")
    #: Hasta cuando dura la sancion, en UTC. ``NULL`` = sin vencimiento (un
    #: archivado, o un silencio permanente).
    until: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind or "",
            "actor_id": self.actor_id,
            "target_user_id": self.target_user_id,
            "post_id": self.post_id,
            "reason": self.reason or "",
            "until": self.until.isoformat() if self.until else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


# --------------------------------------------------------------------------- #
# GRIID 2.0 — módulos sociales, economía, torneos, soporte y administración
# --------------------------------------------------------------------------- #
# Estas tablas son aditivas: no alteran ninguna tabla existente. La migración
# ``griid2_platform`` las crea en bases ya desplegadas; ``create_all`` las crea
# en bases nuevas (tests y desarrollo).


class Story(Base):
    """Historia efímera de una cuenta. Expira a las 24 horas."""

    __tablename__ = "stories"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    body: Mapped[str] = mapped_column(String(280), default="")
    media_url: Mapped[str] = mapped_column(String(255), default="")
    poster_url: Mapped[str] = mapped_column(String(255), default="")
    media_kind: Mapped[str] = mapped_column(String(8), default="image")
    #: Capas normalizadas (0..1, radianes) para que editor, export y visor coincidan.
    layers: Mapped[list[dict]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), default=list
    )
    #: {provider, trackId, previewUrl, startMs, title, artist, artwork, store}
    audio: Mapped[dict | None] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), nullable=True
    )
    visibility: Mapped[str] = mapped_column(String(16), default="public")
    views: Mapped[int] = mapped_column(default=0)
    #: M123: declaracion de derechos para video propio y efectos de moderacion.
    rights_declared_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    audio_muted: Mapped[bool] = mapped_column(default=False)
    restricted: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), index=True)
    deleted_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class StoryMusic(Base):
    """Musica autorizada de una historia. Una pista por historia."""

    __tablename__ = "story_music"

    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str] = mapped_column(String(32), default="epidemic_sound")
    track_id: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200), default="")
    artists: Mapped[str] = mapped_column(String(200), default="")
    start_seconds: Mapped[int] = mapped_column(default=0)
    end_seconds: Mapped[int] = mapped_column(default=0)
    license_status: Mapped[str] = mapped_column(String(32), default="catalog_verified")
    usage_scope: Mapped[str] = mapped_column(String(32), default="catalog")
    license_id: Mapped[str] = mapped_column(String(32), default="")
    license_name: Mapped[str] = mapped_column(String(64), default="")
    license_url: Mapped[str] = mapped_column(String(255), default="")
    terms_commercial: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    terms_credit: Mapped[str] = mapped_column(String(16), default="")
    terms_share_alike: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    attribution: Mapped[str] = mapped_column(String(32), default="")
    credit_line: Mapped[str] = mapped_column(String(255), default="")
    source_page: Mapped[str] = mapped_column(String(255), default="")
    page_url: Mapped[str] = mapped_column(String(255), default="")
    preview_url: Mapped[str] = mapped_column(String(500), default="")
    original_url: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class VideoRightsDeclaration(Base):
    """Declaracion del autor de que puede usar el video y su musica (M123).

    Se guarda por separado del post porque es una afirmacion con fecha, version
    del texto y direccion IP, no un booleano suelto: si hay una reclamacion, la
    moderacion necesita saber que acepto el autor y cuando.
    """

    __tablename__ = "video_rights_declarations"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    target_type: Mapped[str] = mapped_column(String(16), default="post")
    target_id: Mapped[int] = mapped_column(Integer, index=True)
    statement_version: Mapped[str] = mapped_column(String(16), default="")
    accepted: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )


class CopyrightClaim(Base):
    """Reclamacion de derechos sobre una publicacion o historia (M123).

    Nunca se aplica sola: entra como ``recibida`` y la resuelve una persona.
    """

    __tablename__ = "copyright_claims"

    id: Mapped[int] = mapped_column(primary_key=True)
    target_type: Mapped[str] = mapped_column(String(16), default="post")
    target_id: Mapped[int] = mapped_column(Integer, index=True)
    claimant_name: Mapped[str] = mapped_column(String(120), default="")
    claimant_contact: Mapped[str] = mapped_column(String(200), default="")
    reason: Mapped[str] = mapped_column(String(1000), default="")
    good_faith: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(24), default="recibida", index=True)
    resolution_note: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    resolved_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class StoryView(Base):
    """Una visita a una historia. La pareja (historia, cuenta) es única."""

    __tablename__ = "story_views"

    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    viewed_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class StoryReaction(Base):
    """Reaccion unica de una cuenta a una historia."""

    __tablename__ = "story_reactions"
    __table_args__ = (
        CheckConstraint(
            "kind in ('heart','fire','clap','wow')", name="ck_story_reactions_kind"
        ),
    )

    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(12), default="heart")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class StoryHighlight(Base):
    """Grupo de historias fijado en el perfil, como las destacadas de Facebook.

    Las historias pueden haber caducado: la destacada conserva la referencia y
    la API permite leer su media mientras el grupo exista.
    """

    __tablename__ = "story_highlights"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(40), default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class StoryHighlightItem(Base):
    """Historia incluida en una destacada, con orden estable."""

    __tablename__ = "story_highlight_items"

    highlight_id: Mapped[int] = mapped_column(
        ForeignKey("story_highlights.id"), primary_key=True
    )
    story_id: Mapped[int] = mapped_column(
        ForeignKey("stories.id"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)
    added_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class Conversation(Base):
    """Conversación directa entre dos cuentas."""

    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True)
    direct_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, index=True
    )


class ConversationParticipant(Base):
    """Participantes de una conversación y su última lectura."""

    __tablename__ = "conversation_participants"

    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    last_read_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    #: Ultimo instante en que el participante recibio los mensajes del otro.
    #: Permite separar "enviado" de "entregado" sin marcar como leido.
    last_delivered_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    archived_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    pinned_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    muted_until: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    #: Oculta el chat solo para este participante. Un mensaje nuevo lo reabre.
    hidden_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class CryptoDevice(Base):
    """Clave pública ECDH de una instalación para cifrar mensajes directos.

    La clave privada nunca llega al servidor. ``device_id`` es un UUID que el
    cliente guarda en su almacenamiento local; la misma cuenta puede tener
    varias instalaciones y cada una recibe su propia envoltura de clave.
    """

    __tablename__ = "crypto_devices"
    __table_args__ = (UniqueConstraint("user_id", "device_id", name="uq_crypto_device"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    device_id: Mapped[str] = mapped_column(String(80), index=True)
    public_key: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class ChatMessage(Base):
    """Mensaje de una conversación. Se marca como borrado, no se destruye."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id"), index=True
    )
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    body: Mapped[str] = mapped_column(String(2000), default="")
    #: Sobre E2E (texto cifrado en el cliente). ``body`` queda vacío para los
    #: mensajes nuevos; el servidor nunca ve el texto claro.
    body_cipher: Mapped[str] = mapped_column(Text, default="")
    audio_url: Mapped[str] = mapped_column(String(255), default="")
    audio_duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    image_url: Mapped[str] = mapped_column(String(255), default="")
    image_width: Mapped[int] = mapped_column(Integer, default=0)
    image_height: Mapped[int] = mapped_column(Integer, default=0)
    #: Mensaje citado dentro de la misma conversacion. La integridad se valida
    #: en la API; no se usa FK para no reconstruir la tabla en cada migracion.
    reply_to_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class RewardItem(Base):
    """Artículo canjeable del inventario. ``stock`` -1 significa ilimitado."""

    __tablename__ = "reward_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(280), default="")
    cost_credits: Mapped[int] = mapped_column(Integer, default=0)
    kind: Mapped[str] = mapped_column(String(24), default="badge")
    payload: Mapped[str] = mapped_column(String(120), default="")
    stock: Mapped[int] = mapped_column(Integer, default=-1)
    active: Mapped[bool] = mapped_column(default=True, index=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class RewardRedemption(Base):
    """Canje idempotente: una clave por usuario no puede pagar dos veces."""

    __tablename__ = "reward_redemptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("reward_items.id"), index=True)
    cost_credits: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="completed")
    idempotency_key: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    fulfilled_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        Index(
            "uq_reward_redemptions_user_key",
            "user_id",
            "idempotency_key",
            unique=True,
        ),
    )


class Tournament(Base):
    """Torneo gestionable desde el panel. No simula resultados."""

    __tablename__ = "tournaments"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(1000), default="")
    mode: Mapped[str] = mapped_column(String(32), default="squad")
    max_participants: Mapped[int] = mapped_column(Integer, default=16)
    starts_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class TournamentParticipant(Base):
    """Inscripción única de una cuenta a un torneo."""

    __tablename__ = "tournament_participants"

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(
        ForeignKey("tournaments.id"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    team_name: Mapped[str] = mapped_column(String(60), default="")
    status: Mapped[str] = mapped_column(String(16), default="registered")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    __table_args__ = (
        Index(
            "uq_tournament_participants_pair",
            "tournament_id",
            "user_id",
            unique=True,
        ),
    )


class SupportTicket(Base):
    """Ticket de soporte con estado y prioridad."""

    __tablename__ = "support_tickets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    subject: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(32), default="general")
    priority: Mapped[str] = mapped_column(String(16), default="normal")
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class SupportMessage(Base):
    """Mensaje de un ticket; ``is_staff`` distingue respuesta administrativa."""

    __tablename__ = "support_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("support_tickets.id"), index=True)
    author_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, index=True
    )
    body: Mapped[str] = mapped_column(String(2000), default="")
    is_staff: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )


class AppNotification(Base):
    """Notificación centralizada para eventos nuevos y avisos del sistema."""

    __tablename__ = "app_notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32), default="sistema", index=True)
    title: Mapped[str] = mapped_column(String(120), default="")
    body: Mapped[str] = mapped_column(String(280), default="")
    link: Mapped[str] = mapped_column(String(255), default="")
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, index=True
    )
    dedupe_key: Mapped[str] = mapped_column(String(120), default="")
    read_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )

    __table_args__ = (
        Index("uq_app_notifications_dedupe", "user_id", "dedupe_key", unique=True),
    )


class PushDevice(Base):
    """Token FCM de una instalación Android.

    Un mismo usuario puede tener varios teléfonos y un token puede reasignarse
    si la persona inicia sesión con otra cuenta en el mismo dispositivo. El
    token es único y no se expone en ninguna respuesta pública.
    """

    __tablename__ = "push_devices"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token: Mapped[str] = mapped_column(String(512), unique=True, index=True)
    platform: Mapped[str] = mapped_column(String(16), default="android")
    app_version: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class PushSubscription(Base):
    """Suscripción Web Push del navegador o PWA de un usuario.

    ``endpoint`` identifica el servicio de push del navegador y es único: una
    misma cuenta puede tener varias suscripciones (móvil y escritorio) y cada
    una se actualiza si el navegador rota sus claves.
    """

    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    endpoint: Mapped[str] = mapped_column(String(500), unique=True, index=True)
    p256dh: Mapped[str] = mapped_column(String(200), default="")
    auth: Mapped[str] = mapped_column(String(100), default="")
    user_agent: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class ContentReport(Base):
    """Reporte de contenido o cuenta para la cola de moderación."""

    __tablename__ = "content_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    target_type: Mapped[str] = mapped_column(String(16), index=True)
    target_id: Mapped[int] = mapped_column(Integer, index=True)
    reason: Mapped[str] = mapped_column(String(40), default="otro")
    details: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    resolved_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    resolution: Mapped[str] = mapped_column(String(280), default="")
    resolved_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class CommunitySpace(Base):
    """Grupo social o clan competitivo de GRIID 2.0.

    ``kind`` separa las dos identidades del producto sin duplicar tablas:
    ``group`` usa roles owner/moderator/member y ``clan`` usa
    leader/officer/member/recruit. Los campos de reclutamiento solo tienen
    sentido en clanes, pero se guardan en la misma fila para que el perfil y el
    chat compartan permisos y consultas.
    """

    __tablename__ = "community_spaces"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), index=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80), index=True)
    tag: Mapped[str] = mapped_column(String(8), default="")
    description: Mapped[str] = mapped_column(String(600), default="")
    category: Mapped[str] = mapped_column(String(32), default="comunidad", index=True)
    visibility: Mapped[str] = mapped_column(String(12), default="public")
    join_mode: Mapped[str] = mapped_column(String(12), default="open")
    invite_code: Mapped[str] = mapped_column(String(32), default="", index=True)
    region: Mapped[str] = mapped_column(String(32), default="")
    min_kd: Mapped[float] = mapped_column(Float, default=0.0)
    schedule: Mapped[str] = mapped_column(String(120), default="")
    rules: Mapped[str] = mapped_column(Text, default="")
    emblem: Mapped[str] = mapped_column(String(255), default="")
    banner: Mapped[str] = mapped_column(String(255), default="")
    member_limit: Mapped[int] = mapped_column(Integer, default=150)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )
    archived_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        Index("ix_community_spaces_kind_name", "kind", "name"),
        CheckConstraint("member_limit > 0", name="ck_community_spaces_member_limit"),
    )


class SpaceMember(Base):
    """Membresía activa de un usuario en un grupo o clan."""

    __tablename__ = "space_members"

    id: Mapped[int] = mapped_column(primary_key=True)
    space_id: Mapped[int] = mapped_column(
        ForeignKey("community_spaces.id"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(16), default="member", index=True)
    joined_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    invited_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    last_read_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        UniqueConstraint("space_id", "user_id", name="uq_space_members_space_user"),
    )


class SpaceApplication(Base):
    """Solicitud de ingreso o invitación pendiente.

    ``direction`` distingue ``request`` (la crea el jugador) de ``invite`` (la
    crea un administrador). Ambas comparten la misma bandeja de resolución para
    no duplicar estados ni notificaciones.
    """

    __tablename__ = "space_applications"

    id: Mapped[int] = mapped_column(primary_key=True)
    space_id: Mapped[int] = mapped_column(
        ForeignKey("community_spaces.id"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    direction: Mapped[str] = mapped_column(String(8), default="request", index=True)
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)
    message: Mapped[str] = mapped_column(String(280), default="")
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    resolved_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    resolved_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        Index(
            "ix_space_applications_pending",
            "space_id",
            "status",
            "direction",
        ),
    )


class SpacePost(Base):
    """Publicación dentro de un grupo o clan."""

    __tablename__ = "space_posts"

    id: Mapped[int] = mapped_column(primary_key=True)
    space_id: Mapped[int] = mapped_column(
        ForeignKey("community_spaces.id"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    body: Mapped[str] = mapped_column(String(2000), default="")
    media_url: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class SpaceMessage(Base):
    """Mensaje del chat interno de un grupo o clan."""

    __tablename__ = "space_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    space_id: Mapped[int] = mapped_column(
        ForeignKey("community_spaces.id"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    body: Mapped[str] = mapped_column(String(2000), default="")
    audio_url: Mapped[str] = mapped_column(String(255), default="")
    audio_duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    image_url: Mapped[str] = mapped_column(String(255), default="")
    image_width: Mapped[int] = mapped_column(Integer, default=0)
    image_height: Mapped[int] = mapped_column(Integer, default=0)
    #: Mensaje citado dentro del mismo espacio. Validado por la API.
    reply_to_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class CommunityTool(Base):
    """Herramienta subida por la comunidad: app, pack, configuracion o sensi.

    El archivo fisico vive en un directorio privado y se sirve solo por el
    endpoint de descarga. ``storage_name`` es el nombre generado por el
    servidor; ``file_name`` conserva el nombre original solo para mostrarlo y
    para el ``Content-Disposition``. ``sha256`` permite verificar integridad.
    """

    __tablename__ = "community_tools"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(24), default="otros", index=True)
    version: Mapped[str] = mapped_column(String(32), default="")
    tags: Mapped[str] = mapped_column(String(200), default="")
    file_name: Mapped[str] = mapped_column(String(160), default="")
    storage_name: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    extension: Mapped[str] = mapped_column(String(8), default="")
    mime_type: Mapped[str] = mapped_column(String(120), default="application/octet-stream")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    download_count: Mapped[int] = mapped_column(Integer, default=0)
    rating_count: Mapped[int] = mapped_column(Integer, default=0)
    rating_sum: Mapped[int] = mapped_column(Integer, default=0)
    report_count: Mapped[int] = mapped_column(Integer, default=0)
    analysis_status: Mapped[str] = mapped_column(String(16), default="basic_ok", index=True)
    analysis_note: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(16), default="published", index=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )
    deleted_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        Index("ix_community_tools_category_created", "category", "created_at"),
    )


class CommunityToolRating(Base):
    """Valoracion de 1 a 5 estrellas; una por usuario y herramienta."""

    __tablename__ = "community_tool_ratings"

    id: Mapped[int] = mapped_column(primary_key=True)
    tool_id: Mapped[int] = mapped_column(ForeignKey("community_tools.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    score: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        UniqueConstraint("tool_id", "user_id", name="uq_community_tool_ratings_tool_user"),
    )


class CommunityToolReport(Base):
    """Reporte de la comunidad; una herramienta puede acumular varios."""

    __tablename__ = "community_tool_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    tool_id: Mapped[int] = mapped_column(ForeignKey("community_tools.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    reason: Mapped[str] = mapped_column(String(24), default="otro", index=True)
    details: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )

    __table_args__ = (
        UniqueConstraint("tool_id", "user_id", name="uq_community_tool_reports_tool_user"),
    )


class AdminOperator(Base):
    """Cuenta humana con acceso al panel administrativo de GRIID.

    Es deliberadamente independiente de ``User``: la cuenta oficial de la
    marca y las cuentas de jugadores no se usan como sesiones de administración.
    El hash de la contraseña se genera con :mod:`app.security`; nunca se guarda
    el texto plano. ``role`` limita las operaciones que el operador puede hacer.
    """

    __tablename__ = "admin_operators"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    #: Identificador de acceso. Puede ser un correo real o, si no hay buzón
    #: configurado, un identificador administrativo explícitamente no funcional.
    email: Mapped[str] = mapped_column(String(255), default="", index=True)
    display_name: Mapped[str] = mapped_column(String(120), default="")
    password_hash: Mapped[str] = mapped_column(String(255), default="")
    role: Mapped[str] = mapped_column(String(16), default="viewer", index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    last_login_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    password_changed_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    #: Id del operador que creó esta cuenta. Entero sin FK para que el alta de
    #: la primera cuenta no dependa de una fila que todavía no existe.
    created_by_operator_id: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    def to_dict(self) -> dict:
        return {
            "id": int(self.id),
            "username": self.username,
            "email": self.email or "",
            "display_name": self.display_name or "",
            "role": self.role,
            "active": bool(self.active),
            "must_change_password": bool(self.must_change_password),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_login_at": self.last_login_at.isoformat() if self.last_login_at else None,
            "password_changed_at": self.password_changed_at.isoformat()
            if self.password_changed_at
            else None,
        }


class PlatformAudit(Base):
    """Libro de operaciones importantes de GRIID 2.0."""

    __tablename__ = "platform_audit"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, index=True
    )
    #: Operador humano que ejecutó una acción administrativa. ``actor_id`` se
    #: conserva para las acciones de usuarios; este campo evita confundir una
    #: cuenta pública con una cuenta de administración.
    operator_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(48), index=True)
    target_type: Mapped[str] = mapped_column(String(24), default="")
    target_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )



def _build_engine(database_url: str):
    """Create an engine, hardening SQLite against concurrent writers.

    ``busy_timeout`` makes a blocked writer wait for the lock instead of
    failing instantly with "database is locked". See :func:`_harden_sqlite` and
    :func:`begin_immediate` for how the admission path serialises.

    Refuses a non-SQLite DSN *before* handing it to SQLAlchemy. This module
    builds its engine at import time, so a stray ``LIKES999_DATABASE_URL``
    pointing at Postgres used to surface as a raw ``ModuleNotFoundError:
    psycopg`` from deep inside the dialect, killing the process before the
    startup check in :meth:`Settings.validate_for_environment` could report it
    in plain language. The refusal is the same one ``make_repository`` and
    ``scripts/backup_db.py`` already make, just earlier and louder.
    """
    is_sqlite = database_url.startswith("sqlite")
    if not is_sqlite:
        raise UnsupportedDatabaseError(
            f"LIKES999_DATABASE_URL no es SQLite: {database_url!r}. Solo 'sqlite' "
            "esta implementado. El adaptador de PostgreSQL existe como hueco "
            "explicito y no se activa hasta tener implementacion y pruebas "
            "propias; no se cambia de base de datos en silencio."
        )
    engine = create_engine(
        database_url,
        echo=False,
        future=True,
        connect_args={"check_same_thread": False} if is_sqlite else {},
    )
    if is_sqlite:
        _harden_sqlite(engine)
    return engine


def _harden_sqlite(engine) -> None:
    """Give SQLite a bounded wait for the write lock.

    We deliberately keep pysqlite's default isolation behaviour: plain
    ``SELECT`` runs in autocommit and holds no lock, while DML starts an
    implicit transaction. That matters because the API-key authentication path
    does a read followed by a small write; forcing every transaction to
    ``BEGIN IMMEDIATE`` would make its read hold the write lock and deadlock
    under concurrency. The admission section opts into ``BEGIN IMMEDIATE``
    explicitly through :func:`begin_immediate`.
    """

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn, _record):  # pragma: no cover - driver callback
        cur = dbapi_conn.cursor()
        try:
            cur.execute(f"PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS}")
        finally:
            cur.close()


def begin_immediate(session: Session) -> None:
    """Start an ``IMMEDIATE`` transaction for a read-then-write section.

    SQLite's default transaction is deferred: the write lock is taken at the
    first write, so two transactions can both read "no duplicate yet" and then
    both try to write. ``BEGIN IMMEDIATE`` takes the write lock up front, which
    serialises the section across connections *and* across processes.

    Any transaction already open on the session (for example the read done by
    API-key authentication) is ended first: SQLite has no nested ``BEGIN``, and
    the admission section owns its transaction. With pysqlite's default
    isolation a read-only statement holds no lock, so ending it discards no
    work.

    A no-op on non-SQLite backends, where ``BEGIN IMMEDIATE`` does not exist.
    """
    if session.get_bind().dialect.name != "sqlite":
        return
    if session.in_transaction():
        session.rollback()
    conn = session.connection()
    # Take the write lock now, before the first read of the section, so the
    # read and the insert that follows it are covered by one lock.
    conn.exec_driver_sql("BEGIN IMMEDIATE")


_engine = _build_engine(settings.database_url)

SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    Base.metadata.create_all(bind=_engine)
    _apply_lightweight_migrations()
    _seed_official_content()


def _seed_official_content() -> None:
    """Siembra la cuenta oficial y su bienvenida (M90). Idempotente.

    Se importa ``seed`` aqui dentro y no arriba porque ``seed`` importa este
    modulo: hacerlo a nivel de modulo seria un ciclo. La sesion se abre y se
    cierra en el acto para no retener una conexion durante el arranque.
    """
    from . import seed

    session = SessionLocal()
    try:
        seed.seed(session)
    finally:
        session.close()


def _apply_lightweight_migrations() -> None:
    """Add columns and indexes introduced after a database was first created.

    SQLite has no ``ADD COLUMN IF NOT EXISTS`` and ``CREATE INDEX`` must be
    issued by hand for an existing table, so we introspect and add what is
    missing. This keeps an existing database usable without a full migration
    tool, which would be overkill for a prototype.

    Every step here is idempotent: running ``init_db`` twice is a no-op.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "like_requests" not in inspector.get_table_names():
        return

    existing = {col["name"] for col in inspector.get_columns("like_requests")}
    additions = {
        "actor": "VARCHAR(64) DEFAULT ''",
        "provider_request_id": "VARCHAR(64) DEFAULT ''",
        "reported_likes": "INTEGER",
        "evidence_kind": "VARCHAR(24) DEFAULT 'none'",
        "provenance": "VARCHAR(16) DEFAULT ''",
    }
    for column, ddl in additions.items():
        if column not in existing:
            with _engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE like_requests ADD COLUMN {column} {ddl}"))

    _ensure_idempotency_unique_index()
    _migrate_api_clients_license_columns()
    _migrate_users_profile_columns()
    _migrate_users_referral_code_unique()
    _migrate_users_verified_column()
    _migrate_users_social_columns()
    _migrate_users_handle_columns()
    _migrate_users_presence_column()
    _migrate_conversation_participants_delivery_column()
    _migrate_chat_voice_columns()
    _migrate_chat_reply_columns()
    _migrate_chat_cipher_column()
    _scrub_crypto_device_private_keys()
    _migrate_social_posts_columns()
    _migrate_post_likes_columns()
    _migrate_post_media_columns()
    _migrate_post_engagement_tables()
    _migrate_photo_views_columns()
    _migrate_moderation_tables()
    _migrate_password_reset_table()
    _migrate_video_rights()
    _migrate_community_spaces_invite_code()


#: Columnas que el perfil (M88) anade a ``users``. Mismo contrato que las de
#: ``api_clients``: solo se anaden si faltan, nunca se reescribe una fila.
_USER_PROFILE_COLUMNS: dict[str, str] = {
    "avatar": "VARCHAR(255) DEFAULT ''",
    "first_name": "VARCHAR(60) DEFAULT ''",
    "last_name": "VARCHAR(60) DEFAULT ''",
    "display_name": "VARCHAR(60) DEFAULT ''",
    "bio": "VARCHAR(280) DEFAULT ''",
    "cover": "VARCHAR(255) DEFAULT ''",
    "country": "VARCHAR(2) DEFAULT ''",
    "play_style": "VARCHAR(16) DEFAULT ''",
    "main_mode": "VARCHAR(12) DEFAULT ''",
    "squad": "VARCHAR(40) DEFAULT ''",
    "game_uid": "VARCHAR(12) DEFAULT ''",
    "frame": "VARCHAR(32) DEFAULT ''",
}


def _migrate_users_referral_code_unique() -> None:
    """Un indice unico parcial impide dos cuentas con el mismo codigo.

    No puede ser ``unique=True`` en la columna porque todas las cuentas nacen
    con ``referral_code=''``: un indice total rechazaria la segunda cuenta sin
    codigo. El indice cubre solo los codigos ya asignados y es idempotente. Si
    una base antigua ya tuviera duplicados, se registra y no se crea el indice
    en lugar de tumbar el arranque o reescribir codigos ajenos.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "users" not in inspector.get_table_names():
        return
    names = {index["name"] for index in inspector.get_indexes("users")}
    if "uq_users_referral_code" in names:
        return
    with _engine.begin() as conn:
        duplicates = conn.execute(
            text(
                "SELECT referral_code, COUNT(*) AS n FROM users "
                "WHERE referral_code <> '' GROUP BY referral_code "
                "HAVING COUNT(*) > 1"
            )
        ).all()
        if duplicates:
            logger.error(
                "Migracion referidos: %s codigos duplicados; no se crea el indice unico.",
                len(duplicates),
            )
            return
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_referral_code "
                "ON users (referral_code) WHERE referral_code <> ''"
            )
        )
    logger.info("Migracion referidos: creado indice unico de codigo.")


def _migrate_users_profile_columns() -> None:
    """Anade a ``users`` las columnas del perfil en una base ya creada.

    Idempotente y no destructivo: solo agrega la columna que falte. Las bases
    nuevas ya la traen de ``create_all``, asi que alli es un no-op.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "users" not in inspector.get_table_names():
        return

    existing = {col["name"] for col in inspector.get_columns("users")}
    for column, ddl in _USER_PROFILE_COLUMNS.items():
        if column not in existing:
            with _engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN {column} {ddl}"))
            logger.info("Migracion M88: anadida columna users.%s", column)


def _migrate_users_verified_column() -> None:
    """Anade ``users.is_verified`` a una base ya creada (M89).

    Mismo contrato que las demas migraciones ligeras: solo agrega la columna si
    falta, nunca reescribe una fila. Toda cuenta existente queda sin verificar
    (``0``), que es el valor seguro: la insignia no se hereda.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "users" not in inspector.get_table_names():
        return

    existing = {col["name"] for col in inspector.get_columns("users")}
    if "is_verified" not in existing:
        with _engine.begin() as conn:
            conn.execute(
                text("ALTER TABLE users ADD COLUMN is_verified BOOLEAN DEFAULT 0")
            )
        logger.info("Migracion M89: anadida columna users.is_verified")


#: Columnas sociales (M90) que se anaden a ``users`` en una base ya creada.
#: Los tres contadores nacen en ``0``, nunca en un valor inventado: la cabecera
#: de perfil no puede mostrar seguidores que nadie ha ganado.
_USER_SOCIAL_COLUMNS: dict[str, str] = {
    "is_private": "BOOLEAN DEFAULT 0",
    "followers_count": "INTEGER DEFAULT 0",
    "following_count": "INTEGER DEFAULT 0",
    "likes_received_count": "INTEGER DEFAULT 0",
    #: M94: ultima apertura del centro de notificaciones. Nula = nunca abierto.
    "notifications_seen_at": "DATETIME",
    #: M94: huella de dispositivo declarada por el cliente (cabecera opaca).
    "device_fingerprint": "VARCHAR(64) DEFAULT ''",
    #: Antifraude: IP de origen del alta, para el tope por host y dia.
    "signup_ip": "VARCHAR(64) DEFAULT ''",
    #: M101: identificador estable de Google (``sub``) para "Entrar con Google".
    "google_sub": "VARCHAR(64) DEFAULT ''",
    #: M105: permiso de moderacion. Nace en falso para toda cuenta existente:
    #: el permiso no se hereda al migrar.
    "is_moderator": "BOOLEAN DEFAULT 0",
    #: M105: fin del silencio (UTC). Nula = puede publicar.
    "muted_until": "DATETIME",
    #: M105: motivo declarado del silencio.
    "mute_reason": "VARCHAR(200) DEFAULT ''",
}


def _migrate_users_social_columns() -> None:
    """Anade a ``users`` las columnas sociales de M90. Idempotente."""
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "users" not in inspector.get_table_names():
        return

    existing = {col["name"] for col in inspector.get_columns("users")}
    for column, ddl in _USER_SOCIAL_COLUMNS.items():
        if column not in existing:
            with _engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN {column} {ddl}"))
            logger.info("Migracion M90: anadida columna users.%s", column)


#: Columnas del ``@`` editable (M131). Se agregan solo si faltan; la asignacion
#: de valores se hace despues, con una transaccion aparte, para no reescribir
#: filas durante el DDL.
_USER_HANDLE_COLUMNS: dict[str, str] = {
    "handle": "VARCHAR(24) DEFAULT ''",
    "handle_updated_at": "DATETIME",
}


def _migrate_users_handle_columns() -> None:
    """Anade ``handle`` y ``handle_updated_at`` y rellena las cuentas antiguas.

    Las cuentas anteriores a M131 mostraban la parte local del correo como
    ``@``. Al migrar se les asigna un identificador unico derivado de ese mismo
    texto, sin tocar el correo ni el nombre publico. El indice es parcial: las
    filas con ``handle=''`` no compiten, y la espera de 30 dias empieza en
    ``NULL`` para que la primera eleccion siga siendo libre.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "users" not in inspector.get_table_names():
        return

    existing = {col["name"] for col in inspector.get_columns("users")}
    for column, ddl in _USER_HANDLE_COLUMNS.items():
        if column not in existing:
            with _engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN {column} {ddl}"))
            logger.info("Migracion M131: anadida columna users.%s", column)

    _backfill_user_handles()
    _ensure_users_handle_index()


def _backfill_user_handles() -> None:
    """Asigna un ``@`` unico a cada cuenta que aun no tenga uno."""
    from . import accounts

    session = SessionLocal()
    try:
        rows = session.execute(select(User).where(User.handle == "")).scalars().all()
        if not rows:
            return
        taken = {
            str(value).lower()
            for value in session.execute(
                select(User.handle).where(User.handle != "")
            ).scalars()
            if value
        }
        for user in rows:
            candidate = accounts.unique_handle(accounts.handle_seed(user), taken)
            user.handle = candidate
            taken.add(candidate)
        session.commit()
        logger.info("Migracion M131: asignado @ a %s cuentas.", len(rows))
    finally:
        session.close()


def _ensure_users_handle_index() -> None:
    """Crea el indice unico parcial del ``@`` si no existe."""
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    names = {index["name"] for index in inspector.get_indexes("users")}
    if "uq_users_handle" in names:
        return
    with _engine.begin() as conn:
        duplicates = conn.execute(
            text(
                "SELECT handle, COUNT(*) AS n FROM users "
                "WHERE handle <> '' GROUP BY handle HAVING COUNT(*) > 1"
            )
        ).all()
        if duplicates:
            logger.error(
                "Migracion M131: hay handles duplicados; no se crea el indice unico."
            )
            return
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_handle "
                "ON users (handle) WHERE handle <> ''"
            )
        )
    logger.info("Migracion M131: creado indice unico de users.handle.")


def _migrate_users_presence_column() -> None:
    """Anade ``users.last_seen_at`` a una base ya creada. Idempotente.

    Nace en ``NULL``: ninguna cuenta existente se declara en linea por el mero
    hecho de migrar. La primera peticion autenticada escribira su marca.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "users" not in inspector.get_table_names():
        return

    existing = {col["name"] for col in inspector.get_columns("users")}
    if "last_seen_at" not in existing:
        with _engine.begin() as conn:
            conn.execute(text("ALTER TABLE users ADD COLUMN last_seen_at DATETIME"))
        logger.info("Presencia: anadida columna users.last_seen_at")


def _migrate_conversation_participants_delivery_column() -> None:
    """Anade ``conversation_participants.last_delivered_at``. Idempotente.

    Nace en ``NULL``: los mensajes anteriores a la migracion no se inventan como
    entregados. El primer GET del hilo o el envio a una cuenta en linea lo
    rellenan.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "conversation_participants" not in inspector.get_table_names():
        return

    existing = {col["name"] for col in inspector.get_columns("conversation_participants")}
    if "last_delivered_at" not in existing:
        with _engine.begin() as conn:
            conn.execute(
                text(
                    "ALTER TABLE conversation_participants "
                    "ADD COLUMN last_delivered_at DATETIME"
                )
            )
        logger.info(
            "Chat: anadida columna conversation_participants.last_delivered_at"
        )


_CHAT_VOICE_COLUMNS: dict[str, str] = {
    "audio_url": "VARCHAR(255) DEFAULT ''",
    "audio_duration_ms": "INTEGER NOT NULL DEFAULT 0",
}


def _migrate_chat_voice_columns() -> None:
    """Anade las columnas de notas de voz a los dos chats. Idempotente.

    Los mensajes anteriores quedan con ``audio_url`` vacio y duracion cero: no
    se inventa audio donde solo habia texto.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    tables = set(inspector.get_table_names())
    for table in ("chat_messages", "space_messages"):
        if table not in tables:
            continue
        existing = {col["name"] for col in inspector.get_columns(table)}
        for column, ddl in _CHAT_VOICE_COLUMNS.items():
            if column not in existing:
                with _engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
                logger.info("Chat: anadida columna %s.%s", table, column)


_CHAT_REPLY_COLUMNS: dict[str, str] = {
    "reply_to_id": "INTEGER",
}


def _migrate_chat_reply_columns() -> None:
    """Anade la cita de mensajes a los dos chats. Idempotente.

    Los mensajes anteriores quedan sin cita (``NULL``): no se inventa una
    respuesta que nadie escribio.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    tables = set(inspector.get_table_names())
    for table in ("chat_messages", "space_messages"):
        if table not in tables:
            continue
        existing = {col["name"] for col in inspector.get_columns(table)}
        for column, ddl in _CHAT_REPLY_COLUMNS.items():
            if column not in existing:
                with _engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
                logger.info("Chat: anadida columna %s.%s", table, column)


def _migrate_chat_cipher_column() -> None:
    """Anade ``chat_messages.body_cipher`` para el sobre E2E. Idempotente."""
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "chat_messages" not in set(inspector.get_table_names()):
        return
    existing = {col["name"] for col in inspector.get_columns("chat_messages")}
    if "body_cipher" not in existing:
        with _engine.begin() as conn:
            conn.execute(
                text("ALTER TABLE chat_messages ADD COLUMN body_cipher TEXT DEFAULT ''")
            )
        logger.info("Chat: anadida columna chat_messages.body_cipher")


def _scrub_crypto_device_private_keys() -> None:
    """Elimina registros E2E que guardaron la clave privada por error.

    La clave privada nunca debe salir del dispositivo. Una fila con ``d`` es
    una credencial expuesta: se borra y el cliente vuelve a registrar solo su
    clave publica al iniciar sesion.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "crypto_devices" not in set(inspector.get_table_names()):
        return
    with _engine.begin() as conn:
        result = conn.execute(
            text("DELETE FROM crypto_devices WHERE public_key LIKE '%\"d\":%'")
        )
        if result.rowcount:
            logger.warning(
                "E2E: borrados %s dispositivos con clave privada filtrada.",
                result.rowcount,
            )


#: Columnas de la publicacion (M90) que se anaden a ``social_posts``.
#: ``likes_added`` es ``NULL`` por defecto, no ``0``: "no habla de likes" y
#: "entrego cero likes" son estados distintos y la vista los pinta distinto.
_SOCIAL_POST_COLUMNS: dict[str, str] = {
    "likes_added": "INTEGER",
    "current_likes": "INTEGER DEFAULT 0",
    "rank_icon_url": "VARCHAR(255) DEFAULT ''",
    "is_official": "BOOLEAN DEFAULT 0",
    "allow_feed_publish": "BOOLEAN DEFAULT 0",
    "visibility": "VARCHAR(12) NOT NULL DEFAULT 'public'",
    # --- M105: moderacion --- #
    #: Archivada por un moderador. Nula = visible. Se distingue de ``deleted_at``.
    "archived_at": "DATETIME",
    #: Quien la archivo, para rendir cuentas.
    "archived_by_id": "INTEGER",
    #: Motivo declarado del archivado.
    "archived_reason": "VARCHAR(200) DEFAULT ''",
    # --- M130: reproducciones verificadas --- #
    "view_count": "INTEGER NOT NULL DEFAULT 0",
}


def _migrate_social_posts_columns() -> None:
    """Anade a ``social_posts`` las columnas de M90. Idempotente."""
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "social_posts" not in inspector.get_table_names():
        return

    existing = {col["name"] for col in inspector.get_columns("social_posts")}
    for column, ddl in _SOCIAL_POST_COLUMNS.items():
        if column not in existing:
            with _engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE social_posts ADD COLUMN {column} {ddl}"))
            logger.info("Migracion M90: anadida columna social_posts.%s", column)


def _migrate_post_likes_columns() -> None:
    """Anade a ``post_likes`` la columna ``kind`` (M100). Idempotente.

    Las filas anteriores a M100 no tienen reaccion guardada: el DDL les deja
    ``'like'`` por defecto, que es exactamente la reaccion que eran. No se
    reescribe ninguna fila a mano.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "post_likes" not in inspector.get_table_names():
        return

    existing = {col["name"] for col in inspector.get_columns("post_likes")}
    if "kind" not in existing:
        with _engine.begin() as conn:
            conn.execute(
                text(
                    "ALTER TABLE post_likes ADD COLUMN kind "
                    "VARCHAR(16) NOT NULL DEFAULT 'like'"
                )
            )
        logger.info("Migracion M100: anadida columna post_likes.kind")


#: Columns M65 adds to ``api_clients``. Each entry is ``(name, ddl)``; the DDL is
#: applied with ``ALTER TABLE ... ADD COLUMN`` only when the column is missing,
#: so running ``init_db`` twice is a no-op and existing rows are never touched.
_API_CLIENT_LICENSE_COLUMNS: dict[str, str] = {
    "plan_tier": "VARCHAR(32) DEFAULT ''",
    "license_status": "VARCHAR(16) DEFAULT 'active'",
    "daily_limit": "INTEGER DEFAULT 0",
    "likes_reserved_today": "INTEGER DEFAULT 0",
    "quota_day": "VARCHAR(10) DEFAULT ''",
    "expires_at": "DATETIME",
    "updated_at": "DATETIME",
    # M115: licencia mayorista ligada a una cuenta web y marca de emision.
    "owner_user_id": "INTEGER",
    "key_issued_at": "DATETIME",
}


def _migrate_post_engagement_tables() -> None:
    """Crea ``post_saves`` y ``post_shares`` en una base ya existente (M101).

    ``create_all`` solo crea tablas ausentes, no las anade a un esquema viejo
    cuando la tabla no existia al arrancar: por eso las tablas nuevas de una
    mision necesitan su propio paso. Es idempotente: ``CREATE TABLE IF NOT
    EXISTS`` no toca una tabla que ya esta, y no reescribe ni una fila. Las
    bases nuevas las traen de ``create_all``, asi que alli es un no-op.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    names = set(inspector.get_table_names())
    # ``Base.metadata.create_all`` ya las habra creado en una base nueva; aqui
    # solo se cubre el caso de una base que ya existia antes de esta mision.
    for table in (
        PostSave.__table__,
        PostShare.__table__,
        PostView.__table__,
        PhotoView.__table__,
        CommentLike.__table__,
    ):
        if table.name not in names:
            table.create(bind=_engine, checkfirst=True)
            logger.info("Migracion M101: creada tabla %s", table.name)


def _migrate_post_media_columns() -> None:
    """Anade ``blurhash`` a ``post_media`` en una base ya existente."""
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "post_media" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("post_media")}
    if "blurhash" not in existing:
        with _engine.begin() as conn:
            conn.execute(
                text(
                    "ALTER TABLE post_media "
                    "ADD COLUMN blurhash VARCHAR(100) NOT NULL DEFAULT ''"
                )
            )
        logger.info("Migracion ADR-0011: anadida columna post_media.blurhash")


def _migrate_photo_views_columns() -> None:
    """Anade ``photo_index`` a ``photo_views`` y mueve la clave unica.

    La primera version de la tabla deduplicaba por publicacion; el contador es
    por foto, asi que la unicidad pasa a incluir ``photo_index``. Las filas
    historicas quedan en la foto 0, que es la unica que existia entonces.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "photo_views" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("photo_views")}
    if "photo_index" not in existing:
        with _engine.begin() as conn:
            conn.execute(
                text(
                    "ALTER TABLE photo_views "
                    "ADD COLUMN photo_index INTEGER NOT NULL DEFAULT 0"
                )
            )
        logger.info("Migracion ADR-0011: anadida columna photo_views.photo_index")
    with _engine.begin() as conn:
        conn.execute(text("DROP INDEX IF EXISTS uq_photo_views_day"))
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_photo_views_photo_day "
                "ON photo_views (post_id, photo_index, viewer_key, day)"
            )
        )


def _migrate_moderation_tables() -> None:
    """Crea ``moderation_actions`` en una base ya existente (M105).

    Mismo contrato que ``_migrate_post_engagement_tables``: ``create_all`` no
    anade una tabla nueva a un esquema viejo, asi que cada tabla de una mision
    necesita su paso. Idempotente y no destructivo.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    names = set(inspector.get_table_names())
    if ModerationAction.__table__.name not in names:
        ModerationAction.__table__.create(bind=_engine, checkfirst=True)
        logger.info("Migracion M105: creada tabla %s", ModerationAction.__table__.name)


_VIDEO_RIGHTS_COLUMNS: dict[str, str] = {
    "rights_declared_at": "DATETIME",
    "audio_muted": "BOOLEAN NOT NULL DEFAULT 0",
    "restricted": "BOOLEAN NOT NULL DEFAULT 0",
}


def _migrate_video_rights() -> None:
    """Anade derechos de autor sobre video propio a una base existente (M123).

    Dos columnas por tabla y dos tablas nuevas. No borra ni reescribe nada: las
    filas historicas quedan sin declaracion y sin moderar, que es la verdad.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    names = set(inspector.get_table_names())
    for table in ("social_posts", "stories"):
        if table not in names:
            continue
        existing = {col["name"] for col in inspector.get_columns(table)}
        for column, ddl in _VIDEO_RIGHTS_COLUMNS.items():
            if column not in existing:
                with _engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
                logger.info("Migracion M123: anadida columna %s.%s", table, column)
    for model in (VideoRightsDeclaration, CopyrightClaim):
        if model.__tablename__ not in names:
            model.__table__.create(bind=_engine, checkfirst=True)
            logger.info("Migracion M123: creada tabla %s", model.__tablename__)


def _migrate_community_spaces_invite_code() -> None:
    """Anade ``invite_code`` a ``community_spaces`` en una base existente.

    El codigo nace vacio para las filas historicas; el endpoint de gestion lo
    genera la primera vez que se pide. Idempotente y no destructivo.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "community_spaces" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("community_spaces")}
    with _engine.begin() as conn:
        if "invite_code" not in existing:
            conn.execute(
                text(
                    "ALTER TABLE community_spaces "
                    "ADD COLUMN invite_code VARCHAR(32) NOT NULL DEFAULT ''"
                )
            )
            logger.info("Migracion invitaciones: anadida community_spaces.invite_code")
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_community_spaces_invite_code "
                "ON community_spaces (invite_code)"
            )
        )


def _migrate_password_reset_table() -> None:
    """Crea ``password_reset_challenges`` en una base ya existente.

    ``create_all`` no añade tablas nuevas a un esquema viejo. Idempotente y no
    destructivo: solo crea la tabla si falta, nunca toca datos de usuarios.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if PasswordResetChallenge.__tablename__ not in set(inspector.get_table_names()):
        PasswordResetChallenge.__table__.create(bind=_engine, checkfirst=True)
        logger.info(
            "Migracion password-reset: creada tabla %s",
            PasswordResetChallenge.__tablename__,
        )


def _migrate_api_clients_license_columns() -> None:
    """Add the M65 license columns to an existing ``api_clients`` table.

    Non-destructive and idempotent: it only adds missing columns, never drops or
    rewrites one, and never touches a row's data. Databases created fresh by
    ``create_all`` already have these columns, so this is a no-op there. The
    ``CHECK`` constraints that guard the counters are declared on the model, so
    fresh databases get them; SQLite cannot add a constraint to an existing
    table without rebuilding it, and rebuilding would rewrite user data, so
    existing databases keep the application-level guard in :mod:`app.licenses`
    instead. That difference is documented in ``docs/MISSION65_LICENSES.md``.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if "api_clients" not in inspector.get_table_names():
        return

    existing = {col["name"] for col in inspector.get_columns("api_clients")}
    for column, ddl in _API_CLIENT_LICENSE_COLUMNS.items():
        if column not in existing:
            with _engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE api_clients ADD COLUMN {column} {ddl}"))
            logger.info("Migracion M65: anadida columna api_clients.%s", column)
    with _engine.begin() as conn:
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_api_clients_owner_user_id "
                "ON api_clients (owner_user_id)"
            )
        )


def _ensure_idempotency_unique_index() -> None:
    """Create the partial unique index on ``idempotency_key`` if missing.

    Refuses to proceed when the existing data would violate it: duplicates are
    reported (as counts and salted hashes, never as raw keys) and the caller is
    told to resolve them. No rows are ever deleted or rewritten here.
    """
    from sqlalchemy import inspect

    inspector = inspect(_engine)
    if IDEMPOTENCY_INDEX_NAME in {ix["name"] for ix in inspector.get_indexes("like_requests")}:
        return  # already present; re-running is a no-op

    duplicates = _find_duplicate_idempotency_keys()
    if duplicates:
        preview = ", ".join(
            f"{digest} (x{count})" for digest, count in duplicates[:10]
        )
        raise RuntimeError(
            "No se puede crear el indice unico de idempotencia: existen "
            f"{len(duplicates)} clave(s) duplicada(s) en like_requests. "
            "Resuelve los duplicados manualmente; la migracion no borra datos. "
            f"Claves (huella SHA-256, no el valor): {preview}"
        )

    with _engine.begin() as conn:
        conn.execute(
            text(
                f"CREATE UNIQUE INDEX IF NOT EXISTS {IDEMPOTENCY_INDEX_NAME} "
                "ON like_requests (idempotency_key) "
                "WHERE idempotency_key != ''"
            )
        )
    logger.info("Creado indice unico parcial %s", IDEMPOTENCY_INDEX_NAME)


def _find_duplicate_idempotency_keys() -> list[tuple[str, int]]:
    """Return ``(sha256_prefix, count)`` for each duplicated non-empty key.

    The raw key is never returned, so a conflict report cannot leak whatever a
    caller chose to send as an idempotency key.
    """
    import hashlib

    with _engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT idempotency_key, COUNT(*) AS n FROM like_requests "
                "WHERE idempotency_key != '' "
                "GROUP BY idempotency_key HAVING COUNT(*) > 1"
            )
        ).all()
    out: list[tuple[str, int]] = []
    for key, count in rows:
        digest = hashlib.sha256(str(key).encode("utf-8")).hexdigest()[:12]
        out.append((digest, int(count)))
    return out


def get_session() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def current_database_url() -> str:
    """URL del motor vivo; ``reset_engine`` la cambia en pruebas."""
    return str(_engine.url)


def reset_engine(database_url: str) -> None:
    """Rebind the engine. Used by tests to point at a throwaway database."""
    global _engine, SessionLocal
    _engine = _build_engine(database_url)
    SessionLocal = sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False)
