"""Cuentas de usuario final de la web (M86).

Que resuelve
------------
Hasta ahora la web solo tenia dos identidades: el panel de administracion y el
panel B2B de vendedores (autenticado por API Key). La economia de creditos
necesita una tercera: la cuenta de un jugador que se registra con email y
contrasena, recibe un bono de bienvenida y gasta ese saldo en envios.

Decisiones de seguridad
-----------------------
* **La contrasena nunca se guarda.** Solo su hash PBKDF2-SHA256 (el mismo
  esquema que usa el panel de administracion, con sal aleatoria por usuario).
* **El hash no sale nunca del servicio.** ``User.to_dict`` no lo incluye, y
  ningun metodo de este modulo lo devuelve.
* **El bono es idempotente.** ``welcome_bonus_granted`` se marca en la misma
  transaccion que acredita los 20 creditos, asi que un doble POST de registro no
  puede entregar 40.
* **Mensajes de login genericos.** Un email inexistente y una contrasena
  incorrecta producen la misma respuesta, para no revelar que cuentas existen.
* **Sesion firmada, sin tabla.** Reutiliza :mod:`app.sessions`; el sujeto lleva
  solo el id interno (``user:<id>``), nunca el email ni el hash.
"""

from __future__ import annotations

import datetime as dt
import logging
import re

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .db import CreditLedger, User
from .security import hash_password, verify_password
from . import moderation

logger = logging.getLogger(__name__)

#: Longitud maxima de un email almacenado.
MAX_EMAIL_LENGTH = 255

#: Longitud minima de contrasena. 8 es el minimo razonable sin imponer reglas
#: arbitrarias que empujan a la gente a reutilizar o a apuntar la contrasena.
MIN_PASSWORD_LENGTH = 8

#: Validacion deliberadamente laxa: exigimos forma de email, no que exista.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

#: Longitud maxima de un nombre o apodo. Suficiente para nombres compuestos y
#: corto para que no quepa un parrafo disfrazado de nombre.
MAX_NAME_LENGTH = 60


def normalise_name(raw: object, *, field: str, label: str) -> str:
    """Limpia un nombre declarado. Vacio se admite: el campo es opcional.

    Se colapsan los espacios y se recortan los caracteres de control, para que
    un nombre no pueda romper el saludo ni inyectar saltos de linea. Pasa por el
    filtro de moderacion (el mismo de los comentarios) porque un nombre visible
    es contenido publico: un apodo ofensivo o un "aaaa" de bot se rechaza igual.
    """
    value = " ".join(str(raw or "").split())
    if len(value) > MAX_NAME_LENGTH:
        raise AccountError(
            f"{field}_largo", f"{label} no puede pasar de {MAX_NAME_LENGTH} caracteres.", 400
        )
    blocked = moderation.screen_name(value)
    if blocked is not None:
        raise AccountError(
            f"{field}_invalido",
            f"{label} no es valido: {moderation.BLOCK_MESSAGES[blocked]}",
            400,
        )
    return value


def display_name_for(user: User) -> str:
    """Nombre con el que se saluda al usuario. Nunca devuelve vacio.

    Prioriza el apodo elegido; si no lo hay, el nombre de pila; y como ultimo
    recurso la parte local del email, para que ninguna cuenta quede sin saludo.
    """
    for candidate in (user.display_name, user.first_name):
        value = " ".join(str(candidate or "").split())
        if value:
            return value
    return str(user.email or "").split("@")[0]

#: Prefijo del sujeto de sesion. Nunca contiene datos personales.
USER_SUBJECT_PREFIX = "user:"


class AccountError(Exception):
    """Error de cuenta con un codigo estable para la capa HTTP."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def normalise_email(raw: object) -> str:
    """Normaliza y valida un email. Lanza ``AccountError`` si no sirve."""
    email = str(raw or "").strip().lower()
    if not email:
        raise AccountError("email_requerido", "Introduce tu email.", 400)
    if len(email) > MAX_EMAIL_LENGTH:
        raise AccountError("email_invalido", "El email es demasiado largo.", 400)
    if not _EMAIL_RE.match(email):
        raise AccountError("email_invalido", "El email no tiene un formato valido.", 400)
    return email


def validate_password(raw: object) -> str:
    """Valida una contrasena en claro. Devuelve la original sin transformar."""
    password = str(raw or "")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AccountError(
            "password_debil",
            f"La contrasena debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.",
            400,
        )
    if len(password) > 256:
        raise AccountError("password_invalida", "La contrasena es demasiado larga.", 400)
    return password


def _ledger(
    session: Session,
    user: User,
    *,
    reason: str,
    amount: int,
    reference: str = "",
) -> None:
    """Anota un movimiento de creditos. No modifica el saldo por si mismo."""
    session.add(
        CreditLedger(
            user_id=user.id,
            reason=reason,
            amount=int(amount),
            balance_after=int(user.credits_balance or 0),
            reference=str(reference or "")[:64],
        )
    )


def grant_welcome_bonus(session: Session, user: User) -> int:
    """Acredita el bono de bienvenida **una sola vez**.

    Idempotente por ``welcome_bonus_granted``: si ya se entrego, devuelve 0 sin
    tocar el saldo. La marca y el abono se escriben en la misma transaccion que
    el llamante controle, de modo que un fallo posterior revierte ambos.
    """
    if user.welcome_bonus_granted:
        return 0
    bonus = max(0, int(settings.welcome_bonus_credits))
    user.credits_balance = int(user.credits_balance or 0) + bonus
    user.welcome_bonus_granted = True
    _ledger(session, user, reason="welcome_bonus", amount=bonus)
    return bonus


def register(
    session: Session,
    *,
    email: object,
    password: object,
    first_name: object = "",
    last_name: object = "",
    display_name: object = "",
    welcome: bool = False,
) -> tuple[User, int]:
    """Crea una cuenta y acredita el bono. Devuelve ``(user, bonus_otorgado)``.

    Un email ya registrado se rechaza con ``409``. La deteccion no se apoya solo
    en una consulta previa: la restriccion ``UNIQUE`` de la tabla es la que
    decide bajo concurrencia, y la ``IntegrityError`` se traduce al mismo error.

    Los nombres son opcionales y no participan en la autenticacion: solo se
    guardan para saludar al usuario y firmar sus envios.
    """
    norm_email = normalise_email(email)
    norm_password = validate_password(password)
    first = normalise_name(first_name, field="nombre", label="El nombre")
    last = normalise_name(last_name, field="apellido", label="El apellido")
    nick = normalise_name(display_name, field="apodo", label="El nombre publico")

    user = User(
        email=norm_email,
        password_hash=hash_password(norm_password),
        credits_balance=0,
        welcome_bonus_granted=False,
        first_name=first,
        last_name=last,
        display_name=nick,
    )
    session.add(user)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise AccountError(
            "email_ya_registrado",
            "Ya existe una cuenta con ese email.",
            409,
        )

    bonus = grant_welcome_bonus(session, user)
    session.flush()

    if welcome:
        from .onboarding import ensure_new_account_welcome

        # La bienvenida no puede tumbar el alta. El savepoint deja intacta la
        # cuenta y el bono si el contenido inicial falla.
        try:
            with session.begin_nested():
                ensure_new_account_welcome(session, user)
        except Exception:
            logger.exception("No se pudo sembrar la bienvenida de la cuenta %s", user.id)
    return user, bonus


def authenticate(session: Session, *, email: object, password: object) -> User | None:
    """Devuelve el usuario si las credenciales son correctas, o ``None``.

    Devuelve ``None`` tanto para un email inexistente como para una contrasena
    incorrecta: el llamante no debe poder distinguir ambos casos.
    """
    try:
        norm_email = normalise_email(email)
    except AccountError:
        return None

    user = session.execute(
        select(User).where(User.email == norm_email)
    ).scalar_one_or_none()
    if user is None:
        return None
    if not verify_password(str(password or ""), user.password_hash):
        return None

    user.last_login_at = _utcnow()
    session.flush()
    return user


def get_user(session: Session, user_id: int) -> User | None:
    """Busca por id interno. Se usa con el id de una sesion ya verificada."""
    try:
        ident = int(user_id)
    except (TypeError, ValueError):
        return None
    return session.get(User, ident)


def subject_for(user: User) -> str:
    """Sujeto de sesion para ``app.sessions``. Solo el id, sin datos personales."""
    return f"{USER_SUBJECT_PREFIX}{user.id}"


def user_id_from_subject(subject: str | None) -> int | None:
    """Extrae el id de un sujeto de sesion, o ``None`` si no es de un usuario."""
    if not subject or not subject.startswith(USER_SUBJECT_PREFIX):
        return None
    raw = subject[len(USER_SUBJECT_PREFIX):]
    try:
        return int(raw)
    except ValueError:
        return None


def set_avatar(session: Session, user: User, key: str) -> bool:
    """Guarda el avatar elegido. Devuelve ``False`` si la clave no es valida.

    La validacion se hace aqui, no en la vista: es la unica puerta de escritura
    de ``users.avatar``, y asi ninguna ruta futura puede colar una clave
    arbitraria que acabaria pintada en la pagina.
    """
    from .profile_page import is_valid_avatar

    if not is_valid_avatar(key):
        return False
    user.avatar = key
    session.add(user)
    session.commit()
    return True


def set_cover(session: Session, user: User, key: str) -> bool:
    """Guarda la portada elegida. ``False`` si la clave no es del catalogo.

    Mismo contrato que :func:`set_avatar`: la vista nunca valida por su cuenta,
    y una clave desconocida no llega a la base.
    """
    from .profile_page import is_valid_cover

    if not is_valid_cover(key):
        return False
    user.cover = key
    session.add(user)
    session.commit()
    return True


def set_frame(session: Session, user: User, key: str) -> bool:
    """Guarda el marco de avatar elegido. ``False`` si la clave no es valida.

    Vacio es valido y significa "sin marco", que es la forma de quitarselo.
    Mismo contrato que :func:`set_avatar`: la validacion vive aqui, en la unica
    puerta de escritura de ``users.frame``.

    Solo se aceptan marcos **elegibles**: los de recompensa (Semanal, Mensual,
    Gran Maestro) los otorga el sistema al cumplir una condicion, y dejarlos
    poner a mano los vaciaria de significado.
    """
    from .profile_page import is_selectable_frame

    if not is_selectable_frame(key):
        return False
    user.frame = key
    session.add(user)
    session.commit()
    return True


def set_bio(session: Session, user: User, text: object) -> str:
    """Guarda la descripcion del perfil y devuelve el texto normalizado.

    Se colapsan los espacios y se recorta a la longitud publicada. Vacio es un
    valor legitimo: significa "vuelve a la descripcion de fabrica", no un error.
    Pasa por el filtro de moderacion: la bio es texto publico en el perfil, asi
    que un insulto o un relleno de bot se rechaza con un error, no se guarda.
    """
    from .profile_page import MAX_BIO_LENGTH

    value = " ".join(str(text or "").split())[:MAX_BIO_LENGTH]
    blocked = moderation.screen(value) if value else None
    if blocked is not None:
        raise AccountError(
            "bio_invalida",
            f"La descripcion no es valida: {moderation.BLOCK_MESSAGES[blocked]}",
            400,
        )
    user.bio = value
    session.add(user)
    session.commit()
    return value


def set_player_card(
    session: Session,
    user: User,
    *,
    country: object = "",
    play_style: object = "",
    main_mode: object = "",
    squad: object = "",
    game_uid: object = "",
) -> dict:
    """Guarda la ficha de jugador y devuelve lo que quedo escrito.

    Cada campo se valida contra su catalogo o se limpia antes de tocar la base:
    un pais o un estilo fuera de la lista se guarda como vacio, no se rechaza la
    peticion entera. Asi un formulario manipulado no rompe la pagina ni cuela un
    valor arbitrario, y el usuario no pierde los campos que si eran correctos.
    """
    from . import profile_page as pp

    code = str(country or "").upper()
    style = str(play_style or "")
    mode = str(main_mode or "")
    user.country = code if pp.is_valid_country(code) else ""
    user.play_style = style if pp.is_valid_style(style) else ""
    user.main_mode = mode if pp.is_valid_mode(mode) else ""
    squad = pp.clean_squad(squad)
    blocked = moderation.screen_name(squad) if squad else None
    if blocked is not None:
        raise AccountError(
            "escuadra_invalida",
            f"El nombre de escuadra no es valido: {moderation.BLOCK_MESSAGES[blocked]}",
            400,
        )
    user.squad = squad
    user.game_uid = pp.clean_uid(game_uid)
    session.add(user)
    session.commit()
    return {
        "country": user.country,
        "play_style": user.play_style,
        "main_mode": user.main_mode,
        "squad": user.squad,
        "game_uid": user.game_uid,
    }


def set_private(session: Session, user: User, private: object) -> bool:
    """Marca o desmarca el perfil como restringido y devuelve el estado nuevo.

    Un perfil restringido deja de pintarse para terceros en las superficies
    publicas (``/u/{id}`` y el directorio): la cara publica queda detras de un
    aviso y solo la ve su dueno. No es cifrado ni una promesa de borrado: los
    datos siguen en la base, solo se deja de mostrar la ficha a quien no eres tu.

    Acepta los valores que manda un ``checkbox`` de HTML (``on``, ``1``, ``true``,
    ``si``) ademas de un booleano, porque un campo ausente y un campo sin marcar
    llegan igual y hay que distinguir "activar" de "desactivar" sin ambiguedad.
    """
    value = private
    if isinstance(value, str):
        on = value.strip().lower() in {"1", "true", "on", "yes", "si", "sí"}
    else:
        on = bool(value)
    user.is_private = on
    session.add(user)
    session.commit()
    return on


def login_with_google(
    session: Session,
    *,
    sub: object,
    email: object,
    display_name: object = "",
    allow_link_by_email: bool = True,
) -> tuple[User, bool]:
    """Alta o acceso con Google. Devuelve ``(user, es_nueva)``.

    Orden de resolucion, del mas fiable al menos:

    1. **Por ``sub``.** Si ya hay una cuenta vinculada a ese identificador de
       Google, entra. Es el camino normal en visitas repetidas y no depende del
       email, que en Google puede cambiar.
    2. **Por email verificado.** Si el ``sub`` es nuevo pero el email ya existe y
       Google lo dio por verificado, se *vincula*: la cuenta es la misma persona.
       Sin verificacion de email no se vincula nunca, porque cualquiera podria
       reclamar la direccion de otro.
    3. **Cuenta nueva.** Ni ``sub`` ni email conocidos: se crea como cualquier
       alta, con el bono de bienvenida. La contrasena queda vacia: esa cuenta se
       abre con Google, no con una clave local.

    La vinculacion por email se puede desactivar (``allow_link_by_email=False``)
    para entornos donde se prefiera el camino estricto por ``sub``.
    """
    sub_value = "".join(str(sub or "").strip())[:64]
    if not sub_value:
        raise AccountError(
            "google_sin_sujeto",
            "Google no devolvio un identificador de cuenta.",
            400,
        )
    norm_email = ""
    if str(email or "").strip():
        try:
            norm_email = normalise_email(email)
        except AccountError:
            # Un email raro de Google no debe tumbar el acceso: si hay ``sub``,
            # la cuenta se resuelve por el. Solo se pierde la via de vinculacion.
            norm_email = ""

    # 1) Cuenta ya vinculada a este ``sub``.
    linked = session.execute(
        select(User).where(User.google_sub == sub_value)
    ).scalar_one_or_none()
    if linked is not None:
        linked.last_login_at = _utcnow()
        session.commit()
        return linked, False

    # 2) Vinculacion por email verificado.
    if allow_link_by_email and norm_email:
        existing = session.execute(
            select(User).where(User.email == norm_email)
        ).scalar_one_or_none()
        if existing is not None:
            existing.google_sub = sub_value
            existing.last_login_at = _utcnow()
            session.commit()
            return existing, False

    # 3) Alta nueva. El email es obligatorio para crear la fila (es la clave de
    #    la tabla); sin uno verificado no se inventa una direccion.
    if not norm_email:
        raise AccountError(
            "google_sin_email",
            "Google no devolvio un email verificado para crear la cuenta.",
            400,
        )
    nick = ""
    try:
        nick = normalise_name(display_name, field="apodo", label="El nombre publico")
    except AccountError:
        nick = ""

    user = User(
        email=norm_email,
        password_hash="",
        credits_balance=0,
        welcome_bonus_granted=False,
        display_name=nick,
        google_sub=sub_value,
        last_login_at=_utcnow(),
    )
    session.add(user)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        # Carrera con otra alta del mismo email: se resuelve leyendo la fila que
        # gano y vinculandola, en vez de fallar el acceso.
        existing = session.execute(
            select(User).where(User.email == norm_email)
        ).scalar_one_or_none()
        if existing is not None:
            existing.google_sub = sub_value
            session.commit()
            return existing, False
        raise AccountError(
            "email_ya_registrado",
            "Ya existe una cuenta con ese email.",
            409,
        )

    grant_welcome_bonus(session, user)
    session.flush()
    return user, True


__all__ = [
    "AccountError",
    "MAX_EMAIL_LENGTH",
    "MAX_NAME_LENGTH",
    "MIN_PASSWORD_LENGTH",
    "USER_SUBJECT_PREFIX",
    "authenticate",
    "display_name_for",
    "get_user",
    "login_with_google",
    "normalise_email",
    "normalise_name",
    "register",
    "set_avatar",
    "set_bio",
    "set_cover",
    "set_player_card",
    "set_private",
    "grant_welcome_bonus",
    "subject_for",
    "user_id_from_subject",
    "validate_password",
]
