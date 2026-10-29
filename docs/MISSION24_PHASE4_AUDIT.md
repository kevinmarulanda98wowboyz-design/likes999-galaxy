# MISIÓN 24 — Fase 4: auditoría de preparación y ruta mínima

Fecha: 2026-10-28
Proyecto: LIKES 999 GALAXY (backend v0.4.0)
Rama: `feature/galaxy-profile-intelligence`
Alcance: **auditoría de solo lectura**. No se ha enviado ningún like real, no se
ha pagado, no se ha creado cuenta, no se ha modificado el comportamiento.

> Entregable único de esta misión, como pide el encargo.

Restricciones respetadas: `LIKES999_DRY_RUN=true` y
`LIKES999_PROVIDER=simulated` intactos; `main` sin tocar; sin commit, push,
merge ni despliegue; sin migraciones destructivas; sin integrar HyperLikes.

---

## 1. Qué se auditó y cómo

Lectura de: `docs/HYPERLIKESFF-RESEARCH.md`, `docs/PROVIDERS.md`,
`backend/app/providers/base.py`, `simulated.py`, `template.py`,
`capabilities.py`, `gateway.py`, `backend/app/service.py`, `db.py`,
`schemas.py`, `verification.py`, `views.py`, `main.py`, `public_portal.py`,
`domain.py` y las pruebas asociadas.

Además de leer, se **ejecutaron** comprobaciones reproducibles (abajo, cada una
con su evidencia). Suite completa: **895 pasan**. Bandit: limpio. Smoke: OK.

---

## 2. Verificaciones pedidas, con resultado

### 2.1 ¿Una consulta de estado puede reenviar una solicitud?

**No.** `LikeProvider.query_status` (base.py:151) es *fail-closed*: si el
adaptador no declara `Capability.STATUS_QUERY` lanza `estado_no_soportado`; si
la declara pero no la implementa, lanza `estado_no_implementado`. Ninguna rama
llama a `request_likes`. `simulated.query_status` solo lee su diccionario
`_operations` (no muta el contador). Prueba: `test_status_query_is_read_only_and_finds_a_known_operation`
comprueba que el contador no cambia tras la consulta. **Correcto.**

**Hueco (funcional):** `query_status` **no tiene ningún llamador** fuera de las
pruebas. Existe el contrato, pero no hay ruta ni servicio que lo use. No es un
riesgo de seguridad; es una capacidad sin conectar.

### 2.2 ¿Un valor declarado por el proveedor se guarda o muestra como medición?

**Casi nunca, con una excepción real.** `reported_likes` se guarda en su propia
columna y `likes_added` solo se calcula desde el contador medido
(`after - before`). `reported_matches_measurement` queda `None` si falta
cualquiera de los dos. Y `is_confirmed` (db.py:130) exige `likes_after >
likes_before` **y** estado `confirmado`.

**Excepción reproducida (hallazgo H1):** cuando el contador sube pero la lectura
**no es independiente** (proveedor sin `INDEPENDENT_VERIFICATION`), el servicio
deja el estado en `no_confirmado` —bien— pero **sí escribe `likes_added` con el
delta**. Reproducido:

```
status: no_confirmado | likes_added: 50 | is_confirmed: False | reported: 50
```

Ese `likes_added=50` sale del propio proveedor que despachó. En el portal
público (`views.portal_submission`) esa columna se rotula **"Cantidad
confirmada"**, así que un valor no independiente puede mostrarse con la palabra
"confirmada" aunque `is_confirmed` sea `False`. El aviso rojo desmiente el
titular, pero el rótulo de la fila no. Es una inconsistencia de etiquetado, no
una falsa confirmación de estado.

### 2.3 ¿Las migraciones son compatibles y no borran datos?

**Sí.** Comprobado de forma empírica: creé una base "antigua" (tabla
`like_requests` **sin** `provider_request_id`/`reported_likes`), ejecuté
`init_db()` **dos veces** y verifiqué:

```
new cols present: True
rows preserved: 1 [(1, '111', 'simulado', '', None)]
```

Las columnas se añaden con `ALTER TABLE ... ADD COLUMN` idempotente; la fila
existente sobrevive con valores por defecto (`''`/`NULL`). La creación del índice
único **se niega a continuar** si hubiera duplicados (no borra nada) y reporta
huellas SHA-256, nunca las claves. **Correcto.**

### 2.4 Idempotencia, duplicados, errores, tiempos de espera, límites, registros, datos sensibles

| Tema | Estado | Evidencia |
|---|---|---|
| Idempotencia | Correcta en aceptadas | Índice único parcial + `BEGIN IMMEDIATE`; `test_m7_integrity.py` |
| Idempotencia en **rechazos** | **No colapsa** (H2) | Ver abajo |
| Duplicados / cooldown | Correcto | `_check_limits`, `test_concurrent_same_uid_respects_cooldown` |
| Errores (clasificación) | Correcto pero **sin conectar** | `gateway.classify_error`/`check_retry` solo los usan pruebas |
| Timeouts | **Hueco real** (H3) | Ver abajo |
| Límites | Correcto | por UID/día, por IP/hora, global/hora, cooldown |
| Registros (logs) | Correcto | El portal registra solo la ruta, nunca la query |
| Datos sensibles | **Hueco real** (H4) | Ver abajo |

**H2 — idempotencia en rechazos (reproducido):** una clave de idempotencia solo
se guarda cuando la solicitud se acepta. Un reintento con la misma clave de una
petición mal formada **no se colapsa**:

```
accepted: False False
rows with key K1 stored: 0 | total rejection rows: 2
```

Es coherente con el comentario "checked before validation so a retry of a
malformed request is also collapsed", pero ese comentario describe una intención
que **no se cumple** para los rechazos: la fila de rechazo no lleva la clave. No
es un riesgo de seguridad (un rechazo no gasta cuota de envío); es una
discrepancia entre comentario y código.

**H3 — timeout sin convertir (reproducido):** `TemplateLikeProvider` hace las
llamadas HTTP dentro de `_get`/`_post` y **no** captura excepciones de
transporte. Un `httpx.TimeoutException` **escapa** en vez de convertirse en
`ProviderError("timeout", ...)`:

```
ESCALA SIN CONVERTIR: httpx.TimeoutException
```

`service.submit_request` solo captura `ProviderError` (service.py:406), así que
hoy ese timeout llegaría como **500** en vez de registrarse como `fallido`
`incierto`. `simulated` sí lanza `ProviderError("timeout")` (por eso su prueba
pasa); el hueco está en el adaptador real `template`, que es justo el que se
usará con un proveedor autorizado. Es el riesgo más serio de los cuatro porque
afecta al camino de producción y a la clasificación de "incierto" que **no** debe
reintentarse.

**H4 — hueco de redacción (reproducido):** `_SENSITIVE_KEY_RE` incluye
`api[_-]?key` pero **no** la palabra suelta `key`. El proveedor documentado
(HyperLikes) usa exactamente el parámetro `key`, y muchos servicios lo devuelven
en el cuerpo. Resultado:

```
{'key': 'ABC123XYZ'}          -> {'key': 'ABC123XYZ'}   (no se redacta)
{'api_key': 'zzz999'}         -> {'api_key': '<redactado>'}
```

Como `service.py:422` guarda `redact(result.raw_response)` en
`response_excerpt`, la clave del proveedor podría persistirse en claro en la
base y mostrarse en el panel. La clave se inyecta por entorno y no está en el
repo, pero acabar en la base es una fuga innecesaria.

### 2.5 Inconsistencias interfaz pública / backend / modelo de estados

- **Rótulo "Cantidad confirmada"** (views.py:275) sobre `likes_added` cuando la
  lectura no es independiente (H1). El estado interno (`no_confirmado`) y
  `is_confirmed` son correctos; solo el rótulo engaña.
- **`gateway` sin conectar:** `estimate_cost`/`check_region`/`can_confirm` sí se
  exponen en `POST /api/gateway/estimate`, pero `classify_error`/`check_retry`/
  `check_status_query` **no** se usan en el pipeline. La política de reintentos
  está probada pero inerte.
- **`reported_likes`/`provider_request_id`** se exponen en `LikeRequestOut`
  (API), pero **no** en el portal ni en el panel. No es un error, es una
  asimetría: el admin no ve la afirmación del proveedor para contrastarla.

### 2.6 ¿Opciones gratuitas verificables?

**No existe ninguna.** Se revisó la lista de `docs/PROVIDERS.md` y el informe
de HyperLikes. Ningún candidato reúne a la vez: API pública documentada +
autorización de integración + método sin credenciales del jugador + lectura
independiente. HyperLikes es el mejor documentado, pero es de pago y sus
términos no autorizan la integración. **Se declara expresamente: hoy no hay
ninguna opción gratuita, autorizada y verificable.**

---

## 3. Matriz de pruebas para un futuro proveedor autorizado

Todas las filas se ejecutan **sin enviar likes**: se apoyan en un doble HTTP
local (como `_FakeClient` en las pruebas) y en `dry_run=true`. Ninguna llama a
un endpoint con efectos.

| # | Caso | Entrada | Resultado esperado | Cómo se comprueba sin enviar |
|---|---|---|---|---|
| M1 | Contrato declarado | Proveedor sin `DISPATCH` | `dispatch_check.allowed=false` | `check_capability` puro |
| M2 | Región no declarada | `region="CO"` con regiones `(BR,SAC,US,NA)` | `allowed=false` | `check_region` puro |
| M3 | Coste desconocido | Sin `packages` | `estimate_cost` no inventa precio | `estimate_cost` puro |
| M4 | Dry-run | `dry_run=true` | `SIMULADO`, sin red | Contador del doble no cambia |
| M5 | Autorización | `authorized=true` sin referencia | `register()` lo **rechaza** | `providers.register` |
| M6 | Contraseña | `requires_player_password=true` | `register()` lo **rechaza** | `providers.register` |
| M7 | Puerta fail-closed | Real, no autorizado, `dry_run=false` | `proveedor_no_autorizado` | `dispatch_allowed` |
| M8 | Timeout | El doble lanza `TimeoutException` | `ProviderError("timeout")`, estado `fallido`, **sin** reintento | Doble HTTP; requiere H3 arreglado |
| M9 | 5xx | Doble devuelve 502 | `classify_error=INCIERTO`, no reintenta | `classify_error` + `check_retry` |
| M10 | 429 | Doble devuelve 429 | `TRANSITORIO_SEGURO` | `classify_error("", 429)` |
| M11 | Éxito sin claim | 200 `{"ok":true}` | `reported_likes=None` (no 0) | `template.request_likes` |
| M12 | Éxito con claim | 200 `{"likes_enviados":220}` | `reported_likes=220`, nunca `confirmado` | `template.request_likes` |
| M13 | Claim ≠ medición | Claim 220, delta medido 7 | `reported_matches_measurement=false` | `LikeRequestOut` |
| M14 | Solo lectura del proveedor | `read_counter` tras despacho | Delta **no** confirma sin `INDEPENDENT_VERIFICATION` | `service.submit_request` |
| M15 | Verificación independiente | Fuente `PROFILE_READ` | `confirmado` solo con dos lecturas válidas | `LikeVerificationEngine.compare` |
| M16 | Estado sin reenvío | `query_status` | No muta el contador | `simulated.query_status` |
| M17 | Estado no soportado | Adaptador sin `STATUS_QUERY` | `estado_no_soportado` | `LikeProvider.query_status` |
| M18 | Idempotencia | Misma clave dos veces | Devuelve la original, no duplica | `test_m7_integrity.py` |
| M19 | Redacción | Respuesta con `{"key": "..."}` | Se guarda `<redactado>` | Requiere H4 arreglado |
| M20 | Migración | Base antigua → `init_db()` ×2 | Columnas añadidas, filas intactas | Ver §2.3 |

---

## 4. Tabla de auditoría

| Componente | Estado actual | Evidencia | Riesgo pendiente | Cambio mínimo necesario |
|---|---|---|---|---|
| `providers/base.py` — `query_status` | Fail-closed, solo lectura | base.py:151-170; `test_status_query_*` | Ninguno | Ninguno |
| `query_status` en el pipeline | **Sin llamador** | `grep` no encuentra uso fuera de tests | Capacidad inerte | Conectar solo si un proveedor real la declara |
| `providers/template.py` — transporte | No convierte errores de red | `ESCALA SIN CONVERTIR: httpx.TimeoutException` | **Alto**: 500 en vez de `fallido`/incierto en producción | Envolver `_get`/`_post` en `try/except httpx.HTTPError` → `ProviderError("timeout"/"conexion_interrumpida")` |
| `providers/template.py` — dispatch | Reporta id y claim separados | template.py:227 | Ninguno | Ninguno |
| `providers/simulated.py` | Id, claim, `query_status` sin reenvío | simulated.py:211-230 | Ninguno | Ninguno |
| `service.py` — `likes_added` | Se escribe con delta **no independiente** | service.py:463; repro: `likes_added: 50`, `no_confirmado` | Medio: rótulo "confirmada" en el portal | No poblar `likes_added` (o marcarlo) cuando `verification_outcome=no_independiente` |
| `service.py` — idempotencia | No colapsa rechazos | Repro: 2 filas de rechazo, 0 con la clave | Bajo: comentario vs. código | Guardar la clave en la fila de rechazo, o corregir el comentario |
| `validation.py` — `redact` | No oculta la clave suelta `key` | Repro: `{'key':'ABC123XYZ'}` intacto | **Medio**: clave en base/panel | Añadir `key` a `_SENSITIVE_KEY_RE` (con límite de palabra) |
| `gateway.py` — retry/errores | Correcto, probado | `test_gateway.py` | Inerte en el pipeline | Usar `classify_error`+`check_retry` en el camino de error del servicio |
| `db.py` — migraciones | Idempotentes, no destructivas | Repro: columnas añadidas, fila intacta | Ninguno | Ninguno |
| `db.py` — `is_confirmed` | Exige medición real | db.py:130-137 | Ninguno | Ninguno |
| `views.py` — rótulo portal | "Cantidad confirmada" sobre dato no independiente | views.py:275 + repro H1 | Medio: etiqueta engañosa | Rotular según `verification_outcome` |
| `schemas.py` — `reported_matches_measurement` | Derivado, `None` sin datos | schemas.py:44-56 | Ninguno | Ninguno |
| Exposición de `reported_likes` en panel | Ausente | `grep` en views/main | Bajo: admin no contrasta claim | Añadir columna "reportado" al panel (solo lectura) |
| Registro de logs del portal | Solo ruta, sin query | `portal_server.py` | Ninguno | Ninguno |
| Proveedores reales | **Ninguno autorizado** | `docs/PROVIDERS.md` | Ninguno (envío desactivado) | Ninguno hasta que exista uno autorizado |

---

## 5. Los tres siguientes pasos más cortos

1. **Arreglar H3 (timeout).** Envolver `_get`/`_post` de `template.py` para
   convertir `httpx.HTTPError` en `ProviderError` (`timeout`,
   `conexion_interrumpida`) y añadir la prueba M8. Es el único hueco que afecta
   al camino de producción y a la regla "un error incierto no se reintenta".
2. **Arreglar H4 (redacción de `key`).** Añadir `key` a `_SENSITIVE_KEY_RE` con
   límite de palabra y una prueba M19. Evita que la clave del proveedor acabe
   en la base o en el panel.
3. **Arreglar H1 (rótulo del portal).** Que `portal_submission` rotule la fila
   según `verification_outcome` ("cantidad medida, no independiente") en vez de
   "Cantidad confirmada" cuando la lectura no es independiente. Corrige la única
   inconsistencia visible al usuario.

(H2 queda como anotación de baja prioridad: no gasta cuota y es una discrepancia
entre comentario y código.)

---

## 6. Estado final

- Rama `feature/galaxy-profile-intelligence`. **Sin commit, push, merge ni
  despliegue.** `main` intacto.
- `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`. **Cero envíos reales.**
- Suite completa: **895 pasan**. Bandit: 1 LOW conocido. Smoke: OK.
- **No se ha integrado HyperLikes.** Sin autorización documentada, no se integra.
