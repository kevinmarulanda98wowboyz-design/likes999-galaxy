"""M62B — The "clan method": what the evidence actually supports.

The user's hypothesis is that a clan is created and many accounts are added to
"enable or feed" a like system. The M62B evidence supports a **narrower** claim,
and this module keeps the difference explicit instead of promoting a guess to a
fact.

What the evidence supports (see ``docs/MISSION62B_VIDEO_FORENSICS.md``):

* The **TCP guest-protocol** bots (e.g. ``khawarahemad/fflikebot``) do not use a
  clan at all. They hold a **pool of guest accounts**, each with an access token,
  and fire the like request once per token, rotating **proxies** between calls.
  There, "many accounts" = a token pool, and the clan is irrelevant.

* The **HL Gaming** provider's public page offers five months of API access in
  exchange for **50+ valid Free Fire guest account files**. That is an account
  pool used as *barter*, again not a clan.

* A clan, where it appears, is **read as profile data** (``clanBasicInfo`` in the
  REST profile; a clan block in the TCP profile). Nothing in the evidence shows
  a clan granting eligibility, a quota, or an identifier for like operations.

So the honest model is: accounts (guest tokens) can be a **resource pool** for
some unlicensed mechanisms; a clan is, in the evidence, an **organisational label
and a profile field**, not a documented prerequisite. This module states both,
each with its evidence level, and never merges them.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Evidence strength, reusing the catalog's vocabulary for consistency.
DEMOSTRADO = "demostrado"
HIPOTESIS = "hipotesis_plausible"
SIN_EVIDENCIA = "sin_evidencia"


@dataclass(frozen=True)
class Claim:
    """One statement about the method, with its evidence level and source."""

    statement: str
    level: str
    source: str
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "statement": self.statement,
            "level": self.level,
            "source": self.source,
            "detail": self.detail,
        }


def method_claims() -> list[Claim]:
    """Every claim the mission asks about, each with its real evidence level."""
    return [
        Claim(
            statement="Un pool de cuentas puede alimentar un envio de likes",
            level=DEMOSTRADO,
            source="github.com/khawarahemad/fflikebot (like_routes.py)",
            detail=(
                "El bot guarda tokens por region y envia una peticion de like por "
                "token; los fallidos se reintentan. No usa ningun clan."
            ),
        ),
        Claim(
            statement="El pool se usa rotando proxies entre peticiones",
            level=DEMOSTRADO,
            source="github.com/khawarahemad/fflikebot (PROXIES, send_likes)",
            detail="Lista de proxies SOCKS4 y un proxy distinto por lote.",
        ),
        Claim(
            statement="Un proveedor pide cuentas invitado como pago",
            level=DEMOSTRADO,
            source="hlgamingofficial.com/p/free-fire-likes-generator-api.html",
            detail=(
                "Ofrece 5 meses gratis por 50+ archivos de cuentas invitado validas."
            ),
        ),
        Claim(
            statement="El clan es un requisito de elegibilidad para enviar likes",
            level=SIN_EVIDENCIA,
            source="ninguna fuente lo documenta",
            detail="Ningun contrato publico ni guion revisado condiciona el like al clan.",
        ),
        Claim(
            statement="El clan aporta una cuota o un identificador de operacion",
            level=SIN_EVIDENCIA,
            source="ninguna fuente lo documenta",
            detail="Las cuotas vistas dependen de la clave del proveedor, no del clan.",
        ),
        Claim(
            statement="El clan aparece como dato de perfil (lectura)",
            level=DEMOSTRADO,
            source="developers.freefirecommunity.com/api/v1/info; guest_protocol.parse_info",
            detail="clanBasicInfo (REST) y bloque de clan (TCP) son campos de perfil.",
        ),
        Claim(
            statement="Los miembros del clan son las cuentas que emiten los likes",
            level=HIPOTESIS,
            source="video A (clips de gremio) + pool de tokens",
            detail=(
                "Plausible en algunos botones, pero ningun guion revisado une "
                "'miembro de clan' con 'token que envia un like'."
            ),
        ),
        Claim(
            statement="La clave la genera el desarrollador de la app",
            level=DEMOSTRADO,
            source="video B (Flask en Termux) + api_keys internas",
            detail=(
                "La clave del backend propio la emite el propio backend; no "
                "autoriza nada sobre Free Fire."
            ),
        ),
        Claim(
            statement="Una clave de proveedor autoriza modificar likes",
            level=SIN_EVIDENCIA,
            source="contratos publicos de proveedor",
            detail=(
                "Las claves de proveedor consumen su cuota; no son un permiso de "
                "Garena ni del titular del UID."
            ),
        ),
    ]


def demonstrated() -> list[Claim]:
    return [c for c in method_claims() if c.level == DEMOSTRADO]


def hypotheses() -> list[Claim]:
    return [c for c in method_claims() if c.level == HIPOTESIS]


def unevidenced() -> list[Claim]:
    return [c for c in method_claims() if c.level == SIN_EVIDENCIA]


__all__ = [
    "DEMOSTRADO",
    "HIPOTESIS",
    "SIN_EVIDENCIA",
    "Claim",
    "demonstrated",
    "hypotheses",
    "method_claims",
    "unevidenced",
]
