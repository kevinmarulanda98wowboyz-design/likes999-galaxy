"""LIKES999 GALAXY — pagina publica de planes (M75).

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

from .ads import ad_unit_html
from .html import build_meta, esc
from .plans import PLANS, checkout_enabled, checkout_url

_STYLE = """
:root{
 --bg:#07080c;--panel:#101319;--panel2:#151924;--line:#232a38;--line2:#2d3547;
 --gold:#d9b45b;--gold2:#f0d38a;--gold3:#8a6a25;--txt:#eef1f6;
 --dim:#98a2b3;--dim2:#6b7486;--ok:#7dd3a0;--warn:#f0c46b;
 --neon:#5ff0dc;--neon2:#9df8ec;
}
*{box-sizing:border-box}
html,body{margin:0}
body{background:
 radial-gradient(900px 520px at -10% -10%,rgba(217,180,91,.08),transparent 60%),
 radial-gradient(700px 420px at 110% 0%,rgba(110,168,254,.05),transparent 55%),
 var(--bg);
 color:var(--txt);
 font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
 -webkit-font-smoothing:antialiased}
a{color:var(--gold2);text-decoration:none}
a:hover{text-decoration:underline}
.top{position:sticky;top:0;z-index:20;backdrop-filter:blur(10px);
 background:rgba(7,8,12,.82);border-bottom:1px solid var(--line)}
.top .inner{max-width:1120px;margin:0 auto;padding:10px 16px;display:flex;
 align-items:center;gap:14px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:10px}
.brand .nm{font-weight:800;letter-spacing:.5px;font-size:15px}
.brand .nm i{color:var(--gold);font-style:normal}
.brand .nm u{text-decoration:none;color:var(--gold2)}
.brand .sb{display:block;font-size:10.5px;color:var(--dim2);letter-spacing:1.4px;
 text-transform:uppercase}
nav.menu{display:flex;gap:6px;flex-wrap:wrap;margin-left:auto}
nav.menu a{padding:8px 13px;border-radius:11px;border:1px solid transparent;
 color:var(--dim);font-size:13.5px}
nav.menu a:hover{color:var(--txt);background:rgba(255,255,255,.04);text-decoration:none}
nav.menu a.on{color:var(--gold2);border-color:var(--line2);background:rgba(230,193,105,.08)}
nav.menu a.soon{opacity:.45;cursor:not-allowed}
.wrap{max-width:1120px;margin:0 auto;padding:34px 16px 56px}
.hero{text-align:center;margin-bottom:26px}
.kicker{font-size:11px;letter-spacing:2.4px;text-transform:uppercase;color:var(--gold3);
 font-weight:700}
h1.title{font-size:clamp(30px,6vw,52px);line-height:1.02;margin:10px 0 12px;
 letter-spacing:-.5px;text-transform:uppercase;font-weight:800}
h1.title em{font-style:normal;color:var(--gold2)}
.sub{color:var(--dim);max-width:620px;margin:0 auto}
.notice{max-width:820px;margin:20px auto 0;padding:14px 16px;border-radius:14px;
 border:1px solid var(--line2);background:linear-gradient(180deg,rgba(240,196,107,.07),
 rgba(240,196,107,.02));display:flex;gap:10px;align-items:flex-start;text-align:left}
.notice .ic{color:var(--warn);flex:none;margin-top:2px}
.notice strong{color:var(--warn)}
.grid{display:grid;gap:18px;grid-template-columns:repeat(3,1fr);margin-top:30px}
@media(max-width:900px){.grid{grid-template-columns:1fr}}
.card{position:relative;border:1px solid var(--line2);border-radius:20px;padding:24px 22px;
 background:linear-gradient(180deg,var(--panel2),var(--panel));
 box-shadow:0 0 0 1px rgba(255,255,255,.02) inset,0 18px 40px -28px rgba(0,0,0,.9)}
.card.rec{border-color:var(--gold3);
 box-shadow:0 0 0 1px rgba(217,180,91,.25) inset,0 0 34px -14px rgba(217,180,91,.5)}
/* M76 — cristal esmerilado y acento neon cian, como la referencia. */
.card,.panel,.adslot{-webkit-backdrop-filter:blur(14px) saturate(140%);
 backdrop-filter:blur(14px) saturate(140%)}
nav.menu a.on{border-color:rgba(95,240,220,.45)}
.tag{border:1px solid rgba(95,240,220,.35)}
.tag{position:absolute;top:-11px;left:22px;font-size:10.5px;letter-spacing:1.6px;
 text-transform:uppercase;font-weight:800;color:#14110a;background:var(--gold2);
 padding:4px 10px;border-radius:999px}
.card h2{margin:4px 0 2px;font-size:20px;letter-spacing:.3px}
.price{display:flex;align-items:baseline;gap:6px;margin:12px 0 4px}
.price b{font-size:40px;letter-spacing:-1px;color:var(--gold2);font-weight:800}
.price span{color:var(--dim);font-size:13.5px}
ul.feat{list-style:none;padding:0;margin:16px 0 20px;display:grid;gap:10px}
ul.feat li{display:flex;gap:9px;align-items:flex-start;font-size:14px;color:var(--txt)}
ul.feat li .tick{color:var(--ok);flex:none;margin-top:1px}
ul.feat li .k{color:var(--dim);font-size:12.5px;display:block}
.btn{display:block;width:100%;text-align:center;padding:13px 16px;border-radius:12px;
 font-weight:700;font-size:14.5px;border:1px solid var(--gold3);color:#14110a;
 background:linear-gradient(180deg,var(--gold2),var(--gold));cursor:pointer}
.btn:hover{text-decoration:none;filter:brightness(1.06)}
.btn.off{border:1px dashed var(--line2);background:rgba(255,255,255,.02);
 color:var(--dim);cursor:not-allowed}
.btn.off:hover{filter:none}
.btnnote{font-size:11.5px;color:var(--dim2);text-align:center;margin-top:9px}
.panel{border:1px solid var(--line);border-radius:18px;padding:20px 22px;margin-top:26px;
 background:linear-gradient(180deg,var(--panel2),var(--panel))}
.panel h2{margin:0 0 12px;font-size:17px}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th,td{padding:10px 12px;border-bottom:1px solid var(--line);text-align:left}
th{color:var(--dim2);font-size:11.5px;letter-spacing:1.1px;text-transform:uppercase}
td.n{color:var(--gold2);font-weight:700}
.faq{display:grid;gap:10px}
.faq details{border:1px solid var(--line);border-radius:12px;padding:12px 14px;
 background:rgba(255,255,255,.015)}
.faq summary{cursor:pointer;font-weight:600;color:var(--txt)}
.faq p{color:var(--dim);margin:10px 0 0;font-size:13.5px}
.foot{border-top:1px solid var(--line);margin-top:34px}
.foot .inner{max-width:1120px;margin:0 auto;padding:16px;display:flex;gap:12px;
 flex-wrap:wrap;justify-content:space-between;color:var(--dim2);font-size:12.5px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
/* M76 — Adsterra unit. Same normal-flow, labelled, non-intrusive contract as
   the house slots; only rendered when the operator opts in. */
.adslot{position:relative;margin:20px 0;padding:16px 18px;border:1px dashed var(--line2);
 border-radius:14px;background:rgba(255,255,255,.015);min-height:60px;display:grid;gap:6px}
.adslot .slabel{position:absolute;top:-9px;left:14px;background:var(--bg);
 border:1px solid var(--line2);border-radius:999px;padding:1px 9px;font-size:9.5px;
 letter-spacing:.9px;text-transform:uppercase;color:var(--dim2)}
"""

_EMBLEM = (
    '<svg width="30" height="30" viewBox="0 0 32 32" fill="none" aria-hidden="true">'
    '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#f0d38a"/><stop offset="1" stop-color="#8a6a25"/>'
    "</linearGradient></defs>"
    '<path d="M16 2l3.2 7.4L27 10l-5.6 5.2 1.5 7.8L16 19.4 9.1 23l1.5-7.8L5 10l7.8-.6z"'
    ' fill="url(#g)" opacity=".95"/></svg>'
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


def _plan_card(plan, *, payments_on: bool) -> str:
    """Una tarjeta de plan. El boton solo cobra si ``payments_on`` es verdadero."""
    url = checkout_url(plan.code)
    features = (
        f'<li>{_TICK}<span>{_num(plan.likes_per_day)} likes por dia'
        '<span class="k">Limite de seguridad del servidor y de proteccion de la '
        "cuenta</span></span></li>"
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
    return (
        f'<article class="card{" rec" if plan.recommended else ""}">{rec}'
        f"<h2>{esc(plan.name)}</h2>"
        f'<div class="price"><b>${plan.price_usd}</b><span>USD / mes</span></div>'
        f'<ul class="feat">{features}</ul>{button}</article>'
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


def plans_page(*, nonce: str) -> str:
    """Render de ``/planes``. ``nonce`` autoriza el script inline bajo la CSP."""
    payments_on = checkout_enabled()
    cards = "".join(_plan_card(p, payments_on=payments_on) for p in PLANS)

    rows = "".join(
        "<tr>"
        f"<td>{esc(p.name)}</td>"
        f'<td class="n">${p.price_usd}</td>'
        f'<td class="n">{_num(p.likes_per_day)}</td>'
        f'<td class="n">{esc(p.uid_queries_label)}</td>'
        f"<td>{esc(p.history)}</td>"
        f"<td>{esc(p.support)}</td>"
        "</tr>"
        for p in PLANS
    )

    return (
        '<!doctype html><html lang="es"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        '<meta name="color-scheme" content="dark">'
        '<meta name="theme-color" content="#07080c">'
        + build_meta()
        + "<title>LIKES999 GALAXY — Planes y precios</title>"
        f"<style>{_STYLE}</style></head><body>"
        # header
        '<header class="top"><div class="inner">'
        '<div class="brand">' + _EMBLEM + '<div><span class="nm">LIKES <i>999</i> '
        '<u>GALAXY</u></span><span class="sb">Perfil Intelligence</span></div></div>'
        '<nav class="menu" aria-label="Navegacion principal">'
        '<a href="/galaxy">Consola UID</a>'
        '<a href="/consulta">Consulta</a>'
        '<a class="on" href="/planes" aria-current="page">Planes</a>'
        '<a href="/privacidad">Privacidad</a>'
        "</nav></div></header>"
        # body
        '<div class="wrap">'
        '<section class="hero">'
        '<div class="kicker">Membresias VIP</div>'
        '<h1 class="title">ELIGE <em>TU PLAN</em></h1>'
        '<p class="sub">Tres niveles con precios claros y limites publicados. Sin '
        "costes ocultos y sin promesas que el sistema no pueda cumplir.</p>"
        "</section>"
        + _notice(payments_on=payments_on)
        + f'<div class="grid">{cards}</div>'
        + ad_unit_html(nonce=nonce)
        # comparison table
        + '<section class="panel"><h2>Comparativa detallada</h2>'
        '<div style="overflow-x:auto"><table><thead><tr>'
        "<th>Plan</th><th>Precio</th><th>Likes/dia</th><th>Consultas UID</th>"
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
        "</div></section>"
        "</div>"
        # footer
        '<footer class="foot"><div class="inner">'
        "<span>LIKES999 GALAXY — planes y membresias.</span>"
        '<span><a href="/galaxy">Consola</a> · <a href="/privacidad">Privacidad</a>'
        "</span></div></footer>"
        "</body></html>"
    )


__all__ = ["plans_page"]
