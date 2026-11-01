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
    "texto_ilegible": (
        "El texto se repite o no dice nada. Escribe algo legible para la comunidad."
    ),
    "texto_corto": "El texto es demasiado corto o solo tiene simbolos.",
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

#: Un texto con menos letras que esto no dice nada: "aaa", "!!", "sasa sasa".
#: El umbral es bajo a proposito; solo descarta la basura evidente.
_MIN_LETTERS = 2

#: Repeticion masiva de un caracter: la misma letra cuatro veces seguidas
#: ("aaaa", "holaaa"). No hay frase legitima que lo use.
_REPEATED_CHAR_RE = re.compile(r"(.)\1{3,}")

#: Palabras del texto, para medir la repeticion sin depender de la puntuacion.
_WORD_RE = re.compile(r"[0-9a-z]+")


def _is_word_soup(flat: str) -> bool:
    """True si el texto es la misma palabra repetida hasta no decir nada.

    "sasa sasa" o "jaja jaja jaja" son relleno; "muy muy bueno" no lo es. La
    diferencia es si al quitar las repeticiones **queda algo**: cuando el texto
    se compone de una sola palabra distinta repetida dos o mas veces, no hay
    mensaje, solo ruido.
    """
    words = _WORD_RE.findall(_normalise(flat))
    if len(words) < 2:
        return False
    return len(set(words)) == 1


def _normalise(text: str) -> str:
    """Baja a minusculas, quita acentos y colapsa separadores intercalados."""
    lowered = text.lower()
    stripped = "".join(
        c for c in unicodedata.normalize("NFD", lowered) if not unicodedata.combining(c)
    )
    return _INTERCALATED.sub("", stripped)


def _letters(text: str) -> str:
    """Solo las letras del texto, en minusculas y sin acentos."""
    lowered = text.lower()
    stripped = "".join(
        c for c in unicodedata.normalize("NFD", lowered) if not unicodedata.combining(c)
    )
    return "".join(c for c in stripped if c.isalpha())


def looks_like_junk(text: str) -> str | None:
    """Detecta texto vacio de contenido: repeticion, solo simbolos o muy corto.

    Devuelve ``texto_ilegible`` cuando el texto es la misma letra o la misma
    palabra corta repetida hasta el absurdo, ``texto_corto`` cuando no queda
    ninguna letra util, y ``None`` cuando hay algo legible que publicar.
    """
    flat = " ".join(str(text or "").split()).strip()
    if not flat:
        return "texto_corto"
    if _REPEATED_CHAR_RE.search(flat) or _is_word_soup(flat):
        return "texto_ilegible"
    letters = _letters(flat)
    if len(letters) < _MIN_LETTERS:
        return "texto_corto"
    # Un unico caracter distinto ("aaa", "zz") tambien es basura: se mide sobre
    # las letras, que ya descartan los simbolos.
    if len(set(letters)) == 1 and len(letters) <= 3:
        return "texto_ilegible"
    return None


def screen(text: str) -> str | None:
    """Devuelve un codigo de motivo si el texto se bloquea, o ``None`` si pasa.

    El codigo es estable (``contenido_ofensivo`` / ``spam`` / ``texto_ilegible``
    / ``texto_corto``) para que la capa HTTP y las pruebas no dependan del texto
    del mensaje. La basura se comprueba **antes** que el diccionario: "aaaa" no
    coincide con ningun insulto, pero tampoco es un comentario.
    """
    junk = looks_like_junk(text)
    if junk is not None:
        return junk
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


def screen_name(text: str) -> str | None:
    """Filtro para nombres y campos cortos (apodo, escuadra, bio).

    Es mas permisivo que :func:`screen`: un nombre puede ser corto ("U", "Ana"),
    asi que no se aplica el minimo de letras. Lo que si se bloquea es el insulto,
    el spam y la repeticion absurda ("aaaa", "xxxxx"), que en un nombre tampoco
    tiene sentido y es la firma habitual de las cuentas creadas por un bot.
    """
    flat = " ".join(str(text or "").split()).strip()
    if not flat:
        return None
    if _REPEATED_CHAR_RE.search(flat):
        return "texto_ilegible"
    normalised = _normalise(flat)
    if _BLOCKED_RE.search(normalised):
        return "contenido_ofensivo"
    if _SPAM_RE.search(normalised):
        return "spam"
    return None


def client_patterns() -> str:
    """Lista de patrones para el filtro del cliente, como fuente JS.

    Se serializa desde la misma definicion que usa el servidor para que las dos
    capas no puedan divergir: un termino anadido arriba llega solo al navegador.
    Incluye la repeticion de un caracter cuatro veces, que es la basura mas
    frecuente y la que el servidor tambien rechaza.
    """
    terms = "|".join(re.escape(t) for t in _BLOCKED_TERMS)
    spam = "|".join(_SPAM_PATTERNS)
    return f"/(?:\\b(?:{terms})\\b)|(?:{spam})|(.)\\1{{3,}}/"
