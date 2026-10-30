"""M83 — LIKES999 GALAXY, consola movil de una sola pagina.

El boceto aprobado pide tres pantallas (Inicio, Planes, Perfil) dentro de **un
solo documento**: cambiar de pestana no recarga, solo alterna la clase
``.active`` de cada ``<section class="screen">``. Este modulo monta esa
maqueta y nada mas; la logica de datos sigue donde estaba
(``/api/public/scan`` para el perfil, ``/galaxy/solicitud`` para registrar la
peticion).

Tres reglas del proyecto que esta maqueta respeta y conviene tener a la vista:

* **El despacho real sigue apagado.** Ningun boton de esta pantalla promete
  likes. El anuncio premiado desbloquea *la consulta*, y la pantalla lo dice con
  esas palabras: se entrega el dato del perfil, no likes.
* **Los anuncios no interrumpen.** Los espacios son bloques en el flujo normal
  (nunca ``position:fixed``), y el video premiado solo aparece cuando el usuario
  lo pide con un boton.
* **La pasarela es una simulacion.** El modal de pago se rotula *DEMO* y no
  llama a ninguna pasarela: ``checkout_enabled()`` sigue siendo la unica puerta
  a un cobro real, y hoy esta cerrada.
"""

from __future__ import annotations

from . import chrome
from .banners import slot_html, social_bar_html
from .html import esc
from .plans import PLANS

#: Trazos de los iconos, en un solo sitio. Cada uno es el ``d`` de un ``<path>``
#: sobre un ``viewBox`` de 24x24, sin relleno: se hereda el color del contenedor.
_ICONS: dict[str, str] = {
    "home": "M3 10.5 12 3l9 7.5M5.5 9.5V21h13V9.5M10 21v-6h4v6",
    "user": "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4.5 20.5a7.5 7.5 0 0 1 15 0",
    "heart": "M12 20s-7.5-4.6-7.5-9.4A4.1 4.1 0 0 1 12 8a4.1 4.1 0 0 1 7.5 2.6C19.5 15.4 12 20 12 20Z",
    "clock": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 7.5V12l3 2",
    "crown": "M3 8l4 3 5-6 5 6 4-3-2 11H5L3 8Z",
    "gear": "M12 15.2a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4ZM19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2 2 2 0 1 1-4 0 1.7 1.7 0 0 0-2.9-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 2.6 15a2 2 0 1 1 0-4 1.7 1.7 0 0 0 1.2-2.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 9.5 4.1a2 2 0 1 1 4 0A1.7 1.7 0 0 0 16.4 5.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1A1.7 1.7 0 0 0 21.4 11a2 2 0 1 1 0 4Z",
    "help": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM9.6 9.4a2.5 2.5 0 0 1 4.9.6c0 1.7-2.5 2.5-2.5 2.5M12 16.5h.01",
    "shield": "M12 3l7.5 3v5.5c0 4.3-3 8.2-7.5 9.5-4.5-1.3-7.5-5.2-7.5-9.5V6L12 3Z",
    "logout": "M15 17l5-5-5-5M20 12H9M12 20H5V4h7",
    "check": "M4 12.5l5 5L20 6.5",
    "play": "M8 5.5v13l11-6.5-11-6.5Z",
    "bag": "M5 8h14l-1 12H6L5 8ZM9 8V6.5a3 3 0 0 1 6 0V8",
}


def _svg(name: str, *, cls: str = "") -> str:
    """Un icono del juego, sin relleno, para heredar el color del contenedor."""
    d = _ICONS.get(name, "")
    c = f' class="{cls}"' if cls else ""
    return (
        f'<svg{c} viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        f'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" '
        f'aria-hidden="true"><path d="{d}"/></svg>'
    )


# --------------------------------------------------------------------------- #
# Chrome de la aplicacion
# --------------------------------------------------------------------------- #
def _appbar(*, source_key: str, is_real_source: bool) -> str:
    """Cabecera compacta: menu, marca y el estado de la fuente.

    El indicador de la derecha dice la verdad: verde neon solo cuando hay una
    fuente real; en gris cuando son datos de demostracion.
    """
    if is_real_source:
        live = (
            '<span class="live"><span class="dot"></span>En linea</span>'
        )
    else:
        live = (
            '<span class="live" style="color:#93a0b4;border-color:rgba(150,180,220,.2);'
            'background:rgba(255,255,255,.03)"><span class="dot" '
            'style="background:#93a0b4;box-shadow:none"></span>Demo</span>'
        )
    return (
        '<header class="appbar"><div class="row">'
        f'<button class="burger" id="burger" type="button" '
        f'aria-label="Abrir menu" aria-expanded="false" aria-controls="drawer">'
        f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
        f'stroke-linecap="round" aria-hidden="true"><path d="M3.5 6.5h17M3.5 12h17M3.5 17.5h17"/>'
        f"</svg></button>"
        '<span class="bname">LIKES <i>999</i> GALAXY</span>'
        + live
        + "</div></header>"
        + chrome.TESTBAR
    )


def _drawer() -> str:
    """Menu lateral que abre el boton de tres lineas."""
    def item(icon: str, label: str, href: str) -> str:
        return f'<a href="{href}">{_svg(icon)}{esc(label)}</a>'

    return (
        '<div class="scrim" id="scrim" hidden></div>'
        '<aside class="drawer" id="drawer" aria-label="Menu lateral" aria-hidden="true">'
        '<div class="dh"><span class="nm">LIKES <i>999</i> GALAXY</span>'
        '<span class="sb">Galaxy Premium</span></div>'
        "<nav>"
        + item("gear", "Configuracion", "/portal")
        + item("help", "Soporte", "/privacidad")
        + item("shield", "Terminos", "/privacidad")
        + item("bag", "Planes y recargas", "/planes")
        + item("crown", "Panel de vendedores", "/vendedores")
        + "</nav>"
        '<div class="df">LIKES999 GALAXY · consola publica de UID</div>'
        "</aside>"
    )


def _tabbar() -> str:
    """Barra inferior fija: las cinco pantallas del boceto."""
    tabs = [
        ("inicio", "home", "Inicio"),
        ("perfiles", "user", "Perfiles"),
        ("likes", "heart", "Likes"),
        ("historial", "clock", "Historial"),
        ("planes", "crown", "Planes"),
    ]
    out = []
    for key, icon, label in tabs:
        cur = "true" if key == "inicio" else "false"
        out.append(
            f'<button type="button" data-go="{key}" aria-current="{cur}">'
            f"{_svg(icon)}<span>{esc(label)}</span></button>"
        )
    return (
        '<nav class="tabbar" id="tabbar" aria-label="Navegacion inferior">'
        + "".join(out)
        + "</nav>"
    )


# --------------------------------------------------------------------------- #
# Pantallas
# --------------------------------------------------------------------------- #
def _gx_tile(href: str, title: str, sub: str, icon: str) -> str:
    return (
        f'<a class="gxlink" href="{esc(href)}">'
        f'<span class="gxi" aria-hidden="true">{icon}</span>'
        f'<span><span class="gxlt">{esc(title)}</span>'
        f'<span class="gxls">{esc(sub)}</span></span></a>'
    )


def _galaxy_center(*, is_real: bool, provider_available: bool) -> str:
    """Bloque "Tu centro Galaxy": cabecera, tres celdas y accesos directos.

    Cada cifra es un hecho que el backend conoce. El boceto anuncia recuentos
    ("5.830 usuarios", "49.921 likes hoy") para los que este despliegue no tiene
    fuente; inventarlos presentaria numeros fabricados como actividad real, que
    es justo lo que el proyecto rechaza.
    """
    source_v = "Real" if is_real else "Demo"
    gate_v = "Activo" if provider_available else "Deshabilitado"
    gate_cls = "neon" if provider_available else ""
    ico = lambda p: (  # noqa: E731 — un cierre corto evita repetir el atributo
        '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        f'stroke="#9cc7e8" stroke-width="2" stroke-linejoin="round" '
        f'aria-hidden="true">{p}</svg>'
    )
    return (
        '<section class="gxcard" aria-label="Centro Galaxy">'
        '<div class="gxhead"><span class="gxav" aria-hidden="true">'
        '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#8fb8f0" '
        'stroke-width="2" stroke-linejoin="round"><path d="M12 2l3 6 6 1-4.5 4.2L18 20'
        'l-6-3.2L6 20l1.5-6.8L3 9l6-1z"/></svg>'
        '</span><div><div class="gxt">Tu centro Galaxy</div>'
        '<div class="gxs">Todo en un solo lugar</div></div></div>'
        '<div class="gxstats">'
        f'<div class="gxstat"><span class="k">Fuente</span>'
        f'<span class="v gold">{esc(source_v)}</span></div>'
        f'<div class="gxstat"><span class="k">Envio real</span>'
        f'<span class="v {gate_cls}">{esc(gate_v)}</span></div>'
        '<div class="gxstat"><span class="k">Cooldown</span>'
        '<span class="v">24 h</span></div>'
        "</div>"
        '<div class="gxgrid">'
        + _gx_tile("/consulta", "Consultar UID", "Ver perfil de jugador",
                   ico('<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.2-3.2"/>'))
        + _gx_tile("/galaxy#enviar", "Registrar solicitud", "Apoya a tu equipo",
                   ico('<path d="M12 20s-7-4.6-7-9a4 4 0 017-2.6A4 4 0 0119 11'
                       'c0 4.4-7 9-7 9z"/>'))
        + _gx_tile("/vendedores", "Revendedores", "Tus API Keys y cuota",
                   ico('<path d="M3 7h18v10H3z"/><path d="M3 11h18"/>'))
        + _gx_tile("/planes", "Planes VIP", "Starter, Pro y Elite",
                   ico('<path d="M3 8l4 3 5-7 5 7 4-3-2 11H5z"/>'))
        + "</div></section>"
    )


def _like_boost() -> str:
    """Limite del Like Boost: declarado y no operativo, sin boton de envio."""
    return (
        '<div class="appcard"><h2>Like Boost</h2>'
        '<p class="lead" style="margin-top:6px">'
        '<span class="badge warn">No operativo</span> '
        "El despacho real esta deshabilitado. Para activarlo hace falta un proveedor "
        "autorizado, con documentacion publica, autorizacion registrada, regiones y "
        "limites confirmados y una forma de verificar el contador antes/despues.</p></div>"
    )


def _screen_inicio(*, allowed_regions: list[str], is_real_source: bool,
                   provider_available: bool) -> str:
    note = (
        "La fuente activa devuelve el perfil real del UID."
        if is_real_source
        else "La fuente activa es de demostracion: el perfil que veas es de ejemplo, "
        "no el real de ese UID."
    )
    return (
        '<section class="screen active" id="scr-inicio" aria-label="Inicio">'
        '<div class="wrap-app">'
        + slot_html("top")
        + '<div class="hero-app">'
        '<div class="kick">LATAM · Brasil · Global</div>'
        '<h1>DESCUBRE <em>EL PERFIL</em></h1>'
        "<p>Consulta el perfil de Free Fire por UID: nombre, nivel, rango BR y CS, "
        "region y equipamiento.</p>"
        "</div>"
        '<div class="appcard glow">'
        '<form id="uidform" class="field-app" autocomplete="off">'
        '<label class="sr" for="uid">UID del jugador</label>'
        '<input id="uid" name="uid" type="text" inputmode="numeric" pattern="[0-9]*" '
        'maxlength="20" placeholder="ID del jugador" aria-label="UID del jugador">'
        '<button class="abtn gold2" id="go" type="submit" style="width:auto;flex:0 0 auto">'
        "Ver</button>"
        "</form>"
        f'<p class="lead" style="margin-top:11px">{esc(note)}</p>'
        "</div>"
        + _galaxy_center(is_real=is_real_source, provider_available=provider_available)
        + '<div class="appcard">'
        '<div class="tiles">'
        '<div class="tile"><div class="k">Consultas hoy</div>'
        '<div class="v gold count" id="c-queries">0</div></div>'
        '<div class="tile"><div class="k">Anuncios vistos</div>'
        '<div class="v count" id="c-ads">0</div></div>'
        "</div></div>"
        '<button class="abtn gold" id="btn-likes" type="button">Ver perfil con anuncio</button>'
        '<div style="height:9px"></div>'
        '<button class="abtn ghost" id="btn-more" type="button">Consultar sin anuncio</button>'
        '<div id="msg" class="banner" style="display:none;margin-top:13px" '
        'role="status" aria-live="polite"></div>'
        "</div></section>"
    )


def _screen_perfiles() -> str:
    return (
        '<section class="screen" id="scr-perfiles" aria-label="Perfiles">'
        '<div class="wrap-app">'
        '<div class="appcard"><h2>Perfil consultado</h2>'
        '<p class="lead">Aqui aparece el resultado de la ultima consulta.</p></div>'
        '<div id="load" class="appcard" aria-hidden="true" style="display:none">'
        '<p class="lead">Consultando el perfil…</p></div>'
        '<div id="result"></div>'
        "</div></section>"
    )


def _screen_likes(*, allowed_regions: list[str], provider_available: bool) -> str:
    opts = "".join(
        f'<option value="{esc(r)}">{esc(r)}</option>' for r in allowed_regions
    )
    if provider_available:
        gate = (
            '<div class="note ok">Hay un proveedor autorizado y operativo.</div>'
        )
    else:
        gate = (
            '<div class="note bad"><strong>Envio real deshabilitado.</strong> No hay '
            "ningun proveedor autorizado, asi que no se enviara ningun like. Puedes "
            "registrar la solicitud en modo de prueba para validar el flujo, el "
            "cooldown de 24 h y la cuota de tu licencia.</div>"
        )
    return (
        '<section class="screen" id="scr-likes" aria-label="Likes">'
        '<div class="wrap-app">'
        '<div class="appcard"><h2>Registrar solicitud</h2>'
        '<p class="lead">Cooldown de 24 h por UID y cuota diaria de tu licencia. '
        "Nunca pedimos tu contrasena.</p></div>"
        + gate
        + '<form class="appcard" method="post" action="/galaxy/solicitud">'
        '<label for="s_uid">UID de Free Fire</label>'
        '<input id="s_uid" name="uid" inputmode="numeric" pattern="[0-9]*" '
        'required placeholder="Solo numeros" autocomplete="off" '
        'style="width:100%;padding:13px 14px;border-radius:13px;margin:6px 0 13px;'
        'border:1px solid var(--app-line2);background:rgba(255,255,255,.04);'
        'color:#eef3fa;font:inherit;min-height:48px">'
        '<label for="s_region">Region</label>'
        '<select id="s_region" name="region" required '
        'style="width:100%;padding:13px 14px;border-radius:13px;margin:6px 0 13px;'
        'border:1px solid var(--app-line2);background:rgba(255,255,255,.04);'
        'color:#eef3fa;font:inherit;min-height:48px">'
        '<option value="">Selecciona tu region</option>' + opts + "</select>"
        '<label style="display:flex;gap:9px;align-items:flex-start;font-size:12.5px;'
        'color:#c3ccda"><input type="checkbox" name="consent" value="true" required '
        'style="margin-top:3px"><span>Acepto que se guarde mi UID y mi region para '
        "registrar y mostrar el estado de esta solicitud. Puedo retirarla con mi "
        "token.</span></label>"
        '<div style="height:15px"></div>'
        '<button class="abtn gold" type="submit">Registrar solicitud</button>'
        "</form>"
        '<div class="appcard"><h2>Estado del despacho</h2>'
        '<p class="lead" style="margin-top:6px">Sin confirmacion: no hay evidencia '
        "verificada de que se hayan entregado likes. Un estado de exito del proveedor "
        "no es prueba de entrega; solo un contador antes/despues verificado lo "
        "confirmaria.</p>"
        '<p class="honest">El modulo de despacho real esta separado por adaptador. '
        "Para activarlo hace falta un proveedor autorizado con documentacion publica, "
        "autorizacion registrada, regiones y limites confirmados y una forma de "
        "verificar el contador antes/despues. Mientras falte cualquiera de esos "
        "puntos, el sistema no envia likes.</p></div>"
        + _like_boost()
        + slot_html("mid")
        + "</div></section>"
    )


def _screen_historial(*, last_token: str, last_uid: str, last_region: str,
                      last_status: str, last_likes_added: int | None) -> str:
    """Historial. Sin token no hay nada que mostrar, y se dice por que."""
    if not last_token:
        body = (
            '<div class="appcard"><h2>Sin solicitudes registradas</h2>'
            '<p class="lead" style="margin-top:6px">Cuando registres una solicitud, su '
            "estado aparecera aqui. Guardamos el token de seguimiento, no el historial "
            "completo: es la unica forma de consultar o retirar una peticion.</p></div>"
        )
    else:
        added = "no disponible" if last_likes_added is None else str(last_likes_added)
        body = (
            '<div class="appcard"><h2>Solicitud registrada</h2>'
            '<p class="lead" style="margin-top:6px">Guardalo: el token no volvera a '
            "mostrarse y es la unica forma de consultar o retirar la solicitud.</p>"
            '<div style="height:12px"></div>'
            f'<div class="payline"><span>Token</span><b>{esc(last_token)}</b></div>'
            f'<div class="payline"><span>UID</span><b>{esc(last_uid)}</b></div>'
            f'<div class="payline"><span>Region</span>'
            f'<b>{esc(last_region) or "sin region"}</b></div>'
            f'<div class="payline"><span>Estado</span><b>{esc(last_status)}</b></div>'
            f'<div class="payline"><span>Cantidad confirmada</span>'
            f"<b>{esc(added)}</b></div>"
            '<p class="honest">Un estado de exito del proveedor no es prueba de '
            "entrega: solo un contador antes/despues verificado confirmaria likes "
            "reales.</p></div>"
        )
    return (
        '<section class="screen" id="scr-historial" aria-label="Historial">'
        '<div class="wrap-app">' + body + "</div></section>"
    )


def _screen_planes() -> str:
    """Planes oficiales, leidos de la fuente unica (``app.plans``)."""
    cards = []
    for plan in PLANS:
        feats = [
            f"{plan.likes_per_day:,} likes al dia".replace(",", "."),
            f"Consultas de UID: {plan.uid_queries_label}",
            plan.history,
            plan.support,
        ]
        lis = "".join(
            f"<li>{_svg('check')}<span>{esc(f)}</span></li>" for f in feats
        )
        rec = " rec" if plan.recommended else ""
        cards.append(
            f'<div class="plan{rec}">'
            f'<div class="pn">{esc(plan.name)}</div>'
            f'<div class="pp">${plan.price_usd}<small> / mes</small></div>'
            f"<ul>{lis}</ul>"
            f'<button class="abtn gold" type="button" data-plan="{esc(plan.code)}" '
            f'data-name="{esc(plan.name)}" data-price="{plan.price_usd}">Elegir Plan</button>'
            "</div>"
        )
    return (
        '<section class="screen" id="scr-planes" aria-label="Planes">'
        '<div class="wrap-app">'
        '<div class="hero-app" style="padding-bottom:6px">'
        '<div class="kick">Membresias</div>'
        "<h1>PLANES <em>GALAXY</em></h1>"
        "<p>Elige el nivel que necesitas. El cobro real se activa solo cuando hay un "
        "proveedor autorizado.</p></div>"
        + "".join(cards)
        + '<button class="abtn ghost" id="btn-recharge" type="button">Recargar saldo</button>'
        '<p class="honest" style="margin:14px 0 0">Los precios y limites salen de '
        "<code>app/plans.py</code>, la unica fuente de verdad. Los botones abren una "
        "simulacion de pago: no se cobra nada mientras no haya proveedor autorizado."
        "</p></div></section>"
    )


# --------------------------------------------------------------------------- #
# Modales: anuncio premiado y pago
# --------------------------------------------------------------------------- #
def _modals(*, payment_mode: str = "off") -> str:
    """Modales de anuncio premiado y de pago.

    ``payment_mode`` refleja el estado real del cobro (``off``/``sandbox``/
    ``live``). El modal nunca promete un cobro que el backend no pueda hacer.
    """
    if payment_mode == "live":
        pay_badge = "Pasarela habilitada"
        pay_note = "Se abrira la pasarela de pago del plan elegido."
    elif payment_mode == "sandbox":
        pay_badge = "PayPal Sandbox"
        pay_note = (
            "Credenciales de prueba detectadas: es un ensayo y no se cobra nada. "
            "El cobro real sigue cerrado hasta que exista un proveedor autorizado."
        )
    else:
        pay_badge = "Pasarela simulada"
        pay_note = (
            "Esta ventana no llama a ninguna pasarela y no cobra nada. El cobro "
            "real sigue cerrado hasta que exista un proveedor autorizado: la "
            "unica puerta es <code>checkout_enabled()</code>."
        )
    return (
        # Video premiado. La barra avanza de verdad durante 5 s y solo entonces se
        # ejecuta la accion que el usuario pidio.
        '<div class="ov" id="ov-ad" role="dialog" aria-modal="true" '
        'aria-labelledby="ad-title"><div class="card">'
        '<span class="demo">Anuncio de ejemplo</span>'
        '<h3 id="ad-title">Anuncio premiado</h3>'
        '<p>Mira el anuncio completo para desbloquear la consulta. Se ejecuta sola al '
        "terminar.</p>"
        '<div class="adstage"><div class="play">&#9654;</div>'
        '<div id="ad-note">Video simulado de 5 s</div></div>'
        '<div class="prog"><i id="ad-bar"></i></div>'
        '<div style="display:flex;justify-content:space-between;margin-top:8px;'
        'font-size:11.5px;color:#8b96a8"><span id="ad-state">Preparando…</span>'
        '<span class="count" id="ad-count">5 s</span></div>'
        '<div class="row2">'
        '<button class="abtn ghost" id="ad-cancel" type="button">Cancelar</button>'
        "</div>"
        '<p class="honest">Ningun anuncio real se carga en este modo. Al terminar se '
        "ejecuta la consulta del UID; el despacho de likes sigue deshabilitado, asi "
        "que no se promete ninguna entrega.</p>"
        "</div></div>"
        # Pasarela de pago. El rotulo y la nota reflejan el estado real del cobro.
        '<div class="ov" id="ov-pay" role="dialog" aria-modal="true" '
        'aria-labelledby="pay-title"><div class="card">'
        f'<span class="demo">{pay_badge}</span>'
        '<h3 id="pay-title">Confirmar plan</h3>'
        '<p id="pay-sub">Revisa el resumen antes de continuar.</p>'
        '<div style="height:13px"></div>'
        '<div class="payline"><span>Plan</span><b id="pay-plan">—</b></div>'
        '<div class="payline"><span>Periodo</span><b>1 mes</b></div>'
        '<div class="payline"><span>Total</span><b id="pay-total">$0</b></div>'
        '<div class="row2">'
        '<button class="abtn ghost" id="pay-cancel" type="button">Cancelar</button>'
        '<button class="abtn gold" id="pay-go" type="button">Pagar con PayPal</button>'
        "</div>"
        f'<p class="honest">{pay_note}</p>'
        "</div></div>"
    )


# --------------------------------------------------------------------------- #
# Script
# --------------------------------------------------------------------------- #
_SCRIPT = r"""
(function(){
 "use strict";
 var $=function(id){return document.getElementById(id);};
 var body=document.body;
 var REAL=body.getAttribute("data-real")==="1";

 /* ---------------- contadores en pantalla ---------------- */
 var nQ=0,nA=0;
 function bump(which){
   if(which==="q"){nQ++;$("c-queries").textContent=String(nQ);}
   else{nA++;$("c-ads").textContent=String(nA);}
 }
 /* Persistimos solo en memoria de la pestana: un contador que sobrevive a un
    recargo aparentaria una cuenta real que no existe. */

 /* ---------------- avisos ---------------- */
 function setMsg(text,kind){
   var m=$("msg"); if(!m) return;
   m.className="banner "+(kind||""); m.textContent=text;
   m.style.display=text?"block":"none";
 }
 function clearMsg(){var m=$("msg"); if(m){m.style.display="none";m.textContent="";}}
 /* Un error ofrece reintentar con un toque en vez de pedir el UID otra vez. */
 function setMsgRetry(text,kind){
   setMsg(text,kind);
   var m=$("msg"); if(!m) return;
   var b=document.createElement("button");
   b.className="abtn ghost"; b.type="button"; b.textContent="Reintentar";
   b.style.marginTop="10px"; b.style.width="auto";
   b.addEventListener("click",function(){
     if(lastQuery) fetchProfile(lastQuery.uid,lastQuery.region);
   });
   m.appendChild(b);
 }
 /* Procedencia: de donde salio el dato y cuando se leyo, para que nada en la
    pagina sugiera un flujo en vivo. */
 function provenance(resp){
   var when=resp.consulted_at?new Date(resp.consulted_at):null;
   var whenTxt=(when&&!isNaN(when.getTime()))?when.toLocaleString():"fecha no disponible";
   return el("p","lead","Fuente: "+(resp.data_origin||resp.source||"desconocida")+
     " · Consultado: "+whenTxt);
 }

 /* ---------------- pantallas ---------------- */
 var TABS=["inicio","perfiles","likes","historial","planes"];
 function go(name){
   if(TABS.indexOf(name)<0) name="inicio";
   TABS.forEach(function(k){
     var s=$("scr-"+k); if(s) s.classList.toggle("active",k===name);
   });
   Array.prototype.forEach.call(
     document.querySelectorAll("#tabbar button"),
     function(b){b.setAttribute("aria-current",b.getAttribute("data-go")===name?"true":"false");}
   );
   /* Un cambio de pantalla no debe dejar el foco en un boton que ya no se ve. */
   window.scrollTo(0,0);
   var s=$("scr-"+name);
   if(s){var h=s.querySelector("h1,h2"); if(h){h.setAttribute("tabindex","-1");h.focus();}}
 }

 /* ---------------- menu lateral ---------------- */
 var burger=$("burger"),drawer=$("drawer"),scrim=$("scrim");
 var lastFocus=null;
 function openDrawer(){
   lastFocus=document.activeElement;
   drawer.classList.add("on"); scrim.classList.add("on");
   scrim.hidden=false; drawer.setAttribute("aria-hidden","false");
   burger.setAttribute("aria-expanded","true");
   var first=drawer.querySelector("a"); if(first) first.focus();
 }
 function closeDrawer(){
   drawer.classList.remove("on"); scrim.classList.remove("on");
   drawer.setAttribute("aria-hidden","true");
   burger.setAttribute("aria-expanded","false");
   window.setTimeout(function(){scrim.hidden=true;},220);
   if(lastFocus&&lastFocus.focus) lastFocus.focus();
 }
 if(burger){
   burger.addEventListener("click",function(){
     if(drawer.classList.contains("on")) closeDrawer(); else openDrawer();
   });
 }
 if(scrim) scrim.addEventListener("click",closeDrawer);
 document.addEventListener("keydown",function(ev){
   if(ev.key==="Escape"){
     if(drawer&&drawer.classList.contains("on")) closeDrawer();
     closeOv("ov-ad"); closeOv("ov-pay");
   }
 });

 /* ---------------- modales genericos ---------------- */
 var openStack=[];
 function openOv(id){
   var ov=$(id); if(!ov) return;
   openStack.push(document.activeElement);
   ov.classList.add("on");
   var f=ov.querySelector("button"); if(f) f.focus();
 }
 function closeOv(id){
   var ov=$(id); if(!ov||!ov.classList.contains("on")) return;
   ov.classList.remove("on");
   var back=openStack.pop();
   if(back&&back.focus) back.focus();
 }
 Array.prototype.forEach.call(document.querySelectorAll(".ov"),function(ov){
   ov.addEventListener("click",function(ev){ if(ev.target===ov) closeOv(ov.id); });
 });

 /* ---------------- anuncio premiado ---------------- */
 var pending=null,adTimer=null,adLeft=5;
 function stopAd(){
   if(adTimer){window.clearInterval(adTimer);adTimer=null;}
   var bar=$("ad-bar"); if(bar) bar.style.width="0%";
 }
 /* El progreso es real: avanza con el reloj, no con un temporizador que solo
    espera. Si el usuario cancela, no se ejecuta nada. */
 function ejecutarConsultaConAnuncio(){
   var uid=($("uid")&&$("uid").value||"").trim();
   if(!/^[0-9]{5,20}$/.test(uid)){
     go("inicio");
     setMsg("Introduce un UID numerico valido (solo digitos) antes de continuar.","bad");
     return;
   }
   pending={uid:uid};
   adLeft=5;
   $("ad-state").textContent="Reproduciendo…";
   $("ad-count").textContent=adLeft+" s";
   $("ad-note").textContent="Video simulado de 5 s";
   $("ad-bar").style.width="0%";
   openOv("ov-ad");
   adTimer=window.setInterval(function(){
     adLeft--;
     var pct=((5-Math.max(adLeft,0))/5)*100;
     $("ad-bar").style.width=pct+"%";
     $("ad-count").textContent=Math.max(adLeft,0)+" s";
     if(adLeft<=0){
       stopAd();
       $("ad-state").textContent="Completado";
       bump("a");
       closeOv("ov-ad");
       var job=pending; pending=null;
       if(job) fetchProfile(job.uid,"");
     }
   },1000);
 }
 window.ejecutarConsultaConAnuncio=ejecutarConsultaConAnuncio;
 var adCancel=$("ad-cancel");
 if(adCancel) adCancel.addEventListener("click",function(){
   stopAd(); pending=null; closeOv("ov-ad");
   setMsg("Anuncio cancelado. No se ejecuto la consulta.","bad");
 });

 /* ---------------- pago simulado ---------------- */
 function openPay(plan,label,price){
   $("pay-plan").textContent=label;
   $("pay-total").textContent="$"+price+" USD";
   $("pay-sub").textContent="Vas a suscribirte al plan "+label+" por 1 mes.";
   $("pay-go").setAttribute("data-plan",plan);
   openOv("ov-pay");
 }
 var payCancel=$("pay-cancel");
 if(payCancel) payCancel.addEventListener("click",function(){closeOv("ov-pay");});
 var payGo=$("pay-go");
 if(payGo) payGo.addEventListener("click",function(){
   var plan=payGo.getAttribute("data-plan")||"";
   closeOv("ov-pay");
   setMsg("Simulacion completada: no se cobro nada. El plan "+plan.toUpperCase()+
     " se activara cuando el cobro real este habilitado.","warn");
   go("planes");
 });

 /* ---------------- resultados ---------------- */
 var result=$("result");
 function el(tag,cls,text){
   var n=document.createElement(tag);
   if(cls) n.className=cls;
   if(text!=null) n.textContent=text;
   return n;
 }
 function clear(node){while(node.firstChild) node.removeChild(node.firstChild);}
 function rarityClass(r){
   var s=String(r||"").toLowerCase();
   if(s.indexOf("mit")>=0||s.indexOf("myth")>=0) return "bad";
   if(s.indexOf("leg")>=0) return "warn";
   if(s.indexOf("epi")>=0) return "vio";
   return "";
 }
 /* El rango oculto se dice "oculto"; nunca se sustituye por un cero, que seria
    un dato falso. */
 function fieldValue(ranks,key){
   var v=ranks&&ranks[key];
   if(v==null||v==="") return "no disponible";
   if(v==="oculto") return "oculto";
   return String(v);
 }
 function card(label,value){
   var t=el("div","tile");
   t.appendChild(el("div","k",label));
   var v=el("div","v",value);
   /* "oculto" es un dato, no un hueco: se pinta atenuado, sin el realce del
      acento, pero la celda nunca se deja en blanco. */
   if(value==="oculto"){ v.style.opacity=".68"; } else { v.classList.add("gold"); }
   t.appendChild(v);
   return t;
 }
 function tiles(resp){
   var wrap=el("div");
   var g=el("div","tiles");
   var rk=resp.ranks||{};
   g.appendChild(card("Rango BR",fieldValue(rk,"br")));
   g.appendChild(card("Rango CS",fieldValue(rk,"cs")));
   g.appendChild(card("Nivel",resp.level==null?"no disponible":String(resp.level)));
   g.appendChild(card("Likes",resp.likes==null?"no disponible":String(resp.likes)));
   g.appendChild(card("Credito",
     resp.credit_score==null?"no disponible":String(resp.credit_score)));
   wrap.appendChild(g);
   /* Visibilidad de rango: cuando una bandera dice "oculto" lo decimos, en vez
      de presentar un rango que el jugador oculta como si fuera publico. Una
      bandera ausente no cuenta como oculta: se compara con el numero 0
      explicito, nunca con un valor que falta. */
   var hidden=[];
   var brShow=rk.show_br_rank;
   var csShow=rk.show_cs_rank;
   if(typeof brShow==="number"&&brShow===0) hidden.push("BR");
   if(typeof csShow==="number"&&csShow===0) hidden.push("CS");
   if(hidden.length){
     wrap.appendChild(el("p","lead",
       "El jugador oculta su rango: "+hidden.join(", ")+"."));
   }
   return wrap;
 }
 function gallery(resp){
   var eq=resp.equipped||[];
   var box=el("div","appcard");
   var h=el("h2",null,"Equipamiento");
   box.appendChild(h);
   box.appendChild(el("p","lead",eq.length+" objetos devueltos por la fuente"));
   if(!eq.length){
     box.appendChild(el("p","lead","No hay equipamiento en los datos devueltos."));
     return box;
   }
   var grid=el("div","tiles");
   grid.style.gridTemplateColumns="repeat(2,1fr)";
   grid.style.marginTop="11px";
   eq.forEach(function(it){
     var b=el("div","tile");
     /* Cada caja es un boton: se abre con Tab y con Enter o Espacio. */
     b.tabIndex=0; b.setAttribute("role","button");
     b.setAttribute("aria-label","Ver detalle de "+(it.name||("objeto "+String(it.item_id))));
     b.appendChild(el("div","k",String(it.slot||"objeto")));
     b.appendChild(el("div","v",it.name||("Objeto "+String(it.item_id))));
     if(it.rarity) b.appendChild(el("div","k",String(it.rarity)));
     b.addEventListener("click",function(){openItem(it);});
     b.addEventListener("keydown",function(ev){
       if(ev.key==="Enter"||ev.key===" "){ev.preventDefault();openItem(it);}
     });
     grid.appendChild(b);
   });
   box.appendChild(grid);
   return box;
 }
 function openItem(it){
   var box=$("modalbody"); if(!box) return;
   clear(box);
   box.appendChild(el("h3",null,it.name||("Objeto "+String(it.item_id))));
   var kv=el("div","kv");
   [["Slot",it.slot],["ID de objeto",it.item_id],["Categoria",it.category],
    ["Rareza",it.rarity],["En catalogo",it.catalog_known?"si":"no"]].forEach(function(p){
     var r=el("div","payline");
     r.appendChild(el("span",null,p[0]));
     r.appendChild(el("b",null,p[1]==null?"no disponible":String(p[1])));
     kv.appendChild(r);
   });
   box.appendChild(kv);
   var close=el("button","abtn ghost","Cerrar"); close.type="button";
   close.style.marginTop="15px";
   close.addEventListener("click",function(){closeOv("ov-item");});
   box.appendChild(close);
   openOv("ov-item");
   close.focus();   /* el foco entra en el dialogo: el teclado no se pierde */
 }
 function renderResponse(resp){
   clear(result);
   if(resp.error_code&&!resp.found&&resp.detail&&
      (resp.error_code==="uid_invalido"||resp.error_code==="solicitud_invalida")){
     setMsg(resp.detail,"bad"); return;
   }
   if(!REAL){
     var w=el("div","banner warn");
     w.appendChild(el("strong",null,"Datos de demostracion. "));
     w.appendChild(document.createTextNode("La fuente activa devuelve datos de "+
       "ejemplo, no el perfil real de este UID."));
     result.appendChild(w);
   }
   if(resp.region_status==="ambigua"){
     var rb=el("div","banner warn");
     rb.appendChild(el("strong",null,"Region ambigua. "));
     rb.appendChild(document.createTextNode(
       (resp.region_note||"El cluster agrupa varias regiones.")+
       ((resp.candidate_regions&&resp.candidate_regions.length)?
        (" Posibles: "+resp.candidate_regions.join(", ")+"."):"")));
     result.appendChild(rb);
   }
   /* La region pedida y la que reporta el servicio no coinciden: se muestran
      ambas, nunca se elige una en silencio. */
   if(resp.region_mismatch){
     var mm=el("div","banner warn");
     mm.appendChild(el("strong",null,"Region no coincidente. "));
     mm.appendChild(document.createTextNode(
       "Solicitaste "+(resp.requested_region||"sin region")+" y el servicio "+
       "respondio "+(resp.region||"sin region")+". Se muestran ambos datos."));
     result.appendChild(mm);
   }
   if(resp.status==="no_consultado"){
     setMsgRetry(resp.detail||"La consulta no se pudo realizar.","warn"); return;
   }
   /* La fuente respondio pero sin perfil utilizable: "datos insuficientes", que
      no es un error ni tampoco una ficha inventada. */
   if(resp.found&&resp.data_status==="no_disponible"){
     var u=el("div","appcard");
     u.appendChild(el("h2",null,"Datos insuficientes"));
     u.appendChild(el("p","lead",resp.detail||
       "La fuente respondio pero no devolvio un perfil para este UID."));
     u.appendChild(provenance(resp));
     result.appendChild(u); return;
   }
   if(resp.status==="no_encontrado"){
     var n=el("div","appcard");
     n.appendChild(el("h2",null,"Perfil no encontrado"));
     n.appendChild(el("p","lead",resp.detail||"El UID no existe en ninguna fuente consultable."));
     result.appendChild(n); return;
   }
   if(!resp.found){
     var e=el("div","appcard");
     e.appendChild(el("h2",null,"Perfil no encontrado"));
     e.appendChild(el("p","lead",resp.detail||"No hay datos para este UID."));
     result.appendChild(e); return;
   }
   var p=el("div","appcard");
   p.appendChild(el("h2",null,resp.nickname||("UID "+String(resp.uid))));
   p.appendChild(el("p","lead","UID "+String(resp.uid)+" · region "+
     (resp.region||"desconocida")+" ("+String(resp.region_status||"")+")"));
   var spacer=el("div"); spacer.style.height="12px"; p.appendChild(spacer);
   p.appendChild(tiles(resp));
   result.appendChild(p);
   result.appendChild(gallery(resp));
   var pv=el("div","appcard");
   pv.appendChild(el("h2",null,"Procedencia"));
   pv.appendChild(provenance(resp));
   result.appendChild(pv);
 }
 function busy(on){
   var l=$("load"); if(l) l.style.display=on?"block":"none";
 }

 /* ---------------- consulta real ---------------- */
 var lastQuery=null;
 function fetchProfile(uid,region){
   lastQuery={uid:uid,region:region||""};
   clearMsg(); busy(true);
   var payload={uid:uid}; if(region) payload.region=region;
   fetch("/api/public/scan",{method:"POST",
     headers:{"Content-Type":"application/json","Accept":"application/json"},
     body:JSON.stringify(payload)})
   .then(function(r){return r.json().then(function(j){return {ok:r.ok,json:j};})
     .catch(function(){return {ok:r.ok,json:{}};});})
   .then(function(res){
     busy(false);
     if(!res.ok){
       var d=res.json&&res.json.detail;
       setMsgRetry(typeof d==="string"?d:"El servicio no esta disponible ahora mismo.","bad");
       return;
     }
     bump("q");
     renderResponse(res.json||{});
     go("perfiles");
   }).catch(function(){
     busy(false);
     setMsgRetry("No se pudo conectar con el servicio. Comprueba tu conexion e "+
       "intentalo de nuevo.","bad");
   });
 }

 /* ---------------- cableado ---------------- */
 var form=$("uidform");
 if(form) form.addEventListener("submit",function(ev){
   ev.preventDefault();
   var uid=($("uid")&&$("uid").value||"").trim();
   if(!/^[0-9]{5,20}$/.test(uid)){
     setMsg("Introduce un UID numerico valido (solo digitos).","bad"); return;
   }
   fetchProfile(uid,"");
 });
 var bl=$("btn-likes"),bm=$("btn-more");
 if(bl) bl.addEventListener("click",function(){ejecutarConsultaConAnuncio();});
 if(bm) bm.addEventListener("click",function(){ejecutarConsultaConAnuncio();});
 var br=$("btn-recharge");
 if(br) br.addEventListener("click",function(){openPay("recharge","Recarga de saldo",10);});
 Array.prototype.forEach.call(
   document.querySelectorAll("[data-plan]"),
   function(b){
     if(b.id==="pay-go") return;
     b.addEventListener("click",function(){
       openPay(b.getAttribute("data-plan"),b.getAttribute("data-name")||"Plan",
               b.getAttribute("data-price")||"0");
     });
   }
 );
 Array.prototype.forEach.call(
   document.querySelectorAll("#tabbar button"),
   function(b){b.addEventListener("click",function(){go(b.getAttribute("data-go"));});}
 );
})();
"""


# --------------------------------------------------------------------------- #
# Montaje
# --------------------------------------------------------------------------- #
def app_shell(
    *,
    nonce: str,
    source_key: str,
    is_real_source: bool,
    provider_available: bool,
    allowed_regions: list[str],
    message: str = "",
    message_kind: str = "",
    last_token: str = "",
    last_uid: str = "",
    last_region: str = "",
    last_status: str = "",
    last_likes_added: int | None = None,
    payment_mode: str = "off",
) -> str:
    """Devuelve el documento completo de la consola movil (``/galaxy``)."""
    mode = "real" if is_real_source else "sample"
    notice = (
        f'<div class="note {esc(message_kind)}">{esc(message)}</div>' if message else ""
    )
    return (
        '<!doctype html><html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,'
        'viewport-fit=cover">'
        '<meta name="color-scheme" content="dark">'
        '<meta name="theme-color" content="#000000">'
        f'<link rel="icon" href="{chrome.FAVICON}">'
        '<meta name="description" content="Consulta publica de perfil de Free Fire '
        'por UID: nombre, nivel, rango BR y CS, region y equipamiento. Sin registro '
        'y sin contrasena.">'
        '<meta property="og:title" content="LIKES999 GALAXY — Consola UID">'
        '<meta property="og:description" content="Consulta publica de perfil de Free '
        'Fire por UID: nombre, nivel, rango BR y CS, region y equipamiento.">'
        '<meta property="og:type" content="website">'
        + chrome.build_meta()
        + "<title>LIKES999 GALAXY — Consola UID</title>"
        f"<style>{chrome.PREMIUM_STYLE}{chrome.APP_STYLE}</style></head>"
        f'<body data-source="{esc(mode)}" data-real="{"1" if is_real_source else "0"}" '
        f'data-source-key="{esc(source_key)}">'
        + _appbar(source_key=source_key, is_real_source=is_real_source)
        + _drawer()
        + '<main id="app">'
        + _screen_inicio(
            allowed_regions=allowed_regions,
            is_real_source=is_real_source,
            provider_available=provider_available,
        )
        + _screen_perfiles()
        + _screen_likes(
            allowed_regions=allowed_regions, provider_available=provider_available
        )
        + _screen_historial(
            last_token=last_token,
            last_uid=last_uid,
            last_region=last_region,
            last_status=last_status,
            last_likes_added=last_likes_added,
        )
        + _screen_planes()
        + "</main>"
        + _tabbar()
        + notice
        + chrome.footer()
        + _modals(payment_mode=payment_mode)
        + '<div class="ov" id="ov-item" role="dialog" aria-modal="true" '
        'aria-label="Detalle del objeto"><div class="card" id="modalbody"></div></div>'
        + f'<script nonce="{esc(nonce)}">{_SCRIPT}</script></body></html>'
    )


__all__ = ["app_shell"]
