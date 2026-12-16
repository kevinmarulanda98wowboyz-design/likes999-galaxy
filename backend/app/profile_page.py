"""Pagina "Mi perfil" (M88): la identidad de la cuenta dentro de la web.

Que resuelve
------------
La cuenta de usuario ya existia (M86) para la economia de creditos, pero no
tenia una cara: al entrar solo se veia el saldo y el historial. Esta pagina
reune, en un solo sitio, lo que el usuario reconoce como suyo: quien es, desde
cuando, que ha hecho y que puede cambiar.

Decisiones
----------
* **El avatar es una clave, no un fichero.** Se elige de una coleccion dibujada
  en SVG dentro del tema. No hay subida de imagenes: subir ficheros exigiria
  almacenamiento persistente, validacion de contenido y una superficie de abuso
  que este despliegue (FS efimero en Render) no puede sostener. La clave se
  guarda en ``users.avatar`` y se valida contra la coleccion antes de escribir.
* **Nada se inventa.** Los numeros salen del usuario y de su libro de creditos.
  Cuando un dato no existe (por ejemplo un perfil que nunca se ha usado) se
  dice, en lugar de rellenarlo con una cifra decorativa.
* **Sin script obligatorio.** El cambio de avatar y el cierre de sesion son
  formularios POST normales, con CSRF. La pagina funciona sin JavaScript.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from . import chrome
from .config import settings
from .griid_assets import noir_img, noir_url, v2_url
from .html import esc
from .plans import current_plans

#: Longitud de la clave de avatar aceptada. Corta a proposito: es un nombre de
#: una coleccion cerrada, no texto libre que el usuario escriba.
MAX_AVATAR_KEY = 32


@dataclass(frozen=True)
class Avatar:
    """Un avatar de la coleccion: clave, etiqueta y dos colores del degradado."""

    key: str
    label: str
    c1: str
    c2: str
    #: Motivo interior, dibujado sobre el degradado.
    glyph: str
    #: Ruta relativa dentro de ``static/design/noir``. Vacio = glifo inline.
    asset: str = ""


#: Coleccion de avatares. Trazos minimalistas de un solo color sobre un
#: degradado propio: legibles a 34 px y sin depender de ningun fichero externo.
AVATARS: tuple[Avatar, ...] = (
    Avatar(
        "nova",
        "Nova",
        "#5FB0FF",
        "#2A6BC4",
        '<path d="M32 16l3.6 8.4L44 28l-8.4 3.6L32 40l-3.6-8.4L20 28l8.4-3.6L32 16Z" '
        'fill="#fff" fill-opacity=".92"/>',
    ),
    Avatar(
        "pulse",
        "Pulse",
        "#FF6B8A",
        "#B93B5B",
        '<path d="M16 32h7l4-9 6 18 5-13 3 4h7" fill="none" stroke="#fff" '
        'stroke-opacity=".92" stroke-width="2.6" stroke-linecap="round" '
        'stroke-linejoin="round"/>',
    ),
    Avatar(
        "vex",
        "Vex",
        "#4FD1A5",
        "#2A8C6C",
        '<path d="M20 20h24L32 44 20 20Z" fill="#fff" fill-opacity=".9"/>'
        '<path d="M26 26h12l-6 12-6-12Z" fill="#0d1115" fill-opacity=".55"/>',
    ),
    Avatar(
        "orion",
        "Orion",
        "#FFC94D",
        "#B8862A",
        '<circle cx="32" cy="32" r="12" fill="none" stroke="#fff" '
        'stroke-opacity=".92" stroke-width="2.6"/>'
        '<circle cx="32" cy="32" r="4.5" fill="#fff" fill-opacity=".92"/>',
    ),
    Avatar(
        "flux",
        "Flux",
        "#B58CFF",
        "#6C43C9",
        '<path d="M22 18h14l-5 12h10L28 46l4-14H22l6-14Z" fill="#fff" '
        'fill-opacity=".92"/>',
    ),
    Avatar(
        "kilo",
        "Kilo",
        "#FF9F5A",
        "#C2622A",
        '<path d="M22 42V24l10-8 10 8v18H22Z" fill="#fff" fill-opacity=".9"/>'
        '<path d="M29 42V32h6v10h-6Z" fill="#0d1115" fill-opacity=".5"/>',
    ),
    Avatar(
        "zenit",
        "Zenit",
        "#6EE7F5",
        "#1F7C8C",
        '<circle cx="32" cy="32" r="13" fill="none" stroke="#fff" '
        'stroke-opacity=".92" stroke-width="2.6"/>'
        '<path d="M32 19v26M19 32h26" stroke="#fff" stroke-opacity=".5" '
        'stroke-width="2"/>',
    ),
    Avatar(
        "onyx",
        "Onyx",
        "#8E9BB3",
        "#3A4256",
        '<path d="M32 16l14 16-14 16-14-16 14-16Z" fill="#fff" fill-opacity=".9"/>'
        '<path d="M32 24l7 8-7 8-7-8 7-8Z" fill="#0d1115" fill-opacity=".55"/>',
    ),
    Avatar(
        "solar",
        "Solar",
        "#FFD86B",
        "#C98A16",
        '<circle cx="32" cy="32" r="9" fill="#fff" fill-opacity=".92"/>'
        '<path d="M32 12v7M32 45v7M12 32h7M45 32h7M18 18l5 5M41 41l5 5'
        'M46 18l-5 5M23 41l-5 5" stroke="#fff" stroke-opacity=".85" '
        'stroke-width="2.4" stroke-linecap="round"/>',
    ),
    Avatar(
        "cypher",
        "Cypher",
        "#C08BFF",
        "#5A2FB0",
        '<rect x="20" y="20" width="24" height="24" rx="4" fill="none" '
        'stroke="#fff" stroke-opacity=".92" stroke-width="2.6"/>'
        '<path d="M27 32l4 4 7-8" stroke="#fff" stroke-width="2.6" '
        'stroke-linecap="round" stroke-linejoin="round"/>',
    ),
    Avatar(
        "noir-nova",
        "Nova Noir",
        "#5FB0FF",
        "#2A6BC4",
        "",
        asset="avatars/nova.svg",
    ),
    Avatar(
        "noir-pulse",
        "Pulse Noir",
        "#FF6B8A",
        "#B93B5B",
        "",
        asset="avatars/pulse.svg",
    ),
    Avatar(
        "noir-vex",
        "Vex Noir",
        "#4FD1A5",
        "#2A8C6C",
        "",
        asset="avatars/vex.svg",
    ),
    Avatar(
        "noir-orion",
        "Orion Noir",
        "#FFC94D",
        "#B8862A",
        "",
        asset="avatars/orion.svg",
    ),
    Avatar(
        "noir-flux",
        "Flux Noir",
        "#B58CFF",
        "#6C43C9",
        "",
        asset="avatars/flux.svg",
    ),
    Avatar(
        "noir-kilo",
        "Kilo Noir",
        "#FF9F5A",
        "#C2622A",
        "",
        asset="avatars/kilo.svg",
    ),
    Avatar(
        "noir-zenit",
        "Zenit Noir",
        "#6EE7F5",
        "#1F7C8C",
        "",
        asset="avatars/zenit.svg",
    ),
    Avatar(
        "noir-onyx",
        "Onyx Noir",
        "#8E9BB3",
        "#3A4256",
        "",
        asset="avatars/onyx.svg",
    ),
    # Retratos del paquete visual v2. Se guardan con clave propia para que
    # ninguna cuenta existente cambie de identidad al desplegar la biblioteca.
    Avatar("v2-01", "Nova", "#D7B56D", "#18212B", "", asset="v2/avatars/avatar-01.webp"),
    Avatar("v2-02", "Kai", "#5FB0FF", "#18212B", "", asset="v2/avatars/avatar-02.webp"),
    Avatar("v2-03", "Milo", "#B58CFF", "#18212B", "", asset="v2/avatars/avatar-03.webp"),
    Avatar("v2-04", "Aria", "#4FD1A5", "#18212B", "", asset="v2/avatars/avatar-04.webp"),
    Avatar("v2-05", "Dante", "#5FB0FF", "#18212B", "", asset="v2/avatars/avatar-05.webp"),
    Avatar("v2-06", "Luna", "#FF6B8A", "#18212B", "", asset="v2/avatars/avatar-06.webp"),
    Avatar("v2-07", "Theo", "#D7B56D", "#18212B", "", asset="v2/avatars/avatar-07.webp"),
    Avatar("v2-08", "Mara", "#FF7A45", "#18212B", "", asset="v2/avatars/avatar-08.webp"),
    Avatar("v2-09", "Iván", "#4FD1A5", "#18212B", "", asset="v2/avatars/avatar-09.webp"),
    Avatar("v2-10", "Sofía", "#5FB0FF", "#18212B", "", asset="v2/avatars/avatar-10.webp"),
    Avatar("v2-11", "Nico", "#B58CFF", "#18212B", "", asset="v2/avatars/avatar-11.webp"),
    Avatar("v2-12", "Elena", "#D7B56D", "#18212B", "", asset="v2/avatars/avatar-12.webp"),
    Avatar("v2-13", "Rafa", "#FF7A45", "#18212B", "", asset="v2/avatars/avatar-13.webp"),
    Avatar("v2-14", "Alba", "#5FB0FF", "#18212B", "", asset="v2/avatars/avatar-14.webp"),
    Avatar("v2-15", "Marco", "#4FD1A5", "#18212B", "", asset="v2/avatars/avatar-15.webp"),
    Avatar("v2-16", "Iris", "#B58CFF", "#18212B", "", asset="v2/avatars/avatar-16.webp"),
)

_BY_KEY = {a.key: a for a in AVATARS}

#: Avatar por defecto cuando la cuenta no ha elegido ninguno.
DEFAULT_AVATAR = AVATARS[0].key

#: Contador para ids de SVG unicos (ver :func:`_next_svg_uid`). Vive en el
#: proceso; no necesita ser atomico porque un render de pagina ocurre en un hilo.
_SVG_UID = 0


@dataclass(frozen=True)
class Frame:
    """Un marco de avatar: clave, etiqueta, color del aro y halo del resplandor.

    ``extra`` es CSS adicional que se anade al estilo inline: lo usan los marcos
    con volumen (degradado, doble aro). ``unlock`` describe, en una linea, como
    se consigue. Los marcos de recompensa llevan ``unlock`` porque no se eligen
    a gusto: los otorga una mision o el Salon de la Fama.
    """

    key: str
    label: str
    #: Color del aro exterior.
    ring: str
    #: Color del halo que se difumina alrededor.
    glow: str
    #: CSS adicional del aro (degradados, doble borde). Vacio = aro plano.
    extra: str = ""
    #: Como se consigue. Vacio = disponible para cualquiera desde el perfil.
    unlock: str = ""
    #: SVG o PNG v2 que se superpone al avatar. Vacio = marco dibujado con CSS.
    art: str = ""
    #: Marco premium reservado a cuentas verificadas. No concede verificacion.
    requires_verified: bool = False


#: Coleccion de marcos. El marco es una **eleccion guardada** (columna
#: ``users.frame``), no un adorno efimero: se aplica al avatar en el perfil, en
#: el feed y en los comentarios, asi que la persona aparece igual en todas las
#: superficies. Vacio = sin marco, el aro dorado de siempre.
FRAMES: tuple[Frame, ...] = (
    Frame("obsidiana", "Obsidiana", "#8E9BB3", "rgba(142,155,179,.55)"),
    Frame("brasa", "Brasa", "#FF7A45", "rgba(255,122,69,.60)"),
    Frame("neon", "Neon", "#4FD1A5", "rgba(79,209,165,.60)"),
    Frame("noir-oro", "Oro Noir", "#F0D79B", "rgba(240,215,155,.62)"),
    Frame("noir-azul", "Azul Noir", "#5FB0FF", "rgba(95,176,255,.62)"),
    Frame("noir-rosa", "Rosa Noir", "#FF6B8A", "rgba(255,107,138,.62)"),
    Frame("noir-verde", "Verde Noir", "#4FD1A5", "rgba(79,209,165,.62)"),
    # Marcos v2: arte propio en SVG. La clave lleva prefijo para no reutilizar
    # marcos existentes ni cambiar el aspecto de cuentas ya guardadas.
    Frame("v2-silver", "Silver", "#C7D3E3", "rgba(199,211,227,.62)", art="frames/frame-01-silver.svg"),
    Frame("v2-gold", "Gold", "#D7B56D", "rgba(215,181,109,.72)", art="frames/frame-02-gold.svg"),
    Frame("v2-ocean", "Ocean", "#5FB0FF", "rgba(95,176,255,.68)", art="frames/frame-03-ocean.svg"),
    Frame("v2-emerald", "Emerald", "#4FD1A5", "rgba(79,209,165,.68)", art="frames/frame-04-emerald.svg"),
    Frame("v2-orchid", "Orchid", "#B58CFF", "rgba(181,140,255,.72)", art="frames/frame-05-orchid.svg"),
    Frame("v2-coral", "Coral", "#FF7A45", "rgba(255,122,69,.68)", art="frames/frame-06-coral.svg"),
    Frame("v2-obsidian", "Obsidian", "#8E9BB3", "rgba(142,155,179,.58)", art="frames/frame-07-obsidian.svg"),
    Frame("v2-legend", "Legend", "#D7B56D", "rgba(215,181,109,.82)", art="frames/frame-08-legend.svg"),
    Frame("v2-creator", "Creator", "#5FB0FF", "rgba(95,176,255,.72)", art="frames/frame-09-creator.svg"),
    Frame("v2-vip", "VIP", "#D7B56D", "rgba(215,181,109,.78)", art="frames/frame-10-vip.svg"),
    Frame("v2-frost", "Frost", "#C7D3E3", "rgba(199,211,227,.70)", art="frames/frame-11-frost.svg"),
    Frame("v2-royal", "Royal", "#B58CFF", "rgba(181,140,255,.78)", art="frames/frame-12-royal.svg"),
    # --- Marcos premium reservados a cuentas verificadas ------------------ #
    Frame(
        "v2-premium-royal",
        "Royal Premium",
        "#D7B56D",
        "rgba(215,181,109,.72)",
        art="frames/griid-frame-royal.png",
        requires_verified=True,
    ),
    Frame(
        "v2-premium-master",
        "Master Premium",
        "#B58CFF",
        "rgba(181,140,255,.78)",
        art="frames/griid-frame-master.png",
        requires_verified=True,
    ),
    Frame(
        "v2-premium-legendary",
        "Legendary Premium",
        "#FFD98A",
        "rgba(255,217,138,.80)",
        art="frames/griid-frame-legendary.png",
        requires_verified=True,
    ),
    # --- Marcos de recompensa (no se eligen: se desbloquean) --------------- #
    Frame(
        "semanal",
        "Marco Semanal",
        "#C7D3E3",
        "rgba(199,211,227,.62)",
        extra=(
            "background:conic-gradient(from 210deg,#f4f7fb,#9aa8bb,#e8eef6,#7f8da0,"
            "#f4f7fb);border-radius:50%"
        ),
        unlock="Constancia semanal: completa los retos de 7 dias.",
    ),
    Frame(
        "mensual",
        "Marco Mensual",
        "#E6C169",
        "rgba(79,209,165,.70)",
        extra=(
            "background:conic-gradient(from 150deg,#FFD98A,#0E8A6A,#4FD1A5,#E6C169,"
            "#FFD98A);border-radius:50%"
        ),
        unlock="Mision mensual Estrella del Muro (50 seguidores).",
    ),
    Frame(
        "granmaestro",
        "Marco Gran Maestro",
        "#B98CFF",
        "rgba(185,140,255,.85)",
        extra=(
            "background:conic-gradient(from 120deg,#FFD98A,#B98CFF,#6C4BD6,#FFC94D,"
            "#B98CFF);border-radius:50%;"
            "box-shadow:0 0 0 3px rgba(10,11,14,.92),0 0 0 4.5px #B98CFF,"
            "0 0 26px 4px rgba(185,140,255,.85),0 0 44px 10px rgba(255,201,77,.35)"
        ),
        unlock="TOP 3 del Salon de la Fama. Exclusivo y renovable.",
    ),
)

#: Marcos que otorga el sistema. La clave es la mision que los concede; el
#: valor, el marco que se aplica. Un marco de recompensa no se puede elegir a
#: mano desde el perfil: lo pone el servidor cuando se cumple la condicion.
REWARD_FRAMES: dict[str, str] = {
    "m_seguidores": "mensual",
    "m_top10": "granmaestro",
}

#: Marco exclusivo del Salon de la Fama, reservado al TOP 3 de cada categoria.
GRAND_MASTER_FRAME = "granmaestro"

_FRAMES_BY_KEY = {f.key: f for f in FRAMES}

#: Longitud de la clave de marco aceptada. Igual criterio que el avatar.
MAX_FRAME_KEY = 32

#: Longitud de la clave de portada aceptada. Igual criterio que el avatar.
MAX_COVER_KEY = 32

#: Longitud maxima de la descripcion personal.
MAX_BIO_LENGTH = 280

#: Longitud maxima del nombre de escuadra o equipo.
MAX_SQUAD_LENGTH = 40

#: Longitud maxima del UID de Free Fire que el jugador declara.
MAX_UID_LENGTH = 12

#: Descripcion de fabrica. Es el texto que se ve mientras la cuenta no escriba
#: el suyo: una bienvenida util, no un dato inventado sobre la persona, y el
#: usuario puede sustituirla entera desde su propio panel.
DEFAULT_BIO = (
    "Jugador de Free Fire en GRIID.online. Aquí comparto mis rangos, mi "
    "equipo y mis envíos. Sin ruido: datos reales, likes reales y ninguna "
    "promesa que no se pueda cumplir. Pasa, mira mi perfil y súmate a la "
    "escuadra."
)

#: Catalogo de paises para la ficha. Codigo ISO de dos letras y nombre en
#: espanol. Es una lista cerrada a proposito: el pais se elige, no se escribe,
#: asi que no hay texto libre que validar ni normalizar.
COUNTRIES: tuple[tuple[str, str], ...] = (
    ("CO", "Colombia"),
    ("VE", "Venezuela"),
    ("PE", "Perú"),
    ("EC", "Ecuador"),
    ("CL", "Chile"),
    ("AR", "Argentina"),
    ("BO", "Bolivia"),
    ("PY", "Paraguay"),
    ("UY", "Uruguay"),
    ("BR", "Brasil"),
    ("MX", "México"),
    ("GT", "Guatemala"),
    ("HN", "Honduras"),
    ("SV", "El Salvador"),
    ("NI", "Nicaragua"),
    ("CR", "Costa Rica"),
    ("PA", "Panamá"),
    ("DO", "República Dominicana"),
    ("CU", "Cuba"),
    ("PR", "Puerto Rico"),
    ("US", "Estados Unidos"),
    ("ES", "España"),
    ("IN", "India"),
    ("ID", "Indonesia"),
    ("PH", "Filipinas"),
    ("TH", "Tailandia"),
    ("VN", "Vietnam"),
    ("PK", "Pakistán"),
    ("BD", "Bangladés"),
    ("EG", "Egipto"),
    ("SA", "Arabia Saudí"),
    ("MA", "Marruecos"),
    ("DZ", "Argelia"),
    ("OT", "Otro"),
)

_COUNTRY_NAMES = dict(COUNTRIES)

#: Estilos de juego. Lista cerrada, como el pais: se elige, no se escribe.
PLAY_STYLES: tuple[tuple[str, str], ...] = (
    ("rusher", "Rusher"),
    ("sniper", "Francotirador"),
    ("support", "Soporte"),
    ("strategist", "Estratega"),
    ("tank", "Tanque"),
    ("explorer", "Explorador"),
    ("allround", "Todoterreno"),
)

_STYLE_NAMES = dict(PLAY_STYLES)

#: Modos de juego que el jugador puede marcar como preferidos.
MAIN_MODES: tuple[tuple[str, str], ...] = (
    ("br", "Battle Royale"),
    ("cs", "Duelo de Escuadras"),
    ("both", "Ambos"),
    ("other", "Otros modos"),
)

_MODE_NAMES = dict(MAIN_MODES)


@dataclass(frozen=True)
class Cover:
    """Una portada del catalogo: clave, etiqueta y dibujo SVG a sangre."""

    key: str
    label: str
    #: Contenido del ``<svg viewBox="0 0 1200 400">``. Se dibuja dentro del
    #: lienzo, que ya trae el degradado de fondo.
    art: str
    #: Dos colores del degradado base de la portada.
    c1: str
    c2: str


#: Diez portadas de estilo banner de Free Fire. Todas son SVG del propio tema:
#: no hay imagen externa, ni CDN, ni fichero que subir, asi que funcionan bajo
#: la CSP estricta y sobre el FS efimero del despliegue.
COVERS: tuple[Cover, ...] = (
    Cover(
        "obsidiana",
        "Obsidiana",
        '<path d="M0 300l260-150 220 120 260-190 460 260v60H0Z" fill="#000" '
        'fill-opacity=".38"/>'
        '<path d="M120 0l90 400M300 0l60 400M900 0l-70 400M1080 0l-50 400" '
        'stroke="#e6c169" stroke-opacity=".28" stroke-width="2"/>'
        '<circle cx="960" cy="120" r="54" fill="none" stroke="#e6c169" '
        'stroke-opacity=".55" stroke-width="2"/>',
        "#1a1408",
        "#0a0b0e",
    ),
    Cover(
        "brasa",
        "Brasa",
        '<path d="M0 400c140-90 200-190 330-190s170 90 300 90 190-120 330-170 240-30 240-30V400Z" '
        'fill="#ff7a2f" fill-opacity=".26"/>'
        '<path d="M0 400c180-60 260-140 420-140s230 70 380 70 250-90 400-130v200Z" '
        'fill="#ff4d1a" fill-opacity=".3"/>'
        '<circle cx="1040" cy="90" r="34" fill="#ffb066" fill-opacity=".8"/>',
        "#2a1206",
        "#0c0a09",
    ),
    Cover(
        "neon",
        "Neon",
        '<path d="M0 200h1200M0 120h1200M0 280h1200M300 0v400M600 0v400M900 0v400" '
        'stroke="#7ae8ff" stroke-opacity=".22" stroke-width="1.5"/>'
        '<path d="M0 320l420-180 360 140 420-220v340H0Z" fill="#7ae8ff" '
        'fill-opacity=".14"/>'
        '<circle cx="860" cy="140" r="76" fill="none" stroke="#7ae8ff" '
        'stroke-opacity=".6" stroke-width="3"/>',
        "#08202a",
        "#0a0b0e",
    ),
    Cover(
        "violeta",
        "Violeta",
        '<path d="M0 340l300-200 280 130 300-210 320 200v140H0Z" fill="#b58cff" '
        'fill-opacity=".22"/>'
        '<path d="M760 0l440 240M700 60l440 200" stroke="#d9c4ff" '
        'stroke-opacity=".3" stroke-width="2"/>'
        '<circle cx="220" cy="110" r="46" fill="#b58cff" fill-opacity=".45"/>',
        "#1c1233",
        "#0b0a10",
    ),
    Cover(
        "toxica",
        "Toxica",
        '<path d="M0 360l240-120 220 90 260-160 480 190v40H0Z" fill="#4fd1a5" '
        'fill-opacity=".22"/>'
        '<path d="M60 0l180 400M1080 0l-160 400" stroke="#8ff0cd" '
        'stroke-opacity=".28" stroke-width="2"/>'
        '<path d="M880 200l70-70 70 70-70 70-70-70Z" fill="#4fd1a5" '
        'fill-opacity=".5"/>',
        "#07231c",
        "#080b0a",
    ),
    Cover(
        "carmesi",
        "Carmesi",
        '<path d="M0 400L1200 60v340Z" fill="#e04a6a" fill-opacity=".24"/>'
        '<path d="M0 400L1200 140v260Z" fill="#8e1f3a" fill-opacity=".34"/>'
        '<path d="M140 0l420 400M420 0l420 400" stroke="#ff9db1" '
        'stroke-opacity=".22" stroke-width="2"/>',
        "#2b0a14",
        "#0c080a",
    ),
    Cover(
        "glacial",
        "Glacial",
        '<path d="M0 330l260-140 240 90 300-170 400 200v90H0Z" fill="#8fd4ff" '
        'fill-opacity=".2"/>'
        '<path d="M180 0l240 400M520 0l180 400M980 0l-140 400" stroke="#d8efff" '
        'stroke-opacity=".26" stroke-width="2"/>'
        '<circle cx="980" cy="120" r="60" fill="none" stroke="#8fd4ff" '
        'stroke-opacity=".55" stroke-width="2.5"/>',
        "#0b2233",
        "#0a0c0e",
    ),
    Cover(
        "solar",
        "Solar",
        '<circle cx="920" cy="120" r="120" fill="#ffd76a" fill-opacity=".18"/>'
        '<circle cx="920" cy="120" r="70" fill="#ffd76a" fill-opacity=".38"/>'
        '<path d="M0 360l300-160 260 110 280-150 360 180v60H0Z" fill="#ffb02e" '
        'fill-opacity=".2"/>',
        "#2a1e06",
        "#0d0b08",
    ),
    Cover(
        "escuadra",
        "Escuadra",
        '<path d="M0 400l200-170 200 170 200-200 200 200 200-140 200 140v60H0Z" '
        'fill="#e6c169" fill-opacity=".16"/>'
        '<path d="M600 60l60 120 130 18-95 92 24 128-119-64-119 64 24-128-95-92 130-18Z" '
        'fill="#e6c169" fill-opacity=".4"/>',
        "#211a08",
        "#0a0b0e",
    ),
    Cover(
        "galaxia",
        "Galaxia",
        '<circle cx="200" cy="90" r="2.5" fill="#fff" fill-opacity=".8"/>'
        '<circle cx="420" cy="180" r="2" fill="#fff" fill-opacity=".7"/>'
        '<circle cx="700" cy="70" r="2.5" fill="#fff" fill-opacity=".8"/>'
        '<circle cx="880" cy="220" r="2" fill="#fff" fill-opacity=".7"/>'
        '<circle cx="1080" cy="110" r="2.5" fill="#fff" fill-opacity=".8"/>'
        '<circle cx="560" cy="300" r="2" fill="#fff" fill-opacity=".6"/>'
        '<circle cx="960" cy="320" r="2" fill="#fff" fill-opacity=".6"/>'
        '<ellipse cx="600" cy="200" rx="470" ry="120" fill="none" '
        'stroke="#b58cff" stroke-opacity=".35" stroke-width="2" '
        'transform="rotate(-14 600 200)"/>'
        '<ellipse cx="600" cy="200" rx="330" ry="80" fill="none" '
        'stroke="#7ae8ff" stroke-opacity=".3" stroke-width="2" '
        'transform="rotate(-14 600 200)"/>'
        '<circle cx="600" cy="200" r="34" fill="#e6c169" fill-opacity=".55"/>',
        "#1a1030",
        "#08080d",
    ),
)

_COVERS_BY_KEY = {c.key: c for c in COVERS}

#: Portada por defecto cuando la cuenta no ha elegido ninguna.
DEFAULT_COVER = COVERS[0].key


def is_valid_cover(key: str) -> bool:
    """True si la clave pertenece al catalogo de portadas."""
    return key in _COVERS_BY_KEY


def resolve_cover(key: str) -> Cover:
    """Portada de ``key``, o la de por defecto si la clave no existe."""
    return _COVERS_BY_KEY.get(key, _COVERS_BY_KEY[DEFAULT_COVER])


#: Portadas v2 que sustituyen al dibujo lineal v1 sin cambiar la clave
#: guardada en la cuenta. Una portada desconocida conserva el SVG original.
_V2_COVER_BY_KEY = {
    "obsidiana": "covers/cover-home.svg",
    "brasa": "covers/cover-events.svg",
    "neon": "covers/cover-explore.svg",
    "violeta": "covers/cover-creator.svg",
    "toxica": "covers/cover-missions.svg",
    "carmesi": "covers/cover-events.svg",
    "glacial": "covers/cover-community.svg",
    "solar": "covers/cover-rewards.svg",
    "escuadra": "covers/cover-plans.svg",
    "galaxia": "covers/cover-explore.svg",
}


def cover_svg(key: str, *, cls: str = "covsvg") -> str:
    """Dibuja una portada a sangre, con el arte v2 cuando existe.

    La clave guardada no cambia: ``obsidiana`` sigue siendo ``obsidiana``. Solo
    cambia la pieza que la representa, para que el perfil no mezcle el trazo
    lineal antiguo con la nueva biblioteca.
    """
    path = _V2_COVER_BY_KEY.get(resolve_cover(key).key)
    if path:
        return (
            f'<img class="{esc(cls)}" src="{v2_url(path)}" alt="" '
            'width="1200" height="520" loading="lazy" decoding="async">'
        )
    c = resolve_cover(key)
    gid = f"cvg-{c.key}"
    return (
        f'<svg class="{esc(cls)}" viewBox="0 0 1200 400" '
        'preserveAspectRatio="xMidYMid slice" aria-hidden="true">'
        f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{c.c1}"/>'
        f'<stop offset="1" stop-color="{c.c2}"/></linearGradient></defs>'
        f'<rect width="1200" height="400" fill="url(#{gid})"/>'
        f"{c.art}</svg>"
    )


def bio_for(user: dict) -> str:
    """Descripcion del perfil: la del usuario, o la de fabrica si esta vacia."""
    text = " ".join(str(user.get("bio", "") or "").split())
    return text or DEFAULT_BIO


def is_default_bio(user: dict) -> bool:
    """True si la cuenta aun no ha escrito su propia descripcion."""
    return not " ".join(str(user.get("bio", "") or "").split())


def country_name(code: str) -> str:
    """Nombre del pais para un codigo del catalogo, o cadena vacia."""
    return _COUNTRY_NAMES.get(str(code or "").upper(), "")


def style_name(key: str) -> str:
    """Etiqueta del estilo de juego, o cadena vacia si no esta en el catalogo."""
    return _STYLE_NAMES.get(str(key or ""), "")


def mode_name(key: str) -> str:
    """Etiqueta del modo principal, o cadena vacia si no esta en el catalogo."""
    return _MODE_NAMES.get(str(key or ""), "")


def is_valid_country(code: str) -> bool:
    """True si el codigo pertenece al catalogo de paises."""
    return str(code or "").upper() in _COUNTRY_NAMES


def is_valid_style(key: str) -> bool:
    """True si la clave pertenece al catalogo de estilos."""
    return str(key or "") in _STYLE_NAMES


def is_valid_mode(key: str) -> bool:
    """True si la clave pertenece al catalogo de modos."""
    return str(key or "") in _MODE_NAMES


def clean_uid(value: object) -> str:
    """UID declarado, reducido a digitos. Vacio si no queda ningun digito.

    El UID de Free Fire es numerico: se acepta con espacios o guiones al
    pegarlo y se guarda limpio. No se valida contra la fuente aqui, porque este
    dato es una ficha de presentacion y no la consulta real.
    """
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    return digits[:MAX_UID_LENGTH]


def clean_squad(value: object) -> str:
    """Nombre de escuadra: espacios colapsados y recortado a la longitud publicada."""
    return " ".join(str(value or "").split())[:MAX_SQUAD_LENGTH]


def _num(value: int) -> str:
    """Miles con punto, como se escribe en espanol: ``1500`` -> ``1.500``."""
    return f"{value:,}".replace(",", ".")


def _verified_mark(user: dict) -> str:
    """Sello azul de cuenta oficial junto al nombre del perfil.

    Import diferido de ``feed_page``: ese modulo importa de aqui (avatar y
    marco), asi que un import en el nivel superior crearia un ciclo.
    """
    from .feed_page import verified_badge

    if not user.get("is_verified"):
        return ""
    return ' <span class="gx-verified-inline">' + verified_badge(size=24) + "</span>"


def nickname_for(user: dict) -> str:
    """Nombre publico de la cuenta, en mayusculas, nunca el correo.

    Se prefiere el apodo del alta; si no lo hay, el nombre de pila; y como
    ultimo recurso la parte local del email, para que ninguna cuenta quede sin
    nombre visible. El correo completo no se usa nunca como nombre.
    """
    for key in ("display_name", "first_name"):
        value = " ".join(str(user.get(key, "") or "").split())
        if value:
            return value.upper()
    return str(user.get("email", "")).split("@")[0].upper()


def _public_handle(nick: str) -> str:
    """Identificador publico (``@algo``) derivado del apodo, no del correo.

    Un nick es un nombre publico por definicion; la parte local de un email es un
    dato de la cuenta y no tiene por que aparecer en un perfil. Se conservan solo
    letras, numeros, punto, guion y guion bajo, y se acota el largo: un handle no
    es un parrafo.
    """
    out = []
    for ch in nick.lower():
        if ch.isalnum() or ch in "._-":
            out.append(ch)
        elif ch.isspace():
            out.append("_")
    return "".join(out).strip("._-")[:24]


def is_valid_avatar(key: str) -> bool:
    """True si la clave pertenece a la coleccion. Unico guardia de escritura."""
    return key in _BY_KEY


def is_valid_frame(key: str) -> bool:
    """True si la clave pertenece a la coleccion de marcos (o esta vacia).

    Vacio es valido y significa "sin marco": es la forma de quitarselo. Incluye
    los marcos de recompensa, que existen como clave aunque no se elijan a mano.
    """
    return key == "" or key in _FRAMES_BY_KEY


def frame_requires_verification(key: str) -> bool:
    """True si el marco es premium y exige una cuenta verificada."""
    f = _FRAMES_BY_KEY.get(key)
    return bool(f is not None and f.requires_verified)


def is_selectable_frame(key: str, *, verified: bool = False) -> bool:
    """True si la cuenta puede **elegir** ese marco desde su perfil.

    Los marcos de recompensa (``unlock`` no vacio) quedan fuera: los otorga una
    mision o el Salon de la Fama, no un clic. Los premium exigen verificacion.
    Vacio es elegible (quitarse el marco).
    """
    if key == "":
        return True
    f = _FRAMES_BY_KEY.get(key)
    if f is None or f.unlock:
        return False
    return not f.requires_verified or verified


def visible_frame(key: str, verified: bool) -> str:
    """Marco publico visible: oculta un premium si la cuenta no esta verificada.

    La verificacion se consulta en cada lectura. Asi, si un operador la retira,
    el marco deja de mostrarse sin borrar la eleccion guardada.
    """
    if frame_requires_verification(key) and not verified:
        return ""
    return key


def resolve_frame(key: str) -> Frame | None:
    """Marco de ``key``, o ``None`` si no hay marco o la clave no existe.

    Una clave desconocida se degrada a "sin marco" en vez de fallar: una base
    editada a mano no debe romper la pagina, y el marco es decorativo.
    """
    return _FRAMES_BY_KEY.get(key)


def frame_style(key: str) -> str:
    """Estilo inline del aro del marco, o cadena vacia si no hay marco.

    Se devuelve como atributo ``style`` para aplicarlo sobre el contenedor del
    avatar en cualquier superficie (perfil, feed, comentarios) sin declarar una
    clase distinta por marco: el color es un dato de la coleccion.
    """
    f = resolve_frame(key)
    if f is None:
        return ""
    base = (
        f"box-shadow:0 0 0 3px rgba(10,11,14,.92),0 0 0 4.5px {f.ring},"
        f"0 0 20px 2px {f.glow}"
    )
    if f.art:
        base += f";--frame-art:url('{v2_url(f.art)}')"
    return f"{base};{f.extra}" if f.extra else base


#: Marcos con geometria propia (M106). El resto son aros circulares: no
#: declaran forma y su contenedor no recibe ``data-frame``, de modo que quedan
#: exactamente como estaban.
SHAPED_FRAMES = frozenset({"semanal", "mensual", "granmaestro"})


def frame_shape_attr(key: str) -> str:
    """Atributo ``data-frame`` para el contenedor del avatar, o cadena vacia.

    Lo reciben los marcos de recompensa con geometria y los marcos v2, que
    superponen su SVG al avatar. Una clave plana o desconocida devuelve cadena
    vacia, asi que no hay superficie nueva que validar.
    """
    frame = _FRAMES_BY_KEY.get(key)
    if key in SHAPED_FRAMES or (frame is not None and frame.art):
        return f' data-frame="{esc(key)}"'
    return ""


def resolve_avatar(key: str) -> Avatar:
    """Avatar de ``key``, o el de por defecto si la clave no existe.

    Una clave desconocida se resuelve en vez de fallar: una base editada a mano
    no debe romper la pagina, y el avatar es decorativo, no un dato de negocio.
    """
    return _BY_KEY.get(key, _BY_KEY[DEFAULT_AVATAR])


def _next_svg_uid() -> int:
    """Contador global para ids de SVG unicos dentro de una pagina.

    Un mismo avatar o sello puede repetirse muchas veces en una vista (una lista
    de perfiles, los comentarios de un post). Los ids de sus ``defs`` tienen que
    ser distintos o el navegador resuelve todos contra el primero.
    """
    global _SVG_UID
    _SVG_UID += 1
    return _SVG_UID


def reset_svg_uids() -> None:
    """Reinicia el contador de ids de SVG. Lo llama el middleware por peticion."""
    global _SVG_UID
    _SVG_UID = 0


def avatar_svg(key: str, *, size: int = 44, cls: str = "avsvg") -> str:
    """Dibuja un avatar de la coleccion, autocontenido y sin peticion.

    El lienzo es circular: se recorta con un ``clipPath`` en vez de redondear la
    caja con CSS, para que el recorte valga igual dentro de una insignia, de un
    chip del armazon o del avatar grande del perfil.

    Los ids del ``defs`` llevan un contador global unico. Antes se derivaban solo
    de la clave del avatar, asi que el mismo avatar repetido en una pagina
    (lista de perfiles, comentarios, seguidores) emitia varios ``id`` iguales: el
    navegador solo conserva el primero y los demas pasan a pintarse con el
    degradado y el recorte de aquel. El contador hace cada dibujo independiente.
    """
    a = resolve_avatar(key)
    if a.asset:
        return (
            f'<img class="{esc(cls)}" src="{noir_url(a.asset)}" width="{size}" '
            f'height="{size}" alt="" aria-hidden="true" loading="lazy" decoding="async">'
        )
    uniq = _next_svg_uid()
    gid = f"avg-{a.key}-{uniq}"
    cid = f"avc-{a.key}-{uniq}"
    hid = f"avh-{a.key}-{uniq}"
    return (
        f'<svg class="{esc(cls)}" viewBox="0 0 64 64" width="{size}" height="{size}" '
        f'aria-hidden="true"><defs><linearGradient id="{gid}" x1="0" y1="0" '
        f'x2="1" y2="1"><stop offset="0" stop-color="{a.c1}"/>'
        f'<stop offset="1" stop-color="{a.c2}"/></linearGradient>'
        f'<radialGradient id="{hid}" cx="0.36" cy="0.26" r="0.55">'
        '<stop offset="0" stop-color="#fff" stop-opacity=".55"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
        f'<clipPath id="{cid}"><circle cx="32" cy="32" r="32"/></clipPath></defs>'
        f'<g clip-path="url(#{cid})">'
        f'<rect width="64" height="64" fill="url(#{gid})"/>'
        # Brillo superior: sin el, la esfera se lee plana. Es una capa mas del
        # mismo dibujo, no un fichero externo (la CSP no permite peticiones).
        f'<rect width="64" height="64" fill="url(#{hid})"/>'
        f"{a.glyph}</g></svg>"
    )


def _fmt_date(value: object) -> str:
    """Fecha legible, o cadena vacia si el dato no existe.

    No se rellena con la fecha de hoy: una antiguedad inventada seria peor que
    un hueco, porque el usuario la leeria como un hecho de su cuenta.
    """
    if not value:
        return ""
    try:
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return str(value)
    return parsed.strftime("%d/%m/%Y")


def _days_since(value: object) -> int | None:
    """Dias completos desde una fecha ISO, o ``None`` si no hay fecha usable."""
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    delta = dt.datetime.now(dt.timezone.utc) - parsed
    return max(0, delta.days)


#: Escalones de progresion. El nivel se calcula con movimientos reales del libro
#: de creditos, no con una cifra decorativa: si el usuario no ha movido nada,
#: esta en el primer escalon y la barra lo dice.
_LEVELS: tuple[tuple[int, str], ...] = (
    (0, "Recluta"),
    (3, "Explorador"),
    (8, "Veterano"),
    (20, "Comandante"),
    (45, "Leyenda"),
)


def _level_for(movements: int) -> tuple[int, str, int, int]:
    """Devuelve ``(indice, nombre, actual, siguiente)`` del escalon alcanzado."""
    idx = 0
    for i, (need, _) in enumerate(_LEVELS):
        if movements >= need:
            idx = i
    name = _LEVELS[idx][1]
    current = _LEVELS[idx][0]
    nxt = _LEVELS[idx + 1][0] if idx + 1 < len(_LEVELS) else current
    return idx, name, current, nxt


def _level_card(movements: int, *, days: int | None) -> str:
    """Progresion de la cuenta, con la barra del escalon en curso."""
    idx, name, current, nxt = _level_for(movements)
    top = idx + 1 >= len(_LEVELS)
    if top:
        pct, hint = 100, "Escalon maximo alcanzado."
    else:
        span = max(1, nxt - current)
        pct = min(100, int(round((movements - current) * 100 / span)))
        hint = f"Faltan {nxt - movements} movimientos para el siguiente nivel."
    since = f"{days} dias en GRIID" if days is not None else "Cuenta nueva"
    return (
        '<section class="pcard">'
        + _phead(
            "Nivel GRIID",
            "chart",
            "emerald",
            right=f'<span class="ptag">{esc(name)}</span>',
        )
        + f'<div class="pbar" role="progressbar" aria-valuenow="{pct}" '
        f'aria-valuemin="0" aria-valuemax="100" aria-label="Progreso de nivel">'
        f'<span style="width:{pct}%"></span></div>'
        f'<p class="pdim" style="margin:8px 0 0">{esc(hint)} · {esc(since)}</p>'
        "</section>"
    )


def _rank_card(
    *, rank: dict | None, score: int, missing: int, span: int
) -> str:
    """Rango de actividad (M93), con su progreso hacia el escalon siguiente.

    El rango sale de lo que la cuenta ha hecho de verdad (publicar, seguidores,
    comentarios y likes dados), no de una compra. La barra solo aparece cuando
    hay un escalon por delante: en la cima, un porcentaje inventado seria
    decoracion, y aqui no se pinta lo que no existe.
    """
    if not rank:
        return ""
    label = str(rank.get("label") or "")
    color = str(rank.get("color") or "#e6c169")
    if span > 0:
        pct = min(100, max(0, int(round((span - missing) * 100 / span))))
        bar = (
            f'<div class="pbar" role="progressbar" aria-valuenow="{pct}" '
            f'aria-valuemin="0" aria-valuemax="100" aria-label="Progreso de rango">'
            f'<span style="width:{pct}%;background:{esc(color)}"></span></div>'
            f'<p class="pdim" style="margin:8px 0 0">Faltan {int(missing)} puntos de '
            "actividad para el siguiente rango.</p>"
        )
    else:
        bar = (
            '<p class="pdim" style="margin:8px 0 0">Rango maximo alcanzado. '
            "Se mantiene con la actividad.</p>"
        )
    return (
        '<section class="pcard">'
        + _phead(
            "Rango de actividad",
            "shieldstar",
            "gold",
            right=f'<span class="ptag" style="color:{esc(color)}">{esc(label)}</span>',
        )
        + f'<p class="pdim" style="margin:0 0 10px">Puntuacion de actividad: '
        f"<b>{int(score)}</b> · Se gana publicando, comentando y participando.</p>"
        + bar
        + "</section>"
    )


def _plan_card(*, can_send: bool, reason: str, remaining: str) -> str:
    """Estado del plan: hoy todas las cuentas de la web son gratuitas.

    No se inventa una membresia activa. ``users`` no guarda ninguna suscripcion
    ni compra, asi que el plan real de una cuenta es el gratuito, con sus
    limites publicados; los planes VIP se muestran como lo que son, la via de
    pago, y el enlace lleva a ``/planes``.
    """
    free = ("gift", "Bono de bienvenida", "20 creditos al registrarte")
    free2 = ("clock", "Envio gratuito", "1 cada hora, con tope diario")
    free3 = ("chart", "Consultas UID", "Limitadas por dia en el plan gratis")
    rows = "".join(
        f'<div class="prow"><span class="pk" style="display:flex;align-items:center;'
        f'gap:8px">{chrome.icon(icon)}{esc(label)}</span>'
        f'<span class="pval">{esc(value)}</span></div>'
        for icon, label, value in (free, free2, free3)
    )
    state = "Envio disponible" if can_send else esc(reason)
    if remaining:
        state = f"{state} · {esc(remaining)}"
    tiers = "".join(
        f'<a class="ptier" href="/planes">'
        + chrome.icon3d(icon, tone=chrome.tone_for(i), size="sm")
        + f"<b>{esc(p.name)}</b>"
        f"<span>${p.price_usd}</span>"
        f'<i>{_num(p.display_likes)} likes/dia</i></a>'
        for i, (p, icon) in enumerate(zip(current_plans(), ("bolt", "spark", "crown")))
    )
    return (
        '<section class="pcard">'
        + _phead(
            "Tu plan",
            "gift",
            "gold",
            right='<span class="ptag free">Gratis</span>',
        )
        + f'<div class="ptable">{rows}</div>'
        f'<p class="pdim" style="margin:10px 0 8px">{state}</p>'
        '<p class="pdim" style="margin:0 0 8px">Sube a VIP cuando quieras: los '
        "planes se pagan por separado y no cambian tu saldo de creditos.</p>"
        f'<div class="ptiers">{tiers}</div></section>'
    )


def _potenciar_card(
    *,
    csrf: str,
    can_send: bool,
    reason: str,
    remaining: str,
    balance: int,
    pool_line: str = "",
    days_line: str = "",
    days_bad: bool = False,
) -> str:
    """Caja "Potenciar cuenta": solo el ID, sin preguntar la region.

    Es la accion principal del perfil, asi que va compacta y con un degradado
    propio (violeta/cian) que la separa de las cajas doradas de identidad. La
    region ya no se pregunta: se detecta a partir del UID y, si la fuente no
    puede fijar una sola, se guarda como "no declarada", nunca adivinada. El
    consentimiento se recogio al crear la cuenta, asi que aqui no se repite.
    """
    cost = int(settings.send_cost_credits)
    likes = int(settings.send_likes)
    if can_send:
        action = (
            f'<button class="pbtn potgo" type="submit">'
            f"{chrome.icon('bolt')}Potenciar mi cuenta</button>"
        )
    else:
        action = (
            '<span class="pbtn potgo off" role="button" aria-disabled="true">'
            f"{chrome.icon('clock')}{esc(reason)}</span>"
        )
    return (
        '<section class="pcard potcard">'
        + _phead("Potenciar cuenta", "bolt", "violet", right='<span class="ptag">ID</span>')
        + '<p class="pdim potlead">Vamos a potenciar nuestra cuenta. Sube de nivel '
        "mientras interactuas; solo necesitas tu ID.</p>"
        '<form class="potform" method="post" action="/cuenta/envio">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<div class="field potfld"><label for="p_uid">ID de Free Fire</label>'
        '<input id="p_uid" name="uid" inputmode="numeric" required '
        'placeholder="123456789" autocomplete="off"></div>'
        '<p class="pdim potcost">La region se detecta automaticamente a partir del '
        "ID.</p>"
        f'<div class="potaction">{action}</div></form>'
        f'<p class="pdim potcost">{likes} likes · {cost} creditos · saldo {balance}'
        " · 1/hora, 3 al dia.</p>"
        + (f'<p class="pdim potpool">{esc(pool_line)}</p>' if pool_line else "")
        + (
            f'<p class="pdim potpool{" warn" if days_bad else ""}">{esc(days_line)}</p>'
            if days_line
            else ""
        )
        + "</section>"
    )


def _pool_capacity_line(user: dict) -> str:
    """Frase de capacidad del pool para el UID guardado (T-30).

    Es un hecho medido del pool, no una promesa: si no hay cuentas frescas lo
    dice tal cual. Un fallo al leerlo no rompe el perfil; se omite la linea.
    """
    try:
        from .boost import pool_agotamiento

        report = pool_agotamiento(clean_uid(user.get("game_uid", "")))
        return str(report.get("frase", ""))
    except Exception:
        return ""


def _pool_days_line(user: dict) -> tuple[str, bool]:
    """«Te quedan N dias a este ritmo» (T-36). ``(frase, es_cero)``.

    Se lee del pool real; un fallo omite la linea en vez de romper el perfil.
    """
    try:
        from .boost import autonomia

        report = autonomia(clean_uid(user.get("game_uid", "")))
        return str(report.get("frase", "")), report.get("estado") == "sin_pool"
    except Exception:
        return "", False


def describe_send_state(can_send: bool, reason: str, remaining: int) -> str:
    """Frase de estado del envio, con el mismo vocabulario que el panel.

    Se centraliza aqui para que ``/cuenta/perfil`` y ``/cuenta`` no puedan describir el
    mismo cooldown con dos textos distintos.
    """
    if can_send:
        return "Envio gratuito disponible ahora mismo."
    if reason == "cooldown_activo":
        mins = max(1, remaining // 60)
        return f"Cooldown activo: vuelve en unos {mins} min."
    if reason == "limite_diario":
        return "Limite diario de envios alcanzado."
    if reason == "creditos_insuficientes":
        return "Sin creditos suficientes para el proximo envio."
    return "Envio no disponible en este momento."


def _phead(title: str, icon: str, tone: str, *, right: str = "") -> str:
    """Encabezado de una caja del perfil, con icono 3D y contenido a la derecha.

    Centraliza el patron para que las ocho cajas del perfil no repitan el mismo
    marcado y todas reciban el icono con volumen del pase M91. El icono y el
    titulo van agrupados: ``.phead`` reparte el espacio entre los dos extremos,
    asi que sin agrupar el icono quedaria pegado a la izquierda y el titulo en
    medio.
    """
    return (
        f'<div class="phead"><span class="phgroup">'
        f'{chrome.icon3d(icon, tone=tone, size="sm")}'
        f"<h2>{esc(title)}</h2></span>{right}</div>"
    )


def _stat(label: str, value: str, *, tone: str = "") -> str:
    cls = f"pv {tone}" if tone else "pv"
    return (
        f'<div class="pstat"><span class="pk">{esc(label)}</span>'
        f'<span class="{cls}">{esc(value)}</span></div>'
    )


def _avatar_picker(current: str, *, csrf: str) -> str:
    """Rejilla de avatares. Cada uno es un boton POST que guarda su clave."""
    cells = []
    for a in AVATARS:
        on = " on" if a.key == current else ""
        cells.append(
            f'<form method="post" action="/cuenta/perfil/avatar" class="avcell{on}">'
            f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
            f'<input type="hidden" name="avatar" value="{esc(a.key)}">'
            f'<button type="submit" title="{esc(a.label)}" '
            f'aria-label="Elegir avatar {esc(a.label)}"'
            f'{" aria-current=\"true\"" if on else ""}>'
            f"{avatar_svg(a.key, size=44)}"
            f'<span class="avnm">{esc(a.label)}</span></button></form>'
        )
    return (
        '<section class="pcard">'
        + _phead(
            "Tu avatar",
            "user",
            "violet",
            right=f'<span class="ptag">{len(AVATARS)} estilos</span>',
        )
        + '<p class="pdim">Elige como quieres aparecer. Se guarda en tu cuenta al '
        "instante.</p>"
        f'<div class="avg grid">{ "".join(cells) }</div></section>'
    )


def _frame_picker(current: str, *, csrf: str, verified: bool = False) -> str:
    """Rejilla de marcos. Cada uno es un boton POST que guarda su clave.

    Incluye una celda "Sin marco" que envia el campo vacio: quitarse el marco es
    una eleccion legitima, no un estado sin salida.

    Los marcos de recompensa y los premium sin verificacion aparecen en la
    rejilla pero **bloqueados**: se ven (para que se entienda que existen y como
    se consiguen) pero no son un boton, y el servidor tampoco los aceptaria. Si
    el usuario lleva uno puesto, se marca como equipado.
    """
    cells = []
    for f in FRAMES:
        on = " on" if f.key == current else ""
        ring = f"box-shadow:0 0 0 3px rgba(10,11,14,.92),0 0 0 4.5px {f.ring}"
        if f.art:
            ring += f";--frame-art:url('{v2_url(f.art)}')"
        if f.extra:
            ring = f"{ring};{f.extra}"
        shape = frame_shape_attr(f.key)
        swatch = f'<span class="avfrm"{shape} style="{ring}">'
        if not f.extra:
            swatch += f'<span class="avfrm-in" style="background:{f.glow}"></span>'
        swatch += "</span>"
        lock_reason = f.unlock
        if f.requires_verified and not verified:
            lock_reason = "Solo cuentas verificadas."
        if lock_reason:
            cells.append(
                f'<div class="avcell locked{on}" title="{esc(lock_reason)}">'
                f"{swatch}"
                f'<span class="avnm">{esc(f.label)}</span>'
                f'<span class="avlock">{chrome.icon("lock")}{esc(lock_reason)}</span></div>'
            )
            continue
        cells.append(
            f'<form method="post" action="/cuenta/perfil/marco" class="avcell{on}">'
            f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
            f'<input type="hidden" name="frame" value="{esc(f.key)}">'
            f'<button type="submit" title="{esc(f.label)}" '
            f'aria-label="Elegir marco {esc(f.label)}"'
            f'{" aria-current=\"true\"" if on else ""}>'
            f"{swatch}"
            f'<span class="avnm">{esc(f.label)}</span></button></form>'
        )
    off = " on" if not current else ""
    cells.append(
        f'<form method="post" action="/cuenta/perfil/marco" class="avcell{off}">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        f'<input type="hidden" name="frame" value="">'
        f'<button type="submit" title="Sin marco" aria-label="Quitar el marco"'
        f'{" aria-current=\"true\"" if off else ""}>'
        '<span class="avfrm avfrm-off"></span>'
        '<span class="avnm">Sin marco</span></button></form>'
    )
    return (
        '<section class="pcard">'
        + _phead(
            "Marco del avatar",
            "star",
            "gold",
            right=f'<span class="ptag">{len(FRAMES)} estilos</span>',
        )
        + '<p class="pdim">El marco acompana a tu avatar en el perfil, el feed y '
        "los comentarios. Se guarda al instante.</p>"
        f'<div class="avg grid">{ "".join(cells) }</div></section>'
    )


def _noir_collection() -> str:
    """Muestra una seleccion del kit Noir: insignias y medallas ya dibujadas."""
    items = (
        ("badges/founder.svg", "Fundador", "Insignia"),
        ("badges/verified.svg", "Verificado", "Insignia"),
        ("badges/vip.svg", "VIP", "Insignia"),
        ("badges/creator.svg", "Creador", "Insignia"),
        ("medals/energy.svg", "Energia", "Medalla"),
        ("medals/silver.svg", "Plata", "Medalla"),
        ("medals/gold.svg", "Oro", "Medalla"),
        ("medals/crystal.svg", "Cristal", "Medalla"),
        ("v2/badges/badge-founder.svg", "Fundador v2", "Insignia"),
        ("v2/badges/badge-verified.svg", "Verificado v2", "Insignia"),
        ("v2/badges/badge-creator.svg", "Creador v2", "Insignia"),
        ("v2/badges/badge-elite.svg", "Élite v2", "Insignia"),
        ("v2/medals/medal-platinum.svg", "Platino", "Medalla"),
        ("v2/medals/medal-diamond.svg", "Diamante", "Medalla"),
        ("v2/medals/medal-ruby.svg", "Rubí", "Medalla"),
        ("v2/medals/medal-master.svg", "Maestro", "Medalla"),
    )
    chips = "".join(
        '<figure class="noir-chip">'
        + noir_img(path, cls="noir-chip-img", width=76, height=76)
        + f'<figcaption><b>{esc(label)}</b><span>{esc(kind)}</span></figcaption>'
        "</figure>"
        for path, label, kind in items
    )
    return (
        '<section class="pcard noir-shelf">'
        + _phead(
            "Coleccion Noir",
            "shieldstar",
            "gold",
            right='<span class="ptag">Kit visual</span>',
        )
        + '<p class="pdim">Insignias y medallas del nuevo kit visual. Se iran '
        "asociando a logros y temporadas sin cambiar tu cuenta.</p>"
        f'<div class="noir-shelf-grid">{chips}</div></section>'
    )


def _cover_picker(current: str, *, csrf: str) -> str:
    """Rejilla de portadas. Cada una es un boton POST que guarda su clave."""
    cells = []
    for c in COVERS:
        on = " on" if c.key == current else ""
        cells.append(
            f'<form method="post" action="/cuenta/perfil/portada" class="covcell{on}">'
            f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
            f'<input type="hidden" name="cover" value="{esc(c.key)}">'
            f'<button type="submit" title="{esc(c.label)}" '
            f'aria-label="Elegir portada {esc(c.label)}"'
            f'{" aria-current=\"true\"" if on else ""}>'
            f"{cover_svg(c.key)}"
            f'<span class="covnm">{esc(c.label)}</span></button></form>'
        )
    return (
        '<section class="pcard">'
        + _phead(
            "Tu portada",
            "eye",
            "cyan",
            right=f'<span class="ptag">{len(COVERS)} disenos</span>',
        )
        + '<p class="pdim">Elige el banner que quieres que te represente. Se aplica '
        "al instante y se guarda en tu cuenta.</p>"
        f'<div class="covgrid">{"".join(cells)}</div></section>'
    )


def _bio_editor(user: dict, *, csrf: str) -> str:
    """Editor de la descripcion. Vacia = se vuelve a la de fabrica."""
    current = " ".join(str(user.get("bio", "") or "").split())
    hint = (
        '<p class="pdim">Ahora mismo se muestra la descripcion de fabrica. Escribe '
        "la tuya y la sustituira.</p>"
        if is_default_bio(user)
        else ""
    )
    return (
        '<section class="pcard">'
        + _phead(
            "Sobre mi",
            "mail",
            "rose",
            right=f'<span class="ptag">{len(current)}/{MAX_BIO_LENGTH}</span>',
        )
        + hint
        + '<form method="post" action="/cuenta/perfil/bio" class="bioform">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<label class="sr" for="pbio">Descripcion del perfil</label>'
        f'<textarea id="pbio" name="bio" rows="3" maxlength="{MAX_BIO_LENGTH}" '
        f'placeholder="{esc(DEFAULT_BIO)}" '
        'aria-describedby="biohelp">'
        f"{esc(current)}</textarea>"
        f'<p class="pdim" id="biohelp">Se ve en tu perfil. Dejalo vacio para volver '
        f"a la descripcion por defecto. Maximo {MAX_BIO_LENGTH} caracteres.</p>"
        '<button class="pbtn" type="submit">Guardar descripcion</button>'
        "</form></section>"
    )


def _select(
    name: str, label: str, options: tuple[tuple[str, str], ...], current: str, *, icon: str
) -> str:
    """Un desplegable de la ficha. La primera opcion vacia significa "sin dato"."""
    opts = [f'<option value=""{" selected" if not current else ""}>Sin indicar</option>']
    for value, text in options:
        sel = " selected" if value == current else ""
        opts.append(f'<option value="{esc(value)}"{sel}>{esc(text)}</option>')
    return (
        f'<div class="pfcell"><label for="pf-{esc(name)}">{chrome.icon(icon)}'
        f"<span>{esc(label)}</span></label>"
        f'<select id="pf-{esc(name)}" name="{esc(name)}">{"".join(opts)}</select></div>'
    )


def _text_field(
    name: str,
    label: str,
    value: str,
    *,
    icon: str,
    placeholder: str = "",
    maxlength: int = 60,
    inputmode: str = "",
) -> str:
    """Un campo de texto de la ficha."""
    im = f' inputmode="{esc(inputmode)}"' if inputmode else ""
    return (
        f'<div class="pfcell"><label for="pf-{esc(name)}">{chrome.icon(icon)}'
        f"<span>{esc(label)}</span></label>"
        f'<input id="pf-{esc(name)}" name="{esc(name)}" type="text" '
        f'value="{esc(value)}" maxlength="{maxlength}"{im} '
        f'placeholder="{esc(placeholder)}"></div>'
    )


def _player_editor(user: dict, *, csrf: str) -> str:
    """Ficha de jugador: pais, estilo, modo, escuadra y UID declarado.

    Todo son listas cerradas o texto corto, y todo es opcional: un campo vacio
    se muestra como "sin indicar" en vez de inventar un valor. Nada de esto se
    usa para consultar la fuente; es la carta de presentacion del perfil.
    """
    country = str(user.get("country", "") or "").upper()
    style = str(user.get("play_style", "") or "")
    mode = str(user.get("main_mode", "") or "")
    squad = str(user.get("squad", "") or "")
    uid = str(user.get("game_uid", "") or "")
    return (
        '<section class="pcard">'
        + _phead(
            "Ficha de jugador",
            "crosshair",
            "cyan",
            right='<span class="ptag">Opcional</span>',
        )
        + '<p class="pdim">Estos datos visten tu perfil. Los que dejes sin indicar '
        "no se muestran, y puedes cambiarlos o borrarlos cuando quieras.</p>"
        '<form method="post" action="/cuenta/perfil/datos" class="pfform">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<div class="pfgrid">'
        + _select("country", "País", COUNTRIES, country, icon="shield")
        + _select("play_style", "Estilo de juego", PLAY_STYLES, style, icon="bolt")
        + _select("main_mode", "Modo principal", MAIN_MODES, mode, icon="crosshair")
        + _text_field(
            "squad",
            "Escuadra o equipo",
            squad,
            icon="heart",
            placeholder="Nombre de tu equipo",
            maxlength=MAX_SQUAD_LENGTH,
        )
        + _text_field(
            "game_uid",
            "UID de Free Fire",
            uid,
            icon="user",
            placeholder="Solo números",
            maxlength=MAX_UID_LENGTH,
            inputmode="numeric",
        )
        + "</div>"
        '<button class="pbtn" type="submit">Guardar ficha</button>'
        "</form></section>"
    )


def _chips(user: dict) -> str:
    """Tira de datos de la ficha que si estan puestos. Vacia si no hay ninguno."""
    pairs = (
        ("shield", "País", country_name(user.get("country", ""))),
        ("bolt", "Estilo", style_name(user.get("play_style", ""))),
        ("crosshair", "Modo", mode_name(user.get("main_mode", ""))),
        ("heart", "Escuadra", str(user.get("squad", "") or "")),
        ("user", "UID", str(user.get("game_uid", "") or "")),
    )
    items = "".join(
        f'<li class="pfchip">{chrome.icon(icon)}'
        f'<span class="pfchip-k">{esc(label)}</span>'
        f"<b>{esc(value)}</b></li>"
        for icon, label, value in pairs
        if value
    )
    return f'<ul class="pfchips">{items}</ul>' if items else ""


def _info_card(user: dict, *, balance: int, movements: int) -> str:
    """Ficha de identidad: correo, alta, ultimo acceso y actividad."""
    email = str(user.get("email", ""))
    created = _fmt_date(user.get("created_at"))
    last_login = _fmt_date(user.get("last_login_at"))
    rows = [
        ("Correo", email),
        ("Miembro desde", created or "Sin registro"),
        ("Ultimo acceso", last_login or "Primera sesion"),
        ("Movimientos", str(movements)),
    ]
    body = "".join(
        f'<div class="prow"><span class="pk">{esc(k)}</span>'
        f'<span class="pval">{esc(v)}</span></div>'
        for k, v in rows
    )
    return (
        '<section class="pcard">'
        + _phead(
            "Tu cuenta",
            "shieldstar",
            "emerald",
            right=f'<span class="ptag">{esc(str(balance))} creditos</span>',
        )
        + f'<div class="ptable">{body}</div></section>'
    )


def _actions(*, csrf: str) -> str:
    """Accesos rapidos a lo que el usuario puede hacer con su cuenta."""
    links = (
        ("crown", "Planes VIP", "/planes"),
        ("chart", "Consultar un UID", "/consulta"),
        ("cart", "Tienda / API", "/vendedores"),
        ("shield", "Privacidad", "/privacidad"),
    )
    cells = "".join(
        f'<a class="pact" href="{esc(href)}">'
        + chrome.icon3d(icon, tone=chrome.tone_for(i), size="sm")
        + f"<span>{esc(label)}</span></a>"
        for i, (icon, label, href) in enumerate(links)
    )
    return (
        '<section class="pcard">'
        + _phead("Accesos", "bolt", "violet")
        + f'<div class="pacts">{cells}</div></section>'
    )


def _logout(csrf: str) -> str:
    return (
        '<section class="pcard pout">'
        + _phead("Sesion", "lock", "rose")
        + '<p class="pdim">Cerrar la sesion borra la cookie de esta cuenta en este '
        "navegador. Tu saldo y tu historial se conservan.</p>"
        '<form method="post" action="/cuenta/salir">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        '<button class="pbtn danger" type="submit">'
        + chrome.icon("logout")
        + "Salir de la seccion</button></form></section>"
    )


def _privacy_card(user: dict, *, csrf: str) -> str:
    """Control de perfil restringido (estilo Facebook): oculta la cara publica.

    Un perfil restringido no desaparece de la base ni se borra: deja de pintarse
    para terceros en ``/u/{id}`` y el directorio. El aviso explica exactamente que
    se oculta y que no, porque una promesa vaga ("tu privacidad") no informa.
    """
    is_private = bool(user.get("is_private"))
    state = (
        '<span class="ptag warn">Restringido</span>'
        if is_private
        else '<span class="ptag ok">Publico</span>'
    )
    # El boton dice la accion contraria al estado actual, que es lo que espera
    # quien lo pulsa: si esta publico, ofrece restringir, y al reves. El campo
    # oculto lleva el estado *destino*, no el actual.
    next_value = "" if is_private else "on"
    label = "Hacer mi perfil publico" if is_private else "Restringir mi perfil"
    hint = (
        "Ahora mismo tu ficha no se muestra a terceros: quien abra tu perfil "
        "publico vera un aviso en vez de tus datos."
        if is_private
        else "Ahora mismo cualquiera con el enlace puede ver tu ficha publica y "
        "las publicaciones que hayas difundido."
    )
    return (
        '<section class="pcard" id="privacidad">'
        + _phead("Perfil restringido", "shield", "violet", right=state)
        + f'<p class="pdim">{hint}</p>'
        '<form method="post" action="/cuenta/perfil/privacidad" class="bioform">'
        f'<input type="hidden" name="csrf_token" value="{esc(csrf)}">'
        f'<input type="hidden" name="private" value="{esc(next_value)}">'
        f'<button class="pbtn" type="submit">{esc(label)}</button>'
        "</form></section>"
    )


def profile_page(
    *,
    csrf: str,
    user: dict,
    balance: int,
    movements: int,
    ledger: list[dict],
    can_send: bool = True,
    reason: str = "",
    remaining: str = "",
    message: str = "",
    message_kind: str = "",
    social: dict[str, int] | None = None,
    rank: dict | None = None,
    rank_score: int = 0,
    rank_missing: int = 0,
    rank_span: int = 0,
    notifications: list[dict] | None = None,
    unread: int = 0,
) -> str:
    """Render de ``/cuenta/perfil``. Requiere sesion: el llamante ya la ha verificado."""
    current = str(user.get("avatar", "")) or DEFAULT_AVATAR
    avatar = resolve_avatar(current)
    frame_key = visible_frame(str(user.get("frame", "")), bool(user.get("is_verified")))
    frame_css = frame_style(frame_key)
    frame_attr = f' style="{frame_css}"' if frame_css else ""
    frame_shape = frame_shape_attr(frame_key)
    cover = str(user.get("cover", "")) or DEFAULT_COVER
    nick = nickname_for(user)
    days = _days_since(user.get("created_at"))
    bio = bio_for(user)
    custom_bio = not is_default_bio(user)
    full_name = " ".join(
        p for p in (str(user.get("first_name", "")), str(user.get("last_name", ""))) if p
    ).strip()
    # El identificador publico es el ``@`` editable de la cuenta; si una cuenta
    # antigua aun no tiene uno, se deriva del apodo, nunca del correo.
    handle = str(user.get("handle") or "").strip() or _public_handle(nick)
    _idx, level_name, _cur, _nxt = _level_for(movements)

    recent = ""
    for entry in ledger[:6]:
        amount = int(entry.get("amount", 0))
        sign = "+" if amount >= 0 else ""
        recent += (
            '<li class="plit">'
            f'<span class="plr">{esc(entry.get("reason", ""))}</span>'
            f'<span class="pla {"ok" if amount >= 0 else "warn"}">'
            f"{sign}{amount}</span></li>"
        )
    if not recent:
        recent = (
            '<li class="plit empty">Sin movimientos todavia. Gana monedas para '
            "empezar.</li>"
        )

    notice = (
        f'<div class="note {esc(message_kind)}">{esc(message)}</div>' if message else ""
    )

    # Cabecera de red social con contadores *reales*. Se pintan solo los que
    # tienen una fuente medida: publicaciones, difundidas, likes entregados y,
    # desde M92, el grafo de seguir (que ya existe y mueve sus contadores).
    stats = social or {}
    social_row = ""
    if stats:
        social_row = (
            '<div class="pfsocial">'
            + _stat("Publicaciones", str(int(stats.get("posts", 0))))
            + _stat("En el feed", str(int(stats.get("in_feed", 0))))
            + _stat("Seguidores", str(int(stats.get("followers", 0))))
            + _stat("Siguiendo", str(int(stats.get("following", 0))))
            + _stat("Likes entregados", str(int(stats.get("likes", 0))), tone="gold")
            + "</div>"
        )

    return (
        chrome.head(
            "GRIID.online — Mi perfil",
            body_attrs=' data-noir="perfiles"',
            description="Tu perfil en GRIID.online: identidad, actividad y ajustes.",
        )
        + chrome.header(
            active="perfiles", user=user,
            notifications=notifications, unread=unread,
        )
        + '<div class="wrap pfw">'
        + notice
        # Cabecera de red social: portada a sangre, avatar circular con anillo
        # neon y, debajo, la identidad. El avatar se monta sobre la portada
        # (margen negativo) para que las dos piezas lean como una sola.
        + '<section class="pfhero">'
        + f'<div class="pfcover">{cover_svg(cover)}'
        '<span class="pfcover-veil" aria-hidden="true"></span>'
        f'<span class="pfcover-tag">{esc(resolve_cover(cover).label)}</span></div>'
        + '<div class="pfid">'
        + f'<span class="pfav"{frame_shape}{frame_attr}>{avatar_svg(current, size=96)}</span>'
        + '<div class="pfwho">'
        + f'<h1 class="pfname">{esc(nick)}'
        + (_verified_mark(user) if user.get("is_verified") else "")
        + (f'<span class="pfhandle">@{esc(handle)}</span>' if handle else "")
        + "</h1>"
        + f'<p class="pfmeta">{esc(avatar.label)} · Nivel {esc(level_name)}'
        + (f" · {days} dias en GRIID" if days is not None else "")
        + "</p>"
        + (
            f'<p class="pffull">{esc(full_name)}</p>' if full_name else ""
        )
        + "</div></div>"
        + f'<p class="pfbio{" factory" if not custom_bio else ""}">{esc(bio)}</p>'
        + _chips(user)
        + social_row
        + '<div class="pfstats">'
        + _stat("Creditos", str(balance), tone="gold")
        + _stat("Movimientos", str(movements))
        + _stat("Alta", _fmt_date(user.get("created_at")) or "—")
        + _stat("Nivel", level_name, tone="neon")
        + "</div>"
        + "</section>"
        + _bio_editor(user, csrf=csrf)
        + '<div id="preferencias"></div>'
        + _player_editor(user, csrf=csrf)
        + '<div id="personalizacion"></div>'
        + _cover_picker(cover, csrf=csrf)
        + _avatar_picker(current, csrf=csrf)
        + _frame_picker(frame_key, csrf=csrf, verified=bool(user.get("is_verified")))
        + _noir_collection()
        + _level_card(movements, days=days)
        + _rank_card(
            rank=rank,
            score=rank_score,
            missing=rank_missing,
            span=rank_span,
        )
        + _potenciar_card(
            csrf=csrf,
            can_send=can_send,
            reason=reason,
            remaining=remaining,
            balance=balance,
            pool_line=_pool_capacity_line(user),
            days_line=_pool_days_line(user)[0],
            days_bad=_pool_days_line(user)[1],
        )
        + _plan_card(can_send=can_send, reason=reason, remaining=remaining)
        + '<section class="pcard">'
        + _phead(
            "Actividad reciente",
            "clock",
            "gold",
            right='<a class="plink" href="/cuenta">Ver todo</a>',
        )
        + f'<ul class="plist">{recent}</ul></section>'
        + _info_card(user, balance=balance, movements=movements)
        + _privacy_card(user, csrf=csrf)
        + _actions(csrf=csrf)
        + _logout(csrf)
        + "</div>"
        + chrome.footer()
        + "</body></html>"
    )


__all__ = [
    "AVATARS",
    "COUNTRIES",
    "COVERS",
    "FRAMES",
    "MAIN_MODES",
    "PLAY_STYLES",
    "DEFAULT_AVATAR",
    "DEFAULT_BIO",
    "DEFAULT_COVER",
    "MAX_BIO_LENGTH",
    "MAX_COVER_KEY",
    "MAX_FRAME_KEY",
    "MAX_SQUAD_LENGTH",
    "MAX_UID_LENGTH",
    "avatar_svg",
    "bio_for",
    "clean_squad",
    "clean_uid",
    "country_name",
    "cover_svg",
    "frame_shape_attr",
    "frame_style",
    "is_default_bio",
    "is_valid_avatar",
    "is_valid_country",
    "is_valid_cover",
    "is_valid_frame",
    "is_valid_mode",
    "is_valid_style",
    "mode_name",
    "nickname_for",
    "profile_page",
    "resolve_avatar",
    "resolve_cover",
    "resolve_frame",
    "style_name",
]
