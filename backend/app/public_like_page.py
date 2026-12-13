"""Página pública ``/recibir-like``: un UID, un captcha y una respuesta honesta.

No promete una entrega: el navegador resuelve el Turnstile y el backend decide
con la sesión operadora y el medidor independiente. Si falta la credencial, la
página y el endpoint lo dicen en vez de simular un envío.
"""

from __future__ import annotations

import json

from . import chrome
from .brand import BRAND
from .html import esc
from .wire.adapters.likesffx import SITEKEY

REGIONS = ("US", "BR", "SAC", "NA")

_EXTRA_CSS = """
.plk{max-width:560px}
.plk .field select{width:100%;padding:16px;border-radius:14px;border:1px solid var(--line2);
 background:var(--nav-item);color:var(--txt);font:inherit}
.plk .plk-captcha{min-height:65px;margin:16px 0 6px}
.plk .btn{width:100%}
.plk-out{min-height:24px;margin:14px 0 0;font-size:13px;line-height:1.5}
.plk-note{margin:0 0 16px;padding:12px 14px;border-radius:12px;border:1px solid var(--line);
 background:rgba(255,255,255,.03);font-size:12.5px;line-height:1.55;color:var(--dim)}
.plk-note b{color:var(--txt)}
"""


def _options() -> str:
    return "".join(
        f'<option value="{esc(region)}">{esc(region)}</option>' for region in REGIONS
    )


def page(*, nonce: str, sitekey: str = SITEKEY) -> str:
    widget = (
        '<div id="captcha" class="plk-captcha"></div>'
        if sitekey
        else '<p class="plk-note">El captcha no está configurado en este '
        "servidor; el envío permanece cerrado.</p>"
    )
    sitekey_js = json.dumps(sitekey)
    script = f"""
(function () {{
  var go = document.getElementById("go");
  var out = document.getElementById("out");
  var form = document.getElementById("ff");
  var captcha = document.getElementById("captcha");
  var widgetId = null;
  var token = "";
  function show(message) {{ out.textContent = message; }}
  window.onTT = function (value) {{
    token = value || "";
    go.disabled = !token;
    if (token) show("");
  }};
  window.onTTExpired = function () {{
    token = "";
    go.disabled = true;
    show("El captcha expiró. Resuélvelo de nuevo.");
  }};
  window.onTTError = function (code) {{
    token = "";
    go.disabled = true;
    var codeText = String(code);
    var hint = (codeText === "110200" || codeText === "400020")
      ? " Dominio no autorizado para esta sitekey." : "";
    show("captcha error " + code + "." + hint);
  }};
  window.onTTTimeout = function () {{
    token = "";
    go.disabled = true;
    show("El captcha tardó demasiado. Recarga la página.");
  }};
  window.onTurnstileLoad = function () {{
    if (!window.turnstile || widgetId !== null || !captcha) return;
    try {{
      widgetId = window.turnstile.render(captcha, {{
        sitekey: {sitekey_js},
        callback: window.onTT,
        "expired-callback": window.onTTExpired,
        "error-callback": window.onTTError,
        "timeout-callback": window.onTTTimeout
      }});
    }} catch (error) {{
      show("No se pudo montar el captcha. Recarga la página.");
    }}
  }};
  if (window.turnstile) window.onTurnstileLoad();
  form.addEventListener("submit", async function (event) {{
    event.preventDefault();
    if (!token) return;
    go.disabled = true;
    show("Enviando…");
    try {{
      var response = await fetch("/api/v1/public/like", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify({{
          uid: document.getElementById("uid").value.trim(),
          region: document.getElementById("region").value,
          turnstile_token: token
        }})
      }});
      var payload = await response.json().catch(function () {{ return {{}}; }});
      var detail = payload.detail || {{}};
      if (response.ok && payload.ok) {{
        show("Listo: " + payload.measured + " like(s) medidos.");
      }} else {{
        var code = detail.error || (Array.isArray(detail) ? "datos_invalidos" : detail);
        show("No se envió: " + (code || ("HTTP " + response.status)));
      }}
    }} catch (error) {{
      show("No se pudo conectar con el servidor.");
    }}
    if (window.turnstile && widgetId !== null) {{ window.turnstile.reset(widgetId); }}
    token = "";
    go.disabled = true;
  }});
}})();
"""

    return (
        chrome.head(
            f"{BRAND.full_name} — Recibir like",
            body_attrs=' class="gx-feed" data-noir="recibir-like"',
            description="Envía un like a un UID de Free Fire resolviendo tu propio captcha.",
            extra_css=_EXTRA_CSS,
        )
        + chrome.header(active="", search=False)
        + '<main class="wrap"><div class="authwrap plk"><div class="authcard">'
        '<div class="authhero">'
        '<span class="authbadge"><span class="ai" aria-hidden="true">'
        + chrome.icon("heart")
        + "</span>Like público</span>"
        "<h1>Recibe un like</h1>"
        "<p>Escribe tu UID y resuelve el captcha en tu navegador. Si vinculaste "
        "tu cuenta de likesffx en <a href=\"/v2/perfil/potenciador\">Potenciar "
        "cuenta</a>, el envío usa tu cupo; si no, usa la cuenta operadora del "
        "servicio. El contador se comprueba antes y después con el medidor, así "
        "que la respuesta nunca inventa una entrega.</p>"
        "</div>"
        '<p class="plk-note">Un UID puede recibir <b>un envío confirmado por ciclo '
        "de likesffx</b> (reinicia a las 13:00 de America/Sao_Paulo). Si el "
        "segundo intento llega en el mismo ciclo, el servidor responde "
        "<b>409 duplicado_hoy</b>. Si no vinculaste tu cuenta, el cupo es de la "
        "<b>cuenta operadora</b> y puede agotarse: la respuesta es "
        "<b>limite_dia_alcanzado</b>. Si falta la credencial o el medidor, el "
        "envío queda cerrado y la página lo muestra; no se simula nada.</p>"
        '<form id="ff" class="authform" autocomplete="off">'
        '<div class="authgrid">'
        '<div class="field"><label for="uid">UID de Free Fire</label>'
        '<input id="uid" name="uid" inputmode="numeric" pattern="[0-9]{5,14}" '
        'required placeholder="123456789"></div>'
        '<div class="field"><label for="region">Región</label>'
        f'<select id="region" name="region">{_options()}</select></div>'
        "</div>"
        + widget
        + '<button class="btn vio" id="go" type="submit" disabled>Recibir like</button>'
        '<p class="plk-out dim" id="out" role="status" aria-live="polite"></p>'
        "</form></div></div></main>"
        + chrome.footer(
            tabdock_bar=False,
            note="El envío solo se confirma si el medidor observa el like. "
            "Si falta la credencial operadora o el medidor, la respuesta lo dice. "
            "Free Fire LATAM y Brasil.",
        )
        + f'<script nonce="{esc(nonce)}">{script}</script>'
        + '<script src="https://challenges.cloudflare.com/turnstile/v0/api.js'
        '?onload=onTurnstileLoad&amp;render=explicit" async defer></script>'
        + "</body></html>"
    )


__all__ = ["page", "REGIONS"]
