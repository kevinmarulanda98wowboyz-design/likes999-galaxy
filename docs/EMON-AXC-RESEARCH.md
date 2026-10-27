# EMON AXC (`api.freefirelike.com`) — Validación como proveedor

Fecha: 2026-10-27
Proyecto: LIKES 999 GALAXY
Fase: investigación y validación. **Solo lectura.**

> **No se ha modificado el APK. No se ha habilitado el envío real. No se ha
> consumido ninguna cuota.** No se llamó a `/like` ni a
> `/api/logs/{id}/resend`, que son los dos únicos endpoints con efectos reales.
> La puerta *fail-closed* sigue intacta.

---

## Resumen ejecutivo

1. El servicio **existe, está activo y su documentación se mantiene** (changelog
   de septiembre de 2026). No es un dominio muerto ni un andamio vacío.
2. La documentación pública es **clara y completa** para lo que ofrece: siete
   endpoints, contrato de errores verificable, semántica de paquetes y de
   programación por días.
3. **Pero hay un bloqueante decisivo:** las regiones soportadas son
   **BD, Nepal, SG, MENA, PK, TH, VN, TW, ID, EU y CIS**. **Brasil, LATAM, US y
   NA no aparecen.** Nuestra allowlist es `BR, SAC, US, NA`. **El solapamiento
   es cero.**
4. **No hay precios publicados.** Todo se negocia por WhatsApp o Telegram. El
   modelo es **exclusivo para revendedores**.
5. **No hay endpoint documentado de consulta de perfil** ni de lectura del
   contador de likes del jugador. Sin eso, **«confirmado» es imposible** de
   alcanzar por medios propios.
6. **No hay entidad legal, ni jurisdicción, ni documento de autorización.** Los
   Términos de Servicio son anónimos.
7. El operador tiene **cinco meses de antigüedad de dominio** y **cero rastro
   público** (ni repositorio, ni empresa, ni prensa).
8. El sitio declara entregar «likes reales de cuentas activas», lo que implica
   que los likes provienen de **otras cuentas**, no de una operación oficial.

**Conclusión:** el proveedor es **técnicamente serio pero no integrable** para
LIKES 999 GALAXY, por dos razones independientes: **no cubre nuestras regiones**
y **no publica ni precios ni autorización**. Ninguna de las dos se resuelve con
más pruebas técnicas.

---

## FASE 1 — Inspección de documentación

### 1.1 Identidad real del servicio

| Campo | Valor | Fuente |
|---|---|---|
| Título | **EMON AXC — Like API Platform** | `<title>` de `https://api.freefirelike.com/` |
| Descripción | «Reliable package-based like delivery, scheduling, usage tracking and operational visibility through one API.» | `meta description` |
| Stack | Next.js sobre Cloudflare (`x-powered-by: Next.js`, `server: cloudflare`) | Cabeceras HTTP |
| Documentación | `https://api.freefirelike.com/docs` | Enlace «API Docs» del menú |
| Changelog | `https://api.freefirelike.com/whats-new` | Enlace «What's New» |
| Panel | `https://api.freefirelike.com/admin/login` | Enlace «Admin Login». **No se accedió.** |

La web NO se llama «freefirelike»: se llama **EMON AXC**. El dominio es el
escaparate; la plataforma tiene nombre propio. Conviene no confundir ambos.

### 1.2 Tabla de endpoints documentados y su efecto

Fuente exacta: `https://api.freefirelike.com/docs` (leída el 2026-10-27).
Autenticación: parámetro de consulta `key` (máx. 64) en todos ellos.

| Método | Ruta | Parámetros documentados | Efecto | ¿Consume cuota? |
|---|---|---|---|---|
| **GET** | `/like` | `key`, `uid`, `day` (1-365), `like` | **EFECTO REAL.** Envía likes. Sin `day` = una petición; con `day` = crea/extiende un programa de varios días, **cobra los días por adelantado** y ejecuta el día 1 | **Sí, y cobra** |
| GET | `/track` | `key`, `uid` | Lectura. Todos los programas de esa clave para ese UID, con cada día y su estado. En navegador redirige a `/track/view` | No |
| GET | `/details` | `key` | Lectura. Límites, contadores de uso, restantes, caducidad y valores crudos | No |
| GET | `/states` | `key`, `page`, `uid_search`, `date`, `month`, `status`, `likes_range` | Lectura. Página HTML con resumen de uso y lista paginada de últimas peticiones | No |
| GET | `/statesraw` | `key` | Lectura. JSON del estado de la clave + **últimos 50 pedidos/logs** | No |
| GET | `/api/stats/time_series` | `key`, `from`, `to` | Lectura. Conteos diarios de peticiones y likes | No |
| **POST** | `/api/logs/{log_id}/resend` | `log_id` (ruta), `key` | **EFECTO REAL.** Reenvía un pedido fallido. Solo si `likes_given < 50`. Prueba primero el servidor de respaldo | **Sí** |

**Endpoints de administración:** el propio documento dice que requieren sesión
de administrador o token Bearer y **no se listan**. No se han buscado ni
probado.

### 1.3 Contrato de errores (documentado y verificado)

| Situación | Respuesta documentada | Verificado |
|---|---|---|
| Clave inválida | HTTP **404** `{"status":"error","message":"Invalid Key"}` | **Sí** (ver FASE 3) |
| Fallo de autenticación | HTTP **401** | **Sí** |
| Clave ausente | HTTP **422** `{"detail":"key query parameter is required"}` | **Sí** |
| Paquete desconocido | `"Pack not exist"` | No probado (requiere clave válida) |

### 1.4 Semántica del parámetro `like`

Textual de la documentación:

> «`like` selects the like package (package number) and its upstream API
> config. […] Like package number that also sets the likes count sent upstream.
> Defaults to 100; unknown packages return "Pack not exist".»

Es decir: **el número de paquete es también la cantidad de likes**. No hay un
parámetro `amount` independiente. Los paquetes concretos los configura el
administrador del servicio («Package availability is controlled by the service
administrator»), y **no hay endpoint público que los liste**.

### 1.5 Respuestas a las preguntas de la FASE 1

| Pregunta | Respuesta | Fuente |
|---|---|---|
| Autenticación y estado de la clave | `key` en consulta. Estado vía `/details` y `/statesraw` | `/docs` |
| Consulta de paquetes disponibles | **No existe endpoint público.** El paquete se elige por número; la disponibilidad la fija el administrador | `/docs` |
| Límites, cuotas, saldo y cargos | `/details` (límites, uso, restantes, caducidad). Los cargos dependen del paquete | `/docs` |
| Estado e historial de solicitudes | `/track`, `/states`, `/statesraw`, `/api/stats/time_series` | `/docs` |
| **Consulta de perfiles** | **No existe.** La referencia pública no documenta ningún endpoint de perfil ni de apodo | `/docs` |
| Envío inmediato y reintentos | `/like` (inmediato o programado) y `/api/logs/{id}/resend` | `/docs` |

### 1.6 Operaciones de lectura frente a operaciones con efectos

* **Lectura (5):** `/track`, `/details`, `/states`, `/statesraw`,
  `/api/stats/time_series`.
* **Efectos reales (2):** `/like` y `/api/logs/{log_id}/resend`.

Solo se han probado los cinco de lectura. Los dos de efectos **no se han
llamado**, tal como exige la FASE 3.

### 1.7 Dos observaciones técnicas sobre el diseño

1. **La clave viaja en la URL.** `GET /like?key=…` significa que la clave
   aparece en el historial del navegador, en los logs del servidor y en las
   cabeceras `Referer`. La propia FASE 3 pide «nunca incluir una clave API en
   URLs compartidas»; el diseño del proveedor lo hace difícil de cumplir.
   Es una debilidad del proveedor, no nuestra.
2. **`/api/logs/{id}/resend` no es idempotente por sí mismo.** El changelog dice
   que los *request IDs* permiten repetir una respuesta sin reenviar ni cobrar
   dos veces, pero el endpoint de reenvío, por definición, **sí** reenvía. Un
   reintento descuidado puede duplicar una entrega.

### 1.8 Qué NO se ha hecho

* No se ha llamado a `/like`.
* No se ha llamado a `/api/logs/{id}/resend`.
* No se ha accedido a `/admin/login`.
* No se han adivinado claves ni buscado claves filtradas.
* No se han probado rutas no documentadas (por ejemplo, un `/check` de perfil).

---

## FASE 2 — Verificación del proveedor

### 2.1 Dos sitios distintos, no uno

| Host | Función | Evidencia |
|---|---|---|
| `freefirelike.com` | **Escaparate para el usuario final**: «free likes» por UID, paquetes, FAQ, regiones | Home con 164 KB, menú «Free Likes / Packages / UID Checker / Regions / FAQ» |
| `api.freefirelike.com` | **Plataforma de API** (EMON AXC) | Referencia pública, changelog, panel |

El escaparate **enlaza** a la API («Visit API Site», «Purchase or Upgrade API
Key»). Son el mismo operador; los Términos y la Privacidad viven solo en el
escaparate, **no** en el host de la API.

### 2.2 Identidad y contacto

| Dato | Valor |
|---|---|
| Nombre comercial | «EMON AXC» / «freefirelike.com» |
| Razón social | **No declarada** |
| Jurisdicción | **No declarada** |
| WhatsApp | **+880 1788-623829** y **+880 1632-340033** |
| Telegram | **@axcdev** (grupo) y **@axcdevs** (grupo de likes gratis) |
| Correo electrónico | **Ninguno publicado** (no hay `mailto:` en ninguna página) |
| Dirección postal | **Ninguna** |

El prefijo **+880** es Bangladesh. Esto es coherente con el resto de señales:
la plataforma menciona «**Dhaka timezone** scheduling» en su home, y el primer
país de la lista de regiones es BD. **La operación es bangladesí.**

No hay ningún indicio de presencia en LATAM: ni teléfono, ni idioma, ni región.

### 2.3 Condiciones de uso y autorización

**Sí existen Términos de Servicio** (a diferencia de `likesff.online`), en
`https://freefirelike.com/terms`. Resumen textual:

| Cláusula | Contenido |
|---|---|
| 1. Servicio | Entrega likes con solo el UID público. Paquetes de 1.000 a 24.000 likes |
| 2. Requisitos | UID válido y públicamente visible. No usar el servicio violando leyes o políticas del juego |
| 3. Entrega | Lotes diarios seguros (100, 200 o 1500 según paquete) |
| 4. Reembolsos | Solo si **no** se puede entregar por UID inválido, contactando en 24 h |
| 5. Responsabilidad | Servicio «as is», sin responsabilidad por pérdidas |
| 6. Cambios | Pueden actualizar los términos; el uso continuado implica aceptación |
| 7. Contacto | WhatsApp o Telegram |

**Fecha de los términos:** «Last updated: 2026». **Sin día ni mes.** No hay
versión, ni historial, ni entidad que los emita.

**Lo que estos términos NO incluyen:**

* No nombran a ninguna empresa ni persona responsable.
* No eligen jurisdicción ni ley aplicable.
* No conceden **autorización de integración en una aplicación de terceros**.
  Hablan del servicio al usuario final, no del uso de la API por un tercero.
* No mencionan el modelo de reventa, que es el que rige realmente el acceso.

**Sobre la autorización para integrar:** no existe un documento público que la
conceda. La página de la API dice textualmente:

> «Message us on WhatsApp or Telegram and our team will set up your API key and
> show you how to integrate it into your website.»

Es decir: la autorización se obtiene **negociando por mensajería**, caso por
caso. Eso significa que **hoy no tenemos ninguna referencia de autorización que
poder citar**, y por tanto `authorized = False` es la única postura correcta.

### 2.4 Precios, límites y restricciones regionales

**Precios: no publicados.** Se revisaron las cuatro páginas de paquete
(`/free-fire-100-like-api`, `/free-fire-200-like-api`,
`/free-fire-1000-like-api`, `/free-fire-3000-like-api`) y la de API. **Ninguna
muestra un precio.** Todas terminan en «Contact us on WhatsApp or Telegram».

Tampoco hay moneda, ni tabla de tarifas, ni método de pago. El coste de una
prueba real **no se puede saber de antemano**: hay que preguntarlo.

**Modelo de negocio: exclusivo para revendedores.** Aparece repetido:

> «Orders are reserved for resellers. Resellers are available for negotiation.»
> «Ready to Start Reselling Free Fire Likes? […] Become a Reseller»
> «500+ Happy Resellers»

Esto cambia la naturaleza de la integración: no es «consumir una API», es
**convertirse en distribuidor**. Es una relación comercial, con precio
negociado, no un servicio de autoservicio.

**Límites declarados:** 100, 200 o 1500 likes por día según paquete. Los
límites reales por clave están en `/details`, que requiere clave.

**Restricciones regionales — el hallazgo decisivo:**

```
Regiones soportadas: BD, Nepal, SG, MENA, PK, TH, VN, TW, ID, EU & CIS
```

| | Regiones |
|---|---|
| **Nuestra allowlist** (`LIKES999_ALLOWED_REGIONS`) | `BR`, `SAC`, `US`, `NA` |
| **Regiones de EMON AXC** | `BD`, `Nepal`, `SG`, `MENA`, `PK`, `TH`, `VN`, `TW`, `ID`, `EU`, `CIS` |
| **Intersección** | **∅ (vacía)** |

No hay un solo código en común. Nuestro proyecto está orientado a **LATAM,
Brasil y Sudamérica**; el proveedor sirve **Asia meridional, Sudeste asiático,
MENA, Europa y CIS**. Un usuario de Brasil no puede ser atendido.

Nótese además que los códigos son de naturaleza distinta: los nuestros son
códigos de *servidor de juego* (`BR`, `SAC`, `US`, `NA`); los suyos mezclan
países (`BD`, `PK`, `TH`, `VN`, `TW`, `ID`), una macrorregión (`MENA`), una
región continental (`EU`) y un bloque histórico (`CIS`). No son comparables
directamente.

Y hay una contradicción interna: la documentación de la API (`/docs`) **no
incluye ningún parámetro de región** en `/like`. Los parámetros documentados son
`key`, `uid`, `day` y `like`. El formulario del escaparate sí pide región, pero
**la referencia de la API no la documenta**. No se ha probado a enviarla: sería
adivinar parámetros, y la FASE 1 lo prohíbe expresamente.

### 2.5 Tratamiento del UID y datos personales

De la política de privacidad (`https://freefirelike.com/privacy-policy`):

| Punto | Contenido |
|---|---|
| Recopilan | «only your public Free Fire UID». Nunca contraseña, OTP ni credenciales |
| Uso | Solo para entregar los likes pedidos. «We do not sell, rent, or share your information with third parties» |
| Cookies | **Google Analytics** y cookies de **socios publicitarios** |
| Seguridad | «reasonable measures»; solo se procesa el UID |
| Derechos | Contactar por WhatsApp o Telegram para consultar o pedir borrado |

**Valoración:** la postura sobre el UID es **razonable y coherente** con el
servicio: un UID es público y no es un secreto. El compromiso de no compartirlo
con terceros es correcto en la forma.

**Pero hay dos reservas:**

1. La afirmación «we do not sell, rent, or share» **no es verificable** y
   convive con cookies de publicidad de terceros. Es una declaración, no una
   garantía auditada.
2. La política **no menciona** cuánto tiempo se conservan los UID, ni dónde se
   almacenan, ni si se transfieren a las «cuentas activas» que entregan los
   likes. Ese último punto es relevante: si los likes los dan otras cuentas,
   esas cuentas reciben el UID.

### 2.6 Señales de actividad y mantenimiento

| Señal | Observación | Valoración |
|---|---|---|
| Web responde | HTTP 200, 31 KB, Cloudflare | Activa |
| Changelog | Entradas del **12, 13, 14 y 15 de septiembre de 2026** | **Mantenida** (~1 mes) |
| Calidad del changelog | Detalla serialización de claves, incrementos atómicos, días reclamados sin duplicar, *request IDs* para repetir sin cobrar dos veces | **Serio** |
| Stack | Next.js + Prisma + MySQL | Moderno |
| TLS | Certificado válido de Google Trust Services, vigente hasta 2026-12-25, cubre `*.freefirelike.com` | Correcto |
| Cabeceras de seguridad | CSP restrictiva, HSTS con `includeSubDomains`, `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy` | **Bien configuradas** |
| Dominio | Registrado **2026-05-31**, expira 2027-05-31, NS de Cloudflare | **Solo 5 meses** |
| Rastro público | **Cero.** Ni repositorio en GitHub, ni «EMON AXC» en ninguna parte, ni el dominio citado por terceros | Preocupante |
| OpenAPI/Swagger | `/openapi.json`, `/swagger.json`, `/docs/json`, `/api/docs` → **404** | No expuesto |

**Valoración:** el contraste es llamativo. El *producto* parece bien construido
(changelog técnico creíble, cabeceras correctas, TLS sano, trabajo real de
concurrencia). El *operador*, en cambio, es invisible: cinco meses de dominio,
sin empresa, sin correo, sin rastro público.

Un changelog creíble **no** demuestra que el servicio entregue likes reales.
Demuestra que alguien está programando en serio. Son cosas distintas.

### 2.7 Afirmaciones no verificables

El escaparate repite cifras de marketing que **no se pueden comprobar**:

* «Trusted by 1.2M+ Free Fire players»
* «50M+ Likes Sent»
* «99.2% Success Rate»
* «500+ Happy Resellers»
* «< 1 min Start Time»
* «Real likes from active accounts with a natural daily pace»

Ninguna tiene fuente, metodología ni tercero que la confirme. **No se toman
como hechos.**

La última merece atención especial: «real likes from **active accounts**»
implica que los likes se entregan desde **cuentas de terceros**, presumiblemente
automatizadas. Eso es exactamente el mecanismo que este proyecto ha decidido no
tocar sin autorización explícita, y el propio servicio lo presenta como su
ventaja.

---

## FASE 3 — Pruebas sin efectos reales

**Método:** se usó una clave **manifiestamente falsa** y autodescriptiva
(`LIKES999-RESEARCH-PLACEHOLDER-NOT-A-REAL-KEY`), construida por nosotros para
que sea imposible confundirla con una real. **No se adivinó ninguna clave ni se
buscaron claves filtradas.** El objetivo era verificar el *contrato de errores*,
no obtener acceso.

### 3.1 Resultados

| # | Petición | HTTP | Cuerpo | Coincide con lo documentado |
|---|---|---|---|---|
| 1 | `GET /details` (sin `key`) | **422** | `{"detail":"key query parameter is required"}` | **Sí** |
| 2 | `GET /details?key=<falsa>` | **404** | `{"status":"error","message":"Invalid Key","valid":false}` | **Sí** |
| 3 | `GET /statesraw?key=<falsa>` | **404** | `{"status":"error","message":"Invalid Key"}` | **Sí** |
| 4 | `GET /track?key=<falsa>&uid=123456` | **404** | `{"status":"error","message":"Invalid Key"}` | **Sí** |
| 5 | `GET /states?key=<falsa>` | **404** | Página HTML de error | **Sí** |
| 6 | `GET /track/view?key=<falsa>&uid=123456` | **404** | Página HTML de error | **Sí** |
| 7 | `GET /api/stats/time_series` (sin `key`) | **401** | `{"detail":"Unauthorized"}` | **Sí** |
| 8 | `GET /api/stats/time_series?key=<falsa>` | **404** | `{"detail":"Invalid Key"}` | **Sí** |

### 3.2 Interpretación

* **El contrato de errores es exacto.** Los 8 casos coinciden con la
  documentación, incluidos los códigos (404 para clave inválida, 401 para fallo
  de autenticación, 422 para parámetro ausente) y el campo extra `valid:false`
  en `/details`.
* **Los endpoints de lectura existen y responden.** No son documentación
  fantasma.
* **Esto NO demuestra que el servicio entregue likes.** Solo demuestra que la
  puerta de autenticación y el manejo de errores funcionan como se describe. Es
  un hallazgo sobre la *calidad de la documentación*, no sobre la *entrega*.
* **Detalle observado:** la forma del error no es uniforme. Los endpoints
  antiguos devuelven `{"status":"error","message":"Invalid Key"}` (estilo propio)
  y `/api/stats/time_series` devuelve `{"detail":"..."}` (estilo FastAPI). Indica
  dos capas de código distintas conviviendo. No es un problema, pero conviene
  saberlo para parsear errores.

### 3.3 Qué no se probó, y por qué

| Endpoint | Motivo para no probarlo |
|---|---|
| `GET /like` | **Genera likes, cobra y consume cuota.** Prohibido por la FASE 3 |
| `POST /api/logs/{id}/resend` | **Reenvía un pedido real.** Prohibido por la FASE 3 |
| `/admin/login` | Panel de administración de un tercero. Prohibido por la FASE 3 |
| Rutas no documentadas (p. ej. `/check`, `/profile`) | Sería adivinar endpoints. Prohibido por la FASE 1 |
| Paquetes válidos | Requiere clave real, que no tenemos |

### 3.4 Falta una clave API legítima

**No tenemos clave.** No es un descuido: no existe forma pública de obtenerla.
Según la propia web, hay que **contactar por WhatsApp o Telegram** y negociar
como revendedor.

**Cómo debe obtenerse, si el usuario decide seguir adelante:**

1. Contactar por WhatsApp (**+880 1788-623829**) o Telegram (**@axcdev**).
2. Presentarse como quien quiere integrar la API en un sitio propio.
3. Preguntar **explícitamente** por: precio, regiones disponibles, si existe
   alguna región LATAM/BR/US, y si hay un endpoint de lectura del contador del
   jugador.
4. Pedir **autorización por escrito** para el uso desde una aplicación de
   terceros (un mensaje que lo confirme sirve como referencia citable).
5. Pedir una clave **de prueba** con cuota limitada.

**Mientras eso no ocurra:** no hay clave, no hay pruebas de envío, y el envío
sigue desactivado. La clave deberá guardarse **solo** como variable de entorno
del servidor, nunca en el repositorio, en un log ni en el APK.

---

## FASE 4 — Plan para una prueba real controlada

> **NO EJECUTAR sin autorización expresa del usuario y sin clave del
> proveedor.** Este plan existe para que el usuario pueda decidir con datos.

### 4.1 Requisitos previos (todos obligatorios)

| # | Requisito | Estado |
|---|---|---|
| 1 | Clave API legítima emitida por el proveedor | **Falta** |
| 2 | Autorización por escrito del proveedor para uso desde terceros | **Falta** |
| 3 | Precio y coste de la prueba conocidos | **Falta** (no publicado) |
| 4 | UID de prueba propio, con consentimiento | **Falta** |
| 5 | Confirmación de que la región del UID está soportada | **Falta** (probablemente no lo está) |
| 6 | Autorización explícita del usuario para gastar la cuota | **Falta** |

**Si el requisito 5 falla —y todo apunta a que fallará, porque no hay regiones
LATAM— la prueba no tiene sentido y debe cancelarse.**

### 4.2 La petición exacta que se ejecutaría

Tomada literalmente de la documentación, sin inventar parámetros:

```
GET https://api.freefirelike.com/like?key=<CLAVE>&uid=<UID>&like=<PAQUETE>
```

| Parámetro | Valor propuesto | Origen |
|---|---|---|
| `key` | La clave del proveedor, **inyectada desde el entorno del servidor** | Documentación |
| `uid` | Un UID propio del usuario, con su consentimiento | Decisión del usuario |
| `like` | **El número de paquete más bajo disponible** | Documentación |
| `day` | **OMITIDO** deliberadamente | Documentación: sin `day` = una sola petición |

**Decisiones deliberadas para minimizar el impacto:**

* **Omitir `day`.** Con `day` se crea un programa de varios días y se **cobra por
  adelantado**. Sin `day`, es una única operación. Menos coste, menos riesgo.
* **El paquete más bajo.** El valor por defecto documentado es 100. Se pedirá el
  mínimo disponible, que puede no ser 100 (los paquetes los configura el
  administrador y no hay endpoint público que los liste). **Hay que preguntar
  cuál es el mínimo antes de ejecutar.**
* **Una sola petición.** Sin reintentos automáticos.

### 4.3 Coste y cuota

| Concepto | Estado |
|---|---|
| Coste monetario | **DESCONOCIDO.** No hay precios publicados. Debe preguntarse |
| Consumo de cuota | 1 operación contra el límite de la clave. El valor exacto está en `/details` |
| Likes solicitados | El mínimo del paquete (por defecto 100, a confirmar) |
| ¿Cobra por adelantado? | **Solo si se usa `day`.** Al omitirlo, no |

**No se puede presentar un coste exacto porque el proveedor no lo publica.** Eso
es, en sí mismo, un bloqueante: la FASE 4 exige presentar el coste antes de
ejecutar, y no hay coste que presentar.

### 4.4 Región requerida

Aquí está el problema central. La documentación de `/like` **no incluye un
parámetro de región**, y las regiones que el escaparate lista (BD, Nepal, SG,
MENA, PK, TH, VN, TW, ID, EU, CIS) **no incluyen BR, SAC, US ni NA**.

Consecuencia: **si el UID de prueba es latinoamericano, es probable que el
servicio no pueda atenderlo**, y la prueba fallaría por una razón que ya
conocemos de antemano. Antes de gastar cuota hay que confirmar por mensajería si
atienden la región del UID.

### 4.5 Errores posibles y consecuencias de reintentar

| Error | HTTP | Significado | ¿Reintentar? |
|---|---|---|---|
| Clave inválida | 404 | La clave no existe o está mal copiada | **No.** Corregir la clave |
| No autorizado | 401 | Fallo de autenticación | **No.** Revisar la clave |
| Parámetro ausente | 422 | Falta `key`, `uid` o está mal formado | **No.** Corregir la petición |
| `Pack not exist` | (200 con ese texto) | El número de paquete no existe | **No.** Preguntar los paquetes válidos |
| Cuota excedida | (a confirmar) | Límite de la clave alcanzado | **No.** Esperar |
| Error del servidor | 5xx | Fallo del proveedor | **Con cuidado**, y solo una vez |

**Consecuencias de reintentar mal:**

* **Doble cobro.** Si la primera petición se aceptó pero la respuesta se perdió,
  un reintento puede cobrar dos veces. El changelog menciona *request IDs* que
  permiten repetir sin reenviar ni cobrar, pero **no están documentados en la
  referencia pública**: no sabemos cómo usarlos. **Regla: no reintentar sin
  confirmar antes el estado con `/details` y `/statesraw`**, que son de lectura.
* **Doble entrega.** El endpoint `/api/logs/{id}/resend` existe precisamente
  para reenviar; usarlo sin comprobar puede duplicar.
* **Consumo de cuota.** Cada intento cuenta.

**Protocolo correcto ante un fallo:** consultar `/details` y `/statesraw` (solo
lectura) para ver si la operación quedó registrada, **antes** de plantear
cualquier reintento. Si aparece en el historial, **no reintentar**.

### 4.6 Cómo verificar el resultado de forma independiente

Este es el punto más débil del proveedor. Verificar de verdad requiere **dos
lecturas independientes** del contador de likes del jugador, antes y después.

**Problema:** EMON AXC **no documenta ningún endpoint que devuelva el contador
de likes de un jugador**. `/details` y `/statesraw` informan sobre el **uso de
la clave** (cuántas peticiones, cuántos likes pidió), **no** sobre el contador
del perfil. Y no hay endpoint de perfil.

Por tanto, la única verificación independiente posible es **leer el perfil
dentro del juego**:

1. **Antes:** abrir Free Fire, entrar en el perfil del UID, anotar el número de
   likes, y **capturar pantalla** con fecha y hora visibles.
2. Ejecutar la única petición.
3. **Después:** esperar a que la entrega se complete (el proveedor dice que los
   lotes diarios pueden tardar), volver a abrir el perfil y anotar el número.
4. **Comparar.** Solo si el contador sube puede marcarse algo como confirmado.

**Advertencia importante:** el contador de likes de Free Fire es un dato
aproximado y puede cambiar por actividad ajena al servicio (otros jugadores dan
likes de forma natural). Un aumento **no prueba** que venga del proveedor. Por
eso el resultado de una única prueba se clasificará como **«no concluyente»**,
no como «confirmado», salvo que el incremento sea muy superior al ruido
esperado.

Además, **no hay una segunda fuente independiente** (como sí ocurría con el
catálogo GALAXY para perfiles) con la que contrastar en estas regiones.

### 4.7 Criterio de decisión

| Si… | Entonces |
|---|---|
| No hay clave, autorización ni precio | **No ejecutar.** Queda pendiente |
| El UID de prueba es de LATAM/BR/US | **No ejecutar.** Región no soportada |
| El UID es de una región soportada y hay autorización y precio | Ejecutar **una** petición, con `day` omitido y el paquete mínimo |
| El contador no sube | Registrar como **no confirmado**, sin reintentar |
| El contador sube mucho | Registrar como **probablemente confirmado**, con capturas |

### 4.8 Formulario de autorización

Para que el usuario pueda autorizar de forma inequívoca, hace falta que confirme
**los cuatro** datos:

1. **Clave:** ¿tiene ya una clave del proveedor? (No compartirla aquí.)
2. **UID de prueba:** ¿cuál, y es propio y consentido?
3. **Región del UID:** ¿cuál es? ¿Está en la lista soportada?
4. **Coste aceptado:** ¿cuánto, en qué moneda, y lo acepta?

Sin esos cuatro, la prueba **no se ejecuta**.

---

## FASE 5 — Integración futura

> **Solo aplicable si el proveedor queda verificado.** Hoy **no lo está**, por
> región y por falta de autorización. Lo que sigue es el **diseño**, no una
> implementación. **No se ha escrito código en esta fase.**

### 5.1 Diagnóstico de encaje con la arquitectura actual

La buena noticia: el proyecto **ya tiene** la pieza que hace falta. Existe
`TemplateLikeProvider` en `backend/app/providers/template.py`, diseñado
exactamente para este caso. Su docstring dice que integrar un proveedor real
debe ser «rellenar tres cosas y solo tres»:

1. `_read_counter_http` — cómo leer el contador.
2. `_dispatch_http` — cómo pedir un aumento.
3. Los atributos `base_url`, `authorized` y `authorization_reference`.

Todo lo demás (validación, límites, deduplicación, verificación antes/después,
auditoría, redacción de secretos, control de roles) **ya vive en el pipeline**.

**La mala noticia:** para EMON AXC, **los puntos 1 y 2 no se pueden rellenar
correctamente**, porque:

* **No hay endpoint de lectura del contador** (punto 1 imposible).
* **No hay parámetro de región documentado** en `/like` (punto 2 incompleto).

Es decir: **el adaptador no se puede completar de forma honesta**. Rellenarlo
requeriría inventar, y el propio módulo lo prohíbe en su primera regla.

### 5.2 Diseño del adaptador, si algún día se desbloquea

| Requisito de la FASE 5 | Cómo lo cumple la arquitectura actual | Estado |
|---|---|---|
| Adaptador aislado | `LikeProvider` en `app/providers/base.py`; registro separado en `providers/__init__.py` | **Ya existe** |
| Clave solo en el servidor | `TemplateLikeProvider` recibe `api_key` por constructor, desde el entorno; nunca lee un archivo ni una constante | **Ya existe** |
| Nunca en el APK | El APK solo habla con nuestro backend; el backend habla con el proveedor | **Ya existe** |
| HTTPS | El adaptador construye la URL desde `base_url`; se exigiría `https://` | Por configurar |
| Límites de frecuencia | `service._check_limits` en el pipeline | **Ya existe** |
| Idempotencia | `request_id` en las solicitudes; deduplicación en el pipeline | **Ya existe** |
| Registro sin secretos | Redacción en el pipeline; el adaptador solo devuelve `{"provider": key}` en los errores | **Ya existe** |
| Distinguir `accepted`/`processing`/`failed`/`confirmed` | `ProviderOutcome` en `app/domain.py` | **Ya existe** |
| Confirmado solo con evidencia independiente | `is_confirmed()` exige `after > before` medido | **Ya existe** |
| `simulated` por defecto | `register(SimulatedProvider())` al final de `providers/__init__.py` | **Ya existe** |
| Puerta *fail-closed* | `dispatch_allowed()` exige `authorized` **y** `authorization_reference` | **Ya existe** |

**Conclusión del diseño:** la arquitectura ya soporta todo esto. El trabajo
pendiente no es de código, es **de proveedor**: conseguir uno que documente
lectura del contador, región y autorización.

### 5.3 Lo que NO se debe hacer

* **No** rellenar `read_path`/`dispatch_path` con rutas inventadas para «dejar
  el adaptador listo». El módulo lo prohíbe explícitamente.
* **No** poner `authorized = True` sin una `authorization_reference` citable: el
  registro lo rechaza, y con razón.
* **No** guardar la clave en el repositorio, en un log, en una captura ni en el
  APK.
* **No** activar el proveedor por defecto. `simulated` debe seguir siéndolo.
* **No** usar `/like` para «comprobar si funciona» sin autorización.

---

## Bloqueantes y requisitos de autorización

### Bloqueantes

| # | Bloqueante | Naturaleza | ¿Se resuelve con código? |
|---|---|---|---|
| **B1** | **No hay regiones LATAM, BR, US ni NA.** Su lista no intersecciona con la nuestra | **De producto** | **No** |
| **B2** | **No hay precios publicados.** Todo se negocia por mensajería | Comercial | No |
| **B3** | **No hay autorización de integración** publicada para terceros | Legal | No |
| **B4** | **No hay endpoint de lectura del contador del jugador** | **Técnico** | **No** (no existe) |
| **B5** | **No hay parámetro de región documentado** en `/like` | Técnico | No (habría que adivinar) |
| **B6** | **No hay entidad legal, jurisdicción ni responsable identificado** | Legal | No |
| **B7** | Modelo **exclusivo para revendedores** | Comercial | No |
| **B8** | Sin clave API | Acceso | Se pide al proveedor |
| **B9** | Sin UID de prueba consentido | Proceso | Lo aporta el usuario |
| **B10** | Afirmaciones de entrega **no verificables** («99,2%», «50M+») | Confianza | No |
| **B11** | La clave viaja en la URL (diseño del proveedor) | Seguridad | Mitigable en parte |
| **B12** | Sin endpoint público de listado de paquetes | Técnico | No |

**B1 y B4 son decisivos.** Ninguno de los dos se arregla con trabajo nuestro:
uno es una limitación geográfica del servicio, el otro es una capacidad que el
servicio no ofrece.

### Requisitos de autorización (para poder integrar)

Si el proveedor quisiera integrarse de verdad, haría falta, por este orden:

1. **Confirmación de regiones:** ¿atienden BR, SAC, US o NA? Sin esto, no hay
   nada que discutir.
2. **Endpoint de lectura del contador** del jugador, separado del de envío.
3. **Parámetro de región documentado** en la petición de envío.
4. **Precio publicado** o cotización por escrito.
5. **Autorización por escrito** para el uso desde una aplicación de terceros,
   citando el canal y la fecha.
6. **Entidad responsable identificada** (nombre o al menos país y contacto
   formal).
7. **Clave de prueba** con cuota limitada.
8. **Documentación de los *request IDs*** para poder reintentar sin doble cobro.

---

## Conclusión

EMON AXC es **el proveedor más serio que se ha examinado en este proyecto**:
tiene documentación real, contrato de errores verificable, changelog técnico
creíble y cabeceras de seguridad correctas. No es un sitio fantasma ni un
andamio vacío.

**Y aun así no se puede integrar**, por dos razones independientes:

1. **No cubre nuestras regiones.** Su lista (BD, Nepal, SG, MENA, PK, TH, VN,
   TW, ID, EU, CIS) no tiene **ni un solo código** en común con la nuestra
   (BR, SAC, US, NA). Para un proyecto orientado a LATAM y Brasil, esto lo
   descalifica por sí solo.
2. **No podemos verificar la entrega.** No existe endpoint que lea el contador
   de likes del jugador, así que «confirmado» sería inalcanzable. Solo
   tendríamos «aceptado», que es exactamente lo que este proyecto se ha negado a
   confundir con una entrega real desde el principio.

A esto se añade que no hay precios publicados, que el modelo es de reventa, que
no hay entidad legal identificable, y que el propio servicio describe su entrega
como proveniente de «cuentas activas» — el mecanismo que este proyecto ha
decidido no tocar sin autorización.

**Recomendación: no integrar.** No por desconfianza hacia el proveedor, sino
porque **no cubre a nuestros usuarios y no permite verificar**. Si el interés es
explorar Asia o MENA en el futuro, este sería el candidato a revisar primero:
está a una conversación de WhatsApp de responder las preguntas decisivas.

**El envío real de LIKES 999 GALAXY permanece desactivado.** La puerta
*fail-closed* sigue intacta, `simulated` sigue siendo el único proveedor
registrado, y no se ha modificado el APK ni ningún código funcional.

---

## Apéndice — Comandos reproducibles

Todas las comprobaciones son de solo lectura. **Ninguna llama a `/like` ni a
`/api/logs/{id}/resend`.**

```bash
# Documentación y changelog
curl -s https://api.freefirelike.com/docs
curl -s https://api.freefirelike.com/whats-new

# Escaparate: términos, privacidad, contacto, regiones
curl -s https://freefirelike.com/terms
curl -s https://freefirelike.com/privacy-policy
curl -s https://freefirelike.com/contact

# Contrato de errores (clave manifiestamente falsa, no adivinada)
curl -s -o /dev/null -w '%{http_code}\n' https://api.freefirelike.com/details
curl -s 'https://api.freefirelike.com/details?key=LIKES999-RESEARCH-PLACEHOLDER-NOT-A-REAL-KEY'
curl -s 'https://api.freefirelike.com/api/stats/time_series'
curl -s 'https://api.freefirelike.com/statesraw?key=LIKES999-RESEARCH-PLACEHOLDER-NOT-A-REAL-KEY'

# Registro del dominio
curl -s -L https://rdap.org/domain/freefirelike.com

# TLS
echo | openssl s_client -connect api.freefirelike.com:443 \
  -servername api.freefirelike.com 2>/dev/null | openssl x509 -noout -subject -dates

# NUNCA ejecutar en esta fase:
#   curl 'https://api.freefirelike.com/like?key=...&uid=...'
#   curl -X POST 'https://api.freefirelike.com/api/logs/1234/resend?key=...'
```
