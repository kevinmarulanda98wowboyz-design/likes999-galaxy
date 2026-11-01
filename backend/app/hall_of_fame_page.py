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


from .html import esc
from .profile_page import FRAMES, frame_style

#: Etiqueta legible de cada metrica del podio.
_METRIC_LABEL = {
    "likes": "likes",
    "puntos": "pts",
    "referidos": "referidos",
}

#: Medallas del podio por posicion: oro, plata, bronce.
_MEDALS = {1: "#FFC94D", 2: "#C7D2DD", 3: "#D89A5E"}


def _avatar(user: dict, size: int = 56) -> str:
    """Avatar del premiado con su marco, o la inicial si no tiene avatar.

    Se usa la inicial y no una imagen de relleno: la portada no debe inventar
    una cara. Si el avatar guardado no resuelve, ``avatar_svg`` ya devuelve una
    figura generica honesta.
    """
    from .profile_page import avatar_svg

    css = frame_style(str(user.get("frame") or ""))
    attr = f' style="{css}"' if css else ""
    return f'<span class="hof-av"{attr}>{avatar_svg(str(user.get("avatar") or ""), size=size)}</span>'


def _badge_3d() -> str:
    """Insignia 3D del Gran Maestro: corona de puntas con destellos.

    Es SVG + CSS: la corona son tres puntas y la base, con un degradado dorado y
    un halo purpura. Los destellos son circulos con animacion de opacidad, que
    se detiene sola si el sistema pide menos movimiento.
    """
    return (
        '<span class="hof-badge" aria-hidden="true">'
        '<svg viewBox="0 0 96 96" class="hof-badge-svg">'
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
        "</span>"
    )


def _podium_column(key: str, title: str, subtitle: str, entries: list[dict]) -> str:
    """Una columna del podio: titulo, subtitulo y hasta tres puestos."""
    rows = []
    for entry in entries:
        pos = int(entry.get("position") or 0)
        medal = _MEDALS.get(pos, "#8E9BB3")
        metric = _METRIC_LABEL.get(str(entry.get("metric") or ""), "")
        score = int(entry.get("score") or 0)
        rows.append(
            f'<li class="hof-row p{pos}">'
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


def hall_of_fame_card(*, categories: list[tuple[str, str, str]], podiums: dict, csrf: str = "") -> str:
    """Banner oficial + podio del Salon de la Fama.

    ``categories`` son las tuplas ``(clave, titulo, subtitulo)``; ``podiums`` el
    diccionario de :func:`app.hall_of_fame.podium`. Sin datos, cada columna
    muestra un estado vacio honesto en lugar de nombres inventados.
    """
    columns = "".join(
        _podium_column(key, title, subtitle, list(podiums.get(key) or []))
        for key, title, subtitle in categories
    )
    return (
        '<section class="hof gx-card" aria-label="Salon de la Fama">'
        '<div class="hof-banner">'
        + _badge_3d()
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
        f'<div class="hof-grid">{columns}</div>'
        "</section>"
    )


def _frame_preview(key: str) -> str:
    """Muestra grande de un marco, con su etiqueta y como se consigue."""
    frame = next((f for f in FRAMES if f.key == key), None)
    if frame is None:  # pragma: no cover - claves del catalogo cerrado
        return ""
    css = frame_style(key)
    return (
        f'<figure class="fguide-item {esc(key)}">'
        f'<span class="fguide-ring" style="{css}">'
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


__all__ = ["frames_guide", "hall_of_fame_card"]
