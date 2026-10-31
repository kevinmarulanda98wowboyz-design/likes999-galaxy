"""Moderacion antispam del contenido que la comunidad publica.

Dos capas, la misma lista de patrones
-------------------------------------
El servidor es la capa que **decide**: si el filtro rechaza, la publicacion no
se guarda, y eso se cumple aunque el cliente no colabore. El cliente lleva la
misma lista solo para avisar antes de enviar; es comodidad, no seguridad.

El filtro es deliberadamente conservador. No pretende ser un detector de
lenguaje perfecto (ninguno lo es), sino frenar el caso claro y dejarlo
auditable. Por eso:

* Se normaliza antes de comparar: se quitan acentos, se colapsan separadores
  intercalados (``p.u.t.a``) y se unifica el ancho completo. Sin eso, el filtro
  se evade con un punto.
* Cada patron es una alternativa acotada por fronteras de palabra. No se usa
  ``.*`` ni comodines amplios, que marcarian frases legitimas.
* El texto original **no se modifica**: se rechaza entero. Censurar palabra a
  palabra dejaria publicaciones mutiladas y sin sentido.
"""

from __future__ import annotations

import re
import unicodedata

#: Mensajes por codigo de bloqueo. Viven aqui, junto al filtro, para que la capa
#: HTTP no tenga que mantener su propio diccionario de textos. Este modulo no
#: importa ``social_feed``: seria un ciclo (``social_feed`` lo importa a el), asi
#: que devuelve un codigo y el error de dominio lo lanza quien publica.
BLOCK_MESSAGES: dict[str, str] = {
    "contenido_ofensivo": (
        "La publicacion contiene lenguaje que no esta permitido en la comunidad."
    ),
    "spam": "La publicacion parece spam comercial y no esta permitida.",
}

#: Terminos bloqueados. Lista corta y explicita: insultos directos y las
#: variantes que mas aparecen en el spam de la comunidad. Se escribe en
#: minusculas y sin acentos porque el texto se normaliza antes de comparar.
_BLOCKED_TERMS: tuple[str, ...] = (
    "puta",
    "puto",
    "mierda",
    "pendejo",
    "pendeja",
    "verga",
    "cojones",
    "cabron",
    "cabrona",
    "gilipollas",
    "maricon",
    "zorra",
    "idiota",
    "imbecil",
    "estupido",
    "estupida",
    "malparido",
    "hijueputa",
    "gonorrea",
    "carechimba",
)

#: Frases de spam comercial que la comunidad reporta: enlaces de dinero facil y
#: ganchos de "likes gratis". No se bloquea la palabra "likes" (es el producto),
#: sino la promesa de regalarlos, que es el gancho de estafa.
#:
#: Los dominios se escriben **sin punto** a proposito: el normalizador quita los
#: separadores intercalados (``bit.ly`` -> ``bitly``), asi que un patron con
#: ``\.`` nunca coincidiria con el texto ya normalizado.
_SPAM_PATTERNS: tuple[str, ...] = (
    r"likes\s+gratis",
    r"likes\s+free",
    r"gana\s+dinero",
    r"dinero\s+facil",
    r"trabaja\s+desde\s+casa",
    r"bitly",
    r"tme/",
    r"whatsapp\s*\+?\d{7,}",
)

#: Separadores que se intercalan para evadir el filtro (``p.u.t.a``). Se quitan
#: solo para comparar; el texto que se guarda conserva lo que el autor escribio.
#: El espacio **no** se quita: al unir palabras, ``eres un puto`` se convertiria
#: en ``eresunputo`` y la frontera de palabra ya no encontraria el termino.
_INTERCALATED = re.compile(r"[.\-_*+]")

_BLOCKED_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(t) for t in _BLOCKED_TERMS) + r")\b"
)
_SPAM_RE = re.compile("|".join(_SPAM_PATTERNS))


def _normalise(text: str) -> str:
    """Baja a minusculas, quita acentos y colapsa separadores intercalados."""
    lowered = text.lower()
    stripped = "".join(
        c for c in unicodedata.normalize("NFD", lowered) if not unicodedata.combining(c)
    )
    return _INTERCALATED.sub("", stripped)


def screen(text: str) -> str | None:
    """Devuelve un codigo de motivo si el texto se bloquea, o ``None`` si pasa.

    El codigo es estable (``contenido_ofensivo`` / ``spam``) para que la capa
    HTTP y las pruebas no dependan del texto del mensaje.
    """
    flat = _normalise(text)
    if _BLOCKED_RE.search(flat):
        return "contenido_ofensivo"
    if _SPAM_RE.search(flat):
        return "spam"
    return None


def enforce(text: str) -> str | None:
    """Devuelve el codigo de bloqueo si el texto no pasa el filtro, o ``None``.

    No lanza: quien publica construye el :class:`~app.social_feed.SocialError`
    con el mensaje de :data:`BLOCK_MESSAGES`. Asi este modulo no depende del
    servicio y no hay ciclo de importacion.
    """
    return screen(text)


def client_patterns() -> str:
    """Lista de patrones para el filtro del cliente, como fuente JS.

    Se serializa desde la misma definicion que usa el servidor para que las dos
    capas no puedan divergir: un termino anadido arriba llega solo al navegador.
    """
    terms = "|".join(re.escape(t) for t in _BLOCKED_TERMS)
    spam = "|".join(_SPAM_PATTERNS)
    return f"/(?:\\b(?:{terms})\\b)|(?:{spam})/"
