# MISIÓN 62C — GALAXY METHOD LAB

**Fecha:** 2026-10-29
**Rama:** `feature/galaxy-profile-intelligence`
**Alcance:** análisis forense de 7 vídeos, descubrimiento de proveedores, taxonomía de
resultados de 8 estados, laboratorio local reproducible y pruebas.
**Invariantes respetados:** `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
dispatch real **deshabilitado**. Sin despliegue, sin push, sin remotos, sin commits.

> Resumen en una frase: los 7 vídeos describen **un mismo mecanismo** (cuentas
> invitado + JWT + cuerpos protobuf cifrados), el proveedor que el usuario
> recordaba como «Legacy7» ya estaba identificado como **LegacyC7**
> (`legacyc7.com.br`), y lo que faltaba no era más código de envío sino una
> **taxonomía honesta** de resultados y un **laboratorio reproducible** — ambos
> entregados y probados aquí. No se ha encontrado ningún proveedor autorizado
> para LATAM, y se informa con evidencia.

---

## 1. Metadatos reales de los 7 vídeos

Todos obtenidos con `yt-dlp` (`--dump-json`), no inferidos.

| # | ID | Canal | Publicado | Duración | Vistas | Subtítulos |
|---|---|---|---|---|---|---|
| 1 | `NjdBbfDgr4E` | Code2Crypto | 2026-09-08 | **42 s** | 2 332 | **ninguno** |
| 2 | `y1VSr8feqRU` | KYVRO X | 2026-10-18 | 1 224 s | 213 | hi, en, es, pt |
| 3 | `_bgfc1f0yho` | TURKY HUB | 2026-06-10 | 515 s | 773 | hi, en, es, pt |
| 4 | `0mB5-v_8UrI` | Developer zone | 2026-09-18 | 1 224 s | 17 119 | hi, en, es, pt |
| 5 | `qW72EWVPw3E` | Tarikul DevZone | 2026-03-11 | 176 s | 4 487 | **ninguno** |
| 6 | `ALFEiDRJEoE` | KING LUFFY | 2026-10-17 | 63 s | 55 | hi, en, es, pt |
| 7 | `wKMy-Fpt-Wc` | Sounava777 | 2026-08-24 | 1 253 s | 1 699 | hi, en, en-orig, es, pt |

### 1.1 Hallazgo de integridad: el vídeo 2 es una re-subida del vídeo 4

El vídeo 2 (`y1VSr8feqRU`, KYVRO X) y el vídeo 4 (`0mB5-v_8UrI`, Developer zone)
tienen **duración idéntica (1 224 s)** y transcripciones con **similitud 0,9961**
(`difflib.SequenceMatcher`). Es el **mismo material** republicado por otro canal,
con la misma descripción («How to Make Free Fire Like API or Bot»), la misma
estructura y los mismos archivos de Telegram. Por tanto, de los 7 vídeos, **solo
6 son material original**; 2 y 4 cuentan como uno.

### 1.2 Disponibilidad real de transcripciones

| Estado | Vídeos | Nota |
|---|---|---|
| Transcripción obtenida | 2/4, 6, 7 | 3 conjuntos distintos (2≡4) |
| Sin subtítulos | 1, 5 | El vídeo 1 dura 42 s y no tiene pista alguna |
| Bloqueado por 429 | 3 | `_bgfc1f0yho` no se pudo descargar (429 persistente tras múltiples reintentos con distintos `player_client`) |

Los vídeos 1 y 5 quedan, por tanto, **no analizados en su contenido**, y el 3
**parcialmente**. No se inventa lo que no se pudo leer.

---

## 2. Fichas técnicas por vídeo

### 2.1 Vídeo 4 — `0mB5-v_8UrI` (Developer zone) — **analizado al completo**
Es el material más detallado y el eje del método. Duración 1 224 s; 17 119 vistas.

Pasos que describe, en orden:
1. Descargar un ZIP del canal de Telegram («Like API SRC» / «Like API SRC Part 2»).
2. Abrir `app.py` e introducir **una API key** propia («no cambiar nada más»).
3. Cambiar la versión del cliente de `OB54` a `OB555` (y `X-Unity-Version`).
4. Ajustar la hora de **reinicio de likes** por servidor: **IND 04:00**,
   **BD 03:30** (en IST/hora local del servidor).
5. Poner los **JWT tokens** (uno por servidor) en `tokens.json`; se **caducan cada
   6 h** y hay que renovarlos (o contratar «auto-update»).
6. Subir el proyecto a GitHub y desplegarlo en **Vercel**; la URL resultante se
   pega en `API.txt` y en el bot de Telegram.

Límites que el propio autor declara (transcrito literal del hindi):
- Cuenta de nivel **8-20**: aporta **20 likes**.
- Cuenta de nivel **21-30**: aporta **200 likes**.
- **Un like por cuenta y día**; 20 cuentas dan 20 likes, etc.

Advertencia de seguridad **del propio autor** (clave para el proyecto):
> «los JWT son tu ID y contraseña… a donde vayas, la ID llega al dueño del bot…
> el dueño podría filtrarla… por eso las IDs se filtran».

Es decir, el método **requiere entregar credenciales de cuentas** a un tercero.

### 2.2 Vídeo 2 — `y1VSr8feqRU` (KYVRO X) — **duplicado del vídeo 4**
Mismo contenido (similitud 0,9961). No aporta material nuevo. Su descripción
redirige a un canal de Telegram (`t.me/kyvro_x`) para «todos los archivos».

### 2.3 Vídeo 7 — `wKMy-Fpt-Wc` (Sounava777) — **analizado al completo**
Autor ya visto en M62B (vídeo C). Tutorial largo (1 253 s) con subtítulos
automáticos completos (hi/en/en-orig/es/pt). Refuerza el mismo mecanismo: JWT de
invitado, protobuf cifrado y envío por lotes. La pista adicional es que **el
propio autor se identifica como el que opera el bot** que captura las
credenciales que los usuarios le envían.

### 2.4 Vídeo 6 — `ALFEiDRJEoE` (KING LUFFY) — **analizado (63 s)**
Vídeo comercial corto. Muestra un bot de Telegram con `/like <UID>`, presume de
44 198 likes en su propio perfil y **vende** el paquete («500 = 20 IDs de nivel
10»). No es documentación técnica; es publicidad de un revendedor. Se clasifica
como **canal público / reportado**, no como proveedor documentado.

### 2.5 Vídeos 1 y 5 — **sin transcripción**
- Vídeo 1 (`NjdBbfDgr4E`, 42 s, Code2Crypto): sin subtítulos. Solo se puede
  registrar su título («Free Fire Like Increase Bot via Python & Termux
  Tutorial») y su descripción (etiquetas #Termux, #PythonScript).
- Vídeo 5 (`qW72EWVPw3E`, 176 s, Tarikul DevZone): sin subtítulos. Descripción:
  «Make your own free fire like API. Full source code & deploy guide», con enlaces
  a Telegram (`t.me/like_by_paglu`, `t.me/paglu_dev`).

Ambos se dejan como **material pendiente**, no analizado.

### 2.6 Vídeo 3 — `_bgfc1f0yho` (TURKY HUB) — **bloqueado**
Subtítulos presentes (hi/en/es/pt) pero **HTTP 429** persistente. Se reintentó con
los clientes `web_safari`, `android`, `android_vr`, `ios`, `mweb`, `tv` y por URL
directa, sin éxito. Queda **parcialmente analizado**: solo título
(«How To Create Free Fire Info API Key») y descripción (FF Info API).

---

## 3. Contraste: un único flujo coherente

Los vídeos 2, 4, 6, 7 describen **el mismo flujo**, coincidente con el hallazgo de
M62B y con el código real auditado en esta misión:

```
cuentas invitado  ->  JWT (OAuth del cliente)  ->  LoginReq (protobuf + AES-CBC)
        ->  serverUrl por region  ->  LikeProfile cifrado  ->  POST  ->  1 like/cuenta/dia
```

No es una API documentada de Garena: es la **reproducción del flujo del cliente
móvil** con credenciales de invitado. Eso es exactamente lo que el proyecto
prohíbe implementar.

---

## 4. Proveedores investigados en M62C

### 4.1 `kaifcodec/freefire-like-and-guest-api` — **hallazgo clave** (185★)

| Campo | Valor |
|---|---|
| Repositorio | `https://github.com/kaifcodec/freefire-like-and-guest-api` |
| Estrellas | **185** |
| Licencia | **PSL-1.0** (Protective Source License): solo uso lícito y no abusivo |
| Código | **real y completo**: `send_like.py`, `count_likes.py`, `get_jwt.py`, `encrypt_like_body.py`, `ff_proto/*.pb2` |
| Última actualización | 2026-04-30 |

Qué aporta como **evidencia** (no como integración):
- **Región → clúster, en código real**: `get_base_url()` en `send_like.py`:
  - `IND` → `client.ind.freefiremobile.com`
  - `{BR, US, SAC, NA}` → `client.us.freefiremobile.com`
  - resto → `clientbp.ggblueshark.com`
- **Códigos de región aceptados** (`count_likes.py`, `SUPPORTED_REGIONS`):
  `IND, BR, SG, RU, ID, TW, US, VN, TH, ME, PK, CIS`.
- **Mecanismo criptográfico**: protobuf serializado + AES-CBC con `MAIN_KEY`/`MAIN_IV`
  incrustadas, y `ReleaseVersion` dependiente del cliente.
- **Garantía de un like por invitado y objetivo** (`usage_history/guest_usage_by_target.json`).

Por qué se **rechaza** su uso (y no se integra):
1. Incrusta **credenciales de cuentas invitado** en el propio código.
2. Depende de **capturar cuentas ajenas con Frida**.
3. El envío de likes **no es una operación documentada ni autorizada** por Garena.

Valor para el proyecto: confirma, con código auditable, la relación región→clúster
y que **SAC pertenece al clúster US** — dato que en Misiones previas estaba marcado
como *inferencia*. `app/providers/region_map.py` ya listaba `SAC` bajo el clúster US
como suposición; este repositorio es la primera fuente de código que lo respalda.

### 4.2 `kaifcodec/freefire-jwt-generator-api` (48★)
Servicio FastAPI que genera el JWT de una cuenta invitado reproduciendo el flujo
del cliente móvil (`app/core.py`, `app/main.py`, `ff_proto/freefire_pb2.py`).
Mismo problema ético: se apoya en cuentas invitado. Se registra como evidencia.

### 4.3 `khawarahemad/fflikebot` (ya visto en M62B)
Protocolo TCP de invitado (protobuf + token + rotación de proxies). El contador de
likes **solo aparece por TCP**, no por la API REST de Player Info. No se implementa.

### 4.4 `gameskinbo.com` — **no es una API**
Tienda de recargas (Next.js) con productos BD/ID/SG y un «Free Fire Likes» como
**producto de pago manual**. `/api-docs` y `/api` devuelven **404**. Región BD,
fuera de la allowlist (BR/SAC/US/NA). Se registra como evidencia, no como proveedor.

### 4.5 `api.freefirelike.com` — **es EMON AXC** (ya en catálogo)
Contrato público real leído en `/docs`: `GET /like`, `/track`, `/details`,
`/states`, `/statesraw`, `GET /api/stats/time_series`, `POST /api/logs/{id}/resend`.
Autenticación por `key` (máx. 64); paquetes de likes (`like`), programación por días
(`day`), límites por clave. Regiones declaradas: BD, NP, SG, MENA, PK, TH, VN, TW,
ID, EU, CIS — **sin solape con BR/SAC/US/NA**. Sin autorización publicada.

### 4.6 «Legacy7» / «Legacy 7» — **identificado: LegacyC7**

Este era un objetivo explícito de la misión: «identifica primero el sitio o
proyecto exacto; no asumas que un nombre parecido es el correcto».

Resultado de la reverificación **hoy**:
- Búsqueda en GitHub (`legacy7`, usuarios y repos): solo cuentas personales y
  repos ajenos, **ninguno** relacionado con likes de Free Fire.
- Dominios candidatos: `legacy7.com` (200, cuerpo vacío de 114 bytes),
  `legacy7.in` (**dominio aparcado** en Hostinger), `legacy7.net` (**blog búlgaro
  «The Legacy»**), `legacy7.shop` (403), resto inexistente.
- **Ningún** `legacy7.*` es un servicio de likes.

El servicio que el usuario recordaba **ya fue identificado en una misión previa**
como **LegacyC7** — ver `docs/LEGACYC7-RESEARCH.md`:
- Sitio: `https://legacyc7.com.br/` (tienda Next.js pt-BR, «Sua central Free Fire»).
- Vende «2.000 likes» (R$ 20), «Turbo likes» (R$ 4,50) y **«contas bot»**.
- Su propio catálogo admite que en «Turbo likes» **la cantidad exacta varía**.
- **Cambio observado hoy (2026-10-29):** el sitio ahora responde **HTTP 403** tras
  un reto de Cloudflare («Just a moment...»); el 2026-10-27 respondía 200.

Conclusión: **«Legacy7» = LegacyC7**. No expone API, opera con cuentas bot y no es
integrable. Se añade al catálogo con esta identificación explícita.

### 4.7 Tabla comparativa (M62C)

| Proveedor | Tipo | Nivel | Código real | Regiones | ¿Integrable? | Motivo |
|---|---|---|---|---|---|---|
| `kaifcodec/freefire-like-and-guest-api` | repositorio | observado | **sí** | IND,BR,SG,RU,ID,TW,US,VN,TH,ME,PK,CIS | **no** | credenciales de invitado; no autorizado |
| `kaifcodec/freefire-jwt-generator-api` | repositorio | observado | sí | varias | no | cuentas invitado |
| `khawarahemad/fflikebot` | repositorio | observado | sí | IND+ | no | TCP de invitado; proxies |
| `gameskinbo.com` | sitio web | observado | no | BD | no | tienda, no API; fuera de allowlist |
| `api.freefirelike.com` (EMON AXC) | api pública | documentado | n/a | BD,NP,SG,MENA,PK,TH,VN,TW,ID,EU,CIS | no | sin solape BR/SAC/US/NA; sin autorización |
| **LegacyC7** (`legacyc7.com.br`) | sitio web | observado | no | BR | **no** | cuentas bot; cantidad variable; 403 hoy |
| `simulated` (interno) | adaptador | documentado | sí | BR,SAC,US,NA | **sí (dry-run)** | único adaptador activo; no envía |

---

## 5. Cobertura LATAM y regiones

- **Códigos de región reales**, según el código auditado (§4.1):
  `IND, BR, SG, RU, ID, TW, US, VN, TH, ME, PK, CIS`.
- **Relación región → clúster**, confirmada por código:
  - `BR, US, SAC, NA` → `client.us.freefiremobile.com`
  - `IND` → `client.ind.freefiremobile.com`
  - resto → `clientbp.ggblueshark.com`
- **LATAM**: `BR` está explícitamente soportado por ese código. `SAC` aparece en la
  misma rama que BR/US/NA (nuestro clúster US), lo que **respalda** la inferencia
  previa de `region_map.py`. No hay evidencia de códigos por país (CO, MX, CL…):
  LATAM se agrupa en el clúster US.
- **Advertencia honesta**: que el clúster sea US **no** significa que un UID de
  Colombia o México se identifique con el código `BR`. «Clúster del servidor» y
  «código de región a registrar» siguen siendo dos preguntas distintas
  (`docs/REGION-DETECTION.md`).
- **Lo que NO se hizo**: no se buscaron, compraron ni extrajeron bases de datos de
  jugadores; no se usaron cuentas de terceros.

---

## 6. Experimentación controlada

### 6.1 Matriz de pruebas (offline, loopback)

El laboratorio `scripts/m62c_method_lab.py` ejecuta 13 escenarios contra un doble
local (`127.0.0.1`), sin host externo, sin clave y sin cuenta. Resultado: **13/13**.

| # | Escenario | Estado alcanzado | Cómo |
|---|---|---|---|
| 1 | perfil inexistente | `sin_datos` | 404 del sandbox → no es contador cero |
| 2 | error de autenticación | `error` | cuerpo de error del sandbox |
| 3 | límite de tasa | `error` | `RATE_429` del sandbox |
| 4 | proveedor rechaza | `solicitud_rechazada` | outcome `rechazado` |
| 5 | aceptado sin medición | `aceptado_por_proveedor` | 2xx sin lectura |
| 6 | aceptado sin cambio | `sin_datos` | motor `sin_cambio`, delta 0 |
| 7 | cambio no atribuible | `cambio_observado` | delta 100 sin evidencia |
| 8 | confirmado independientemente | `confirmado_independientemente` | delta 100 + `provider_ack` fresco + lectura independiente |
| 9 | discrepancia declarado/medido | `discrepancia` | declarado 100, medido 50 |
| 10 | contador disminuye | `discrepancia` | delta −5 |
| 11 | identidad ambigua | `inconcluso` | uid distinto → par no comparable |
| 12 | libro forense encadenado | `inconcluso` | fuente no real → el libro **se niega a confirmar** |
| 13 | manipulación detectada | `error` | hash inválido tras alterar un registro |

**Regla central verificada**: un `aceptado` (o un 2xx, o `success: true`, o
`before + añadido == after`) **nunca** produce `confirmado_independientemente`. Solo
una lectura **independiente**, con identidad y región coincidentes y evidencia real
del proveedor, lo hace.

### 6.2 Prueba real de envío: **NO realizada**
No hay proveedor autorizado, no hay consentimiento documentado de un titular y el
dispatch real está deshabilitado por invariante. Por tanto **no hay resultados
antes/después reales** que reportar, y no se simulan como si los hubiera.

### 6.3 Un HTTP 200 no demuestra nada
El escenario 6 lo hace explícito: el proveedor «acepta» y el contador **no se mueve**;
el sistema lo clasifica como `sin_datos`, jamás como entrega.

---

## 7. Componentes nuevos implementados

| Archivo | Qué añade |
|---|---|
| `backend/app/result_taxonomy.py` | Taxonomía de 8 estados y su **mapeo puro** sobre los clasificadores reales. Fail-closed; nunca promueve una promesa a confirmación. |
| `backend/scripts/m62c_method_lab.py` | Laboratorio offline reproducible (13 escenarios) que compone sandbox → ruta de lectura → motor → libro. Salida humana, `--json` y `--out`. |
| `backend/tests/test_m62c_method_lab.py` | 26 pruebas de la taxonomía, el adaptador y el laboratorio. |
| `backend/app/providers/discovery.py` | Entradas M62C: `kaifcodec_guest_like`, `legacyc7`, `gameskinbo_store`, `fflike_api_repack`. |

### 7.1 Decisiones de diseño (y por qué)

- **No se creó un segundo clasificador.** La taxonomía es una **función pura** que
  mapea sobre `app.verification`, `app.operation_verification`,
  `app.observation_ledger` y `app.domain.ProviderOutcome`. Si fuera un clasificador
  paralelo, ambos podrían discrepar en silencio.
- **`operator_outcome` explícito.** El motor no emite veredicto cuando un par de
  lecturas no es comparable (p. ej. uid distinto), así que «consultado pero
  incomparable» se distingue de «nunca consultado» mediante el resultado del
  operador. Sin esto, un fallo de identidad se vería como `sin_datos`.
- **La discrepancia manda sobre la confirmación.** Si lo medido contradice lo
  declarado, el estado es `discrepancia` aunque la lectura sea independiente y la
  evidencia fuerte: la medición gana.
- **El libro forense ya rechazaba confirmar sobre fuentes no reales.** El
  laboratorio lo demuestra (escenario 12) en lugar de forzarlo.

---

## 8. Resultados de las pruebas

| Prueba | Resultado |
|---|---|
| Suite completa | **1 734 passed**, 1 warning (1708 previas + 26 nuevas) |
| Suite M62C | **26 passed** |
| Laboratorio | **13/13 escenarios**; salida 0 |
| Puerta bandit | **`bandit_gate_exit=0`** (33 hallazgos LOW, 0 medio/alto) |
| Smoke del backend | **SMOKE OK** |
| Estado del motor | `verdict: bloqueado`; dry-run activo; sin proveedor autorizado |
| Catálogo | 19 entradas; carga OK; sin cadenas tipo secreto |

Comandos reproducibles:
```bash
cd backend
../.venv/bin/python scripts/m62c_method_lab.py            # humano
../.venv/bin/python scripts/m62c_method_lab.py --json     # máquina
../.venv/bin/python -m pytest tests/test_m62c_method_lab.py -q
../.venv/bin/python scripts/bandit_gate.py
bash scripts/smoke.sh
```

---

## 9. Limitaciones, riesgos y tareas pendientes

### Limitaciones
1. El laboratorio usa un doble local: valida **nuestro** código, no Free Fire.
2. Sin fuente externa autorizada, la confirmación se demuestra contra el doble.
3. Vídeos 1 y 5 sin transcripción; vídeo 3 bloqueado por 429 → análisis parcial.
4. No hay prueba real antes/después (no hay proveedor autorizado ni consentimiento).
5. La relación región→clúster procede de código de terceros no oficial.

### Riesgos
1. **Filtrar credenciales**: todo el ecosistema de vídeos gira en torno a entregar
   cuentas invitado a un tercero. El proyecto **no** lo hace.
2. **Cuentas bot**: los proveedores «solo UID» (LegacyC7, EMON AXC) se apoyan en
   granjas de cuentas; integrarlos violaría el criterio de cuentas de terceros.
3. **Dependencia de versión**: el mecanismo real depende de `ReleaseVersion` del
   cliente; cualquier integración futura se rompería con cada parche del juego.
4. **Cambios de disponibilidad**: LegacyC7 pasó de 200 a 403 en dos días.

### Tareas pendientes
1. Obtener transcripción del vídeo 3 cuando el 429 ceda (reintento programado).
2. Analizar los vídeos 1 y 5 si aparecen subtítulos o transcripción manual.
3. Vigilar si aparece un **proveedor con autorización publicada** para BR/SAC/US/NA.
4. Integrar la taxonomía en la app Android como etiqueta visible de estado.
5. Conectar la taxonomía con el bot de WhatsApp (misión futura).

---

## 10. Archivos producidos y SHA-256

Archivos finales de M62C (se añaden a `docs/SHA256SUMS.txt`):

| Archivo | SHA-256 |
|---|---|
| `backend/app/result_taxonomy.py` | (ver `docs/SHA256SUMS.txt`) |
| `backend/scripts/m62c_method_lab.py` | (ver `docs/SHA256SUMS.txt`) |
| `backend/tests/test_m62c_method_lab.py` | (ver `docs/SHA256SUMS.txt`) |
| `docs/MISSION62C_METHOD_LAB.md` | (este documento) |

Regenerar los hashes con `bash scripts/hash-artifacts.sh`.

---

## 11. Recomendación técnica

1. **No integrar ningún proveedor de los investigados.** Todos exigen cuentas
   invitado de terceros, o no cubren LATAM, o no publican autorización.
2. **Consolidar la taxonomía de 8 estados** como el vocabulario visible del sistema
   (app, panel y bot), de modo que nunca se muestre una cantidad estimada como
   entregada.
3. **Reutilizar el laboratorio** como puerta de calidad: cualquier adaptador futuro
   debe pasar los 13 escenarios antes de considerarse.
4. **Mantener el dispatch deshabilitado** hasta que exista un proveedor autorizado
   por escrito **y** un consentimiento documentado del titular del UID.
5. **Siguiente paso concreto**: si el usuario puede aportar la URL exacta del
   servicio que recuerda (o confirmar que es LegacyC7), revisar si publica contrato
   y autorización; en caso contrario, cerrar la vía y centrarse en la gestión
   honesta de solicitudes.

> Conclusión: se entrega un sistema **funcional de gestión y verificación**, con
> laboratorio reproducible y pruebas que pasan, que **no finge enviar likes**. No se
> encontró un proveedor viable y autorizado para LATAM, y se documenta con evidencia.
