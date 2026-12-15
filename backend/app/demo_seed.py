"""Auto-seeding de demostracion (opt-in): rellena el podio y el Pase Epico.

Por que existe
--------------
Render sirve la base sobre un disco efimero: cada *redeploy* o *spin-down*
borra SQLite y el sitio vuelve a nacer vacio. Con la base vacia el Salon de la
Fama muestra sus tres "Puesto libre" y el Pase Epico su "Trono vacante", que es
honesto pero deja la vitrina en blanco justo cuando el visitante la mira.

Esta rutina rellena ese hueco **con hechos reales del grafo**, no con numeros
pegados: crea cuentas de demostracion, publicaciones, reacciones, seguimientos,
comentarios y referidos, y deja que el motor del podio
(:mod:`app.hall_of_fame`) y el del Pase Epico (:mod:`app.clips`) los midan como
medirian los de cualquier jugador. Nada se escribe a mano en el marcador.

Que se respeta (los invariantes del proyecto)
---------------------------------------------
* **Nada de metricas inventadas.** Ninguna publicacion sembrada declara
  ``likes_added``: no se ha entregado ningun like, asi que ese campo se queda en
  ``None``. Los "Me gusta" del podio son filas reales de ``PostLike``.
* **Las cuentas de demostracion no son puerta trasera.** Nacen sin
  ``password_hash``, igual que la cuenta de la casa en :mod:`app.seed`: no se
  puede iniciar sesion con ellas.
* **Idempotente.** Todo se busca por su clave natural (email, pareja de la
  reaccion, par de seguimiento, referido) antes de crear, asi que ``init_db``
  puede correr cien veces y el podio no se infla.

Como se enciende
----------------
Solo si ``LIKES999_DEMO_SEED`` es verdadero (por defecto **apagado**). Apagado,
el comportamiento es el de siempre: base honesta y vacia. Encendido, se siembra
el escaparate. Ver :func:`app.seed.seed`, que es el unico punto de entrada.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import accounts
from .config import settings
from .db import Follow, PostComment, PostLike, ReferralEvent, SocialPost, Story, User

#: Dominio de las cuentas de demostracion. Se distingue de ``griid.online``
#: (cuentas reales) a proposito: un vistazo al correo basta para saber que la
#: cuenta es del escaparate y no de una persona.
DEMO_DOMAIN = "demo.griid.online"

#: Horas de antiguedad con que nacen las cuentas de demostracion. El motor de
#: referidos (:mod:`app.missions`) exige una antiguedad minima para contar una
#: cuenta como "activa"; sembrar con fecha retrocedida hace que la categoria
#: Embajador tenga un podio real en el primer arranque en vez de esperar.
_ACCOUNT_AGE_HOURS = 72

#: Perfiles de elite del escaparate. El primero es el que encabeza el podio de
#: "Rey del Muro" (recibe mas reacciones); el orden de esta tabla decide quien
#: recibe cuantas, y por eso el podio sale estable entre arranques.
ELITE_PROFILES: tuple[dict[str, str], ...] = (
    {
        "email": f"zeta.elite99@{DEMO_DOMAIN}",
        "display_name": "ZETA_ELITE_99",
        "first_name": "Zeta",
        "last_name": "Elite",
        "bio": "Jugador de elite del escaparate de GRIID.online. Perfil de demostracion.",
        "country": "CO",
        "avatar": "nova",
        "frame": "granmaestro",
        "play_style": "rush",
        "main_mode": "BR",
        "squad": "ZETA",
    },
    {
        "email": f"vortex.ff@{DEMO_DOMAIN}",
        "display_name": "Vortex_FF",
        "first_name": "Vortex",
        "last_name": "FF",
        "bio": "Escuadra Vortex. Perfil de demostracion de GRIID.online.",
        "country": "BR",
        "avatar": "pulse",
        "frame": "mensual",
        "play_style": "sniper",
        "main_mode": "CS",
        "squad": "VORTEX",
    },
    {
        "email": f"nova.queen@{DEMO_DOMAIN}",
        "display_name": "Nova_Queen",
        "first_name": "Nova",
        "last_name": "Queen",
        "bio": "Reyna de la temporada. Perfil de demostracion de GRIID.online.",
        "country": "MX",
        "avatar": "vex",
        "frame": "semanal",
        "play_style": "support",
        "main_mode": "BR",
        "squad": "NOVA",
    },
)

#: Cuentas de apoyo: no compiten, existen para dar reacciones, seguimientos,
#: comentarios y referidos a las de elite. Sin ellas el grafo tendria nodos sin
#: aristas y el podio no tendria de donde contar.
SUPPORTER_EMAILS: tuple[str, ...] = (
    f"fan.uno@{DEMO_DOMAIN}",
    f"fan.dos@{DEMO_DOMAIN}",
    f"fan.tres@{DEMO_DOMAIN}",
    f"fan.cuatro@{DEMO_DOMAIN}",
    f"fan.cinco@{DEMO_DOMAIN}",
)


def _past(hours: int) -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)


def _current_week() -> str:
    """Semana ISO actual como ``YYYY-Www``.

    Se calcula aqui, con la misma formula que :func:`app.clips.current_week`,
    para que este modulo no dependa de ``clips``: el paquete de Termux no
    incluye ese modulo y el escaparate debe poder sembrarse (o no) sin el. El
    formato es el unico contrato que comparten: la publicacion se marca con esta
    cadena y el resumen semanal la busca por igual.
    """
    iso = dt.datetime.now(dt.timezone.utc).isocalendar()
    return f"{iso[0]:04d}-W{iso[1]:02d}"


def _get_user(session: Session, email: str) -> User | None:
    return session.execute(
        select(User).where(User.email == email)
    ).scalar_one_or_none()


def _ensure_user(session: Session, spec: dict[str, str]) -> User:
    """Devuelve la cuenta del escaparate, creandola si falta. Idempotente."""
    existing = _get_user(session, spec["email"])
    if existing is not None:
        return existing
    user = User(
        email=spec["email"],
        # Sin contrasena: la cuenta de demostracion no puede iniciar sesion. Es
        # un rostro del escaparate, no una credencial. (El campo se omite, no se
        # pone en blanco, para no dejar una constante con pinta de secreto.)
        display_name=spec["display_name"],
        first_name=spec.get("first_name", ""),
        last_name=spec.get("last_name", ""),
        bio=spec.get("bio", ""),
        country=spec.get("country", ""),
        avatar=spec.get("avatar", ""),
        frame=spec.get("frame", ""),
        play_style=spec.get("play_style", ""),
        main_mode=spec.get("main_mode", ""),
        squad=spec.get("squad", ""),
        is_verified=True,
        is_private=False,
        created_at=_past(_ACCOUNT_AGE_HOURS),
    )
    session.add(user)
    session.flush()
    accounts.ensure_handle(session, user, preferred=spec["display_name"])
    session.commit()
    return user


def _ensure_post(
    session: Session,
    *,
    author: User,
    body: str,
    game_uid: str = "",
    clip_week: str = "",
) -> SocialPost:
    """Publicacion del escaparate, idempotente por (autor, cuerpo).

    ``likes_added`` se deja en ``None`` siempre: no se ha entregado ningun like,
    y declarar una cifra aqui seria el dato fabricado que el proyecto prohibe.
    """
    existing = session.execute(
        select(SocialPost).where(
            SocialPost.user_id == author.id, SocialPost.body == body
        )
    ).scalars().first()
    if existing is not None:
        return existing
    post = SocialPost(
        user_id=author.id,
        body=body,
        game_uid=game_uid,
        region=author.country or "",
        likes_added=None,
        current_likes=0,
        is_official=False,
        allow_feed_publish=True,
        clip_week=clip_week,
        created_at=_past(_ACCOUNT_AGE_HOURS - 1),
    )
    session.add(post)
    session.commit()
    return post


def _ensure_story(
    session: Session, *, author: User, body: str, media_url: str
) -> None:
    """Historia del escaparate, idempotente por autor y cuerpo."""
    now = dt.datetime.now(dt.timezone.utc)
    existing = session.execute(
        select(Story).where(
            Story.user_id == author.id,
            Story.body == body,
            Story.deleted_at.is_(None),
        )
    ).scalars().first()
    if existing is not None:
        existing.media_url = media_url
        existing.created_at = now
        existing.expires_at = now + dt.timedelta(hours=24)
        return
    session.add(
        Story(
            user_id=author.id,
            body=body,
            media_url=media_url,
            created_at=now,
            expires_at=now + dt.timedelta(hours=24),
        )
    )


def _ensure_like(session: Session, *, post: SocialPost, user: User) -> None:
    """Una reaccion real de ``user`` sobre ``post``. Idempotente por la pareja."""
    exists = session.execute(
        select(PostLike).where(
            PostLike.post_id == post.id, PostLike.user_id == user.id
        )
    ).scalars().first()
    if exists is not None:
        return
    session.add(PostLike(post_id=post.id, user_id=user.id, kind="like"))


def _ensure_comment(
    session: Session, *, post: SocialPost, user: User, body: str
) -> None:
    exists = session.execute(
        select(PostComment).where(
            PostComment.post_id == post.id,
            PostComment.user_id == user.id,
            PostComment.body == body,
        )
    ).scalars().first()
    if exists is not None:
        return
    session.add(PostComment(post_id=post.id, user_id=user.id, body=body))


def _ensure_follow(session: Session, *, follower: User, followee: User) -> None:
    if int(follower.id) == int(followee.id):
        return
    exists = session.execute(
        select(Follow).where(
            Follow.follower_id == follower.id, Follow.followee_id == followee.id
        )
    ).scalars().first()
    if exists is not None:
        return
    session.add(Follow(follower_id=follower.id, followee_id=followee.id))


def _ensure_referral(session: Session, *, referrer: User, referred: User) -> None:
    exists = session.execute(
        select(ReferralEvent).where(
            ReferralEvent.referred_id == referred.id,
            ReferralEvent.kind == "signup",
        )
    ).scalars().first()
    if exists is not None:
        return
    session.add(
        ReferralEvent(
            referrer_id=referrer.id,
            referred_id=referred.id,
            kind="signup",
            credits=0,
        )
    )


def seed_demo(session: Session) -> None:
    """Siembra el escaparate completo. Idempotente. Solo si esta encendido.

    Construye un grafo pequeno pero real: las tres cuentas de elite publican
    (una de ellas sube un clip de la semana), las cuentas de apoyo las siguen,
    las reaccionan y las comentan, y las de elite se refieren entre si. El podio
    y el Pase Epico leen esas filas con su codigo de siempre.
    """
    elites = [_ensure_user(session, spec) for spec in ELITE_PROFILES]
    supporters = [
        _ensure_user(
            session,
            {
                "email": email,
                "display_name": email.split("@")[0].replace(".", "_").upper(),
                "first_name": email.split("@")[0].split(".")[-1].capitalize(),
                "bio": "Cuenta de apoyo del escaparate de GRIID.online.",
                "country": "CO",
                "avatar": "",
                "frame": "",
            },
        )
        for email in SUPPORTER_EMAILS
    ]
    session.commit()

    week = _current_week()

    # --- Publicaciones ---------------------------------------------------- #
    # La primera de elite recibe mas reacciones y encabeza el "Rey del Muro".
    posts: list[SocialPost] = []
    bodies = (
        ("Subi a Heroico con la escuadra. La constancia paga.", ""),
        ("Clash Squad sin piedad. Buenas rondas hoy.", ""),
        ("Reyna en ranked: la mejor decision de la temporada.", ""),
    )
    for elite, (body, uid) in zip(elites, bodies):
        posts.append(_ensure_post(session, author=elite, body=body, game_uid=uid))

    # Clip de la semana para el Pase Epico, a nombre de la primera de elite.
    clip = _ensure_post(
        session,
        author=elites[0],
        body="Clip de la semana: ace en Clash Squad.",
        clip_week=week,
    )

    story_specs = (
        ("Rush de la temporada. Nos vemos en ranked.", "/v2/assets/stitch/original/1d12a98e4f1ad61d51e1.jpg"),
        ("Clash Squad sin piedad. Buenas rondas hoy.", "/v2/assets/stitch/original/c3d1cb47319890da3c19.jpg"),
        ("Reyna en ranked: la mejor decision de la temporada.", "/v2/assets/stitch/original/110e92c10f53c886361f.jpg"),
    )
    for elite, (body, media_url) in zip(elites, story_specs):
        _ensure_story(session, author=elite, body=body, media_url=media_url)

    # --- Aristas: reacciones, seguimientos, comentarios, referidos -------- #
    # Cada cuenta de apoyo reacciona a todos los posts; la primera de elite
    # acumula asi el mayor numero de reacciones recibidas.
    for supporter in supporters:
        for post in posts:
            _ensure_like(session, post=post, user=supporter)
        _ensure_like(session, post=clip, user=supporter)
        _ensure_follow(session, follower=supporter, followee=elites[0])
        _ensure_follow(session, follower=supporter, followee=elites[1])
        _ensure_follow(session, follower=supporter, followee=elites[2])
        # Las cuentas de apoyo llegan referidas por las de elite: reparto en
        # rotacion para que las tres tengan Embajadores reales que contar.
        referrer = elites[supporters.index(supporter) % len(elites)]
        _ensure_referral(session, referrer=referrer, referred=supporter)

    # Las de elite se siguen y comentan entre si: sube la "Leyenda de Actividad"
    # sin inflar una sola metrica (cada fila es un hecho).
    for i, elite in enumerate(elites):
        for j, other in enumerate(elites):
            if i == j:
                continue
            _ensure_follow(session, follower=elite, followee=other)
            _ensure_like(session, post=posts[j], user=elite)
            _ensure_comment(
                session,
                post=posts[j],
                user=elite,
                body=f"Buen clip, {other.display_name}. Nos vemos en ranked.",
            )

    session.commit()


def enabled() -> bool:
    """Si el escaparate debe sembrarse en este arranque."""
    return bool(settings.demo_seed)


__all__ = [
    "DEMO_DOMAIN",
    "ELITE_PROFILES",
    "SUPPORTER_EMAILS",
    "enabled",
    "seed_demo",
]
