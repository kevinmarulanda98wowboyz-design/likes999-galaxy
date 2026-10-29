# MISIÓN 44 — LIKES999 GALAXY: implementar nuestro proveedor nativo

Fecha: 2026-10-29
Proyecto: **LIKES 999 GALAXY** (backend v0.4.0 · APK 0.5.0 / versionCode 5)
Rama: `feature/galaxy-profile-intelligence` · HEAD `07105b0`
Alcance: **código funcional de un proveedor propio** (`Likes999NativeProvider`)
sobre la arquitectura existente. Sin envíos reales, sin claves, sin cuentas, sin
commit/push/merge/deploy.

> Entregable único escrito de la misión.
> `LIKES999_DRY_RUN=true` y `LIKES999_PROVIDER=simulated` intactos al terminar.

---

## 1. Preservación

- **Copia de recuperación**: `/tmp/likes999_recovery/m44_worktree_20261029T010350Z.tgz`
  (1,2 MB; excluye artefactos de build y `.git`). Las copias de m40/m42/m43
  siguen intactas.
- HEAD `07105b0` y rama `feature/galaxy-profile-intelligence` **sin cambios**.
- Nada se sobrescribió. **Sin commit, push, merge ni deploy.**

## 2. Qué es el proveedor nativo

`backend/app/providers/native.py` implementa `Likes999NativeProvider`, que
cumple la interfaz `LikeProvider` existente y **separa dos responsabilidades**
que los adaptadores anteriores mezclaban:

| Componente | Responsabilidad |
|---|---|
| `Likes999NativeProvider` | Ciclo de vida: validación, id único de operación, idempotencia, cola + límite de concurrencia, 5 estados, auditoría sin secretos |
| `DispatchTransport` (interfaz) | **Único** punto de egreso. Interfaz explícita y documentada |

### Estados (los cinco pedidos)

`NativeOperationState`: `pendiente` → `aceptado` / `rechazado` / `incierto` /
`confirmado`. `confirmado` **solo** se alcanza vía `reconcile()`, que exige una
lectura de contador independiente del path de envío; el proveedor nunca se
autoconfirma.

### Características implementadas

- **Validación** de UID, región, cantidad y límites: reutiliza `normalize_uid`,
  `normalize_region`, `normalize_amount` del proyecto. La región debe estar
  **declarada** por el proveedor; el silencio nunca es consentimiento.
- **Identificador único por operación**: `uuid4` si no se aporta uno.
- **Idempotencia**: ledger por `operation_id`. Repetir el mismo id **devuelve el
  resultado registrado sin reenviar** — es lo que impide duplicar una operación
  incierta. El pipeline deriva el `operation_id` de la clave de idempotencia.
- **Cola y concurrencia**: profundidad acotada (`max_queue`) y techo de
  paralelismo con semáforo (`max_concurrency`); `queue_depth` y
  `peak_in_flight` expuestos para métricas y tests.
- **Auditoría sin secretos**: la respuesta cruda del transporte pasa por
  `redact()` antes de guardarse; la clave nunca sale en `describe()`.
- **Errores**: timeout, HTTP 429, 5xx, autenticación (401/403) y **cuerpo de
  error con HTTP 200** (reutiliza `classify_error_body` de M43). Los inciertos
  nunca se reintentan solos.
- **Comprobación independiente**: `reconcile()` confirma solo si el transporte
  declara `independent_reads` **y** el contador subió sobre `likes_before`.

## 3. Separación proveedor / mecanismo de salida

**No existe en el proyecto un mecanismo de salida legítimo reutilizable** (lo
verifiqué: no hay cola, ni worker, ni conector, ni "egress"). Por eso definí la
interfaz `DispatchTransport` con **contrato explícito y documentado**, y dejé
el punto de integración concreto:

- `NullTransport` (por defecto): **no hace egreso** y rechaza todo con
  `salida_no_configurada`.
- `HttpJsonTransport`: transporte JSON/HTTP genérico, **inerte hasta estar
  completo**. Contrato documentado en el propio código:
  - `GET {base}{read_path}?uid=&region=` → `{"likes": <int>}`;
  - `POST {base}{dispatch_path}` con `{"uid","region","amount"}` y cabecera
    `x-api-key`;
  - 2xx con envoltura de error → **rechazo**; 429 → `cuota_excedida`;
    401/403 → `no_autorizado`; 5xx → `proveedor_error`; excepción de transporte
    → `timeout`/`conexion_interrumpida`.
- **No se inventó ningún endpoint, host, credencial ni respuesta.** Sin los
  cuatro valores (URL, clave, ruta de lectura, ruta de envío) el transporte no
  se construye y el proveedor queda inerte.

`build_native_provider()` conecta todo desde el entorno (sin editar código):
solo actúa si `LIKES999_PROVIDER=native`; con transporte incompleto construye un
`NullTransport`; `authorized` se deriva de la **presencia de la referencia de
autorización**, y el gate `dispatch_allowed` del pipeline tiene la última
palabra.

### No se implementó (prohibido)

Evasión de protecciones, extracción de sesiones, cookies ajenas, contraseñas de
jugador, acceso no autorizado al servidor del juego. `requires_player_password`
es `False` y el registro rechaza cualquier adaptador que lo active.

## 4. Pruebas ejecutables

`backend/tests/test_m44_native_provider.py` — **36 pruebas**, todas pasan:

| Grupo | Cubre |
|---|---|
| Crear/procesar | aceptación, estado registrado, dry-run no toca el transporte |
| Idempotencia | mismo id no reenvía; operación incierta nunca se reenvía |
| Éxito / rechazo / límite | rechazo confirmado; cola llena; profundidad vuelve a 0; techo de concurrencia |
| Incierto | timeout, 5xx, servicio no disponible → `incierto`, nunca `confirmado` |
| HTTP 200 + error | `{"success":false,"error":"AUTH_001"}` → `rechazado`/`no_autorizado`; 429; 500 |
| Sin fugas | token redactado en `raw_response`; clave ausente en `describe()` |
| Confirmación | confirma solo con subida independiente; no confirma sin subida ni sin `independent_reads` |
| Fail-closed | `NullTransport` rechaza; región no declarada; UID inválido; transporte incompleto |
| **End-to-end** | por `service.submit_request`: confirmado con evidencia, incierto en timeout, rechazo sin autorización, dry-run, idempotencia |
| Cableado por config | `build_native_provider` inerte / gated / habilitado |

### Resultados exactos

| Comando | Resultado |
|---|---|
| `pytest tests/test_m44_native_provider.py` | **36 passed** |
| `pytest` (suite completa) | **1086 passed**, 1 warning |
| `scripts/smoke.sh` | **SMOKE OK** |
| `bandit -r app -q` | 1 LOW conocido (sin cambios) |

### Regresión encontrada y corregida (no silenciada)

La suite reveló **1 fallo real** que yo mismo introduje: el empaquetador Termux
(`scripts/build-termux-package.py`) usa una **lista explícita** de archivos y no
incluía `app/providers/native.py`. Como `providers/__init__.py` ahora importa
`.native`, el paquete extraído no arrancaba
(`ModuleNotFoundError: No module named 'app.providers.native'`). Añadí
`native.py` a la lista, reconstruí el paquete y la suite volvió a verde. **No
eliminé ningún test válido para forzar el verde.**

## 5. Preparación de prueba real

`LIKES999_DRY_RUN=true` y `LIKES999_PROVIDER=simulated` **se mantienen**. No se
compraron créditos ni se hizo ningún envío.

### Estado del conector de salida: **PREPARADO, no funcional**

Evidencia:
- `LIKES999_PROVIDER=simulated` → `registrados=['simulated']`, sin efectos.
- `LIKES999_PROVIDER=native` sin transporte → `configured=False`,
  `performs_real_side_effects=False`, envío real → `salida_no_configurada`.
- `native` + transporte completo pero **sin** referencia de autorización →
  `dispatch_allowed=(False, "…no esta autorizado…")`.
- `native` + transporte completo **con** referencia → `dispatch_allowed=(True, "")`.

El código está **listo para conectarse**; lo que falta es un **servicio de salida
real, compatible y autorizado**.

### Requisito técnico exacto para activarlo

Un servicio que cumpla el contrato `HttpJsonTransport` (o un transporte propio
que implemente `DispatchTransport`) y que aporte:

1. URL base y dos rutas (`read_path`, `dispatch_path`);
2. una clave API que el operador pueda obtener legalmente;
3. **regiones declaradas** compatibles con el UID objetivo;
4. una **referencia de autorización escrita** (cláusula/ticket/URL).

### Ficha de autorización (vacía a propósito; nada se ejecuta)

| Campo | Valor |
|---|---|
| Proveedor / endpoint | _(pendiente: URL base + rutas de lectura y envío)_ |
| Región | _(debe declararla el proveedor)_ |
| UID propuesta | _(la aporta el usuario; nunca ajena)_ |
| Cantidad | _(mínima permitida por el proveedor)_ |
| Coste | _(según el proveedor)_ |
| Efecto esperado | +N likes; riesgo de ToS si el revendedor no está afiliado a Garena |
| Comprobación | lectura antes/después independiente; `confirmado` solo con subida medida |
| Autorización | _(cláusula/ticket/URL)_ |

**No solicito contraseñas ni claves por el chat.** La clave va en
`LIKES999_PROVIDER_API_KEY` (solo backend, nunca en el APK ni en el repo).

### Alternativa permitida más directa

Si no aparece un servicio autorizado: usar el proveedor nativo con
`NullTransport` como **gestor de solicitudes** (cola, idempotencia, estados,
auditoría) y conectar más adelante **un transporte propio** que hable con un
mecanismo de salida legítimo. El pipeline y el APK no cambian.

## 6. Entrega

### 1. Código funcional y archivos

- **Nuevo**: `backend/app/providers/native.py` (proveedor + interfaz de salida),
  `backend/tests/test_m44_native_provider.py`, `backend/scripts/m44_native_demo.py`.
- **Modificados**: `backend/app/providers/__init__.py` (registro + builder),
  `backend/app/providers/base.py` (firma `request_likes` con `operation_id`),
  `backend/app/providers/gateway.py` (`cola_llena`, `salida_no_configurada`),
  `backend/app/providers/simulated.py` y `template.py` (firma),
  `backend/app/service.py` (pasa `operation_id`),
  `scripts/build-termux-package.py` (fix de empaquetado), `.env.example`.

### 2. Copia de recuperación

`/tmp/likes999_recovery/m44_worktree_20261029T010350Z.tgz`

### 3. Tests y resultados

Ver §4: **36** nuevas, **1086** totales, smoke OK, bandit sin cambios.

### 4. Ejemplo reproducible

```
cd backend && python scripts/m44_native_demo.py
```

Salida real (resumida):

```
=== 1. Sin mecanismo de salida: el proveedor es inerte ===
configured: False | efectos reales: False
envio real -> salida_no_configurada
=== 2. Dry-run: no toca el transporte ===
outcome: simulado | llamadas: 0
=== 3. Envio aceptado + idempotencia ===
outcome: aceptado | req id: req-1
raw (redactado): {... 'token': '<redactado>'}
reintento -> aceptado | llamadas al transporte: 1
=== 4. Confirmacion independiente (el contador subio) ===
estado: confirmado | contador: 1050
=== 5. Timeout: incierto y nunca reenviado ===
estado: incierto | llamadas: 1
¿confirmado? False
=== 6. HTTP 200 con cuerpo de error -> rechazo ===
outcome: rechazado | error: no_autorizado
¿aceptado? False
```

### 5. Estado del conector de salida

**PREPARADO (no funcional).** Bloqueado por la ausencia de un servicio real,
compatible y autorizado. Evidencia en §5.

## Limitaciones, riesgos y tareas pendientes

1. **Sin salida real** → el proveedor nativo es un gestor correcto, no un
   enviador. Es un hecho verificado.
2. **Contrato `HttpJsonTransport` genérico**: cubre el patrón observado. Un
   proveedor con otro contrato exigirá su propio `DispatchTransport`; el
   pipeline y el proveedor no cambian.
3. **Estado de operaciones en memoria**: el ledger de idempotencia del proveedor
   vive en el proceso. La idempotencia **persistente** ya la da el pipeline
   (índice único sobre `idempotency_key`); para multi-proceso conviene persistir
   el ledger de operaciones en la base de datos.
4. **APK no recompilado** (no hay Android SDK en este entorno); sin cambios de
   UI en M44.
5. **Riesgo de ToS** si el servicio de salida no está afiliado a Garena.

## Recomendación técnica (siguiente paso)

1. **Mantener `simulated`** en producción hasta que exista salida autorizada.
2. Cuando aparezca: rellenar `.env` (§5), activar `LIKES999_PROVIDER=native` y
   ejecutar **una** operación consentida con lectura antes/después, siguiendo
   `MISSION39 §5` (una sola operación, sin reintentos, volver a `dry_run=true`).
3. Mejora opcional: persistir el ledger de operaciones del proveedor en la base
   de datos para idempotencia entre procesos.

## SHA-256 de los archivos de la misión

```
dc15f4cb8aada330f785b25848fa8c8a0c126539e12a94bc76f97c8f4ca2ca2c  backend/app/providers/native.py
fb810fce91e5453cc49fd6bc8e51858db4f16cbf222669486a22c8af65c3d7fb  backend/app/providers/__init__.py
9b35913fd573ff93ba903fc2f0eff6d2dba585813f0141df9aa0656c5c488994  backend/app/providers/base.py
6ccd65113d25adbd2398f2d5d07aaf77ba09ea5f628898a76ffd3d88d5c7ebec  backend/app/providers/gateway.py
d77df4bf011f09873aebf59d328e08b1839261f5cbb16005f01c06f5cc02d17d  backend/app/providers/simulated.py
ea2001f11cdaaaaee7e703198e7cff55cfa8630c5d177bec6be7c92add66e907  backend/app/providers/template.py
858ea4f6e2baa972449819ad7909e70510d54dc0292e4f22363276f75bd2ffc1  backend/app/service.py
b8c2cc5b9a896d4eb263419b666d071fdaecf5c80323ef06f37c9fbd2e7f6c0f  backend/tests/test_m44_native_provider.py
bbba961ea05ab423d5268d5cd15304325f4aca56c993bfe987eeeffced519dc4  backend/scripts/m44_native_demo.py
49026522f7a41ae26c7ca64612e94f9200607bc9ad1b4051795c219f4af0f160  scripts/build-termux-package.py
d446707d814b0e3d41b2a5e68095818e8af267fd7941538d0bb2cc8b42ea262a  .env.example
```

## Control de versiones

Rama `feature/galaxy-profile-intelligence`, HEAD `07105b0`. **Sin commit,
push, merge ni deploy.** `main` intacto. **Cero envíos reales.**
