"""GRIID.online — panel de administracion de API Keys (M85).

Emite las claves que consumen ``/api/v1/send-likes`` y las vincula a un plan de
:mod:`app.plans`. La clave en claro se muestra **una sola vez**, en la respuesta
de la emision: solo se persiste su hash HMAC, de modo que un volcado de la base
de datos no expone ninguna clave utilizable.

El plan es el que fija la cuota diaria: el formulario no acepta un limite suelto
que pueda contradecir el plan elegido. La cuota de cada plan sale de
``app.plans.current_plans()``: se reparte 30/30/40 sobre el techo real del pool
y cambia cuando el pool cambia. Aqui no hay numeros escritos a mano.
diccionario paralelo en la vista.
"""

from __future__ import annotations

from . import chrome
from .html import esc
from .plans import current_plans, get_plan


def _plan_options() -> str:
    return "".join(
        f'<option value="{esc(p.code)}">{esc(p.name)} — {p.likes_per_day} likes/dia '
        f"(${p.price_usd}/mes)</option>"
        for p in current_plans()
    )


def _reseller_options() -> str:
    """Opciones del canal mayorista. Catalogos aparte: nunca se mezclan."""
    from .reseller import RESELLER_PLANS

    return "".join(
        f'<option value="{esc(p.code)}">{esc(p.name)} — {p.requests_per_day} '
        f"peticiones/dia (${p.price_usd}/mes)</option>"
        for p in RESELLER_PLANS
    )


def _key_row(row: dict) -> str:
    """Una fila de la tabla de clientes. Nunca incluye hash ni clave en claro."""
    active = row.get("active")
    badge = (
        '<span class="badge ok">activa</span>'
        if active
        else '<span class="badge bad">inactiva</span>'
    )
    return (
        "<tr>"
        f"<td class='mono'>{esc(row.get('name', ''))}</td>"
        f"<td class='mono'>{esc(row.get('key_prefix', ''))}…</td>"
        f"<td>{esc(row.get('plan_tier', '') or '—')}</td>"
        f"<td class='n'>{esc(row.get('daily_limit', 0))}</td>"
        f"<td>{badge}</td>"
        f"<td class='dim2 small'>{esc(row.get('last_used_at', '') or 'nunca')}</td>"
        "</tr>"
    )


def admin_api_keys(
    *,
    user: str,
    csrf: str,
    rows: list[dict],
    issued_key: str = "",
    message: str = "",
    message_kind: str = "",
) -> str:
    """Render de ``/admin/api-keys``.

    ``issued_key`` solo se rellena en la respuesta inmediata a una emision. Es
    la unica vez que la clave en claro aparece en una pagina, y la propia pagina
    lo advierte.
    """
    from .views import _admin_header

    notice = f'<div class="note {esc(message_kind)}">{esc(message)}</div>' if message else ""

    key_block = ""
    if issued_key:
        key_block = (
            '<div class="card"><h2>Clave recien emitida</h2>'
            '<div class="note"><b>Copiala ahora.</b> No se volvera a mostrar: en la '
            "base de datos solo queda su hash, asi que si la pierdes habra que emitir "
            "una nueva.</div>"
            f'<pre class="code"><code>{esc(issued_key)}</code></pre></div>'
        )

    table = "".join(_key_row(r) for r in rows)
    if not table:
        table = "<tr><td colspan='6' class='dim'>Sin clientes registrados.</td></tr>"

    return (
        chrome.head("Panel — API Keys", body_attrs=' data-noir="admin"')
        + _admin_header(user, csrf, "api-keys")
        + '<div class="wrap">'
        + notice
        + key_block
        + '<div class="card"><h2>Emitir API Key</h2>'
        '<p class="dim">La cuota diaria se toma del plan elegido. La clave se '
        "autentica en <span class='mono'>/api/v1/send-likes</span> con la cabecera "
        "<span class='mono'>X-API-Key</span>.</p>"
        '<form method="post" action="/admin/api-keys">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<div class="row"><div style="flex:1 1 220px">'
        '<label for="k_name">Nombre del cliente</label>'
        '<input id="k_name" name="name" required minlength="3" maxlength="64" '
        'placeholder="vendedor-bogota"></div>'
        '<div style="flex:1 1 220px"><label for="k_plan">Plan</label>'
        f'<select id="k_plan" name="plan">{_plan_options()}</select></div>'
        '<div style="flex:0 0 130px"><label for="k_days">Dias de licencia</label>'
        '<input id="k_days" name="license_days" type="number" min="0" max="3650" '
        'value="365"></div></div>'
        '<button class="btn" type="submit" style="margin-top:14px">Emitir clave</button>'
        "</form></div>"
        + '<div class="card"><h2>Emitir clave mayorista (revendedores)</h2>'
        '<p class="dim">El canal mayorista usa claves con prefijo '
        "<span class='mono'>sec_</span> y su propio catalogo: su cuota es de "
        "<b>peticiones</b> a la API, no de likes ni de creditos de la web. Los "
        "planes VIP de la web no se tocan desde aqui.</p>"
        '<form method="post" action="/admin/api-keys/mayorista">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<div class="row"><div style="flex:1 1 220px">'
        '<label for="r_name">Nombre del revendedor</label>'
        '<input id="r_name" name="name" required minlength="3" maxlength="64" '
        'placeholder="tienda-bogota"></div>'
        '<div style="flex:1 1 220px"><label for="r_plan">Plan mayorista</label>'
        f'<select id="r_plan" name="plan">{_reseller_options()}</select></div></div>'
        '<button class="btn" type="submit" style="margin-top:14px">'
        "Emitir clave mayorista</button></form></div>"
        + '<div class="card"><h2>Clientes de API</h2><div style="overflow-x:auto"><table>'
        "<thead><tr><th>Nombre</th><th>Prefijo</th><th>Plan</th><th>Cuota/dia</th>"
        "<th>Estado</th><th>Ultimo uso</th></tr></thead>"
        f"<tbody>{table}</tbody></table></div></div>"
        + "</div></body></html>"
    )


def limit_for_plan_or_zero(code: str) -> int:
    """Cuota del plan, o ``0`` si el codigo no existe.

    ``0`` deja que la ruta rechace el plan desconocido antes de crear nada: no
    se emite una clave con una cuota inventada.
    """
    plan = get_plan(code)
    return 0 if plan is None else plan.likes_per_day


__all__ = ["admin_api_keys", "limit_for_plan_or_zero"]
