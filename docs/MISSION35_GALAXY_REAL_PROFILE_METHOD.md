# Misión 35 — GALAXY REAL PROFILE METHOD

**Proyecto:** LIKES999 GALAXY · backend v0.4.0 · APK 0.4.0 / versionCode 4
**Rama:** `feature/galaxy-profile-intelligence`
**Fecha (UTC):** 2026-10-28 · consultas entre 22:23Z y 22:49Z
**Entregable único de la misión.** Solo documentación. **No** se hizo ninguna
consulta autenticada, **no** se solicitó ni imprimió ninguna clave, **no** se
compró ningún plan, **no** se registró ninguna cuenta, **no** se cambió código,
pruebas, configuración operativa ni base de datos, y **no** hubo commit, push,
merge ni despliegue.

> **Veredicto (adelanto):** **Bloqueo resuelto a nivel de CONTRATO y de COSTE,
> no a nivel de DATOS.** El núcleo de la Misión 32 ya está **construido
> exactamente para la forma de `freefirecommunity`** y su `User-Agent` ya **pasa
> el firewall** de ese proveedor. El único paso que falta es **obtener una
> clave**, y eso no puede hacerse en esta misión (prohibido registrarse/comprar).
> **No hay evidencia autenticada de datos reales**, así que **el objetivo no se
> declara cumplido**. Se entrega el bloqueo concreto y la opción de menor coste.

---

## 1. Diagnóstico preciso del bloqueo

### 1.1 Qué parte del sistema funciona (auditado en código)

| Componente | Estado | Evidencia |
|---|---|---|
| Interfaz `ProfileSource` + `ProfileService` | ✅ Implementada | `app/profile_source.py:75,751` |
| `OfflineSampleProfileSource` (por defecto) | ✅ Funciona, `is_real_data=false` | `app/profile_source.py:485` |
| `HttpProfileSource` (real, apagada) | ✅ Implementada; **inactiva** sin URL+clave | `app/profile_source.py:525` |
| Parser `parse_documented_profile` | ✅ Implementado, **forma camelCase** | `app/profile_source.py:137` |
| Caché TTL + single-flight | ✅ Implementado | `app/galaxy.py` (`ProfileCache`, Misión 32) |
| Endpoint público `/api/public/profile` | ✅ Implementado | `app/main.py`, `tests/test_public_profile.py` |
| Fábrica `build_source` (env-driven) | ✅ Implementada | `app/galaxy.py:315` |
| Config `profile_api_base_url` / `profile_api_key` / `profile_api_user_agent` | ✅ Existen | `app/config.py:144,149,158` |
| Adaptador para el proveedor real | ✅ **Es el mismo `HttpProfileSource`** | — |
| **Clave de proveedor** | ❌ **Ausente** | `settings.profile_api_key` vacío |

**No falta código de adaptador.** El contrato ya existe y es reutilizable. Lo que
falta es **la credencial**, y ninguna parte del sistema la tiene.

### 1.2 La causa raíz exacta

```
profile_source            = offline-sample   (default; no hace red)
profile_api_base_url      = (vacío)
profile_api_key           = (vacío)
→ HttpProfileSource.configured == False
→ fetch() devuelve status=no_consultado, error_code=fuente_no_configurada
```

El bloqueo **no** es técnico ni de diseño: es una **credencial ausente**. El
sistema está correctamente *fail-closed*.

---

## 2. Métodos investigados y evidencia (las 4 evidencias, separadas)

Se reutiliza la metodología de la Misión 34: **E1** documentación, **E2** permiso
legal, **E3** endpoint accesible, **E4** datos reales autenticados.

| Candidato | E1 Doc | E2 Permiso | E3 Accesible | E4 Datos reales | Coste del acceso real |
|---|---|---|---|---|---|
| **freefirecommunity** | ✅ OpenAPI 3.0.3 | ✅ ToS permisivos | ✅ 401 vivo | ❌ | **$1 / ₹99** (Trial Pass, 500 req) |
| **GamesKinbo** | ✅ docs HTML | ❌ sin ToS de API | ✅ 401 vivo | ❌ | **$0** (50/mes) |
| **HL Gaming** | ✅ docs HTML | ❌ exige permiso escrito | ✅ 400 vivo | ❌ | $0 (25-50/día) |

### 2.1 Hallazgo decisivo A — el contrato del parser coincide con FFC, no con GamesKinbo

Esto **no** estaba documentado en misiones previas y es el hallazgo técnico
central de esta misión. Se reproduce con código real del núcleo (sin red):

```
FFC (camelCase) → parse_documented_profile(...)
  status: parcial | nickname: Test | region: BR | level: 65
  likes: 12345 | br_rank: 323 | clan: C | pet: 1300000071 | credit: 100

GamesKinbo (PascalCase) → parse_documented_profile(...)
  status: parcial | nickname: None | region: br | level: None | likes: None
```

- El parser busca `basicInfo.nickname`, `basicInfo.liked`, `basicInfo.level`…
- **FFC** documenta exactamente `{"basicInfo": {"nickname", "level", "rank",
  "region", "seasonId"}, "clanBasicInfo": {...}, "petInfo": {...},
  "creditScoreInfo": {...}, "profileInfo": {...}, "socialInfo": {...}}` → **encaja
  1:1**.
- **GamesKinbo** documenta `{"AccountInfo": {"AccountName", "AccountLevel",
  "AccountLikes", ...}, "AccountProfileInfo": {"BrMaxRank", ...}}` → **el parser
  devuelve `None` en todos los campos**. Integrarlo exigiría escribir un
  adaptador de esquema nuevo.

**Conclusión:** el núcleo de la Misión 32 se construyó contra la **forma
`basicInfo`/camelCase**, que es la de **freefirecommunity**. Esa es la fuente
para la que el sistema **ya está listo**.

### 2.2 Hallazgo decisivo B — la URL y el User-Agent ya encajan con FFC

Comprobado con código real (sin red):

```
base_url.rstrip          = https://developers.freefirecommunity.com/api/v1
URL resultante           = https://developers.freefirecommunity.com/api/v1/info
configured               = True
documented_regions       = ('sg', 'ind', 'br')
default UA               = LIKES999/0.4 (+https://example.invalid/likes999)
tokens bloqueados en UA  = ninguno
```

- `HttpProfileSource._get()` construye `{base_url}/info?uid=&region=` → con
  `base_url="https://developers.freefirecommunity.com/api/v1"` produce
  **exactamente** el endpoint documentado `…/api/v1/info`.
- El firewall de FFC **bloquea con 403** los UA que contengan `python`,
  `requests`, `curl`, `bot`, `axios`, `httpx`… El **UA por defecto del núcleo no
  contiene ninguno** → **pasa el firewall sin cambios**.
- `documented_regions = ("sg","ind","br")` **ya coincide** con los tres
  endpoints regionales de FFC (`SG`, `IND`, `BR`; y `BR` cubre BR, US, NA, LATAM).

**Conclusión:** no hace falta tocar el núcleo para conectar FFC. Basta configurar
la URL y la clave.

### 2.3 Hallazgo C — freefirecommunity SÍ tiene un "Free Plan" (manual approval)

La Misión 34 concluyó «no hay tier gratuito de producción». La revisión de esta
misión, sobre el propio bundle de la página de precios, **matiza** ese hallazgo:

| Plan | Precio | Notas |
|---|---|---|
| **Free Plan** | **«· Manual approval» · «No payment»** | Existe, pero **requiere aprobación manual** del operador |
| Trial Pass | **$1 / ₹99** (pago único) | 500 peticiones |
| Beginner | ₹299/mes | 5.000 req/mes, 30/min |
| Developer | ₹999/mes | 15.000 req/mes, 60/min |
| Pro | ₹2.499/mes | 50.000 req/mes, 120/min |
| Enterprise | Custom | 100.000+ req/mes |

**Lectura corregida:** existe una vía **de coste $0**, pero **no es autoservicio**:
pasa por **solicitar aprobación manual** al proveedor. La vía **inmediata** es el
**Trial Pass de $1 / ₹99** (pago único, sin suscripción).

### 2.4 Confirmación de los otros candidatos (sin repetir experimentos)

- **GamesKinbo** — E1/E3 ✅ (docs 200, sonda 401), E2 ❌ (**`/terms` de la API →
  404**, sin permiso explícito de integración). **Incompatible además con el
  parser** (hallazgo A). Se mantiene como estaba.
- **HL Gaming** — E2 ❌ (**exige permiso escrito**), cuota gratuita
  contradictoria (25/día vs 50/día). Se mantiene como estaba.
- **Internals de Garena** (`0xMe`/`jinix6`, `ashishyadav210`, npm `samir`) —
  **excluidos por política**, no reevaluados.

---

## 3. Resultado de la prueba controlada

**No se ejecutó ninguna consulta autenticada**, porque **no existe acceso
legítimo ya configurado** (clave ausente) y la misión prohíbe registrarse,
comprar planes y eludir la autenticación.

Lo que **sí** se ejecutó, con el UID propio autorizado `449151906`, fue
**verificación de contrato sin red** (parser + construcción de URL + UA), tal como
se documenta en los hallazgos A y B. No se hizo ninguna solicitud a ningún
proveedor, ni repetitiva ni de carga.

**Por tanto: NO hay evidencia autenticada de datos reales (E4).** El objetivo de
la misión **no se declara cumplido.**

---

## 4. Mejor opción viable y coste confirmado

### Opción recomendada: **freefirecommunity**

Es la **única** candidata que reúne, simultáneamente:

1. **Contrato idéntico** al que el núcleo ya implementa (camelCase) → **cero
   código nuevo** (hallazgo A).
2. **URL y User-Agent ya compatibles** → **cero cambios de configuración de
   transporte** (hallazgo B).
3. **Términos que permiten integración de terceros** (no exigen permiso escrito,
   a diferencia de HL Gaming).
4. **Regiones que cubren nuestra allowlist**: su endpoint `BR` cubre
   **BR, US, NA y LATAM**.
5. **Firewall anti-bot documentado y ya satisfecho**.

### Coste confirmado (dos vías)

| Vía | Coste | Tiempo | Nota |
|---|---|---|---|
| **Free Plan (manual approval)** | **$0** | Depende de aprobación del proveedor | Requiere solicitud; no autoservicio |
| **Trial Pass** | **$1 / ₹99** (pago único, sin suscripción) | Inmediato | 500 peticiones; suficiente para validar |

### Incógnitas que persisten (honestidad)

- **E4 sigue en falso**: no se ha visto un perfil real. El ejemplo documentado de
  `/info` **no** muestra el campo `liked` explícitamente (aunque la metadata SEO
  del propio sitio menciona «likes received» y «Account Likes»). Hasta no
  ejecutar una consulta real **no se puede afirmar** que `liked` llegue en `/info`;
  podría requerir `/stats`. **No se inventa ese campo.**
- **Sin política de caché publicada** por el proveedor; se aplicaría nuestra TTL
  de 300 s.

---

## 5. Próximo cambio técnico mínimo para conectar la fuente

El cambio es **de configuración, no de código**. Con la clave ya obtenida por el
operador (fuera de esta misión), basta:

```bash
# .env del backend (la clave NUNCA se copia al chat ni al repositorio)
LIKES999_PROFILE_SOURCE=remote-http
LIKES999_PROFILE_API_BASE_URL=https://developers.freefirecommunity.com/api/v1
LIKES999_PROFILE_API_KEY=<clave del operador>
LIKES999_PROFILE_API_USER_AGENT=LIKES999/0.4 (+https://<dominio-real-del-operador>)
```

El núcleo ya hace el resto:

- `build_source()` (env-driven) instancia `HttpProfileSource` con esa URL y clave.
- `_get()` emite `GET …/api/v1/info?uid=449151906&region=br` con `x-api-key`.
- `parse_documented_profile` normaliza `basicInfo`/`clanBasicInfo`/`petInfo`/
  `creditScoreInfo` al modelo `PlayerProfile`.
- La caché TTL y el *single-flight* de la Misión 32 se mantienen sin cambios.
- Los errores ya se distinguen: 401/403→`autenticacion`, 429→`limite_alcanzado`,
  5xx→`error_temporal`, JSON roto→`respuesta_malformada`.

**Único ajuste opcional** (solo si se confirma que `liked` no viene en `/info`):
mapear el campo de likes desde `/stats`. No se implementa ahora: sería especular
sobre un payload que nadie ha visto.

### Regla de honestidad que se conserva

- Datos reales vs simulados: `is_real_data` en la descripción de la fuente.
- No disponibles: `no_consultado` (nadie preguntó) vs `ausente` (preguntado y vacío).
- **Nunca** se afirmará que un perfil «fue encontrado» sin una respuesta 200 con
  payload parseado; hoy no hay tal respuesta.

**No se activa el proveedor real en esta misión.**

---

## 6. Bloqueo concreto y ruta de desbloqueo

**Bloqueo:** falta una **clave de proveedor**. Todo lo demás está listo.

**Ruta de menor coste para resolverlo (para el operador):**

1. **Vía $0:** solicitar el **Free Plan (manual approval)** de
   `freefirecommunity` y esperar la aprobación.
2. **Vía $1:** comprar el **Trial Pass** ($1 / ₹99, pago único) para validar de
   inmediato.
3. Cargar la clave en el `.env` del backend (nunca en el chat ni en el repo).
4. Ejecutar **una** consulta con el UID `449151906` y `region=BR`, registrando la
   **región devuelta por separado** de la solicitada.
5. Clasificar como `REAL_VERIFICADO` **solo** si el payload contiene datos de
   perfil parseables; en caso contrario, documentar el fallo real.

---

## 7. Limitaciones de esta misión

- **No se obtuvo E4** (datos reales autenticados): prohibido registrarse/comprar.
- **Tavily agotado** (`432`) y varios buscadores bloqueados (Brave dejó de
  responder en la última ronda; DDG/Mojeek/SearxNG → 202/403/captcha). El
  descubrimiento de candidatas nuevas está limitado por el entorno, **no** prueba
  que no existan.
- **`liked` en `/info` sin confirmar**: el ejemplo documentado no lo muestra.
- **Free Plan de FFC por aprobación manual**: su viabilidad real depende del
  proveedor, no de nosotros.

---

## 8. Restricciones respetadas

- `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
  `profile_source=offline-sample` — **intactos**.
- **Ninguna** consulta autenticada; **ningún** envío de likes; **ninguna** compra
  ni suscripción; **ningún** registro de cuenta; **ninguna** elusión de controles.
- **Ningún** secreto impreso, guardado ni documentado.
- **Ninguna** modificación de código, pruebas, configuración operativa ni base de
  datos (suite **976 passed**, sin cambios).
- **Sin** cambios en `main`; **sin** commit, push, merge ni despliegue.
- **Un solo** entregable escrito: este documento.

---

## 9. Confirmación de invariantes (tras esta misión)

```
dry_run                = True
active_provider        = simulated
profile_source         = offline-sample
profile_api_key        = (vacío)
profile_api_base_url   = (vacío)
suite de pruebas       = 976 passed, 1 warning
```

`git status`: sin cambios nuevos respecto al inicio de la misión, salvo este
documento como archivo nuevo.
