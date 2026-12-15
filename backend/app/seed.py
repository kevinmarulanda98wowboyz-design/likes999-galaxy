"""Seeding oficial de GRIID.online: la cuenta de la casa y su bienvenida.

Que siembra y que **no** siembra
--------------------------------
Siembra la cuenta oficial (``is_verified=True``) y una publicacion de
bienvenida, para que la portada nunca arranque vacia. Ambas cosas son contenido
real de la plataforma: la cuenta es de la casa y el texto lo firma la casa.

Lo que **no** siembra es un "boost certificado de 9999 +6000". Ese numero seria
una entrega que el sistema no ha hecho: con ``dry_run`` activo y sin proveedor
autorizado no se envia ningun like, asi que anunciar un envio certificado de
6.000 likes seria exactamente el dato fabricado que ``test_m82`` y
``test_m86`` prohiben. La capacidad de pintar un desglose verde ``+N`` existe
(``feed_page`` la usa cuando ``likes_added`` es real); lo que no se hace es
inventar el dato al arrancar.

Todo es idempotente: ``init_db`` puede correr cien veces y sigue habiendo una
sola cuenta oficial y una sola bienvenida.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import accounts
from .brand import BRAND
from .db import SocialPost, Story, User

#: Correo de la cuenta oficial. Es una cuenta normal con la insignia puesta, no
#: un usuario especial: asi el feed la trata con el mismo codigo que a todas.
OFFICIAL_EMAIL = "oficial@griid.online"

#: Nombre publico de la cuenta oficial.
OFFICIAL_DISPLAY_NAME = f"{BRAND.name} Oficial"

#: Texto de bienvenida. Sin metricas: dice lo que la plataforma es y lo que no
#: promete, que es justo el contrato de honestidad del resto del sitio.
WELCOME_BODY = (
    f"Bienvenido a {BRAND.full_name}. Aqui la comunidad comparte sus partidas, "
    "sus rangos y sus envios. Sin metricas infladas: lo que ves es lo que hay."
)

#: Historias institucionales. Se refrescan en cada arranque para que la casa
#: tenga una historia activa sin duplicarla ni tocar las historias de usuarios.
OFFICIAL_STORIES: tuple[dict[str, str], ...] = (
    {
        "body": "GRIID 2.0 ya esta abierto. Explora clanes y clips de Free Fire.",
        "media_url": "/v2/assets/stitch/spaces/group-banner.jpg",
    },
    {
        "body": "Temporada activa: completa misiones reales y consulta tu saldo en la billetera.",
        "media_url": "/v2/assets/stitch/spaces/clan-banner.jpg",
    },
    {
        "body": "Comunidad GRIID: respeto, cero spam y contenido de Free Fire.",
        "media_url": "/v2/assets/stitch/avatar-3.png",
    },
)

#: Comunicados institucionales que acompanan a la bienvenida. Son contenido
#: real de la casa: no crean likes, comentarios ni actividad de usuarios.
OFFICIAL_POSTS: tuple[dict[str, str], ...] = (
    {
        "body": "Bienvenido a GRIID 2.0. Aquí encontrarás clanes, clips y una comunidad de Free Fire hecha para compartir. Explora, únete y publica tu primera jugada.",
        "media_url": "/v2/assets/stitch/griid-bienvenida-2.0.png",
    },
    {
        "body": "Novedades de la temporada: perfiles verificados, espacios de grupo y clan, chat táctico y un feed con publicaciones reales. Seguimos construyendo GRIID contigo.",
        "media_url": "/v2/assets/stitch/griid-novedades-temporada.png",
    },
    {
        "body": "Recompensas y planes: los créditos, misiones y beneficios se acreditan únicamente por actividad válida dentro de la plataforma. No hay premios automáticos ni métricas infladas.",
        "media_url": "/v2/assets/stitch/griid-recompensas-creditos.png",
    },
    {
        "body": "Comunidad GRIID: respeto, cero spam y contenido de Free Fire. Si ves algo que no cumple las normas, usa las herramientas de reporte para que el equipo lo revise.",
        "media_url": "/v2/assets/stitch/griid-comunidad-normas.png",
    },
)


def _official_account(session: Session) -> User | None:
    return session.execute(
        select(User).where(User.email == OFFICIAL_EMAIL)
    ).scalar_one_or_none()


def ensure_official_account(session: Session, *, commit: bool = True) -> User:
    """Crea la cuenta oficial si no existe y la devuelve. Idempotente.

    La cuenta nace verificada porque la insignia la otorga la plataforma a si
    misma como casa; no es un atajo para el usuario, que sigue sin poder
    concedersela (ver ``social_feed.set_verified``).

    ``commit=False`` deja la fila en la transaccion del llamante. Lo usa el
    alta de cuentas nuevas para sembrar la bienvenida sin cerrar su transaccion
    antes de tiempo.
    """
    user = _official_account(session)
    if user is not None:
        user.display_name = OFFICIAL_DISPLAY_NAME
        user.is_verified = True
        accounts.ensure_handle(session, user, preferred=OFFICIAL_DISPLAY_NAME)
        if commit:
            session.commit()
        else:
            session.flush()
        return user

    user = User(
        email=OFFICIAL_EMAIL,
        # Sin ``password_hash`` la cuenta no puede iniciar sesion: el login exige
        # una contrasena verificable y aqui no hay ninguna. Es la casa, no una
        # puerta trasera.
        display_name=OFFICIAL_DISPLAY_NAME,
        first_name=BRAND.name,
        bio=f"Cuenta oficial de {BRAND.full_name}.",
        avatar="",
        cover="",
        country="CO",
        is_verified=True,
        is_private=False,
    )
    session.add(user)
    session.flush()
    accounts.ensure_handle(session, user, preferred=OFFICIAL_DISPLAY_NAME)
    if commit:
        session.commit()
    else:
        session.flush()
    return user


def ensure_official_posts(session: Session, user: User) -> int:
    """Publica los comunicados que falten y sincroniza su medio. Devuelve cuantos inserto."""
    existing = {
        post.body: post
        for post in session.execute(
            select(SocialPost).where(
                SocialPost.user_id == user.id, SocialPost.is_official.is_(True)
            )
        ).scalars()
    }
    created = 0
    for item in OFFICIAL_POSTS:
        post = existing.get(item["body"])
        if post is not None:
            post.media_url = item["media_url"]
            continue
        session.add(
            SocialPost(
                user_id=user.id,
                body=item["body"],
                media_url=item["media_url"],
                is_official=True,
                allow_feed_publish=True,
                created_at=dt.datetime.now(dt.timezone.utc),
            )
        )
        created += 1
    session.commit()
    return created


def ensure_official_stories(session: Session, user: User) -> int:
    """Mantiene activas las historias de la casa. Idempotente por cuerpo."""
    now = dt.datetime.now(dt.timezone.utc)
    existing = {
        story.body: story
        for story in session.execute(
            select(Story).where(Story.user_id == user.id, Story.deleted_at.is_(None))
        ).scalars()
    }
    created = 0
    for item in OFFICIAL_STORIES:
        story = existing.get(item["body"])
        if story is not None:
            story.media_url = item["media_url"]
            story.created_at = now
            story.expires_at = now + dt.timedelta(hours=24)
            continue
        session.add(
            Story(
                user_id=user.id,
                body=item["body"],
                media_url=item["media_url"],
                created_at=now,
                expires_at=now + dt.timedelta(hours=24),
            )
        )
        created += 1
    session.commit()
    return created


def ensure_welcome_post(session: Session, user: User) -> SocialPost:
    """Publica la bienvenida una sola vez. Idempotente.

    La marca de "ya existe" es una publicacion oficial de esta cuenta: si la
    hay, no se vuelve a sembrar. Asi un reinicio de Render no duplica el feed.
    """
    existing = session.execute(
        select(SocialPost).where(
            SocialPost.user_id == user.id, SocialPost.is_official.is_(True)
        )
    ).scalars().first()
    if existing is not None:
        return existing

    post = SocialPost(
        user_id=user.id,
        body=WELCOME_BODY,
        is_official=True,
        allow_feed_publish=True,
        created_at=dt.datetime.now(dt.timezone.utc),
    )
    session.add(post)
    session.commit()
    return post


#: Cuentas semilla de la comunidad: la casa y tres
#: moderadores de apoyo. Son cuentas normales con la insignia puesta, para que
#: el directorio social y el widget de sugeridos no arranquen vacios. Igual que
#: la cuenta oficial, nacen **sin** ``password_hash``: no son una puerta trasera,
#: solo una cara y un nombre que la plataforma publica como suyos.
#:
#: No se les inventa actividad: sus contadores salen del grafo real (seguidores,
#: publicaciones), que empieza en cero y crece con el uso.
SEED_ACCOUNTS: tuple[dict[str, str], ...] = (
    {
        "email": "mod.brasil@griid.online",
        "display_name": "Moderacion BR",
        "first_name": "Moderacion",
        "last_name": "Brasil",
        "bio": "Moderador de apoyo de GRIID.online para la comunidad de Brasil.",
        "country": "BR",
    },
    {
        "email": "mod.andina@griid.online",
        "display_name": "Moderacion Andina",
        "first_name": "Moderacion",
        "last_name": "Andina",
        "bio": "Moderador de apoyo de GRIID.online para la region andina.",
        "country": "CO",
    },
    {
        "email": "mod.norte@griid.online",
        "display_name": "Moderacion Norte",
        "first_name": "Moderacion",
        "last_name": "Norte",
        "bio": "Moderador de apoyo de GRIID.online para Norteamerica.",
        "country": "US",
    },
)


def _seed_user(session: Session, spec: dict[str, str]) -> User | None:
    """Devuelve la cuenta semilla, creandola si falta. Idempotente por email."""
    existing = session.execute(
        select(User).where(User.email == spec["email"])
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    user = User(
        email=spec["email"],
        display_name=spec["display_name"],
        first_name=spec["first_name"],
        last_name=spec["last_name"],
        bio=spec["bio"],
        country=spec["country"],
        avatar="",
        cover="",
        is_verified=True,
        is_private=False,
    )
    session.add(user)
    session.flush()
    accounts.ensure_handle(session, user, preferred=spec["display_name"])
    session.commit()
    return user


def ensure_seed_accounts(session: Session) -> list[User]:
    """Crea las cuentas semilla que falten. Idempotente.

    Un reinicio de Render vuelve a llamar a ``seed``: el filtro por email evita
    que la comunidad se llene de duplicados en cada despliegue.
    """
    created: list[User] = []
    for spec in SEED_ACCOUNTS:
        user = _seed_user(session, spec)
        if user is not None:
            created.append(user)
    return created


def seed(session: Session) -> None:
    """Siembra todo lo oficial. Es el unico punto de entrada que llama ``init_db``."""
    user = ensure_official_account(session)
    ensure_welcome_post(session, user)
    ensure_official_posts(session, user)
    ensure_official_stories(session, user)
    ensure_seed_accounts(session)
    # Escaparate de demostracion, **apagado por defecto**. Encendido con
    # ``LIKES999_DEMO_SEED``, rellena el podio y el Pase Epico con un grafo real
    # de cuentas de demostracion para que el disco efimero de Render no deje el
    # Salon de la Fama en "Puesto libre". Se importa aqui dentro (y no arriba)
    # para no cargar el modulo en el camino normal, que es el apagado.
    from . import demo_seed

    if demo_seed.enabled():
        demo_seed.seed_demo(session)
