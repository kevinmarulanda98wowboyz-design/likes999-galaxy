"""Portada social de GRIID.online: el feed como pantalla de inicio.

Sustituye la portada heredada por un feed profesional con estetica **Light
Glassmorphism**: fondo claro, tarjetas translucidas con desenfoque y bordes
suaves. Es una direccion visual distinta de la consola oscura de la raiz,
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

from . import adsense
from . import chrome
from . import social_graph
from . import ticker as ticker_mod
from .ads import ad_unit_html
from .banners import official_banner
from .brand import BRAND
from .dispatch_state import (
    ACTIVE_SYSTEM,
    CONNECTED,
    CONNECTED_LINE,
    CONTROLLED_LINE,
    is_simulating,
)
from .html import esc
from .moderation import client_patterns
from .profile_page import (
    _next_svg_uid,
    avatar_svg,
    frame_shape_attr,
    frame_style,
    is_valid_avatar,
)

#: Aviso de estado cuando no hay proveedor autorizado. El hecho (no se entrega
#: nada) se mantiene palabra por palabra: es el contrato de honestidad que las
#: pruebas fijan.
_UNAVAILABLE_NOTICE = (
    '<div class="gx-note">El envio real esta apagado: no hay ningun proveedor '
    "autorizado. Puedes registrar y seguir tu solicitud; no se enviara ningun "
    "like.</div>"
)

#: Con ``dry_run`` encendido el sistema *si* procesa (registro, cooldown, cuota),
#: asi que "Servicio no disponible" se quedaba corto. Se dice lo que hay: sistema
#: activo en entorno controlado, y sigue sin prometerse ninguna entrega real.
_SIMULATION_NOTICE = (
    '<div class="gx-note gx-warn"><strong>' + ACTIVE_SYSTEM + ":</strong> "
    + CONTROLLED_LINE + "</div>"
)

_AVAILABLE_NOTICE = (
    '<div class="gx-note gx-ok"><strong>' + CONNECTED + ":</strong> "
    + CONNECTED_LINE + " Puedes registrar tu solicitud.</div>"
)

#: Portada de la raiz: el mismo render del tema que usa la consola, servido
#: desde el propio origen (la CSP solo permite imagenes propias o del CDN
#: declarado, asi que no se enlaza a ningun host externo).


def _slot_block(html: str) -> str:
    """Keep a footer ad inside the page's normal content width."""
    return f'<div class="wrap">{html}</div>' if html else ""


def verified_badge(*, size: int = 22, label: str = "Cuenta oficial verificada") -> str:
    """Insignia de cuenta oficial verificada, estilo red social.

    Es un disco azul con degradado, filo claro y una marca blanca gruesa: la
    forma que ya reconoce cualquiera de un vistazo, en vez de un sello poligonal
    que a tamano pequeno se lee como una mancha. El tamano por defecto sube a 22
    px para que la marca se distinga sin acercarse.

    Es un SVG en linea (sin peticion de red, sin dependencia de fuente) con
    ``role="img"`` y un ``<title>`` accesible, para que el distintivo se anuncie
    tambien a quien usa lector de pantalla en vez de quedar como decoracion.
    """
    s = int(size)
    uniq = _next_svg_uid()
    return (
        f'<span class="gx-verified" role="img" aria-label="{esc(label)}" '
        f'title="{esc(label)}">'
        f'<svg viewBox="0 0 24 24" width="{s}" height="{s}" aria-hidden="true">'
        # Id unico por instancia: la misma insignia repetida en una lista de
        # comentarios emitia varios <defs> con el mismo id, y el navegador
        # resolvia todos contra el primero.
        f'<defs><linearGradient id="gxv-{s}-{uniq}" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#4CA0FF"/><stop offset=".5" stop-color="#1877F2"/>'
        '<stop offset="1" stop-color="#0B5FD0"/></linearGradient></defs>'
        f'<circle cx="12" cy="12" r="11" fill="url(#gxv-{s}-{uniq})"/>'
        '<circle cx="12" cy="12" r="11" fill="none" stroke="#fff" '
        'stroke-opacity=".28" stroke-width="1.2"/>'
        '<path d="M7.1 12.4l3.1 3.1 6.7-6.9" fill="none" stroke="#fff" '
        'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>'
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


def _reaction_icons() -> str:
    """Icono SVG de una reaccion, en linea.

    Se dibuja a mano: nada de emoji como imagen ni de fuentes externas, porque
    la CSP es ``default-src 'none'``. El color lo pone el contenedor con la
    variable ``--rc``; el nombre accesible de la reaccion viaja en el ``title``
    del resumen, no aqui (el icono es decorativo, ``aria-hidden``).
    """
    return (
        '<svg class="gx-rx" viewBox="0 0 24 24" width="18" height="18" '
        'fill="none" stroke="currentColor" stroke-width="1.9" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<circle cx="12" cy="12" r="9.2"/>'
        '<path d="M8.4 13.6c.9 1.6 2.1 2.4 3.6 2.4s2.7-.8 3.6-2.4"/>'
        '<path d="M9 9.6h.01M15 9.6h.01"/></svg>'
    )


def _reaction_summary(post_id: int, likes: int, breakdown: list[dict]) -> str:
    """Resumen estilo Facebook: los emotes apilados y el total de reacciones.

    Se pinta solo cuando hay reacciones reales. Cada emote va con su color (el
    ``tone`` del catalogo del servidor, no un color elegido en la vista) y el
    numero es el total de personas que reaccionaron, no la suma de toques: el
    servidor garantiza una reaccion por cuenta y publicacion.
    """
    if not likes:
        return ""
    icons = "".join(
        f'<span class="gx-rico" style="--rc:{esc(item["tone"])}" '
        f'aria-hidden="true">{_reaction_icon(item["key"])}</span>'
        for item in (breakdown or [])[:3]
    )
    names = ", ".join(
        f'{esc(item["label"])} ({int(item["count"])})' for item in (breakdown or [])
    )
    return (
        f'<div class="gx-rsum" data-rsum="{int(post_id)}" '
        f'title="{esc(names)}">'
        f'<span class="gx-rstack">{icons}</span>'
        f'<span class="gx-rtotal">{int(likes):,}</span>'.replace(",", ".")
        + "</div>"
    )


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
    breakdown = list(social.get("breakdown") or [])
    my_kind = str(social.get("reaction") or ("like" if liked else ""))
    saves = int(social.get("saves") or 0)
    saved = bool(social.get("saved"))
    shares = int(social.get("shares") or 0)

    verified = bool(author.get("is_verified"))
    frame_key = str(author.get("frame") or "")
    frame_css = frame_style(frame_key)
    # El marco elegido se aplica sobre el contenedor del avatar. El aro de
    # verificado es otro estado distinto; el marco va por estilo inline para no
    # declarar una clase por cada color de la coleccion. ``data-frame`` solo
    # aparece en los marcos de recompensa, que llevan geometria propia.
    av_style = f' style="{frame_css}"' if frame_css else ""
    av_frame = frame_shape_attr(frame_key)
    av_cls = "gx-av" + (" gx-av-ver" if verified and not frame_css else "")
    author_id = int(author.get("id") or 0)
    if author_id:
        name_html = (
            f'<a class="gx-name" href="/u/{author_id}">{esc(name)}</a>'
        )
    else:
        name_html = f'<span class="gx-name">{esc(name)}</span>'

    return (
        f'<article class="gx-post griid-post" id="post-{int(post_id)}">'
        '<div class="gx-head">'
        f'<div class="{av_cls}"{av_frame}{av_style} aria-hidden="true">'
        f'{_avatar_html(author.get("avatar"), name, size=44, cls="avsvg")}</div>'
        '<div class="gx-who">'
        f'<div class="gx-nameline">{name_html}{badge}'
        f'{_official_chip(post)}{_follow_button(follow_target, author_id, csrf)}</div>'
        f'<div class="gx-meta">{handle_html}{" &middot; " if handle_html else ""}{meta}</div>'
        "</div></div>"
        '<div class="gx-body">'
        f'<p class="gx-text">{esc(post.get("body"))}</p>'
        f'{_post_media(post)}'
        f'{_likes_breakdown(post)}'
        f'{_reaction_summary(post_id, likes, breakdown)}'
        f'{_social_bar(post_id=post_id, likes=likes, comments=comments, liked=liked, my_kind=my_kind, csrf=csrf, can_interact=can_interact, saves=saves, saved=saved, shares=shares)}'
        f'{_comment_thread(post_id=post_id, comments=social.get("comment_list") or [], csrf=csrf, can_interact=can_interact)}'
        "</div>"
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
            '<figure class="gx-media gx-media-clip griid-video-frame">'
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


def _reaction_picker(post_id: int, my_kind: str, csrf: str) -> str:
    """Selector de reacciones: los emotes que aparecen al posarse sobre el boton.

    Es un grupo de formularios POST, uno por reaccion, con la misma ruta que el
    boton principal y ``kind`` distinto. Sin JavaScript el usuario igual puede
    reaccionar (los formularios se envian con su boton), solo que sin la
    animacion de apertura; el comportamiento por defecto no se rompe nunca.

    El estado ``aria-pressed`` marca cual tiene puesta el visitante, y el
    catalogo viene del servidor: la vista no inventa emojis ni colores.
    """
    buttons = []
    for item in social_graph.REACTIONS:
        on = " on" if item["key"] == my_kind else ""
        pressed = "true" if item["key"] == my_kind else "false"
        buttons.append(
            f'<form class="gx-rpick-form" method="post" '
            f'action="/cuenta/feed/{int(post_id)}/me-gusta">'
            f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
            f'<input type="hidden" name="kind" value="{esc(item["key"])}">'
            f'<button type="submit" class="gx-rpick-b{on}" '
            f'style="--rc:{esc(item["tone"])}" '
            f'aria-pressed="{pressed}" '
            f'aria-label="{esc(item["label"])}" title="{esc(item["label"])}">'
            f'{_reaction_icon(item["key"])}</button></form>'
        )
    return (
        f'<div class="gx-rpick" data-rpick="{int(post_id)}" role="group" '
        f'aria-label="Elige una reaccion">{"".join(buttons)}</div>'
    )


def _social_bar(
    *,
    post_id: int,
    likes: int,
    comments: int,
    liked: bool,
    my_kind: str,
    csrf: str,
    can_interact: bool,
    saves: int = 0,
    saved: bool = False,
    shares: int = 0,
) -> str:
    """Barra de acciones de una publicacion: reaccionar, comentar y compartir.

    El boton de reaccion es un formulario POST y no un boton con JS: la reaccion
    es una escritura y sin sesion no puede ocurrir, asi que el estado del
    servidor es la unica verdad. Con sesion, el boton abre el selector de
    reacciones al posarse o al enfocar (lo hace el CSS, no el JS) y cada emote
    es su propio formulario. Sin sesion, el contador se muestra en solo lectura,
    que es lo honesto: un visitante no tiene cuenta con la que reaccionar.
    """
    meta = social_graph.reaction_meta(my_kind) if my_kind else None
    label = meta["label"] if meta else "Me gusta"
    tone = meta["tone"] if meta else "#8a8070"

    if can_interact:
        heart = (
            f'<div class="gx-rwrap">'
            f'<form class="gx-act gx-likeform" method="post" '
            f'action="/cuenta/feed/{post_id}/me-gusta">'
            f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
            f'<button type="submit" class="gx-like{" on" if liked else ""}" '
            f'style="--rc:{esc(tone)}" '
            f'aria-pressed="{"true" if liked else "false"}" '
            f'aria-haspopup="true" '
            f'title="{esc(label)}">{_reaction_icon(my_kind or "like")}'
            f'<span class="gx-lbl">{esc(label)}</span>'
            f'<span class="gx-count">{likes}</span></button></form>'
            f'{_reaction_picker(post_id, my_kind, csrf)}'
            f"</div>"
        )
    else:
        count = f'<span class="gx-count">{likes}</span>' if likes else ""
        heart = (
            f'<span class="gx-act"><span class="gx-like off">'
            f"{_reaction_icon('like')}<span>Me gusta</span>{count}</span></span>"
        )

    ccount = f'<span class="gx-count">{comments}</span>' if comments else ""
    # Compartir registra un hecho real: el contador que se pinta es el que
    # devuelve el servidor, no un "+1" optimista. Por eso el boton es POST con
    # el token de sesion cuando la hay; sin sesion sigue contando (el gesto
    # ocurre), y el endpoint lo acepta con el limite por IP.
    scount = f'<span class="gx-count">{shares}</span>' if shares else ""
    share = (
        f'<form class="gx-act gx-shareform" method="post" '
        f'action="/cuenta/feed/{int(post_id)}/compartir">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        f'<button type="submit" class="gx-act gx-cmuted gx-share" '
        f'data-share-post="{int(post_id)}" '
        f'title="Compartir publicacion">{_share_svg()}'
        f"<span>Compartir</span>{scount}</button></form>"
    )
    # Guardar solo existe con sesion: es una lista personal, y sin cuenta no hay
    # donde guardarla. El formulario es POST y alterna, como la reaccion.
    if can_interact:
        save = (
            f'<form class="gx-act gx-saveform" method="post" '
            f'action="/cuenta/feed/{int(post_id)}/guardar">'
            f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
            f'<button type="submit" class="gx-like gx-save{" on" if saved else ""}" '
            f'aria-pressed="{"true" if saved else "false"}" '
            f'title="{"Quitar de guardados" if saved else "Guardar publicacion"}">'
            f'{_bookmark_svg()}<span class="gx-lbl">'
            f'{"Guardado" if saved else "Guardar"}</span>'
            f'{"<span class=\'gx-count\'>" + str(int(saves)) + "</span>" if saves else ""}'
            f"</button></form>"
        )
    else:
        save = ""
    return (
        '<div class="gx-actions">'
        f"{heart}"
        f'<span class="gx-act gx-cmuted">{_bubble_svg()}<span>Comentarios</span>{ccount}</span>'
        f"{save}"
        f"{share}"
        "</div>"
    )


def _comment_avatar(author: dict) -> str:
    """Avatar de un comentario con su marco, si el autor eligio uno."""
    frame_key = str(author.get("frame") or "")
    frame_css = frame_style(frame_key)
    style = f' style="{frame_css}"' if frame_css else ""
    frame_attr = frame_shape_attr(frame_key)
    return (
        f'<span class="gx-cav"{frame_attr}{style} aria-hidden="true">'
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
        f'{verified_badge(size=16) if (c.get("author") or {}).get("is_verified") else ""}'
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
    """Corazon de ``love``. Se conserva para el resumen historico."""
    return (
        '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
        'stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" '
        'aria-hidden="true"><path d="M12 20.5S3.5 14.8 3.5 9.2A4.7 4.7 0 0 1 12 6.4'
        'a4.7 4.7 0 0 1 8.5 2.8c0 5.6-8.5 11.3-8.5 11.3Z"/></svg>'
    )


def _thumb_svg() -> str:
    """Pulgar de ``like``. No es el corazon: la reaccion por defecto es Me gusta."""
    return (
        '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
        'stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" '
        'stroke-linecap="round" aria-hidden="true">'
        '<path d="M8.8 10.7V20h-3V10.7h3Z"/>'
        '<path d="M8.8 11.2 11.2 5c.3-.9 1.2-1.5 2.1-1.2.9.3 1.4 1.2 1.2 2.1'
        'l-.7 2.9h3.1c1.2 0 2.1 1.1 1.8 2.3l-1.2 5.6c-.2.8-1 1.4-1.8 1.4H8.8Z"/>'
        '</svg>'
    )


def _reaction_icon(key: str) -> str:
    """Icono propio por reaccion; hereda el color del catalogo via ``--rc``."""
    kind = social_graph.normalise_reaction(key)
    if kind == "like":
        return _thumb_svg()
    if kind == "love":
        return _heart_svg()
    if kind == "care":
        return (
            '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
            'stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" '
            'stroke-linecap="round" aria-hidden="true">'
            '<path d="M12 18.5S5.5 14.5 5.5 9.9A3.9 3.9 0 0 1 12 6.6'
            'a3.9 3.9 0 0 1 6.5 3.3c0 4.6-6.5 8.6-6.5 8.6Z"/>'
            '<path d="M4.5 14.5c1.4-.4 2.5.3 3 1.5l.7 1.5M19.5 14.5'
            'c-1.4-.4-2.5.3-3 1.5l-.7 1.5"/></svg>'
        )
    if kind == "haha":
        return (
            '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
            'stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" '
            'stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9.2"/>'
            '<path d="M8.2 9.4c.7-1 1.8-1.3 2.7-.7M15.8 9.4c-.7-1-1.8-1.3-2.7-.7"/>'
            '<path d="M7.8 13.5c1.1 2.6 2.5 3.9 4.2 3.9s3.1-1.3 4.2-3.9H7.8Z"/>'
            '<path d="M10.2 16.8c.6.5 1.2.8 1.8.8s1.2-.3 1.8-.8"/></svg>'
        )
    if kind == "wow":
        return (
            '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
            'stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" '
            'stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9.2"/>'
            '<circle cx="9" cy="10" r=".8" fill="currentColor" stroke="none"/>'
            '<circle cx="15" cy="10" r=".8" fill="currentColor" stroke="none"/>'
            '<ellipse cx="12" cy="15.8" rx="2.3" ry="2.8"/>'
            '<path d="M7.7 7.9c.7-.7 1.6-.9 2.4-.5M16.3 7.9c-.7-.7-1.6-.9-2.4-.5"/></svg>'
        )
    if kind == "sad":
        return (
            '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
            'stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" '
            'stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9.2"/>'
            '<path d="M8.6 9.3h.01M15.4 9.3h.01"/>'
            '<path d="M8.4 17.1c1-1.8 2.2-2.7 3.6-2.7s2.6.9 3.6 2.7"/>'
            '<path d="M17 12.6c0 1.2-.7 2.1-1.6 2.1s-1.6-.9-1.6-2.1c0-1.3 1.6-3 1.6-3s1.6 1.7 1.6 3Z"/></svg>'
        )
    if kind == "angry":
        return (
            '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
            'stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" '
            'stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9.2"/>'
            '<path d="M7.2 8.3 10 9.4M16.8 8.3 14 9.4M8.7 11.2h.01M15.3 11.2h.01"/>'
            '<path d="M8.3 17c.9-1.4 2.2-2.1 3.7-2.1s2.8.7 3.7 2.1"/></svg>'
        )
    if kind == "fire":
        return (
            '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
            'stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" '
            'stroke-linecap="round" aria-hidden="true">'
            '<path d="M13.2 3.4c.4 3.4-2.3 4.2-2.3 6.6 0 1 .5 1.7 1.2 2.1'
            '-.2-1.8.8-2.9 2-3.7 1.8 1.9 2.8 3.9 2.8 6 0 2.9-2.1 5-4.9 5'
            '-3 0-5.1-2.2-5.1-5.1 0-3.5 2.8-6 6.3-10.9Z"/></svg>'
        )
    if kind == "clap":
        return (
            '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
            'stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" '
            'stroke-linecap="round" aria-hidden="true">'
            '<path d="M7.4 14.2c1.5-2.1 3.2-3.4 4.8-4.1l1.1 1.6-3.7 4.1'
            'c-.9 1-2.1.9-2.7.2-.4-.5-.2-1.2.5-1.8Z"/>'
            '<path d="M16.6 14.2c-1.5-2.1-3.2-3.4-4.8-4.1l-1.1 1.6 3.7 4.1'
            'c.9 1 2.1.9 2.7.2.4-.5.2-1.2-.5-1.8Z"/>'
            '<path d="m9 5.8.6 1.6M12 5.2v1.7M15 5.8l-.6 1.6"/></svg>'
        )
    return _reaction_icons()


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


def _bookmark_svg() -> str:
    return (
        '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true">'
        '<path d="M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1z"/>'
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


def _composer(
    *, csrf: str, user: dict | None, region_opts: str, autofocus: bool = False
) -> str:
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
        '<form class="gx-compose griid-composer" method="post" action="/cuenta/feed/publicar">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<div class="gx-compose-row">'
        + avatar
        + '<div class="gx-compose-main">'
        '<label class="gx-sr" for="gx_body">Que quieres compartir</label>'
        '<textarea id="gx_body" name="body" rows="3" maxlength="500" '
        + ("autofocus " if autofocus else "")
        + 'placeholder="Comparte una jugada, un UID que quieras seguir o una duda '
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
        # Nunca el correo completo en un saludo visible: como mucho su parte
        # local, que es el mismo ultimo recurso que usa el resto del sitio.
        who = (
            user.get("display_name")
            or user.get("first_name")
            or str(user.get("email") or "").split("@")[0]
        )
        who = " ".join(str(who).split())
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
        '<a class="gx-btn" href="/cuenta/entrar">Publicar en el feed</a>'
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
    """Reaccion optimista estilo Facebook. Mejora, no seguridad.

    Intercepta el envio de cualquiera de los formularios de reaccion (el boton
    principal y cada emote del selector), pinta el cambio al instante y lo
    revierte si la peticion falla. El servidor responde JSON con el estado
    exacto (total y desglose) y el script lo pinta: lo que se ve al final es lo
    que quedo guardado, no una suposicion del cliente.

    El formulario sigue siendo un POST real: sin JS funciona igual (con recarga),
    y el boton principal sin JS no manda ``kind``, con lo que alterna como antes.
    Se emite con el nonce porque la CSP es ``default-src 'none'``; ``connect-src
    'self'`` ya permite el ``fetch`` al propio origen.
    """
    if not nonce:
        return ""
    # Etiquetas del catalogo, para que el cliente muestre el nombre humano de la
    # reaccion ("Increible") y no su clave ("fire"). Se serializa desde el
    # servidor: la vista no declara nombres por su cuenta.
    labels = "{" + ",".join(
        f'"{item["key"]}":"{item["label"]}"' for item in social_graph.REACTIONS
    ) + "}"
    return (
        f'<script nonce="{esc(nonce)}">'
        "(function(){"
        f"var L={labels};"
        "function label(k){return L[k]||'Me gusta';}"
        # Pinta un nodo de resumen a partir del desglose que devuelve el servidor.
        "function summary(card,likes,breakdown){"
        "if(!card)return;"
        "var box=card.querySelector('.gx-rsum');"
        "if(!likes){if(box)box.hidden=true;return;}"
        "if(!box){"
        "box=document.createElement('div');box.className='gx-rsum';"
        "var acts=card.querySelector('.gx-actions');"
        "if(acts&&acts.parentNode)acts.parentNode.insertBefore(box,acts);else card.appendChild(box);}"
        "box.hidden=false;box.innerHTML='';"
        "var stack=document.createElement('span');stack.className='gx-rstack';"
        "(breakdown||[]).slice(0,3).forEach(function(it){"
        "var o=document.createElement('span');o.className='gx-rico';"
        "o.style.setProperty('--rc',it.tone);"
        "o.appendChild(document.createElement('span'));"
        "o.firstChild.className='gx-rxdot';"
        "o.firstChild.style.background=it.tone;"
        "stack.appendChild(o);});"
        "var total=document.createElement('span');total.className='gx-rtotal';"
        "total.textContent=String(likes);"
        "box.appendChild(stack);box.appendChild(total);}"
        # Pinta el boton principal y el emote activo del selector.
        "function paint(card,reaction,likes){"
        "var b=card.querySelector('.gx-like');"
        "if(b){"
        "var on=!!reaction;"
        "b.classList.toggle('on',on);"
        "b.setAttribute('aria-pressed',on?'true':'false');"
        "var c=b.querySelector('.gx-count');if(c)c.textContent=String(likes);"
        "var l=b.querySelector('.gx-lbl');"
        "if(l)l.textContent=on?label(reaction):'Me gusta';}"
        "card.querySelectorAll('.gx-rpick-b').forEach(function(x){"
        "var k=x.parentNode.querySelector('input[name=kind]');"
        "var sel=k&&k.value===reaction;"
        "x.classList.toggle('on',!!sel);"
        "x.setAttribute('aria-pressed',sel?'true':'false');});}"
        "document.addEventListener('submit',function(e){"
        "var f=e.target;"
        "if(!f||!f.classList||!f.classList.contains('gx-likeform')"
        "&&!f.classList.contains('gx-rpick-form'))return;"
        "var card=f.closest('.gx-post');if(!card)return;"
        "e.preventDefault();"
        # Estado actual leido del DOM: que reaccion esta marcada y cuantas hay.
        "var curBtn=card.querySelector('.gx-rpick-b.on');"
        "var curIn=curBtn?curBtn.parentNode.querySelector('input[name=kind]'):null;"
        "var cur=curIn?curIn.value:'';"
        "var likeBtn=card.querySelector('.gx-like');"
        "var prevLikes=parseInt((likeBtn&&likeBtn.querySelector('.gx-count')||{}).textContent,10)||0;"
        "var kindInput=f.querySelector('input[name=kind]');"
        "var kind=kindInput?kindInput.value:'';"
        "var wasOn=!!cur;"
        "var next;"
        "if(!kind){next=wasOn?'':'like';}"
        "else{next=(cur===kind)?'':kind;}"
        "var delta=(next&&!wasOn)?1:(!next&&wasOn)?-1:0;"
        "paint(card,next,Math.max(0,prevLikes+delta));"
        "var btn=f.querySelector('button');"
        "if(btn){btn.disabled=true;btn.classList.add('gx-busy');}"
        "function done(){if(btn){btn.disabled=false;btn.classList.remove('gx-busy');}}"
        "function send(n){"
        "fetch(f.action,{method:'POST',body:new FormData(f),"
        "credentials:'same-origin',redirect:'follow',headers:{'X-Requested-With':'fetch'}})"
        ".then(function(r){if(!r.ok)throw new Error('http '+r.status);return r.json();})"
        ".then(function(s){paint(card,s.reaction||'',s.likes||0);"
        "summary(card,s.likes||0,s.breakdown||[]);done();})"
        ".catch(function(){if(n>0){setTimeout(function(){send(n-1);},600);return;}"
        "paint(card,cur,prevLikes);done();});}"
        "send(1);"
        "});"
        # En tactil no hay hover: el primer toque abre el selector y el segundo
        # elige. En raton, el hover ya lo abre y este codigo no interfiere.
        "if(matchMedia('(hover:none)').matches){"
        "document.addEventListener('click',function(e){"
        "var b=e.target&&e.target.closest?e.target.closest('.gx-like'):null;"
        "if(!b)return;var w=b.closest('.gx-rwrap');"
        "if(w&&!w.classList.contains('gx-open')){e.preventDefault();"
        "document.querySelectorAll('.gx-rwrap.gx-open').forEach(function(o){"
        "o.classList.remove('gx-open');});w.classList.add('gx-open');}});}"
        "})();"
        "</script>"
    )


def _optimistic_save_script(nonce: str) -> str:
    """Guardado optimista: alterna al instante y confirma con el servidor.

    Mismo criterio que la reaccion: el formulario es un ``POST`` real (sin JS
    funciona con recarga) y el script solo adelanta el pintado. Lo que queda al
    final es lo que el servidor confirmo, no una suposicion del cliente: si la
    peticion falla, se revierte el estado que habia.

    Se emite con el nonce porque la CSP es ``default-src 'none'``; ``connect-src
    'self'`` ya permite el ``fetch`` al propio origen.
    """
    if not nonce:
        return ""
    return (
        f'<script nonce="{esc(nonce)}">'
        "(function(){"
        "function paint(card,saved,saves){"
        "var b=card.querySelector('.gx-save');if(!b)return;"
        "b.classList.toggle('on',saved);"
        "b.setAttribute('aria-pressed',saved?'true':'false');"
        "var l=b.querySelector('.gx-lbl');if(l)l.textContent=saved?'Guardado':'Guardar';"
        "var c=b.querySelector('.gx-count');"
        "if(saves>0){if(!c){c=document.createElement('span');c.className='gx-count';"
        "b.appendChild(c);}c.textContent=String(saves);}"
        "else if(c){c.remove();}}"
        "document.addEventListener('submit',function(e){"
        "var f=e.target;"
        "if(!f||!f.classList||!f.classList.contains('gx-saveform'))return;"
        "var card=f.closest('.gx-post');if(!card)return;"
        "e.preventDefault();"
        "var btn=f.querySelector('.gx-save');if(!btn)return;"
        "var wasOn=btn.classList.contains('on');"
        "var prev=parseInt((btn.querySelector('.gx-count')||{}).textContent,10)||0;"
        "paint(card,!wasOn,Math.max(0,prev+(wasOn?-1:1)));"
        "btn.disabled=true;"
        "fetch(f.action,{method:'POST',body:new FormData(f),"
        "credentials:'same-origin',redirect:'follow',"
        "headers:{'X-Requested-With':'fetch'}})"
        ".then(function(r){if(!r.ok)throw new Error('http '+r.status);return r.json();})"
        ".then(function(s){paint(card,!!s.saved,s.saves||0);btn.disabled=false;})"
        ".catch(function(){paint(card,wasOn,prev);btn.disabled=false;});"
        "});"
        "})();"
        "</script>"
    )


def _share_script(nonce: str) -> str:
    """Comparte la publicacion y registra el gesto, sin salir de la pagina.

    Antes el boton era un enlace a ``/galaxy#feed``: sacaba al visitante de la
    web publica y lo metia en la consola, el mismo salto de superficie que se
    corrigio en la barra inferior. Ahora el boton es un formulario ``POST`` que
    registra el compartido real en el servidor y, ademas, abre la Web Share API
    (movil) o copia el enlace. El contador que queda en pantalla es el total que
    devuelve el servidor, no un "+1" del cliente: se comparte y se cuenta, en ese
    orden, para que el numero nunca adelante al hecho.

    El formulario sigue siendo un ``POST`` real: sin JS, enviarlo redirige y el
    compartido se registra igual (solo se pierde el dialogo nativo del sistema).
    """
    if not nonce:
        return ""
    return (
        f'<script nonce="{esc(nonce)}">'
        "(function(){"
        "function flash(btn,txt){"
        "var l=btn.querySelector('.gx-lbl')||btn.querySelector('span:last-child');"
        "if(!l)return;"
        "var old=l.textContent;l.textContent=txt;"
        "setTimeout(function(){l.textContent=old;},1600);}"
        "function native(url,title){"
        "if(navigator.share){navigator.share({title:title,url:url}).catch(function(){});return;}"
        "if(navigator.clipboard&&navigator.clipboard.writeText){"
        "navigator.clipboard.writeText(url).catch(function(){});return;}}"
        "document.addEventListener('submit',function(e){"
        "var f=e.target;"
        "if(!f||!f.classList||!f.classList.contains('gx-shareform'))return;"
        "e.preventDefault();"
        "var btn=f.querySelector('.gx-share');if(!btn)return;"
        "var id=btn.getAttribute('data-share-post');"
        "var url=location.origin+location.pathname+'#post-'+id;"
        "native(url,document.title);"
        "btn.disabled=true;"
        "fetch(f.action,{method:'POST',body:new FormData(f),"
        "credentials:'same-origin',redirect:'follow',"
        "headers:{'X-Requested-With':'fetch'}})"
        ".then(function(r){if(!r.ok)throw new Error('http '+r.status);return r.json();})"
        ".then(function(s){"
        # El contador se pinta con el total del servidor. Si no habia contador
        # (cero compartidos), se crea ahora: el primer gesto es el que lo estrena.
        "var c=btn.querySelector('.gx-count');"
        "if(!c){c=document.createElement('span');c.className='gx-count';"
        "btn.appendChild(c);}"
        "c.textContent=String(s.shares||0);"
        "btn.disabled=false;flash(btn,'Compartido');})"
        ".catch(function(){btn.disabled=false;flash(btn,'No se pudo');});"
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
    active_tab: str = "general",
    focus_composer: bool = False,
) -> str:
    """Portada social completa, lista para devolver como ``HTMLResponse``.

    ``social`` trae, por id de publicacion, los comentarios y reacciones reales;
    ``can_interact`` indica si hay sesion, que es lo unico que permite escribir.

    ``official_only`` distingue la portada (solo comunicados de cuentas
    verificadas) del muro de Comunidad (todo el feed). En la portada, ademas, se
    pinta el mini-widget del ranking semanal del Pase Epico y, con ``hall``, el
    Salon de la Fama y la guia de marcos.
    """
    if provider_available:
        notice = _AVAILABLE_NOTICE
    elif is_simulating():
        notice = _SIMULATION_NOTICE
    else:
        notice = _UNAVAILABLE_NOTICE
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
    composer = (
        _composer(
            csrf=csrf, user=user, region_opts=region_opts,
            autofocus=focus_composer,
        )
        if user
        else _guest_cta()
    )
    active_tab = active_tab if active_tab in {"general", "videos", "comunicados"} else "general"
    feed_tabs = (
        '<nav class="gx-tabs" data-noir="tabs" aria-label="Filtros del muro">'
        f'<a class="{"on" if active_tab == "general" else ""}" href="/comunidad">'
        "Feed general</a>"
        f'<a class="{"on" if active_tab == "videos" else ""}" '
        'href="/comunidad?tab=videos">Videos</a>'
        f'<a class="{"on" if active_tab == "comunicados" else ""}" '
        'href="/comunidad?tab=comunicados">Comunicados</a>'
        "</nav>"
    )
    ticker = ticker_mod.toasts_html(toasts or [])
    mod_script = _moderation_script(nonce) if user else ""
    like_script = _optimistic_like_script(nonce) if can_interact else ""
    save_script = _optimistic_save_script(nonce) if can_interact else ""
    share_script = _share_script(nonce)
    upload_script = _uploader_script(nonce) if user else ""
    # El overlay del Salón de la Fama solo se emite en la portada (donde se pinta
    # el bloque). El script se emite con el mismo criterio, para no dejar codigo
    # suelto cuando no hay overlay.
    hof_script = ""
    if official_only and hall is not None:
        from . import hall_of_fame_page as hof_mod

        hof_script = hof_mod.hall_of_fame_video_script(nonce)

    # En la portada (solo oficiales) no se invita a publicar: el muro de los
    # jugadores es Comunidad, y el composer ahi solo confundiria el mensaje de la
    # casa con un posteo del visitante. En su lugar va el resumen del Pase Epico.
    if official_only:
        lead_block = feed_tabs + _weekly_widget(weekly)
        empty_hint = (
            '<div class="gx-empty"><h3>Todavia no hay comunicados</h3>'
            "<p>El equipo publicara aqui las reglas, los torneos y los avisos. No "
            "rellenamos el hueco con publicaciones de jugadores: el muro completo "
            'vive en <a href="/comunidad">Comunidad</a>.</p></div>'
        )
    else:
        lead_block = feed_tabs + composer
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
            + hof.hall_of_fame_video_modal()
            + hof.frames_guide()
        )

    return (
        chrome.head(
            BRAND.full_name,
            body_attrs=' class="gx-feed" data-noir="comunidad"',
            include_adsense=True,
        )
        + chrome.header(
            active="comunidad", user=user, notifications=notifications, unread=unread
        )
        + '<main class="gx-wrap griid-community">'
        + _hero(user=user)
        + hall_block
        + notice
        + '<div class="gx-grid">'
        + '<section class="gx-col">'
        + lead_block
        + f'<div class="gx-posts">{cards}</div>'
        + "</section>"
        + '<aside class="gx-side">'
        + '<div class="gx-card"><h3>Regiones disponibles</h3>'
        + f"<p class='gx-dim'>{regions}</p></div>"
        + '<div class="gx-card"><h3>Que significa la insignia</h3>'
        + "<p class='gx-dim'>El sello "
        + verified_badge(size=20, label="Ejemplo de sello")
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
        + _slot_block(
            adsense.slot_html("griid_comunidad_footer", nonce=nonce)
            if not official_only
            else ""
        )
        + ticker
        + mod_script
        + like_script
        + save_script
        + share_script
        + hof_script
        + upload_script
        + chrome.footer()
        + "</body></html>"
    )
