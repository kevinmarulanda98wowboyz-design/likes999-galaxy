"""Server-rendered HTML views for the public portal and the admin panel.

Why server-rendered and not a JS SPA
------------------------------------
* **No admin secrets in JavaScript.** A SPA needs the browser to hold a token
  and call the API; a signed cookie plus server-rendered HTML keeps the session
  in an HttpOnly cookie that JS cannot read.
* **No new front-end dependency.** The project already ships FastAPI; adding a
  bundler and a framework for this scope would be infrastructure we do not need.
* **Works on a phone browser** with no build step.

All dynamic values pass through :func:`app.html.esc`, which is what fixes the
stored-XSS defect found in the old panel.
"""

from __future__ import annotations

from .html import build_meta, esc, shorten_uid

# --------------------------------------------------------------------------- #
# Shared style. Inline and tiny: no CDN, no external font, no build step.
# --------------------------------------------------------------------------- #
_STYLE = """
:root{--bg:#0d1017;--panel:#161b26;--line:#26303f;--txt:#e7ecf3;--dim:#93a1b5;
--accent:#f5a623;--accent2:#7c5cff;--ok:#34d399;--warn:#fbbf24;--bad:#f87171;
--info:#60a5fa}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);font:15px/1.5 system-ui,
-apple-system,Segoe UI,Roboto,sans-serif}
a{color:var(--accent)}
/* WCAG 2.5.8: interactive targets should be at least 24x24 CSS pixels.
   Inline links inside cards and the header were rendering at 18-23px tall. */
header a,.card>a{display:inline-block;min-height:24px;line-height:24px}
input[type=checkbox]{width:24px;height:24px;min-width:24px;padding:0;
flex:0 0 auto;margin-top:1px}
header{background:linear-gradient(90deg,#111623,#1a2233);padding:14px 18px;
border-bottom:2px solid var(--accent);display:flex;align-items:center;
justify-content:space-between;gap:12px;flex-wrap:wrap;position:sticky;top:0;z-index:5}
.brand{font-weight:800;letter-spacing:.5px;font-size:17px}
.brand i{color:var(--accent);font-style:normal}
.brand u{color:var(--accent2);text-decoration:none}
.wrap{max-width:1080px;margin:0 auto;padding:16px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;
padding:16px;margin-bottom:14px}
h1{font-size:20px;margin:0 0 10px}h2{font-size:16px;margin:0 0 10px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px}
.stat{background:#1b2130;border:1px solid var(--line);border-radius:10px;padding:12px}
.stat b{display:block;font-size:22px;color:var(--accent)}
.stat span{color:var(--dim);font-size:12px;text-transform:uppercase;letter-spacing:.4px}
label{display:block;font-size:13px;color:var(--dim);margin:10px 0 4px}
input,select,button,textarea{font:inherit;width:100%;padding:11px 12px;border-radius:9px;
border:1px solid var(--line);background:#0f141d;color:var(--txt)}
button{background:var(--accent);color:#12161f;font-weight:700;border:none;cursor:pointer;
margin-top:12px}
button.ghost{background:transparent;color:var(--txt);border:1px solid var(--line)}
button.danger{background:var(--bad);color:#1a0d0d}
button:disabled{opacity:.5;cursor:not-allowed}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:9px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--dim);font-weight:600;font-size:12px;text-transform:uppercase}
.badge{display:inline-block;padding:2px 9px;border-radius:20px;font-size:11px;font-weight:700}
.recibida,.en_cola{background:#1e3a5f;color:var(--info)}
.enviada_por_proveedor{background:#3a2a4a;color:#c084fc}
.incierta{background:#4a3a10;color:var(--warn)}
.confirmada{background:#14432b;color:var(--ok)}
.no_disponible{background:#4a3a10;color:var(--warn)}
.rechazada,.error{background:#4a1a1a;color:var(--bad)}
.active{background:#14432b;color:var(--ok)}
.paused{background:#4a3a10;color:var(--warn)}
.deleted{background:#2a3140;color:var(--dim)}
.note{border-left:3px solid var(--accent);background:#1a1a12;padding:10px 13px;
border-radius:6px;font-size:13px;margin-bottom:12px}
.ok{border-left-color:var(--ok);background:#0f2018}
.bad{border-left-color:var(--bad);background:#1f1212}
.dim{color:var(--dim)}
.right{text-align:right}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
/* min-width:0 lets flex children shrink below their content width. Without it
   a long <select> or button label forces the whole row wider than the screen. */
.row>*{flex:1 1 auto;min-width:0}
.row input,.row select,.row button,.row form{max-width:100%}
.pager{display:flex;gap:8px;align-items:center;justify-content:space-between;margin-top:12px}
.pager a,.pager span{padding:8px 12px;border:1px solid var(--line);border-radius:8px;
text-decoration:none;color:var(--txt)}
.mono{font-family:ui-monospace,Menlo,Consolas,monospace;word-break:break-all}
.token{background:#0f141d;border:1px dashed var(--accent);border-radius:9px;
padding:12px;font-size:13px}
.empty{text-align:center;color:var(--dim);padding:26px 12px}
.btn{display:inline-block;text-align:center;background:var(--accent);color:#12161f;
font-weight:700;padding:12px 16px;border-radius:9px;text-decoration:none;
margin-top:12px}
.btn.sec{background:transparent;color:var(--txt);border:1px solid var(--line)}
/* Visible, always-on notice that this is a test build. Large enough to read on
   a phone, contrasting enough not to be missed, but not an error colour. */
.testbar{background:#2a2410;border-bottom:1px solid #6b5a12;color:#ffd764;
font-size:13px;font-weight:600;text-align:center;padding:8px 12px;line-height:1.35}
.testbar strong{color:#ffe9a3}
@media(max-width:640px){.wrap{padding:12px}th:nth-child(n+5),td:nth-child(n+5){display:none}}
"""

_HEAD = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">""" + build_meta() + """<title>{title}</title>
<style>{style}</style></head><body>"""

#: Shown on every public page of the test build. Real dispatch is disabled, so
#: the interface must say so where nobody can miss it.
_TEST_NOTICE = (
    '<div class="testbar" role="status">'
    "<strong>Modo de prueba:</strong> no se envian likes reales. "
    "No hay ningun proveedor autorizado.</div>"
)


def _header(subtitle: str, *, links: str = "", test_notice: bool = False) -> str:
    return (
        f'<header><div class="brand">LIKES <i>999</i> <u>GALAXY</u></div>'
        f'<div class="dim" style="font-size:13px">{esc(subtitle)}</div>'
        f'<div class="row" style="flex:0 1 auto;min-width:0">{links}</div></header>'
        + (_TEST_NOTICE if test_notice else "")
    )


# --------------------------------------------------------------------------- #
# Public portal
# --------------------------------------------------------------------------- #
def portal_home(
    *,
    allowed_regions: list[str],
    provider_available: bool,
    message: str = "",
    message_kind: str = "",
    last_token: str = "",
) -> str:
    region_opts = "".join(
        f'<option value="{esc(r)}">{esc(r)}</option>' for r in allowed_regions
    )
    notice = ""
    if message:
        notice = f'<div class="note {esc(message_kind)}">{esc(message)}</div>'
    if not provider_available:
        notice += (
            '<div class="note">Envio real deshabilitado: no hay ningun proveedor '
            "autorizado y operativo. Puedes registrar tu solicitud en modo de prueba; "
            "no se enviara ningun like y no se te cobrara nada.</div>"
            '<div class="note"><strong>Estado del proveedor:</strong> '
            "No disponible; no hay proveedor autorizado.</div>"
        )
    tracking_block = ""
    if last_token:
        tracking_block = (
            '<div class="card"><h2>Tu token de seguimiento</h2>'
            '<div class="token mono">' + esc(last_token) + "</div>"
            '<p class="dim">Guardalo: es la unica forma de consultar o retirar tu '
            "solicitud. No lo compartas. No volvera a mostrarse.</p></div>"
        )
    return (
        _HEAD.format(title="LIKES 999 GALAXY", style=_STYLE)
        + _header(
            "Portal de participantes", test_notice=True,
            links='<a href="/consulta">Descubrir perfil</a> '
            '<a href="/portal/consulta">Consultar estado</a> '
            '<a href="/privacidad">Privacidad</a>',
        )
        + '<div class="wrap">'
        + notice
        + tracking_block
        + """
<div class="card">
 <h1>Solicitar likes (modo de prueba)</h1>
 <p class="dim">Este formulario sirve para <strong>registrar y seguir una
 solicitud de prueba</strong> con tu UID publico, y para que puedas comprobar el
 estado de tu propio registro. No es un servicio de entrega de likes: hoy no hay
 ningun proveedor autorizado, asi que no se enviara nada.</p>
 <p class="dim">Introduce tu UID publico de Free Fire. Nunca te pediremos tu
 contrasena ni un codigo de acceso.</p>
 <form method="post" action="/portal/solicitud">
  <label for="uid">UID de Free Fire</label>
  <input id="uid" name="uid" inputmode="numeric" autocomplete="off"
         pattern="[0-9]*" required placeholder="Solo numeros">
  <label for="region">Region</label>
  <select id="region" name="region" required>
   <option value="">Selecciona tu region</option>"""
        + region_opts
        + """
  </select>
  <label style="display:flex;gap:9px;align-items:flex-start;margin-top:14px">
   <input type="checkbox" name="consent" value="true" required
          style="width:auto;margin-top:3px">
   <span>Acepto que se guarde mi UID y mi region para registrar y mostrar el
   estado de esta solicitud. Puedo retirar el consentimiento en cualquier
   momento con mi token, y mis datos se borraran.</span>
  </label>
  <button type="submit">Registrar solicitud</button>
 </form>
</div>
<div class="card">
 <h2>Que datos guardamos y para que</h2>
 <ul class="dim">
  <li><strong>Tu UID publico y la region que declaras</strong>: para identificar
  la solicitud y mostrar su estado. Se borran al retirar el consentimiento.</li>
  <li><strong>El estado de la solicitud y sus resultados medidos, si existen</strong>:
  para que puedas comprobar que se hizo y que no se inventan cantidades.</li>
  <li><strong>La fecha y la direccion IP del intento</strong>: solo para aplicar
  limites de abuso. La IP tambien se borra al retirar el consentimiento.</li>
 </ul>
 <p class="dim">No guardamos contrasenas, tokens de sesion ni codigos de
 acceso. Al retirar el consentimiento se borran tu UID, tu region, tu IP y los
 resultados de <strong>todas</strong> las tablas donde aparezcan; el token deja de
 funcionar al instante. Se conserva un registro residual de auditoria sin datos
 personales durante un plazo limitado, tras el cual se elimina por completo. El
 token de seguimiento se guarda solo como hash: nadie puede leerlo de la base de
 datos. <a href="/privacidad">Ver la pagina de privacidad</a>.</p>
</div>
</div></body></html>"""
    )


def portal_submission(
    *,
    token: str,
    uid: str,
    region: str,
    status: str,
    likes_before: int | None,
    likes_after: int | None,
    likes_added: int | None,
    created_at: str,
    confirmed: bool,
    provider: str = "",
    rejection_reason: str = "",
) -> str:
    def _n(value: int | None) -> str:
        return esc(value) if value is not None else "no disponible"

    confirmed_note = (
        '<div class="note ok">Entrega confirmada con evidencia de contador '
        "antes/despues.</div>"
        if confirmed
        else '<div class="note">Sin confirmacion: no hay evidencia verificada '
        "de que se hayan anadido likes. Un estado de exito del proveedor "
        'no cuenta como prueba.</div>'
    )
    # A rejected submission is not a success: say why, in the participant's own
    # words, instead of leaving them with a token and no explanation.
    if status == "rechazada":
        reason = rejection_reason or (
            "No se pudo registrar la solicitud. Intentalo de nuevo mas tarde."
        )
        heading = "Solicitud no aceptada"
        intro = (
            '<div class="note bad"><strong>Tu solicitud no fue aceptada.</strong> '
            f"{esc(reason)}</div>"
        )
    else:
        heading = "Solicitud registrada"
        intro = confirmed_note
    return (
        _HEAD.format(title=heading, style=_STYLE)
        + _header(heading, test_notice=True)
        + '<div class="wrap">'
        + f'<div class="card"><h1>{esc(heading)}</h1>'
        + '<div class="token"><div class="dim">Token de seguimiento</div>'
        + f'<div class="mono">{esc(token)}</div></div>'
        + '<p class="dim">Guardalo ahora. No volvera a mostrarse y es la unica '
        "forma de consultar o retirar la solicitud.</p></div>"
        + intro
        + '<div class="card"><h2>Detalle</h2><table>'
        + f"<tr><th>UID</th><td class='mono'>{esc(uid)}</td></tr>"
        + f"<tr><th>Region</th><td>{esc(region)}</td></tr>"
        + f"<tr><th>Estado</th><td><span class='badge {esc(status)}'>"
        + f"{esc(status)}</span></td></tr>"
        + f"<tr><th>Proveedor</th><td>{esc(provider) or 'ninguno'}</td></tr>"
        + f"<tr><th>Likes antes</th><td>{_n(likes_before)}</td></tr>"
        + f"<tr><th>Likes despues</th><td>{_n(likes_after)}</td></tr>"
        + f"<tr><th>Cantidad confirmada</th><td>{_n(likes_added)}</td></tr>"
        + f"<tr><th>Fecha</th><td>{esc(created_at)}</td></tr>"
        + "</table></div>"
        + '<div class="card"><a href="/portal">Volver al inicio</a></div>'
        + "</div></body></html>"
    )


def portal_status_form(message: str = "", message_kind: str = "") -> str:
    notice = f'<div class="note {esc(message_kind)}">{esc(message)}</div>' if message else ""
    return (
        _HEAD.format(title="Consultar estado", style=_STYLE)
        + _header("Consultar estado", test_notice=True)
        + '<div class="wrap">'
        + notice
        + """
<div class="card">
 <h1>Consultar una solicitud</h1>
 <p class="dim">Introduce tu token de seguimiento. No se puede consultar por
 UID: eso permitiria ver el historial de otras personas.</p>
 <form method="post" action="/portal/consulta">
  <label for="token">Token de seguimiento</label>
  <input id="token" name="token" class="mono" autocomplete="off" required
         placeholder="Pega aqui tu token">
  <button type="submit">Consultar</button>
 </form>
</div>
<div class="card"><h2>Retirar consentimiento</h2>
 <p class="dim">Esto borra tu UID y tus datos de la solicitud.</p>
 <form method="post" action="/portal/retirar"
       onsubmit="return confirm('¿Seguro que quieres retirar el consentimiento y borrar tus datos? Esta accion no se puede deshacer.');">
  <label for="token2">Token de seguimiento</label>
  <input id="token2" name="token" class="mono" autocomplete="off" required>
  <button type="submit" class="danger">Retirar y borrar mis datos</button>
 </form>
</div>
<div class="card"><a href="/portal">Volver al inicio</a></div>
</div></body></html>"""
    )


def privacy_page(
    *,
    controller_name: str,
    controller_contact: str,
    provider_available: bool,
) -> str:
    """Public privacy page. Explains, in plain Spanish, what is stored and why.

    Honesty rules applied here: it never invents a legal identity, never claims a
    delivery the system cannot make, and shows an explicit placeholder while the
    controller's details are missing.
    """
    if controller_name and controller_contact:
        controller = (
            f"<p><strong>Responsable del tratamiento:</strong> {esc(controller_name)}"
            f"<br><strong>Contacto:</strong> {esc(controller_contact)}</p>"
        )
    else:
        # Never invent identity or contact. Make the gap explicit and block beta.
        controller = (
            '<div class="note bad"><strong>Informacion del responsable pendiente.</strong> '
            "El operador del servicio todavia no ha completado el nombre y el contacto "
            "del responsable del tratamiento. Mientras falten, esta pagina no puede "
            "considerarse completa y <strong>la beta publica queda bloqueada</strong>.</div>"
        )

    if provider_available:
        delivery = (
            '<div class="note ok">Hay un proveedor autorizado y operativo.</div>'
        )
    else:
        delivery = (
            '<div class="note">Este sistema <strong>no ofrece entrega confirmada de '
            "likes</strong> mientras no exista una integracion autorizada. Hoy no hay "
            "ningun proveedor autorizado: puedes registrar y seguir tu solicitud en modo "
            "de prueba, pero no se enviara ningun like.</div>"
        )

    return (
        _HEAD.format(title="Privacidad - LIKES 999 GALAXY", style=_STYLE)
        + _header("Privacidad", links='<a href="/portal">Registrar solicitud</a>', test_notice=True)
        + '<div class="wrap">'
        + '<div class="card"><h1>Privacidad y tratamiento de datos</h1>'
        + delivery
        + controller
        + "</div>"
        + """
<div class="card">
 <h2>1. Que datos recopilamos</h2>
 <ul class="dim">
  <li><strong>Tu UID publico de Free Fire</strong> (obligatorio): es el identificador
  de jugador que tu mismo escribes. Nunca pedimos tu contrasena ni un codigo de
  acceso, y no los almacenamos.</li>
  <li><strong>La region que declaras</strong> (obligatorio): la eliges tu de una lista.
  Es lo que dices, no una region verificada.</li>
  <li><strong>La fecha y hora del intento</strong> (obligatorio, automatico): para
  ordenar y auditar la solicitud.</li>
  <li><strong>La direccion IP del intento</strong> (obligatorio, automatico): solo
  para aplicar limites de abuso. Se borra al retirar el consentimiento.</li>
  <li><strong>El estado y los resultados medidos</strong> de la solicitud, si existen
  (obligatorio, automatico): para que puedas comprobar que se hizo y que no se
  inventan cantidades.</li>
 </ul>
 <p class="dim">No recopilamos contrasenas, cookies de terceros, datos de pago ni
 datos de salud. No usamos tus datos para publicidad.</p>
</div>
<div class="card">
 <h2>2. Para que se usa cada dato</h2>
 <ul class="dim">
  <li><strong>UID y region</strong>: identificar y mostrar el estado de tu solicitud.</li>
  <li><strong>Fecha</strong>: ordenar, auditar y aplicar la retencion.</li>
  <li><strong>IP</strong>: unicamente limitar abuso (frecuencia de peticiones).</li>
  <li><strong>Estado y resultados</strong>: que puedas comprobar el resultado real.</li>
 </ul>
</div>
<div class="card">
 <h2>3. Datos obligatorios y opcionales</h2>
 <p class="dim">Para registrar una solicitud son obligatorios el UID, la region y el
 consentimiento. La IP y la fecha se registran automaticamente. No hay campos
 opcionales que afecten a la privacidad: no pedimos nada mas.</p>
</div>
<div class="card">
 <h2>4. El token y el acceso privado</h2>
 <p class="dim">Al registrar tu solicitud recibes un <strong>token de seguimiento</strong>.
 Es un valor aleatorio que se muestra <strong>una sola vez</strong>. En la base de datos
 solo se guarda su <strong>hash</strong> (no el token), asi que nadie puede leerlo de
 alli. El token es la unica forma de consultar tu solicitud o retirar tu
 consentimiento: <strong>no se puede consultar por UID</strong>, porque eso permitiria
 ver el historial de otras personas. Guarda el token y no lo compartas.</p>
</div>
<div class="card">
 <h2>5. Que ocurre al retirar el consentimiento</h2>
 <p class="dim">Si retiras el consentimiento con tu token, el sistema
 <strong>borra inmediatamente</strong> tu UID, tu region, tu IP y los resultados de
 todas las tablas donde aparezcan (no solo de la ficha del portal). El token deja de
 funcionar al instante. Se conserva, sin ningun dato personal, un registro residual
 de auditoria durante un plazo limitado, tras el cual se elimina por completo. La
 retirada no se puede deshacer.</p>
</div>
<div class="card">
 <h2>6. Cuanto tiempo se conservan los datos</h2>
 <table>
  <tr><th>Categoria</th><td><strong>Plazo</strong></td></tr>
  <tr><th>Datos personales tras retirar el consentimiento</th>
      <td>Se borran al instante. El registro residual (sin datos personales) se
      elimina pasado el plazo de retencion.</td></tr>
  <tr><th>Solicitudes que no retiras</th>
      <td>Se eliminan pasado el plazo de retencion configurado (por defecto, 30 dias).</td></tr>
  <tr><th>Registro interno de solicitudes</th>
      <td>Se elimina pasado su plazo de retencion (por defecto, 30 dias).</td></tr>
  <tr><th>Lecturas de contador</th>
      <td>Se eliminan pasado su plazo de retencion (por defecto, 30 dias).</td></tr>
 </table>
 <p class="dim">Los plazos concretos dependen de la configuracion del operador. La
 eliminacion se realiza mediante un proceso de purga que el operador puede lanzar
 manualmente o programar en su propio servidor. <strong>Este servicio no afirma que
 dicha programacion este activa</strong>: mientras no lo este, el operador ejecuta la
 purga a mano. En ningun caso la purga elimina datos antes de que venza su plazo.</p>
</div>
<div class="card">
 <h2>7. Que puede y que no puede hacer la plataforma hoy</h2>
 <ul class="dim">
  <li><strong>Puede</strong>: registrar tu solicitud con tu consentimiento, darte un
  token, mostrarte su estado y borrar tus datos cuando lo pidas.</li>
  <li><strong>No puede</strong>: entregar likes confirmados. No hay proveedor
  autorizado. Nunca mostramos una cantidad estimada como si fuera una entrega.</li>
  <li><strong>No puede</strong> consultar tu historial por UID ni ver las solicitudes
  de otras personas.</li>
 </ul>
</div>
<div class="card">
 <h2>8. Como solicitar informacion, retirada o eliminacion</h2>
 <p class="dim">Para retirar tu consentimiento y borrar tus datos, usa
 <a href="/portal/consulta">la pagina de consulta</a> con tu token: la retirada es
 inmediata. Para cualquier otra solicitud de acceso, rectificacion o supresion,
 usa el contacto del responsable indicado arriba. Mientras ese contacto no este
 completado, no hay un canal definido y la beta publica permanece bloqueada.</p>
</div>
<div class="card">
 <h2>9. Informacion pendiente del responsable</h2>
 <p class="dim">El responsable del tratamiento y su contacto deben ser completados
 y revisados por el operador antes de cualquier uso publico. Esta pagina no inventa
 esa informacion ni afirma cumplimiento normativo.</p>
</div>
<div class="card"><a href="/portal">Volver al inicio</a></div>
</div></body></html>"""
    )


def portal_rejection(message: str = "", message_kind: str = "bad") -> str:
    """A rejected submission: explain why, and never hand out a token.

    A rejected request was not accepted, so there is nothing to track. Showing a
    tracking token here would imply a queued request that does not exist.
    """
    reason = message or "No se pudo registrar la solicitud. Intentalo de nuevo mas tarde."
    return (
        _HEAD.format(title="Solicitud no aceptada", style=_STYLE)
        + _header("Solicitud no aceptada", test_notice=True)
        + '<div class="wrap">'
        + '<div class="card"><h1>Solicitud no aceptada</h1>'
        + f'<div class="note {esc(message_kind)}"><strong>Tu solicitud no fue '
        "aceptada.</strong> " + esc(reason) + "</div>"
        + '<p class="dim">No se ha creado ninguna solicitud y no se ha emitido '
        "ningun token de seguimiento, porque la peticion no fue aceptada.</p></div>"
        + '<div class="card"><a href="/portal">Volver al formulario</a></div>'
        + "</div></body></html>"
    )


# --------------------------------------------------------------------------- #
# Admin panel
# --------------------------------------------------------------------------- #
def admin_login(message: str = "", message_kind: str = "") -> str:
    notice = f'<div class="note {esc(message_kind)}">{esc(message)}</div>' if message else ""
    return (
        _HEAD.format(title="Acceso administrativo", style=_STYLE)
        + _header("Acceso administrativo")
        + '<div class="wrap" style="max-width:420px">'
        + notice
        + """
<div class="card">
 <h1>Iniciar sesion</h1>
 <form method="post" action="/admin/login">
  <label for="u">Usuario</label>
  <input id="u" name="username" autocomplete="username" required>
  <label for="p">Contrasena</label>
  <input id="p" name="password" type="password"
         autocomplete="current-password" required>
  <button type="submit">Entrar</button>
 </form>
 <p class="dim" style="margin-top:12px">El acceso queda registrado. No hay
 credenciales por defecto.</p>
</div></div></body></html>"""
    )


def _admin_header(user: str, csrf: str, active: str) -> str:
    def link(href: str, label: str, key: str) -> str:
        style = "color:var(--accent);font-weight:700" if key == active else ""
        return f'<a href="{esc(href)}" style="{style}">{esc(label)}</a>'

    links = (
        '<div class="row" style="gap:14px;flex:1 1 auto;align-items:center;min-width:0">'
        + link("/admin", "Resumen", "resumen")
        + link("/admin/participantes", "Participantes", "participantes")
        + link("/admin/solicitudes", "Solicitudes", "solicitudes")
        + f'<span class="dim">{esc(user)}</span>'
        + f'<form method="post" action="/admin/logout" style="margin:0">'
        + f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        + '<button type="submit" class="ghost" style="margin:0;padding:6px 12px">'
        "Salir</button></form></div>"
    )
    return _header("Panel de administracion", links=links)


def admin_dashboard(
    *,
    user: str,
    csrf: str,
    metrics: dict,
    follower_stats: dict,
    provider: str,
    dry_run: bool,
) -> str:
    mode = "SIMULACION (dry-run)" if dry_run else "ENVIO REAL HABILITADO"
    mode_class = "no_disponible" if dry_run else "error"
    cards = "".join(
        f'<div class="stat"><b>{esc(value)}</b><span>{esc(label)}</span></div>'
        for label, value in [
            ("Solicitudes", metrics.get("total_requests", 0)),
            ("Confirmadas", metrics.get("confirmed_requests", 0)),
            ("Sin confirmar", metrics.get("unconfirmed_requests", 0)),
            ("Rechazadas", metrics.get("rejected_requests", 0)),
            ("Fallidas", metrics.get("failed_requests", 0)),
            ("Inciertas", metrics.get("uncertain_requests", 0)),
            ("Likes confirmados", metrics.get("confirmed_likes_total", 0)),
        ]
    )
    follower_cards = "".join(
        f'<div class="stat"><b>{esc(value)}</b><span>{esc(label)}</span></div>'
        for label, value in [
            ("Participantes activos", follower_stats.get("active", 0)),
            ("En pausa", follower_stats.get("paused", 0)),
            ("Retirados", follower_stats.get("deleted", 0)),
        ]
    )
    return (
        _HEAD.format(title="Panel", style=_STYLE)
        + _admin_header(user, csrf, "resumen")
        + '<div class="wrap">'
        + f'<div class="note">Modo: <b>{esc(mode)}</b>. Proveedor activo: '
        + f"<b>{esc(provider)}</b>. Ninguna cifra se muestra como entrega "
        "confirmada sin evidencia de contador antes/despues.</div>"
        + f'<div class="card"><h2>Solicitudes de likes</h2><div class="grid">{cards}</div></div>'
        + f'<div class="card"><h2>Participantes</h2><div class="grid">{follower_cards}</div></div>'
        + '<div class="card"><h2>Retencion</h2><p class="dim">Los registros con '
        "consentimiento retirado se purgan pasado el plazo configurado. La purga "
        "se ejecuta con <span class='mono'>POST /api/followers/purge</span> "
        "(rol admin) o mediante el planificador documentado.</p></div>"
        + "</div></body></html>"
    )


def admin_participants(
    *,
    user: str,
    csrf: str,
    items: list[dict],
    total: int,
    page: int,
    pages: int,
    page_size: int,
    filters: dict,
    allowed_regions: list[str],
    error: str = "",
) -> str:
    region_opts = "".join(
        f'<option value="{esc(r)}"'
        + (" selected" if filters.get("region") == r else "")
        + f">{esc(r)}</option>"
        for r in allowed_regions
    )
    state_opts = "".join(
        f'<option value="{esc(s)}"'
        + (" selected" if filters.get("state") == s else "")
        + f">{esc(s)}</option>"
        for s in ("", "active", "paused")
    )
    notice = f'<div class="note bad">{esc(error)}</div>' if error else ""

    if items:
        rows = "".join(
            "<tr>"
            f"<td>{esc(i['id'])}</td>"
            f"<td class='mono'>{esc(shorten_uid(i['uid']))}</td>"
            f"<td>{esc(i['declared_region'])}</td>"
            f"<td><span class='badge {esc(i['state'])}'>{esc(i['state'])}</span></td>"
            f"<td>{esc(i['validation_state'])}</td>"
            f"<td class='right'><a href='/admin/participantes/{esc(i['id'])}'>Ver</a></td>"
            "</tr>"
            for i in items
        )
        table = (
            "<table><thead><tr><th>ID</th><th>UID</th><th>Region</th><th>Estado</th>"
            "<th>Validacion</th><th></th></tr></thead><tbody>" + rows + "</tbody></table>"
        )
    else:
        table = '<div class="empty">No hay participantes que coincidan con los filtros.</div>'

    def pager_link(target: int) -> str:
        return (
            f"?page={target}&page_size={page_size}"
            f"&state={esc(filters.get('state',''))}"
            f"&region={esc(filters.get('region',''))}"
            f"&uid={esc(filters.get('uid',''))}"
        )

    prev_link = (
        f'<a href="{pager_link(page-1)}">Anterior</a>' if page > 1 else "<span>Anterior</span>"
    )
    next_link = (
        f'<a href="{pager_link(page+1)}">Siguiente</a>'
        if page < pages
        else "<span>Siguiente</span>"
    )

    return (
        _HEAD.format(title="Participantes", style=_STYLE)
        + _admin_header(user, csrf, "participantes")
        + '<div class="wrap">'
        + notice
        + '<div class="card"><h1>Participantes</h1>'
        + '<p class="dim">La busqueda por UID exige coincidencia completa para '
        "evitar enumeraciones. Los UID se muestran parcialmente en la lista.</p>"
        + '<form method="get" action="/admin/participantes"><div class="row">'
        + '<div><label for="uid">UID (completo)</label>'
        + f'<input id="uid" name="uid" class="mono" inputmode="numeric" '
        + f'value="{esc(filters.get("uid",""))}" placeholder="123456789"></div>'
        + '<div><label for="region">Region</label><select id="region" name="region">'
        + f'<option value="">Todas</option>{region_opts}</select></div>'
        + '<div><label for="state">Estado</label><select id="state" name="state">'
        + f'<option value="">Todos</option>{state_opts}</select></div>'
        + '<div style="flex:0 0 auto;align-self:end"><button type="submit">'
        + "Buscar</button></div>"
        + "</div></form></div>"
        + f'<div class="card">{table}'
        + f'<div class="pager"><div>{prev_link}</div>'
        + f'<div class="dim">Pagina {esc(page)} de {esc(max(1, pages))} '
        + f"&middot; {esc(total)} registros</div><div>{next_link}</div></div></div>"
        + "</div></body></html>"
    )


def admin_participant_detail(
    *,
    user: str,
    csrf: str,
    follower: dict,
    events: list[dict],
    error: str = "",
    message: str = "",
) -> str:
    notice = f'<div class="note bad">{esc(error)}</div>' if error else ""
    if message:
        notice += f'<div class="note ok">{esc(message)}</div>'
    rows = "".join(
        "<tr>"
        f"<td>{esc(e['id'])}</td><td>{esc(e['kind'])}</td>"
        f"<td>{esc(e['detail'])}</td>"
        f"<td>{(esc(e['created_at']) or '')[:19]}</td>"
        "</tr>"
        for e in events
    ) or '<tr><td colspan="4" class="dim">Sin eventos.</td></tr>'
    disabled = "disabled" if follower["state"] == "deleted" else ""
    return (
        _HEAD.format(title="Participante", style=_STYLE)
        + _admin_header(user, csrf, "participantes")
        + '<div class="wrap">'
        + notice
        + '<div class="card"><h1>Participante #' + esc(follower["id"]) + "</h1>"
        + "<table>"
        + f"<tr><th>UID</th><td class='mono'>{esc(follower['uid']) or '(borrado)'}</td></tr>"
        + f"<tr><th>Region declarada</th><td>{esc(follower['declared_region'])}</td></tr>"
        + f"<tr><th>Region verificada</th><td>{esc(follower['verified_region']) or 'sin verificar'}</td></tr>"
        + f"<tr><th>Apodo</th><td>{esc(follower['nickname']) or '-'}</td></tr>"
        + f"<tr><th>Estado</th><td><span class='badge {esc(follower['state'])}'>"
        + f"{esc(follower['state'])}</span></td></tr>"
        + f"<tr><th>Validacion</th><td>{esc(follower['validation_state'])} "
        + f"<span class='dim'>{esc(follower['validation_detail'])}</span></td></tr>"
        + f"<tr><th>Consentimiento</th><td>{'si' if follower['consent_given'] else 'no'}"
        + f" <span class='dim'>{esc(follower['consent_at']) or ''}</span></td></tr>"
        + f"<tr><th>Ultimo contador observado</th><td>"
        + f"{esc(follower['last_likes']) if follower['last_likes'] is not None else 'no disponible'}"
        + f" <span class='dim'>{esc(follower['last_likes_source'])}</span></td></tr>"
        + "</table></div>"
        + '<div class="card"><h2>Acciones</h2><div class="row">'
        + f'<form method="post" action="/admin/participantes/{esc(follower["id"])}/validate" style="flex:1 1 200px">'
        + f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        + f'<button type="submit" {disabled}>Validar UID</button></form>'
        + f'<form method="post" action="/admin/participantes/{esc(follower["id"])}/state" style="flex:1 1 200px">'
        + f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        + f'<input type="hidden" name="state" value="'
        + ("paused" if follower["state"] == "active" else "active") + '">'
        + f'<button type="submit" class="ghost" {disabled}>'
        + ("Pausar" if follower["state"] == "active" else "Reactivar")
        + "</button></form></div>"
        + '<div class="row" style="margin-top:10px">'
        + f'<form method="post" action="/admin/participantes/{esc(follower["id"])}/revoke" style="flex:1 1 260px" '
        + "onsubmit=\"return confirm('¿Retirar el consentimiento y borrar los datos "
        + "de este participante? Esta accion no se puede deshacer.');\">"
        + f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        + f'<button type="submit" class="danger" {disabled}>Retirar consentimiento y borrar</button>'
        + "</form></div></div>"
        + '<div class="card"><h2>Historial</h2><table><thead><tr><th>ID</th>'
        + "<th>Tipo</th><th>Detalle</th><th>Fecha</th></tr></thead><tbody>"
        + rows
        + "</tbody></table></div>"
        + '<div class="card"><a href="/admin/participantes">Volver a la lista</a></div>'
        + "</div></body></html>"
    )


def admin_requests(
    *, user: str, csrf: str, items: list[dict], error: str = ""
) -> str:
    notice = f'<div class="note bad">{esc(error)}</div>' if error else ""
    if items:
        rows = "".join(
            "<tr>"
            f"<td>{esc(i['id'])}</td>"
            f"<td class='mono'>{esc(shorten_uid(i['uid']))}</td>"
            f"<td>{esc(i['region'])}</td>"
            f"<td><span class='badge {esc(i['status'])}'>{esc(i['status'])}</span></td>"
            f"<td>{esc(i['provider'])}</td>"
            f"<td class='right'>{'si' if i['is_confirmed'] else 'no'}</td>"
            "</tr>"
            for i in items
        )
        table = (
            "<table><thead><tr><th>ID</th><th>UID</th><th>Region</th><th>Estado</th>"
            "<th>Proveedor</th><th>Confirmado</th></tr></thead><tbody>"
            + rows
            + "</tbody></table>"
        )
    else:
        table = '<div class="empty">No hay solicitudes registradas.</div>'
    return (
        _HEAD.format(title="Solicitudes", style=_STYLE)
        + _admin_header(user, csrf, "solicitudes")
        + '<div class="wrap">' + notice
        + '<div class="card"><h1>Solicitudes recientes</h1>'
        + '<p class="dim">Un estado de exito del proveedor no se muestra como '
        "confirmado. Solo la verificacion independiente lo hace.</p>"
        + table + "</div></div></body></html>"
    )


def error_page(*, title: str, message: str, status: int,
               show_admin_link: bool = True, test_notice: bool = False) -> str:
    # The public/mobile server has no admin panel, so its error pages must not
    # advertise one. Admin callers keep the default link.
    links = (
        '<p><a href="/admin">Ir al panel</a> &middot; <a href="/portal">Portal</a></p>'
        if show_admin_link
        else '<p><a href="/portal">Volver al portal</a></p>'
    )
    return (
        _HEAD.format(title=title, style=_STYLE)
        + _header(f"Error {status}", test_notice=test_notice)
        + '<div class="wrap" style="max-width:520px"><div class="card">'
        + f"<h1>{esc(title)}</h1><p class='dim'>{esc(message)}</p>"
        + links
        + "</div></div></body></html>"
    )


def landing(*, provider_available: bool, allowed_regions: list[str]) -> str:
    """Public home page. Explains what the platform does *today*.

    It never promises a delivery: while no authorized provider exists, the page
    says so and offers only the tracking/registration flow that actually works.
    """
    regions = ", ".join(esc(r) for r in allowed_regions)
    if provider_available:
        availability = (
            '<div class="note ok">Hay un proveedor autorizado y operativo. '
            "Puedes registrar tu solicitud.</div>"
        )
    else:
        availability = (
            '<div class="note">Servicio no disponible para entregar likes: no hay '
            "ningun proveedor autorizado. Puedes registrar y seguir tu solicitud en "
            "modo de prueba; no se enviara ningun like.</div>"
        )
    return (
        _HEAD.format(title="LIKES 999 GALAXY", style=_STYLE)
        + _header("Inicio", test_notice=True)
        + '<div class="wrap">'
        + '<div class="card"><h1>LIKES 999 GALAXY</h1>'
        + "<p class='dim'>Plataforma para <strong>registrar y seguir</strong> "
        "solicitudes de likes de Free Fire usando tu UID publico. No pedimos tu "
        "contrasena ni codigos de acceso.</p>"
        + availability
        + '<div class="row" style="margin-top:6px">'
        + '<a class="btn" href="/consulta">Descubrir un perfil</a>'
        + '<a class="btn sec" href="/portal">Registrar una solicitud</a>'
        + '<a class="btn sec" href="/portal/consulta">Consultar mi solicitud</a>'
        + '<a class="btn sec" href="/privacidad">Privacidad</a>'
        + "</div></div>"
        + '<div class="card"><h2>Como funciona</h2><ul class="dim">'
        + "<li><strong>1.</strong> Registras tu UID y tu region y aceptas el "
        "consentimiento.</li>"
        + "<li><strong>2.</strong> Recibes un token privado, la unica forma de "
        "consultar o retirar tu solicitud.</li>"
        + "<li><strong>3.</strong> Puedes consultar el estado real en cualquier "
        "momento. Nunca mostramos una entrega como confirmada sin evidencia de "
        "contador antes/despues.</li>"
        + "<li><strong>4.</strong> Puedes retirar el consentimiento y tus datos se "
        "borran.</li>"
        + "</ul></div>"
        + '<div class="card"><h2>Regiones disponibles</h2>'
        + f"<p class='dim'>{regions}</p></div>"
        + "</div></body></html>"
    )
