# MISIÓN 3 — Registro de participantes y base de la API administrativa

**Fecha:** 2026-10-27
**Commit de partida:** `19fffef` (MISIÓN 2, 529 pruebas)
**Resultado:** **592 pruebas en verde** (529 + 63 nuevas), bandit sin cambios,
SMOKE OK. No se ha habilitado ningún envío real ni se ha debilitado el gateway.

---

## 1. Auditoría previa

| Comprobación | Resultado |
|---|---|
| Git | rama `master`, HEAD `19fffef`, árbol limpio |
| Suite reproducida | **529 passed** en 30.02 s (coincide con el informe) |
| Contratos inspeccionados | `followers.py`, `db.py`, `schemas.py`, `main.py`, `security.py`, `validation.py`, `config.py`, `ratelimit.py` (nuevo) |

**Diferencia con el informe anterior:** ninguna. El entorno coincide: el commit
informado existe, la suite pasa y la arquitectura es la descrita.

**Decisión de reutilización:** el Follower Lab ya implementaba alta, región
declarada/verificada, consentimiento, dedup, revocación, borrado y paginación.
**No se reescribió nada de eso.** Esta misión añade los tres huecos reales que
la auditoría encontró, más las pruebas de los doce casos exigidos.

---

## 2. Huecos reales encontrados (y corregidos)

### H1 — No existía política de retención, pese a estar prometida

`withdraw_consent` documentaba que la fila se conservaba por auditabilidad,
pero **no había ni documento de retención ni forma de purgar**. Las filas
`deleted` y sus eventos quedaban indefinidamente.

**Corrección:**
- `settings.follower_retention_days` (por defecto 30; `0` desactiva).
- `purge_expired_deleted()` en `followers.py`: borra filas `deleted` cuyo
  `updated_at` supera la ventana, junto con sus eventos.
- `POST /api/followers/purge` (solo **admin**): aplica la política.
- Política documentada en el docstring del módulo y en `LIMITATIONS.md`.

### H2 — Enumeración: lectura sin límite por rol poco privilegiado

Cualquier cliente autenticado, incluido `viewer`, podía recorrer toda la tabla
página a página. La autenticación no evita la enumeración.

**Corrección:** `admin_read_guard` (rol **viewer** como mínimo) aplica además un
tope por cliente (`admin_reads_per_hour`, por defecto 120) sobre las cuatro
lecturas del registro. Al superarlo devuelve **429** con `Retry-After` y
`{"code": "limite_lecturas"}`. Es una defensa en proceso, documentada como tal.

### H3 — `validation_state` documentaba cuatro estados y solo uno era alcanzable

El modelo declaraba `pendiente | validado | invalido | no_encontrado`, pero el
código solo escribía `pendiente`: contrato muerto.

**Corrección:** `validate_uid()` y `POST /api/followers/{id}/validate`
(rol **operator**). Regla de honestidad: **solo un resolver que declare
`is_authoritative` puede producir `validado` o `no_encontrado`**. El catálogo
offline no es autoritativo, así que nunca afirma que un UID real no exista.
`verified_region` solo se escribe con una región única confirmada por una fuente
autoritativa; nunca se adivina.

### H4 (descartado) — Cambio al endpoint de eventos

Se probó a devolver 404 en los eventos de un registro retirado. **Se revirtió:**
el flujo D de la MISIÓN 2 establece deliberadamente que la auditoría permanece
legible, y esos eventos no contienen UID ni apodo. Se conserva el contrato.

---

## 3. Endpoints del registro de participantes

Todos requieren autenticación por API key (`X-API-Key`).

| Método | Ruta | Rol mínimo | Descripción |
|---|---|---|---|
| POST | `/api/followers` | operator | Alta con consentimiento explícito |
| GET | `/api/followers` | viewer + tope | Listado paginado y filtrable |
| GET | `/api/followers/stats` | viewer + tope | Agregados (excluye retirados) |
| GET | `/api/followers/{id}` | viewer + tope | Consulta por id |
| POST | `/api/followers/{id}/state` | operator | Pausar / reactivar |
| POST | `/api/followers/{id}/validate` | operator | Validar UID (solo lectura) |
| GET | `/api/followers/{id}/events` | viewer + tope | Historial de auditoría |
| DELETE | `/api/followers/{id}` | operator | Retirar consentimiento y borrar datos |
| POST | `/api/followers/purge` | **admin** | Aplicar la retención |

### Esquema de alta (`FollowerIn`)

| Campo | Tipo | Regla |
|---|---|---|
| `uid` | int o str | Solo dígitos, longitud `[uid_min, uid_max]` |
| `region` | str | Lista blanca `BR, SAC, US, NA` |
| `consent` | **StrictBool** | Debe ser el literal `true` |
| `nickname` | str | Opcional, ≤64, no obligatorio |
| `consent_reference` | str | Opcional, ≤64 |

### Errores consistentes

| HTTP | Cuándo | Código |
|---|---|---|
| 400 | Consentimiento ausente/falso, UID o región inválidos | `consentimiento_requerido`, `uid_*`, `region_*` |
| 401 | Sin clave o clave inválida/revocada | — |
| 403 | Rol insuficiente | — |
| 404 | Registro inexistente o retirado | — |
| 409 | Duplicado activo | `seguidor_duplicado` |
| 422 | Tipo incorrecto (p. ej. `consent: "yes"`, `page_size` fuera de rango) | — |
| 429 | Tope de lecturas administrativas | `limite_lecturas` |

---

## 4. Informe de seguridad

### Autenticación administrativa (ya existía; verificada, no asumida)

- **API keys** con prefijo, hash con pepper (`hmac.compare_digest`), roles
  jerárquicos `viewer < operator < admin`. Comprobado en el servidor con
  `require_role`; no depende de la interfaz.
- **Panel HTML `/admin`**: HTTP Basic con usuario/contraseña (hash preferido).
  Sin credenciales responde **401**. En producción, arrancar sin credenciales
  es un error fatal (`validate_for_environment`).

### Controles verificados por prueba

- Ningún endpoint administrativo responde sin clave (8 rutas probadas → 401).
- `viewer` lee pero no escribe, no valida y no purga (403).
- `operator` escribe y valida, pero **no purga** (403). Solo `admin` purga.
- Clave revocada pierde el acceso (401).
- El tope de lecturas es por cliente y devuelve 429 con `Retry-After`.
- La retirada borra UID, región, apodo, referencia y contador; ningún evento
  contiene el UID.

### Datos personales

- No se solicitan ni almacenan contraseñas, tokens, cookies ni sesiones de
  Free Fire. Verificado por prueba sobre las columnas del modelo.
- Retención acotada: identidad borrada al retirar; fila residual purgable.
- No se registra información personal en logs; la purga solo anota el nombre
  del cliente y el número de filas.

### Lo que NO se ha hecho

- No se ha habilitado ningún envío real ni se ha llamado a un proveedor.
- No se ha tocado el gateway ni el motor de verificación.
- No se ha introducido ningún secreto en el repositorio.

---

## 5. Decisiones arquitectónicas

1. **Ampliar, no reescribir.** El Follower Lab ya cumplía casi todo el
   objetivo; se añadieron tres piezas y no se duplicó ningún contrato.
2. **La retención es un borrado explícito, no una marca.** Retirar el
   consentimiento ya limpia la identidad al instante; la purga solo elimina la
   fila residual de auditoría cuando vence.
3. **Autoridad explícita del resolver.** Un resolver debe *declarar*
   `is_authoritative`; el valor por defecto es `False`. Así ningún resolver de
   pruebas puede afirmar algo sobre UIDs reales.
4. **Limitador en proceso y honesto.** Se documenta que es por worker, no
   global, y que el siguiente paso es Redis. Se prefirió una defensa simple y
   verificable a una promesa de límite distribuido que no se puede cumplir.
5. **El tope de lecturas es aditivo.** No cambia el rol requerido por ruta, así
   que no rompe clientes ni pruebas existentes.

---

## 6. Cómo reproducir

```bash
cd /workspace/project/backend
PY=/workspace/project/.venv/bin/python

# Suite completa (592 pruebas)
$PY -m pytest -p no:warnings

# Solo la misión 3
$PY -m pytest tests/test_participant_registry.py -q -p no:warnings

# Análisis estático
$PY -m bandit -r app/ -q

# Extremo a extremo contra un servidor real
bash scripts/smoke.sh
```

---

## 7. Limitaciones y tareas pendientes

1. **El limitador es por proceso.** Con varios workers el tope efectivo se
   multiplica. Mover a Redis es el siguiente paso documentado.
2. **La IP de `X-Forwarded-For` no se verifica.** Un cliente puede falsificar
   su IP; los topes por UID y global siguen aplicando.
3. **La validación real de UID no existe todavía.** No hay fuente autorizada;
   por eso el estado honesto es `pendiente`. Con el catálogo offline nunca se
   afirmará `validado` ni `no_encontrado`.
4. **La purga no es automática.** Se expone el endpoint; programarla (cron)
   queda pendiente para no introducir un planificador en el prototipo.
5. **SQLite** sigue siendo el almacén del prototipo.
6. **Sin pruebas en dispositivo Android** en esta sesión.
7. **Sin envío real de likes.** Decisión de seguridad, no carencia.
