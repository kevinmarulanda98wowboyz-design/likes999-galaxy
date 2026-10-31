"""M62 — Provider discovery catalog.

A structured, evidence-first record of the services investigated for a possible
integration. Every entry keeps: who the operator is, the exact URL, the date it
was observed, the licence (when one exists), the HTTP methods, authentication,
regions, limits, errors and — most importantly — a **verification level**.

The levels are strict on purpose:

* ``documentado``  — the operator publishes a contract we could read.
* ``observado``    — we fetched a public page and it answered (no writes).
* ``reportado``    — a third party claims it; we did not confirm it.
* ``no_verificado``— no evidence at all.

Nothing here is "verificado" in the sense of a consented before/after delivery:
that requires a real dispatch, which this project keeps disabled. An entry being
``documentado`` never means "authorized to integrate".
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..brand import BRAND

#: Verification levels, strongest first. Never inflated.
LEVELS = ("documentado", "observado", "reportado", "no_verificado")

#: What kind of thing the entry is.
KINDS = ("api_publica", "bot_telegram", "repositorio", "canal_publico", "sitio_web")


@dataclass(frozen=True)
class Evidence:
    """One dated observation, with its source URL."""

    url: str
    observed_at: str
    what: str

    def to_dict(self) -> dict:
        return {"url": self.url, "observed_at": self.observed_at, "what": self.what}


@dataclass(frozen=True)
class ProviderRecord:
    """One investigated service, with everything needed to judge it."""

    key: str
    name: str
    kind: str
    operator: str
    level: str
    license: str = ""
    methods: tuple[str, ...] = ()
    auth: str = ""
    regions: tuple[str, ...] = ()
    limits: str = ""
    errors: tuple[str, ...] = ()
    evidence: tuple[Evidence, ...] = ()
    integrates_today: bool = False
    note: str = ""

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "name": self.name,
            "kind": self.kind,
            "operator": self.operator,
            "level": self.level,
            "license": self.license,
            "methods": list(self.methods),
            "auth": self.auth,
            "regions": list(self.regions),
            "limits": self.limits,
            "errors": list(self.errors),
            "evidence": [e.to_dict() for e in self.evidence],
            "integrates_today": self.integrates_today,
            "note": self.note,
        }


#: The date of the M62 public observation pass.
SEEN = "2026-10-29"


def catalog() -> list[ProviderRecord]:
    """The investigated providers, as observed on 2026-10-29.

    Only public, read-only pages were fetched. No write endpoint was called, no
    account was created and no credential was used.
    """
    return [
        ProviderRecord(
            key="fflike_thoryx",
            name="THORYXFF / fflike.in",
            kind="api_publica",
            operator="THORYXFF (fflike.in)",
            level="documentado",
            license="Sin licencia publicada; uso por cupon",
            methods=("POST", "GET"),
            auth="cupon (campo 'coupon'); sin clave de API",
            regions=("IND", "BD", "ME"),
            limits=(
                "Los likes se descuentan del saldo del cupon; no se publica "
                "cuota diaria por UID."
            ),
            errors=(
                "TOKEN EXPIRED (cupon a 0 o inexistente)",
                "Region not available",
                "Missing fields",
                "API Error. Try later.",
            ),
            evidence=(
                Evidence("https://fflike.in/api-docs", SEEN, "Contrato publico: POST /api/send, GET /api/check-coupon; esquema de respuesta con LikesbeforeCommand/LikesafterCommand/LikesUsed/CouponRemaining."),
            ),
            integrates_today=False,
            note=(
                "Documentacion real y esquema de respuesta verificable, pero las "
                "regiones publicadas son IND/BD/ME: no cubren BR/SAC/US/NA. "
                "Ademas exige un cupon comprado. No se integra."
            ),
        ),
        ProviderRecord(
            key="emon_axc",
            name="EMON AXC (api.freefirelike.com)",
            kind="api_publica",
            operator="EMON AXC (anonimo)",
            level="documentado",
            license="Sin ToS publicos de reventa; modelo de revendedor",
            methods=("GET", "POST"),
            auth="clave de API 'key' (max 64)",
            regions=("BD", "NP", "SG", "MENA", "PK", "TH", "VN", "TW", "ID", "EU", "CIS"),
            limits="Limites por clave (dailyLimit); paquetes configurables por el administrador.",
            errors=(
                "Invalid Key (HTTP 404)",
                "Auth failures (HTTP 401)",
                "Pack not exist",
            ),
            evidence=(
                Evidence("https://api.freefirelike.com/docs", SEEN, "Referencia publica: GET /like, /track, /details, /states, /statesraw, /api/stats/time_series, POST /api/logs/{id}/resend."),
                Evidence("https://api.freefirelike.com/", SEEN, "Portada activa: paquetes, programacion por dias, recuperacion por backup."),
            ),
            integrates_today=False,
            note=(
                "Documentacion clara, pero regiones sin solapamiento con nuestra "
                "allowlist (BR/SAC/US/NA) y sin autorizacion publicada. Ya "
                "documentado en docs/EMON-AXC-RESEARCH.md."
            ),
        ),
        ProviderRecord(
            key="hl_gaming",
            name="HL Gaming Official",
            kind="api_publica",
            operator="HL Gaming Official",
            level="documentado",
            license="Suscripcion de pago; whitelisting de dominio obligatorio",
            methods=("GET", "POST"),
            auth="useruid + api key (case-sensitive) + dominio en allowlist",
            regions=("IND", "EU", "NP", "BD", "SG", "ME", "TH", "VN", "ID", "TW", "RU", "PK", "US"),
            limits="Hasta 100 likes/dia por UID; plan gratuito limitado a 25 solicitudes/dia.",
            errors=(
                "401 Missing parameters",
                "403 Auth Failed",
                "403 Not Allowed (dominio no permitido)",
                "429 Quota exceeded",
                "500 Something went wrong",
            ),
            evidence=(
                Evidence("https://www.hlgamingofficial.com/p/free-fire-likes-generator-api.html", SEEN, "Esquema publico: result{LikesAfterCommand, LikesBeforeCommand, LikesGivenByAPI, PlayerNickname, TokensUsed, UID, status} + usage{usedToday, dailyLimit, remainingToday}. Ejemplo con status=2 (ya reclamado en 24h)."),
            ),
            integrates_today=False,
            note=(
                "Unico candidato publico que incluye US en su tabla de regiones y "
                "publica un esquema con before/after. Pero exige useruid + api key "
                "de pago, whitelisting de dominio y no publica clausula de "
                "autorizacion para integrar. No se integra."
            ),
        ),
        ProviderRecord(
            key="ff_community",
            name="Free Fire Community API Hub",
            kind="api_publica",
            operator="developers.freefirecommunity.com",
            level="documentado",
            license="Servicio con planes (Pricing/Shop); sin ToS de integracion leidos",
            methods=("GET",),
            auth="header x-api-key o parametro key",
            regions=("sg", "ind", "br"),
            limits="No publicado en la pagina de docs.",
            errors=(),
            evidence=(
                Evidence("https://developers.freefirecommunity.com/en/docs", SEEN, "GET /api/v1/info (region, uid), estadisticas, assets, wishlist, ban status. NO publica endpoint de likes."),
            ),
            integrates_today=False,
            note=(
                "Sirve LECTURA de perfil/estadisticas (util para verificar identidad) "
                "pero NO publica escritura de likes. Su region incluye 'br'. "
                "Candidato solo como fuente de LECTURA si se autoriza."
            ),
        ),
        ProviderRecord(
            key="minister_likes",
            name="MINISTER LIKES GROUP",
            kind="bot_telegram",
            operator="@minister_69 (grupo); canal @minister_6T9",
            level="observado",
            license="Sin licencia; venta por DM",
            methods=(),
            auth="Telegram; compra por DM al operador",
            regions=("BD",),
            limits="Oferta publica: 220 likes/dia; paquetes por dias (15/30/60/90/182).",
            errors=(),
            evidence=(
                Evidence("https://t.me/minister_likes", SEEN, "1 691 miembros; descripcion: 'OWNER @minister_69 ... Purchase Daily 220 Likes'."),
                Evidence("https://t.me/s/minister_6T9", SEEN, "Mensaje publico de oferta 'Special Offer For BD Server' con paquetes de dias y precio en Taka."),
            ),
            integrates_today=False,
            note=(
                "Servicio humano de venta, no una API. No publica endpoints, "
                "comandos ni documentacion tecnica. Solo evidencia de que el "
                "mercado existe y de que la region ofrecida es BD."
            ),
        ),
        ProviderRecord(
            key="freelikes_ff",
            name="AUTO LIKES",
            kind="canal_publico",
            operator="Seller @S_ZU_01",
            level="observado",
            license="Sin licencia; pago por Binance/ATM",
            methods=(),
            auth="Telegram",
            regions=("todas (afirmado por el canal)",),
            limits="No publicado.",
            errors=(),
            evidence=(
                Evidence("https://t.me/freelikes_ff", SEEN, "1 054 miembros; descripcion: 'Seller @S_ZU_01 ... likes support all regions ! Payment Binance, ATM'."),
            ),
            integrates_today=False,
            note=(
                "Canal de venta. 'Soporta todas las regiones' es una AFIRMACION "
                "del vendedor, no un hecho comprobado. No hay API ni contrato."
            ),
        ),
        ProviderRecord(
            key="paglu_bot",
            name="Free-Fire-Like-Bot (itz-paglu)",
            kind="repositorio",
            operator="itz-paglu (GitHub)",
            level="observado",
            license="Sin licencia (GitHub: license=None) -> no reutilizable legalmente",
            methods=(),
            auth="BOT_TOKEN de BotFather (variable de entorno)",
            regions=("se pasa por comando: /like <region> <uid>",),
            limits="Limite diario en memoria por usuario.",
            errors=(),
            evidence=(
                Evidence("https://github.com/itz-paglu/Free-Fire-Like-Bot", SEEN, "README y main.py: el codigo NO implementa el envio; llama a 'https://your-free-fire-like-api-domain/like?uid=...&server_name=...' (placeholder)."),
                Evidence("https://raw.githubusercontent.com/itz-paglu/Free-Fire-Like-Bot/HEAD/main.py", SEEN, "Unica URL de envio es un marcador de posicion; el bot es una capa de Telegram sobre una API externa que hay que aportar."),
            ),
            integrates_today=False,
            note=(
                "Evidencia negativa util: los bots publicos de Telegram NO suelen "
                "tener el motor de likes; envuelven una API de terceros. Sin "
                "licencia -> no se copia codigo."
            ),
        ),
        ProviderRecord(
            key="nyckson_likesff",
            name="nyckson06/likesff-v2 (rexapi)",
            kind="repositorio",
            operator="nyckson06 / @Regiis7x",
            level="observado",
            license="MIT (repo)",
            methods=("GET",),
            auth="ninguna (sin token)",
            regions=("la que devuelve el jugador",),
            limits="limite_diario indicado en la respuesta.",
            errors=(),
            evidence=(
                Evidence("https://raw.githubusercontent.com/nyckson06/likesff-v2/HEAD/README.md", SEEN, "Endpoint GET https://botlikesff.rexapi.com.br/api/v2/likes?uid=UID; respuesta JSON con likes.antes/depois/adicionados."),
            ),
            integrates_today=False,
            note=(
                "El repositorio (MIT) es solo documentacion; el servicio real vive "
                "en rexapi.com.br y no se ha llamado. Sin autorizacion ni regiones "
                "publicadas. No se integra."
            ),
        ),
        ProviderRecord(
            key="railway",
            name="Railway (infraestructura)",
            kind="sitio_web",
            operator="Railway Corp.",
            level="observado",
            license="Servicio de alojamiento de pago",
            methods=(),
            auth="cuenta de Railway",
            regions=(),
            limits="",
            errors=(),
            evidence=(
                Evidence("https://railway.com", SEEN, "Plataforma de despliegue; responde en railway.com."),
                Evidence("https://github.com/itz-paglu/Free-Fire-Like-Bot", SEEN, "El README del bot menciona 'Render, Railway, Vercel' como opciones de hosting."),
            ),
            integrates_today=False,
            note=(
                "IMPORTANTE: 'Railway' en esos anuncios es INFRAESTRUCTURA de "
                "alojamiento (donde corre el bot), no un proveedor de likes. "
                "Alojar un bot en Railway NO aporta la capacidad de enviar likes: "
                "esa capacidad sigue viniendo de una API externa autorizada."
            ),
        ),
        ProviderRecord(
            key="hl_gaming_guest_barter",
            name="HL Gaming — trueque de cuentas invitado",
            kind="sitio_web",
            operator="HL Gaming Official",
            level="documentado",
            license="Codigo propietario ('Proprietary code protected by law')",
            methods=("n/a",),
            auth="no aplica",
            regions=(),
            limits="Ofrece 5 meses de acceso a cambio de 50+ archivos de cuentas invitado.",
            errors=(),
            evidence=(
                Evidence("https://www.hlgamingofficial.com/p/free-fire-likes-generator-api.html", SEEN, "La pagina publica ofrece 5 meses de acceso gratis a quien entrega 50+ archivos de cuentas invitado validas (guest-token-upload)."),
            ),
            integrates_today=False,
            note=(
                "DOCUMENTADO Y RECHAZADO. El propio proveedor pide cuentas de "
                "terceros como pago. Entregar credenciales de cuentas ajenas es "
                "justo lo que el proyecto prohibe; no se participa ni se integra."
            ),
        ),
        ProviderRecord(
            key="ffcommunity_info",
            name="Free Fire Community API Hub (Player Info)",
            kind="api_publica",
            operator="Free Fire API Hub (developers.freefirecommunity.com)",
            level="documentado",
            license="Sin licencia publicada; servicio comercial con planes",
            methods=("GET",),
            auth="x-api-key (o ?key=); User-Agent obligatorio de 10+ caracteres sin tokens de libreria",
            regions=("sg", "ind", "br"),
            limits="Plan gratuito; firewall de borde con codigos FW_001/FW_002 (403).",
            errors=("FW_001 (User-Agent ausente/corto)", "FW_002 (User-Agent bloqueado)"),
            evidence=(
                Evidence("https://developers.freefirecommunity.com/en/docs", SEEN, "GET /api/v1/info devuelve basicInfo, clanBasicInfo (clanId, memberNum, capacity), petInfo, socialInfo. El ejemplo publicado NO incluye contador de likes."),
            ),
            integrates_today=False,
            note=(
                "Es la fuente de Player Info mas clara: identidad, nivel, rango y "
                "clan. Solo lectura de perfil; el ejemplo publicado no trae likes. "
                "Cubre sg/ind/br: sin LATAM."
            ),
        ),
        ProviderRecord(
            key="tokito_apis",
            name="Tokito APIs (bot de WhatsApp)",
            kind="api_publica",
            operator="Tokito Bot V10 (dylan-Modz)",
            level="observado",
            license="Sin licencia publicada",
            methods=("POST",),
            auth="x-api-key (cabecera)",
            regions=("BR (implícito)",),
            limits="Campos cota/limite/remaining_today en la respuesta; no documentados.",
            errors=("Errores normalizados por el bot",),
            evidence=(
                Evidence("https://raw.githubusercontent.com/dylan-Modz/Tokitobot-V10/main/DADOS_TOKITO/plugins/freefire/likes.js", SEEN, "El bot llama a ctx.API_URL + '/api/v1/likes' con x-api-key y lee remaining_today / cota.restam / limite.restantes."),
            ),
            integrates_today=False,
            note=(
                "Explica de donde puede venir remaining_today en la experiencia "
                "del usuario: un proveedor BR por clave. Sin documentacion publica "
                "de contrato; no verificable."
            ),
        ),
        ProviderRecord(
            key="fflikebot_tcp",
            name="khawarahemad/fflikebot (TCP guest)",
            kind="repositorio",
            operator="khawarahemad",
            level="observado",
            license="SIN LICENCIA (todos los derechos reservados)",
            methods=("GET", "POST interno"),
            auth="pool de access tokens de cuentas invitado + rotacion de proxies SOCKS4",
            regions=("IND", "y otras por token",),
            limits="Por token; reintenta los fallidos una vez.",
            errors=("No valid tokens", "Player not found"),
            evidence=(
                Evidence("https://github.com/khawarahemad/fflikebot/blob/main/app/like_routes.py", SEEN, "Protobuf encode_uid/create_protobuf + encrypt_aes, GetPlayerPersonalShow y LikeProfile, una peticion por token, proxies rotados. Respuesta con likes_before/likes_after/tokens_used."),
            ),
            integrates_today=False,
            note=(
                "ES EL METODO REAL del pool de cuentas: tokens invitado + proxies, "
                "sin clan. Sin licencia y con apropiacion de cuentas: no se copia "
                "ni se usa. Se documenta como evidencia del mecanismo."
            ),
        ),
        ProviderRecord(
            key="gameskinbo_store",
            name="Games Kinbo",
            kind="sitio_web",
            operator="Games Kinbo",
            level="observado",
            license="Tienda comercial; sin API publica ni ToS de reventa",
            methods=("n/a",),
            auth="no aplica",
            regions=("BD",),
            limits="Vende top-up y un 'Free Fire Likes' como producto; no publica API.",
            errors=(),
            evidence=(
                Evidence(
                    "https://gameskinbo.com/product/buy-free-fire-id-likes",
                    SEEN,
                    "El sitio lista 'Free Fire Likes' como producto de pago y expone /product/buy-free-fire-id-likes.",
                ),
                Evidence(
                    "https://gameskinbo.com/",
                    SEEN,
                    "Portada activa (Next.js): top-up de diamantes BD/ID/SG, UID Checker, herramientas. NO existe /api-docs ni /api (ambos 404).",
                ),
            ),
            integrates_today=False,
            note=(
                "NO ES UN PROVEEDOR DE API. Es una tienda de recargas (BD/ID/SG) "
                "que revende likes como servicio manual. Sin contrato publico, sin "
                "endpoints, sin regiones declaradas y con regiones fuera de nuestra "
                "allowlist (BR/SAC/US/NA). Solo se registra como evidencia."
            ),
        ),
        ProviderRecord(
            key="fflike_api_repack",
            name="Repacks 'Like API' de YouTube (playlist Developer zone)",
            kind="canal_publico",
            operator="Developer zone / canales que redistribuyen",
            level="reportado",
            license="Propietario; distribuido por Telegram sin licencia publicada",
            methods=("n/a",),
            auth="JWT de cuentas invitado y pares uid+contrasena en JSON",
            regions=("IND (IST)", "BD", "ME (segun el autor)"),
            limits=(
                "20 likes por cuenta de nivel 8-20; 200 likes por cuenta de "
                "nivel 21-30; un like por cuenta y dia."
            ),
            errors=(),
            evidence=(
                Evidence(
                    "https://www.youtube.com/watch?v=0mB5-v_8UrI",
                    SEEN,
                    "Tutorial de 1224s (Developer zone). Describe: editar app.py, OB54->OB555, JWT tokens por servidor (tokens.json cada 6h), importar en Vercel, host del bot.",
                ),
                Evidence(
                    "https://www.youtube.com/watch?v=y1VSr8feqRU",
                    SEEN,
                    "Re-subida del mismo material (similitud de transcripcion 99.6%).",
                ),
            ),
            integrates_today=False,
            note=(
                "RECHAZADO POR SEGURIDAD Y POR REGION. El metodo usa credenciales "
                "de cuentas invitado (el autor avisa que el operador del bot las "
                "recibe) y no cubre LATAM: el propio autor solo menciona servidores "
                "IND (reset 04:00) y BD (reset 03:30). No se integra."
            ),
        ),
        ProviderRecord(
            key="kaifcodec_guest_like",
            name="kaifcodec/freefire-like-and-guest-api (Frida + protobuf)",
            kind="repositorio",
            operator="kaifcodec (autor original 0xMe)",
            level="observado",
            license="PSL-1.0 (Protective Source License): solo uso licito y no abusivo",
            methods=("POST",),
            auth="JWT de invitado obtenido del flujo OAuth del cliente movil",
            regions=("IND", "BR", "SG", "RU", "ID", "TW", "US", "VN", "TH", "ME", "PK", "CIS"),
            limits=(
                "Un like por cuenta invitado y objetivo; controles de concurrencia "
                "y RPS; pide ajustar para no superar el limite diario por objetivo."
            ),
            errors=(
                "Depende de la version del cliente (RELEASEVERSION en el codigo).",
                "Las cuentas invitado de ejemplo son del servidor IND.",
            ),
            evidence=(
                Evidence(
                    "https://github.com/kaifcodec/freefire-like-and-guest-api",
                    SEEN,
                    "185 estrellas. Codigo real: send_like.py, count_likes.py, get_jwt.py, encrypt_like_body.py, ff_proto/*.pb2. NO solo documentacion.",
                ),
                Evidence(
                    "https://raw.githubusercontent.com/kaifcodec/freefire-like-and-guest-api/HEAD/send_like.py",
                    SEEN,
                    "get_base_url(): IND -> client.ind.freefiremobile.com; {BR,US,SAC,NA} -> client.us.freefiremobile.com; resto -> clientbp.ggblueshark.com.",
                ),
                Evidence(
                    "https://raw.githubusercontent.com/kaifcodec/freefire-like-and-guest-api/HEAD/count_likes.py",
                    SEEN,
                    "SUPPORTED_REGIONS = IND,BR,SG,RU,ID,TW,US,VN,TH,ME,PK,CIS; cuerpos protobuf cifrados con AES-CBC (MAIN_KEY/MAIN_IV).",
                ),
            ),
            integrates_today=False,
            note=(
                "HALLAZGO CLAVE DE M62C. Es la implementacion publica mas completa y "
                "auditable del mecanismo real (captura de invitados con Frida, JWT, "
                "LikeProfile cifrado, un like por invitado). Se RECHAZA su uso: (1) "
                "incrusta credenciales de cuentas invitado en el propio codigo; (2) "
                "depende de capturar cuentas ajenas con Frida; (3) el envio de likes "
                "no es una operacion documentada ni autorizada por Garena. Se usa "
                "solo como EVIDENCIA del mecanismo y de la relacion region->cluster."
            ),
        ),
        ProviderRecord(
            key="legacyc7",
            name="LegacyC7 (legacyc7.com.br / bot LEGACYC7)",
            kind="sitio_web",
            operator="LegacyC7 (BR)",
            level="observado",
            license="Tienda comercial; sin API publica ni ToS de reventa",
            methods=("n/a",),
            auth="no aplica (pago por Pix, entrega manual/automatica)",
            regions=("BR",),
            limits=(
                "'Turbo likes': de 500 a 1.000 likes y la cantidad exacta varia "
                "cada envio (lo admite el propio vendedor)."
            ),
            errors=(
                "2026-10-29: el sitio responde HTTP 403 tras un reto de Cloudflare "
                "('Just a moment...'); antes (2026-10-27) respondia 200.",
            ),
            evidence=(
                Evidence(
                    "https://legacyc7.com.br/",
                    SEEN,
                    "Tienda Next.js pt-BR ('Sua central Free Fire'): vende '2.000 likes' (R$ 20), 'Turbo likes' (R$ 4,50) y 'contas bot'. Ver docs/LEGACYC7-RESEARCH.md.",
                ),
                Evidence(
                    "https://legacyc7.com.br/",
                    SEEN,
                    "Recomprobacion 2026-10-29: HTTP 403 + reto de Cloudflare. El acceso automatizado esta bloqueado.",
                ),
            ),
            integrates_today=False,
            note=(
                "ESTE ES EL SERVICIO QUE EL USUARIO RECORDABA COMO 'Legacy7'. "
                "Identificado en mision previa (docs/LEGACYC7-RESEARCH.md). No "
                "expone API, opera con cuentas bot y su propio catalogo admite que "
                "la cantidad entregada varia. No integrable y fuera de alcance."
            ),
        ),

        ProviderRecord(
            key="khawarahemad_fflikebot",
            name="khawarahemad/fflikebot (protocolo TCP de invitado)",
            kind="repositorio",
            operator="Comunidad (sin licencia publicada)",
            level="observado",
            license="Sin licencia publicada",
            methods=("TCP",),
            auth="Token de invitado + protobuf; rotacion de proxies",
            regions=("IND", "y otras por token"),
            limits="No documentados; depende de proxies y de la version del cliente.",
            errors=(),
            evidence=(
                Evidence(
                    "https://github.com/khawarahemad/fflikebot",
                    SEEN,
                    "Ya auditado en M62B: el contador de likes solo aparece por el protocolo TCP de invitado (protobuf + token), no por la API REST de Player Info.",
                ),
            ),
            integrates_today=False,
            note=(
                "MISMO HALLAZGO QUE M62B. La via TCP de invitado exige credenciales "
                "de cuentas ajenas y evita los controles de la API oficial; el "
                "proyecto no la implementa."
            ),
        ),
        ProviderRecord(
            key="simulated",
            name="Adaptador interno (este proyecto)",
            kind="repositorio",
            operator=BRAND.full_name,
            level="documentado",
            license="Codigo propio del repositorio",
            methods=("local",),
            auth="no aplica",
            regions=("BR", "SAC", "US", "NA"),
            limits="Limites propios (configurables).",
            errors=("Errores simulados con fines de prueba.",),
            evidence=(
                Evidence("backend/app/providers/simulated.py", SEEN, "Adaptador determinista; no realiza E/S externa."),
            ),
            integrates_today=True,
            note="Unico adaptador activo. No envia likes reales.",
        ),
    ]


def by_key(key: str) -> ProviderRecord | None:
    for record in catalog():
        if record.key == key:
            return record
    return None


def comparable() -> list[dict]:
    """A compact comparison matrix, ready for a table."""
    rows = []
    for r in catalog():
        rows.append(
            {
                "key": r.key,
                "name": r.name,
                "kind": r.kind,
                "level": r.level,
                "license": r.license,
                "auth": r.auth,
                "regions": ", ".join(r.regions) or "-",
                "integrates_today": r.integrates_today,
            }
        )
    return rows


__all__ = [
    "KINDS",
    "LEVELS",
    "SEEN",
    "Evidence",
    "ProviderRecord",
    "by_key",
    "catalog",
    "comparable",
]
