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


def _rank_chip(post: dict) -> str:
    """Icono de rango al que alude la publicacion, si lo trae."""
    url = post.get("rank_icon_url") or ""
    if not url:
        return ""
    # Solo se admiten rutas propias: un icono remoto seria una peticion a un
    # host de terceros que la CSP estricta bloquea, y un dato del usuario que
    # apunta fuera no se pinta.
    if not url.startswith("/"):
        return ""
    return (
        f'<img class="gx-rank" src="{esc(url)}" alt="Rango" width="26" height="26" '
        'loading="lazy">'
    )


def _official_chip(post: dict) -> str:
    if not post.get("is_official"):
        return ""
    return '<span class="gx-official">OFICIAL</span>'


def rank_chip(rank: dict | None) -> str:
    """Medalla de rango de actividad, junto al nombre del autor.

    La insignia lleva un ``<title>`` con el nombre del rango y su color, para
    que el dato no dependa solo del color. Sin rango no se pinta nada: un hueco
    es mejor que una medalla vacia.
    """
    if not rank:
        return ""
    label = str(rank.get("label") or "").strip()
    color = str(rank.get("color") or "#e6c169").strip()
    if not label:
        return ""
    return (
        f'<span class="gx-rankbadge" role="img" style="--rc:{esc(color)}" '
        f'aria-label="Rango {esc(label)}" title="Rango {esc(label)}">'
        f'<svg viewBox="0 0 24 24" width="13" height="13" aria-hidden="true">'
        '<path d="M12 2.6l2.6 1.7 3.1-.1 1 3 2.6 1.7-.9 3 .9 3-2.6 1.7-1 3'
        '-3.1-.1L12 21.4l-2.6-1.7-3.1.1-1-3L2.7 15l.9-3-.9-3 2.6-1.7 1-3 3.1.1L12 2.6Z" '
        'fill="currentColor"/></svg>'
        f'<span>{esc(label)}</span></span>'
    )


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
) -> str:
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
        '<article class="gx-post">'
        f'<div class="{av_cls}"{av_style} aria-hidden="true">'
        f'{_avatar_html(author.get("avatar"), name, size=44, cls="avsvg")}</div>'
        '<div class="gx-body">'
        '<div class="gx-head">'
        f'{name_html}{badge}{rank_chip(post.get("rank"))}'
        f'{_official_chip(post)}'
        f'{handle_html}'
        f'<span class="gx-meta">{meta}</span></div>'
        f'<p class="gx-text">{esc(post.get("body"))}</p>'
        f'{_likes_breakdown(post)}{_rank_chip(post)}'
        f'{_social_bar(post_id=post_id, likes=likes, comments=comments, liked=liked, csrf=csrf, can_interact=can_interact)}'
        f'{_comment_thread(post_id=post_id, comments=social.get("comment_list") or [], csrf=csrf, can_interact=can_interact)}'
        "</div>"
        f"{remove}"
        "</article>"
    )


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
        f'<a class="gx-act gx-cmuted gx-share" href="/galaxy#feed" '
        f'title="Compartir publicacion">{_share_svg()}<span>Compartir</span></a>'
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
        f'{rank_chip(c.get("rank"))}'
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
        '<p class="gx-modwarn" id="gx_modwarn" hidden>Ese texto no pasara el filtro '
        "de la comunidad. Revisalo antes de publicar.</p>"
        "</form>"
    )


def _hero(*, user: dict | None = None) -> str:
    """Portada Galaxy de la raiz: imagen de Free Fire a sangre y copy encima.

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
        '<a class="gx-btn" href="/galaxy">Abrir la consola</a>'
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
) -> str:
    """Portada social completa, lista para devolver como ``HTMLResponse``.

    ``social`` trae, por id de publicacion, los comentarios y reacciones reales;
    ``can_interact`` indica si hay sesion, que es lo unico que permite escribir.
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
    if posts:
        can_delete = bool(user)
        cards = "".join(
            _post_card(
                p,
                can_delete=can_delete,
                social=counts.get(int(p["id"])),
                csrf=csrf,
                can_interact=can_interact,
            )
            for p in posts
        )
    else:
        cards = (
            '<div class="gx-empty"><h3>Todavia no hay publicaciones</h3>'
            "<p>El feed esta en marcha y vacio: no rellenamos el hueco con "
            "contenido de ejemplo. La primera publicacion sera real.</p></div>"
        )

    regions = ", ".join(esc(r) for r in allowed_regions)
    composer = _composer(csrf=csrf, user=user, region_opts=region_opts) if user else _guest_cta()
    ticker = ticker_mod.toasts_html(toasts or [])
    mod_script = _moderation_script(nonce) if user else ""
    like_script = _optimistic_like_script(nonce) if can_interact else ""

    return (
        chrome.head(BRAND.full_name, body_attrs=' class="gx-feed"')
        + chrome.header(
            active="", user=user, notifications=notifications, unread=unread
        )
        + '<main class="gx-wrap">'
        + _hero(user=user)
        + notice
        + '<div class="gx-grid">'
        + '<section class="gx-col">'
        + composer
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
        + chrome.footer()
        + "</body></html>"
    )
