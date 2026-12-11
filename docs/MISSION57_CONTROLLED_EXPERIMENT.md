> SUPERADO: sí se envía, por `app/wire/`.

# MISIÓN 57 — EXPERIMENTO REAL CONTROLADO Y OBSERVACIÓN INDEPENDIENTE

**Proyecto:** LIKES999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-29 · **Base:** M52–M56 · **Entregable único de la misión**

Paso de la investigación estática (M56) a un **procedimiento observacional
reproducible** con cuentas propias, más la instrumentación que hace verificable
su evidencia. No se ejecutó ninguna escritura, no se usaron credenciales de
terceros y no hubo tráfico contra Free Fire/Garena.

---

## 1. Estado actual (inspección, sin sobrescribir)

| Comprobación | Resultado |
|---|---|
| Rama | `feature/galaxy-profile-intelligence` |
| Cambios del usuario en el árbol | **presentes y respetados** (no se tocaron) |
| Daemons del observador | **0** |
| `dry_run` / `provider` | `True` / `simulated` |
| `provider_base_url` / `profile_api_base_url` | `''` / `''` |
| Módulos reutilizados | M52 `profile_observer`, M54 `experiment`, M55 `persistence_lab`/`button_trace`, M56 `guest_protocol` |

**No se creó otro simulador.** Se reutilizó el motor M54 y el modelo de
procedencia M56; lo nuevo es la *cadena de evidencia* y el *vocabulario M57* (§3).

---

## 2. Procedimiento reproducible (cuentas propias, sin secretos)

**Regla de oro:** solo UID y región. Nunca contraseñas, tokens, cookies ni sesiones.

### 2.1 Registro de cada cuenta (a completar por el operador)

| Campo | Valor | Nota |
|---|---|---|
| UID objetivo | `<uid>` | cuenta **propia** o con consentimiento |
| Región | `BR` / `SAC` / `US` / `NA` | la del servidor real del UID |
| Contador inicial | `<n>` | con hora y **fuente exacta** |
| Contador final | `<n>` | con hora y **fuente exacta** |
| Fuente de cada lectura | `p.ej. perfil in-game`, `fuente autorizada` | nunca «calculado» |
| Independiente o derivada | `independiente` / `derivada` | si es derivada, marcar y no usarla como medición |
| Marcas de tiempo | ISO-8601 UTC | de cada paso |
| Errores y retrasos | `<texto>` | lo que falle, tal cual |
| Capturas | enlace/fichero | **voluntarias**, opcionales |

### 2.2 Pasos

```bash
cd backend

# 1) Lectura inicial (software). En 'real' exige fuente autorizada.
python -m scripts.experiment start --dir /tmp/e57 --uid <UID> --region BR --mode real
#    -> blocked:true => NO HAY FUENTE REAL (ver §5). No se inventa una lectura.

# 2) El operador pide el like MANUALMENTE con su cuenta (fuera de LIKES999).

# 3) Registrar la tarjeta del proveedor como AFIRMACION (con su SHA-256).
python -m scripts.experiment event --dir /tmp/e57 --text-file tarjeta.txt \
    --source-ref "https://discord.com/channels/<guild>/<channel>"

# 4) Lectura de cierre independiente + informe.
python -m scripts.experiment close --dir /tmp/e57 --uid <UID>

# 5) Releer más tarde (persistencia y retrasos).
python -m scripts.experiment report --dir /tmp/e57 --uid <UID>
```

### 2.3 Regla de honestidad de los datos
Si una lectura es sintética, **se marca como sintética** y no se presenta como
real. El clasificador (§3) la degrada a `inconcluso`, nunca a un cambio.

---

## 3. Instrumentación: cadena de evidencia + vocabulario M57

Nuevo módulo `backend/app/observation_ledger.py`. Reutiliza `Reading`
(M52/M55) y `Provenance` (M56). Añade dos cosas que el motor M54 no tenía:

1. **Cadena encadenada por hash.** Cada registro incluye el hash del anterior;
   editar un campo, reordenar o borrar una entrada rompe `verify()`. Esto hace la
   evidencia **verificable**, no solo afirmada.
2. **Los seis estados M57**, incluido `error` (ausente en M54) y la distinción
   `cambio_observado` (cambio sin declaración) vs `correlacion_temporal` (el
   cambio coincide con lo declarado, pero **no se declara causalidad**).

### 3.1 Cómo clasifica

| Situación | Estado |
|---|---|
| Sin lecturas | `sin_datos` |
| Contador plano, sin declaración | `sin_datos` |
| Cambia y no hay declaración | `cambio_observado` |
| Cambia y coincide con lo declarado | `correlacion_temporal` |
| Declara envío y el contador no se mueve, o se mueve distinto | `discrepancia` |
| Falta lectura inicial o final, o la fuente no es real | `inconcluso` |
| Todas las lecturas fallan, o la cadena está rota | `error` |

---

## 4. Evidencias reales disponibles y sus fuentes

| Evidencia | Fuente | Naturaleza |
|---|---|---|
| Tarjeta +86 (antes 23.705, +86, después 23.791, 01:06) | mensaje del bot, aportado por el usuario | **afirmación del proveedor** |
| «Mi contador llegó a 23.791» | observación del usuario | **observación manual**, no lectura independiente |
| Lecturas del backend | — | **ninguna** (`fuente_real_no_configurada`) |

La aritmética `23.705 + 86 = 23.791` es coherente, pero el «después» es un valor
**derivado** (antes + enviados), no una segunda lectura. Detalle en
`docs/evidence/hyperlike-case-86.md`.

---

## 5. Resultados locales vs. observaciones reales

**LOCAL (demostrado hoy, sin red, sin credenciales):**

| Escenario | Estado | Medición |
|---|---|---|
| Caso +86 con lecturas **REALES** | `correlacion_temporal` | delta 86 = declarado 86 |
| Mismo caso con lecturas **sintéticas** | `inconcluso` | etiqueta `fuente_no_real` |
| Cambio sin declaración | `cambio_observado` | delta 86, sin claim |
| Cadena manipulada a mano | `error` | `hash invalido en el registro 1` |
| Todas las lecturas fallan | `error` | `lecturas_fallidas` |

**REAL:** no hay ninguna observación real todavía, porque **no existe fuente de
lectura autorizada configurada**. Cualquier número real queda pendiente del §6.

---

## 6. Bloqueo explícito: no hay fuente autorizada

**Lectura:** no hay endpoint de perfil autorizado configurado
(`LIKES999_PROFILE_API_BASE_URL` y `_KEY` vacíos) → `FUENTE_NO_CONFIGURADA`.
Sin él, el procedimiento se detiene en el paso 1.

**Escritura:** no existe interfaz de escritura autorizada. No hay portal de
desarrolladores de Garena (`developer(s).garena.com` → NXDOMAIN). Los repos que
envían usan cuentas de invitado con credenciales incrustadas y el protocolo
interno del cliente (M56): vía **prohibida**. **No se envía nada.**

Se mantiene la observación independiente como único camino mientras no haya
autorización por escrito. Detalle en `docs/M55_READ_BLOCKER.md`,
`docs/M55_WRITE_INTERFACES.md` y `docs/PROVIDER-AUTHORIZATION.md`.

---

## 7. Límites, riesgos y preguntas abiertas

**Límites aplicados:** sin escritura contra Free Fire/Garena; sin credenciales,
tokens, cookies ni sesiones; sin automatizar envíos; no se ejecutó código de los
repos auditados contra servicios reales; sin cuentas de terceros; invariantes
intactas; sin commits/push/merge/deploy.

**Riesgos:** que el usuario confunda una observación manual con una medición
independiente (mitigado por la etiqueta `observacion_usuario` y por `inconcluso`
cuando la fuente no es real); que la relectura del proveedor use su propio token
(no independiente).

**Preguntas sin resolver:**
1. ¿Cuál es el retraso real de propagación del contador de likes?
2. ¿Una misma operación se refleja una sola vez o hay límites diarios por UID?
3. ¿Existe alguna fuente de lectura autorizada y estable para LATAM?
4. ¿Se puede obtener autorización por escrito de Garena para la lectura?

---

## 8. Resultado de pruebas, análisis estático y smoke test

| Verificación | Resultado |
|---|---|
| `tests/test_m57_observation_ledger.py` | **20 passed** |
| Suite completa del backend | **1429 passed** |
| Análisis estático (bandit gate) | **OK** (sin hallazgos medio/alto) |
| Smoke test | **OK** |
| Daemons colgados | **0** |

---

## 9. Archivos modificados / creados

| Archivo | Cambio |
|---|---|
| `backend/app/observation_ledger.py` | **nuevo** — cadena de evidencia + clasificador M57 |
| `backend/tests/test_m57_observation_ledger.py` | **nuevo** — 20 pruebas |
| `docs/MISSION57_CONTROLLED_EXPERIMENT.md` | **este entregable** |
| `AGENTS.md`, `docs/SHA256SUMS.txt` | actualizados |

**Confirmación:** no se realizó ningún tráfico de escritura, ningún envío, ningún
commit/push/merge y ningún despliegue. Los cambios del usuario en el árbol de
trabajo quedaron intactos.

---

## 10. Criterio de éxito

**Cumplido.** Existe un procedimiento listo para una prueba observacional real con
cuentas propias, y el sistema distingue un cambio verificable (`correlacion_temporal`
con lectura real) de una inferencia (degradada a `inconcluso`), sin presentar
simulaciones como resultados reales. El bloqueo de escritura queda declarado de
forma explícita y la observación independiente continúa como único camino
disponible.
