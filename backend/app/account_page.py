"""Cuentas de usuario, economia de creditos y envio gratuito (M86).

Tres superficies en un solo modulo:

* ``/cuenta``         — alta, acceso y panel del usuario (saldo, envio, historial).
* ``/cuenta/entrar``  — formulario de acceso.
* ``/cuenta/salir``   — cierre de sesion.

Reglas que la interfaz **no** puede saltarse
--------------------------------------------
* La moneda del header muestra el saldo real del usuario, no un numero
  decorativo: si no hay sesion no se pinta moneda.
* El temporizador del cooldown se calcula en el servidor (``data-until``). El
  navegador solo lo anima; no decide cuando se puede enviar.
* El modal de anuncios dice la verdad: +15 creditos por un video, sin prometer
  likes. El envio sigue siendo simulado mientras la puerta de despacho este
  cerrada, y la pagina lo repite donde importa.
"""

from __future__ import annotations

from . import chrome
from .ads import ad_unit_html
from .accounts import MIN_PASSWORD_LENGTH
from .config import settings
from .feed_page import verified_badge
from .html import esc
from .plans import PLANS


def _verified_mark(user: dict) -> str:
    """Insignia de cuenta oficial junto al saludo. Solo si ``is_verified`` es cierto."""
    if not user.get("is_verified"):
        return ""
    return ' <span class="gx-verified-inline">' + verified_badge(size=20) + "</span>"


def _notice(message: str, kind: str = "") -> str:
    return f'<div class="note {esc(kind)}">{esc(message)}</div>' if message else ""


def _auth_shell(
    *, title: str, body: str, nonce: str, user: dict | None = None
) -> str:
    return (
        chrome.head(f"GRIID.online — {title}")
        + chrome.header(active="cuenta", user=user)
        + body
        + chrome.footer()
        + "</body></html>"
    )


def _afield(
    *,
    field_id: str,
    name: str,
    label: str,
    icon: str,
    type_: str = "text",
    autocomplete: str = "",
    placeholder: str = "",
    extra: str = "",
) -> str:
    """Un campo del formulario de acceso: etiqueta, icono y entrada."""
    ac = f' autocomplete="{esc(autocomplete)}"' if autocomplete else ""
    return (
        f'<div class="afield"><label for="{esc(field_id)}">{esc(label)}</label>'
        f'<div class="ainput">{chrome.icon(icon)}'
        f'<input id="{esc(field_id)}" name="{esc(name)}" type="{esc(type_)}"{ac} '
        f'required placeholder="{esc(placeholder)}">{extra}</div></div>'
    )


def _peek_button() -> str:
    """Boton de "ver contrasena". Es un boton normal: sin JS no hace nada y el
    campo sigue funcionando, asi que no hay camino roto si el script no corre."""
    return (
        '<button type="button" class="apeek" data-peek aria-pressed="false" '
        'aria-label="Mostrar contrasena">'
        f'<span class="on">{chrome.icon("eye")}</span>'
        f'<span class="off">{chrome.icon("eyeoff")}</span></button>'
    )


#: Script del boton de "ver contrasena". Va con el nonce de la respuesta, como el
#: resto de scripts inline de la web.
_PEEK_JS = (
    "(function(){var b=document.querySelector('[data-peek]');if(!b)return;"
    "var i=document.getElementById('l_pass');if(!i)return;"
    "b.addEventListener('click',function(){var s=i.type==='password';"
    "i.type=s?'text':'password';b.classList.toggle('on',s);"
    "b.setAttribute('aria-pressed',s?'true':'false');"
    "b.setAttribute('aria-label',s?'Ocultar contrasena':'Mostrar contrasena');"
    "i.focus();});})();"
)


def _auth_script(nonce: str) -> str:
    return f'<script nonce="{esc(nonce)}">{_PEEK_JS}</script>' if nonce else ""


def register_page(*, csrf: str, message: str = "", message_kind: str = "") -> str:
    """Formulario de alta. Anuncia el bono de 20 creditos sin exagerarlo."""
    bonus = int(settings.welcome_bonus_credits)
    body = (
        '<div class="authwrap">'
        + _notice(message, message_kind)
        + '<div class="authcard">'
        '<div class="authhead">'
        f'<span class="authemblem" aria-hidden="true">{chrome.icon("spark")}</span>'
        "<h1>CREA TU CUENTA</h1>"
        f"<p>Recibe <b>{bonus} creditos de bienvenida</b> para tu primer envio. "
        "Sin tarjeta y sin letra pequeña.</p></div>"
        '<form class="authform" method="post" action="/cuenta/registro">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        + '<div class="afgrid">'
        + _afield(
            field_id="r_first",
            name="first_name",
            label="Nombre",
            icon="user",
            autocomplete="given-name",
            placeholder="Kevin",
        )
        + _afield(
            field_id="r_last",
            name="last_name",
            label="Apellidos",
            icon="user",
            autocomplete="family-name",
            placeholder="Marulanda",
        )
        + "</div>"
        + _afield(
            field_id="r_nick",
            name="display_name",
            label="Nombre que se vera en la pagina",
            icon="spark",
            autocomplete="nickname",
            placeholder="Tu apodo en GRIID",
        )
        + _afield(
            field_id="r_email",
            name="email",
            label="Email",
            icon="mail",
            type_="email",
            autocomplete="email",
            placeholder="tu@email.com",
        )
        + _afield(
            field_id="r_pass",
            name="password",
            label="Contrasena",
            icon="lock",
            type_="password",
            autocomplete="new-password",
            placeholder=f"Minimo {int(MIN_PASSWORD_LENGTH)} caracteres",
        )
        + _afield(
            field_id="r_ref",
            name="referral",
            label="Codigo de invitacion (opcional)",
            icon="gift",
            autocomplete="off",
            placeholder="Ej. 4F2A9C1B",
        )
        + '<button class="abtn" type="submit">Crear cuenta gratis</button>'
        "</form>"
        '<p class="afoot">¿Ya tienes cuenta? <a href="/cuenta/entrar">Entra aqui</a>.</p>'
        '<p class="atrust">'
        f'{chrome.icon("shield")}<span>Guardamos tu email y el hash de tu contrasena, '
        "nunca la contrasena en claro.</span></p>"
        "</div>"
        '<div class="aside">'
        '<div class="acard"><span class="ai" aria-hidden="true">'
        f'{chrome.icon("gift")}</span><span><b>{bonus} creditos al instante</b>'
        "<span>Se acreditan al crear la cuenta.</span></span></div>"
        '<div class="acard"><span class="ai" aria-hidden="true">'
        f'{chrome.icon("shieldstar")}</span><span><b>Envio simulado</b>'
        "<span>La entrega real sigue desactivada en esta version.</span></span></div>"
        "</div></div>"
    )
    return _auth_shell(title="Crear cuenta", body=body, nonce="")


def login_page(
    *,
    csrf: str,
    message: str = "",
    message_kind: str = "",
    nonce: str = "",
) -> str:
    """Formulario de acceso. El mensaje de error es generico a proposito."""
    body = (
        '<div class="authwrap">'
        + _notice(message, message_kind)
        + '<div class="authcard">'
        '<div class="authhead">'
        f'<span class="authemblem" aria-hidden="true">{chrome.icon("lock")}</span>'
        "<h1>ENTRA EN GRIID</h1>"
        "<p>Consulta tu saldo, gana creditos viendo un video y pide tu envio de "
        "likes.</p></div>"
        '<form class="authform" method="post" action="/cuenta/entrar">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        + _afield(
            field_id="l_email",
            name="email",
            label="Email",
            icon="mail",
            type_="email",
            autocomplete="email",
            placeholder="tu@email.com",
        )
        + _afield(
            field_id="l_pass",
            name="password",
            label="Contrasena",
            icon="lock",
            type_="password",
            autocomplete="current-password",
            placeholder="Tu contrasena",
            extra=_peek_button(),
        )
        + '<button class="abtn" type="submit">Entrar</button>'
        "</form>"
        '<p class="afoot">¿No tienes cuenta? <a href="/cuenta">Crea una gratis</a>.</p>'
        '<p class="atrust">'
        f'{chrome.icon("lock")}<span>Sesion privada: tus creditos y tu historial solo '
        "los ve tu cuenta.</span></p>"
        "</div></div>"
        + _auth_script(nonce)
    )
    return _auth_shell(title="Entrar", body=body, nonce=nonce)


def _send_panel(
    *, csrf: str, can_send: bool, reason: str, remaining: int, user: dict, nonce: str = ""
) -> str:
    """Formulario de envio, con el temporizador cuando el cooldown esta activo."""
    cost = int(settings.send_cost_credits)
    likes = int(settings.send_likes)
    sends = int(user.get("sends_today", 0))
    limit = int(settings.max_sends_per_day)

    if can_send:
        action = (
            '<button class="btn" type="submit">Enviar '
            f"{likes} likes por {cost} creditos</button>"
        )
        status = ""
    else:
        if reason == "cooldown_activo":
            action = (
                '<span class="btn off" role="button" aria-disabled="true">'
                "Espera al temporizador</span>"
            )
            # El anuncio vive en la espera: es el unico momento en que el
            # usuario esta parado y no compite con la accion principal. Se
            # renderiza solo si la red esta configurada; si no, no deja hueco.
            status = chrome.cooldown_timer(
                seconds=remaining, total=int(settings.send_cooldown_seconds)
            ) + ad_unit_html(nonce=nonce)
        elif reason == "limite_diario":
            action = (
                '<span class="btn off" role="button" aria-disabled="true">'
                "Limite diario alcanzado</span>"
            )
            status = (
                '<p class="dim small" style="margin-top:10px">Has usado tus '
                f"{limit} envios de hoy. Vuelve mañana: el contador se reinicia a "
                "medianoche UTC.</p>"
            )
        else:
            action = (
                '<span class="btn off" role="button" aria-disabled="true">'
                "Saldo insuficiente</span>"
            )
            status = (
                '<p class="dim small" style="margin-top:10px">Necesitas '
                f"<b>{cost} creditos</b> y tienes <b>{int(user.get('credits_balance', 0))}</b>. "
                "Gana mas con el boton de anuncios.</p>"
            )

    regions = "".join(
        f'<option value="{esc(r)}">{esc(r)}</option>'
        for r in settings.allowed_regions
    )
    return (
        '<div class="card potcard">'
        '<div class="galhead"><span class="potico">'
        + chrome.icon3d("bolt", tone="violet", size="lg")
        + "</span><h2>Potenciar cuenta</h2>"
        f'<span class="badge info">{likes} likes · {cost} creditos</span></div>'
        '<p class="dim small">Vamos a potenciar nuestra cuenta: sube de rango '
        "progresivamente mientras interactuas en la pagina. Escribe tu UID y el "
        "envio suma likes reales a tu perfil.</p>"
        '<p class="dim small">Cada envio cuesta '
        f"<b>{cost} creditos</b>, entrega <b>{likes} likes</b> y espera "
        f"<b>{int(settings.send_cooldown_seconds) // 3600} h</b> entre envios. "
        f"Tope de <b>{limit} envios al dia</b> "
        f"({limit * likes} likes/dia).</p>"
        f'<p class="dim2 small">Envios hoy: <b>{sends}/{limit}</b>.</p>'
        '<form method="post" action="/cuenta/envio">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<div class="field"><label for="s_uid">UID de Free Fire</label>'
        '<input id="s_uid" name="uid" inputmode="numeric" required '
        'placeholder="123456789"></div>'
        '<details class="potmore"><summary>Region (opcional)</summary>'
        '<div class="field" style="margin-top:10px">'
        '<label for="s_region">Region</label>'
        '<select id="s_region" name="region">'
        '<option value="">No la se / prefiero no decirla</option>'
        + regions
        + "</select>"
        '<span class="dim2 small">Si no la indicas, se guarda como "no declarada". '
        "Nunca la adivinamos.</span></div></details>"
        '<label style="display:flex;gap:8px;align-items:flex-start;margin-top:14px">'
        '<input type="checkbox" name="consent" value="true" required '
        'style="width:auto;margin-top:3px">'
        '<span class="dim small">Confirmo que tengo permiso para solicitar likes en '
        "este UID.</span></label>"
        '<label style="display:flex;gap:8px;align-items:flex-start;margin-top:10px">'
        '<input type="checkbox" name="publish" value="true" '
        'style="width:auto;margin-top:3px">'
        '<span class="dim small">Publicar este envio en el feed de la comunidad '
        "(se vera tu nombre, la region y el UID). Desmarcado, se queda solo en tu "
        "panel.</span></label>"
        f'<div style="margin-top:14px">{action}</div></form>'
        + status
        + "</div>"
    )


def _ad_modal() -> str:
    """Modal "Ganar Creditos Gratis". Cerrado por defecto; lo abre la moneda."""
    reward = int(settings.ad_reward_credits)
    cap = max(0, int(settings.ad_max_per_day))
    limit_note = (
        f"Puedes ver hasta {cap} anuncios al dia: el tope protege la economia y "
        "se renueva cada dia. Cada video se cobra una sola vez."
        if cap > 0
        else "Cada video se cobra una sola vez."
    )
    return (
        '<div class="ov" id="ov-credits" role="dialog" aria-modal="true" '
        'aria-labelledby="cr-title"><div class="card" style="max-width:420px">'
        '<div class="galhead"><h2 id="cr-title">Ganar creditos gratis</h2>'
        '<button class="btn sec" type="button" id="cr-close" aria-label="Cerrar">'
        "Cerrar</button></div>"
        '<p class="sub">Tus Creditos Gratis te esperan: mira un video rapido de '
        f"20s y suma <b>+{reward} creditos</b> a tu saldo.</p>"
        f'<p class="dim small">{limit_note}</p>'
        '<button class="btn" type="button" id="cr-watch" style="margin-top:12px">'
        f"Ver anuncio (+{reward})</button>"
        '<div class="adplay" id="cr-player" hidden>'
        '<div class="adframe" aria-hidden="true">'
        '<svg viewBox="0 0 24 24" width="34" height="34" fill="none" '
        'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
        'stroke-linejoin="round"><rect x="2.5" y="5" width="19" height="13" '
        'rx="2.5"/><path d="M9.5 9.5l5 2.5-5 2.5z"/><path d="M8 21h8"/></svg>'
        '<span class="adlabel">Anuncio simulado</span>'
        "</div>"
        '<div class="adrow"><span>Ganando recompensa</span>'
        '<span class="tval" id="cr-clock">00:20</span></div>'
        '<div class="bar"><i id="cr-bar" style="width:0%"></i></div>'
        "</div>"
        '<div id="cr-msg" class="dim small" style="margin-top:10px" '
        'role="status" aria-live="polite"></div>'
        "</div></div>"
    )


def _receipt(send: dict) -> str:
    """Cuadro premium con todos los datos del envio aceptado.

    Reune en un solo bloque dorado lo que el usuario necesita: UID, region,
    cantidad, costo, saldo restante y cooldown. Repite que el envio es simulado
    para que el recibo nunca se lea como una entrega real confirmada.
    """
    cost = int(send.get("cost", 0))
    balance = int(send.get("credits_balance", 0))
    cooldown_h = max(1, int(send.get("cooldown_seconds", 0)) // 3600)
    rows = (
        '<div class="payline"><span>UID</span>'
        f"<b>{esc(str(send.get('uid', '')))}</b></div>"
        '<div class="payline"><span>Region</span>'
        f"<b>{esc(str(send.get('region', '')) or 'sin region')}</b></div>"
        '<div class="payline"><span>Likes solicitados</span>'
        f"<b>{int(send.get('likes', 0))}</b></div>"
        '<div class="payline"><span>Creditos usados</span>'
        f"<b>-{cost}</b></div>"
        '<div class="payline"><span>Saldo restante</span>'
        f"<b>{balance}</b></div>"
        '<div class="payline"><span>Envios hoy</span>'
        f"<b>{int(send.get('sends_today', 0))}/{int(send.get('max_sends_per_day', 0))}</b></div>"
        '<div class="payline"><span>Proximo envio</span>'
        f"<b>en {cooldown_h} h</b></div>"
    )
    return (
        '<div class="card receipt">'
        '<div class="galhead"><h2>Envio registrado</h2>'
        '<span class="badge ok">Simulado</span></div>'
        + rows
        + '<p class="honest">Orden <b>simulada</b>: el sistema registro la '
        "solicitud y aplico el cooldown, pero no se confirma ninguna entrega "
        "real de likes.</p></div>"
    )


def _ad_script(*, csrf: str) -> str:
    """Script del modal de anuncio recompensado (un unico bloque IIFE).

    Se emite junto a los otros dos scripts inline en un solo ``<script>``, asi
    que **cualquier** desbalance de parentesis invalida los tres. Mantenerlo en
    una funcion propia permite fijarlo con una prueba de balance.
    """
    token = csrf.replace("'", "\\'")
    return (
        "(function(){"
        "var ov=document.getElementById('ov-credits');"
        "var open=document.getElementById('open-credits');"
        "var close=document.getElementById('cr-close');"
        "var watch=document.getElementById('cr-watch');"
        "var msg=document.getElementById('cr-msg');"
        "if(open&&ov){open.addEventListener('click',function(){ov.classList.add('on');});}"
        "if(close&&ov){close.addEventListener('click',function(){ov.classList.remove('on');});}"
        "if(ov){ov.addEventListener('click',function(e){if(e.target===ov)ov.classList.remove('on');});}"
        "var player=document.getElementById('cr-player');"
        "var clock=document.getElementById('cr-clock');"
        "var bar=document.getElementById('cr-bar');"
        "var SECS=" + str(int(settings.ad_min_watch_seconds)) + ";"
        "function pad(n){return (n<10?'0':'')+n;}"
        "function runPlayer(done){"
        "if(player)player.hidden=false;"
        "var left=SECS;"
        "function draw(){"
        "if(clock)clock.textContent=pad(Math.floor(left/60))+':'+pad(left%60);"
        "if(bar)bar.style.width=Math.round((SECS-left)*100/SECS)+'%';}"
        "draw();"
        "var iv=setInterval(function(){left--;draw();"
        "if(left<=0){clearInterval(iv);done();}},1000);}"
        "if(watch){watch.addEventListener('click',function(){"
        "watch.disabled=true;if(msg)msg.textContent='Preparando el anuncio...';"
        "fetch('/cuenta/anuncio/iniciar',{method:'POST',"
        "headers:{'Content-Type':'application/json'},"
        "body:JSON.stringify({csrf_token:'" + token + "'})})"
        ".then(function(r){return r.json();})"
        ".then(function(d){if(!d.token){throw new Error(d.message||'error');}"
        "if(msg)msg.textContent='Anuncio en curso. No cierres esta ventana.';"
        "runPlayer(function(){"
        "fetch('/cuenta/anuncio/cobrar',{method:'POST',"
        "headers:{'Content-Type':'application/json'},"
        "body:JSON.stringify({csrf_token:'" + token + "',token:d.token})})"
        ".then(function(r){return r.json();})"
        ".then(function(c){if(c.ok){"
        "if(msg)msg.textContent='\\u00a1+'+c.credits+' cr\\u00e9ditos a\\u00f1adidos con \\u00e9xito! Saldo: '+c.balance;"
        "if(player)player.classList.add('done');"
        "setTimeout(function(){location.reload();},1400);}"
        "else{if(msg)msg.textContent=c.message||'No se pudo cobrar.';"
        "watch.disabled=false;if(player)player.hidden=true;}})"
        ".catch(function(){if(msg)msg.textContent='No se pudo cobrar.';"
        "watch.disabled=false;if(player)player.hidden=true;});"
        "});})"
        ".catch(function(){if(msg)msg.textContent='No se pudo iniciar el anuncio.';watch.disabled=false;});"
        "});}"
        "})();"
    )


def _history_card(history: list[dict]) -> str:
    """Tabla de solicitudes del usuario (M95): fecha, cantidad, UID y estado.

    Una sola tabla, con el UID vinculado y el estado traducido al vocabulario
    publico. El estado incierto se pinta en ambar y nunca como exito: el panel
    no puede decir "entregado" cuando el motor no lo ha probado.
    """
    if history:
        rows = "".join(
            "<tr>"
            f"<td class='dim2 small'>{esc(h.get('created_at') or '')}</td>"
            f"<td class='n'>{int(h.get('amount') or 0)}</td>"
            f"<td><span class='mono'>{esc(h.get('uid') or '')}</span>"
            f"<span class='dim2 small'>{esc(h.get('region') or '')}</span></td>"
            f"<td class='n'>{'—' if h.get('cost') is None else int(h['cost'])}</td>"
            f"<td><span class='tag {esc(h.get('tone') or 'dim')}'>"
            f"{esc(h.get('status_text') or '')}</span></td>"
            "</tr>"
            for h in history
        )
    else:
        rows = (
            "<tr><td colspan='5' class='dim'>Todavia no has registrado ninguna "
            "solicitud. Cuando envies likes, aparecera aqui con su estado real."
            "</td></tr>"
        )
    return (
        '<div class="card"><h2>Historial de solicitudes</h2>'
        '<p class="dim small">Cada envio que registres, con su UID de Free Fire, la '
        "cantidad y el estado en que quedo. Un estado de exito del proveedor no es "
        "prueba de entrega: solo un contador verificado lo confirmaria.</p>"
        '<div style="overflow-x:auto"><table>'
        "<thead><tr><th>Fecha</th><th>Likes</th><th>UID / region</th>"
        "<th>Creditos</th><th>Estado</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></div></div>"
    )


def _referral_card(referral: dict | None, *, nonce: str) -> str:
    """Tarjeta del programa de referidos: codigo propio, invitados y ganado.

    El enlace se compone en el cliente (con ``location.origin``) para no fijar
    el dominio en el HTML: el mismo panel sirve en produccion y en local sin
    que el enlace apunte al host equivocado.
    """
    if not referral:
        return ""
    code = esc(str(referral.get("code") or ""))
    invited = int(referral.get("invited") or 0)
    earned = int(referral.get("earned") or 0)
    return (
        '<div class="card" id="referrals"><h2>Invita y gana</h2>'
        f'<p class="dim small">Comparte tu codigo. El invitado recibe '
        f"<b>{int(referrals_signup_bonus())} creditos</b> y tu ganas "
        f"<b>{int(referrals_commission())}</b> cuando hace su primera "
        "publicacion, reaccion o envio.</p>"
        '<div class="refcode">'
        f'<code id="ref-code">{code}</code>'
        '<button class="btn sec" type="button" id="ref-copy">Copiar enlace</button>'
        "</div>"
        '<p class="dim2 small" id="ref-note" role="status" aria-live="polite"></p>'
        '<div class="tiles">'
        f'<div class="tile"><div class="k">Invitados</div><div class="v count">{invited}</div></div>'
        f'<div class="tile"><div class="k">Creditos ganados</div><div class="v count gold">{earned}</div></div>'
        "</div>"
        f'<script nonce="{esc(nonce)}">(function(){{'
        "var b=document.getElementById('ref-copy');"
        "var n=document.getElementById('ref-note');"
        "if(!b)return;"
        "b.addEventListener('click',function(){"
        "var c=document.getElementById('ref-code').textContent;"
        "var link=location.origin+'/cuenta?ref='+c;"
        "if(navigator.clipboard&&navigator.clipboard.writeText){"
        "navigator.clipboard.writeText(link).then(function(){if(n)n.textContent='Enlace copiado.';},"
        "function(){if(n)n.textContent=link;});}else if(n){n.textContent=link;}"
        "});})();</script></div>"
    )


def referrals_signup_bonus() -> int:
    from . import referrals as _r

    return _r.SIGNUP_BONUS


def referrals_commission() -> int:
    from . import referrals as _r

    return _r.REFERRER_COMMISSION


def account_page(
    *,
    nonce: str,
    csrf: str,
    user: dict,
    can_send: bool,
    reason: str,
    remaining: int,
    ledger: list[dict],
    message: str = "",
    message_kind: str = "",
    last_send: dict | None = None,
    history: list[dict] | None = None,
    notifications: list[dict] | None = None,
    unread: int = 0,
    referral: dict | None = None,
) -> str:
    """Panel del usuario: saldo, anuncios, envio e historial de creditos."""
    rows = ""
    for entry in ledger:
        amount = int(entry.get("amount", 0))
        cls = "ok" if amount >= 0 else "warn"
        sign = "+" if amount >= 0 else ""
        rows += (
            "<tr>"
            f"<td>{esc(entry.get('reason', ''))}</td>"
            f"<td class='n {cls}'>{sign}{amount}</td>"
            f"<td class='n'>{esc(entry.get('balance_after', 0))}</td>"
            f"<td class='dim2 small'>{esc(entry.get('created_at', ''))}</td>"
            "</tr>"
        )
    if not rows:
        rows = "<tr><td colspan='4' class='dim'>Sin movimientos todavia.</td></tr>"

    send_block = ""
    if last_send and last_send.get("accepted"):
        send_block = _receipt(last_send)

    balance = int(user.get("credits_balance", 0))
    body = (
        '<section class="hero" style="padding-top:18px">'
        '<div class="kicker">Mi cuenta</div>'
        '<h1 class="title" style="font-size:30px">HOLA, <em>'
        + esc(str(user.get("email", "")).split("@")[0].upper())
        + "</em>"
        + (_verified_mark(user) if user.get("is_verified") else "")
        + "</h1>"
        f'<p class="sub">Saldo actual: <b>{balance} creditos</b>. '
        f"Saldo suficiente para {balance // max(1, int(settings.send_cost_credits))} "
        "envios.</p></section>"
        + _notice(message, message_kind)
        + send_block
        + '<div class="card"><div class="galhead"><h2>Mi perfil</h2>'
        '<a class="btn sec sm" href="/cuenta/perfil">Abrir perfil</a></div>'
        '<p class="dim small">Tu avatar, tu nivel GRIID, tu plan y los datos de la '
        "cuenta, en una sola pantalla.</p></div>"
        + '<div class="card">'
        + chrome.banner_art("cuenta")
        + '<div class="galhead"><h2>Creditos</h2>'
        + chrome.coin_html(balance)
        + "</div>"
        '<p class="dim small">Gana creditos viendo anuncios y usalos en tus envios de '
        "likes.</p>"
        '<button class="btn" type="button" id="open-credits" style="margin-top:8px">'
        "Ganar creditos gratis</button></div>"
        + _send_panel(csrf=csrf, can_send=can_send, reason=reason, remaining=remaining, user=user, nonce=nonce)
        + _history_card(history or [])
        + '<div class="card"><h2>Historial de creditos</h2>'
        '<div style="overflow-x:auto"><table>'
        "<thead><tr><th>Motivo</th><th>Creditos</th><th>Saldo</th><th>Fecha</th>"
        "</tr></thead>"
        f"<tbody>{rows}</tbody></table></div></div>"
        + _referral_card(referral, nonce=nonce)
        + '<div class="card"><h2>Planes VIP</h2>'
        '<p class="dim small">Los planes suman cuota y ventajas sobre la cuenta '
        "gratuita.</p>"
        '<div class="grid">'
        + "".join(
            f'<div class="apicard"><h3>{esc(p.name)}</h3>'
            f'<p class="dim small">{esc(p.tagline)}</p>'
            f'<div class="price">${p.price_usd}<span class="dim2 small">/mes</span></div>'
            f'<p class="dim2 small">{p.likes_per_day} likes/dia</p>'
            '<a class="btn sec" href="/planes">Ver planes</a></div>'
            for p in PLANS
        )
        + "</div></div>"
        '<form method="post" action="/cuenta/salir" style="margin-top:8px">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<button class="btn sec" type="submit">Cerrar sesion</button></form>'
    )

    scripts = (
        chrome.code_tabs_script()
        + chrome.cooldown_timer_script()
        + _ad_script(csrf=csrf)
    )

    return (
        chrome.head("GRIID.online — Mi cuenta")
        + chrome.header(
            active="cuenta", credits=balance, user=user,
            notifications=notifications, unread=unread,
        )
        + '<div class="wrap" style="max-width:640px">'
        + body
        + "</div>"
        + _ad_modal()
        + chrome.footer()
        + f'<script nonce="{esc(nonce)}">{scripts}</script></body></html>'
    )


__all__ = ["account_page", "login_page", "register_page"]
