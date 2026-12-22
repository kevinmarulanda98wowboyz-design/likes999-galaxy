"""Feed social: publicaciones de la portada y la insignia de cuenta oficial.

Este modulo es la unica puerta a ``social_posts`` y a ``users.is_verified``.
Mantiene dos invariantes que el resto del proyecto ya exige en otros dominios:

* **La insignia no se hereda ni se autoconcede.** ``is_verified`` solo lo
  cambia un operador desde el panel de administracion; el registro y la edicion
  de perfil nunca lo tocan. Toda cuenta nueva nace sin verificar.
* **El texto del usuario nunca es HTML.** ``body`` se recorta, se colapsa a una
  sola linea y se escapa al pintarlo. El feed no interpreta marcado.

El feed es publico y de solo lectura para quien no ha entrado: se muestra lo
que la gente escribio, con el autor y la hora, sin inventar metricas que no se
pueden medir de forma honesta (no hay "me gusta" ni "alcance").
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import CommandPost, Follow, PostMedia, PostMusic, SocialPost, User
from . import accounts, moderation, presence

#: Longitud maxima del cuerpo de una publicacion. Coincide con la columna.
#: Tope de fotografias por publicacion. El feed las pinta como carrusel.
MAX_POST_MEDIA = 10
#: Ventana musical por defecto cuando el cliente no elige fragmento.
MUSIC_DEFAULT_SECONDS = 30
MUSIC_TRACKS_PER_DAY = 12

MAX_POST_LENGTH = 500

#: Cuantas publicaciones devuelve el feed de una vez.
FEED_PAGE_SIZE = 30

#: Espacios en blanco (incluidos saltos de linea) que se colapsan a uno solo.
_WS_RE = re.compile(r"\s+")

#: Alfabeto y longitud de un blurhash valido. Se calcula en el navegador.
_BLURHASH_RE = re.compile(r"^[0-9A-Za-z#$%*+,\-.:;=?@\[\]^_{|}~]{6,100}$")


class SocialError(Exception):
    """Error de dominio del feed, con un codigo estable para la capa HTTP."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def normalise_body(raw: object) -> str:
    """Normaliza el texto de una publicacion o lanza :class:`SocialError`.

    Colapsa cualquier espacio en blanco (saltos de linea incluidos) a un solo
    espacio y recorta los extremos. Un cuerpo vacio o solo de espacios se
    rechaza: una publicacion en blanco no aporta nada al feed.
    """
    text = "" if raw is None else str(raw)
    text = _WS_RE.sub(" ", text).strip()
    if not text:
        raise SocialError("cuerpo_vacio", "La publicacion no puede estar vacia.")
    if len(text) > MAX_POST_LENGTH:
        raise SocialError(
            "cuerpo_largo",
            f"La publicacion supera los {MAX_POST_LENGTH} caracteres.",
        )
    return text


def normalise_game_uid(raw: object) -> str:
    """Devuelve el UID citado si son solo digitos; vacio en cualquier otro caso.

    Es opcional y solo ilustrativo: no se valida contra la fuente ni se presenta
    como un UID verificado. Un valor no numerico se descarta en vez de rechazar
    la publicacion entera, porque el texto es lo que la persona quiso publicar.
    """
    text = "" if raw is None else str(raw).strip()
    return text if text.isdigit() and len(text) <= 32 else ""


def publish(
    session: Session,
    *,
    user: User,
    body: object,
    game_uid: object = "",
    region: object = "",
    likes_added: int | None = None,
    rank_icon_url: object = "",
    allow_feed_publish: bool = True,
    media_url: object = "",
    media_urls: list[object] | None = None,
    music: dict | None = None,
    clip_url: object = "",
    clip_seconds: int = 0,
    clip_poster_url: object = "",
    clip_week: str = "",
    is_official: bool = False,
    commit: bool = True,
) -> SocialPost:
    """Publica en el feed a nombre de ``user``. Nunca marca la cuenta como verificada.

    ``likes_added`` solo se rellena cuando la publicacion nace de una orden real;
    ``None`` (por defecto) significa "texto libre, no habla de likes". El filtro
    antispam corre **aqui**, en el servidor, para que no dependa de que el
    cliente colabore.

    ``media_url`` y ``clip_url`` deben ser rutas internas de ``/static/uploads``
    (las produce :mod:`app.uploads`). Se comprueba el prefijo y se rechaza
    cualquier otra cosa: una URL externa en el feed seria un canal de phishing
    dentro de la propia plataforma.
    """
    text = normalise_body(body)
    blocked = moderation.enforce(text)
    if blocked is not None:
        raise SocialError(blocked, moderation.BLOCK_MESSAGES[blocked])

    # M105: una cuenta silenciada no publica hasta que venza el silencio. El
    # guard vive aqui, en el servicio, y no solo en la ruta, para que cualquier
    # llamante (panel, API, semilla) quede cubierto. Se importa dentro de la
    # funcion porque ``mod_ops`` importa este modulo.
    from . import mod_ops

    if mod_ops.mute_state(user)["muted"]:
        raise SocialError(
            "silenciado",
            "Tu cuenta esta silenciada temporalmente y no puede publicar.",
        )

    media = _internal_media(media_url)
    clip = _internal_media(clip_url)
    if media and clip:
        raise SocialError("media_ambigua", "Una publicacion lleva imagen o clip, no ambos.")

    gallery: list[dict] = []
    seen: set[str] = set()
    for candidate in media_urls or []:
        entry = _media_entry(candidate)
        if entry is None or entry["url"] in seen:
            continue
        seen.add(entry["url"])
        gallery.append(entry)
    if len(gallery) > MAX_POST_MEDIA:
        raise SocialError(
            "demasiadas_imagenes",
            f"Una publicacion admite hasta {MAX_POST_MEDIA} fotografias.",
        )
    if gallery and clip:
        raise SocialError(
            "media_ambigua", "Una publicacion lleva fotografias o clip, no ambos."
        )
    if gallery and not media:
        media = gallery[0]["url"]

    post = SocialPost(
        user_id=user.id,
        body=text,
        game_uid=normalise_game_uid(game_uid),
        region=(str(region).strip().upper()[:8] if region else ""),
        likes_added=(int(likes_added) if likes_added is not None else None),
        current_likes=(int(likes_added) if likes_added is not None else 0),
        rank_icon_url=str(rank_icon_url or "").strip()[:255],
        allow_feed_publish=bool(allow_feed_publish),
        media_url=media,
        clip_url=clip,
        clip_seconds=(int(clip_seconds) if clip and int(clip_seconds) > 0 else 0),
        clip_poster_url=_internal_media(clip_poster_url) if clip else "",
        clip_week=(str(clip_week)[:8] if clip else ""),
        is_official=bool(is_official),
        created_at=dt.datetime.now(dt.timezone.utc),
    )
    session.add(post)
    session.flush()

    for position, entry in enumerate(gallery):
        session.add(
            PostMedia(
                post_id=post.id,
                url=entry["url"],
                kind="image",
                position=position,
                width=entry["width"],
                height=entry["height"],
                blurhash=entry["blurhash"],
            )
        )

    if music:
        _check_music_quota(session, user.id)
        verified = _verify_music(music)
        session.add(
            PostMusic(
                post_id=post.id,
                user_id=user.id,
                provider=verified.get("provider") or "epidemic_sound",
                track_id=verified["track_id"],
                title=verified["title"],
                artists=verified["artists"],
                start_seconds=verified["start_seconds"],
                end_seconds=verified["end_seconds"],
                license_status=verified["license_status"],
                usage_scope=verified["usage_scope"],
                license_id=verified.get("license_id") or "",
                license_name=verified.get("license_name") or "",
                license_url=verified.get("license_url") or "",
                terms_commercial=verified.get("terms_commercial"),
                terms_credit=verified.get("terms_credit") or "",
                terms_share_alike=verified.get("terms_share_alike"),
                attribution=verified.get("attribution") or "",
                credit_line=verified.get("credit_line") or "",
                source_page=verified.get("source_page") or "",
                page_url=verified.get("page_url") or "",
                preview_url=verified.get("preview_url") or "",
                original_url=verified.get("original_url") or "",
            )
        )

    if commit:
        session.commit()
    else:
        session.flush()
    return post


def _check_music_quota(session, user_id: int) -> None:
    """Tope diario de pistas por cuenta: la cuota la decide el servidor."""
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)
    used = (
        session.query(PostMusic)
        .filter(PostMusic.user_id == user_id, PostMusic.created_at >= since)
        .count()
    )
    if used >= MUSIC_TRACKS_PER_DAY:
        raise SocialError(
            "musica_limite_diario",
            f"Cada cuenta puede asociar {MUSIC_TRACKS_PER_DAY} pistas al dia.",
        )


def _verify_music(music: dict) -> dict:
    """Valida la pista contra el catalogo antes de asociarla a la publicacion."""
    from .music import service as music_service

    try:
        return music_service.verify_selection(music)
    except music_service.SelectionError as exc:
        raise SocialError(exc.code, exc.message) from None


MAX_MEDIA_SIDE = 20000


def _media_entry(candidate: object) -> dict[str, Any] | None:
    """Normaliza una pieza de galeria: cadena antigua u objeto con dimensiones.

    Las dimensiones son opcionales y solo se aceptan si son enteros positivos
    plausibles; si no, quedan ``None`` y el feed mide al cargar. Nunca se
    inventa una proporcion.
    """
    if isinstance(candidate, dict):
        url = _internal_media(candidate.get("url") or candidate.get("src"))
        width = candidate.get("width")
        height = candidate.get("height")
        blurhash = candidate.get("blurhash")
    else:
        url = _internal_media(candidate)
        width = height = None
        blurhash = None
    if not url:
        return None

    def _side(value: object) -> int | None:
        try:
            number = int(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None
        return number if 0 < number <= MAX_MEDIA_SIDE else None

    return {
        "url": url,
        "width": _side(width),
        "height": _side(height),
        "blurhash": _normalise_blurhash(blurhash),
    }


def _normalise_blurhash(value: object) -> str:
    """Acepta solo un blurhash del alfabeto estandar; si no, queda vacio."""
    text = str(value or "").strip()
    return text if _BLURHASH_RE.match(text) else ""


def _internal_media(value: object) -> str:
    """Normaliza una URL de media o devuelve ``""``.

    Solo se aceptan rutas del propio despliegue bajo ``/static/uploads/``. Es
    una lista blanca, no una lista negra: lo que no empieza por ese prefijo se
    descarta en silencio (el hueco queda vacio, que es honesto).
    """
    url = str(value or "").strip()[:255]
    if url.startswith("/static/uploads/"):
        # Sin ``..`` ni esquema: la ruta la genera el servidor, pero no se
        # confia en ello al pintarla.
        if ".." not in url and "//" not in url[1:]:
            return url
    return ""


def delete_post(session: Session, *, user: User, post_id: int) -> bool:
    """Retira una publicacion propia. Devuelve ``False`` si no existe o es ajena.

    Marca ``deleted_at`` en vez de borrar la fila: la moderacion sigue siendo
    auditable y un borrado accidental no destruye evidencia. Solo el autor puede
    retirar su publicacion.
    """
    post = session.get(SocialPost, post_id)
    if post is None or post.user_id != user.id or post.deleted_at is not None:
        return False
    post.deleted_at = dt.datetime.now(dt.timezone.utc)
    session.commit()
    return True


def set_verified(session: Session, *, user_id: int, verified: bool) -> bool:
    """Activa o retira la insignia de cuenta oficial. Solo para operadores.

    Devuelve ``False`` si la cuenta no existe. La verificacion es una decision
    humana de la plataforma, no un efecto secundario de ninguna otra accion.
    """
    user = session.get(User, user_id)
    if user is None:
        return False
    user.is_verified = bool(verified)
    session.commit()
    return True


def _author_chip(session: Session, user_id: int) -> dict:
    """Datos de autor que pinta el feed, o un anonimo honesto si no hay cuenta."""
    user = session.get(User, user_id)
    if user is None:
        return {
            "id": 0,
            "display_name": "Cuenta retirada",
            "avatar": "",
            "frame": "",
            "is_verified": False,
            "is_moderator": False,
            "is_online": False,
            "handle": "",
        }
    name = (user.display_name or user.first_name or "").strip()
    return {
        "id": int(user.id),
        "display_name": name or "Jugador",
        "avatar": user.avatar or "",
        "frame": accounts.visible_frame(user.frame or "", bool(user.is_verified)),
        "is_verified": bool(user.is_verified),
        "is_moderator": bool(user.is_moderator),
        "is_online": presence.is_online(user),
        "handle": accounts.public_handle_for(user),
    }


def feed(
    session: Session,
    *,
    limit: int = FEED_PAGE_SIZE,
    include_deleted: bool = False,
    official_only: bool = False,
    videos_only: bool = False,
    include_archived: bool = False,
) -> list[dict]:
    """Ultimas publicaciones, mas recientes primero, ya con el autor resuelto.

    Filtra las retiradas salvo que ``include_deleted`` sea cierto (uso interno
    de moderacion). El limite se acota para que la portada no pueda pedir un
    volcado completo por accidente.

    Con ``official_only`` solo devuelve publicaciones de cuentas verificadas. Lo
    usa la portada: alli van los comunicados de GRIID (reglas, torneos, el video
    de bienvenida), nunca lo que publica un jugador cualquiera. El muro completo
    vive en Comunidad, que llama sin este filtro.
    """
    limit = max(1, min(int(limit), FEED_PAGE_SIZE))
    stmt = select(SocialPost).order_by(SocialPost.created_at.desc(), SocialPost.id.desc())
    if not include_deleted:
        # El feed publico solo muestra lo que su autor marco como publicable: una
        # publicacion nacida de una orden sin la casilla marcada se queda en el
        # panel, no se difunde a todo el sitio.
        stmt = stmt.where(
            SocialPost.deleted_at.is_(None),
            SocialPost.allow_feed_publish.is_(True),
        )
        if not include_archived:
            # M105: una publicacion archivada por moderacion deja de pintarse,
            # pero sigue en la base (y en el panel de moderacion) para poder
            # rendir cuentas. ``include_archived`` es para esa vista interna.
            stmt = stmt.where(SocialPost.archived_at.is_(None))
        # M123: una publicacion restringida tras una reclamacion deja de
        # difundirse; el autor la sigue viendo en su panel.
        stmt = stmt.where(SocialPost.restricted.is_(False))
    if official_only:
        stmt = stmt.join(User, User.id == SocialPost.user_id).where(
            User.is_verified.is_(True)
        )
    if videos_only:
        stmt = stmt.where(
            SocialPost.clip_url.isnot(None), SocialPost.clip_url != ""
        )
    posts = list(session.execute(stmt.limit(limit)).scalars())
    items: list[dict] = []
    for post in posts:
        row = post.to_dict()
        row["author"] = _author_chip(session, post.user_id)
        items.append(row)
    return items


def count_posts(session: Session) -> int:
    """Publicaciones visibles. Se usa para el estado vacio del feed."""
    return len(feed(session, limit=FEED_PAGE_SIZE))


def counts_for_user(session: Session, user_id: int) -> dict[str, int]:
    """Contadores reales del autor, para la cabecera de su perfil.

    Solo se devuelven numeros que existen en la base:

    * ``posts``     -- publicaciones suyas sin retirar.
    * ``in_feed``   -- de esas, las que marcó para difundir en la portada.
    * ``likes``     -- suma de ``likes_added``, que solo tiene valor cuando hubo
      una entrega *medida*. Las publicaciones sin medicion suman ``None`` y por
      eso quedan fuera de la suma, en vez de contar como cero.
    * ``followers`` -- cuentas que le siguen, contadas de las aristas reales.
    * ``following`` -- cuentas a las que sigue, de esas mismas aristas.

    Los dos ultimos salen de ``follows`` y no de una columna que alguien declare:
    el grafo se recorre en cada lectura, asi que no pueden desincronizarse.
    """
    stmt = select(SocialPost).where(
        SocialPost.user_id == user_id,
        SocialPost.deleted_at.is_(None),
    )
    posts = list(session.execute(stmt).scalars())
    measured = [int(p.likes_added) for p in posts if p.likes_added is not None]
    return {
        "posts": len(posts),
        "in_feed": sum(1 for p in posts if p.allow_feed_publish),
        "likes": sum(measured),
        "followers": count_followers(session, user_id),
        "following": count_following(session, user_id),
    }


def count_followers(session: Session, user_id: int) -> int:
    """Cuentas que siguen a ``user_id``, contadas de las aristas reales."""
    return int(
        session.execute(
            select(func.count())
            .select_from(Follow)
            .where(Follow.followee_id == int(user_id))
        ).scalar_one()
    )


def count_following(session: Session, user_id: int) -> int:
    """Cuentas a las que ``user_id`` sigue, contadas de las aristas reales."""
    return int(
        session.execute(
            select(func.count())
            .select_from(Follow)
            .where(Follow.follower_id == int(user_id))
        ).scalar_one()
    )


def posts_for_user(
    session: Session,
    user_id: int,
    *,
    limit: int = FEED_PAGE_SIZE,
    include_commands: bool = True,
) -> list[dict]:
    """Publicaciones de una cuenta, mas recientes primero.

    Es la vista que pinta el perfil publico de otra persona. Solo devuelve lo
    que su autor marco como difundible y no retiro: lo privado de cada cuenta no
    se asoma por aqui. El autor se resuelve con el mismo chip que el feed para
    que la tarjeta se vea identica en las dos superficies.
    """
    cap = max(1, min(int(limit), FEED_PAGE_SIZE))
    stmt = (
        select(SocialPost)
        .where(
            SocialPost.user_id == int(user_id),
            SocialPost.deleted_at.is_(None),
            SocialPost.allow_feed_publish.is_(True),
        )
        .order_by(SocialPost.created_at.desc(), SocialPost.id.desc())
        .limit(cap)
    )
    if not include_commands:
        stmt = stmt.where(
            ~select(CommandPost.post_id)
            .where(CommandPost.post_id == SocialPost.id)
            .exists()
        )
    posts = list(session.execute(stmt).scalars())
    items: list[dict] = []
    for post in posts:
        row = post.to_dict()
        row["author"] = _author_chip(session, post.user_id)
        items.append(row)
    return items
