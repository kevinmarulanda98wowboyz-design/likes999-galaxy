"""GRIID.online — premium public web interface (M70).

Two server-rendered surfaces, one self-contained module:

* ``/``            — the public UID console: search box, live profile preview
                     (calls the read-only ``POST /api/public/scan``), equipment
                     "boxes" and visual gauges, plus the honest likes request
                     section gated by the 24 h cooldown and the license quota.
* ``/vendedores``  — the B2B reseller panel: API key status, the 365-day annual
                     license countdown and the daily quota balance
                     (``likes_reserved_today`` / ``remaining_today``).

Why server-rendered HTML and one inline script, not an SPA
----------------------------------------------------------
The project already ships FastAPI and no bundler; a SPA would add a build step
and a framework for a page that is one fetch and one render. The single inline
script is authorised by a per-response CSP nonce (``default-src 'none'``), so a
hostile UID can never inject markup: every value is written with
``textContent``/``setAttribute``.

Honesty rules the markup and the script both enforce
----------------------------------------------------
* A region is shown as *confirmada* only when the backend resolved a single
  code. *ambigua*/*desconocida* are rendered as exactly that and never default
  to a plausible-looking code.
* When the active source returns sample data the page says so and labels the
  card as demonstration data.
* An absent value is rendered as "no disponible", never filled in.
* The gauges are derived from counts the backend actually returned (sections
  answered, equipped items, region provenance). No scale is invented.
* No submission claims a delivery: an accepted request reserves quota, it does
  not add likes.
"""

from __future__ import annotations

from . import adsense, chrome
from .domain import MAX_LIKES_PER_REQUEST
from .html import esc

# --------------------------------------------------------------------------- #
# Visual identity. Declared once, in ``chrome``. This module used to carry its
# own copy of the stylesheet, emblem and shell; keeping two copies is exactly
# how the "two designs" drift happened, so they now come from one place.
# --------------------------------------------------------------------------- #
_STYLE = chrome.PREMIUM_STYLE
_FAVICON = chrome.FAVICON
_head = chrome.head
_header = chrome.header
_footer = chrome.footer


# --------------------------------------------------------------------------- #
# The one inline script. Authorised by the CSP nonce.
# --------------------------------------------------------------------------- #
def submission_page(
    *,
    uid: str,
    region: str,
    status: str,
    likes_before: int | None,
    likes_after: int | None,
    likes_added: int | None,
    created_at: str,
    confirmed: bool,
    token: str = "",
    provider: str = "",
    rejection_reason: str = "",
    nickname: str = "",
    requests_today: int = 0,
    requests_limit: int = 0,
    nonce: str = "",
) -> str:
    """Result of a likes request submitted from the premium console.

    The screen is a status/log view: it states, field by field, what the system
    knows (nick, counter before/after, how many were added, the daily request
    tally). It never turns a provider's ``success: true`` into a confirmed
    delivery — only a measured ``before < after`` does that.
    """

    def _n(value: int | None) -> str:
        return str(value) if value is not None else "no disponible"

    def _icon(kind: str) -> str:
        if kind == "nick":
            return (
                '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                'stroke-width="2" aria-hidden="true"><circle cx="12" cy="8" r="4"/>'
                '<path d="M4 21c0-4 4-6 8-6s8 2 8 6"/></svg>'
            )
        if kind == "before":
            return (
                '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                'stroke-width="2" aria-hidden="true"><path d="M12 5v14"/>'
                '<path d="M6 13l6 6 6-6"/></svg>'
            )
        if kind == "sent":
            return (
                '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                'stroke-width="2" aria-hidden="true"><path d="M13 2L4 14h6l-1 8 9-12h-6z"/></svg>'
            )
        if kind == "after":
            return (
                '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                'stroke-width="2" aria-hidden="true"><path d="M12 19V5"/>'
                '<path d="M6 11l6-6 6 6"/></svg>'
            )
        return (
            '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            'stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/>'
            '<path d="M12 7v5l3 3"/></svg>'
        )

    if status == "rechazada":
        headline = "Solicitud no aceptada"
        flag_cls = "warn"
        flag = "NO ACEPTADA"
        intro = (
            '<div class="note bad"><strong>Tu solicitud no fue aceptada.</strong> '
            f"{esc(rejection_reason or 'Intentalo de nuevo mas tarde.')}</div>"
        )
    elif confirmed:
        headline = "Envio confirmado"
        flag_cls = "ok"
        flag = "SUCCESSFUL SEND!"
        intro = (
            '<div class="note ok">Entrega confirmada con evidencia de contador '
            "antes/despues.</div>"
        )
    else:
        headline = "Solicitud registrada"
        flag_cls = "warn"
        flag = "SIN CONFIRMAR"
        intro = (
            '<div class="note">Sin confirmacion: no hay evidencia verificada de que se '
            "hayan anadido likes. Un estado de exito del proveedor no cuenta como prueba."
            "</div>"
        )

    sent_value = _n(likes_added)
    # A signed delta makes the change explicit, but only when a real amount was
    # measured. An unknown amount stays "no disponible" — never "+0".
    sent_badge = (
        f'+{likes_added}'
        if (likes_added is not None and likes_added > 0)
        else sent_value
    )

    def row(icon: str, label: str, value: str, *, value_cls: str = "") -> str:
        cls = f"rval {value_cls}".strip()
        return (
            '<div class="rrow">'
            f'<span class="ric">{_icon(icon)}</span>'
            f'<span class="rlabel">{esc(label)}</span>'
            f'<span class="{cls}">{value}</span>'
            "</div>"
        )

    nick_value = esc(nickname) if nickname else "no disponible"
    nick_row = row("nick", "NICK", nick_value, value_cls="" if nickname else "na")
    before_row = row(
        "before", "BEFORE", _n(likes_before), value_cls="" if likes_before is not None else "na"
    )
    sent_row = row(
        "sent", "SENT", sent_badge, value_cls="" if likes_added is not None else "na"
    )
    after_row = row(
        "after", "AFTER", _n(likes_after), value_cls="" if likes_after is not None else "na"
    )

    limit_txt = str(requests_limit) if requests_limit else "?"
    today_row = (
        '<div class="rrow">'
        f'<span class="ric">{_icon("clock")}</span>'
        '<span class="rlabel">REQUESTS TODAY</span>'
        f'<span class="rval">{requests_today}/{esc(limit_txt)}</span>'
        "</div>"
    )

    # La banda de progreso solo aparece cuando los dos contadores estan medidos.
    # Si falta cualquiera de los dos, no hay delta que mostrar y no se dibuja:
    # un "+0" o una flecha vacia afirmarian un cambio que nadie midio.
    measured = likes_before is not None and likes_after is not None
    if measured:
        delta = likes_after - likes_before
        delta_txt = f"+{delta}" if delta > 0 else str(delta)
        delta_cls = "up" if delta > 0 else ("down" if delta < 0 else "flat")
        delta_block = (
            '<div class="rdelta" role="group" aria-label="Cambio medido del contador">'
            '<div class="rdslot"><span class="rdk">Antes</span>'
            f'<span class="rdv">{likes_before}</span></div>'
            '<div class="rdarrow" aria-hidden="true">&#10230;</div>'
            '<div class="rdslot"><span class="rdk">Despues</span>'
            f'<span class="rdv">{likes_after}</span></div>'
            f'<div class="rdbadge {delta_cls}">{esc(delta_txt)}</div>'
            "</div>"
        )
    else:
        delta_block = (
            '<div class="rdelta na">'
            '<p class="rdna">Cambio del contador <b>no disponible</b>: no hubo una '
            "lectura antes y despues del mismo UID. Sin esa medicion no se afirma "
            "ninguna entrega.</p></div>"
        )

    # A rejected request never mints a tracking token, so its page must not show
    # the empty "Token de seguimiento" block: that would imply a registration
    # that did not happen.
    tracking_block = ""
    if token:
        tracking_block = (
            '<div class="panel"><div class="galhead"><h2>Token de seguimiento</h2></div>'
            f'<div class="token mono">{esc(token)}</div>'
            '<p class="dim small">Guardalo ahora. No volvera a mostrarse.</p></div>'
        )

    return (
        _head(
            headline,
            body_attrs=' data-noir="consulta"',
            include_adsense=True,
        )
        + _header(active="likes")
        + '<div class="wrap">'
        + '<section class="resultcard">'
        + f'<div class="rflag {flag_cls}">{esc(flag)}</div>'
        + f'<h1 class="rhead">{esc(headline)}</h1>'
        + intro
        + delta_block
        + '<div class="rows">'
        + nick_row
        + before_row
        + sent_row
        + after_row
        + today_row
        + "</div>"
        + '<div class="meta">'
        + f'<span>UID <b class="mono">{esc(uid)}</b></span>'
        + f'<span>Region <b>{esc(region) or "sin region"}</b></span>'
        + f'<span>Estado <b>{esc(status)}</b></span>'
        + f'<span>Proveedor <b>{esc(provider) or "ninguno"}</b></span>'
        + f'<span>Fecha <b>{esc(created_at) or "no disponible"}</b></span>'
        + "</div>"
        + "</section>"
        + adsense.slot_html("griid_galaxy_result", nonce=nonce)
        + tracking_block
        + '<div class="panel"><a class="btn sec" href="/">Volver al inicio</a> '
        '<a class="btn sec" href="/portal/consulta" style="margin-left:8px">Consultar estado</a>'
        "</div></div>"
        + _footer()
        + "</body></html>"
    )


# --------------------------------------------------------------------------- #
# Vendor / reseller panel (B2B)
# --------------------------------------------------------------------------- #
#: Beneficios del canal mayorista. Copy persuasivo y concreto, pero anclado a
#: lo que la API hace de verdad: automatizar envios y revender cuota. Ni una
#: linea promete una entrega real mientras el despacho este apagado.
_API_PITCH: tuple[tuple[str, str, str], ...] = (
    (
        "bolt",
        "Automatiza con tu bot",
        "Conecta tu bot de Discord, tu panel de WhatsApp o tu propio backend: "
        "una sola llamada a <code>/api/v1/send-likes</code> registra el pedido. "
        "Sin navegador, sin capturas, sin trabajo manual.",
    ),
    (
        "crown",
        "Revende likes con tu marca",
        "Compra cuota al por mayor y vendela a tu precio. Tus clientes ven tu "
        "tienda; la API es la fontaneria que hay detras. El margen es tuyo.",
    ),
    (
        "chart",
        "Cuota diaria y control",
        "Miles de peticiones al dia, cooldown de 24 h por UID y saldo visible en "
        "tu panel. Escala cuando tu volumen crece: Starter, Business o Enterprise.",
    ),
)


def _api_pitch() -> str:
    """Bloque de beneficios del canal mayorista, en tarjetas."""
    cards = "".join(
        '<article class="pitchcard">'
        + _pitch_icon(icon)
        + f"<h3>{esc(title)}</h3><p>{text}</p></article>"
        for icon, title, text in _API_PITCH
    )
    return '<div class="pitchgrid">' + cards + "</div>"


def _pitch_icon(name: str) -> str:
    paths = {
        "bolt": '<path d="M13 2 4 14h6l-1 8 9-12h-6l1-8Z"/>',
        "crown": '<path d="M3 8l4 3 5-6 5 6 4-3-2 11H5L3 8Z"/>',
        "chart": '<path d="M4 20V9m5 11V4m5 16v-7m5 7V7"/>',
    }
    d = paths.get(name, "")
    return (
        '<span class="pitchic"><svg viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="1.9" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true">{d}</svg></span>'
    )


def vendors_login(message: str = "", message_kind: str = "") -> str:
    notice = f'<div class="note {esc(message_kind)}">{esc(message)}</div>' if message else ""
    return (
        _head("Panel de vendedores — GRIID.online", body_attrs=' data-noir="vendedores"')
        + _header(active="vendedores")
        + '<div class="wrap" style="max-width:760px">'
        '<section class="hero" style="padding-top:18px">'
        '<div class="kicker">API mayorista B2B</div>'
        '<h1 class="title" style="font-size:34px">REVENDE <em>LIKES</em></h1>'
        '<p class="sub">La misma API que mueve GRIID.online, en tus manos. '
        "Automatiza los envios con tu bot y revende la cuota a tu propio precio: "
        "tu pones la marca y el margen, nosotros la fontaneria.</p></section>"
        + _api_pitch()
        + notice
        + '<div class="panel">'
        + chrome.banner_art("tienda")
        + '<form method="post" action="/vendedores/login">'
        '<label for="api_key">API Key</label>'
        '<input id="api_key" name="api_key" type="password" autocomplete="off" required '
        'placeholder="k999_...">'
        '<button class="btn" type="submit" style="margin-top:16px">Entrar</button>'
        "</form>"
        '<p class="dim2 small" style="margin-top:12px">Tu clave se verifica con HMAC y se '
        "guarda solo como hash. No se muestra de nuevo ni se registra en la pagina.</p>"
        "</div>"
        '<p class="dim2 small" style="text-align:center;margin-top:14px">La API responde y '
        "reserva cuota desde el primer dia. La entrega real de likes se activa cuando el "
        "operador conecte un proveedor autorizado; hasta entonces el modo simulado registra "
        "cada orden sin confirmar ninguna entrega.</p>"
        "</div>"
        + _footer()
        + "</body></html>"
    )


def _days_left(expires_at: str, now_iso: str) -> int | None:
    """Whole days between ``now_iso`` and ``expires_at`` (both ISO-8601). Never
    guesses: an unparseable or absent expiry returns ``None``."""
    if not expires_at:
        return None
    try:
        import datetime as _dt

        exp = _dt.datetime.fromisoformat(expires_at)
        now = _dt.datetime.fromisoformat(now_iso)
    except (TypeError, ValueError):
        return None
    if exp.tzinfo is None or now.tzinfo is None:
        return None
    return max(0, (exp - now).days)


def _api_block(*, base_url: str, daily_limit: int, remaining: int, reserved: int) -> str:
    """Panel de integracion: endpoint, consumo y ejemplos copiables.

    ``base_url`` es el host por el que el vendedor ha llegado, no uno inventado:
    si se desplegara en otro dominio, el ejemplo seguiria siendo el correcto. La
    clave no se incluye nunca — viaja en el ejemplo como marcador ``TU_API_KEY``.
    """
    host = (base_url or "").rstrip("/")
    endpoint = f"{host}/api/v1/send-likes" if host else "/api/v1/send-likes"

    curl = (
        f"curl -X POST {endpoint} \\\n"
        '  -H "X-API-Key: TU_API_KEY" \\\n'
        '  -H "Content-Type: application/json" \\\n'
        '  -d \'{"uid":"123456789","region":"BR","amount":10}\''
    )
    python = (
        "import requests\n\n"
        f'r = requests.post(\n    "{endpoint}",\n'
        '    headers={"X-API-Key": "TU_API_KEY"},\n'
        '    json={"uid": "123456789", "region": "BR", "amount": 10},\n'
        "    timeout=15,\n)\n"
        'print(r.json()["accepted"], r.json()["remaining_today"])'
    )
    node = (
        "const r = await fetch(\"" + endpoint + "\", {\n"
        "  method: \"POST\",\n"
        '  headers: { "X-API-Key": "TU_API_KEY", "Content-Type": "application/json" },\n'
        '  body: JSON.stringify({ uid: "123456789", region: "BR", amount: 10 }),\n'
        "});\n"
        "const data = await r.json();\n"
        "console.log(data.accepted, data.remaining_today);"
    )
    tabs = chrome.code_tabs({"cURL": curl, "Python": python, "Node.js": node}, tab_id="api")

    return (
        '<div class="panel"><div class="galhead"><h2>API de distribucion</h2>'
        '<span class="badge info">/api/v1/send-likes</span></div>'
        '<p class="dim small">Esta es la puerta para tu bot o tu tienda: una sola '
        'llamada a <code>/api/v1/send-likes</code> registra el pedido y descuenta '
        "cuota de tu plan, respetando el cooldown de 24 h por UID. Autenticas con "
        'la cabecera <code>X-API-Key</code> o <code>Authorization: Bearer</code>. '
        "En modo simulado la orden se registra y reserva cuota, pero no se confirma "
        "ninguna entrega.</p>"
        '<div class="gauges" style="margin-top:6px">'
        + _gauge_html("Cuota del plan", f"{daily_limit}", 100)
        + _gauge_html("Reservado hoy", f"{reserved}", 
                      int(round(reserved * 100 / daily_limit)) if daily_limit else 0)
        + _gauge_html("Restante hoy", f"{remaining}",
                      100 - (int(round(reserved * 100 / daily_limit)) if daily_limit else 0))
        + "</div>"
        + tabs
        + '<p class="dim2 small" style="margin-top:10px">Sustituye <code>TU_API_KEY</code> '
        "por tu clave. Tu clave no se muestra en esta pagina: solo se guarda su hash, "
        "asi que conservala donde la tengas guardada. Si la pierdes, pide una nueva."
        "</p></div>"
    )


def vendors_panel(
    *,
    nonce: str,
    csrf: str,
    license_view: dict,
    keys: list[dict],
    now_iso: str,
    message: str = "",
    message_kind: str = "",
    last_order: dict | None = None,
    base_url: str = "",
) -> str:
    """Render the reseller dashboard for the authenticated API client.

    Every number comes straight from :func:`app.licenses.license_view` and the
    client's own key rows. ``likes_reserved_today`` is labelled as *reserved*
    quota, never "likes delivered" — the simulated engine confirms nothing.
    """
    notice = f'<div class="note {esc(message_kind)}">{esc(message)}</div>' if message else ""

    status = str(license_view.get("status", ""))
    status_cls = {
        "active": "ok",
        "expired": "bad",
        "revoked": "bad",
        "suspended": "warn",
    }.get(status, "info")
    days_left = _days_left(str(license_view.get("expires_at", "")), now_iso)
    days_txt = "no disponible" if days_left is None else f"{days_left} dias"

    limit = int(license_view.get("daily_limit", 0) or 0)
    reserved = int(license_view.get("reserved_today", 0) or 0)
    remaining = int(license_view.get("remaining_today", 0) or 0)
    pct = int(round(reserved * 100 / limit)) if limit > 0 else 0
    pct = max(0, min(100, pct))

    key_rows = ""
    for k in keys:
        active = k.get("active")
        badge = (
            '<span class="badge ok">activa</span>'
            if active
            else '<span class="badge bad">inactiva</span>'
        )
        key_rows += (
            "<tr>"
            f"<td class='mono'>{esc(k.get('key_prefix', ''))}…</td>"
            f"<td>{badge}</td>"
            f"<td class='dim2 small'>{esc(k.get('last_used_at', '') or 'nunca')}</td>"
            "</tr>"
        )
    if not key_rows:
        key_rows = "<tr><td colspan='3' class='dim'>Sin claves registradas.</td></tr>"

    order_block = ""
    if last_order:
        order_block = (
            '<div class="note ' + ("ok" if last_order.get("accepted") else "bad") + '">'
            f"<strong>Solicitud {'registrada' if last_order.get('accepted') else 'no aceptada'}:</strong> "
            f"{esc(last_order.get('message', ''))}"
            + (
                f" <span class='dim2'>id de orden: {esc(last_order.get('order_id', ''))}</span>"
                if last_order.get("order_id")
                else ""
            )
            + '<div class="dim2 small" style="margin-top:6px">En modo simulado se reserva '
            "cuota; no se confirma ninguna entrega de likes.</div></div>"
        )

    return (
        _head("Panel de vendedores — GRIID.online", body_attrs=' data-noir="vendedores"')
        + _header(active="vendedores")
        + '<div class="wrap">'
        '<section class="hero" style="text-align:left;padding:20px 4px 6px">'
        '<div class="kicker">Panel B2B</div>'
        f'<h1 class="title" style="font-size:38px">{esc(license_view.get("client_name", ""))}</h1>'
        f'<p class="sub" style="margin-left:0">Plan <strong>{esc(license_view.get("plan_tier", ""))}</strong> · '
        f"Licencia <span class='badge {status_cls}'>{esc(status)}</span></p></section>"
        + notice
        + order_block
        + '<div class="gauges">'
        + _gauge_html("Dias de licencia", days_txt, 100 if days_left is None else max(0, min(100, int(days_left * 100 / 365))))
        + _gauge_html("Cuota reservada hoy", f"{reserved} / {limit}", pct)
        + _gauge_html("Saldo restante hoy", str(remaining), 100 - pct)
        + "</div>"
        + '<div class="panel"><div class="galhead"><h2>Licencia anual (365 dias)</h2>'
        f'<span class="badge {status_cls}">{esc(status)}</span></div><table>'
        f"<tr><th>Plan</th><td>{esc(license_view.get('plan_tier', ''))}</td></tr>"
        f"<tr><th>Vence (UTC)</th><td class='mono'>{esc(license_view.get('expires_at', '') or 'sin vencimiento')}</td></tr>"
        f"<tr><th>Dias restantes</th><td>{esc(days_txt)}</td></tr>"
        f"<tr><th>Limite diario</th><td>{limit}</td></tr>"
        f"<tr><th>Cuota reservada hoy</th><td>{reserved}</td></tr>"
        f"<tr><th>Saldo restante hoy</th><td>{remaining}</td></tr>"
        f"<tr><th>Dia de cuota (UTC)</th><td class='mono'>{esc(license_view.get('quota_day', ''))}</td></tr>"
        "</table>"
        '<p class="dim2 small" style="margin-top:10px">La cuota se <strong>reserva</strong> al '
        "aceptar una orden. No es un recuento de likes entregados: el motor simulado no "
        "confirma ninguna entrega.</p></div>"
        + '<div class="panel"><div class="galhead"><h2>Mis API Keys</h2></div><table>'
        "<tr><th>Prefijo</th><th>Estado</th><th>Ultimo uso</th></tr>" + key_rows + "</table></div>"
        + _api_block(
            base_url=base_url, daily_limit=limit, remaining=remaining, reserved=reserved
        )
        + '<div class="panel"><div class="galhead"><h2>Registrar solicitud de likes</h2>'
        '<span class="badge warn">Cooldown 24 h</span></div>'
        '<p class="dim small">Prueba aqui el mismo flujo que consumira tu bot: valida el UID '
        "y la region, respeta el cooldown de 24 h por UID y reserva cuota de tu licencia. "
        "En modo simulado no se envia ningun like.</p>"
        '<form method="post" action="/vendedores/orden">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<div class="grid2">'
        '<div><label for="v_uid">UID</label><input id="v_uid" name="uid" inputmode="numeric" '
        'pattern="[0-9]*" required placeholder="Solo numeros"></div>'
        "<div><label for=\"v_region\">Region</label><input id=\"v_region\" name=\"region\" "
        'required maxlength="8" placeholder="BR, SAC, US, NA"></div>'
        "</div>"
        '<label for="v_amount">Cantidad</label>'
        f'<input id="v_amount" name="amount" type="number" min="1" max="{MAX_LIKES_PER_REQUEST}" value="10">'
        '<button class="btn vio" type="submit" style="margin-top:16px">Registrar orden</button>'
        "</form></div>"
        '<div class="panel"><form method="post" action="/vendedores/logout">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<button class="btn sec" type="submit">Cerrar sesion</button></form></div>'
        "</div>"
        + _footer()
        + f'<script nonce="{esc(nonce)}">{chrome.code_tabs_script()}</script>'
        + "</body></html>"
    )


def _gauge_html(label: str, value: str, pct: int) -> str:
    pct = max(0, min(100, int(pct)))
    return (
        '<div class="gauge"><div class="ring" style="--p:' + str(pct) + '">'
        f'<b>{esc(value)}</b></div><div><div class="k">{esc(label)}</div>'
        f'<div class="v">{esc(value)}</div></div></div>'
    )


__all__ = [
    "portal_page",
    "submission_page",
    "vendors_login",
    "vendors_panel",
]
