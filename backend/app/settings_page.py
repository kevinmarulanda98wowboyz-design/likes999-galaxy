"""Ajustes de la cuenta (M99) — ``/cuenta/ajustes``.

Reemplaza al desplegable hamburguesa de la cabecera. Aquel menu apilaba diez
accesos sin jerarquia en un panel lateral que tapaba la pagina; aqui las mismas
opciones se agrupan en cuatro bloques con un rotulo cada uno, que es lo que hace
falta para no perderse.

La pantalla es de solo lectura salvo dos acciones reales: cerrar la sesion (que
ya vive en ``/cuenta/sesiones``) y el enlace al alta cuando no hay sesion. No se
inventan ajustes que no existan: cada fila enlaza a una pagina que ya funciona.
"""

from __future__ import annotations

from . import chrome
from .brand import BRAND
from .html import esc


#: Icono, titulo, descripcion y destino de cada acceso. El orden de los bloques
#: va de lo mas usado a lo menos: cuenta, personalizacion, dinero y ayuda.
_SECTIONS: tuple[tuple[str, tuple[tuple[str, str, str, str], ...]], ...] = (
    (
        "Cuenta y seguridad",
        (
            (
                "user",
                "Mi cuenta y creditos",
                "Saldo, movimientos y estado de tu cuenta.",
                "/cuenta",
            ),
            (
                "shieldstar",
                "Sesiones y dispositivos",
                "Cierra la sesion abierta en este navegador.",
                "/cuenta/sesiones",
            ),
            (
                "shield",
                "Privacidad y actividad",
                "Que se guarda de tu cuenta y como se usa.",
                "/privacidad",
            ),
        ),
    ),
    (
        "Personalizacion",
        (
            (
                "star",
                "Avatar y portada",
                "Elige tu avatar de la coleccion y tu portada.",
                "/cuenta/perfil#personalizacion",
            ),
            (
                "gear",
                "Preferencias del perfil",
                "Nombre publico, pais y modo de juego.",
                "/cuenta/perfil#preferencias",
            ),
        ),
    ),
    (
        "Tienda y desarrollo",
        (
            (
                "cart",
                "Tienda / API Keys",
                "Comprar creditos y generar claves de API.",
                "/vendedores",
            ),
            (
                "crown",
                "Planes VIP",
                "Starter, Pro y Elite: mas creditos y ventajas.",
                "/planes",
            ),
        ),
    ),
    (
        "Ayuda",
        (
            (
                "help",
                "Soporte y terminos",
                "Preguntas frecuentes y estado del servicio.",
                "/soporte",
            ),
            (
                "users",
                "Directorio social",
                "Cuentas oficiales de la comunidad GRIID.",
                "/perfiles",
            ),
        ),
    ),
)


def _row(icon: str, title: str, sub: str, href: str) -> str:
    return (
        f'<a class="setrow" href="{esc(href)}">'
        f'<span class="setrow-ic" aria-hidden="true">{chrome.mnav_icon(icon)}</span>'
        '<span class="setrow-tx">'
        f'<span class="setrow-t">{esc(title)}</span>'
        f'<span class="setrow-s">{esc(sub)}</span>'
        "</span>"
        '<span class="setrow-arw" aria-hidden="true">'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M9 6l6 6-6 6"/></svg></span></a>'
    )


def settings_page(*, user: dict | None = None) -> str:
    """Render de ``/cuenta/ajustes``. Publica: sin sesion invita a crear cuenta."""
    blocks = []
    for heading, rows in _SECTIONS:
        blocks.append(
            '<section class="appcard setcard">'
            f'<h2 class="setcard-h">{esc(heading)}</h2>'
            + "".join(_row(*row) for row in rows)
            + "</section>"
        )

    if user:
        name = str(user.get("display_name") or user.get("email") or "Tu cuenta")
        head_note = (
            '<p class="lead">Sesion iniciada como '
            f'<b>{esc(name)}</b>. Estos son los ajustes de tu cuenta en '
            f"{esc(BRAND.name)}.</p>"
        )
    else:
        head_note = (
            '<p class="lead">Entra o crea tu cuenta para guardar tus ajustes. '
            "Estos accesos siguen disponibles sin sesion.</p>"
            '<a class="abtn wide" href="/cuenta">Crear mi cuenta gratis</a>'
        )

    return (
        chrome.head(
            f"{BRAND.full_name} — Ajustes",
            description="Ajustes de cuenta, personalizacion, tienda y ayuda.",
        )
        + chrome.header(active="cuenta", user=user)
        + '<main class="wrap" style="max-width:640px">'
        '<h1 class="settitle">Ajustes</h1>'
        + head_note
        + "".join(blocks)
        + "</main>"
        + chrome.footer()
        + "</body></html>"
    )


__all__ = ["settings_page"]
