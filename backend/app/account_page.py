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

import secrets

from . import chrome
from .ads import ad_unit_html
from .accounts import MIN_PASSWORD_LENGTH
from .config import settings
from .feed_page import verified_badge
from .html import esc
from .plans import current_plans


def _verified_mark(user: dict) -> str:
    """Insignia de cuenta oficial junto al saludo. Solo si ``is_verified`` es cierto."""
    if not user.get("is_verified"):
        return ""
    return ' <span class="gx-verified-inline">' + verified_badge(size=24) + "</span>"


def _notice(message: str, kind: str = "") -> str:
    return f'<div class="note {esc(kind)}">{esc(message)}</div>' if message else ""


def _auth_shell(
    *, title: str, body: str, nonce: str, user: dict | None = None
) -> str:
    return (
        chrome.head(f"GRIID.online — {title}", body_attrs=' data-noir="cuenta"')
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
    required: bool = True,
) -> str:
    """Un campo del formulario de acceso: etiqueta, icono y entrada."""
    ac = f' autocomplete="{esc(autocomplete)}"' if autocomplete else ""
    req = " required" if required else ""
    return (
        f'<div class="afield"><label for="{esc(field_id)}">{esc(label)}</label>'
        f'<div class="ainput">{chrome.icon(icon)}'
        f'<input id="{esc(field_id)}" name="{esc(name)}" type="{esc(type_)}"{ac}'
        f'{req} placeholder="{esc(placeholder)}">{extra}</div></div>'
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
#: resto de scripts inline de la web. Cada boton gobierna el campo que tiene al
#: lado, asi que el mismo script sirve para el alta y para el acceso.
_PEEK_JS = (
    "(function(){var bs=document.querySelectorAll('[data-peek]');"
    "for(var k=0;k<bs.length;k++){(function(b){"
    "var box=b.parentNode;var i=box&&box.querySelector('input');if(!i)return;"
    "b.addEventListener('click',function(){var s=i.type==='password';"
    "i.type=s?'text':'password';b.classList.toggle('on',s);"
    "b.setAttribute('aria-pressed',s?'true':'false');"
    "b.setAttribute('aria-label',s?'Ocultar contrasena':'Mostrar contrasena');"
    "i.focus();});})(bs[k]);}})();"
)


def _auth_script(nonce: str, *, extra: str = "") -> str:
    if not nonce:
        return ""
    return f'<script nonce="{esc(nonce)}">{_PEEK_JS}{extra}</script>'


def _google_button(*, next_path: str = "/cuenta") -> str:
    """Boton de "Continuar con Google", solo si el flujo esta configurado.

    Se pinta unicamente cuando el operador ha cargado las dos mitades de la
    credencial (``google_oauth_enabled``): un boton que llevaria a un callejon
    sin salida es peor que no ofrecerlo. El icono va en linea, asi que la CSP
    no se relaja en nada: no hay script de terceros ni peticion externa.
    """
    if not settings.google_oauth_enabled:
        return ""
    logo = (
        '<svg viewBox="0 0 48 48" aria-hidden="true">'
        '<path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9 3.6l6.7-6.7C35.6 2.6 30.2.5 24 .5 '
        '14.8.5 6.9 5.8 3 13.4l7.8 6.1C12.7 13.6 17.9 9.5 24 9.5Z"/>'
        '<path fill="#4285F4" d="M46.5 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.7c-.6 3-2.3 5.6-4.8 7.3'
        'l7.6 5.9c4.4-4.1 7-10.2 7-17.7Z"/>'
        '<path fill="#FBBC05" d="M10.8 28.5a14.5 14.5 0 0 1 0-9.2l-7.8-6.1a24 24 0 0 0 0 21.4l7.8-6.1Z"/>'
        '<path fill="#34A853" d="M24 47.5c6.2 0 11.5-2 15.3-5.6l-7.6-5.9c-2.1 1.4-4.8 2.3-7.7 2.3'
        '-6.1 0-11.3-4.1-13.2-9.7l-7.8 6.1C6.9 42.2 14.8 47.5 24 47.5Z"/>'
        "</svg>"
    )
    return (
        f'<a class="gbtn" href="/cuenta/google?next={esc(next_path)}" '
        'rel="nofollow">'
        + logo
        + "<span>Continuar con Google</span></a>"
    )


def _passreq() -> str:
    """Requisitos de la contrasena, con su comprobacion en el cliente.

    Cada linea se marca con ``:valid`` sobre el campo: es CSS puro, asi que
    funciona bajo la CSP mas estricta. Si el script no corre, la lista queda
    informativa y el servidor sigue siendo quien valida de verdad.
    """
    rows = (
        ("min", f"Minimo {int(MIN_PASSWORD_LENGTH)} caracteres", "8"),
        ("num", "Un numero", "0-9"),
        ("up", "Una mayuscula", "A-Z"),
    )
    items = "".join(
        f'<span data-pre="{esc(key)}" data-re="{esc(pattern)}">'
        f'{chrome.icon("check")}<span>{esc(label)}</span></span>'
        for key, label, pattern in rows
    )
    return f'<div class="apassreq" aria-hidden="true">{items}</div>'


def _passreq_js() -> str:
    """Marca cada requisito segun lo que lleva escrito la contrasena.

    El patron sale del propio ``data-re`` de cada linea, para que la lista y su
    comprobacion sean la misma fuente. No valida nada por si mismo: el servidor
    vuelve a comprobarlo y es el unico que decide.
    """
    return (
        "(function(){var f=document.getElementById('r_pass');if(!f)return;"
        "var rs=document.querySelectorAll('[data-pre]');"
        "function chk(){var v=f.value||'';for(var i=0;i<rs.length;i++){"
        "var r=rs[i],k=r.getAttribute('data-pre'),ok=false;"
        "if(k==='min'){ok=v.length>=" + str(int(MIN_PASSWORD_LENGTH)) + "}"
        "else{ok=new RegExp('['+r.getAttribute('data-re')+']').test(v)}"
        "r.classList.toggle('ok',ok)}}"
        "f.addEventListener('input',chk);chk();})();"
    )


def register_page(
    *,
    csrf: str,
    message: str = "",
    message_kind: str = "",
    nonce: str = "",
) -> str:
    """Formulario de alta, con el bono real y los requisitos a la vista.

    La chapa del bono sale de la configuracion (``welcome_bonus_credits``), no de
    un numero escrito a mano en la vista: si el operador lo cambia, la promesa
    cambia con el. Los requisitos de la contrasena se muestran antes de enviar y
    el servidor los vuelve a comprobar: la interfaz informa, no decide.
    """
    bonus = int(settings.welcome_bonus_credits)
    google = _google_button(next_path="/cuenta")
    body = (
        '<div class="authwrap">'
        + _notice(message, message_kind)
        + '<div class="authcard">'
        '<div class="authhero">'
        f'<span class="authbadge"><span class="ai" aria-hidden="true">{chrome.icon("gift")}</span>'
        f"{bonus} creditos de bienvenida</span>"
        "<h1>Crea tu cuenta en GRIID</h1>"
        "<p>Guarda tu progreso, gana creditos y pide tus envios desde un solo "
        "panel. Gratis y sin tarjeta.</p>"
        "</div>"
        + (f'<div class="aoauth">{google}</div>' if google else "")
        + ('<div class="authsep"><span>o con tu email</span></div>' if google else "")
        + '<form class="authform" method="post" action="/cuenta/registro">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<div class="authgrid">'
        + _afield(
            field_id="r_nick",
            name="display_name",
            label="Nick de jugador",
            icon="user",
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
        + "</div>"
        + _afield(
            field_id="r_pass",
            name="password",
            label="Contrasena",
            icon="lock",
            type_="password",
            autocomplete="new-password",
            placeholder=f"Minimo {int(MIN_PASSWORD_LENGTH)} caracteres",
            extra=_peek_button(),
        )
        + _passreq()
        + _afield(
            field_id="r_ref",
            name="referral",
            label="Codigo de invitacion (opcional)",
            icon="gift",
            autocomplete="off",
            placeholder="Dejalo vacio si no tienes",
            required=False,
        )
        + '<label class="acheck" for="r_terms">'
        '<input id="r_terms" name="terms" type="checkbox" value="si" required>'
        "<span>Acepto los <a href=\"/terminos\" target=\"_blank\" rel=\"noopener\">"
        "terminos del servicio</a> y he leido la "
        '<a href="/privacidad" target="_blank" rel="noopener">politica de privacidad</a>.'
        "</span></label>"
        '<button class="abtn" type="submit">'
        f'{chrome.icon("spark")}<span>Crear mi cuenta gratis</span></button>'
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
    return _auth_shell(title="Crear cuenta", body=body, nonce=nonce) + _auth_script(
        nonce, extra=_passreq_js()
    )


def login_page(
    *,
    csrf: str,
    message: str = "",
    message_kind: str = "",
    nonce: str = "",
) -> str:
    """Formulario de acceso. El mensaje de error es generico a proposito."""
    google = _google_button(next_path="/cuenta")
    body = (
        '<div class="authwrap">'
        + _notice(message, message_kind)
        + '<div class="authcard">'
        '<div class="authhero">'
        f'<span class="authemblem" aria-hidden="true">{chrome.icon("lock")}</span>'
        "<h1>Entra en GRIID</h1>"
        "<p>Consulta tu saldo, gana creditos y pide tu envio de likes desde tu "
        "panel.</p>"
        "</div>"
        + (f'<div class="aoauth">{google}</div>' if google else "")
        + ('<div class="authsep"><span>o con tu email</span></div>' if google else "")
        + '<form class="authform" method="post" action="/cuenta/entrar">'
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
        + '<button class="abtn" type="submit">'
        f'{chrome.icon("logout")}<span>Entrar</span></button>'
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
    *,
    csrf: str,
    can_send: bool,
    reason: str,
    remaining: int,
    user: dict,
    nonce: str = "",
    idempotency_key: str = "",
) -> str:
    """Formulario de envio, con el temporizador cuando el cooldown esta activo."""
    cost = int(settings.send_cost_credits)
    likes = int(settings.send_likes)
    sends = int(user.get("sends_today", 0))
    limit = int(settings.max_sends_per_day)
    delivery_ready, delivery_why = _delivery_gate()

    if not delivery_ready:
        # T-18: sin entrega posible el boton no invita a pagar nada.
        action = (
            '<span class="btn off" role="button" aria-disabled="true">'
            "Entrega no disponible</span>"
        )
        status = (
            '<p class="dim small" style="margin-top:10px" data-delivery="closed">'
            f"Entrega no disponible: {esc(_delivery_reason(delivery_why))}. "
            "No se cobrara ningun credito.</p>"
        )
    elif can_send:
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

    return (
        '<div class="card potcard">'
        '<div class="galhead"><span class="potico">'
        + chrome.icon3d("bolt", tone="violet", size="lg")
        + "</span><h2>Potenciar cuenta</h2>"
        f'<span class="badge info">Solicitud de {likes} likes · {cost} creditos</span></div>'
        '<p class="dim small">Vamos a potenciar nuestra cuenta: sube de rango '
        "progresivamente mientras interactuas en la pagina. Escribe tu UID y "
        "registraremos una solicitud de likes.</p>"
        '<p class="dim small">Cada solicitud cuesta '
        f"<b>{cost} creditos</b>, pide <b>{likes} likes</b> y espera "
        f"<b>{int(settings.send_cooldown_seconds) // 3600} h</b> entre envios. "
        f"Tope de <b>{limit} envios al dia</b>.</p>"
        f'<p class="dim2 small">Saldo: <b>{int(user.get("credits_balance", 0))} '
        f"creditos</b> · Envios hoy: <b>{sends}/{limit}</b>.</p>"
        '<form method="post" action="/cuenta/envio">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        f'<input type="hidden" name="idempotency_key" value="{esc(idempotency_key)}">'
        '<div class="field"><label for="s_uid">UID de Free Fire</label>'
        '<input id="s_uid" name="uid" inputmode="numeric" required '
        f'value="{esc(str(user.get("game_uid") or ""))}" '
        'placeholder="123456789"></div>'
        # La region se detecta sola a partir del UID: no se pregunta ni se
        # adivina. Si la fuente no puede resolverla, se guarda como "no
        # declarada", nunca como una region inventada.
        '<p class="dim2 small">La region se detecta automaticamente a partir del '
        "UID. No hace falta elegirla.</p>"
        f'<div style="margin-top:14px">{action}</div></form>'
        + status
        + (_delivery_mode_note() if delivery_ready else "")
        + "</div>"
    )


def _delivery_gate() -> tuple[bool, str]:
    """Puerta de entrega del pool (T-18). Fail-closed si falta cualquier pieza."""
    try:
        from .boost import pool_ready

        return pool_ready()
    except Exception:
        return (False, "sin_pool")


def _delivery_reason(reason: object) -> str:
    """Motivo legible, compartido con la app de ``/v2``."""
    try:
        from .boost import delivery_reason_text

        return delivery_reason_text(reason)
    except Exception:
        return "la configuracion de entrega esta incompleta"


def _delivery_mode_note() -> str:
    """Explica la entrega medida. Solo se pinta cuando la puerta esta abierta."""
    return (
        '<p class="dim2 small">Entrega real medida: se lee el contador del '
        "perfil antes y despues y solo se confirma si sube. Si no sube, se "
        "devuelven los creditos.</p>"
    )


def _ad_modal() -> str:
    """Modal "Ganar Creditos Gratis". Cerrado por defecto; lo abre la moneda.

    El reloj, el texto y el ``SECS`` del script salen todos de
    ``ad_min_watch_seconds``: el HTML llevaba "00:20" y "20s" escritos a mano
    mientras el cobro del backend exigia 15 s, asi que el texto prometia un
    tiempo que no era el real. Una sola fuente para las tres puntas.
    """
    reward = int(settings.ad_reward_credits)
    watch_s = max(1, int(settings.ad_min_watch_seconds))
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
        f"{watch_s}s y suma <b>+{reward} creditos</b> a tu saldo.</p>"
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
        '<span class="tval" id="cr-clock">00:' + f"{watch_s:02d}" + "</span></div>"
        '<div class="bar"><i id="cr-bar" style="width:0%"></i></div>'
        "</div>"
        '<div id="cr-msg" class="dim small" style="margin-top:10px" '
        'role="status" aria-live="polite"></div>'
        "</div></div>"
    )


def _receipt(send: dict) -> str:
    """Receipt whose heading follows the *evidence*, not the request.

    A simulated or unconfirmed operation never gets a "delivered" heading. The
    only confirmed case uses the measured amount returned by the pipeline.
    """
    cost = int(send.get("cost", 0))
    balance = int(send.get("credits_balance", 0))
    cooldown_h = max(1, int(send.get("cooldown_seconds", 0)) // 3600)
    status = str(send.get("status", "") or "")
    confirmed = bool(send.get("confirmed"))
    simulated = bool(send.get("simulated")) or status == "simulado"
    uncertain = bool(send.get("uncertain")) or status == "incierto"

    rows = (
        '<div class="payline"><span>UID</span>'
        f"<b>{esc(str(send.get('uid', '')))}</b></div>"
        '<div class="payline"><span>Region</span>'
        f"<b>{esc(str(send.get('region', '')) or 'sin region')}</b></div>"
        '<div class="payline"><span>Likes solicitados</span>'
        f"<b>{int(send.get('likes', 0))}</b></div>"
    )
    if confirmed:
        rows += (
            '<div class="payline"><span>Likes verificados</span>'
            f"<b>+{int(send.get('delivered_likes') or 0)}</b></div>"
        )
    elif send.get("observed_likes") is not None:
        rows += (
            '<div class="payline"><span>Cambio observado</span>'
            f"<b>{int(send.get('observed_likes') or 0)}</b></div>"
        )
    refund = send.get("refund") or {}
    refund_amount = int(refund.get("amount") or 0) if isinstance(refund, dict) else 0
    if refund_amount > 0:
        rows += (
            '<div class="payline"><span>Creditos devueltos</span>'
            f"<b>+{refund_amount}</b></div>"
        )
    rows += (
        '<div class="payline"><span>Creditos usados</span>'
        f"<b>-{cost}</b></div>"
        '<div class="payline"><span>Saldo restante</span>'
        f"<b>{balance}</b></div>"
        '<div class="payline"><span>Envios hoy</span>'
        f"<b>{int(send.get('sends_today', 0))}/{int(send.get('max_sends_per_day', 0))}</b></div>"
        '<div class="payline"><span>Proximo envio</span>'
        f"<b>en {cooldown_h} h</b></div>"
    )

    if confirmed:
        heading, badge, badge_class = "Entrega verificada", "Confirmado", "ok"
        honest = (
            "La entrega se confirmo con evidencia independiente del contador. "
            f"Operacion {esc(str(send.get('operation_id', '')))}."
        )
    elif simulated:
        heading, badge, badge_class = "Solicitud simulada registrada", "Simulado", "warn"
        honest = (
            "Orden <b>simulada</b>: el sistema registro la solicitud y aplico el "
            "cooldown, pero <b>no se envio ningun like real</b>."
        )
    elif refund_amount > 0 and not confirmed:
        heading, badge, badge_class = "Solicitud reembolsada", "Reembolsado", "warn"
        honest = (
            "No hubo evidencia de entrega: los creditos de la fraccion no "
            "medida volvieron a tu saldo. El detalle queda en el historial."
        )
    elif uncertain:
        heading, badge, badge_class = "Solicitud registrada", "Incierta", "warn"
        honest = (
            "El proveedor no dio un resultado concluyente. La operacion no se "
            "reintenta automaticamente porque podria duplicarse."
        )
    else:
        heading, badge, badge_class = "Solicitud registrada", "Sin confirmar", "warn"
        honest = (
            "La solicitud quedo registrada, pero aun no hay evidencia "
            "independiente que confirme la entrega."
        )

    return (
        '<div class="card receipt">'
        f'<div class="galhead"><h2>{heading}</h2>'
        f'<span class="badge {badge_class}">{badge}</span></div>'
        + rows
        + f'<p class="honest">{honest}</p></div>'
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


def _likes_cell(entry: dict) -> str:
    """Pedido y, si el motor midio, lo realmente observado (nunca lo inventado)."""
    requested = int(entry.get("amount") or 0)
    measured = entry.get("likes_added")
    if measured is None:
        return str(requested)
    return f"{requested}<span class='dim2 small'> +{int(measured)} medidos</span>"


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
            f"<td class='n'>{_likes_cell(h)}</td>"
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

    send_idempotency = secrets.token_hex(16)
    balance = int(user.get("credits_balance", 0))
    body = (
        '<section class="hero" style="padding-top:18px">'
        '<div class="kicker">Mi cuenta</div>'
        '<h1 class="title acct-title">HOLA, <em>'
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
        + _send_panel(
            csrf=csrf,
            can_send=can_send,
            reason=reason,
            remaining=remaining,
            user=user,
            nonce=nonce,
            idempotency_key=send_idempotency,
        )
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
            for p in current_plans()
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
        chrome.head("GRIID.online — Mi cuenta", body_attrs=' data-noir="cuenta"')
        + chrome.header(
            active="monedas", credits=balance, user=user,
            notifications=notifications, unread=unread,
        )
        + '<main class="wrap wrap-account">'
        + body
        + "</main>"
        + _ad_modal()
        + chrome.footer()
        + f'<script nonce="{esc(nonce)}">{scripts}</script></body></html>'
    )


__all__ = ["account_page", "login_page", "register_page"]
