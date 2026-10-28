# MISIÓN 6 — Estabilización, integridad y preparación para beta (LIKES 999 GALAXY)

Fecha: 2026-10-28
Base: commit `7ba00f7` (Misión 5)
Ámbito: auditoría sobre el repositorio existente. Sin reconstruir, sin infra
externa, sin despliegue.

---

## 0. Resumen ejecutivo

La Misión 5 dejó el sistema en un estado sólido: portal, panel, límites y
auditoría funcionando, con el envío real bloqueado por diseño. Esta misión
vuelve a recorrer todo desde cero y **encuentra un defecto de integridad que la
Misión 5 no había cubierto: condiciones de carrera en la admisión de
solicitudes**. Concurrencia real producía solicitudes duplicadas y anulaba el
cooldown. Se corrigió con un candado de proceso y pruebas de regresión con
hilos reales.

También se corrigieron dos defectos menores (etiqueta de imagen obsoleta,
herramientas de auditoría sin declarar) y se confirmó que el resto de lo
declarado es reproducible.

**Nada se publicó. Nada se desplegó. El envío real sigue bloqueado.**

---

## A. Estado real del repositorio

| Comprobación | Resultado |
|---|---|
| Ruta raíz | `/workspace/project` |
| Rama | `master` |
| HEAD (inicio) | `7ba00f775ae36308e887ffa85de00089b3cce93c` |
| `git status` (inicio) | limpio, sin cambios sin confirmar |
| Remotos configurados | **ninguno** |
| Ramas remotas | **ninguna** |
| Divergencia con remoto | no aplica (no hay remoto) |

### Los cuatro commits de referencia

| Commit | Existe | Ancestro de HEAD | Asunto |
|---|---|---|---|
| `4dc1a96` | Sí | Sí | MISIÓN 4: portal público y panel administrativo seguro |
| `a7a78ce` | Sí | Sí | MISIÓN 5: validación end-to-end y preparación para beta |
| `7d549f5` | Sí | Sí | docs: registrar scripts E2E y de auditoría móvil en AGENTS.md |
| `7ba00f7` | Sí | Sí (HEAD) | docs: regenerar SHA256SUMS tras actualizar AGENTS.md |

Los cuatro están en `master`, en orden lineal, sin ramas paralelas ni merges.
**No hay divergencia** porque no hay remoto: el repositorio es local.

---

## B. Reproducibilidad de las pruebas

Todas ejecutadas en esta sesión, no heredadas de informes anteriores.

| Prueba | Comando | Resultado | Evidencia |
|---|---|---|---|
| Suite completa | `python -m pytest` | **651 passed, 0 failed, 0 skipped** | 50,0 s |
| Smoke (auth + dry-run real por HTTP) | `bash backend/scripts/smoke.sh` | **APROBADO** | `SMOKE OK` |
| Validación E2E | `python scripts/e2e_validate.py` | **APROBADO 27/27** | servidor y BD reales |
| Auditoría móvil (CDP) | `python scripts/mobile_audit.py` | **APROBADO** | 0 desbordamiento a 360/390/400 px |
| Bandit sobre `app/` | `python -m bandit -r app` | 1 Low, 0 Medium, 0 High | B311 en `providers/simulated.py:25` (PRNG sembrado, no cripto) |
| Arranque/apagado controlado | `uvicorn` + `kill` | **APROBADO** | `/health`=200; tras apagar, conexión rechazada |
| Configuración de producción | `validate_for_environment()` | **APROBADO** | sin `SESSION_SECRET` → 1 problema; con ella → 0 |

### Sobre el total de pruebas

La Misión 5 declaró **649**. Al empezar esta misión la suite seguía en **649**
(confirmado). Tras añadir **2 pruebas de regresión de concurrencia**, el total
es **651**. La diferencia está explicada: no hubo pruebas perdidas ni alteradas.

**No se omitió ninguna prueba.** `pytest -rs` no reporta skip ni xfail.

---

## C. Auditoría del flujo completo

Recorrido con datos sintéticos contra servidor y BD reales:

| # | Comprobación | Resultado |
|---|---|---|
| 1 | Registro con consentimiento explícito | APROBADO (`200`) |
| 2 | Validación de UID y región | APROBADO (inválidos → `400`) |
| 3 | Token generado, solo se guarda su SHA-256 | APROBADO (texto en claro ausente en BD) |
| 4 | Consulta con token válido | APROBADO (`200`) |
| 5 | Token incorrecto/inexistente/retirado | APROBADO (`404` en los tres casos) |
| 6 | Sin enumeración por UID ni id secuencial | APROBADO (consulta por UID → `404`) |
| 7 | Retirada de consentimiento | APROBADO (`200`) |
| 8 | Borrado de UID e IP | APROBADO (ambos vacíos; estado `deleted`) |
| 9 | Token invalidado no reutilizable | APROBADO (`404`) |
| 10 | Separación de datos entre participantes | APROBADO (token de A no lee B) |
| 11 | Sin confirmaciones inventadas | APROBADO (estado `no_disponible`) |
| 12 | Idempotencia, límites y concurrencia | **FALLIDO → CORREGIDO** (ver D-M6-1/2) |

---

## D. Defectos encontrados y corregidos

### D-M6-1 — Condición de carrera en la idempotencia (integridad)

**Severidad:** alta.
**Dónde:** `app/service.py::submit_request`, `app/public_portal.py::create_submission`.

La comprobación de idempotencia era *leer-luego-insertar* sin atomicidad, y
`LikeRequest.idempotency_key` está indexado pero **no es único**. Reproducido con
8 hilos reales compartiendo la misma clave:

```
antes:  filas LikeRequest con la misma clave = 8   → 8 duplicados
```

Un reintento concurrente (el caso normal de un cliente que reintenta al no
recibir respuesta) creaba varias solicitudes para la misma clave.

**Corregido:** se envuelve la sección crítica (idempotencia → validación →
límites → insert) en `_DISPATCH_LOCK`, un candado de proceso, y se hace
`commit()` **dentro** del candado para que la fila sea visible al siguiente
llamador. La capa pública ahora también traduce el rechazo
`idempotencia_duplicada` a un `409`, para no crear una fila pública extra.

```
después: filas LikeRequest con la misma clave = 1   → 1 aceptada, 7 rechazadas
```

### D-M6-2 — El cooldown y los límites se eludían en concurrencia (integridad/abuso)

**Severidad:** alta.
**Dónde:** `app/service.py::_check_limits` (invocado desde `submit_request`).

Los límites por UID, por IP, global y el cooldown son consultas de conteo
seguidas de un insert. Sin atomicidad, N peticiones simultáneas leen el mismo
conteo, todas pasan y todas insertan. Reproducido con 8 hilos sobre el mismo
UID+región:

```
antes:  8 aceptadas de 8   → cooldown y límites anulados
```

Esto permitía a un atacante multiplicar solicitudes por UID burlando el
cooldown, justo el control antiabuso documentado.

**Corregido:** el mismo `_DISPATCH_LOCK` cubre la comprobación y el insert.

```
después: 1 aceptada de 8, 7 con "duplicado_en_espera"   → límites respetados
```

### D-M6-3 — Etiqueta de imagen obsoleta en `docker-compose.yml` (menor)

**Dónde:** `docker-compose.yml`.

`image: likes999-backend:0.3.0` mientras `app/config.py` declara `version = "0.4.0"`.
Confuso para operación; sin impacto funcional. **Corregido** a `0.4.0`.

### D-M6-4 — Herramientas de auditoría sin declarar (reproducibilidad)

**Dónde:** `backend/requirements.txt`.

`bandit` y `websockets` se usan en las auditorías (`mobile_audit.py`,
escaneo de seguridad) pero no estaban declarados en ningún archivo de
dependencias, así que un entorno limpio no podía reproducir esas comprobaciones.
**Corregido** con `backend/requirements-dev.txt` (no se instala en la imagen de
producción, que sigue usando solo `requirements.txt`).

### Pruebas de regresión añadidas

`backend/tests/test_portal_admin.py::TestConcurrentAdmission` — dos pruebas con
**hilos reales** contra la BD real (sin mocks):

- `test_concurrent_same_idempotency_key_yields_one_row` → exige 1 fila y 7 rechazos.
- `test_concurrent_same_uid_and_region_respects_cooldown` → exige 1 aceptada.

---

## E. Integridad y cadena de suministro

| Comprobación | Resultado |
|---|---|
| `docs/SHA256SUMS.txt` coherente | APROBADO tras regenerar (168 archivos, 0 discrepancias) |
| Archivos listados existen | APROBADO |
| Deriva de hashes | detectada en 4 archivos modificados por las correcciones; **explicada y regenerada** |
| `.env`, BD, `.apk`, claves rastreados | **ninguno** (`.gitignore` los cubre) |
| Cachés (`__pycache__`, `.pytest_cache`) rastreados | **ninguno** |
| Secretos en archivos rastreados | **ninguno** (escaneo de patrones de clave/contraseña) |
| Contenedor: usuario no root | APROBADO (`appuser`, uid 10001) |
| Contenedor: solo dependencias de ejecución | APROBADO (`requirements.txt`) |
| CI ejecuta tests + smoke | APROBADO (`.github/workflows/ci.yml`) |
| CI ejecuta bandit | **NO EJECUTADO** (no está en el workflow) — pendiente menor |

---

## F. Limitaciones funcionales (confirmadas)

| Comprobación | Resultado |
|---|---|
| El portal declara el envío no disponible | APROBADO (`no_disponible` visible) |
| El portal no pide contraseña | APROBADO (0 campos `password`) |
| Ningún endpoint activa el envío real sin autorización | APROBADO (`dispatch_allowed` fail-closed) |
| Proveedor simulado: sin efectos reales | APROBADO (`performs_real_side_effects=False`) |
| Adaptador real no autorizado: rechazado | APROBADO (`template` → `(False, "...no autorizado...")`) |
| Adaptadores de notificación/recompensa inertes | APROBADO (`authorized=False` por defecto) |
| HTTP 200/403 no se interpreta como autorización | APROBADO |
| Timeout/respuesta ambigua no confirma entrega | APROBADO (requiere incremento medido) |

---

## G. Riesgos restantes (por severidad)

| Riesgo | Nivel | Estado |
|---|---|---|
| Límites en memoria no son globales entre workers | Medio | Documentado; el candado es por proceso. Con varios workers, mover a BD/Redis |
| `idempotency_key` sin restricción única en BD | Medio | Mitigado por el candado; la restricción única es la siguiente defensa |
| Sin 2FA en el panel | Bajo | Un usuario por entorno; pendiente de producto |
| `bandit` no corre en CI | Bajo | Añadir al workflow |
| SQLite para alta concurrencia | Bajo | Suficiente para beta privada; Postgres para producción |

---

## H. Pasos reproducibles

```bash
# 1. Entorno
python -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
# herramientas de auditoría (opcional, no en producción):
.venv/bin/pip install -r backend/requirements-dev.txt

# 2. Pruebas
cd backend && ../.venv/bin/python -m pytest          # 651 passed
bash scripts/smoke.sh                                 # SMOKE OK
../.venv/bin/python scripts/e2e_validate.py           # 27/27

# 3. Arranque local
LIKES999_API_KEY_PEPPER=... LIKES999_SESSION_SECRET=... \
  ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

---

## I. Lista de comprobación previa a una beta privada

- [x] Suite verde y reproducible
- [x] Smoke y E2E verdes
- [x] Sin secretos en archivos rastreados
- [x] Envío real bloqueado por código
- [x] Carreras de admisión corregidas y con regresión
- [x] Hashes regenerados y verificados
- [ ] Mover límites a almacén compartido (solo si >1 worker)
- [ ] 2FA en el panel
- [ ] `bandit` en CI

## Criterios que impedirían publicar

- Un proveedor real sin autorización verificable.
- Límites que se eludan bajo concurrencia (resuelto, pero debe re-verificarse si
  se cambia el modelo de ejecución a varios workers sin almacén compartido).

---

## J. Veredicto por área

| Área | Veredicto |
|---|---|
| Estado del repositorio y commits | APROBADO |
| Suite de pruebas | APROBADO (651) |
| Flujo participante / portal | APROBADO |
| Panel administrativo y seguridad | APROBADO |
| Integridad bajo concurrencia | APROBADO tras corrección |
| Integridad de artefactos (hashes) | APROBADO |
| Cadena de suministro | APROBADO con reserva (`bandit` fuera de CI) |
| Envío real de likes | **BLOQUEADO por diseño** (no hay proveedor autorizado) |
| Prueba en dispositivo Android físico | **NO EJECUTADA** (sin dispositivo conectado) |
| Publicación / despliegue | NO REALIZADO (fuera de alcance) |

> Nota honesta: que las pruebas pasen **no** significa que el sistema esté listo
> para producción. Significa que los flujos probados se comportan como se
> documenta. El envío real sigue bloqueado y la validación en dispositivo físico
> queda pendiente de revisión humana.
