# LIKESFF.ONLINE — Investigación histórica

Fecha: 2026-10-27
Proyecto: LIKES 999 GALAXY
Alcance: `https://likesff.online/`, su método de envío y su relación con los
dominios y repositorios parecidos.

> **No se ha modificado la aplicación.** Esta fase es solo investigación.

---

## Resumen ejecutivo

1. **El dominio `likesff.online` está registrado y pagado hasta 2027, pero hoy no
   resuelve.** Los nameservers de Cloudflare devuelven SERVFAIL: la zona existe
   en el registro pero no responde. El sitio está caído.
2. **Hubo un sitio real**, «Painel de Likes FreeFire Online», con una captura del
   2025-07-19 (registrado el 2025-07-05). Su operador se identifica como
   **BIELMOTAM** (Instagram `@bielmotam_ofc`).
3. **El botón «ENVIAR NOVOS LIKES» de ese sitio no enviaba likes a Free Fire.**
   El código archivado muestra que escribía un timestamp en Firebase
   (`likes/<deviceId>`): era la **valoración del propio panel**, no una operación
   sobre el juego. Los likes reales iban por otra vía.
4. **La API `/api/LIKE` existió**, pero **el código del servidor no es público**.
   Solo se conocen clientes que la llaman. Tres repositorios independientes
   exponen **tres claves distintas incrustadas**.
5. **El sitio declaraba explícitamente no tener relación con Garena.**
6. **Los clones sobreviven al original:** `likesff.com.br` (sitio distinto,
   Supabase) está vivo mientras `likesff.online` está muerto.
7. **Sin autorización, sin documentación y sin endpoint verificable, el envío
   real de LIKES 999 GALAXY permanece desactivado.**

---

## 1. Método y herramientas

| Fuente | Uso | Resultado |
|---|---|---|
| DNS sobre HTTPS (Cloudflare + Google) | Estado del dominio, con controles | SERVFAIL confirmado |
| RDAP (`rdap.org`) | Registro, fechas, nameservers | Registrado, vigente hasta 2027 |
| Wayback Machine (CDX + `id_`) | Capturas históricas | 1 captura útil: 2025-07-19 |
| API de GitHub (repos + código) | Código que menciona el dominio | 4 repositorios relevantes |
| HTTP directo (solo raíces) | Comprobar vida de dominios | Raíces, nunca rutas de envío |

**No se llamó a ningún endpoint de envío** (`/api/LIKE`, `/api/PASS`,
`/check_basic`). **No se usó ninguna clave** encontrada en el código público.
**No se accedió a la base de datos de Firebase** ni a ningún sistema privado.

---

## 2. El dominio hoy: evidencia dura

### 2.1 DNS

```
likesff.online  A     → SERVFAIL (Status 2)   en Cloudflare y Google, 5/5 intentos
likesff.online  NS    → SERVFAIL
likesff.online  SOA   → SERVFAIL
```

**Controles ejecutados para validar el método** (importante: sin controles, un
SERVFAIL podría ser un fallo mío):

| Dominio | Resultado | Significado |
|---|---|---|
| `discord.com` | NOERROR, 5 respuestas | El método funciona |
| `zzz-no-existe-999.online` | **NXDOMAIN** (Status 3) | Un inexistente da 3, no 2 |
| `likesff.online` | **SERVFAIL** (Status 2) | Distinto de NXDOMAIN |

`SERVFAIL` y no `NXDOMAIN` significa: **la delegación existe** (el TLD `.online`
conoce el dominio), pero los nameservers autoritativos no responden por la zona.
Es el patrón típico de una zona borrada en Cloudflare o de una cuenta suspendida.

### 2.2 Registro (RDAP)

| Campo | Valor |
|---|---|
| Nombre | `likesff.online` |
| Estado | `client transfer prohibited` |
| Registrado | **2025-07-05** 22:48:52 UTC |
| Expira | **2027-07-05** |
| Último cambio | 2026-06-17 21:31:08 UTC |
| Nameservers | `aspen.ns.cloudflare.com`, `kianchau.ns.cloudflare.com` |
| Registrador | handle 1636 |

Es decir: el dominio sigue pagado, pero el servicio no responde. No es un
dominio abandonado por impago; es un servicio apagado.

### 2.3 Historial de capturas

La Wayback Machine tiene **una sola fecha** con contenido:

```
20250719211736  308  (redireccion http -> https)
20250719212018  200  text/html
20250719212135  200  text/html   ← la captura util
```

No hay capturas de `/api/LIKE` ni de `/api/ff`. No hay capturas de 2026. La
única ventana histórica disponible es el 2025-07-19, catorce días después del
registro.

---

## 3. El sitio original: qué era realmente

### 3.1 Identidad del operador

Del texto de la captura:

> «📩 Não temos uma página de suporte ainda devido que **não somos uma equipe**,
> por isso, não é possível essa capacidade, Mas se precisa dar feedbacks, tem
> dúvidas, sobre o Painel ou da LIKE API para Dev's, Entre em contato conosco
> pelo **INSTAGRAM @ bielmotam_ofc** !!»

> «FF Likes Panel by **© BIELMOTAM** - 2025 Todos os Direitos Reservados.»

Y el pie del sitio dice «LikesFF API». La clave filtrada que aparece en el
cliente público incluye el sufijo `-bielmotam`, lo que **correlaciona
independientemente** el apodo con la API. Confianza: **alta**.

Se presenta como una persona, no como una empresa. No hay razón social, ni
dominio corporativo, ni equipo de soporte.

### 3.2 El botón «ENVIAR NOVOS LIKES» no enviaba likes al juego

Este es el hallazgo técnico más importante, y contradice la lectura ingenua.
El JavaScript archivado define:

```javascript
async function handleLike() {
    const hasLiked = await checkLikeLimit();
    if (hasLiked) { showDialog('like-limit-dialog'); return; }
    try {
        await db.ref(`likes/${deviceId}`).set({ timestamp: Date.now() });
        await updateLikePercentage();
        await updateLikeButtonState();
        showDialog('like-success-dialog');
    } catch (error) { ... }
}
```

`db` es Firebase Realtime Database (`mevmini-default-rtdb.firebaseio.com`).
La función **escribe un timestamp en `likes/<deviceId>`**. Eso es el botón
«🔥 ENVIAR NOVOS LIKES» del panel, acompañado del texto «0% das Pessoas
Avaliaram esse Painel como Gostei!!» y del diálogo «Avaliação Enviada com
Sucesso!».

Conclusión: ese botón era una **votación de popularidad del propio panel**, con
límite de una vez al día («Avaliação Diária!! Espere 24 Horas»). No tocaba Free
Fire.

Los likes de Free Fire iban por una vía distinta: la **LIKE API**, con un panel
aparte (`/dw/likes.html`). Que existieran dos cosas en el mismo sitio es
precisamente lo que confunde a un observador casual.

### 3.3 Declaraciones del propio sitio (textuales)

| Declaración | Implicación |
|---|---|
| «O Painel **não possui nenhuma ligação com a Garena FreeFire**!!» | El operador niega afiliación oficial |
| «a limitação de 100 likes por id FreeFire … **é imposta pela própria Garena FreeFire e não por nós**» | Atribuye el límite al juego, no a sí mismo |
| «O Painel de LIKE API estará sendo **recriado** … permitindo a **revenda** ou uso privado do sistema de likes, criação de BOTs» | El modelo de negocio era revender acceso |
| «Não temos uma página de suporte ainda **devido que não somos uma equipe**» | Operación unipersonal |
| «Os serviços do Painel **podem entrar em manutenção** por um período indeterminado … horas, dias ou até mesmo semanas» | Indisponibilidad esperada, no excepcional |
| «Sem nenhum risco de banimento nem danos a sua conta» | **Afirmación del vendedor**, sin respaldo. No es verificable y no debe creerse |

La última fila importa: un servicio que revende likes y garantiza «sin riesgo de
ban» es exactamente el tipo de afirmación que este proyecto no debe asumir.

---

## 4. La API que sí existía: `/api/LIKE`

El código del servidor **no es público**. Lo que se conoce son **clientes** que
la llaman. Tres repositorios independientes permiten reconstruir el contrato.

### 4.1 Contrato observado

| Aspecto | Observado | Fuente |
|---|---|---|
| URL base | `https://likesff.online/api/LIKE` | los tres clientes |
| Modo consulta | `?uid=<uid>&cache=true&key=<clave>&region=BR` | `apolossh` |
| Modo envío | `?id=<uid>&key=<clave>&mode=process_add&likes=<n>&region=BR` | `apolossh` |
| Endpoint de pase | `https://likesff.online/api/PASS?key=<clave>&id=<uid>` | `kratosstore280-web` |
| Consulta auxiliar | `https://likesff-info.squareweb.app/check_basic?id=` | `kratosstore280-web` |
| Región | `BR` en todos los ejemplos. **No hay evidencia de otras regiones** | — |
| Cantidades | 20-220 (manual), 440, 660, 880, 1100, 2200, 3300, 4400, 5500, 11000 | `apolossh` |

### 4.2 Esquema de respuesta

Campos que los clientes leen, en dos de los tres repos:

```
nickname, id, region, level,
likes_before, likes_end, likes_added, likes_failed,
likes_required, key, key_remaining, key_message,
status, message, res, login_end_formatted, exp, members, requests, uids, timestamp, count
```

**Correlación importante:** `likes_before` / `likes_end` / `likes_added` son los
mismos tres campos que `voidh7/Gregory-BotV1` consume como
«Likes Antes / Likes Depois / Likes Enviados» (documentado en fases anteriores).
Esto **vincula** el prior art de la fase anterior con `likesff.online`: no son
dos servicios distintos, es el mismo linaje de panel. Confianza: **media-alta**
(coincidencia de esquema exacta; no hay confirmación del proveedor).

Además existe `likes_failed`, un contador de fallos que ninguno de los clientes
muestra al usuario. Su sola existencia sugiere que el servicio **no siempre
consigue** todos los likes pedidos. Es un dato relevante: refuerza que
«enviados» es una intención, no una garantía.

### 4.3 Credenciales expuestas públicamente (redactadas)

Tres repositorios distintos incrustan claves en código público. **No se
reproducen completas aquí** y no se han usado. Se indica su ubicación para que
el hallazgo sea verificable:

| Repositorio | Archivo | Clave (redactada) |
|---|---|---|
| `apolossh/apolossh.github.io` | `dw/likes.html` | `LIKESFF-Panel-key-…` |
| `likes10/Likesff-api` | `.env.example` | `LIKESFF-N7M5…` |
| `kratosstore280-web/Likes-premium` | `index.js` | `LIKESFF-KLFF-…` |

Las tres empiezan por `LIKESFF-` pero **son distintas**, lo que indica que el
servicio repartía claves por cliente (coherente con «revenda»).

**No se ha usado ninguna.** Usar una clave ajena, aunque esté publicada, sería
acceder a un servicio con credenciales de tercero: exactamente lo que la tarea 6
prohíbe.

### 4.4 El mecanismo de envío no es auditable

Búsqueda de código en GitHub de los términos del servidor:

| Búsqueda | Resultado |
|---|---|
| `"process_add"` | 105.472 resultados, **ninguno relacionado** (ruido: es un nombre genérico) |
| `"LIKESFF-Panel-key"` | 1 resultado (el cliente, no el servidor) |
| `"likesff.online/api/PASS"` | 1 resultado (el cliente) |
| `LIKESFF-` + key | 4 resultados, **todos clientes** |

**No existe implementación pública del lado servidor.** Cómo se convierte
`mode=process_add&likes=440` en likes reales dentro del juego es una **caja
negra**. No se puede auditar, y por tanto no se puede confiar.

---

## 5. Original frente a clones

| Dominio | DNS | HTTP raíz | Qué es | Relación |
|---|---|---|---|---|
| **`likesff.online`** | **SERVFAIL** | sin respuesta | El original (captura 2025-07-19, operador BIELMOTAM) | **Caído** |
| `likesff.com.br` | NOERROR | 200 | Sitio **distinto**: Supabase, login Google, Discord propio, «até 220 por dia» | Parecido, **no idéntico** |
| `likesff-info.squareweb.app` | NOERROR | 404 | Host auxiliar de `check_basic` citado por un cliente | Auxiliar del original |
| `kuromi-system-tech.onrender.com` | NOERROR | 200 | Endpoint de `api/likesff?id=` usado por `OliveiraHg/Zzz` | **Clon** (otro host, misma ruta relativa) |
| `world-ecletix.onrender.com` | NOERROR | (fase anterior: 404) | Usado por `Gregory-BotV1` | Tercero del mismo linaje |

**Cómo se distingue el original de los clones:**

1. **Por la ruta de la API.** El original usa `/api/LIKE`; los clones usan rutas
   distintas (`/api/likesff`, `/api/ff`) en hosts distintos.
2. **Por la infraestructura.** El original usaba Firebase; `likesff.com.br` usa
   Supabase. Son sistemas separados.
3. **Por la fecha.** El original es de julio de 2025. `likesff.com.br` no
   aparece en el prior art de 2025 y hoy está vivo mientras el original está
   muerto: es un sucesor o un imitador, no el mismo servicio.
4. **Por la coincidencia de esquema.** `likesff.com.br` **no** menciona
   `likesff.online` ni `api/LIKE` en su HTML, así que no hay vínculo declarado.

`likesff.com.br` comparte el nombre y el número «220», pero **no hay evidencia
que lo vincule** al original. Podría ser el mismo operador con otro dominio, o
un tercero aprovechando el nombre. **No se afirma ninguna de las dos cosas.**

---

## 6. Riesgos de seguridad detectados

La tarea 4 pedía buscar simulaciones, dependencias caídas, credenciales
incrustadas y riesgos. Resultados:

| # | Riesgo | Detalle | Gravedad |
|---|---|---|---|
| R1 | **Sesión de WhatsApp completa publicada** | `kratosstore280-web/Likes-premium` tiene `auth_info/` con `creds.json`, cientos de `pre-key-*.json`, `device-list-*.json` y `lid-mapping-*.json`. Es una **sesión viva de Baileys**. Quien la use opera como el dueño del número | **Crítica** |
| R2 | **Claves de API incrustadas** | Tres repositorios con claves `LIKESFF-…` en código público | Alta |
| R3 | **Números de teléfono expuestos** | En `index.js` y en los `device-list-*.json` hay números de Brasil (55…). Son datos personales de terceros | Alta |
| R4 | **Sin licencia** | `likes10/Likesff-api` y `kratosstore280-web/Likes-premium`: sin licencia. `OliveiraHg/Zzz`: sin licencia. Solo `apolossh` tiene Apache-2.0 (que no cubre el servicio) | Media |
| R5 | **Servicio no auditable** | El lado servidor no es público; no se puede verificar qué hace con el UID | Alta |
| R6 | **Simulación disfrazada de API** | `likes10/Likesff-api` se presenta como «API de likes», pero su `src/server.js` (273 bytes) solo devuelve `'Hello World!'`. Es un andamiaje vacío | Media |
| R7 | **Dependencia caída** | El original ya no resuelve; los clientes que dependían de él están rotos | Media |
| R8 | **Promesa de «sin riesgo de ban»** | Afirmación del vendedor, no verificable | Media |

**Sobre R1:** no se leyó el contenido de `auth_info/`. Solo se listó el
directorio. Documentar su existencia es un hallazgo de seguridad legítimo;
copiar su contenido no lo sería. Se recomienda **no clonar ese repositorio**.

**Sobre R3:** los números visibles son datos personales. No se reproducen aquí.

---

## 7. ¿Existe API documentada? ¿Condiciones de uso?

**No.** No hay documentación, ni página de términos, ni contrato, ni sitio de
desarrollador. El propio sitio decía que **no tenía soporte** porque no eran un
equipo, y que la API estaba «sendo recriada» para permitir reventa.

Lo único que se conoce del contrato es lo que **terceros** escribieron al
consumirlo. Eso no es documentación oficial: es arqueología.

**Consecuencias para la integración:**

* No hay `authorization_reference` posible.
* No hay términos que citar.
* No hay región confirmada más allá de `BR`.
* No hay endpoint vivo: el dominio no resuelve.

Por tanto, `likesff.online` **no puede** activar el envío real. No por política,
sino porque técnicamente no existe servicio al que llamar.

---

## 8. Hechos, hipótesis y bloqueantes

### Hechos (con fuente)

| # | Hecho | Fuente |
|---|---|---|
| F1 | El dominio no resuelve: SERVFAIL, distinto de NXDOMAIN | DNS-over-HTTPS + controles |
| F2 | Registrado 2025-07-05, expira 2027-07-05, NS de Cloudflare | RDAP |
| F3 | Existió «Painel de Likes FreeFire Online»; operador BIELMOTAM / `@bielmotam_ofc` | Captura 2025-07-19 |
| F4 | El botón de likes del panel escribía en Firebase, no en Free Fire | JS archivado, `handleLike()` |
| F5 | El sitio negaba relación con Garena | Texto de la captura |
| F6 | La API `/api/LIKE` usaba `key`, `id`/`uid`, `region=BR`, `mode=process_add`, `likes` | 3 clientes independientes |
| F7 | Esquema de respuesta con `likes_before`/`likes_end`/`likes_added`/`likes_failed` | 2 clientes |
| F8 | Tres claves distintas expuestas en repos públicos | GitHub |
| F9 | El código del servidor no es público | Búsquedas de código |
| F10 | `likesff.com.br` está vivo y es un sistema distinto (Supabase) | HTTP + HTML |
| F11 | `kratosstore280-web/Likes-premium` publica una sesión de WhatsApp completa | Listado del repo |
| F12 | El esquema coincide con el de `Gregory-BotV1` (fase anterior) | Comparación |

### Hipótesis (no confirmadas)

* **H1.** `likesff.com.br` es el sucesor del original por el mismo operador.
  Comparte nombre y el número «220», pero **no declara vínculo**. No confirmada.
* **H2.** El linaje `Gregory-BotV1` → `likesff.online` → `likesff.com.br` es el
  mismo servicio bajo varios dominios. Plausible por esquema y fechas, sin
  prueba.
* **H3.** `mode=process_add` encolaba la petición y un sistema aparte aplicaba
  los likes. Consistente con `likes_failed` y con «puede entrar en mantenimiento
  semanas», pero el servidor no es auditable.
* **H4.** Las claves por cliente corresponden a un modelo de reventa, tal como
  anunciaba el sitio.
* **H5.** El límite de «100 likes por id» lo imponía realmente el juego. Es lo
  que decía el sitio; no hay forma de verificarlo y el vendedor tiene interés en
  decirlo.

### Bloqueantes

| # | Bloqueante | Estado |
|---|---|---|
| B1 | El dominio no resuelve | **Insalvable hoy.** No hay servicio |
| B2 | No hay documentación ni condiciones de uso | Sin resolver |
| B3 | El código del servidor no es auditable | Sin resolver |
| B4 | No hay referencia de autorización | Sin resolver |
| B5 | No hay endpoint de solo lectura vivo para verificar antes/después | Sin resolver |
| B6 | No hay UID de prueba consentido | Sin resolver |
| B7 | Solo se conoce la región `BR` | Sin resolver |

Los bloqueantes B2–B7 son los mismos de fases anteriores. **B1 es nuevo y es
decisivo: no hay nada a lo que conectarse.**

---

## 9. Requisitos si apareciera un proveedor legítimo

Si en el futuro `likesff.online` (u otro) reapareciera y quisiera integrarse,
haría falta, en este orden:

1. **Servicio vivo y estable** (no SERVFAIL).
2. **Documentación oficial** del contrato: URL base, parámetros, regiones.
3. **Autenticación propia emitida a este proyecto**, no una clave encontrada en
   GitHub.
4. **Endpoint de solo lectura** del contador, separado del de envío.
5. **Condiciones de uso publicadas** que permitan el consumo desde un tercero.
6. **Referencia de autorización por escrito.**
7. **Declaración de regiones** admitidas (BR y cuáles más).
8. **Límites documentados** por UID, por IP y por día.
9. **Comportamiento en mantenimiento** definido, para no confundir error con
   entrega.
10. **UID de prueba consentido**, con lectura antes y después por vía
    independiente.

Solo entonces se rellenaría `TemplateLikeProvider` y se recorrería el plan de
validación de `docs/DISCORD-INTEGRATION.md` §4.

---

## 10. Pruebas reproducibles

Cualquiera puede repetir estas comprobaciones. Ninguna llama a un endpoint de
envío ni usa credenciales.

**Estado del DNS, con control para validar el método:**

```bash
# SERVFAIL (2) en el objetivo; NXDOMAIN (3) en un inexistente; NOERROR (0) en uno sano
curl -s "https://cloudflare-dns.com/dns-query?name=likesff.online&type=A" \
     -H 'accept: application/dns-json'
curl -s "https://cloudflare-dns.com/dns-query?name=zzz-no-existe-999.online&type=A" \
     -H 'accept: application/dns-json'
curl -s "https://cloudflare-dns.com/dns-query?name=discord.com&type=A" \
     -H 'accept: application/dns-json'
```

**Registro del dominio:**

```bash
curl -s -L "https://rdap.org/domain/likesff.online"
```

**Captura histórica (texto completo del sitio original):**

```bash
curl -s "http://web.archive.org/cdx/search/cdx?url=likesff.online&output=text&fl=timestamp,statuscode"
curl -s "https://web.archive.org/web/20250719212135id_/https://likesff.online/"
```

**Código público que menciona el dominio:**

```bash
# Requiere GITHUB_TOKEN
curl -s -H "Authorization: Bearer $GITHUB_TOKEN" \
  "https://api.github.com/search/code?q=%22likesff.online%22"
```

Resultados esperados: 3 capturas, todas del 2025-07-19; 4 repositorios con el
dominio; 0 resultados para el código del servidor.

---

## 11. Conclusión

`likesff.online` fue un **panel de reventa de likes operado por una sola
persona** (BIELMOTAM), sin relación con Garena, sin equipo, sin soporte y sin
documentación. Su botón de likes más visible ni siquiera enviaba likes al juego:
votaba por el propio panel. La API real existía, pero su servidor nunca fue
público, repartía claves por cliente, y hoy el dominio está caído con SERVFAIL.

**No hay proveedor viable.** No es una conclusión de política: no hay servicio
al que conectarse.

Además, el ecosistema alrededor es peligroso: uno de los repositorios publica
una **sesión de WhatsApp completa**, y tres publican claves de API. Nada de eso
debe tocarse.

**Recomendación:** cerrar esta línea de investigación. `likesff.online` no
aporta nada integrable, y su sucesor `likesff.com.br` no está vinculado por
evidencia y usa un modelo (login con Google, Supabase) que tampoco ofrece
autorización documentada.

El envío real de LIKES 999 GALAXY **sigue desactivado**, como en las fases
anteriores. La vía verificada sigue siendo el explorador de perfiles por UID y
el catálogo GALAXY, que son de solo lectura.

### Siguiente paso más útil

Si el interés es histórico, lo que falta es una **segunda captura** del sitio
(la única es del 2025-07-19) o el contacto con `@bielmotam_ofc` para preguntar
si la API sigue existiendo. Si el interés es operativo, la respuesta es que
**no hay nada que integrar** y conviene no dedicar más esfuerzo a este dominio.
