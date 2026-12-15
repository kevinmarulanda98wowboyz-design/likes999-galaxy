"""GRIID.online — pagina publica de planes (M75).

Una sola pagina autocontenida: una hoja de estilos inline y, como mucho, un
script inline autorizado por el nonce de la respuesta. Sin framework, sin CDN,
sin fuente remota y sin imagen externa, igual que el resto de superficies
publicas. La CSP se mantiene deny-by-default.

Honestidad del cobro
--------------------
Los botones "Elegir plan" solo son enlaces de cobro cuando
:func:`app.plans.checkout_enabled` es verdadero. Mientras la entrega real no
este respaldada por un proveedor autorizado, los botones quedan inertes y la
pagina lo declara en un aviso. La pagina nunca presenta un cobro activo que el
sistema no pueda corresponder.

Todos los valores dinamicos se insertan ya escapados con :func:`esc`.
"""

from __future__ import annotations

from . import chrome
from .ads import ad_unit_html
from .griid_assets import v2_img
from .html import esc
from .plans import (
    capacity_in_calibration,
    checkout_enabled,
    checkout_url,
    current_plans,
)



_TICK = (
    '<svg class="tick" width="15" height="15" viewBox="0 0 24 24" fill="none" '
    'stroke="currentColor" stroke-width="2.6" aria-hidden="true">'
    '<path d="M20 6L9 17l-5-5"/></svg>'
)

_WARN = (
    '<svg class="ic" width="17" height="17" viewBox="0 0 24 24" fill="none" '
    'stroke="currentColor" stroke-width="2" aria-hidden="true">'
    '<path d="M12 3l9 16H3z"/><path d="M12 9v5"/><path d="M12 17h.01"/></svg>'
)


def _num(value: int) -> str:
    """Miles con punto, como se escribe en espanol: ``1500`` -> ``1.500``."""
    return f"{value:,}".replace(",", ".")


_PRIORITY_LABEL = {
    0: "Cola estandar",
    1: "Cola prioritaria",
    2: "Cola VIP",
}


def _priority_label(plan) -> str:
    return _PRIORITY_LABEL.get(int(plan.queue_priority), "Cola estandar")


def _delivery_counter(delivered_24h: int) -> str:
    """Hecho medido de las ultimas 24 h. Cero se declara, no se esconde."""
    return (
        '<p class="btnnote" style="text-align:left;margin:10px 0 0">'
        f"<strong>{_num(int(delivered_24h))}</strong> likes entregados y verificados "
        "en las ultimas 24 h en toda la plataforma. El tope de cada plan se mide "
        "sobre entregas verificadas, no sobre solicitudes aceptadas."
        "</p>"
    )


def _plan_card(plan, *, payments_on: bool, index: int, top: bool) -> str:
    """Una fila de plan, a lo ancho (M91).

    El plan mas caro (``top``) lleva el aro de luz recorriendo el borde y un
    icono 3D dorado; los otros dos usan tonos distintos para que la lista no
    se lea monocroma. El boton solo cobra si ``payments_on`` es verdadero.
    """
    url = checkout_url(plan.code)
    capacity_prefix = (
        "Capacidad actual en calibración"
        if capacity_in_calibration()
        else "Capacidad actual"
    )
    capacity_line = (
        f'<li>{_TICK}<span>hasta {_num(plan.display_likes)} likes/día del plan'
        '<span class="k">Cupo comercial; la entrega se activa cuando el pool '
        "tenga capacidad verificada</span></span></li>"
        f'<li>{_TICK}<span>{capacity_prefix}: hasta {_num(plan.daily_cap)} likes/día '
        "según disponibilidad"
        '<span class="k">Tope de seguridad del servidor y de proteccion de la '
        "cuenta; se cuenta sobre entregas verificadas</span></span></li>"
    )
    features = (
        capacity_line
        + f'<li>{_TICK}<span>{esc(_priority_label(plan))}</span></li>'
        + (
            f'<li>{_TICK}<span>Panel de analitica</span></li>'
            if plan.analytics
            else ""
        )
        + f'<li>{_TICK}<span>{esc(plan.uid_queries_label)} consultas UID por dia</span></li>'
        + f'<li>{_TICK}<span>{esc(plan.history)}</span></li>'
        + f'<li>{_TICK}<span>{esc(plan.support)}</span></li>'
    )
    if url:
        button = (
            f'<a class="btn" href="{esc(url)}" rel="noopener noreferrer">'
            "Elegir plan</a>"
            f'<div class="btnnote">Pago seguro con PayPal.</div>'
        )
    else:
        button = (
            '<span class="btn off" role="button" aria-disabled="true" '
            'title="Cobro no habilitado">Elegir plan</span>'
            '<div class="btnnote">Cobro no habilitado todavia.</div>'
        )
    rec = '<span class="tag">Recomendado</span>' if plan.recommended else ""
    # Insignia flotante sobre el canto de la tarjeta. El plan mas caro (Elite)
    # lleva la de "Elite" en tono frio; el recomendado (Pro), la de "Mas
    # popular". Una por tarjeta: dos cintas iguales en la misma rejilla no
    # informarian de nada.
    if top:
        flag = '<span class="vipflag">Élite</span>'
    elif plan.recommended:
        flag = '<span class="vipflag">Más popular</span>'
    else:
        flag = ""
    tone = "gold" if top else chrome.tone_for(index)
    icon = chrome.icon3d("crown" if top else "bolt", tone=tone, size="lg")
    classes = "viprow ringspin"
    if plan.recommended:
        classes += " rec"
    if top:
        classes += " hot"
    return (
        f'<article class="{classes}">'
        f"{flag}"
        f'<span class="pricon">{icon}</span>'
        f'<div class="prhead"><h2>{esc(plan.name)}</h2>{rec}</div>'
        + (f'<p class="prtag">{esc(plan.tagline)}</p>' if plan.tagline else "")
        + f'<ul class="feat">{features}</ul>'
        f'<div class="prbuy"><div class="price"><b>${plan.price_usd}</b>'
        "<span>USD / mes</span></div>"
        f"{button}</div></article>"
    )


def _planband() -> str:
    """Cabecera horizontal de la seccion de planes.

    Sustituye a la ilustracion decorativa que abria la comparativa: una banda
    sobria con el emblema, el titulo y una linea de apoyo. El emblema es el SVG
    de marca que ya dibuja el armazon (sin imagen externa, la CSP sigue cerrada).
    """
    return (
        '<div class="planband">'
        '<span class="pbmark">'
        + v2_img("badges/badge-elite.svg", alt="", width=54, height=54)
        + "</span>"
        '<div class="pbtx">'
        '<div class="pbk">Membresias VIP</div>'
        '<p class="pbt">Starter · Pro · Elite</p>'
        '<p class="pbs">Elige el nivel que acompaña tu ritmo en Free Fire.</p>'
        "</div></div>"
    )


def _notice(*, payments_on: bool) -> str:
    if payments_on:
        return ""
    return (
        '<div class="notice">' + _WARN + "<div>"
        "<strong>Servicio en preparacion.</strong> Las membresias VIP se muestran "
        "con sus precios y limites oficiales, pero <strong>aun no se cobra</strong>: "
        "la entrega real de likes esta desactivada en esta version porque no existe "
        "un proveedor autorizado. Los botones de pago permanecen inactivos hasta que "
        "esa entrega sea posible; no se realizara ningun cargo."
        "</div></div>"
    )


def plans_page(
    *,
    nonce: str,
    user: dict | None = None,
    notifications: list[dict] | None = None,
    unread: int = 0,
    delivered_24h: int = 0,
) -> str:
    """Render de ``/planes``. ``nonce`` autoriza el script inline bajo la CSP."""
    payments_on = checkout_enabled()
    top_code = max(current_plans(), key=lambda p: p.price_usd).code
    cards = "".join(
        _plan_card(p, payments_on=payments_on, index=i, top=(p.code == top_code))
        for i, p in enumerate(current_plans())
    )

    rows = "".join(
        "<tr>"
        f"<td>{esc(p.name)}</td>"
        f'<td class="n">${p.price_usd}</td>'
        f'<td class="n">hasta {_num(p.display_likes)}/día</td>'
        f'<td class="n">{esc(p.uid_queries_label)}</td>'
        f"<td>{esc(p.history)}</td>"
        f"<td>{esc(p.support)}</td>"
        "</tr>"
        for p in current_plans()
    )

    return (
        chrome.head(
            "GRIID.online — Planes y precios",
            body_attrs=' data-noir="planes"',
            description="Membresias VIP de GRIID.online con precios y limites publicados.",
        )
        # header (canonical chrome)
        + chrome.header(
            active="planes", user=user,
            notifications=notifications, unread=unread,
        )
        # body
        + '<main class="wrap">'
        + '<section class="hero">'
        '<div class="kicker">Membresias VIP</div>'
        '<h1 class="title">ELIGE <em>TU PLAN</em></h1>'
        '<p class="sub">Sube de nivel en Free Fire con likes automatizados y '
        "consultas ilimitadas de UID. Tres niveles, precios claros y limites "
        "publicados: sin costes ocultos y sin promesas que el sistema no pueda "
        "cumplir.</p>"
        "</section>"
        + _notice(payments_on=payments_on)
        + _delivery_counter(delivered_24h)
        + _planband()
        + f'<div class="viprows">{cards}</div>'
        + ad_unit_html(nonce=nonce)
        # comparison table
        + '<section class="panel">'
        + '<h2>Comparativa detallada</h2>'
        '<div style="overflow-x:auto"><table><thead><tr>'
        "<th>Plan</th><th>Precio</th><th>Entrega</th><th>Consultas UID</th>"
        "<th>Historial</th><th>Soporte</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></div>"
        '<p class="btnnote" style="text-align:left;margin-top:12px">Los limites '
        "diarios de likes son topes de seguridad para la estabilidad del servidor y "
        "la proteccion de las cuentas. No constituyen una garantia de entrega "
        "mientras no haya un proveedor autorizado.</p></section>"
        # FAQ
        '<section class="panel"><h2>Preguntas frecuentes</h2><div class="faq">'
        "<details><summary>¿Cuando se activan los pagos?</summary>"
        "<p>Cuando el sistema pueda entregar el servicio de forma real y autorizada. "
        "Hasta entonces la pagina muestra los planes pero no procesa ningun cargo.</p>"
        "</details>"
        "<details><summary>¿Como se gestiona el cobro?</summary>"
        "<p>El cobro se realizara a traves de PayPal. No almacenamos datos de tarjetas "
        "ni credenciales de pago en la plataforma.</p></details>"
        "<details><summary>¿Puedo cancelar cuando quiera?</summary>"
        "<p>Si. La suscripcion se gestiona desde tu propia cuenta de PayPal y puedes "
        "cancelarla en cualquier momento.</p></details>"
        "<details><summary>¿El limite diario de likes es una promesa?</summary>"
        "<p>No. Es un tope maximo de seguridad, no una garantia de entrega. La "
        "entrega depende de la disponibilidad del proveedor autorizado.</p></details>"
        "<details><summary>¿Tengo un bot o una tienda y quiero revender?</summary>"
        "<p>Entonces no buscas una membresia VIP, sino la API mayorista. Conecta tu "
        "bot o tu tienda con una sola llamada, compra cuota al por mayor y vendela "
        "a tu precio. Mira los <a href=\"/vendedores\">planes para revendedores</a>.</p>"
        "</details>"
        "</div></section>"
        # Venta cruzada: el jugador que revende necesita la API, no otra membresia.
        '<section class="panel"><div class="galhead"><h2>¿Tienes un bot o una tienda?</h2>'
        '<span class="badge info">API mayorista</span></div>'
        '<p class="sub" style="text-align:left;margin:6px 0 0">Si lo tuyo es automatizar '
        "y revender, la membresia VIP no es lo que buscas. La <strong>API mayorista</strong> "
        "te da miles de peticiones al dia para conectar tu bot de Discord o de WhatsApp, tu "
        "panel o tu tienda: compras cuota al por mayor y la revendes a tu precio, con tu "
        "marca y tu margen. Planes desde $15 al mes.</p>"
        '<p style="margin-top:14px"><a class="btn" href="/vendedores">Ver la API '
        "mayorista</a></p></section>"
        "</main>"
        # footer (canonical chrome)
        + chrome.footer()
        + "</body></html>"
    )


__all__ = ["plans_page"]
