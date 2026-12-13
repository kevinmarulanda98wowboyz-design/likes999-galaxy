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
.plk-sso{margin:18px 0 0;padding:16px;border:1px solid var(--line2);border-radius:14px;background:rgba(255,255,255,.03)}
.plk-sso h2{margin:0 0 8px;font-size:15px}
.plk-sso ol{margin:0 0 10px 18px;padding:0;font-size:13px;line-height:1.6;color:var(--dim)}
.plk-sso a{color:var(--vio)}
.plk-sso input{width:100%;padding:12px;border-radius:10px;border:1px solid var(--line2);background:var(--nav-item);color:var(--txt);font:inherit;margin:6px 0}
.plk-sso .row{display:grid;grid-template-columns:1fr 90px;gap:8px}
.plk-sso .btn{margin-top:8px}
.plk-cap{font-size:12.5px;line-height:1.55;color:var(--dim);margin:8px 0}
.plk-accounts{display:flex;flex-direction:column;gap:6px;margin:8px 0}
.plk-account{display:flex;align-items:center;gap:8px;padding:8px;border:1px solid var(--line2);border-radius:10px;background:var(--nav-item)}
.plk-account div{flex:1;min-width:0;font-size:12px;line-height:1.4}
.plk-account strong{display:block;color:var(--txt)}
.plk-account button{border:0;background:transparent;color:var(--vio);font:inherit;font-weight:700;cursor:pointer;padding:4px}
.plk-sso details{margin-top:10px;border-top:1px solid var(--line2);padding-top:10px}
.plk-sso summary{cursor:pointer;font-weight:700;color:var(--txt)}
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
  function showPool(message) {{
    var el = document.getElementById("pool-cap");
    if (el) el.textContent = message;
  }}
  async function csrf() {{
    try {{
      var r = await fetch("/api/v2/session", {{ credentials: "same-origin" }});
      var d = await r.json();
      return (d && d.csrf) || "";
    }} catch (e) {{ return ""; }}
  }}
  function renderAccounts(items) {{
    var box = document.getElementById("pool-accounts");
    if (!box) return;
    box.textContent = "";
    (items || []).forEach(function (account) {{
      var row = document.createElement("div");
      row.className = "plk-account";
      var info = document.createElement("div");
      var name = document.createElement("strong");
      name.textContent = account.alias;
      var meta = document.createElement("span");
      meta.textContent = "UID " + account.uid + " · nivel " + (account.nivel ?? "?") +
        " · " + (account.region || "región desconocida");
      info.appendChild(name); info.appendChild(meta);
      var remove = document.createElement("button");
      remove.type = "button"; remove.textContent = "Quitar";
      remove.addEventListener("click", function () {{ removeAccount(account.alias); }});
      row.appendChild(info); row.appendChild(remove);
      box.appendChild(row);
    }});
  }}
  async function loadPool() {{
    try {{
      var r = await fetch("/api/v1/public/like/pool/status", {{ credentials: "same-origin" }});
      if (r.status === 401) {{ showPool("Inicia sesión para conectar tu cuenta."); return; }}
      var d = await r.json();
      if (!r.ok) {{ showPool("No se pudo leer la capacidad del pool."); return; }}
      var text = "Cuentas activas: " + d.cuentas + " · Capacidad de hoy: " + d.capacidad;
      if (d.vinculado) text += " · Tu cuenta: " + d.uid + " (" + d.region + ")";
      else text += " · Vincula tu cuenta para aportar un like.";
      showPool(text);
      renderAccounts(d.accounts);
    }} catch (e) {{ showPool("No se pudo conectar con el servidor."); }}
  }}
  async function removeAccount(alias) {{
    var token = await csrf();
    if (!token) return;
    try {{
      await fetch("/api/v1/public/like/pool/accounts/" + encodeURIComponent(alias), {{
        method: "DELETE", credentials: "same-origin",
        headers: {{ "X-CSRF-Token": token }}
      }});
      loadPool();
    }} catch (e) {{}}
  }}
  var ssoGo = document.getElementById("sso-go");
  if (ssoGo) ssoGo.addEventListener("click", async function () {{
    var url = document.getElementById("sso-url").value.trim();
    var out = document.getElementById("sso-out");
    if (!url) {{ out.textContent = "Pega el callback completo."; return; }}
    out.textContent = "Vinculando…";
    var token = await csrf();
    if (!token) {{ out.textContent = "Inicia sesión para vincular tu cuenta."; return; }}
    try {{
      var alias = document.getElementById("sso-alias").value.trim();
      var r = await fetch("/api/v1/public/like/link/sso", {{
        method: "POST", credentials: "same-origin",
        headers: {{ "Content-Type": "application/json", "X-CSRF-Token": token }},
        body: JSON.stringify(alias ? {{ url: url, alias: alias }} : {{ url: url }})
      }});
      var d = await r.json().catch(function () {{ return {{}}; }});
      if (r.ok && d.ok) {{
        out.textContent = "Cuenta vinculada: " + d.uid + " (" + d.region + ").";
        loadPool();
      }} else {{
        var detail = d.detail || {{}};
        out.textContent = "No se vinculó: " + (detail.error || ("HTTP " + r.status));
      }}
    }} catch (e) {{ out.textContent = "No se pudo conectar con el servidor."; }}
  }});
  var guestGo = document.getElementById("guest-go");
  if (guestGo) guestGo.addEventListener("click", async function () {{
    var uid = document.getElementById("guest-uid").value.trim();
    var pw = document.getElementById("guest-pw").value;
    var alias = document.getElementById("sso-alias").value.trim();
    var out = document.getElementById("guest-out");
    if (!uid || !pw) {{ out.textContent = "Escribe UID y contraseña."; return; }}
    out.textContent = "Vinculando…";
    var token = await csrf();
    if (!token) {{ out.textContent = "Inicia sesión para vincular."; return; }}
    try {{
      var body = {{ uid: uid, password: pw }};
      if (alias) body.alias = alias;
      var r = await fetch("/api/v1/public/like/link/guest", {{
        method: "POST", credentials: "same-origin",
        headers: {{ "Content-Type": "application/json", "X-CSRF-Token": token }},
        body: JSON.stringify(body)
      }});
      var d = await r.json().catch(function () {{ return {{}}; }});
      if (r.ok && d.ok) {{
        out.textContent = "Invitado vinculado: " + d.alias + " (UID " + d.uid + ", nivel " + (d.nivel ?? "?") + ").";
        document.getElementById("guest-pw").value = "";
        loadPool();
      }} else {{
        var detail = d.detail || {{}};
        out.textContent = "No se vinculó: " + (detail.error || ("HTTP " + r.status));
      }}
    }} catch (e) {{ out.textContent = "No se pudo conectar con el servidor."; }}
  }});
  var poolGo = document.getElementById("pool-go");
  if (poolGo) poolGo.addEventListener("click", async function () {{
    var uid = document.getElementById("pool-uid").value.trim();
    var want = parseInt(document.getElementById("pool-n").value || "1", 10);
    var out = document.getElementById("pool-out");
    if (!uid) {{ out.textContent = "Escribe el UID."; return; }}
    out.textContent = "Encolando…";
    var token = await csrf();
    if (!token) {{ out.textContent = "Inicia sesión para pedir likes."; return; }}
    try {{
      var r = await fetch("/api/v1/public/like/pool/order", {{
        method: "POST", credentials: "same-origin",
        headers: {{ "Content-Type": "application/json", "X-CSRF-Token": token }},
        body: JSON.stringify({{ uid: uid, objetivo: want }})
      }});
      var d = await r.json().catch(function () {{ return {{}}; }});
      if (r.ok && d.ok) {{
        out.textContent = "Pedido en cola #" + d.order_id + ". Capacidad del objetivo: " + d.capacidad_objetivo + ".";
        loadPool();
      }} else {{
        var detail = d.detail || {{}};
        out.textContent = "No se encoló: " + (detail.error || ("HTTP " + r.status));
      }}
    }} catch (e) {{ out.textContent = "No se pudo conectar con el servidor."; }}
  }});
  loadPool();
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
        '<div class="plk-sso">'
        '<h2>Conecta tu cuenta Garena</h2>'
        '<ol>'
        '<li>Entra a <a href="/sso/start" target="_blank" rel="noopener">conectar mi cuenta</a> e inicia con Facebook o Google.</li>'
        '<li>Cuando llegues a la página final de Garena, copia la barra de direcciones completa (contiene <code>eat=...</code>) y vuelve aquí.</li>'
        '<li>Listo: tu cuenta queda conectada. Ya puedes pedir likes a otros UID.</li>'
        '</ol>'
        '<p class="plk-note"><b>Un like por cuenta y perfil, por día.</b> '
        '<b>Tu cuenta no puede recibir sus propios likes.</b></p>'
        '<p class="plk-cap" id="pool-cap">Inicia sesión para ver las cuentas activas.</p>'
        '<div class="plk-accounts" id="pool-accounts"></div>'
        '<input id="sso-alias" autocomplete="off" placeholder="Nombre de la cuenta (opcional)">'
        '<input id="sso-url" autocomplete="off" placeholder="Pega aquí la URL final con eat=...">'
        '<button class="btn vio" id="sso-go" type="button">Vincular por SSO</button>'
        '<p class="plk-out dim" id="sso-out" role="status" aria-live="polite"></p>'
        '<details><summary>Vincular cuenta de invitado</summary>'
        '<p class="plk-note">Usa UID y contraseña del invitado. No se guarda la contraseña.</p>'
        '<input id="guest-uid" inputmode="numeric" pattern="[0-9]{5,14}" placeholder="UID del invitado">'
        '<input id="guest-pw" type="password" autocomplete="current-password" placeholder="Contraseña del invitado">'
        '<button class="btn vio" id="guest-go" type="button">Vincular invitado</button>'
        '<p class="plk-out dim" id="guest-out" role="status" aria-live="polite"></p>'
        '</details>'
        '<div class="row"><input id="pool-uid" inputmode="numeric" pattern="[0-9]{5,14}" placeholder="UID a likear">'
        '<input id="pool-n" type="number" min="1" max="1000" value="1" aria-label="Cantidad"></div>'
        '<button class="btn vio" id="pool-go" type="button">Pedir likes</button>'
        '<p class="plk-out dim" id="pool-out" role="status" aria-live="polite"></p>'
        '</div>'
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
