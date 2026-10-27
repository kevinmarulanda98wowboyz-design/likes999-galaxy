# Procedimiento de pruebas con UID sintéticos y consentidos

Objetivo: ejercitar todo el sistema (validación, resolución de región, límites,
deduplicación, auditoría) **sin enviar likes reales** y sin tocar cuentas de
terceros. El envío real permanece bloqueado por código.

> **Regla que gobierna este documento.** Un UID solo se usa si es **sintético**
> (inventado por nosotros) o si su titular **ha consentido expresamente** la
> consulta. No se prueban UID obtenidos de bases de datos, filtraciones, capturas
> ajenas ni listas de terceros.

---

## 1. Tipos de UID admitidos

| Tipo | Ejemplo | Uso permitido | Uso prohibido |
|---|---|---|---|
| **Sintético** | `100000001` | Todas las pruebas de este documento. | — |
| **Consentido** | UID real de un participante que dio permiso | Solo `POST /api/resolve` (lectura). | Envío real mientras no exista proveedor autorizado. |
| **De terceros** | Cualquier otro | **Ninguno.** | Todo. |

Los UID del catálogo offline del proyecto (`100000001`, `200000002`,
`999999999`, etc.) son **sintéticos**: existen solo dentro del repositorio para
que las pruebas sean deterministas.

---

## 2. Preparación

```bash
cd backend
export LIKES999_DRY_RUN=true
export LIKES999_API_KEY_PEPPER="pepper-de-prueba-al-menos-16-chars"
export LIKES999_BOOTSTRAP_API_KEY="k999_dev_bootstrap-key-1234567890abcdef"
export LIKES999_ADMIN_PASSWORD="admin-de-prueba"
../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Define una variable con tu clave admin para no repetirla:

```bash
ADMIN="k999_dev_bootstrap-key-1234567890abcdef"
BASE="http://127.0.0.1:8000"
```

---

## 3. Pruebas de resolución (solo lectura, nunca envía)

`POST /api/resolve` no muta nada. Es el punto de entrada "solo UID".

### 3.1 UID sintético con región fuera del alcance

```bash
curl -s -X POST "$BASE/api/resolve" \
  -H "X-API-Key: $ADMIN" -H "Content-Type: application/json" \
  -d '{"uid":"200000002"}' | python3 -m json.tool
```

Esperado: `status: "resuelta"`, `region: "IND"`. `IND` **no** está en la
allowlist de envío: sirve para demostrar que el resolutor informa pero la
política de envío decide aparte.

### 3.2 UID sintético con región ambigua

```bash
curl -s -X POST "$BASE/api/resolve" \
  -H "X-API-Key: $ADMIN" -H "Content-Type: application/json" \
  -d '{"uid":"100000001"}' | python3 -m json.tool
```

Esperado: `status: "ambigua"`, `region: null`, y `candidate_regions` con
`BR, SAC, US, NA`. Esto demuestra la regla central: los cuatro códigos que
podemos usar para enviar viven en el mismo clúster, así que **un sondeo no puede
elegir uno**. El operador debe decidirlo.

### 3.3 UID inexistente y UID inválido

```bash
curl -s -X POST "$BASE/api/resolve" -H "X-API-Key: $ADMIN" \
  -H "Content-Type: application/json" -d '{"uid":"999999999"}' | python3 -m json.tool

curl -s -X POST "$BASE/api/resolve" -H "X-API-Key: $ADMIN" \
  -H "Content-Type: application/json" -d '{"uid":"abc"}' | python3 -m json.tool
```

Esperado: `no_encontrado` y `uid_invalido`, respectivamente. Ninguno crea filas
en la base de datos.

---

## 4. Pruebas de solicitud en modo simulación

`POST /api/requests` con `LIKES999_DRY_RUN=true` **nunca** contacta a nadie:
recorre validación, límites, deduplicación y auditoría, y termina en `simulado`.

```bash
curl -s -X POST "$BASE/api/requests" \
  -H "X-API-Key: $ADMIN" -H "Content-Type: application/json" \
  -d '{"uid":"123456789","region":"BR","amount":0}' | python3 -m json.tool
```

Esperado: `status: "simulado"`, `is_confirmed: false`. **Nunca** `confirmado`.

### 4.1 UID consentido (solo si hay consentimiento)

Si un participante autorizó la consulta de su UID, sustitúyelo arriba. Sigue
siendo `amount: 0` y `dry_run=true`. No se envía nada.

---

## 5. Matriz de casos a registrar

Rellena una fila por intento. La evidencia (JSON completo, con secretos
redactados) se guarda en `docs/evidence/`.

| # | Proveedor | Endpoint | Región | UID (tipo) | HTTP | Estado | Antes | Después | Añadidos | ms | Límite/error |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | simulated | `/api/resolve` | — | 100000001 (sintético) | 200 | ambigua | — | — | — | — | — |
| 2 | simulated | `/api/resolve` | — | 200000002 (sintético) | 200 | resuelta (IND) | — | — | — | — | — |
| 3 | simulated | `/api/requests` | BR | 123456789 (sintético) | 200 | simulado | — | — | 0 | — | — |
| 4 | simulated | `/api/requests` | BR | 123456789 (repetido) | 200 | rechazado | — | — | — | — | `duplicado_en_espera` |

La deduplicación (fila 4) debe rechazar por el cooldown
(`LIKES999_DEDUP_COOLDOWN_SECONDS`, por defecto 900 s). Es una prueba de que el
control funciona, no un fallo.

---

## 6. Límites que se pueden verificar sin enviar

| Límite | Variable | Cómo probarlo |
|---|---|---|
| Cooldown por UID+región | `LIKES999_DEDUP_COOLDOWN_SECONDS` | Repetir la misma solicitud dentro de la ventana → `duplicado_en_espera`. |
| Máximo por UID en 24 h | `LIKES999_MAX_PER_UID_PER_DAY` | Repetir con UIDs/regiones distintos hasta agotarlo → `limite_uid`. |
| Máximo por IP en 1 h | `LIKES999_MAX_PER_IP_PER_HOUR` | Enviar en bucle hasta `limite_ip`. |
| Máximo global en 1 h | `LIKES999_MAX_GLOBAL_PER_HOUR` | Backstop antiabuso; se prueba en las suites automatizadas. |
| Región fuera de allowlist | `LIKES999_ALLOWED_REGIONS` | `region: "IND"` → `region_no_soportada`. |

Para no esperar 15 minutos entre pruebas, baja el cooldown en un backend de
prueba aparte: `export LIKES999_DEDUP_COOLDOWN_SECONDS=5`.

---

## 7. Pruebas automatizadas (recomendado sobre las manuales)

El repositorio ya cubre todo lo anterior de forma reproducible:

```bash
cd backend && ../.venv/bin/python -m pytest -q     # 232 pruebas
bash scripts/smoke.sh                              # 29 comprobaciones
python scripts/resolve-matrix.py                   # 16 casos de resolución
```

Las pruebas de `tests/test_phase4_regression.py` demuestran, entre otras cosas,
que **`LIKES999_DRY_RUN=false` no desbloquea el envío** mientras no exista un
proveedor autorizado.

---

## 8. Qué se puede y qué no se puede afirmar

**Se puede afirmar** tras estas pruebas:

- La validación, los límites, la deduplicación y la auditoría funcionan.
- El resolutor informa estados de certeza en lugar de adivinar la región.
- Nada se envía en modo de prueba.

**No se puede afirmar:**

- Que el sistema "envía likes". No lo hace: no hay proveedor autorizado.
- Que un `200` o un `success: true` signifique una entrega. Solo el contador
  antes/después lo demuestra, y hoy no hay contador disponible.
- Nada sobre UID de terceros: no se han usado.
