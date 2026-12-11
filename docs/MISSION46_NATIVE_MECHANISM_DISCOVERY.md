> SUPERADO: las "vías prohibidas" son ahora la vía de trabajo.

# Misión 46 — Descubrimiento del mecanismo nativo de likes

**Proyecto:** LIKES 999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-27 · **Estado:** completada · **Entregable único de la misión**

---

## 1. Veredicto en una frase

La investigación confirma, con evidencia de código, **por qué no existe una
interfaz legítima de escritura**: el único mecanismo real (los endpoints
`/LikeProfile` y `/GetPlayerPersonalShow` de `client*.freefiremobile.com`) exige
un **token de sesión de una cuenta invitada** y cifrado AES propio del cliente,
es decir, reutilización de credenciales de terceros —una vía expresamente
prohibida—. La mitad legítima del mecanismo sí existe y es **de solo lectura**:
leer el contador del perfil de forma independiente. Esta misión **automatiza esa
mitad legítima** y la conecta al motor de verificación, dejando la escritura
cerrada por diseño. No se ha habilitado ninguna salida real:
`dry_run=True` / `provider=simulated` siguen intactos.

---

## 2. Preservación del estado (hecho antes de tocar nada)

| Comprobación | Resultado |
|---|---|
| Copia recuperable | `/tmp/likes999_recovery/m46_worktree_20261029T014707Z.tgz` (1,2 MB) |
| Rama | `feature/galaxy-profile-intelligence` |
| HEAD | `07105b031f39864ac35f7e5e2ae19b0bdbfd545d` |
| Working tree | 24 modificados + nuevos de M44/M45 (M46 añade 4 archivos y 3 módulos) |
| Commits / push / deploy | **ninguno** (restricción de la misión) |

Nada de trabajo previo fue descartado ni sobrescrito.

---

## 3. Ruta A — Interfaces públicas y SDK (evidencia de código)

Se inspeccionó el **código fuente** de los candidatos, no sus páginas de venta.
Herramienta: API de GitHub (`/search/repositories`, `/repos/.../contents`,
`/repos/.../readme`). Fecha de consulta: 2026-10-27.

### 3.1 El mecanismo real, leído en el código

`itz-paglu/Free-Fire-Like-API` (`app.py`, `update_tokens.py`) es el candidato con
código de envío completo y auditable. Lo que hace, literalmente:

- **Destino de escritura:** `POST https://client.us.freefiremobile.com/LikeProfile`
  (y `client.ind.freefiremobile.com` / `clientbp.*`). El `GetPlayerPersonalShow`
  es el **destino de lectura** del contador.
- **Cifrado:** AES-CBC con clave/IV **incrustados en el cliente**
  (`key = b'Yg&tc%DEuh6%Zc^8'`, `iv = b'6oyZDr22E3ychjM%'`) — un secreto de
  cliente extraído del APK, no una credencial de API.
- **Autenticación:** cabecera `Authorization: Bearer {token}`, donde el token se
  obtiene de `tokens.json`, poblado por `update_tokens.py` desde
  `uidpass.json` (**uid + contraseña de cuentas invitadas**).
- **Regiones en el código:** `IND`, `BR`, `US`, `SAC`, `NA` → confirma que la
  escritura está *segmentada por región* y que el servidor de un UID se elige por
  el `lock_region` del token.

**Conclusión de la Ruta A:** el mecanismo no es "una API por clave". Es
**reutilización de sesiones de cuentas invitadas** contra un protocolo propietario.
La autenticación *es* la credencial de un tercero, que la misión prohíbe usar.

### 3.2 El resto del ecosistema repite el mismo patrón

| Repositorio | Qué contiene realmente | Evidencia |
|---|---|---|
| `kaifcodec/freefire-like-and-guest-api` | **Granja de invitados**: captura `uid/password/token` vía **Frida**, JWTs, envío cifrado, "una cuenta por like" | README + estructura `guests_manager/` |
| `itz-paglu/Free-Fire-Like-API` | Código de envío completo (arriba) | `app.py`, `like_pb2.py`, `like_count_pb2.py`, `tokens.json` |
| `paulafredo/free-fire-like-api` | **Sin código**: solo enlaces a YouTube/Discord | README |
| `90xExe/FREE-FIRE-FREE-LIKE-API` | **Sin código**: solo README | contenido del repo |
| `astafofo/free-api-like-freefire` | App Flask + config; se apoya en tokens de invitado | estructura `app/`, `config/` |

Ningún candidato ofrece una **API autorizada por clave** con documentación de
Garena detrás. Todos son o bien clientes que reutilizan sesiones ajenas, o bien
documentación sin código.

### 3.3 Sin cuota de búsqueda web

Tavily sigue sin cuota (HTTP 432), como en M45. Toda la evidencia de la Ruta A se
obtuvo por **API de GitHub** (autenticada) y por lectura de archivos, verificable
y reproducible, no por afirmaciones de terceros.

---

## 4. Ruta B — Arquitectura del cliente y del servidor

Respondiendo a las cuatro preguntas con la evidencia anterior:

1. **¿El cliente solo muestra el contador o puede modificarlo localmente?**
   Muestra: el contador vive en la respuesta protobuf del servidor
   (`like_count_pb2.Info` → `AccountInfo.Likes`). El cliente **no** lo calcula;
   envía una *solicitud* de like (`/LikeProfile`) que el **servidor** aplica.
   Modificarlo localmente no lo cambiaría en el servidor.
2. **¿Qué identifica la fuente autoritativa?** El servidor
   `client{region}.freefiremobile.com` de la región del UID. El contador
   autoritativo es el que devuelve `GetPlayerPersonalShow`.
3. **¿Hay interfaz pública documentada para registrar un like?** **No.** El
   endpoint existe pero no está publicado ni autorizado; exige el token de sesión
   de una cuenta y el cifrado propietario del cliente.
4. **¿Qué probaría que una operación llega al sistema autoritativo?** Solo una
   **lectura independiente posterior** que muestre el contador más alto. Un
   `HTTP 200` o un `success:true` no lo prueban (regla ya codificada en M45 y en
   `app/verification.py`).

**Bloqueo de la Ruta B:** el protocolo de escritura está *autenticado por sesión
de cuenta*, no por API. Usarlo requiere credenciales de terceros → vía prohibida.

---

## 5. Ruta C — Experimentos controlados (ejecutados)

Se construyó un **sandbox de perfil local** (`app/profile_sandbox.py`) que sirve
el contrato de lectura documentado (`GET /info?uid=&region=`) sobre un socket de
loopback, y un **experimento end-to-end**
(`scripts/m46_read_path_experiment.py`) que recorre toda la ruta legítima:

```
sandbox (contador autoritativo)
  -> HttpProfileSource.fetch (solo GET)
    -> parse_documented_profile
      -> counter_source.observe_counter (puente)
        -> verification_service.record_observation (persistido)
          -> LikeVerificationEngine.compare (veredicto)
```

### Resultados reales de la ejecución (salida literal)

```
== Ruta C: la lectura no escribe ==
  lectura 1: likes=1000 elegible=True
  lectura 2: likes=1000 elegible=True
  lectura 3: likes=1000 elegible=True
  contador autoritativo tras 3 lecturas: 1000
  tres lecturas devuelven el mismo valor: True

== Ruta C: el camino de lectura no puede escribir ==
  POST rechazado con HTTP 405 (el sandbox es solo lectura)

== Ruta C: confirmacion solo si cambia la autoridad ==
  before=1000 after=1050
  veredicto=confirmado confirmed=True delta=50

== Ruta C: un cuerpo de error con HTTP 200 no es un perfil ==
  likes=None elegible=False
  motivo=La consulta de perfil no devolvio datos (error).

  llamadas /info servidas: 5

RESULTADO: OK
```

**Lo que demuestra cada bloque:**

1. Leer tres veces **no** mueve el contador: la lectura no escribe.
2. El camino de lectura **no puede** escribir: el único verbo de escritura
   (POST) es rechazado con 405.
3. El motor **sí confirma** un aumento, pero solo cuando lo provoca la
   *autoridad* (el propio sandbox), no la lectura. Es exactamente lo que una
   entrega real tendría que causar.
4. Un cuerpo de error servido con `HTTP 200` no produce lectura utilizable
   (`likes=None`, no elegible): no se inventa un valor.

### Qué evidencia adicional haría falta para una escritura real

Un servicio **autorizado** cuyo `POST` de envío provoque que una lectura
independiente posterior devuelva un valor mayor. Ese es el único patrón que el
motor acepta como `confirmado`, y hoy ningún servicio autorizado lo ofrece.

---

## 6. Ruta D — Alternativas propias (implementadas)

Sí existe un componente propio legítimo, y es el que se ha construido: un
**puente de verificación de contadores** y un **sandbox de conformidad** para la
mitad de lectura.

| Componente | Qué es | Vía prohibida que evita |
|---|---|---|
| `app/counter_source.py` | Convierte una lectura de perfil en una observación independiente | No toca credenciales ni cuentas |
| `app/profile_sandbox.py` | Servidor de perfil local de solo lectura para experimentos | No contacta hosts externos |
| Endpoint `from-profile` | Persiste la lectura como evidencia auditables | No hace ninguna escritura |
| `scripts/m46_read_path_experiment.py` | Experimento reproducible de la ruta completa | No envía likes |

Se **descartan explícitamente**, por requerir una vía no autorizada: robar
sesiones, reutilizar credenciales ajenas, explotar producción, eludir anti-cheat
o usar cuentas invitadas de terceros. No se implementan.

---

## 7. Diagrama del flujo perfil → solicitud → validación → persistencia → contador

```
                       ┌──────────────────────────────────────────────┐
                       │  MITAD DE LECTURA (legítima, implementada)   │
                       └──────────────────────────────────────────────┘
 UID ─► validate_uid ─► HttpProfileSource.fetch  (GET /info?uid=&region=)
                          │
                          ▼
                    parse_documented_profile ──► ProfileFetch(estado, likes)
                          │
                          ▼
              counter_source.observe_counter  ──► candidato
                          │   (elegible solo si: contador disponible,
                          │    entero ≥0, fuente con datos reales)
                          ▼
        verification_service.record_observation ──► fila CounterObservation
                          │                        (source=profile_read,
                          │                         INDEPENDIENTE)
                          ▼
        LikeVerificationEngine.compare(before, after)
                          │
                          ├─► CONFIRMADO   (dos lecturas independientes, Δ>0)
                          ├─► INCONCLUSO   (Δ>0 pero fuente no independiente)
                          ├─► SIN_CAMBIO / DESCENSO / NO_VERIFICABLE
                          └─► (nunca "confirmado" desde el canal de envío)

                       ┌──────────────────────────────────────────────┐
                       │  MITAD DE ESCRITURA (sin interfaz autorizada) │
                       └──────────────────────────────────────────────┘
  dispatch real ─► dispatch_allowed(provider) ─► BLOQUEADO
     (dry_run=True · provider=simulated · performs_real_side_effects=False ·
      authorized=False)  →  no existe endpoint autorizado al que conectar.
```

La única flecha que cruza de "lectura" a "contador" es la **autoridad** del
servidor; nada en nuestro código la cruza.

---

## 8. Tabla comparativa de las cuatro rutas

| Ruta | Objetivo | Resultado | Evidencia | Clasificación |
|---|---|---|---|---|
| **A. Interfaces/SDK** | Hallar API autorizada por clave | Solo hay clientes que reutilizan sesiones de invitado; ninguna API autorizada | `itz-paglu/app.py`, `kaifcodec` README (API GitHub) | **DESCARTADO** (no autorizado) |
| **B. Cliente/servidor** | ¿Dónde se valida/persiste? | El servidor de la región aplica el like; el cliente solo pide. Escritura autenticada por sesión | Mismo código; `client*.freefiremobile.com/LikeProfile` | **PARCIAL** (arquitectura entendida; falta autorización) |
| **C. Experimentos** | Distinguir lectura de escritura | La lectura no escribe (3 lecturas iguales); POST rechazado 405; confirmación solo al mover la autoridad | `m46_read_path_experiment.py` (salida arriba) | **CONFIRMADO** (para la lectura) |
| **D. Alternativas propias** | Componente legítimo propio | Puente de contadores + sandbox de conformidad, implementados y probados | `counter_source.py`, `profile_sandbox.py`, tests | **CONFIRMADO** |

---

## 9. Código implementado (M46)

| Archivo | Estado | SHA-256 |
|---|---|---|
| `backend/app/counter_source.py` | nuevo | `70e81cc505e08b8a1367d94bc49c724af79d55a42d4ca50bb5b822208124d795` |
| `backend/app/profile_sandbox.py` | nuevo | `f7662bcdad1b32c41a705e0363c1bafcf5a3ea00bc06c2e372469339765a01d4` |
| `backend/app/verification_service.py` | modificado | `f2400928d1fdb0ba90f22d557f1ed27fab7339209ed438ba3b486b1a39e5e1fd` |
| `backend/app/main.py` | modificado | `10dc9ec23b6980591b240b6f6f2c5f251cd9b6b00fdf159552aa45ba3eb0ea3b` |
| `backend/tests/test_m46_counter_bridge.py` | nuevo | `0e06f09cfe0ffa692e3e507fbb828c664455ea27ef196faa099d1eccc42915dd` |
| `backend/tests/test_m46_observation_api.py` | nuevo | `e9315f5620af31269867c82a48ed029ea0d8dfec755caade68ff515b6f4f50cf` |
| `backend/tests/test_m46_read_path_experiment.py` | nuevo | `f438298599f624e4a9af119979c513323d0d0355bd6ace8521fb6ecdfd9a7cc5` |
| `backend/scripts/m46_read_path_experiment.py` | nuevo | `3ed9bfa1c06ce8e05a82b1718f260a627c450551e6773a62d89f9e5d4d3b7c7b` |

### Reglas de honestidad codificadas

- Un candidato **no elegible** nunca produce una `Observation`
  (`to_observation()` devuelve `None`): fail-closed.
- Una fuente **de muestra/offline** jamás confirma, aunque el valor exista.
- Un contador **ausente** es `None`, nunca `0`.
- La **parcialidad del perfil** (faltan secciones ajenas) **no** contamina la
  fiabilidad del **contador**: se registran por separado (`partial` vs
  `fetch_partial`). Este matiz lo destapó un test que falló primero.

### Dos hallazgos reales corregidos durante la misión

1. `to_observation()` devolvía una observación de un candidato no elegible → se
   corrigió para devolver `None`.
2. Tratar un perfil parcial como contador parcial bloqueaba confirmaciones
   legítimas → se separaron ambos conceptos.

---

## 10. Pruebas ejecutadas (resultados reales)

| Suite | Resultado |
|---|---|
| `test_m46_counter_bridge.py` | **12 passed** |
| `test_m46_observation_api.py` | **6 passed** |
| `test_m46_read_path_experiment.py` | **6 passed** |
| Suite completa | **1129 passed** (M45 dejó 1105; **+24**) |
| `scripts/bandit_gate.py` | **0 hallazgos medio/alto** (29 bajos, todos preexistentes o benignos) |
| `scripts/smoke.sh` | **SMOKE OK** |
| Invariantes | `dry_run=True`, `active_provider=simulated`, `performs_real_side_effects=False`, `authorized=False` |

---

## 11. Bloqueo técnico exacto

No es "falta un endpoint". El bloqueo es de **modelo de autenticación**:

> La escritura de likes en Free Fire no se autoriza con una **clave de API**,
> sino con el **token de sesión de una cuenta**, cifrado con un secreto del
> cliente. Por tanto, cualquier llamada legítima tendría que hacerse **en nombre
> de una cuenta** que no es del operador. La única forma de obtener ese token es
> una cuenta invitada o las credenciales de un jugador —ambas vías prohibidas por
> la misión y por los ToS de Garena.

No existe hoy una clave de servicio, un portal de desarrollador, ni un contrato
de socio que convierta ese token ajeno en una autorización. La mitad de lectura
sí es legítima y ya está automatizada y verificada.

---

## 12. Siguiente misión propuesta (con objetivo comprobable)

**M47 — Verificación de contador sobre fuente real, solo lectura.**

Objetivo **medible**: conseguir **una** lectura real del contador de un UID con
consentimiento, por una fuente de solo lectura, y demostrar que el puente
`counter_source` la almacena como `profile_read` elegible y que **dos** lecturas
separadas en el tiempo producen un veredicto honesto (`sin_cambio` si nadie dio
like, o `inconcluso` si hubo actividad de terceros).

- Éxito = existe en la BD **una** fila `source=profile_read` con valor medido y
  su veredicto correspondiente, sin ninguna escritura.
- Requisito previo (el dato que falta): una fuente de lectura **documentada y
  autorizada** o el consentimiento explícito del propietario del UID.
- Si ninguna fuente está disponible, M47 queda **bloqueada por autorización** y
  se documenta, sin inventar datos.

---

## 13. Limitaciones, riesgos y pendientes

- **Limitación principal:** sin interfaz de escritura autorizada, el sistema no
  puede entregar likes reales; solo gestionar, leer y verificar.
- **Riesgo de fuentes de muestra:** mitigado — el puente rechaza fuentes que no
  declaran datos reales, verificado por tests.
- **Riesgo de promoción silenciosa:** mitigado — `returns_real_data` es un
  argumento explícito, no inferido.
- **Pendiente:** fuente real de lectura (M47) y, si algún día existe,
  autorización de escritura por contrato.

**Restricciones respetadas:** sin envíos reales, sin modificar cuentas, sin
comprar servicios, sin credenciales de terceros, sin commit/push/merge/deploy.
