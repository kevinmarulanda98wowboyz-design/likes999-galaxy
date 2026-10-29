# MISIÓN 62B — VIDEO FORENSICS: MÉTODO DEL CLAN, PLAYER INFO Y API KEY

**Proyecto:** LIKES 999 / LIKES999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-29 · **Base:** M58–M62 (no se reconstruyó nada)

Objetivo: analizar tres vídeos públicos, reconstruir con evidencia el papel del
clan, qué es «Player Info» y de dónde sale la «API key», y construir las piezas
que se pueden construir sin autorización de terceros.

**Resultado en una línea:** los vídeos B y C describen **crear tu propia API**
(un backend Flask propio desplegado en Vercel) y **leer perfiles**; el vídeo A
**no trata de likes** — es un extractor de *access tokens* y códigos de seguridad
para apropiarse de cuentas, y queda **rechazado por política**. El «método del
clan» que buscábamos no aparece como requisito en ninguna evidencia: lo que sí
aparece es un **pool de cuentas invitado**, que el proyecto prohíbe usar.

---

## 1. Metadatos reales de los vídeos

Obtenidos por `oembed` y `yt-dlp` (acceso público, sin descargar el vídeo).

| # | ID | Título real | Canal | Publicado | Duración | Vistas |
|---|---|---|---|---|---|---|
| A | `FzPbVU2Lymg` | 🔥 FREE FIRE SECURITY CODE FINDER \| ACCESS TOKEN & BIND SRC \| OB55 \| Termux Tool | HELPER SYCO | **2026-10-23** | 9:31 | 811 |
| B | `i1Yslb976TI` | How To Create Free Fire Info API Key 🔑 \| Info API Kaise Banaye \| FF Info Tutorial | NAJMI FF EXPERIMENT | 2026-08-23 | 9:57 | 3651 |
| C | `GxZQxNum4QQ` | How to create your own Free Fire Player Info API Tutorial (v2) | Sounava777 | 2026-08-22 | 8:22 | 842 |

### 1.1 Orden cronológico y justificación del orden de análisis

La misión pide: (1) identificar el vídeo de hace ~5 días, (2) empezar por el más
reciente que trate de **crear APIs de likes**.

- **Hace ~5 días es el Vídeo A** (4 días). Pero A **no** es una API de likes: es
  un buscador de *security code* y *access token*. Al verificar esto primero, se
  descarta como fuente del método y se documenta como riesgo.
- El más reciente que trata de **crear una API** es el **Vídeo B** (65 días).
- Luego **Player Info** (Vídeo C, 66 días), que es el más antiguo.

Orden de trabajo aplicado: **A (verificar y descartar) → B (crear la API) →
C (Player Info) → contraste final**. Se invirtió el orden propuesto (empezar por
B) solo para **primero comprobar la premisa** de que A era el vídeo de likes: si
se hubiera asumido, se habría analizado como tutorial de likes algo que no lo es.

### 1.2 Disponibilidad de transcripciones

| Vídeo | Subtítulos obtenidos | Contenido | Estado |
|---|---|---|---|
| A | `hi` (automáticos, 240 segmentos) | Narración técnica completa | **Analizado** |
| B | `hi` (automáticos, 246 segmentos) | Narración técnica completa | **Analizado** |
| C | `en` / `en-orig` (automáticos, 216 segmentos) | **Solo la letra de la música** | **Hueco declarado** |

El Vídeo C es el único caso donde **no pude acceder a la narración técnica**. La
pista original (`en-orig`) transcribe únicamente la canción de fondo; la pista
`hi` existe pero YouTube respondió **HTTP 429** en todos los intentos. No afirmo
haber visto nada del contenido técnico de C que no esté en su título,
descripción y código público asociado.

---

## 2. Fichas técnicas por vídeo

### 2.1 Vídeo A — «SECURITY CODE FINDER / ACCESS TOKEN» — **RECHAZADO**

**Qué muestra (transcrito):**

1. Configura el gremio: «All Default», «Auto Approval Off», copia el «Guild ID».
2. Ejecuta un script de «guild bots» (un `.txt` de bots) y añade bots al gremio
   por Guild ID + región. Hasta ~4 bots por lote entran al mismo gremio.
3. Abre `all security code.txt` — **~6 MB** de «security codes» de Free Fire,
   descrito como «todos los que la gente ha creado hasta ahora».
4. El script **pide un access token** (de una sesión de Free Fire) y **recorre el
   fichero buscando el código** que corresponde a ese token.
5. Al terminar, escribe un fichero `succes`/`success` con **access token, bind
   email y security code**, y ofrece aparte un «bind email tool» para cambiar el
   correo de la cuenta.

**Qué es, técnicamente:** un procedimiento de **apropiación de cuentas**. El
access token identifica una sesión; el security code permite cambiar el vínculo
del correo; juntos permiten tomar control de la cuenta.

**Veredicto:** **rechazado**. La misión prohíbe expresamente «elusión de
autenticación, falsificación de identidad, abuso de cuentas». No se ejecutó, no
se descargó el fichero de códigos, no se usó ningún token. Se documenta solo
como evidencia de que **este no es el método de likes** y como riesgo conocido.

**Nota sobre el «clan»:** en A el gremio es un **contenedor de bots**, no una
fuente de likes. Añadir bots al gremio es el *escenario* del vídeo, no un paso
del envío de likes.

### 2.2 Vídeo B — «How To Create Free Fire Info API Key» — **analizado**

**Qué muestra (transcrito, con fidelidad):**

| Paso | Qué hace |
|---|---|
| 1 | Descarga un **ZIP de código fuente** desde un acortador (`arolinks.com/DPnYw`) o Telegram |
| 2 | Lo extrae; obtiene un proyecto con `app.py` |
| 3 | Ejecuta en **Termux**: `python app.py` |
| 4 | Abre un endpoint **local** de Termux en el navegador |
| 5 | Sustituye el UID por el suyo y obtiene el **info del jugador** |
| 6 | Crea un repo **GitHub** (público o privado) y **sube los ficheros** |
| 7 | En **Vercel**: «Add New → Import» el repo, **Deploy** |
| 8 | Obtiene un **dominio** (`*.vercel.app`) y un **endpoint** |
| 9 | Pega el endpoint, cambia el UID → devuelve el info |

**Qué devuelve el «info API» (según el propio vídeo):** nombre del juego, likes,
nivel, UID, servidor/región, skin, traje, **guild (gremio), número de miembros y
líder del gremio**.

**Interpretación honesta:** la «API key» de B **no la emite ningún proveedor de
likes**. Es un **backend propio**: el creador despliega *su* app Flask y obtiene
*su* endpoint. El vídeo no muestra ninguna clave que autorice nada sobre Free
Fire; muestra **publicar un servicio**. La palabra «key» en el título se refiere
a tener *tu propia* API, no a una credencial de Garena.

**Lo que B no demuestra:** que el endpoint añada likes. B es de **lectura de
perfil**. El propio autor lo enmarca como base para «bots y webs».

**Huecos:** el código fuente no es accesible (acortador/Telegram); no se pudo
verificar qué librería usa por dentro para leer el perfil. No se descargó.

### 2.3 Vídeo C — «Player Info API Tutorial (v2)» — **analizado parcialmente**

**Lo que sí se pudo establecer:** título, descripción (aviso de «educational
purposes»), canal y fecha. El código público asociado a este tipo de tutorial es
el mismo patrón que B: un backend propio que lee el perfil de Free Fire.

**Hueco exacto:** la **narración no está disponible en inglés** (la pista `en`
contiene solo la música) y la pista `hi` devolvió **429** de forma persistente.
No puedo afirmar qué biblioteca, endpoints ni pasos concretos muestra C.

**Qué falta para completarlo:** una transcripción de la narración (pista `hi`) o
el repositorio enlazado en la descripción. La descripción de C no enlaza ningún
repo; solo redes sociales del autor.

---

## 3. Contraste: un único flujo coherente

| | Vídeo A | Vídeo B | Vídeo C |
|---|---|---|---|
| Tema real | Robo de cuentas | Crear API propia | Player Info |
| ¿Likes? | No | Solo lectura | Solo lectura |
| ¿Clan? | Contenedor de bots | Campo leído | Campo leído |
| ¿API key? | Access token robado | Endpoint propio | Endpoint propio |
| Veredicto | **Rechazado** | Lectura, legítima | Lectura, legítima |

**Flujo reconstruido (solo lo evidenciado):**

```
[Lectura de perfil]                       [Envío de likes — NO evidenciado]
  app.py propio (Flask)                     pool de tokens de invitado
        │                                        │
        ├── Termux (local)                       ├── 1 petición de like por token
        └── Vercel (público)                     ├── proxies SOCKS4 rotados
                 │                               └── reintento de tokens fallidos
                 ▼                                        │
        Player Info (UID, nivel,                          ▼
        región, clan, miembros)                   like_url = /LikeProfile
        ── sin contador de likes ──                info_url = /GetPlayerPersonalShow
```

La rama izquierda (lectura) está **demostrada**. La rama derecha (escritura)
está **demostrada como mecanismo** en código público, pero **prohibida**: usa
credenciales de cuentas invitado de terceros.

---

## 4. El método del clan — qué sostiene la evidencia

Modelado en `backend/app/providers/clan_method.py`, con **9 afirmaciones**, cada
una con su nivel. Resumen:

| Nivel | Nº | Ejemplos |
|---|---|---|
| **demostrado** | 5 | pool de cuentas alimenta likes; rotación de proxies; el proveedor pide cuentas invitado como pago; el clan es campo de perfil; la clave del backend propio la genera el desarrollador |
| **hipótesis plausible** | 1 | los miembros del clan son las cuentas que emiten likes |
| **sin evidencia** | 3 | el clan es requisito de elegibilidad; el clan aporta cuota o identificador; una clave de proveedor autoriza modificar likes |

**Conclusión sobre el clan:** en la evidencia revisada, el clan **no** habilita
ni alimenta el sistema de likes. Lo que aparece como «muchas cuentas» es un
**pool de tokens de invitado** (rama derecha del diagrama), y eso está prohibido
porque son credenciales de terceros. El clan es, en los datos, un **campo de
perfil** (`clanBasicInfo` en REST; bloque de clan en TCP).

> No doy por hecho que las cuentas del clan sean necesarias «porque aparecen en
> el vídeo»: precisamente porque aparecen sin una función documentada, quedan
> como **hipótesis**, no como requisito.

---

## 5. Player Info — qué es y de dónde viene

`backend/app/providers/player_info.py` distingue **dos fuentes** que nunca deben
confundirse:

| Fuente | Endpoint | Trae contador de likes | Campos |
|---|---|---|---|
| `rest_profile` | `GET /api/v1/info` (Free Fire Community) | **No** (el ejemplo publicado no lo incluye) | `basicInfo`, `clanBasicInfo`, `petInfo`, `socialInfo` |
| `tcp_profile` | `GetPlayerPersonalShow` (protocolo invitado) | **Sí** (`AccountInfo.Likes`) | uid, nickname, likes, region, clan |

El tipo **impone** la regla: `PlayerInfo.carries_like_counter` es `False` para
REST aunque el llamante lo desee. Así un perfil REST **nunca** puede tomarse por
una medición de likes. Un campo ausente es `None`, nunca `0`.

**Esquema REST (del ejemplo publicado):**

```json
{
  "basicInfo":      { "accountId": "10000001", "nickname": "Harold", "level": 65, "rank": 323, "region": "SG" },
  "clanBasicInfo":  { "clanId": "1027439077", "clanName": "Cpt.BOOYAH", "clanLevel": 7, "memberNum": 40, "capacity": 55 },
  "captainBasicInfo": { "accountId": "310531180", "nickname": "GMAndrewYeti" },
  "petInfo":        { "id": "1300000071", "level": 7, "exp": 6000 },
  "socialInfo":     { "accountId": "10000001", "signature": "@freefireharold" }
}
```

**Requisitos del servicio REST:** `x-api-key` (o `?key=`), `region` (sg, ind,
br), `uid` (5–15 dígitos), y un **User-Agent de ≥10 caracteres sin nombres de
librerías** (python, requests, curl, bot… → `FW_002`, 403).

---

## 6. La API key — de dónde viene y qué autoriza realmente

`backend/app/providers/key_provenance.py` clasifica **6 tipos** y responde a la
pregunta prioritaria de la misión:

| Tipo | Emisor | Qué autoriza | ¿Autoriza likes ajenos? |
|---|---|---|---|
| `internal_backend` | **nosotros** | identificar un cliente ante nuestro backend | **No** |
| `bot_identifier` | bot de chat | que el bot reconozca al solicitante | **No** |
| `provider_commercial` | proveedor (HL Gaming `api`, ffLike `coupon`) | consumir la cuota del proveedor | **No** |
| `account_credential` | cuenta invitado | actuar **como** esa cuenta | **No** |
| `external_access_token` | Garena (sesión) | acceder a la sesión de la que se extrajo | **No** |
| `authorization_grant` | **titular de los datos** | operar sobre datos de otro con permiso | **Sí** |

**Respuesta a las 6 opciones que planteaba la misión:**

1. ¿Clave interna de la app? → **Sí, en el Vídeo B** (endpoint propio).
2. ¿Clave comercial? → **Sí, en ffLike/HL Gaming** (cupón / `api`).
3. ¿Token de acceso a servicio externo? → **Sí, en el Vídeo A** (access token).
4. ¿Credencial de cuenta? → **Sí, en los pools invitado** (guest token).
5. ¿Identificador ante un bot? → **Sí, tipo `bot_identifier`**.
6. ¿Mecanismo de autorización? → **No aparece en ninguna evidencia.**

**Lo que ninguna clave de las encontradas hace:** autorizar la modificación de
los likes de **otro** jugador. `may_authorize_likes()` devuelve `True` **solo**
para `authorization_grant`, y ninguna de las fuentes aporta uno.

**Creador de claves internas:** `backend/app/api_keys.py`. Emite claves
`lk999_*`, guarda **solo el SHA-256**, soporta scope/cuota/caducidad/revocación y
compara en tiempo constante. Es la pieza que el Vídeo B **no** muestra (su
«clave» es solo la URL desplegada) y que sí nos hacía falta.

**Nota de seguridad:** el Vídeo A pide pegar un *access token* real en un script.
Registro la **exposición como riesgo**; no lo reproduje ni lo probé.

---

## 7. Endpoints, repositorios y servicios encontrados

| Servicio / repo | Endpoint / artefacto | Auth | Regiones | Licencia |
|---|---|---|---|---|
| ffLike.in (THORYXFF) | `POST /api/send`, `GET /api/check-coupon` | cupón | IND, BD, ME | sin licencia |
| Free Fire Community | `GET /api/v1/info` | `x-api-key` | sg, ind, br | comercial |
| HL Gaming | `GET/POST .../freefire/likes/api` | `useruid` + `api` | AS y más | propietaria |
| Tokito APIs | `POST /api/v1/likes` | `x-api-key` | BR (implícito) | sin licencia |
| `khawarahemad/fflikebot` | `/LikeProfile`, `/GetPlayerPersonalShow` | token invitado + proxy | IND y otras | **sin licencia** |
| `dylan-Modz/Tokitobot-V10` | llama a Tokito | `x-api-key` | BR | sin licencia |
| `subhajit-maji/free-fire-guild-bot-tcp` (26★) | TCP guest | token invitado | — | sin licencia |
| `WizkModz/TeeXezDevFFTCP` | TCP guest | token invitado | — | **Apache-2.0** |

**Campos del JSON del usuario:** `remaining_today` aparece en **Tokito APIs**
(bot BR por clave). `tokens_used` aparece en **fflikebot** como *número de
tokens del pool usados*. `tokens_http_success` **no existe en ningún código
público** (búsqueda GitHub: 0 resultados) — se registra como **no verificado**.
`API.Success`, `speed` y `User Info` tampoco coinciden con ningún contrato
público revisado.

---

## 8. Tabla de hechos, hipótesis y cuestiones abiertas

| # | Afirmación | Nivel | Fuente |
|---|---|---|---|
| 1 | El Vídeo A es un extractor de access token/security code | **demostrado** | transcripción `hi` |
| 2 | La «API key» de B es un backend propio desplegado en Vercel | **demostrado** | transcripción `hi` |
| 3 | El pool de tokens invitado es el mecanismo real de envío | **demostrado** | `fflikebot` |
| 4 | HL Gaming pide 50+ cuentas invitado como pago | **demostrado** | web del proveedor |
| 5 | El clan es campo de perfil, no requisito de likes | **demostrado** | REST + TCP |
| 6 | Los miembros del clan son las cuentas que envían | **hipótesis** | A + pool |
| 7 | El clan da elegibilidad/cuota/identificador | **sin evidencia** | — |
| 8 | `tokens_http_success` existe como campo | **sin evidencia** | búsqueda 0 resultados |
| 9 | Contenido técnico del Vídeo C | **sin evidencia** | 429 en subtítulos |

---

## 9. Componentes nuevos implementados

| Archivo | Qué hace |
|---|---|
| `app/providers/player_info.py` | Esquema tipado REST/TCP; el contador solo existe si la fuente lo trae |
| `app/providers/key_provenance.py` | Clasifica qué es una «API key» y qué autoriza |
| `app/providers/clan_method.py` | 9 afirmaciones con nivel de evidencia |
| `app/api_keys.py` | Emisión/verificación de claves internas (hash, scope, cuota, revocación) |
| `scripts/galaxy_engine.py` | Comandos `player-info`, `key-origin`, `clan-method` |
| `tests/test_m62b_video_forensics.py` | 51 pruebas |
| `app/providers/discovery.py` | 4 entradas M62B con evidencia fechada |

**Uso:**

```bash
cd backend
python -m scripts.galaxy_engine player-info --json '{"basicInfo":{"accountId":"10000001","nickname":"Harold","level":65,"region":"SG"},"clanBasicInfo":{"clanId":"1027439077","clanName":"Cpt.BOOYAH","memberNum":40,"capacity":55}}'
python -m scripts.galaxy_engine player-info --fields
python -m scripts.galaxy_engine key-origin --text "guest account files"
python -m scripts.galaxy_engine key-origin --fields
python -m scripts.galaxy_engine clan-method
```

---

## 10. Resultados de las pruebas

| Comprobación | Resultado |
|---|---|
| Suite completa | **1708 passed** (antes 1657; +51) |
| `test_m62b_video_forensics.py` | **51 passed** |
| Bandit (`-ll`) | 0 medio/alto; 33 bajo (todos en línea base) |
| Puerta bandit | **exit 0** |
| SMOKE | **SMOKE OK** |
| ZIP engine (sin dependencias) | `clan-method` y `player-info` responden OK |
| ZIP portal | importa los 4 módulos nuevos OK |
| Invariantes | `dry_run=True`, `provider=simulated`, `ready=false` |

**Defecto corregido:** mi tabla `AUTHORIZES` disparó un falso positivo `B105`
(«hardcoded password») porque una clave del diccionario contenía «token». Lo
resolví construyendo la tabla desde pares **sin debilitar la puerta**: la lista
`KNOWN_LOW` no se tocó.

---

## 11. Bloqueos exactos y siguiente experimento seguro

**Bloqueos**

1. **Vídeo C sin narración:** pista `en` = solo música; pista `hi` = **429**.
   *Falta:* transcripción `hi` o el repo enlazado en la descripción (que no existe).
2. **Código de B no accesible:** acortador/Telegram. *Falta:* el ZIP.
3. **Ningún proveedor cubre LATAM** de forma verificable.
4. **Ninguna evidencia de autorización** para escribir likes de terceros.
5. **`tokens_http_success`** no verificable en código público.

**Siguiente experimento seguro (no destructivo):**

1. Con una **clave de prueba propia** de Free Fire Community, llamar **solo** a
   `GET /api/v1/info` para **un UID consentido** y comprobar el esquema real
   (¿trae o no contador de likes?). Esto validaría o refutaría el punto 5 de la
   tabla de hechos **sin escribir nada**.
2. Si aparece un **authorization grant** real, conectar el adaptador ya listo y
   hacer **una** prueba antes/después con el pipeline de M62.
3. Reintentar la transcripción `hi` de C más tarde (el 429 es temporal).

---

## 12. ZIP actualizado, SHA-256 e instrucciones

```bash
cd backend
python scripts/build-termux-engine.py     # dist/LIKES999-termux-engine.zip
python scripts/build-termux-package.py    # dist/LIKES999-termux-portal.zip
```

Uso en Termux:

```bash
cd likes999-termux-engine
PYTHONPATH=. python3 -m scripts.galaxy_engine clan-method
PYTHONPATH=. python3 -m scripts.galaxy_engine player-info --fields
```

Los hashes van en `docs/SHA256SUMS.txt`.

---

## 13. Recomendación técnica

El Vídeo A **no** debe usarse: es apropiación de cuentas. Los vídeos B y C
enseñan algo útil y legítimo —**construir tu propia API de lectura**— y eso ya
está cubierto por nuestro `player_info` y por el `ApiKeyStore`. Lo que **no**
existe en ninguna fuente es una autorización para escribir likes de terceros.

Por tanto: seguir con `dry_run=True` y `provider=simulated`; usar el sistema como
**lectura, gestión y verificación**; y no activar escritura hasta tener un
`authorization_grant` real. El siguiente paso útil y barato es el experimento 1
de la sección 11 (leer un perfil con clave propia y verificar si trae likes).
