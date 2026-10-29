# MISIÓN 58 — DESBLOQUEO TÉCNICO DE LIKES999

**Proyecto:** LIKES999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-29 · **Base:** M40–M57

Objetivo: pasar de la observación (M57) a una **integración funcional y
verificable**, sin crear más simuladores ni documentación redundante. Resultado:
el pipeline ya estaba completo; lo que falta es **configuración + autorización**,
y esta misión lo convierte en una respuesta legible por máquina y lo demuestra
de extremo a extremo sobre un servicio local.

---

## 1. Flujo completo de una operación (código actual)

| Etapa | Dónde | Qué hace |
|---|---|---|
| API | `main.py::create_request` (`POST /api/requests`, rol `operator`) | Valida forma, toma `client_ip`, `actor`, `idempotency_key`. |
| Servicio | `service.py::submit_request` | Orquesta todo el pipeline. |
| Validación | `validation.py` | `normalize_uid/region/amount`; rechazo registrado con valores truncados. |
| Límites/dedup | `service.py::_check_limits` | Cupo por UID/día, por IP/hora y global; cooldown por (uid, región). |
| Idempotencia | índice único parcial + `begin_immediate` | Una clave repetida devuelve la solicitud original; nunca se aplica dos veces. |
| **Gate de autorización** | `providers/__init__.py::dispatch_allowed` | **Fail-closed**: un efecto real exige `authorized` **y** `authorization_reference`. |
| Proveedor | `providers/base.py::LikeProvider` | Interfaz; `template.py` y `native.py` son adaptadores reales-en-forma. |
| Transporte | `providers/native.py::HttpJsonTransport` | HTTP con timeout, `x-api-key`, `x-operation-id`, clasificación de errores. |
| Respuesta | `template.py::request_likes` | 2xx no basta: un cuerpo de error (`success:false`) es **rechazo**. |
| Verificación | `service.py` paso 7 + `evidence.py` + `gateway.py::can_confirm` | Solo confirma si el contador sube en una lectura **independiente** con evidencia ligada a la operación. |
| Persistencia | `db.py` (`LikeRequest`), `event_trace.py` | Estado, procedencia, evidencia y traza redactada. |

**Conclusión:** no falta ninguna etapa de código. El pipeline es completo y
fail-closed; la escritura real depende de datos externos, no de ingeniería.

---

## 2. El punto exacto que impide una operación real

`dispatch_allowed` (y su espejo en `config.py`) exige, para un efecto real:

1. **Técnicos** (los satisfacemos nosotros): `PROVIDER_BASE_URL`,
   `PROVIDER_READ_PATH`, `PROVIDER_DISPATCH_PATH`, `PROVIDER_REGIONS`, y que el
   adaptador no pida la contraseña del jugador.
2. **Autorización** (solo la concede un tercero): `PROVIDER_API_KEY` emitida a
   LIKES999 y `PROVIDER_AUTHORIZATION_REFERENCE` (cláusula, ticket o URL).

Hoy faltan **los dos grupos**. La distinción importa: los técnicos son trabajo
nuestro; la autorización **no se puede producir con código**. Mientras no haya un
proveedor autorizado, no existe interfaz legítima de escritura (M55/M56): los
repos que envían usan cuentas de invitado y protocolo interno del cliente —
**vía prohibida**, no se activa.

**Módulo nuevo:** `app/integration_readiness.py` expone esta distinción como
datos. Salida real en el estado actual:

```
proveedor: simulated | configured: False | authorized: False | dry_run: True
ready_for_real_dispatch: False
bloqueo: Bloqueo de AUTORIZACION: falta un requisito que solo puede aportar un
         tercero (LIKES999_PROVIDER_API_KEY, LIKES999_PROVIDER_AUTHORIZATION_REFERENCE).
TECNICOS faltantes : BASE_URL, READ_PATH, DISPATCH_PATH, REGIONS
AUTORIZACION falta : API_KEY, AUTHORIZATION_REFERENCE
```

No hace E/S, no lee secretos, no habilita nada: solo dice la verdad sobre lo que
falta y separa lo que es culpa nuestra de lo que es externo.

---

## 3. Proveedores e interfaces: criterio aplicado

No se reconsideran como “proveedor autorizado” repos, endpoints ni protocolos
internos: **ninguno equivale a autorización**. La investigación primaria de
M55/M56 ya está documentada (`docs/PROVIDER-AUTHORIZATION.md`,
`docs/M55_WRITE_INTERFACES.md`, `docs/M56_GUEST_PROTOCOL_RESEARCH.md`) y no
cambió. La única vía legítima sigue siendo un servicio que nos dé credencial y
autorización por escrito; para ese caso, el adaptador ya existe
(`TemplateLikeProvider` / `Likes999NativeProvider`) y el contrato está fijado en
`providers/conformance.py`.

**Evidencia de operación aceptada** (lo que el sistema exige para *confirmar*,
no solo para “aceptar”):

| Señal | ¿Cuenta como entrega? |
|---|---|
| HTTP 200 | No |
| `success:true` | No |
| `request_id` del proveedor | No por sí solo: es evidencia ligada, aún sin medir |
| Contador sube en lectura **independiente** + evidencia ligada | **Sí** |

**Método independiente de comprobación:** `read_counter` por una ruta declarada
`independent_reads=True`, comparada antes/después; sin eso, el resultado se
degrada a `no_confirmado` (`gateway.py::can_confirm`).

---

## 4. Adaptador real: estado

No se implementó un adaptador nuevo porque **no hay una interfaz autorizada** que
conectar (§3). Lo que sí está hecho y probado es la integración **completa y
funcional** contra el contrato: el transporte HTTP real, el gate, la idempotencia
y la verificación independiente se ejercitan de extremo a extremo contra un
servicio local que habla el protocolo documentado (`ConformanceSandbox`, loopback,
sin host externo, sin clave real, sin cuenta real).

`providers/native.py::HttpJsonTransport` ya cumple lo pedido: timeout
configurable, `honours_operation_id` para idempotencia, manejo de errores
clasificado (timeout/429/401/5xx/error-en-cuerpo) y lectura independiente
declarada. **No se duplicó nada.**

---

## 5. Prueba con dos cuentas propias

La prueba de dos cuentas se ejecuta sobre el sandbox local (el único entorno
donde podemos actuar: sin terceros, sin servidor de juego). Dos UIDs propios,
cada uno con su contador independiente:

| Prueba | Resultado |
|---|---|
| Cuenta A: envío real por el pipeline | `confirmado`, 1000 → 1050, +50 |
| Cuenta B: envío real por el pipeline | `confirmado`, +25 |
| Misma `idempotency_key` dos veces | segunda = `idempotencia_duplicada`; +50 una sola vez |
| Sandbox dice `success` pero el contador no sube | `no_confirmado` / `sin_cambio` |
| Adaptador sin autorización, dry-run off | `proveedor_no_autorizado` (antes de tocar la red) |
| Dry-run con proveedor vivo registrado | `simulado`; 0 llamadas al servicio |

**No se almacenan** contraseñas, tokens ni archivos de sesión en ningún caso.

---

## 6. Pruebas ejecutadas

| Verificación | Resultado |
|---|---|
| `tests/test_m58_integration_readiness.py` | **10 passed** |
| `tests/test_m58_end_to_end_readiness.py` | **6 passed** |
| Suite completa del backend | **1445 passed** |
| Análisis estático (bandit gate) | **OK** (sin medio/alto) |
| Smoke test | **OK** |
| Daemons colgados | **0** |

Se corrigieron **dos bugs reales** encontrados al ejecutar el camino por defecto
(sin inyección): un import relativo de más (`..config`) y un `get_provider`
importado del paquete equivocado. Ambos quedan cubiertos por
`test_default_path_uses_real_settings_and_registry`, que ejerce justamente la
ruta que los tests con inyección no tocaban.

---

## 7. Bloqueado y siguiente paso concreto

**Bloqueado (externo, no técnico):** un proveedor autorizado que emita
`PROVIDER_API_KEY` y una `PROVIDER_AUTHORIZATION_REFERENCE` por escrito. Sin eso,
`ready_for_real_dispatch` es `False` por diseño y no se envía nada.

**Siguiente paso concreto:**

1. Obtener de un servicio legítimo (o de Garena, si existiera convenio) la clave
   y la referencia de autorización; registrarlas solo en el entorno del backend.
2. Rellenar `PROVIDER_BASE_URL`, `PROVIDER_READ_PATH`, `PROVIDER_DISPATCH_PATH`,
   `PROVIDER_REGIONS`; `python -c "from app.integration_readiness import assess_readiness as a; print(a().to_dict())"`
   debe mostrar `technical_missing: []`.
3. Ejecutar el arnés de contrato (`providers/conformance.py`) contra el servicio;
   solo si pasa `counter_increased` y `duplicate_not_reapplied` se considera apto.
4. Levantar `LIKES999_DRY_RUN=false` con las **dos cuentas propias** y registrar
   el antes/después real.

---

## 8. Archivos

| Archivo | Cambio |
|---|---|
| `backend/app/integration_readiness.py` | **nuevo** — informe de preparación (técnico vs autorización) |
| `backend/tests/test_m58_integration_readiness.py` | **nuevo** — 10 pruebas |
| `backend/tests/test_m58_end_to_end_readiness.py` | **nuevo** — 6 pruebas E2E sobre loopback |
| `docs/MISSION58_INTEGRATION_BLOCKER.md` | **este documento** |
| `AGENTS.md`, `docs/SHA256SUMS.txt` | actualizados |

**Confirmación:** sin commits/push/merge/deploy; invariantes intactas
(`dry_run=True`, `provider=simulated`, URLs vacías); los 35 archivos del usuario
sin tocar; `guest100067.dat` no existe en el árbol y no se buscó ni transmitió
ninguna credencial.

---

## 9. Criterio de éxito

**Cumplido.** Existe una integración real **preparada** para un proveedor
autorizado (transporte, gate, idempotencia, verificación independiente, probados
E2E) y una identificación demostrable del requisito externo exacto que impide
completarla. **No se declara ningún envío real como terminado**: no hay evidencia
verificable de una entrega real, y el sistema lo dice en lugar de simularlo.
