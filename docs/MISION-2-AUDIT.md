# MISIÓN 2 — Auditoría integral y validación end-to-end

**Fecha:** 2026-10-27
**Rol:** ingeniero líder de backend / QA / seguridad de aplicación / arquitectura de sistemas
**Alcance:** auditar el sistema GALAXY CORE (backend LIKES 999), encontrar defectos
reales con evidencia reproducible, corregirlos y validar el conjunto de extremo a
extremo. No se ha modificado ni relajado la política de seguridad: **no existe ni
existirá envío real de likes**, y no se llama a ningún endpoint de envío.

---

## 1. Resumen ejecutivo

| Métrica | Antes (GALAXY CORE) | Después (MISIÓN 2) |
|---|---|---|
| Pruebas del backend | 459 | **529** (+70) |
| Defectos conocidos | 0 declarados | **8 encontrados, 8 corregidos** |
| Confirmación de entrega | podía ser autoinformada | **exige verificación independiente** |
| `bandit` | 0 alto / 0 medio / 1 bajo | 0 alto / 0 medio / 1 bajo (igual) |
| Smoke test | OK | **SMOKE OK** |

El hallazgo más importante (**D1**) era un fallo de integridad del *propósito*
del sistema: el motor de verificación podía emitir `confirmado` basándose en una
lectura del contador hecha por **el mismo proveedor que acababa de despachar**,
sin consultar la puerta `can_confirm` del gateway. Es decir, un proveedor podía
"confirmarse a sí mismo". Se corrigió de raíz.

Ninguno de los 8 defectos permitía abrir el envío real ni exfiltrar datos. El
sistema sigue siendo un **explorador de perfiles y verificador de contadores**,
no un motor de envío.

---

## 2. Estado inicial comprobado

- Árbol de trabajo limpio; rama `master`; HEAD `3d326d7`.
- Los dos commits de referencia de GALAXY CORE presentes.
- Módulos nuevos (`followers.py`, `verification_service.py`, `providers/gateway.py`)
  correctamente integrados en `main.py` (endpoints `/api/followers*`,
  `/api/verification/*`, `/api/gateway/*`).
- Línea base reproducida: **459 pruebas en verde** (confirma la cifra anterior).

---

## 3. Defectos encontrados y corregidos

Cada defecto incluye el sondeo reproducible que lo demuestra. Los sondeos usan
bases de datos SQLite temporales y proveedores simulados; no tocan ninguna red.

### D1 — CRÍTICO: el pipeline confirmaba sin consultar el gateway

**Qué pasaba.** `service.py` leía `provider.read_counter()` después de despachar
y, si el contador había subido, marcaba `confirmado`. El gateway tenía
`can_confirm()`, que devuelve `False` cuando la única lectura proviene del
proveedor que despacha, pero **nunca se llamaba**.

**Evidencia (antes):** un proveedor que **no** declara
`INDEPENDENT_VERIFICATION` producía `status=confirmado, is_confirmed=True`.
Un proveedor podía confirmar su propia entrega.

**Corrección.** El pipeline consulta ahora `can_confirm(provider.declared_capabilities())`.
Se añadió el valor `VerificationOutcome.NO_INDEPENDIENTE`. Cuando el contador
sube pero la lectura no es independiente, el delta **se registra** (no se
pierde evidencia) pero el estado es `no_confirmado` y el resultado
`no_independiente`.

**Evidencia (después):**
```
no-indep:    status=no_confirmado  confirmed=False  outcome=no_independiente  added=50
simulated:   status=confirmado     confirmed=True   outcome=confirmado        added=50
```
El camino legítimo (verificación independiente) sigue confirmando.

### D2 — El borrado dejaba datos identificativos

**Qué pasaba.** `withdraw_consent` documentaba "every data field is cleared"
pero **no** limpiaba `uid` ni `declared_region`. El UID es precisamente el valor
que enlaza la fila con una persona; conservarlo anula la retirada de
consentimiento.

**Corrección.** Se limpian `uid` y `declared_region`. La fila se conserva en
estado `deleted` para que la retirada siga siendo auditable, y el re-registro
posterior funciona (el dedup ignora filas borradas).

**Evidencia (después):** `uid: '' | declared_region: '' | nick: ''`.

### D3 — Carrera en el registro de seguidores (4 filas en vez de 1)

**Qué pasaba.** El dedup era "leer y luego escribir", sin restricción de base de
datos. Seis registros concurrentes idénticos creaban **varias filas**.

**Corrección.** Índice único **parcial** en `(uid, declared_region)` que excluye
filas borradas. `register_follower` traduce la violación de integridad a un
`FollowerError("seguidor_duplicado")` limpio, igual que el caso secuencial.

**Evidencia (después):**
```
8 concurrentes -> OK=1  duplicado=7  filas=1   (antes: 4 filas)
```

### D4 — `idempotency_key` aceptada pero ignorada

**Qué pasaba.** El esquema aceptaba `idempotency_key` y nunca se usaba: ni se
guardaba ni se consultaba. Dos envíos con la misma clave producían dos solicitudes.

**Corrección.** Se comprueba al inicio del pipeline, se persiste en la solicitud
y el endpoint la propaga. Una clave repetida devuelve **la solicitud original**
con `idempotencia_duplicada`.

### D5 — El filtro `uid` permitía enumerar todo con `%`

**Qué pasaba.** El valor llegaba crudo a `LIKE`, así que `uid=%` devolvía **todos**
los registros.

**Corrección.** El filtro solo conserva dígitos. Una entrada sin dígitos no puede
coincidir con un UID numérico y devuelve vacío, en lugar de caer a "sin filtro".

**Evidencia (después):** `uid=%` → 0 filas; `uid=_` → 0 filas; `uid=111` → 1 fila.

### D6 — Proveedor no registrado producía un 500

**Qué pasaba.** Si `active_provider` apuntaba a un proveedor inexistente,
`get_provider` lanzaba `ProviderError` sin capturar: error 500.

**Corrección.** Se captura y se rechaza limpiamente con
`proveedor_no_configurado` (HTTP 200 con `accepted: false` y estado `rechazado`).

### D7 — El consentimiento se coaccionaba a `True`

**Qué pasaba.** El modelo usaba `consent: bool`. Pydantic coacciona `"yes"`, `1`
y `"true"` a `True` **antes** de que el servicio lo vea, anulando su comprobación
estricta (`consent is not True`). Un cliente que enviara `"yes"` quedaba
registrado como si hubiera consentido explícitamente.

**Corrección.** `consent: StrictBool`. Ahora solo el literal booleano es válido;
cualquier otra forma es un 422.

**Evidencia (después):** `"yes"`, `1`, `"true"`, `"no"`, `0`, `None` → rechazados;
`True` → aceptado.

### D8 — El simulador ignoraba en silencio un `fail_mode` desconocido

**Qué pasaba.** Un `fail_mode` mal escrito (p. ej. `"provider_error"` en vez de
`"error"`) se ignoraba y el proveedor seguía por el camino feliz. Una prueba
creería haber forzado un fallo mientras comprobaba el caso contrario.

**Corrección.** `SimulatedProvider` valida `fail_mode` contra una lista blanca y
lanza `ValueError` si no coincide.

---

## 4. Código muerto detectado (no es un defecto, es deuda)

Definido y probado, pero sin ningún llamador en la aplicación:
`classify_error`, `check_retry`, `check_status_query`, `latest_for_source`.

**Decisión:** se conservan. Son la base para reintentos y consultas de estado
cuando exista un proveedor autorizado, y su comportamiento está fijado por
pruebas. Se documentan aquí para que la próxima fase decida si conectarlos o
retirarlos, en vez de descubrirlos otra vez.

---

## 5. Validación end-to-end (Fase 2): los 15 flujos A–O

Ejecutados a través del API HTTP real (`TestClient`), cubriendo enrutado, auth,
serialización y capa de servicio juntos.

| Flujo | Qué valida | Resultado |
|---|---|---|
| A | Registro con consentimiento explícito | ✅ |
| B | Rechazo de consentimiento ausente o inválido (400/422) | ✅ |
| C | Retirada y bloqueo de operaciones posteriores | ✅ |
| D | Borrado real de datos, solo queda auditoría | ✅ |
| E | Región declarada nunca se marca como verificada | ✅ |
| F | Una operación simulada conserva estado `simulado` | ✅ |
| G | Lectura manual conserva procedencia y hora | ✅ |
| H | Lectura independiente exige fuente documentada | ✅ |
| I | `provider_dispatch` nunca confirma por sí solo | ✅ |
| J | Veredictos `no_verificable` e `inconcluso` | ✅ |
| K | Un timeout no se reintenta solo | ✅ |
| L | Un error desconocido nunca es éxito | ✅ |
| M | Nada habilita el despacho real (gate cerrado) | ✅ |
| N | Auth, roles, validación, límites, aislamiento | ✅ |
| O | El smoke elige puerto libre y limpia procesos | ✅ |

---

## 6. Auditoría de seguridad (Fase 3)

**Estática (`bandit`):** 0 alto, 0 medio, 1 bajo.
El único hallazgo bajo (B311) es el RNG **determinista** del proveedor simulado,
usado para generar contadores reproducibles en pruebas, **no** para criptografía.

**Dinámica (17 pruebas contra el API):**
- Ninguna respuesta expone `key_hash`, `api_key` ni la clave usada.
- La clave creada se devuelve una sola vez.
- Todo endpoint exige clave (401 sin ella); rol insuficiente = 403; clave
  revocada = 401.
- Metacaracteres SQL en UID y en filtros resultan inertes (ORM parametrizado).
- Entrada sobredimensionada se rechaza.
- La región está en lista blanca (`BR, SAC, US, NA`).
- **No existe ningún endpoint de envío** (`/sendlikes`, `/add-auto`, …): 404.
- El cliente **no puede** forzar un despacho real con ningún campo de la petición.

---

## 7. Cobertura LATAM / regiones

Se mantiene la conclusión de fases anteriores, ahora reforzada por pruebas:

- Los códigos aceptados son **`BR, SAC, US, NA`** (lista blanca, ver §6).
- La región **declarada** por el participante nunca se presenta como
  **verificada** (flujo E).
- La región de un UID no siempre es deducible: `BR` y `SAC` comparten clúster.
  Ante ambigüedad el sistema reporta `ambigua` con candidatas y **nunca** elige
  una por defecto. Ver `docs/REGION-DETECTION.md`.
- No se asume que un proveedor que funcione en Brasil funcione en Colombia.
  Cada adaptador declara sus propias regiones y el gateway las comprueba.

---

## 8. Entregables producidos en esta misión

| Archivo | Contenido |
|---|---|
| `backend/tests/test_audit_regressions.py` | 15 pruebas de regresión, una por defecto (D1–D6) |
| `backend/tests/test_e2e_flows.py` | 38 pruebas, los 15 flujos A–O |
| `backend/tests/test_security_phase3.py` | 17 pruebas de seguridad dinámica |
| `docs/MISION-2-AUDIT.md` | Este informe |

**Código modificado** (7 archivos, cambios mínimos y justificados):
`app/service.py`, `app/domain.py`, `app/followers.py`, `app/db.py`,
`app/schemas.py`, `app/main.py`, `app/providers/simulated.py`.

---

## 9. Limitaciones y riesgos que permanecen

1. **No se envían likes reales.** Sigue sin existir proveedor autorizado. El
   sistema gestiona, valida, verifica y audita; no entrega. Es una decisión, no
   una carencia.
2. **D4 de la misión original (carrera en observaciones).** Las observaciones
   concurrentes idénticas aún pueden crear 2 filas dentro de la ventana de
   duplicados. Se decidió **no** añadir un índice único: dos lecturas del mismo
   valor en momentos distintos son datos legítimos, y el motor compara por `id`
   explícito, así que no afecta a la corrección. Queda documentado como límite.
3. **Límites y cooldown son por proceso/BD.** En varias instancias haría falta un
   almacén compartido (Redis) para que sean globales.
4. **Verificación real requiere un lector independiente.** Sin él, el techo es
   `no_confirmado` (o `no_independiente`).
5. **Sin pruebas en dispositivo Android** en esta sesión.

---

## 10. Recomendación técnica del siguiente paso

El backend está en un estado que considero **sólido y honesto**: distingue
evidencia medida de autoinforme, falla cerrado y no finge entregas. Recomiendo,
por orden:

1. **No conectar ningún proveedor de envío.** Ninguno de los investigados aporta
   autorización verificable ni verificación independiente; conectarlos rompería
   el único invariante que hace fiable este sistema.
2. **Conectar `classify_error`/`check_retry`** al pipeline para reintentos
   seguros cuando exista un proveedor autorizado (hoy son código muerto probado).
3. **Mover límites a almacén compartido** antes de cualquier despliegue
   multi-instancia.
4. **Añadir un lector independiente de contadores** (perfil público) como
   capacidad opcional: es lo que convertiría `no_independiente` en `confirmado`
   de forma legítima.
5. **Pruebas en dispositivo Android** para cerrar el criterio 8 de aceptación.
