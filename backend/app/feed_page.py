"""Portada social de GRIID.online: el feed como pantalla de inicio.

Sustituye la portada heredada por un feed profesional con estetica **Light
Glassmorphism**: fondo claro, tarjetas translucidas con desenfoque y bordes
suaves. Es una direccion visual distinta de la consola oscura de ``/galaxy``,
asi que el tema vive en ``chrome.PREMIUM_STYLE`` (una sola hoja por pagina, como
exige el proyecto) y queda acotado a ``body.gx-feed``, que solo lleva esta
portada.

Reglas que esta vista respeta, heredadas del resto del proyecto:

* **Honestidad primero.** El estado del servicio se dice tal cual: mientras no
  haya proveedor autorizado, se declara que no se enviara ningun like. El feed
  no promete entregas ni inventa metricas (no hay "me gusta" ni "alcance").
* **La insignia no se autoconcede.** La insignia de cuenta oficial solo la
  otorga un operador; aqui unicamente se pinta cuando ``is_verified`` es cierto.
* **Nada de HTML del usuario.** El texto de cada publicacion se escapa.
"""

from __future__ import annotations

import datetime as dt

from . import chrome
from . import ticker as ticker_mod
from .ads import ad_unit_html
from .banners import official_banner
from .brand import BRAND
from .html import esc
from .moderation import client_patterns
from .profile_page import avatar_svg, frame_style, is_valid_avatar

#: Aviso de estado cuando no hay proveedor autorizado. Se mantiene palabra por
#: palabra: es el contrato de honestidad que las pruebas fijan.
_UNAVAILABLE_NOTICE = (
    '<div class="gx-note">Servicio no disponible para entregar likes: no hay '
    "ningun proveedor autorizado. Puedes registrar y seguir tu solicitud; "
    "no se enviara ningun like.</div>"
)

_AVAILABLE_NOTICE = (
    '<div class="gx-note gx-ok">Hay un proveedor autorizado y operativo. '
    "Puedes registrar tu solicitud.</div>"
)

#: Portada de la raiz: el mismo render del tema que usa la consola, servido
#: desde el propio origen (la CSP solo permite imagenes propias o del CDN
#: declarado, asi que no se enlaza a ningun host externo).


def verified_badge(*, size: int = 18, label: str = "Cuenta oficial verificada") -> str:
    """Insignia de cuenta oficial verificada: un sello con marca de verificacion.

    Es un SVG en linea (sin peticion de red, sin dependencia de fuente) con
    ``role="img"`` y un ``<title>`` accesible, para que el distintivo se anuncie
    tambien a quien usa lector de pantalla en vez de quedar como decoracion.
    """
    return (
        f'<span class="gx-verified" role="img" aria-label="{esc(label)}" '
        f'title="{esc(label)}">'
        f'<svg viewBox="0 0 24 24" width="{int(size)}" height="{int(size)}" '
        'fill="none" aria-hidden="true">'
        '<path d="M12 2.4l2.2 1.6 2.7-.2 1 2.5 2.3 1.4-.7 2.6.7 2.6-2.3 1.4-1 2.5'
        '-2.7-.2L12 21.6l-2.2-1.6-2.7.2-1-2.5-2.3-1.4.7-2.6-.7-2.6 2.3-1.4 1-2.5'
        ' 2.7.2L12 2.4Z" fill="currentColor"/>'
        '<path d="M8.6 12.2l2.3 2.3 4.5-4.6" stroke="#fff" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg></span>"
    )


def _initials(name: str) -> str:
    parts = [p for p in (name or "").split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][:1] + parts[-1][:1]).upper()


def _when(iso: str | None) -> str:
    """Fecha legible. Sin zona inventada: si no hay fecha, se dice."""
    if not iso:
        return "sin fecha"
    try:
        moment = dt.datetime.fromisoformat(iso)
    except ValueError:
        return "sin fecha"
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    now = dt.datetime.now(dt.timezone.utc)
    delta = now - moment
    if delta < dt.timedelta(minutes=1):
        return "ahora mismo"
    if delta < dt.timedelta(hours=1):
        mins = int(delta.total_seconds() // 60)
        return f"hace {mins} min"
    if delta < dt.timedelta(days=1):
        hours = int(delta.total_seconds() // 3600)
        return f"hace {hours} h"
    if delta < dt.timedelta(days=7):
        return f"hace {delta.days} d"
    return moment.strftime("%d/%m/%Y")


def _likes_breakdown(post: dict) -> str:
    """Desglose verde de likes entregados. Solo se pinta si el dato es real.

    ``likes_added`` en ``None`` significa "esta publicacion no habla de likes",
    que no es lo mismo que cero. Cuando hay un numero, se muestra en verde
    brillante con el signo, y el acumulado aparte si difiere.
    """
    added = post.get("likes_added")
    if added is None:
        return ""
    total = int(post.get("current_likes") or 0)
    chip = f'<span class="gx-likes">+{int(added):,}</span>'.replace(",", ".")
    extra = ""
    if total and total != int(added):
        extra = (
            f'<span class="gx-likes-total">acumulado {total:,}</span>'.replace(",", ".")
        )
    return f'<div class="gx-likesrow">{chip}{extra}</div>'


def _official_chip(post: dict) -> str:
    if not post.get("is_official"):
        return ""
    return '<span class="gx-official">OFICIAL</span>'


def _avatar_html(avatar: object, name: str, *, size: int, cls: str) -> str:
    """Avatar del autor: el dibujo elegido, o sus iniciales si no tiene ninguno.

    La clave se valida antes de dibujar (``is_valid_avatar``): una base editada a
    mano no debe romper la tarjeta. Sin clave, se cae a las iniciales, que es lo
    que el feed pinto siempre. Asi el avatar que el usuario elige en su perfil
    aparece tambien en sus publicaciones y comentarios, sin una peticion extra.
    """
    key = str(avatar or "")
    if is_valid_avatar(key):
        return avatar_svg(key, size=size, cls=cls)
    return f'<span class="{esc(cls)}-ini" aria-hidden="true">{esc(_initials(name))}</span>'


def _post_card(
    post: dict,
    *,
    can_delete: bool,
    social: dict | None = None,
    csrf: str = "",
    can_interact: bool = False,
    follow_target: dict | None = None,
) -> str:
    """Tarjeta de publicacion con la estructura de un muro social.

    Cabecera con avatar circular, nombre, insignia y —cuando procede— el boton
    de seguir en la misma linea. El cuerpo lleva el texto y, si hay, la imagen o
    el clip **a sangre**: la media sale del ``padding`` lateral para que el borde
    del contenido toque el de la tarjeta y separe visualmente una publicacion de
    la siguiente.

    ``follow_target`` trae ``{"id", "is_following"}`` del autor y solo se usa en
    la superficie con sesion: seguir es una escritura y sin sesion no hay a quien
    seguir. Sin ese dict, la cabecera se pinta sin boton.
    """
    author = post.get("author") or {}
    name = author.get("display_name") or "Jugador"
    badge = verified_badge() if author.get("is_verified") else ""
    handle = author.get("handle") or ""
    handle_html = f'<span class="gx-handle">@{esc(handle)}</span>' if handle else ""

    meta_bits = [_when(post.get("created_at"))]
    if post.get("region"):
        meta_bits.append(f"Region {esc(post['region'])}")
    if post.get("game_uid"):
        meta_bits.append(f"UID {esc(post['game_uid'])}")
    meta = " &middot; ".join(meta_bits)

    remove = ""
    if can_delete:
        remove = (
            f'<form class="gx-del" method="post" '
            f'action="/cuenta/feed/{int(post["id"])}/borrar">'
            '<button type="submit" title="Retirar publicacion" '
            'aria-label="Retirar publicacion">&times;</button></form>'
        )

    post_id = int(post["id"])
    social = social or {}
    likes = int(social.get("likes") or 0)
    comments = int(social.get("comments") or 0)
    liked = bool(social.get("liked"))

    verified = bool(author.get("is_verified"))
    frame_css = frame_style(str(author.get("frame") or ""))
    # El marco elegido se aplica sobre el contenedor del avatar. El aro de
    # verificado es otro estado distinto; el marco va por estilo inline para no
    # declarar una clase por cada color de la coleccion.
    av_style = f' style="{frame_css}"' if frame_css else ""
    av_cls = "gx-av" + (" gx-av-ver" if verified and not frame_css else "")
    author_id = int(author.get("id") or 0)
    if author_id:
        name_html = (
            f'<a class="gx-name" href="/u/{author_id}">{esc(name)}</a>'
        )
    else:
        name_html = f'<span class="gx-name">{esc(name)}</span>'

    return (
        f'<article class="gx-post" id="post-{int(post_id)}">'
        '<div class="gx-head">'
        f'<div class="{av_cls}"{av_style} aria-hidden="true">'
        f'{_avatar_html(author.get("avatar"), name, size=44, cls="avsvg")}</div>'
        '<div class="gx-who">'
        f'<div class="gx-nameline">{name_html}{badge}'
        f'{_official_chip(post)}{_follow_button(follow_target, author_id, csrf)}</div>'
        f'<div class="gx-meta">{handle_html}{" &middot; " if handle_html else ""}{meta}</div>'
        "</div></div>"
        f'<p class="gx-text">{esc(post.get("body"))}</p>'
        f'{_post_media(post)}'
        f'{_likes_breakdown(post)}'
        f'{_social_bar(post_id=post_id, likes=likes, comments=comments, liked=liked, csrf=csrf, can_interact=can_interact)}'
        f'{_comment_thread(post_id=post_id, comments=social.get("comment_list") or [], csrf=csrf, can_interact=can_interact)}'
        f"{remove}"
        "</article>"
    )


def _follow_button(target: dict | None, author_id: int, csrf: str) -> str:
    """Boton de seguir en la linea del nombre, si procede.

    Devuelve ``""`` cuando no hay a quien seguir: sin sesion, en tu propia
    publicacion, o cuando la tarjeta no trae el contexto del autor. Un boton
    inerte no se pinta; es preferible que la linea quede limpia.
    """
    if not target or not author_id or not csrf:
        return ""
    if bool(target.get("is_self")):
        return ""
    if bool(target.get("is_following")):
        return (
            f'<form class="gx-follow" method="post" '
            f'action="/cuenta/perfil/{author_id}/dejar-de-seguir">'
            f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
            '<button class="gx-fbtn gx-fbtn-on" type="submit">Siguiendo</button></form>'
        )
    return (
        f'<form class="gx-follow" method="post" '
        f'action="/cuenta/perfil/{author_id}/seguir">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<button class="gx-fbtn" type="submit">Seguir</button></form>'
    )


def _post_media(post: dict) -> str:
    """Imagen o clip de la publicacion, a sangre.

    La ruta viene del servidor y ya se valido en ``social_feed.publish`` (solo
    ``/static/uploads/``), pero se vuelve a comprobar aqui: la vista no confia
    en que otra capa lo haya hecho. Un clip se pinta con ``<video>`` nativo,
    ``playsinline`` y sin autoplay: el feed no gasta datos de nadie sin que lo
    pida.
    """
    clip = str(post.get("clip_url") or "")
    if clip.startswith("/static/uploads/") and ".." not in clip:
        poster = str(post.get("clip_poster_url") or "")
        poster_attr = (
            f' poster="{esc(poster)}"'
            if poster.startswith("/static/uploads/") and ".." not in poster
            else ""
        )
        seconds = int(post.get("clip_seconds") or 0)
        label = f"Clip de {seconds} s" if seconds else "Clip de Free Fire"
        return (
            '<figure class="gx-media gx-media-clip">'
            f'<video controls playsinline preload="metadata"{poster_attr} '
            f'aria-label="{esc(label)}"><source src="{esc(clip)}"></video>'
            "</figure>"
        )
    media = str(post.get("media_url") or "")
    if media.startswith("/static/uploads/") and ".." not in media:
        return (
            '<figure class="gx-media">'
            f'<img src="{esc(media)}" alt="Imagen de la publicacion" loading="lazy">'
            "</figure>"
        )
    return ""


def _social_bar(
    *,
    post_id: int,
    likes: int,
    comments: int,
    liked: bool,
    csrf: str,
    can_interact: bool,
) -> str:
    """Barra de acciones de una publicacion: reaccionar y comentar.

    El corazon es un formulario POST y no un boton con JS: la reaccion es una
    escritura y sin sesion no puede ocurrir, asi que el estado del servidor es
    la unica verdad. Con sesion se alterna; sin ella el contador se muestra en
    solo lectura, que es lo honesto: un visitante no tiene cuenta que reaccionar.
    """
    label = "Me gusta" if not liked else "Te gusta"
    count = f'<span class="gx-count">{likes}</span>' if likes else ""
    ccount = f'<span class="gx-count">{comments}</span>' if comments else ""

    if can_interact:
        # La accion apunta a ``/cuenta/...``: es el unico prefijo donde el
        # navegador manda la cookie de cuenta. El contador se pinta siempre (aun
        # en cero) para que el cliente tenga un nodo estable que actualizar de
        # forma optimista; sin JS el formulario sigue funcionando igual.
        heart = (
            f'<form class="gx-act gx-likeform" method="post" '
            f'action="/cuenta/feed/{post_id}/me-gusta">'
            f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
            f'<button type="submit" class="gx-like{" on" if liked else ""}" '
            f'aria-pressed="{"true" if liked else "false"}" '
            f'title="{label}">{_heart_svg()}<span class="gx-lbl">{label}</span>'
            f'<span class="gx-count">{likes}</span></button></form>'
        )
    else:
        heart = (
            f'<span class="gx-act"><span class="gx-like off">'
            f"{_heart_svg()}<span>Me gusta</span>{count}</span></span>"
        )

    return (
        '<div class="gx-actions">'
        f"{heart}"
        f'<span class="gx-act gx-cmuted">{_bubble_svg()}<span>Comentarios</span>{ccount}</span>'
        f'<button type="button" class="gx-act gx-cmuted gx-share" '
        f'data-share-post="{int(post_id)}" '
        f'title="Compartir publicacion">{_share_svg()}<span>Compartir</span></button>'
        "</div>"
    )


def _comment_avatar(author: dict) -> str:
    """Avatar de un comentario con su marco, si el autor eligio uno."""
    frame_css = frame_style(str(author.get("frame") or ""))
    style = f' style="{frame_css}"' if frame_css else ""
    return (
        f'<span class="gx-cav"{style} aria-hidden="true">'
        + _avatar_html(
            author.get("avatar"),
            author.get("display_name") or "Jugador",
            size=26,
            cls="avsvg",
        )
        + "</span>"
    )


def _comment_thread(
    *, post_id: int, comments: list, csrf: str, can_interact: bool
) -> str:
    """Comentarios visibles y, con sesion, la caja para escribir uno."""
    if not comments and not can_interact:
        return ""

    rows = "".join(
        '<div class="gx-comment">'
        + _comment_avatar(c.get("author") or {})
        + '<div class="gx-cbody">'
        f'<span class="gx-cname">{esc((c.get("author") or {}).get("display_name") or "Jugador")}</span>'
        f'{verified_badge(size=13) if (c.get("author") or {}).get("is_verified") else ""}'
        f'<p class="gx-ctext">{esc(c.get("body"))}</p>'
        "</div></div>"
        for c in comments
    )

    form = ""
    if can_interact:
        form = (
            f'<form class="gx-cform" method="post" '
            f'action="/cuenta/feed/{post_id}/comentar">'
            f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
            '<label class="gx-sr" for="gxc_' f'{post_id}">Escribe un comentario</label>'
            f'<input id="gxc_{post_id}" name="body" maxlength="300" '
            'placeholder="Escribe un comentario..." autocomplete="off">'
            '<button type="submit" class="gx-btn gx-btn-sm">Enviar</button></form>'
        )

    return f'<div class="gx-thread">{rows}{form}</div>'


def _heart_svg() -> str:
    return (
        '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linejoin="round" '
        'aria-hidden="true"><path d="M12 20.5S3.5 14.8 3.5 9.2A4.7 4.7 0 0 1 12 6.4'
        'a4.7 4.7 0 0 1 8.5 2.8c0 5.6-8.5 11.3-8.5 11.3Z"/></svg>'
    )


def _bubble_svg() -> str:
    return (
        '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linejoin="round" '
        'aria-hidden="true"><path d="M20.5 12a8 8 0 0 1-11.6 7.1L3.5 20.5l1.4-5.4A8 8 0 1 1 '
        '20.5 12Z"/></svg>'
    )


def _share_svg() -> str:
    return (
        '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true">'
        '<path d="M4 12v7a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-7M12 3v12M8 7l4-4 4 4"/>'
        "</svg>"
    )


def _upload_svg() -> str:
    return (
        '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true">'
        '<path d="M4 12v7a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-7M12 3v12M8 7l4-4 4 4"/>'
        "</svg>"
    )


def _image_svg() -> str:
    return (
        '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true">'
        '<rect x="3" y="4" width="18" height="16" rx="2"/>'
        '<circle cx="8.5" cy="9.5" r="1.6"/><path d="m4 18 5-5 4 4 3-3 4 4"/></svg>'
    )


def _clip_svg() -> str:
    return (
        '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true">'
        '<rect x="2.5" y="5" width="13" height="14" rx="2"/>'
        '<path d="m15.5 10 6-3.5v11l-6-3.5"/></svg>'
    )


def _composer(*, csrf: str, user: dict | None, region_opts: str) -> str:
    """Caja de publicacion. Solo se pinta dentro de la superficie con sesion.

    Lleva el avatar del autor a la izquierda, como en un muro social: el
    formulario arranca con la cara de quien va a publicar, no como un campo
    anonimo. El boton de publicar usa un icono de subir contenido.
    """
    who = user or {}
    name = who.get("display_name") or who.get("email") or "Jugador"
    avatar = (
        '<span class="gx-cav gx-cav-big" aria-hidden="true">'
        + _avatar_html(who.get("avatar"), name, size=44, cls="avsvg")
        + "</span>"
    )
    return (
        '<form class="gx-compose" method="post" action="/cuenta/feed/publicar">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<div class="gx-compose-row">'
        + avatar
        + '<div class="gx-compose-main">'
        '<label class="gx-sr" for="gx_body">Que quieres compartir</label>'
        '<textarea id="gx_body" name="body" rows="3" maxlength="500" '
        'placeholder="Comparte una jugada, un UID que quieras seguir o una duda '
        'de tu escuadra..." required></textarea>'
        "</div></div>"
        '<div class="gx-row">'
        '<label class="gx-sr" for="gx_uid">UID (opcional)</label>'
        '<input id="gx_uid" name="game_uid" inputmode="numeric" pattern="[0-9]*" '
        'placeholder="UID (opcional)">'
        '<label class="gx-sr" for="gx_region">Region (opcional)</label>'
        f'<select id="gx_region" name="region">{region_opts}</select>'
        '<button class="gx-btn" type="submit">' + _upload_svg()
        + "<span>Publicar</span></button>"
        "</div>"
        '<div class="gx-row gx-row-media">'
        '<input type="hidden" name="media_url" id="gx_media_url">'
        '<input type="hidden" name="clip_url" id="gx_clip_url">'
        '<input type="hidden" name="clip_seconds" id="gx_clip_seconds" value="0">'
        '<label class="gx-attach" for="gx_img">' + _image_svg() + "<span>Imagen</span></label>"
        '<input id="gx_img" type="file" accept="image/png,image/jpeg,image/gif,image/webp" '
        'class="gx-sr" data-upload="/cuenta/feed/subir" data-target="gx_media_url">'
        '<label class="gx-attach" for="gx_clip">' + _clip_svg() + "<span>Clip 30 s</span></label>"
        '<input id="gx_clip" type="file" accept="video/mp4,video/webm,video/ogg" '
        'class="gx-sr" data-upload="/cuenta/feed/subir-clip" data-target="gx_clip_url" '
        'data-seconds="gx_clip_seconds">'
        '<span class="gx-attach-note" id="gx_attach_note" role="status" aria-live="polite"></span>'
        "</div>"
        '<p class="gx-modwarn" id="gx_modwarn" hidden>Ese texto no pasara el filtro '
        "de la comunidad. Revisalo antes de publicar.</p>"
        "</form>"
    )


def _weekly_widget(summary: dict | None) -> str:
    """Mini-widget del ranking semanal del Pase Epico, para la portada.

    Muestra el estado real de la semana: clips en juego, Me gusta legitimos y
    quien va primero. Sin votos, lo declara en vez de inventar un ganador. Si no
    hay resumen, explica la regla sin cifras: un cero pintado pareceria un dato
    medido y no lo es.
    """
    if not summary:
        return (
            '<div class="gx-card" id="weekly-pass"><h3>Pase Epico semanal</h3>'
            "<p class='gx-dim'>El clip con mas Me gusta de la semana gana un pase "
            "que quita el tope diario de envios. El cierre es el domingo a "
            "medianoche (UTC).</p></div>"
        )
    clips = int(summary.get("clips") or 0)
    likes = int(summary.get("likes") or 0)
    leader = summary.get("leader") or None
    ends = summary.get("ends_at")
    if leader:
        state = (
            "<p class='gx-dim'>Va primero <strong>"
            f"{esc(str(leader.get('name') or 'Jugador'))}</strong> con "
            f"<strong>{int(leader.get('likes') or 0)}</strong> Me gusta.</p>"
        )
    elif clips:
        state = (
            "<p class='gx-dim'>Ya compiten <strong>"
            f"{clips}</strong> clips, pero nadie ha votado todavia.</p>"
        )
    else:
        state = (
            "<p class='gx-dim'>Todavia no hay clips esta semana. Sube el tuyo y "
            "abre el ranking.</p>"
        )
    when = ""
    if ends is not None:
        when = (
            "<p class='gx-dim'>Cierra el <strong>"
            f"{esc(ends.strftime('%d/%m/%Y'))}</strong> a medianoche (UTC).</p>"
        )
    return (
        '<div class="gx-card" id="weekly-pass"><h3>Pase Epico semanal</h3>'
        f"{state}"
        "<p class='gx-dim'>Clips en juego: <strong>"
        f"{clips}</strong> · Me gusta legitimos: <strong>{likes}</strong></p>"
        f"{when}"
        '<a class="gx-btn gx-sec" href="/comunidad">Ver los clips</a>'
        "</div>"
    )


def _hero(*, user: dict | None = None) -> str:
    """Portada de la raiz: imagen de Free Fire a sangre y copy encima.

    Es la misma pieza visual de la consola (``/galaxy``), de modo que ``/`` y la
    consola comparten portada y la web se lee como una sola app. La imagen vive
    en los recursos del tema y se sirve desde el propio origen, asi que la CSP
    ``img-src 'self'`` la cubre sin abrir ningun host remoto.
    """
    greeting = ""
    if user:
        who = user.get("display_name") or user.get("email") or ""
        if who:
            greeting = f'<p class="gx-kicker">Hola, {esc(who)}</p>'
    return (
        '<section class="gx-hero">'
        f'<img class="gx-hero-img" src="{chrome.asset("hero-banner-main")}" '
        'alt="Jugador de Free Fire en accion">'
        '<span class="gx-hero-veil"></span>'
        '<div class="gx-hero-copy">'
        + greeting
        + f'<span class="gx-kicker">{esc(BRAND.domain)}</span>'
        f"<h1>{esc(BRAND.full_name)}</h1>"
        "<p class='gx-lead'>La comunidad de Free Fire de "
        "<strong>@kevinff.98</strong>: publica, sigue UIDs y comparte tus "
        "partidas. Sin pedir tu contrasena ni codigos de acceso.</p>"
        '<div class="gx-actions">'
        '<a class="gx-btn gx-sec" href="/portal">Registrar una solicitud</a>'
        '<a class="gx-btn gx-sec" href="/portal/consulta">Consultar mi solicitud</a>'
        "</div></div></section>"
    )


def _guest_cta() -> str:
    """Bloque para quien no ha entrado. Invita a publicar; no finge un formulario."""
    return (
        '<div class="gx-compose gx-guest">'
        "<p><strong>Este es el feed de la comunidad.</strong> Puedes leerlo entero "
        "sin cuenta. Para publicar necesitas una sesion: es lo que firma tu "
        "nombre en cada publicacion.</p>"
        '<div class="gx-actions">'
        '<a class="gx-btn" href="/cuenta/feed">Publicar en el feed</a>'
        '<a class="gx-btn gx-sec" href="/consulta">Descubrir un perfil</a>'
        "</div></div>"
    )


def _moderation_script(nonce: str) -> str:
    """Filtro de aviso en el cliente. Comodidad, no seguridad.

    El servidor vuelve a filtrar al recibir el formulario, asi que evadir este
    script no publica nada: solo ahorra al usuario el viaje de ida y vuelta. Se
    emite con el nonce de la respuesta porque la CSP es ``default-src 'none'``.
    """
    if not nonce:
        return ""
    pattern = client_patterns()
    return (
        f'<script nonce="{esc(nonce)}">'
        "(function(){"
        "var t=document.getElementById('gx_body');"
        "var w=document.getElementById('gx_modwarn');"
        "if(!t||!w)return;"
        f"var re={pattern};"
        "function check(){w.hidden=!re.test(t.value);}"
        "t.addEventListener('input',check);check();"
        "})();"
        "</script>"
    )


def _uploader_script(nonce: str) -> str:
    """Adjuntos del compositor: imagen y clip de 30 s.

    Sube el fichero en cuanto se elige (con ``fetch`` al endpoint que dice el
    ``data-upload``), guarda la URL devuelta en el campo oculto y avisa del
    estado en un ``aria-live``. El clip se valida aqui a 30 s: el cliente puede
    leer ``duration`` de un ``<video>`` sin decodificar nada, cosa que el
    servidor no puede hacer sin arrastrar un decodificador. El servidor valida
    lo que si controla (bytes y tamano). Sin JS no hay adjunto, pero publicar
    texto sigue funcionando.
    """
    if not nonce:
        return ""
    return (
        f'<script nonce="{esc(nonce)}">'
        "(function(){"
        "var MAXS=30;"
        "function note(m){var n=document.getElementById('gx_attach_note');"
        "if(n)n.textContent=m||'';}"
        "function readToken(){var t=document.querySelector('input[name=csrf_token]');"
        "return t?t.value:'';}"
        "function duration(file){return new Promise(function(res,rej){"
        "var v=document.createElement('video');v.preload='metadata';"
        "v.onloadedmetadata=function(){URL.revokeObjectURL(v.src);res(v.duration);};"
        "v.onerror=function(){URL.revokeObjectURL(v.src);rej(new Error('meta'));};"
        "v.src=URL.createObjectURL(file);});}"
        "function upload(input){"
        "var f=input.files&&input.files[0];if(!f)return;"
        "var target=document.getElementById(input.getAttribute('data-target'));"
        "var secs=input.getAttribute('data-seconds');"
        "note('Subiendo...');"
        "var ready=duration(f).catch(function(){return 0;});"
        "ready.then(function(d){"
        "if(input.id==='gx_clip'&&d&&d>MAXS){"
        "note('El clip dura '+Math.round(d)+' s; el maximo es '+MAXS+' s.');"
        "input.value='';if(target)target.value='';return;}"
        "var fd=new FormData();fd.append('file',f);fd.append('csrf_token',readToken());"
        "fetch(input.getAttribute('data-upload'),{method:'POST',body:fd,"
        "credentials:'same-origin'})"
        ".then(function(r){return r.json().catch(function(){return {ok:false};});})"
        ".then(function(j){"
        "if(!j.ok){note(j.message||'No se pudo subir el archivo.');return;}"
        "if(target)target.value=j.url;"
        "if(secs&&d){var s=document.getElementById(secs);if(s)s.value=String(Math.round(d));}"
        "note('Adjunto listo.');})"
        ".catch(function(){note('Sin conexion: no se subio el archivo.');});"
        "});}"
        "['gx_img','gx_clip'].forEach(function(id){"
        "var i=document.getElementById(id);"
        "if(i)i.addEventListener('change',function(){upload(i);});});"
        "})();"
        "</script>"
    )


def _optimistic_like_script(nonce: str) -> str:
    """Reaccion optimista sobre el corazon del feed. Mejora, no seguridad.

    Intercepta el envio del formulario, pinta el cambio al instante y lo revierte
    si la peticion falla o el servidor responde con un error. El formulario sigue
    siendo un POST real: sin JS funciona igual (con recarga), y con JS el estado
    del servidor manda en cuanto responde. Se emite con el nonce de la respuesta
    porque la CSP es ``default-src 'none'``; ``connect-src 'self'`` ya permite el
    ``fetch`` al propio origen.
    """
    if not nonce:
        return ""
    return (
        f'<script nonce="{esc(nonce)}">'
        "(function(){"
        "function paint(f,on){"
        "var b=f.querySelector('.gx-like');if(!b)return;"
        "var c=b.querySelector('.gx-count');if(!c)return;"
        "var n=parseInt(c.textContent,10)||0;"
        "n=on?n+1:Math.max(0,n-1);c.textContent=String(n);"
        "b.classList.toggle('on',on);b.setAttribute('aria-pressed',on?'true':'false');"
        "var l=b.querySelector('.gx-lbl');if(l)l.textContent=on?'Te gusta':'Me gusta';"
        "}"
        "document.addEventListener('submit',function(e){"
        "var f=e.target;if(!f||!f.classList||!f.classList.contains('gx-likeform'))return;"
        "e.preventDefault();"
        "var btn=f.querySelector('.gx-like');"
        "var wasOn=btn&&btn.classList.contains('on');"
        "paint(f,!wasOn);"
        "if(btn){btn.disabled=true;btn.classList.add('gx-busy');}"
        "function done(){if(btn){btn.disabled=false;btn.classList.remove('gx-busy');}}"
        "function send(n){"
        "fetch(f.action,{method:'POST',body:new FormData(f),"
        "credentials:'same-origin',redirect:'follow',headers:{'X-Requested-With':'fetch'}})"
        ".then(function(r){if(!r.ok)throw new Error('http '+r.status);done();})"
        ".catch(function(e){if(n>0){setTimeout(function(){send(n-1);},600);return;}"
        "paint(f,wasOn);done();});"
        "}"
        "send(1);"
        "});"
        "})();"
        "</script>"
    )


def _share_script(nonce: str) -> str:
    """Comparte la publicacion sin salir de la pagina.

    Antes el boton era un enlace a ``/galaxy#feed``: sacaba al visitante de la
    web publica y lo metia en la consola, el mismo salto de superficie que se
    corrigio en la barra inferior. Ahora usa la Web Share API cuando existe
    (movil) y cae al portapapeles con un aviso breve; sin ninguno de los dos no
    se hace nada, pero tampoco se navega a otro sitio.
    """
    if not nonce:
        return ""
    return (
        f'<script nonce="{esc(nonce)}">'
        "(function(){"
        "function flash(btn,txt){"
        "var l=btn.querySelector('span:last-child');if(!l)return;"
        "var old=l.textContent;l.textContent=txt;"
        "setTimeout(function(){l.textContent=old;},1600);}"
        "document.addEventListener('click',function(e){"
        "var btn=e.target&&e.target.closest?e.target.closest('.gx-share'):null;"
        "if(!btn)return;"
        "var url=location.origin+location.pathname+'#post-'+btn.getAttribute('data-share-post');"
        "var title=document.title;"
        "if(navigator.share){"
        "navigator.share({title:title,url:url}).catch(function(){});return;}"
        "if(navigator.clipboard&&navigator.clipboard.writeText){"
        "navigator.clipboard.writeText(url).then(function(){flash(btn,'Enlace copiado');},"
        "function(){flash(btn,'No se pudo');});return;}"
        "flash(btn,'Copia la barra');"
        "});"
        "})();"
        "</script>"
    )


def feed_page(
    *,
    posts: list[dict],
    user: dict | None,
    csrf: str,
    provider_available: bool,
    allowed_regions: list[str],
    message: str = "",
    message_kind: str = "",
    toasts: list[dict] | None = None,
    nonce: str = "",
    social: dict[int, dict] | None = None,
    can_interact: bool = False,
    notifications: list[dict] | None = None,
    unread: int = 0,
    follow_targets: dict[int, bool] | None = None,
    official_only: bool = False,
    weekly: dict | None = None,
    hall: dict | None = None,
) -> str:
    """Portada social completa, lista para devolver como ``HTMLResponse``.

    ``social`` trae, por id de publicacion, los comentarios y reacciones reales;
    ``can_interact`` indica si hay sesion, que es lo unico que permite escribir.

    ``official_only`` distingue la portada (solo comunicados de cuentas
    verificadas) del muro de Comunidad (todo el feed). En la portada, ademas, se
    pinta el mini-widget del ranking semanal del Pase Epico y, con ``hall``, el
    Salon de la Fama y la guia de marcos.
    """
    notice = _AVAILABLE_NOTICE if provider_available else _UNAVAILABLE_NOTICE
    if message:
        notice = (
            f'<div class="gx-note {"gx-ok" if message_kind == "ok" else "gx-warn"}">'
            f"{esc(message)}</div>"
        )

    region_opts = '<option value="">Sin region</option>' + "".join(
        f'<option value="{esc(r)}">{esc(r)}</option>' for r in allowed_regions
    )

    counts = social or {}
    follow_map = follow_targets or {}
    if posts:
        can_delete = bool(user)
        viewer_id = int((user or {}).get("id") or 0)
        cards = "".join(
            _post_card(
                p,
                can_delete=can_delete,
                social=counts.get(int(p["id"])),
                csrf=csrf,
                can_interact=can_interact,
                follow_target=(
                    {
                        "is_self": int((p.get("author") or {}).get("id") or 0) == viewer_id,
                        "is_following": bool(
                            follow_map.get(int((p.get("author") or {}).get("id") or 0))
                        ),
                    }
                    if user and (p.get("author") or {}).get("id")
                    else None
                ),
            )
            for p in posts
        )
    else:
        # El texto del estado vacio depende de la superficie (portada oficial vs
        # muro). Se decide mas abajo, donde se conoce ``official_only``.
        cards = ""

    regions = ", ".join(esc(r) for r in allowed_regions)
    composer = _composer(csrf=csrf, user=user, region_opts=region_opts) if user else _guest_cta()
    ticker = ticker_mod.toasts_html(toasts or [])
    mod_script = _moderation_script(nonce) if user else ""
    like_script = _optimistic_like_script(nonce) if can_interact else ""
    share_script = _share_script(nonce)
    upload_script = _uploader_script(nonce) if user else ""

    # En la portada (solo oficiales) no se invita a publicar: el muro de los
    # jugadores es Comunidad, y el composer ahi solo confundiria el mensaje de la
    # casa con un posteo del visitante. En su lugar va el resumen del Pase Epico.
    if official_only:
        lead_block = _weekly_widget(weekly)
        empty_hint = (
            '<div class="gx-empty"><h3>Todavia no hay comunicados</h3>'
            "<p>El equipo publicara aqui las reglas, los torneos y los avisos. No "
            "rellenamos el hueco con publicaciones de jugadores: el muro completo "
            'vive en <a href="/comunidad">Comunidad</a>.</p></div>'
        )
    else:
        lead_block = composer
        empty_hint = (
            '<div class="gx-empty"><h3>Todavia no hay publicaciones</h3>'
            "<p>El feed esta en marcha y vacio: no rellenamos el hueco con "
            "contenido de ejemplo. La primera publicacion sera real.</p></div>"
        )
    if not cards:
        cards = empty_hint

    # El Salon de la Fama y la guia de marcos son la portada de la casa: solo se
    # pintan en la raiz (``official_only``), no en el muro de Comunidad, donde
    # competirian con el feed.
    hall_block = ""
    if official_only and hall is not None:
        from . import hall_of_fame as hof_mod
        from . import hall_of_fame_page as hof

        hall_block = (
            official_banner()
            + hof.hall_of_fame_card(
                categories=list(hof_mod.CATEGORIES),
                podiums=hall,
                csrf=csrf,
            )
            + hof.frames_guide()
        )

    return (
        chrome.head(BRAND.full_name, body_attrs=' class="gx-feed"')
        + chrome.header(
            active="", user=user, notifications=notifications, unread=unread
        )
        + '<main class="gx-wrap">'
        + _hero(user=user)
        + hall_block
        + notice
        + '<div class="gx-grid">'
        + '<section class="gx-col">'
        + lead_block
        + f'<div class="gx-feedlist">{cards}</div>'
        + "</section>"
        + '<aside class="gx-side">'
        + '<div class="gx-card"><h3>Regiones disponibles</h3>'
        + f"<p class='gx-dim'>{regions}</p></div>"
        + '<div class="gx-card"><h3>Que significa la insignia</h3>'
        + "<p class='gx-dim'>El sello "
        + verified_badge(size=16, label="Ejemplo de sello")
        + " distingue a las cuentas oficiales. Lo otorga el equipo de "
        + f"{esc(BRAND.full_name)}; no se puede activar desde el perfil.</p></div>"
        + '<div class="gx-card"><h3>Sin metricas inventadas</h3>'
        + "<p class='gx-dim'>No veras 'me gusta' ni 'alcance': no son medibles "
        "de forma honesta y preferimos no mostrarlos a mostrarlos falsos.</p></div>"
        # El anuncio vive al final de la columna lateral, despues del contenido
        # util: es un margen, no una interrupcion. Sin red configurada
        # ``ad_unit_html`` devuelve "" y no deja hueco.
        + ad_unit_html(nonce=nonce)
        + "</aside></div></main>"
        + ticker
        + mod_script
        + like_script
        + share_script
        + upload_script
        + chrome.footer()
        + "</body></html>"
    )
