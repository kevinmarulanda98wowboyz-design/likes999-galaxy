# MISIÓN 62 — TELEGRAM API INTELLIGENCE, PROVIDER DISCOVERY & IMPLEMENTATION

**Proyecto:** LIKES 999 / LIKES999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-29 · **Base:** M58, M59, M60, M61 (no se reconstruyó nada)

Objetivo: avanzar desde M61 hacia una integración **verificable** de GALAXY
investigando proveedores, canales y bots públicos de Telegram, proyectos open
source y APIs documentadas, y construyendo la parte que **sí** se puede construir
sin autorización de terceros.

**Resultado honesto en una línea:** no existe hoy ningún proveedor público que
podamos integrar con confianza; sí hemos construido y probado el motor propio que
convierte la respuesta de *cualquier* proveedor futuro en un veredicto honesto.
Sigue `dry_run=True`, proveedor `simulated`, URLs reales vacías.

---

## 1. Verificación de estado real (Fase 0)

| Comprobado | Resultado |
|---|---|
| Rama / HEAD | `feature/galaxy-profile-intelligence` / `07105b0` |
| Estado Git | 35 modificados + 125 untracked preexistentes, **intactos** |
| Invariantes | `dry_run=True`, `provider=simulated`, `base_url`/`read_path`/`dispatch_path` vacías |
| `ready_for_real_dispatch` | `false` (bloqueo de **autorización**, no de código) |
| Framework de proveedores | Inspeccionado, **no reconstruido** |
| Documentos previos | `PROVIDERS.md`, `RESEARCH.md`, `HYPERLIKE-RESEARCH.md`, `LATAM-PROVIDER-RESEARCH.md`, `EMON-AXC-RESEARCH.md` — consultados para no duplicar |

---

## 2. Investigación pública (Fase 1)

Toda la evidencia se recogió por **acceso HTTP público directo**. La herramienta de
búsqueda Tavily no estaba disponible en esta sesión (error 432, cuota agotada), por
lo que **no** se pudo triangular con búsquedas; esto **limita** la confianza de los
hallazgos y se refleja en el nivel asignado a cada uno.

### 2.1 Búsqueda de «Legacy7» / «Legacy 7»

Se buscó explícitamente el servicio que el usuario recuerda con ese nombre. **No se
encontró** ningún proyecto, API ni canal llamado «Legacy7» o «Legacy 7» relacionado
con likes de Free Fire en las fuentes consultadas. No se asume que un nombre
parecido sea el correcto: queda como **no identificado**. Si el usuario aporta una
URL o captura, se puede retomar.

### 2.2 Canales y bots de Telegram

| Fuente | Qué es | Región que muestra | Nivel |
|---|---|---|---|
| `t.me/minister_likes` | MINISTER LIKES GROUP (owner `@minister_69`, ~1691 miembros) | BD | observado |
| `t.me/freelikes_ff` | AUTO LIKES (vendedor `@S_ZU_01`, ~1054 miembros) | «todas» (afirmado por el canal) | observado |
| `itz-paglu/Free-Fire-Like-Bot` (85★) | Bot con comando `/like <region> <uid>` | la que se pasa por comando | observado |
| `shahriarniki4/ff-likes-bot-telegram` (2★) | Bot Telegram | sin documentar | observado |
| `ikechukwuotis6928579/freefire-like-guest-telegram-bot` | Bot basado en cuenta **invitado** | sin documentar | observado |

Observaciones importantes:

- Un canal de Telegram que **vende** likes **no** es una API: no hay endpoint, ni
  contrato, ni forma de auditar el resultado. Es un humano (o un bot privado) al
  otro lado. No se integra nada por esa vía.
- Los bots que dependen de **cuentas invitado** implican tratar credenciales de
  terceros. Aunque son «gratis», su licencia y el tratamiento de esas credenciales
  no están documentados; **no** se usan. Queda registrado como riesgo, no como vía.
- `t.me/freelikes_ff` afirma cubrir «todas» las regiones. Es una **afirmación del
  propio canal**, sin verificación independiente: se registra como tal.

### 2.3 APIs de likes documentadas

| Servicio | Endpoint documentado | Parámetros | Regiones | Nivel |
|---|---|---|---|---|
| THORYXFF / `fflike.in` | `POST /api/send`; `GET /api/check-coupon` | `uid` + `coupon` | IND, BD, ME | documentado |
| EMON AXC / `api.freefirelike.com` | `GET /like?key=&uid=` | `key`, `uid` | BD, NP, SG, MENA, PK, TH, VN, TW, ID, EU, CIS | documentado |
| HL Gaming | `proapis.hlgamingofficial.com/main/games/freefire/likes/api` | `useruid`, `api`, `region`, `ff_uid` | IND, EU, NP, BD, SG, ME, TH, VN, ID, TW, RU, PK, **US** | documentado |
| Free Fire Community | `developers.freefirecommunity.com` | — | sg, ind, br | documentado |

Puntos críticos:

- **Ninguno** ofrece LATAM de forma verificable. Colombia/Perú/Chile (SAC) **no**
  aparecen en ninguna lista de regiones publicada. Esto contradice la suposición de
  que «si funciona en Brasil funciona en LATAM»: **no** se da por hecho.
- HL Gaming es el único que documenta `US` y el único que usa una región explícita
  en la llamada; su respuesta viene **anidada** bajo `result`/`usage`, no plana.
- `developers.freefirecommunity.com` es un hub de **estadísticas/craftland**, **no**
  de likes. Se registra para no confundirlo.
- Varios de estos servicios exigen una **clave de API** (`key`, `api`, `coupon`).
  Sin una clave emitida por el proveedor **no hay integración posible**, y obtenerla
  exige una relación con el tercero que no tenemos.

### 2.4 Repositorios de código

| Repo | Código real de envío | Licencia | Nivel |
|---|---|---|---|
| `nyckson06/likesff-v2` | Sí, pero llama a `botlikesff.rexapi.com.br` | MIT | observado |
| `freefire-dev/FF_Likes` (22★) | No verificado en esta sesión | sin declarar | observado |
| `Boubarad/free-api-like-freefire` | No verificado en esta sesión | sin declarar | observado |
| `mrjackff/FreeFire-Like-API` | No verificado en esta sesión | sin declarar | observado |
| `90xExe/FREE-FIRE-FREE-LIKE-API` (25★) | No verificado en esta sesión | sin declarar | observado |

- La mayoría **no declara licencia**: sin licencia, el código es «todos los derechos
  reservados» y **no** se puede reutilizar. Por eso **no** se copió código de ellos.
- Los que sí envían lo hacen contra **su propio** servidor externo, que es el que
  tiene el acceso real. Reimplementar el cliente no da acceso; el acceso está en el
  servidor del tercero.

---

## 3. Esquema tipado de respuestas (Fase 2)

`backend/app/providers/response_schema.py` — convierte la respuesta de un proveedor
en un objeto tipado, **sin adivinar**. Reconoce tres formas por los campos
realmente presentes y **rechaza** lo desconocido con `forma_de_respuesta_desconocida`.

| Forma | Campos distintivos | Origen |
|---|---|---|
| `friendly` | `Likes Before`, `Likes After`, `Likes Added`, `Success`, `speed`, `remaining_today` | respuestas planas «amigables» |
| `tokens` | `tokens_http_success`, `tokens_used` (+ contadores amigables) | respuestas con contadores de tokens |
| `likes_command` | `LikesBeforeCommand`, `LikesAfterCommand`, `LikesGivenByAPI`, `TokensUsed` | HL Gaming (anidado bajo `result`) |

Reglas de honestidad incorporadas:

- `tokens_http_success` / `tokens_used`: **NO** tienen definición pública. Se
  registran como número, **sin** interpretarlos como «likes aceptados».
- `remaining_today`: en HL Gaming es una cuota **por clave**, **no** por jugador.
- `verdict()` devuelve `no_confirmado` sin lectura independiente, y `confirmado`
  solo cuando existe una lectura **independiente** que lo respalda.
- `explain_fields()` documenta cada campo en lenguaje llano para el operador.

**Verificación aritmética de los ejemplos del usuario:**

| Ejemplo | `Likes Added` | `After − Before` | ¿Cuadra? | Veredicto sin lectura independiente | Con lectura independiente |
|---|---|---|---|---|---|
| A (UID 7340922937, VN) | 219 | 13362 − 13143 = **219** | Sí | no_confirmado | **confirmado** |
| B (UID 10964782575, VN) | 116 | 2255 − 2139 = **116** | Sí | no_confirmado | **confirmado** |

Ambos ejemplos son **aritméticamente coherentes**. Eso **no** demuestra que se
entregaran likes: solo demuestra que el proveedor no se contradice. La confirmación
exige una lectura externa al proveedor.

---

## 4. Catálogo de descubrimiento (Fase 3)

`backend/app/providers/discovery.py` — catálogo con **evidencia y fecha** por
entrada. Reglas: nada se marca `verificado`; `integrates_today` solo es `true` para
nuestro adaptador simulado.

Niveles: `documentado` < `observado` < `reportado` < `no_verificado`.
Tipos: `api_publica`, `bot_telegram`, `repositorio`, `canal_publico`, `sitio_web`.

| Clave | Nombre | Tipo | Nivel | Regiones | ¿Integrable hoy? |
|---|---|---|---|---|---|
| `fflike_thoryx` | THORYXFF / fflike.in | api_publica | documentado | IND, BD, ME | No |
| `emon_axc` | EMON AXC | api_publica | documentado | BD, NP, SG, MENA, PK, TH, VN, TW, ID, EU, CIS | No |
| `hl_gaming` | HL Gaming Official | api_publica | documentado | IND, EU, NP, BD, SG, ME, TH, VN, ID, TW, RU, PK, US | No |
| `ff_community` | Free Fire Community API Hub | api_publica | documentado | sg, ind, br | No |
| `minister_likes` | MINISTER LIKES GROUP | bot_telegram | observado | BD | No |
| `freelikes_ff` | AUTO LIKES | canal_publico | observado | «todas» (afirmado) | No |
| `paglu_bot` | Free-Fire-Like-Bot | repositorio | observado | por comando | No |
| `nyckson_likesff` | nyckson06/likesff-v2 | repositorio | observado | la del jugador | No |
| `railway` | Railway (infraestructura) | sitio_web | observado | — | No |
| `simulated` | Adaptador interno | repositorio | documentado | BR, SAC, US, NA | **Sí** |

`railway` se documenta explícitamente como **INFRAESTRUCTURA**: aloja servicios,
**NO aporta la capacidad** de enviar likes. Se incluye para no confundirlo con un
proveedor.

---

## 5. Pipeline de integración (Fase 4)

`backend/app/providers/normalization_pipeline.py` — función **pura** de sus
entradas: no hace peticiones, no abre sockets, no inventa valores.

1. **Normaliza** la respuesta (`response_schema`).
2. **Verifica** contra lecturas de contador **independientes** usando el
   `LikeVerificationEngine` existente — el proveedor **nunca** se califica a sí mismo.
3. **Clasifica** lo que no cuadra con el clasificador de M61 (12 tipos D01–D12), de
   modo que una discrepancia **conserva sus alternativas** en vez de colapsar en
   «fallo del proveedor».

Sin lecturas independientes, el pipeline **solo** normaliza y **no** confirma.

### 5.1 Defecto real encontrado y corregido

Al probar el pipeline con los contadores reales de los ejemplos del usuario
(13143 → 13362), el motor de verificación marcaba ambas lecturas como
`sospechosa` y **bloqueaba toda confirmación**.

**Causa:** `LikeVerificationEngine.assess()` comparaba el **valor absoluto** del
contador contra `max_plausible_jump` (5000 por defecto). Es decir: cualquier cuenta
con más de 5000 likes quedaba marcada como sospechosa. La propia documentación de
la política dice que el límite es sobre el **aumento**, no sobre el valor.

**Corrección:** el chequeo de salto se movió a `compare()`, donde **sí** se conoce el
delta. `assess()` ahora solo juzga lo que puede ver de una sola lectura
(negativo, parcial, obsoleta). Consecuencias:

| Caso | Antes | Después |
|---|---|---|
| Contador 13362, política 5000 | `sospechosa` (bloquea) | `valida` |
| Par real 13143 → 13362 | `inconcluso` | **`confirmado`** |
| Salto imposible 10 → 999999 | `inconcluso` | `inconcluso` (sigue bloqueado) |

Este era un defecto **propio y reproducible**, no un límite externo: habría
impedido confirmar *cualquier* cuenta real en el futuro. Queda cubierto por pruebas.

---

## 6. Experimentos y pruebas (Fase 5–6)

### 6.1 Matriz de pruebas

| Proveedor | Endpoint | Región | UID | HTTP | Likes ant./post. | Añadido | ¿Confirmado? | Nota |
|---|---|---|---|---|---|---|---|---|
| `simulated` | interno | BR/SAC/US/NA | `999000077` | — | — | 0 | n/a | modo simulación; no afirma nada |
| Ejemplo A (usuario) | — | VN | 7340922937 | — | 13143 → 13362 | 219 | **no** (autorreporte) / **sí** con lectura independiente | respuesta aportada por el usuario, no capturada por nosotros |
| Ejemplo B (usuario) | — | VN | 10964782575 | — | 2139 → 2255 | 116 | **no** / **sí** con lectura independiente | idem |
| Cualquier proveedor real | — | — | — | — | — | — | **no ejecutado** | sin autorización ni clave: **no se hizo ninguna prueba real** |

**No se ejecutó ninguna prueba real de envío.** No había proveedor autorizado, ni
clave, ni consentimiento del propietario de un UID. Por tanto la matriz **no**
contiene ningún HTTP real: no se inventan códigos ni respuestas.

### 6.2 Suite de pruebas

| Bloque | Resultado |
|---|---|
| `tests/test_m62_discovery.py` | 35 pruebas (esquema, catálogo, CLI, verificación) |
| `tests/test_m62_transport.py` | 20 pruebas (401/403/429/5xx, timeout, dry-run, redacción) |
| **Suite completa** | **1657 passed** (antes de M62: 1602) |
| Bandit (`-ll`, medio+alto) | 0 hallazgos |
| SMOKE | `SMOKE OK` |

Casos exigidos cubiertos: HTTP 200 con cuerpo de error, 401/403, 429, 5xx, timeout,
UID inválido, región no soportada, respuesta parcial, sin autorización, sin
credenciales, dry-run, secreto filtrado en logs, salto imposible, regiones
cruzadas, duplicados, y aritmética incoherente.

### 6.3 Defecto de empaquetado encontrado y corregido

Al añadir los módulos M62 a `app/providers/__init__.py`, el paquete Termux del portal
**dejó de arrancar** (`ModuleNotFoundError: app.providers.discovery`): el empaquetador
lleva una lista explícita de ficheros y no incluía los nuevos.

**Corrección:** se añadieron `discovery.py`, `response_schema.py`,
`normalization_pipeline.py` (y `verification.py` en el paquete del engine) a ambos
empaquetadores. Verificado extrayendo el ZIP y ejecutándolo **sin** dependencias
externas: `catalog` y `normalize` responden correctamente. Pruebas M18 en verde.

---

## 7. Qué podemos construir y qué no (Fase 4, decisión)

| Camino | Descripción | Viable hoy |
|---|---|---|
| **A. Motor propio** | Nuestro backend valida UID/región, aplica límites, encola, audita y verifica | **Sí** (construido) |
| **B. Adaptador por proveedor** | Un adaptador por cada proveedor verificado | **Sí** (plantilla lista; falta proveedor) |
| **C. Lectura de contador** | Fuente independiente para antes/después | **Parcial** (ff_community documenta perfiles, no likes) |
| **D. Escritura externa** | Enviar likes por un servicio de terceros | **No** (sin autorización ni clave) |
| **E. Verificación** | Distinguir «confirmado» de «no confirmado» | **Sí** (construido y probado) |

**Conclusión:** todo lo construible sin permiso de terceros **está construido**. Lo
único que falta es el camino **D**, y ese depende de un tercero que no ha autorizado
nada. Cualquier afirmación de que «ya envía likes» sería falsa.

---

## 8. Cobertura regional (LATAM)

| Región | ¿Aparece en documentación? | Veredicto |
|---|---|---|
| BR | Sí (`ff_community` lista `br`; nuestro simulado lo cubre) | reportado, sin endpoint de envío verificado |
| SAC (CO/PE/CL/EC…) | **No** en ninguna lista publicada | **no cubierto** |
| US | Solo `hl_gaming` | documentado por un proveedor, sin prueba |
| NA | Nuestro simulado | no aplicable a proveedor real |

No se da por hecho que una API que funciona en Brasil funcione en Colombia o en toda
LATAM: **no hay evidencia** de ello y no se inventa compatibilidad.

---

## 9. Seguridad y cumplimiento

- **Sin** contraseñas de Free Fire, tokens robados, claves privadas ni secretos en
  el APK. La plantilla de proveedor exige `requires_player_password = False`.
- **Sin** mecanismos de evasión de autenticación, suplantación ni elusión de
  protecciones. No se hicieron pruebas masivas ni se intentó saltar límites.
- Las claves del proveedor viven **solo** en el backend (variables de entorno); la
  app Android **no** contiene secretos de servidor.
- Redacción de secretos verificada por prueba: campos tipo `api_key`, cabeceras
  `Bearer` y tokens largos se sustituyen por `<redactado>` antes de registrarse.
- Bandit (medio+alto) limpio. El paquete Termux se verificó **sin** `.env` ni bases
  de datos.

---

## 10. Entregables de esta misión

| Entregable | Ruta |
|---|---|
| Informe técnico | `docs/MISSION62_TELEGRAM_PROVIDER_INTELLIGENCE.md` (este documento) |
| Tabla comparativa | sección 4 y `galaxy_engine catalog` |
| Código fuente | `backend/app/providers/{discovery,response_schema,normalization_pipeline}.py` |
| Corrección de defecto | `backend/app/verification.py` (`assess`/`compare`) |
| Pruebas | `backend/tests/test_m62_discovery.py`, `backend/tests/test_m62_transport.py` |
| CLI | `backend/scripts/galaxy_engine.py` → `catalog`, `normalize` |
| Paquetes | `dist/LIKES999-termux-engine.zip`, `dist/LIKES999-termux-portal.zip` (reconstruidos) |

### 10.1 Cómo usar lo nuevo

```bash
cd backend

# Catálogo completo con evidencia
python -m scripts.galaxy_engine catalog

# Un proveedor concreto
python -m scripts.galaxy_engine catalog --key hl_gaming

# Normalizar una respuesta (sin confirmar nada)
python -m scripts.galaxy_engine normalize --json '{"Success":true,"Likes Added":219,"Likes Before":13143,"Likes After":13362,"UID":"7340922937","region":"VN"}'

# Normalizar y verificar con lecturas independientes
python -m scripts.galaxy_engine normalize \
  --json '{"Success":true,"Likes Added":219,"Likes Before":13143,"Likes After":13362,"UID":"7340922937","region":"VN"}' \
  --before 13143 --after 13362 --before-independent --after-independent

# Qué significa cada campo
python -m scripts.galaxy_engine normalize --fields
```

---

## 11. Limitaciones, riesgos y pendientes

**Limitaciones**

1. Sin búsqueda web disponible (Tavily, error 432): la investigación se apoyó en
   acceso HTTP directo. Puede haber proveedores no encontrados.
2. «Legacy7» **no identificado**. Se necesita una URL o captura del usuario.
3. Los endpoints documentados pueden haber cambiado desde su publicación; no se
   ejecutaron contra ellos (sin clave ni autorización).
4. **Ningún** proveedor cubre LATAM de forma verificable.
5. Los contadores de los ejemplos son **autorreporte del usuario**, no capturas
   nuestras: sirven para validar la aritmética, no como evidencia de entrega.

**Riesgos**

1. Integrar un proveedor sin licencia/contrato expone a cambios silenciosos y a
   responsabilidad legal.
2. Los bots con cuentas invitado implican credenciales de terceros: riesgo de
   seguridad y de cumplimiento.
3. Un `200` o un `success: true` **no** demuestran entrega; el sistema lo refleja,
   pero un operador podría malinterpretarlo.

**Pendientes**

1. Obtener **una** fuente autorizada (lectura + escritura) o confirmar que no existe.
2. Identificar «Legacy7» con una pista del usuario.
3. Añadir el adaptador concreto cuando exista proveedor autorizado.
4. Integración con el bot de WhatsApp del grupo (M futura).

---

## 12. Recomendación técnica (siguiente paso)

El cuello de botella **no** es de ingeniería: es de **autorización de terceros**. Por
tanto el siguiente paso no es escribir más código, sino conseguir **una** de estas
dos cosas:

1. **Un proveedor con clave emitida** (p. ej. HL Gaming, único que documenta `US`),
   con permiso escrito para integrarlo y un UID de prueba consentido. Con eso, el
   adaptador ya está listo para conectarse y la verificación antes/después funciona.
2. **Confirmar que no hay proveedor viable.** En ese caso, LIKES 999 queda como
   sistema de **gestión, verificación y auditoría** de solicitudes por UID —útil y
   honesto— **sin** fingir que envía likes.

Entretanto, mantener `dry_run=True` y `provider=simulated`. No se debe activar el
envío real sin clave autorizada y consentimiento del propietario del UID.

---

## 13. Hash SHA-256 de los archivos finales

```
657f16fb99615717fb9c7f4e6b0bb6908c27f7d62ea4668bad05028ff7ac3c14  dist/LIKES999-termux-engine.zip
a80b3b152e920fd85e0ec7ceac3664b2f6e50d46013d337b4f817099846aaa90  dist/LIKES999-termux-portal.zip
bab790755958d4c96d9af3984f2b8eab0ad45b9afe7c09f0c21d83642dd54329  backend/app/providers/discovery.py
7e1685aae04387d6fc99e3280aae8d66b3b623699b604b030945baf37260f936  backend/app/providers/response_schema.py
fdf68ad6d62d96fd45f5c1ded879fcce3880e4c90b7fae7b25552b75b95c93ac  backend/app/providers/normalization_pipeline.py
d900ea1974c34bf73bb06e8b65b4c6d09d2cccbece3cc86cd99ebe8ed46a6f94  backend/app/verification.py
1539be0e5250870ff7be6b8ea68039fa0492c3bd1db61d05c2d5d0f137fd4789  backend/tests/test_m62_discovery.py
788203207df07256bb27891721285b22a93094570f75f0fcb98d481a04744a02  backend/tests/test_m62_transport.py
```

---

## 14. Estado final

- `dry_run=True`, `provider=simulated`, `ready_for_real_dispatch=false` — invariantes
  intactos.
- **1657 pruebas** en verde, Bandit limpio, `SMOKE OK`.
- Ningun commit, push ni remoto tocado (restriccion de la mision).
- La app Android **no** contiene secretos y **no** se declaro "lista" mas alla de lo
  que realmente hace (gestion y verificacion, no envio).
