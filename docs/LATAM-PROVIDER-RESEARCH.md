# Proveedores de likes con cobertura LATAM — investigación

Fecha: 2026-10-27
Proyecto: LIKES 999 GALAXY
Fase: búsqueda de un proveedor compatible con **BR y LATAM**. **Solo lectura.**

> **No se ha modificado el APK. No se ha activado ningún envío real. No se ha
> gastado dinero ni consumido cuota. No se ha cambiado el estado de
> autorización.** `dispatch_allowed` sigue *fail-closed* y `simulated` sigue
> siendo el proveedor por defecto. No se enviaron mensajes, no se crearon
> cuentas y no se ejecutó ningún endpoint con efectos.

---

## Resumen ejecutivo

**No se ha encontrado ningún proveedor viable con API documentada, autorizada y
con cobertura LATAM.**

De 11 candidatos examinados, **ninguno cumple los cuatro criterios a la vez**
(región documentada + sin credenciales del jugador + precio o autorización
públicos + verificación independiente posible). Los motivos de descarte se
reparten en cuatro grupos:

| Grupo | Candidatos | Motivo |
|---|---|---|
| **Host muerto** | Frifas (`hubsdev.com`), likesff-v2 (`rexapi.com.br`) | El dominio ya no resuelve (NXDOMAIN) |
| **Credenciales / internals de Garena** | Yojanxznk, marcobatistan12, Black4445e, Boubarad, mrjackff | Exigen contraseñas de cuentas invitado, pool de tokens ajenos o llaman a endpoints internos de Garena |
| **Sin código real** | silvereszno7, josevijuzen, User090807, freefire-dev/FF_Likes | Datos simulados, juguete en memoria, o solo README e imágenes |
| **Sin API de terceros** | **likesff.com.br**, FFDEV (`fflikes.freefire.dev`) | Servicios reales y vivos, pero **no ofrecen API de integración**; uno incluso **prohíbe** la automatización |

**Dos hallazgos que cambian el resultado:**

1. **FFDEV (`fflikes.freefire.dev`) sí lista BR, SAC y NA** en su README —pero
   en el **sitio vivo esos tres botones están deshabilitados** con el mensaje
   *«BR region is under maintenance»*. Es exactamente el caso que la tarea
   advierte: no inferir compatibilidad por el nombre ni por el idioma.
2. **`ffinfo.site` (del mismo ecosistema) sí lee el contador de likes por UID.**
   Es la primera capacidad de **verificación independiente** que encontramos en
   todo el proyecto. Eso lo convierte en el candidato más interesante **para
   contactar**, aunque hoy no cubra BR.

**Mejor candidato para contactar:** **FFDEV** (`flame@freefire.dev`,
`support@freefire.dev`), por ser el único ecosistema con orientación LATAM,
verificación independiente y contacto verificable. Pregunta decisiva: si BR,
SAC y NA van a volver.

**Segundo candidato, con matiz:** **likesff.com.br** es el mejor documentado
(jurisdicción brasileña, LGPD, precios publicados, correo real), pero **no tiene
API** y sus términos **prohíben** «bots, scripts o herramientas automatizadas sin
autorización». Solo serviría como servicio manual, o previa autorización expresa.

---

## Tabla comparativa de candidatos

Leyenda de estado: **VIVO** = responde HTTP 200; **MUERTO** = NXDOMAIN; **N/D** =
no documentado.

| # | Candidato | Host | Estado | Regiones documentadas | ¿BR/LATAM? | Credenciales del jugador | Precio público | Términos | Verificación independiente | Veredicto |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **FFDEV** (`fflikes.freefire.dev` + `ffinfo.site`) | freefire.dev | **VIVO** | README: SG, IND, ID, ME, **BR**, VN, BD, EU, TH, **SAC**, **NA**. **Vivo: SG, RU, ID, ME, VN, BD, PK, EU, TW, TH** | **Sí en README, NO en la práctica** (BR/SAC/NA en mantenimiento) | No (solo UID) | No (monedas, venta manual) | Sí (`/terms`, `/privacy`) | **SÍ** — `ffinfo.site` lee likes por UID | **Contactar.** Único con verificación y orientación LATAM, pero BR caído |
| 2 | **LikesFF Global** (`likesff.com.br`) | likesff.com.br | **VIVO** | BR (servicio brasileño, PT-BR) | **Sí (BR)** | No (solo UID) | **Sí: R$ 2–70** | Sí, 14 secciones, **LGPD**, fuero Goiânia/GO | No documentada | **Descartado para API** (no hay API; términos prohíben automatización sin autorización). Válido como servicio manual |
| 3 | **Frifas API** (`hubsdev.com`) | hubsdev.com | **MUERTO** | N/D (`"region": "XX"`) | N/D | No | No | No | No | **Descartado** (host muerto) |
| 4 | **likesff-v2** (`rexapi.com.br`) | rexapi.com.br | **MUERTO** | N/D | N/D | No | No | No | No | **Descartado** (host muerto) |
| 5 | `Yojanxznk/API-LIKES-FREEFIRE` | — | Repo | IND, BD, **BR**, US, **SAC**, **NA** | Sí (declarado) | **SÍ** — pool de tokens (`token_br.json`, `token_ind_visit.json` 34 KB) | No | No | Solo «antes/después» propio | **DESCARTE DURO** (tokens ajenos) |
| 6 | `marcobatistan12-hub/free-fire-like-api` | Vercel | Repo | BR, US, SAC, NA | Sí | **SÍ** — cuentas invitado + contraseña | No | No | No | **DESCARTE DURO** (internals de Garena) |
| 7 | `Black4445e/free-api-like-freefire` | Vercel | Repo | (br_config.json) | Sí | **SÍ** — cuentas invitado | No | No | No | **DESCARTE DURO** |
| 8 | `Boubarad` / `mrjackff` (idénticos) | — | Repo | (br_config.json) | Sí | **SÍ** — cuentas invitado | No | No | No | **DESCARTE DURO** |
| 9 | `silvereszno7/api-free-fire-likes` | — | Repo | — | No | No | No | No | No | **Descartado** (datos simulados) |
| 10 | `josevijuzen-source/freefire-like-api` | — | Repo | — | No | No | No | No | No | **Descartado** (juguete en memoria) |
| 11 | `User090807/freefire-like-bot-discord` | — | Repo | — | No | (previsto) | No | No | No | **Descartado** (no ejecutable, sin `main.py`) |

---

## Enlaces y evidencias públicas

### FFDEV — `fflikes.freefire.dev` + `ffinfo.site`

| Evidencia | Enlace / observación |
|---|---|
| Sitio de likes | `https://fflikes.freefire.dev/` — HTTP 200, título «Free Fire Likes – Secure & Free Likes for Any UID» |
| Guía | `https://fflikes.freefire.dev/how` — «User Guide · Version 3.0» |
| Términos | `https://fflikes.freefire.dev/terms` — HTTP 200 |
| Privacidad | `https://fflikes.freefire.dev/privacy` — HTTP 200 |
| Programa de revendedores | `https://fflikes.freefire.dev/reseller-program` — HTTP 200 |
| Ecosistema | `https://freefire.dev/` — «FFDEV ECO SYSTEM», HTTP 200 |
| **Lectura de perfil** | `https://ffinfo.site/` — «FF Info – Free Fire Player Info, Stats & UID Lookup», HTTP 200 |
| Repositorio | `github.com/freefire-dev/FF_Likes` — 22 estrellas, **solo `README.md` + imágenes**, sin código |
| Contacto | `flame@freefire.dev`, `support@freefire.dev`, Discord `discord.gg/pkesP6v9`, canal de WhatsApp |
| Registro del dominio | `freefire.dev` registrado **2024-10-14**, expira 2027-10-14 (renovación automática). **Es el dominio más antiguo de los examinados** |
| Registro de ffinfo | `ffinfo.site` registrado 2026-07-23, expira 2028-07-23 |

**Las regiones, con la contradicción documentada.** El README del repositorio
dice textualmente:

> **Supported Regions:** SG (Singapore), IND (India), ID (Indonesia), ME (Middle
> East), **BR (Brazil)**, VN (Vietnam), BD (Bangladesh), EU (Europe), TH
> (Thailand), **SAC (South America)**, **NA (North America)**

Pero el HTML del sitio **vivo** contiene, para cada una de esas tres regiones:

```html
<button class="region-button disabled"
        onclick="showToast('BR region is under maintenance', 'error')"
        title="Maintenance">BR</button>
```

Idéntico para `SAC` y `NA`. Los botones **habilitados** (`onclick="selectRegion(…)"`)
son: **SG, RU, ID, ME, VN, BD, PK, EU, TW, TH**. Verificado en dos lecturas
independientes separadas en el tiempo.

**Interpretación:** el README describe la capacidad *prevista*; el sitio muestra
la *disponible*. Para BR y LATAM, hoy, la disponible es **ninguna**. No se
infiere compatibilidad por el idioma (portugués), la moneda ni el nombre.

**Verificación independiente — el hallazgo más útil.** `ffinfo.site` se anuncia
como consulta de perfil por UID y muestra, según su propio texto: «Real-Time
Player Stats: Instantly view EXP, **Likes**, BR Ranking Points, CS Ranking
Points, and Player Level», además de «Snapshot History» (24H, 3D, 7D, 1M, 6M) y
«Account Ban Check». Su bundle (`/assets/index-DjPsMmV9.js`, 1,8 MB) contiene un
cliente HTTP con `baseURL: "/api"` y rutas `POST /player/qr-resolve`,
`GET /player/qr-token/{uid}?region={region}` y `/player/{uid}`. El flujo usa un
token derivado de una semilla, **no** es una API pública documentada.

**Consecuencia:** existe un camino realista hacia la verificación antes/después
(consultar el contador en `ffinfo.site`), pero **no es una API que podamos
consumir programáticamente** sin autorización.

**Términos:** existen y son claros en lo comercial. Dos puntos relevantes:
«ALL SALES ARE FINAL» y política de reembolso **estricta**; y «We are not
responsible for likes sent to inactive, banned, or deleted Free Fire game
accounts».

### LikesFF Global — `likesff.com.br`

| Evidencia | Enlace / observación |
|---|---|
| Sitio | `https://likesff.com.br/` — HTTP 200, «Likes FF Grátis pelo ID \| até 220 por dia» |
| Términos | `https://likesff.com.br/termos` — **14 secciones**, actualizados **2026-07-06** |
| Privacidad | `https://likesff.com.br/privacidade` — HTTP 200 |
| Precios | `likes-imediato`, `seja-vip`, `passe` — **R$ 2, 4, 10, 15, 18, 30, 70** |
| Contacto | `contato@likesff.com.br`, Discord `discord.gg/DGjVkYMB9x`, tickets en el sitio |
| Backend | Supabase (`fuaxlyohbkicivbdillj.supabase.co`) |
| Registro | RDAP no disponible vía `rdap.org` para `.com.br` (requiere registro.br) |

**Declaración de no afiliación** (sección 03): «O serviço de likes não é oficial
da Garena nem do Free Fire. Trata-se de uma ferramenta independente.»

**Jurisdicción y datos** (secciones 10 y 13): se rige por las leyes de
**Brasil**, con fuero en **Goiânia/GO**; menciona explícitamente la **LGPD** y
detalla qué datos recoge (correo/Google, UID, historial de uso, teléfono solo
para verificación por SMS).

**El problema para integrar** (sección 06, «É estritamente proibido»):

> «Utilizar bots, scripts ou ferramentas automatizadas **sem autorização**»

Es decir: la automatización no está prohibida en absoluto, pero **requiere
autorización**. Eso la convierte en una pregunta que hay que hacer, no en un
descarte definitivo — pero **no hay API pública** (`/api` → 404, `/docs` → 404),
así que hoy no hay nada que integrar.

**Nota de fases anteriores:** este dominio **no declara** vínculo con
`likesff.online` (el original caído). Comparten nombre y la cifra «220», nada
más. No se afirma relación.

### Frifas API — `hubsdev.com` (descartado)

`AmericanCracks/Daily-Likes-FreeFire` contiene documentación **completa** de una
API (`/sendlikes`, `/list-open`, `/info-open`, `/add-auto`), con horario «13:00
BRT» y una tabla de errores que **documenta cooldowns por UID**
(`REQUEST_BLOCKED`: «O UID já recebeu likes nas últimas 24h») y límites diarios
(`DAILY_LIMIT_EXCEEDED`). También define un endpoint de verificación externa
(`https://d2.hubsdev.com/check?id=…`).

**Pero el host está muerto:** `hubsdev.com` y `d2.hubsdev.com` devuelven
**NXDOMAIN**. Además **no documenta la región** (`"region": "XX"` en todos los
ejemplos). **Descartado** por host muerto y región no documentada.

### likesff-v2 — `rexapi.com.br` (descartado)

`nyckson06/likesff-v2` es **MIT**, «gratuito y sin token», y apunta a un host
`.com.br` (Brasil). Pero `rexapi.com.br` y `botlikesff.rexapi.com.br` devuelven
**NXDOMAIN**. Además, su respuesta de ejemplo muestra el patrón autorreferente
`"antes": "1.000", "depois": "1.100", "adicionados": "100"` — el «depois» es
aritmética propia, no una medición. **Descartado.**

---

## Regiones documentadas

| Proveedor | Códigos que declara | ¿Cuáles funcionan hoy? |
|---|---|---|
| **FFDEV (fflikes)** | SG, IND, ID, ME, BR, VN, BD, EU, TH, SAC, NA | SG, RU, ID, ME, VN, BD, PK, EU, TW, TH. **BR, SAC, NA en mantenimiento** |
| **LikesFF Global** | BR (servicio brasileño) | BR |
| Frifas | No documentadas (`"XX"`) | Host muerto |
| likesff-v2 | No documentadas | Host muerto |
| Yojanxznk | IND, BD, BR, US, SAC, NA | No aplicable (tokens ajenos) |
| marcobatistan12 | BR, US, SAC, NA | No aplicable (internals) |

**Comparación con nuestra allowlist** (`LIKES999_ALLOWED_REGIONS = BR, SAC, US, NA`):

| Proveedor | Intersección real con nuestra allowlist |
|---|---|
| FFDEV | `∅` en la práctica (BR/SAC/NA caídos) |
| LikesFF Global | `{BR}` — solo Brasil, sin API |
| Frifas | `∅` (muerto) |
| likesff-v2 | `∅` (muerto) |

**Conclusión regional:** ningún proveedor con API documentada cubre hoy nuestra
allowlist. **LikesFF Global cubre BR** pero no ofrece API.

---

## Precios y condiciones

| Proveedor | ¿Precio publicado? | Detalle |
|---|---|---|
| **LikesFF Global** | **SÍ** | R$ 2 / 4 / 10 / 15 / 18 / 30 / 70. Pago «manualmente vía Discord», activación manual por el administrador |
| **FFDEV** | **NO** | Economía de **monedas**: «60 coins / send». Compra de monedas y VIP **por WhatsApp/Discord**, sin tarifa pública. Planes VIP en 3 niveles (20 likes/envío gratis; 220 likes/envío VIP) |
| Frifas | No | — |
| likesff-v2 | No | «Gratuito» |

**Regla de descarte aplicada:** «oculte el precio antes de autorizar cualquier
prueba» → FFDEV **oculta el precio** (hay que negociar por WhatsApp). LikesFF
Global lo publica.

---

## Endpoints documentados y sus efectos

### FFDEV (`fflikes.freefire.dev`)

| Endpoint | Método | Efecto | ¿Documentado para terceros? |
|---|---|---|---|
| `/` | GET | Página; requiere login Google para operar | No es API |
| `/how`, `/terms`, `/privacy`, `/reseller-program` | GET | Documentación | No |
| `/api` | GET | **404** | — |
| `/api-docs` | GET | **404** | — |

**No hay API pública de terceros.** El único acceso es la interfaz web con login.

### FFDEV (`ffinfo.site`) — lectura de perfil

| Endpoint | Método | Efecto | Estado |
|---|---|---|---|
| `POST /api/player/qr-resolve` | POST | Resuelve un token QR en `{uid, region, sessionToken}` | Uso interno del SPA |
| `GET /api/player/qr-token/{uid}?region={r}` | GET | Devuelve un token y una URL `/s/{token}` | Uso interno del SPA |
| `GET /api/player/{uid}` | GET | **Lectura de perfil: likes, exp, nivel, rango, estado de ban** | Uso interno del SPA |

**Efecto: solo lectura.** Es el único endpoint del ecosistema que **no** produce
efectos. **No está documentado para terceros** y usa un token derivado de una
semilla; no se ha probado (no hay contrato público y probarlo sería adivinar
parámetros, prohibido por la tarea).

### LikesFF Global (`likesff.com.br`)

| Endpoint | Estado |
|---|---|
| `/api`, `/docs` | **404** — no hay API |
| Interfaz | Panel web con login Google/correo + Supabase |

### Frifas (`hubsdev.com`) — documentada pero muerta

| Endpoint | Método | Efecto | Estado |
|---|---|---|---|
| `/sendlikes?key={KEY}&id={UID}` | GET | **EFECTO REAL** (envía likes) | Host muerto |
| `/list-open`, `/info-open` | GET | Lectura (estado del open) | Host muerto |
| `/add-auto?key={KEY}&id={UID}&dias={D}&open={O}` | GET | **EFECTO REAL** (registra auto-like) | Host muerto |
| `https://d2.hubsdev.com/check?id={ID}` | GET | Verificación externa | Host muerto |

**Nota metodológica:** esta es la única API examinada que **documentaba
cooldowns por UID y límites diarios en su propia documentación** (en lugar de
tener que descubrirlos probando). No se probó nada: el host no resuelve.

---

## Distinción de estados (requisito 5 de la tarea)

La tarea pide distinguir cuatro cosas. Ninguno de los candidatos permite
alcanzar la cuarta con evidencia independiente por API:

| Estado | ¿Algún candidato lo permite? |
|---|---|
| 1. Consulta de perfil por UID | **Sí:** `ffinfo.site` (FFDEV) — solo lectura, uso interno |
| 2. Solicitud de envío aceptada | Solo Frifas lo documentaba (host muerto) |
| 3. Envío procesado | Ninguno lo demuestra de forma independiente |
| 4. Aumento del contador **confirmado de forma independiente** | **Ninguno.** El «antes/después» de todos los candidatos es **autoinformado por el mismo sistema que envía** |

**Advertencia aplicada:** no se presenta «likes_before + likes_added = likes_after»
como prueba. En likesff-v2, Frifas y el bot de Hyper Ultra de fases anteriores,
el «después» es **aritmética del propio servicio**. Solo `ffinfo.site` sería una
fuente potencialmente independiente, y **no** la hemos usado.

---

## Límites, cooldowns y deduplicación (requisito 7)

Solo mediante documentación pública, sin probar límites:

| Fuente | Qué documenta |
|---|---|
| **Frifas** (README) | `REQUEST_BLOCKED` (429): «O UID já recebeu likes nas últimas 24h» → **cooldown de 24 h por UID**. `DAILY_LIMIT_EXCEEDED` (429): límite diario. `AUTOLIKE_ACTIVE`/`ACCOUNT_ALREADY_IN_AUTOLIKE` (409): **deduplicación por UID**. Cobro solo si se confirman **≥150 likes** |
| **FFDEV** | «1 send/day» en el plan gratuito; «1–3 sends/day» en VIP. Auto-Likes diario. Límite de 20 o 220 likes por envío |
| **LikesFF Global** | Límite diario de 220 likes (plan gratuito) |

**No se probó ningún límite enviando solicitudes repetidas.** Todo lo anterior
proviene de documentación.

---

## Riesgos y motivos de descarte

### Riesgos transversales

| # | Riesgo | Detalle |
|---|---|---|
| R1 | **Todos los proveedores entregan desde cuentas de terceros** | FFDEV, LikesFF, Frifas y los repos usan cuentas ajenas (invitado o «activas»). Es el mecanismo que el proyecto decidió no tocar sin autorización |
| R2 | **Ningún «después» es verificable de forma independiente** | Salvo `ffinfo.site`, y no está documentado para terceros |
| R3 | **Riesgo de cuenta para el jugador** | Los términos de LikesFF lo dicen explícitamente: no se responsabilizan de «banimentos, suspensões ou perdas de conta» |
| R4 | **Precios y activación manuales** | En FFDEV y LikesFF, el pago y la activación los hace una persona por Discord/WhatsApp |
| R5 | **Repos con credenciales** | Varios candidatos incrustan tokens, contraseñas o sesiones. **Ninguno debe clonarse ni ejecutarse** |

### Descartes duros (regla: credenciales o evasión)

| Repo | Qué hace | Regla violada |
|---|---|---|
| `Yojanxznk/API-LIKES-FREEFIRE` | Envía con un **pool de tokens** (`token_br.json`, `token_ind_visit.json` de 34 KB) | «utilizar claves ajenas» |
| `marcobatistan12-hub/free-fire-like-api` | Llama a `ffmconnect.live.gop.garenanow.com/oauth/guest/token/grant` con **contraseña de cuenta invitado**, protobuf reverso y `client_secret` incrustado | «acceder a sistemas privados», «evadir controles» |
| `Black4445e/free-api-like-freefire` | Cuentas invitado + protobuf; `.env` commiteado | «credenciales del jugador» |
| `Boubarad` / `mrjackff` | «guest accounts», `br_config.json` | «credenciales del jugador» |
| `silvereszno7/api-free-fire-likes` | `PLAYER_DATABASE` **simulado** («conecte com API oficial» en un comentario) | No envía nada real |
| `josevijuzen-source/freefire-like-api` | Diccionario en memoria | Juguete |
| `User090807/free-fire-like-bot-discord` | Su propio README dice que **no es ejecutable** | No operativo |

---

## Mejor candidato para contactar

### Primera opción: **FFDEV** — `flame@freefire.dev` / `support@freefire.dev`

**Por qué es el mejor**, pese a que hoy no cubre BR:

1. **Es el único ecosistema con verificación independiente.** `ffinfo.site` lee
   el contador de likes por UID. Eso resuelve, si se autoriza, el bloqueante B4
   que descalificó a EMON AXC.
2. **Tiene orientación LATAM.** Lista BR, SAC y NA (aunque estén caídos) y su
   interfaz está en portugués entre otros idiomas.
3. **Es el dominio más maduro:** `freefire.dev` registrado el 2024-10-14, dos
   años de antigüedad, renovación automática. Frente a los 5 meses de EMON AXC.
4. **Tiene contacto verificable:** dos correos en el dominio, Discord y canal de
   WhatsApp.
5. **Tiene términos y privacidad** publicados.

**Su debilidad:** no hay API pública de terceros, no publica precios, y BR, SAC
y NA están **en mantenimiento**. Es una conversación, no una integración lista.

### Segunda opción: **LikesFF Global** — `contato@likesff.com.br`

Es el **mejor documentado de todos**: precios publicados, LGPD, jurisdicción
brasileña con fuero en Goiânia/GO, 14 secciones de términos, correo real.
**Cubre BR de verdad.** Pero **no tiene API** y sus términos **requieren
autorización** para automatizar. Sería el candidato natural si el objetivo
aceptara una integración **manual o asistida**, o si el operador concediera
autorización por escrito.

---

## Preguntas que deben resolverse antes de una prueba real

Ninguna prueba se ejecuta hasta responder estas preguntas **por escrito**. Están
agrupadas por proveedor.

### A FFDEV (`flame@freefire.dev`)

1. **¿BR, SAC y NA van a volver?** ¿Cuándo? ¿Fue un parche de Garena o un cierre?
2. **¿Existe una API para terceros?** ¿Documentación, endpoints, autenticación?
3. **¿Autorizan el uso desde una aplicación de terceros?** ¿Con qué referencia
   escrita?
4. **¿Cuál es el precio** de las monedas y del VIP, en cifra concreta?
5. **¿`ffinfo.site` puede usarse para verificar** el contador antes y después,
   de forma autorizada?
6. **¿De dónde salen los likes?** ¿Cuentas propias, cuentas invitado, cuentas
   de terceros? Es la pregunta que decide si el mecanismo es aceptable.

### A LikesFF Global (`contato@likesff.com.br`)

1. **¿Autorizan la automatización** que sus términos exigen autorizar?
2. **¿Existe una API?** ¿O el único acceso es el panel web?
3. **¿Cubren solo BR** o también SAC, US y NA?
4. **¿Pueden confirmar el contador** antes y después de forma verificable?
5. **¿De dónde salen los likes?**
6. **¿Qué precio tiene un envío** de 1.000 o 2.000 likes inmediatos?

### Transversal (a cualquier proveedor)

7. ¿Permiten **leer el contador** sin enviar nada, para poder verificar?
8. ¿Cómo **reintentar sin doble cobro**? ¿Hay identificadores de idempotencia?
9. ¿Qué pasa con el UID: **cuánto se conserva, dónde y a quién se transmite**?

---

## Estado del proyecto tras esta fase

* `dispatch_allowed` sigue **fail-closed**.
* `simulated` sigue siendo el **único proveedor** registrado.
* **No** se ha modificado el APK ni ningún código funcional.
* **No** se ha activado ningún envío real, ni gastado dinero, ni consumido cuota.
* **No** se ha cambiado el estado de autorización.
* Los tests existentes se ejecutan al final de la fase y siguen en verde.

**Archivos producidos:** este informe. **Ningún archivo de código.**

---

## Apéndice — Comandos reproducibles

Todas las comprobaciones son de solo lectura. Ninguna llama a un endpoint de
envío.

```bash
# FFDEV: regiones reales (BR/SAC/NA en mantenimiento)
curl -s https://fflikes.freefire.dev/ | grep -oE 'onclick="(selectRegion|showToast)\([^)]*\)"[^>]*>[A-Z]{2,3}<'
curl -s https://fflikes.freefire.dev/how
curl -s https://fflikes.freefire.dev/terms
curl -s https://ffinfo.site/    # lectura de perfil (likes por UID)

# LikesFF Global: precios y términos
curl -s https://likesff.com.br/termos
curl -s https://likesff.com.br/seja-vip

# Estado de los hosts (NXDOMAIN = muerto)
python3 -c "import json,urllib.request; \
  [print(n, json.load(urllib.request.urlopen(urllib.request.Request(\
   'https://cloudflare-dns.com/dns-query?name='+n+'&type=A',\
   headers={'accept':'application/dns-json'})))['Status']) \
   for n in ['hubsdev.com','rexapi.com.br','freefire.dev','likesff.com.br']]"

# Registro de dominios
curl -s -L https://rdap.org/domain/freefire.dev

# Repositorios candidatos (solo metadatos y README)
gh api /repos/freefire-dev/FF_Likes
gh api /repos/AmericanCracks/Daily-Likes-FreeFire/contents/README.md

# NUNCA ejecutar en esta fase:
#   /sendlikes, /add-auto (Frifas, host muerto), ni ningún endpoint de envío
```

---

## Clasificación formal de candidatos

La misión pide clasificar cada candidato en `candidate`, `blocked`, `rejected` o
`verified_for_integration`, con criterios de transición. Definición aplicada:

| Clase | Significado | Criterios de transición |
|---|---|---|
| **`verified_for_integration`** | Cumple los requisitos documentados para integrar. **No implica** que se haya demostrado una entrega | Requiere: API documentada, autorización de automatización por escrito, regiones BR/LATAM declaradas y **en funcionamiento**, precio publicado, verificación independiente disponible, tratamiento de UID documentado |
| **`candidate`** | Sigue vivo y podría llegar a cumplir | → `verified_for_integration` si responde por escrito a las preguntas pendientes; → `rejected` si niega la autorización o no cubre la región |
| **`blocked`** | Técnicamente viable pero **no se puede avanzar** sin algo que falta (autorización, precio, verificación) | → `candidate` cuando se obtenga el elemento que falta |
| **`rejected`** | Viola una regla dura: credenciales ajenas, internals de Garena, host muerto o datos ficticios | No hay transición: se descarta |

### Tabla

| Candidato | Clase | Motivo |
|---|---|---|
| **FFDEV** (`fflikes.freefire.dev` + `ffinfo.site`) | **`blocked`** | BR/SAC/NA **caídos** en el sitio vivo. Tiene verificación independiente (`ffinfo.site`) pero no API pública ni autorización. → `candidate` si BR vuelve y responden a las preguntas |
| **LikesFF Global** (`likesff.com.br`) | **`blocked`** | Vivo, cubre BR, publica precios, pero **no tiene API** y sus términos exigen autorización expresa para automatizar. → `candidate` si conceden autorización por escrito |
| `Yojanxznk/API-LIKES-FREEFIRE` | **`rejected`** | Pool de tokens ajenos (`token_br.json`, `token_ind_visit.json`) |
| `marcobatistan12-hub/free-fire-like-api` | **`rejected`** | Internals de Garena + contraseña de cuenta invitado + `client_secret` |
| `Black4445e/free-api-like-freefire` | **`rejected`** | Cuentas invitado con contraseña |
| `Boubarad` / `mrjackff` | **`rejected`** | Cuentas invitado |
| Frifas (`hubsdev.com`) | **`rejected`** | Host muerto (NXDOMAIN) |
| `nyckson06/likesff-v2` (`rexapi.com.br`) | **`rejected`** | Host muerto (NXDOMAIN) |
| `silvereszno7/api-free-fire-likes` | **`rejected`** | Datos simulados |
| `josevijuzen-source/freefire-like-api` | **`rejected`** | Juguete en memoria |
| `User090807/freefire-like-bot-discord` | **`rejected`** | Su propio README dice que no es ejecutable |
| `freefire-dev/FF_Likes` | **`rejected`** | Solo README e imágenes, sin código |

**Ningún candidato alcanza `verified_for_integration`.** Los dos únicos vivos y
legítimos (FFDEV y LikesFF Global) están `blocked` por autorización o por
región caída. Eso es exactamente lo que mantiene el envío real desactivado.

### Qué haría falta para mover algo a `verified_for_integration`

Por orden de valor:

1. **FFDEV responde que BR, SAC y NA vuelven**, y confirma por escrito que
   permite la automatización, con precio y API documentada.
2. **LikesFF Global autoriza por escrito** la automatización y publica una API.
3. **Una fuente de verificación independiente y autorizada** (cualquiera de los
   dos sirve): resolvería el bloqueante que descalificó a EMON AXC y permitiría
   que el motor de verificación funcione con datos reales.

Ninguna de las tres se ha obtenido. **No se ha contactado a nadie** en esta
fase: enviar mensajes no formaba parte del alcance.
