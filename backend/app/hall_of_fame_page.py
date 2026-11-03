"""Salon de la Fama y guia "Como funciona GRIID" para la portada (M75).

Piezas
------
* :func:`hall_of_fame_card` — banner oficial Dark & Gold con la insignia 3D
  Gran Maestro y el podio del TOP 3 en las tres categorias.
* :func:`frames_guide` — guia explicativa con la vista previa de los tres
  marcos de recompensa (Semanal, Mensual y Gran Maestro).

Todo es HTML + CSS inline con SVG en linea: la CSP es ``default-src 'none'``,
asi que no se puede cargar ninguna imagen externa ni una hoja de estilos. El
resultado se sirve tal cual y no depende de JavaScript para verse.
"""

from __future__ import annotations


from . import chrome
from .config import settings
from .html import esc
from .profile_page import FRAMES, frame_shape_attr, frame_style

#: Etiqueta legible de cada metrica del podio.
_METRIC_LABEL = {
    "likes": "likes",
    "puntos": "pts",
    "referidos": "referidos",
}

#: Medallas del podio por posicion: oro, plata, bronce.
_MEDALS = {1: "#FFC94D", 2: "#C7D2DD", 3: "#D89A5E"}

#: Puestos del podio cinematografico. Son tres, igual que las medallas y que el
#: tamano del podio del motor (``hall_of_fame.PODIUM_SIZE``); se declara aqui
#: para no arrastrar el modulo de datos (que importa ``db`` y ``ranks``) al
#: renderizar una tarjeta.
_HERO_SIZE = 3


def _avatar(user: dict, size: int = 56) -> str:
    """Avatar del premiado con su marco, o la inicial si no tiene avatar.

    Se usa la inicial y no una imagen de relleno: la portada no debe inventar
    una cara. Si el avatar guardado no resuelve, ``avatar_svg`` ya devuelve una
    figura generica honesta.
    """
    from .profile_page import avatar_svg

    key = str(user.get("frame") or "")
    css = frame_style(key)
    attr = f' style="{css}"' if css else ""
    shape = frame_shape_attr(key)
    return (
        f'<span class="hof-av"{shape}{attr}>'
        f'{avatar_svg(str(user.get("avatar") or ""), size=size)}</span>'
    )


def _play_svg() -> str:
    """Icono de reproduccion (triangulo), para el boton que abre el videoclip."""
    return (
        '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
        '<path d="M8 5.5v13l11-6.5z"/></svg>'
    )


def _close_svg() -> str:
    """Aspa de cierre del overlay."""
    return (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2.2" stroke-linecap="round" aria-hidden="true">'
        '<path d="M6 6l12 12M18 6L6 18"/></svg>'
    )


def _loop_video_src() -> str:
    """Ruta del bucle cinematico si la pieza esta desplegada, o ``""``.

    Se comprueba el fichero antes de emitir el ``<video>``: pedir un video que
    no existe dejaria un marco negro. Sin la pieza, el boton de la corona no se
    pinta y el Salón se ve igual, sin prometer una intro que no cargaria.
    """
    from pathlib import Path

    loop = Path(__file__).resolve().parent / "static" / "design" / "hero-loop.mp4"
    if not loop.is_file():
        return ""
    return f"{chrome.DESIGN_ASSETS}/hero-loop.mp4?v={esc(settings.revision)}"


def _badge_3d(*, with_play: bool = False) -> str:
    """Insignia 3D del Gran Maestro: corona de puntas con destellos.

    Es SVG + CSS: la corona son tres puntas y la base, con un degradado dorado y
    un halo purpura. Los destellos son circulos con animacion de opacidad, que
    se detiene sola si el sistema pide menos movimiento.

    Con ``with_play`` se superpone el boton que abre el videoclip de
    presentacion. El boton es un ``<button>`` real: sin JavaScript el overlay no
    se abre, pero la corona se ve igual y no se promete nada que no ocurra.
    """
    play = (
        '<button class="hof-cta" type="button" id="hof-open" '
        'aria-label="Ver el videoclip del Salón de la Fama" '
        'title="Ver la presentación">'
        + _play_svg()
        + "</button>"
        if with_play
        else ""
    )
    return (
        '<span class="hof-badge">'
        '<svg viewBox="0 0 96 96" class="hof-badge-svg" aria-hidden="true">'
        "<defs>"
        '<linearGradient id="hofGold" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#FFF1B1"/>'
        '<stop offset=".45" stop-color="#FFC94D"/>'
        '<stop offset="1" stop-color="#B8860B"/>'
        "</linearGradient>"
        '<linearGradient id="hofViolet" x1="0" y1="1" x2="1" y2="0">'
        '<stop offset="0" stop-color="#6C4BD6"/>'
        '<stop offset="1" stop-color="#B98CFF"/>'
        "</linearGradient>"
        "</defs>"
        '<circle cx="48" cy="48" r="42" fill="url(#hofViolet)" opacity=".22"/>'
        '<circle cx="48" cy="48" r="42" fill="none" stroke="url(#hofViolet)" '
        'stroke-width="1.6" opacity=".7"/>'
        '<path d="M20 62 26 30l14 14 8-20 8 20 14-14 6 32Z" fill="url(#hofGold)" '
        'stroke="#7a5a12" stroke-width="1.2" stroke-linejoin="round"/>'
        '<path d="M20 62h56v10a4 4 0 0 1-4 4H24a4 4 0 0 1-4-4Z" '
        'fill="url(#hofViolet)" stroke="#3a2a6a" stroke-width="1.2"/>'
        '<circle cx="34" cy="34" r="2.6" fill="#FFF6D8"/>'
        '<circle cx="48" cy="26" r="2.2" fill="#FFF6D8"/>'
        '<circle cx="62" cy="34" r="2.6" fill="#FFF6D8"/>'
        '<circle cx="48" cy="48" r="3" fill="#FFF6D8" opacity=".9"/>'
        "</svg>"
        '<span class="hof-spark a"></span><span class="hof-spark b"></span>'
        '<span class="hof-spark c"></span>'
        + play
        + "</span>"
    )


def _podium_column(key: str, title: str, subtitle: str, entries: list[dict]) -> str:
    """Una columna compacta del podio (categorias secundarias): hasta tres puestos."""
    rows = []
    for entry in entries:
        pos = int(entry.get("position") or 0)
        medal = _MEDALS.get(pos, "#8E9BB3")
        metric = _METRIC_LABEL.get(str(entry.get("metric") or ""), "")
        score = int(entry.get("score") or 0)
        rows.append(
            f'<li class="hof-row p{pos}" style="--i:{pos}">'
            f'<span class="hof-pos" style="--medal:{medal}">{pos}</span>'
            f"{_avatar(entry)}"
            f'<span class="hof-who">'
            f'<span class="hof-name">{esc(str(entry.get("name") or "Jugador"))}</span>'
            f'<span class="hof-meta">{score} {esc(metric)}'
            f' · {esc(str(entry.get("rank") or ""))}</span></span>'
            f"</li>"
        )
    if not rows:
        rows.append(
            '<li class="hof-empty">Aun sin datos. El podio se llena con '
            "actividad real: nadie entra por invitacion.</li>"
        )
    return (
        f'<div class="hof-col" data-cat="{esc(key)}">'
        f'<h4>{esc(title)}<span class="hof-sub">{esc(subtitle)}</span></h4>'
        f'<ol class="hof-list">{"".join(rows)}</ol></div>'
    )


#: Altura relativa del pedestal de cada puesto. El trono del 1 se eleva en el
#: centro; los costados bajan en escalones. Es solo dibujo: no altera el orden de
#: los datos ni quien ocupa cada puesto.
_PEDESTAL = {1: "tall", 2: "mid", 3: "low"}

#: Marco que se exhibe en la vitrina (podio sin datos). Muestra los tres
#: escalones de la jerarquia geometrica sin coronar a nadie: es una vitrina de
#: premios, no un podio de personas inventadas.
_VITRINE_FRAMES = {1: "granmaestro", 2: "mensual", 3: "semanal"}


def _hero_seat(entry: dict) -> str:
    """Un puesto del podio cinematografico, con su marco real y su corona.

    La corona es exclusiva del puesto 1 (el trono). El marco que se pinta es el
    que la persona lleva de verdad: el TOP 3 gana el Gran Maestro, pero el
    dibujo no se lo atribuye a quien no lo tenga.
    """
    pos = int(entry.get("position") or 0)
    name = esc(str(entry.get("name") or "Jugador"))
    metric = _METRIC_LABEL.get(str(entry.get("metric") or ""), "")
    score = int(entry.get("score") or 0)
    rank = esc(str(entry.get("rank") or ""))
    crown = (
        '<span class="hof-crown" aria-hidden="true">' + chrome.icon("crown") + "</span>"
        if pos == 1
        else ""
    )
    return (
        f'<li class="hof-seat s{pos} {_PEDESTAL.get(pos, "low")}" style="--i:{pos}">'
        + crown
        + _avatar(entry, size=68)
        + f'<span class="hof-seat-name">{name}</span>'
        + f'<span class="hof-seat-score"><b>{score}</b> {esc(metric)}</span>'
        + (f'<span class="hof-seat-rank">{rank}</span>' if rank else "")
        + f'<span class="hof-pedestal" aria-hidden="true"><span>{pos}</span></span>'
        "</li>"
    )


def _hero_vacant(pos: int) -> str:
    """Un puesto libre del podio: la vitrina del marco de ese escalon.

    No inventa un nombre ni una cifra. Exhibe la geometria del premio y declara
    que el puesto esta libre, para que el Salon luzca entero desde el primer
    segundo sin afirmar nada que la base no sostenga.
    """
    key = _VITRINE_FRAMES[pos]
    frame = next((f for f in FRAMES if f.key == key), None)
    label = esc(frame.label) if frame is not None else ""
    crown = (
        '<span class="hof-crown off" aria-hidden="true">'
        + chrome.icon("crown")
        + "</span>"
        if pos == 1
        else ""
    )
    return (
        f'<li class="hof-seat s{pos} {_PEDESTAL.get(pos, "low")} vacant">'
        + crown
        + f'<span class="hof-vitrine" data-frame="{esc(key)}" '
        f'style="{frame_style(key)}" aria-hidden="true"></span>'
        + f'<span class="hof-seat-name">Puesto libre</span>'
        + f'<span class="hof-seat-score">Marco {label}</span>'
        + f'<span class="hof-pedestal" aria-hidden="true"><span>{pos}</span></span>'
        "</li>"
    )


def _podium_hero(title: str, subtitle: str, entries: list[dict]) -> str:
    """El podio cinematografico escalonado de la categoria principal.

    El puesto 1 se eleva en el centro absoluto (el trono) y los puestos 2 y 3 lo
    flanquean a los costados, con alturas decrecientes. Con datos reales, cada
    asiento lee el nombre, la cifra y el marco vivos. Sin datos, los tres
    asientos son la vitrina de los marcos: el podio se ve entero y no corona a
    nadie.
    """
    if entries:
        seats = "".join(_hero_seat(e) for e in entries[:_HERO_SIZE])
        note = (
            '<p class="hof-pod-note">El TOP 3 de esta categoria lleva el '
            "<strong>Marco Gran Maestro</strong>. Se recalcula con hechos reales: "
            "likes recibidos, puntuacion de actividad y referidos activos.</p>"
        )
    else:
        seats = "".join(_hero_vacant(p) for p in (1, 2, 3))
        note = (
            '<p class="hof-pod-note">El podio esta libre. Se llena con actividad '
            "real: <strong>nadie entra por invitacion</strong>.</p>"
        )
    return (
        '<div class="hof-hero">'
        '<div class="hof-hero-head">'
        '<span class="hof-kicker">Podio oficial</span>'
        f'<h4>{esc(title)}<span class="hof-sub">{esc(subtitle)}</span></h4>'
        "</div>"
        f'<ol class="hof-pod">{seats}</ol>'
        f"{note}"
        "</div>"
    )


def hall_of_fame_video_modal() -> str:
    """Overlay cinematografico de presentacion del Salon de la Fama.

    Se emite una sola vez por pagina (el overlay es ``position:fixed``). Sin el
    bucle desplegado devuelve ``""``: no se abre una ventana que no tendria nada
    que mostrar. El video es un fichero propio (``media-src 'self'``), sin
    reproductor de terceros ni peticiones externas, asi que la CSP no cambia.

    El texto de los subtitulos describe solo lo que la pieza es: una intro de
    marca. No se promete locucion ni audio, porque el bucle va mudo.
    """
    src = _loop_video_src()
    if not src:
        return ""
    return (
        '<div class="hof-ov" id="hof-ov" role="dialog" aria-modal="true" '
        'aria-label="Presentacion del Salón de la Fama">'
        '<div class="hof-ov-particles" aria-hidden="true">'
        + "<i></i>" * 8
        + "</div>"
        '<button class="hof-ov-close" type="button" id="hof-close" '
        'aria-label="Cerrar la presentacion">'
        + _close_svg()
        + "</button>"
        '<div class="hof-ov-frame">'
        f'<video class="hof-ov-video" id="hof-video" src="{src}" '
        'poster="' + _loop_poster_src() + '" muted loop playsinline '
        'preload="none" aria-label="Presentacion del Salón de la Fama"></video>'
        '<p class="hof-ov-sub">Bienvenido al <b>Salón de la Fama</b> de GRIID'
        "</p>"
        "</div></div>"
    )


def _loop_poster_src() -> str:
    """Poster del bucle, con marca de build, o ``""`` si no esta desplegado."""
    from pathlib import Path

    poster = (
        Path(__file__).resolve().parent / "static" / "design" / "hero-loop-poster.webp"
    )
    if not poster.is_file():
        return ""
    return f"{chrome.DESIGN_ASSETS}/hero-loop-poster.webp?v={esc(settings.revision)}"


def hall_of_fame_card(
    *, categories: list[tuple[str, str, str]], podiums: dict, csrf: str = ""
) -> str:
    """Banner oficial + podio cinematografico del Salon de la Fama.

    ``categories`` son las tuplas ``(clave, titulo, subtitulo)``; ``podiums`` el
    diccionario de :func:`app.hall_of_fame.podium`. La primera categoria (Rey del
    Muro) ocupa el podio escalonado protagonista; las demas van en columnas
    compactas. Sin datos, el podio exhibe la vitrina de los marcos y cada columna
    muestra un estado vacio honesto, sin nombres inventados.

    El boton de la corona solo aparece si el videoclip esta desplegado: es el
    disparador de :func:`hall_of_fame_video_modal`.
    """
    cats = list(categories)
    hero_key, hero_title, hero_sub = cats[0]
    hero = _podium_hero(hero_title, hero_sub, list(podiums.get(hero_key) or []))
    columns = "".join(
        _podium_column(key, title, subtitle, list(podiums.get(key) or []))
        for key, title, subtitle in cats[1:]
    )
    has_video = bool(_loop_video_src())
    return (
        '<section class="hof gx-card" aria-label="Salon de la Fama">'
        '<div class="hof-banner">'
        + _badge_3d(with_play=has_video)
        + '<div class="hof-copy">'
        '<span class="hof-kicker">Temporada oficial</span>'
        "<h3>Salon de la Fama</h3>"
        "<p>El TOP 3 de cada categoria lleva el <strong>Marco Gran Maestro</strong>, "
        "el unico marco con corona y destellos purpura. Se recalcula con hechos "
        "reales: likes recibidos, actividad y referidos verificados.</p>"
        '<div class="hof-pills">'
        '<span class="hof-pill">Likes legitimados</span>'
        '<span class="hof-pill">Sin multicuentas</span>'
        '<span class="hof-pill">Marco exclusivo TOP 3</span>'
        "</div></div></div>"
        + hero
        + (f'<div class="hof-grid">{columns}</div>' if columns else "")
        + "</section>"
    )


def _frame_preview(key: str) -> str:
    """Muestra grande de un marco, con su etiqueta y como se consigue."""
    frame = next((f for f in FRAMES if f.key == key), None)
    if frame is None:  # pragma: no cover - claves del catalogo cerrado
        return ""
    css = frame_style(key)
    return (
        f'<figure class="fguide-item {esc(key)}">'
        f'<span class="fguide-ring"{frame_shape_attr(key)} style="{css}">'
        '<span class="fguide-face"></span></span>'
        f'<figcaption><strong>{esc(frame.label)}</strong>'
        f'<span>{esc(frame.unlock)}</span></figcaption></figure>'
    )


def frames_guide() -> str:
    """Guia "Como funciona GRIID" con la vista previa de los tres marcos.

    Tres pasos y tres muestras de marco. Las muestras usan el mismo
    ``frame_style`` que el avatar real, asi que lo que se ve aqui es exactamente
    lo que se vera en el perfil cuando se gane.
    """
    steps = (
        ("Publica y participa", "Sube clips, comenta y reacciona. Cada accion real "
         "cuenta para tu actividad y tu rango."),
        ("Completa misiones", "Diarias, semanales y mensuales. Dan creditos y, las "
         "grandes, marcos exclusivos para tu avatar."),
        ("Entra al Salon de la Fama", "El TOP 3 de cada categoria luce el Marco Gran "
         "Maestro mientras defiende su puesto."),
    )
    step_html = "".join(
        f'<li class="fguide-step"><span class="fguide-num">{i}</span>'
        f"<div><strong>{esc(title)}</strong><p>{esc(body)}</p></div></li>"
        for i, (title, body) in enumerate(steps, start=1)
    )
    previews = "".join(_frame_preview(k) for k in ("semanal", "mensual", "granmaestro"))
    return (
        '<section class="fguide gx-card" aria-label="Como funciona GRIID">'
        "<h3>Como funciona GRIID</h3>"
        "<p class='gx-dim'>Sin trucos y sin promesas vacias: la plataforma premia lo "
        "que haces de verdad.</p>"
        f'<ol class="fguide-steps">{step_html}</ol>'
        '<h4 class="fguide-h">Marcos oficiales de avatar</h4>'
        f'<div class="fguide-grid">{previews}</div>'
        '<p class="gx-dim">El marco Semanal premia la constancia, el Mensual se '
        "desbloquea con la mision Estrella del Muro y el Gran Maestro solo lo lleva "
        "el TOP 3 del Salon de la Fama.</p>"
        "</section>"
    )


def hall_of_fame_video_script(nonce: str) -> str:
    """JS del overlay del videoclip: abrir, cerrar y foco atrapado.

    El overlay es ``position:fixed`` y se emite una sola vez por pagina; este
    script lo abre con el boton de la corona y lo cierra con la X, con el clic
    en el velo o con ``Escape``. Al abrir se reproduce el video (mudo, como
    exige el autoplay) y al cerrar se pausa y se rebobina, para que la proxima
    vez empiece de nuevo.

    El foco no se escapa del overlay mientras esta abierto, y vuelve al boton
    que lo abrio al cerrar: mismo criterio que el resto de modales del sitio.
    Se emite con el nonce porque la CSP es ``default-src 'none'``.
    """
    if not nonce:
        return ""
    return (
        f'<script nonce="{esc(nonce)}">'
        "(function(){"
        "var ov=document.getElementById('hof-ov');if(!ov)return;"
        "var vid=document.getElementById('hof-video');"
        "var open=document.getElementById('hof-open');"
        "var close=document.getElementById('hof-close');"
        "var back=null;"
        "function isOpen(){return ov.classList.contains('on');}"
        "function show(){"
        "back=document.activeElement;"
        "ov.classList.add('on');"
        "if(vid){vid.currentTime=0;var p=vid.play();"
        "if(p&&p.catch)p.catch(function(){});}"
        "if(close)close.focus();}"
        "function hide(){"
        "ov.classList.remove('on');"
        "if(vid){try{vid.pause();vid.currentTime=0;}catch(e){}}"
        "if(back&&back.focus)back.focus();}"
        "if(open)open.addEventListener('click',show);"
        "if(close)close.addEventListener('click',hide);"
        "ov.addEventListener('click',function(e){if(e.target===ov)hide();});"
        "document.addEventListener('keydown',function(e){"
        "if(e.key==='Escape'&&isOpen()){hide();return;}"
        "if(e.key!=='Tab'||!isOpen())return;"
        # El foco no sale del overlay: sin esto el Tab recorria la pagina de
        # detras aunque el velo la tapase.
        "var nodes=ov.querySelectorAll("
        "'button:not([disabled]),a[href],[tabindex]:not([tabindex=\"-1\"])');"
        "var list=[];Array.prototype.forEach.call(nodes,function(el){"
        "if(el.offsetParent!==null||el===document.activeElement)list.push(el);});"
        "if(!list.length)return;"
        "var first=list[0],last=list[list.length-1];"
        "if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus();}"
        "else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}"
        "});"
        "})();"
        "</script>"
    )


__all__ = [
    "frames_guide",
    "hall_of_fame_card",
    "hall_of_fame_video_modal",
    "hall_of_fame_video_script",
]
