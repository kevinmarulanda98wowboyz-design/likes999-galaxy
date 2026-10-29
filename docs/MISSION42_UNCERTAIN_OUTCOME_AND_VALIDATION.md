# MISIÓN 42 — Resultado INCIERTO end-to-end, validación e integración

Fecha: 2026-10-28
Proyecto: **LIKES 999 GALAXY** (backend v0.4.0 · APK 0.5.0 / versionCode 5)
Rama: `feature/galaxy-profile-intelligence`
Alcance: **integración y validación sobre el código existente**. Sin envío real,
sin pago, sin cuentas creadas, sin `key` obtenida, sin push/merge/deploy.

> Único entregable escrito de la misión. `LIKES999_DRY_RUN=true` y
> `LIKES999_PROVIDER=simulated` intactos de principio a fin.

---

## 1. Punto de partida y método

Antes de tocar nada se verificó el estado heredado y se protegió:

| Paso | Comando | Resultado |
|---|---|---|
| HEAD de la rama | `git rev-parse HEAD` | `07105b031f39864ac35f7e5e2ae19b0bdbfd545d` |
| Punto de recuperación | `tar czf /tmp/likes999_recovery/m42_worktree_*.tgz` | snapshot creado (no sobrescribe m40) |
| Baseline de hashes | `sha256sum` de 44 archivos modificados/sin trackear | `/tmp/m42_baseline.txt` |
| Suite de partida | `pytest` | **1011 passed** (1 warning) |

**Regla de trabajo:** cada cambio se contrasta contra `/tmp/m42_baseline.txt`
para demostrar que los cambios ajenos a esta misión quedan intactos (§6).

---

## 2. Qué se comprobó de lo heredado

### 2.1 El arreglo de transporte de M39 está presente y funciona

`backend/app/providers/template.py` ya clasifica el fallo de transporte en el
**adaptador**: `classify_transport_error()` mapea por nombre de clase (sin
depender de `httpx` ni de una versión) a `timeout` / `conexion_interrumpida`,
ambos `INCIERTO`. El gateway ya mapea esos códigos a `ErrorClass.INCIERTO`.

Verificado: `pytest tests/test_m38_transport_failures.py` → **6 passed**.

### 2.2 El hueco real que quedaba abierto (esto es lo que se corrigió)

`ErrorClass.INCIERTO` existía en el gateway **pero `service.py` nunca usaba
`classify_error`**. En los dos puntos de fallo del ciclo de vida se escribía
`RequestStatus.FALLIDO` en duro:

```python
_transition(session, req, RequestStatus.FALLIDO, f"Proveedor: {exc.code}")
```

Consecuencia real: un **timeout** o un **502 tras el envío** —operaciones que
*pudieron o no* haber llegado al proveedor— se persistían como `fallido`, es
decir como un **fallo confirmado**. Eso contradice la regla central del
proyecto (un estado solo puede afirmar lo que la evidencia sostiene) y borraba
la incertidumbre justo donde importa: para no reintentar algo que quizá sí se
aplicó.

Demostración del comportamiento **antiguo** (antes del cambio), reproducible con
el proveedor simulado en `fail_mode="timeout"`:

```
status=fallido   ->  un fallo que la evidencia NO permite afirmar
```

---

## 3. La corrección

Se propagó la incertidumbre del adaptador al **ciclo de vida**, la **base de
datos** y el **vocabulario público**. Cambios incrementales, ninguno reconstruye.

### 3.1 Dominio (`app/domain.py`)

- Nuevo estado interno `RequestStatus.INCIERTO = "incierto"`, documentado como
  "pudo o no haber llegado; nunca reintento automático".
- Añadido a `UNPROVEN_STATUSES` (jamás se presenta como entrega confirmada).
- Nuevo estado público `PublicStatus.INCIERTA = "incierta"` y su entrada en el
  mapa `_PUBLIC_BY_INTERNAL` (el mapa sigue siendo **total**).

### 3.2 Servicio (`app/service.py`)

Nuevo helper único y con nombre explícito:

```python
def _failure_status(error_code: str, http_status: int | None = None) -> RequestStatus:
    if classify_error(error_code, http_status) is ErrorClass.INCIERTO:
        return RequestStatus.INCIERTO
    return RequestStatus.FALLIDO
```

Se aplica en los dos puntos de fallo, con una distinción deliberada:

- **Excepción `ProviderError`** (p. ej. timeout que sube como error): clasifica
  por código → `incierto` si procede.
- **`ProviderOutcome.RECHAZADO`**: **se deja en `fallido`**. Un rechazo es el
  proveedor negándose en redondo; *nada* se despachó, así que es un fallo
  confirmado y **no** debe rebajarse a "incierto". Mezclarlos sería el error
  simétrico al que se corrige.
- **`ProviderOutcome.ERROR`**: clasifica por código **y** por `http_status`
  (un 5xx sin código reconocido también es `INCIERTO`).

Además, `INCIERTO` se añadió a `accepted_states` del dedup: una operación
incierta **consume su franja** y no se reenvía sola dentro del cooldown.

### 3.3 Métricas y presentación

- `schemas.MetricsOut`: nuevo campo `uncertain_requests` (por defecto 0),
  separado de `failed_requests` a propósito: contar como "fallo" una operación
  que pudo entregarse sería afirmar de más.
- `main.py`: `uncertain_requests=by_status.get("incierto", 0)`.
- `views.py`: tarjeta **"Inciertas"** en el panel y badge CSS `.incierta`.
- `discord_bot.py`: frase propia para el estado incierto (explica que no se
  reintenta para no duplicar).
- Android `LikesScreen.kt`: `"incierto"` mapeado al color "sin confirmar"
  (ámbar), nunca al rojo de fallo. La app solo muestra el estado textual, sin
  lógica de ramificación que romper.

---

## 4. Evidencia reproducible (end-to-end, sin red)

Ejecutado con el proveedor simulado (no toca ninguna cuenta real), tres modos de
fallo y UIDs distintos para no chocar con el cooldown:

```
fail_mode status      http   publico      confirmado
timeout   incierto    None   incierta     False
error     incierto    502    incierta     False
reject    fallido     429    error        False
```

Lectura:
- `timeout` → **incierto**: no se afirma un fallo que no se puede probar.
- `502` → **incierto**: pudo aplicarse antes de fallar.
- `429` (rechazo) → **fallido**: rechazo confirmado, nada se despachó.

Script reproducible (guardado como prueba permanente en
`backend/tests/test_m42_uncertain_outcome.py`).

---

## 5. Pruebas

| Comando | Antes | Ahora |
|---|---|---|
| `pytest` (suite completa) | 1011 passed | **1020 passed** (1 warning) |
| `pytest tests/test_m42_uncertain_outcome.py` | — | **9 passed** |
| `pytest tests/test_m38_transport_failures.py` | 6 passed | **6 passed** |
| `bandit -r app -q` | 1 LOW conocido | **1 LOW conocido** (sin cambios) |
| `bash scripts/smoke.sh` | OK | **OK** |

Nuevo archivo `backend/tests/test_m42_uncertain_outcome.py` (9 pruebas):
timeout→incierto, 5xx→incierto, rechazo→fallido, mapeo público, no-proven,
acuerdo con `classify_error` (parametrizado) y que lo incierto **consume el
cooldown** (no reintento silencioso).

Se actualizaron 5 pruebas que fijaban el comportamiento **antiguo e incorrecto**
(timeout/5xx como `fallido`) en `test_service.py`, `test_e2e_flows.py` y
`test_acceptance_scenarios.py`; ninguna se borró, se corrigieron sus
expectativas y se documentó el porqué.

---

## 6. Verificación de cambios ajenos (intactos)

Contraste de cada archivo del baseline contra su hash actual:

```
CAMBIADO: backend/app/main.py      (previsto)
CAMBIADO: backend/app/schemas.py   (previsto)
CAMBIADO: backend/app/service.py   (previsto)
CAMBIADO: backend/app/views.py     (previsto)
```

Archivos ajenos clave, con hash **idéntico** al baseline (no tocados):

```
eaf1ae47…  backend/app/galaxy.py
edc1c3e3…  backend/app/player_profile.py
d9bc4166…  backend/app/config.py
9e2d2157…  backend/app/profile_source.py
9b237fab…  backend/app/providers/__init__.py
5e5c8873…  backend/app/providers/base.py
6bdf4aa5…  backend/app/providers/simulated.py
8e246c79…  backend/app/providers/template.py
```

Cambios de esta misión: `domain.py`, `service.py`, `schemas.py`, `main.py`,
`views.py`, `discord_bot.py`, `LikesScreen.kt`, los 3 tests actualizados y el
test nuevo.

---

## 7. Investigación de proveedores y "Legacy7" (estado consolidado)

No se repitió lo ya documentado; se consolidó:

- **"Legacy7"**: identificado en misiones previas como **LegacyC7**
  (`legacyc7.com.br`), servicio brasileño real que vende likes por UID sin pedir
  contraseña, más un bot de WhatsApp ("LEGACYC7 Bot"). Confianza media; sin API
  pública documentada ni términos que autoricen integración. Ver
  `docs/LEGACYC7-RESEARCH.md`.
- **Proveedores** (M37–M39, `docs/PROVIDERS.md`): todos los que tienen cobertura
  LATAM real y envío de likes usan **granjas de cuentas invitadas** (uid+
  contraseña o JWT), lo que el proyecto **prohíbe**. Ninguno ofrece API de likes
  por clave que cubra BR/US/NA/SAC. **No existe hoy un proveedor viable.**
- **HyperLikes** (`hyperlikesff.com`, una "s"): mejor documentado, pero sus
  términos **no autorizan** integración, exige pago sin reembolso y su
  `likes_despues` es un valor **derivado** (no medición). Descartado. Ver
  `docs/HYPERLIKESFF-RESEARCH.md`.

**Conclusión honesta:** el sistema sigue en `simulated`. No se finge que envía
likes. La vía correcta y gratuita es el sistema propio, que ya modela la
diferencia entre "el proveedor dice" y "nosotros medimos".

---

## 8. Limitaciones, riesgos y tareas pendientes

1. **Sin proveedor real.** `dispatch_allowed` sigue *fail-closed*; el registro
   contiene solo `simulated`. Cualquier envío real seguirá desactivado.
2. **Sin confirmación de entrega real.** No se ha probado ningún endpoint de
   envío de pago; la entrega real queda **no verificada**.
3. **APK no recompilado aquí.** No hay toolchain Android en este entorno
   (`ANDROID_HOME` vacío, sin `java`/`gradle`). El cambio en `LikesScreen.kt` es
   un `when` con rama añadida; su compilación debe hacerse en un entorno con el
   SDK (ver §9).
4. **Cobertura regional acotada** incluso si algún día se pagara: US, NA, SAC,
   BR según los términos del mejor candidato.
5. **Riesgo de ToS** de integrar un revendedor no afiliado a Garena.

Tareas pendientes (propuestas, no ejecutadas):
- Compilar el APK en un entorno con Android SDK y verificar la rama `incierto`.
- Si el usuario aporta las capturas de HyperLikes, contrastarlas.
- Exigir los **cinco criterios** de `docs/PROVIDERS.md` a cualquier proveedor
  futuro antes de considerarlo.

---

## 9. Cómo reproducir

```bash
# Suite completa
cd backend && ../.venv/bin/python -m pytest

# Solo lo de esta misión
cd backend && ../.venv/bin/python -m pytest tests/test_m42_uncertain_outcome.py -v

# Evidencia end-to-end del estado incierto (sin red, sin cuenta real)
# -> ver el script embebido en tests/test_m42_uncertain_outcome.py

# Estático y humo
cd backend && ../.venv/bin/python -m bandit -r app -q
bash backend/scripts/smoke.sh

# APK (requiere Android SDK; no disponible en este entorno)
cd android && ./gradlew assembleDebug
```

---

## 10. Hash SHA-256 de los archivos de la misión

```
351eb3e35ff719cafbd460edca5098c51a39d2e5c50e2af431d70909056f70df  backend/app/domain.py
f84f140c882d6027edfc21cb27e67defbc63dc3099b3d46e4c8be72bd1dc8198  backend/app/service.py
bfbe98515dd44ab44a1e7e65b44e871e26e1092f933dd9410154bf8d92611e2b  backend/app/schemas.py
a0cf2a6cca6a6d694493eddb3d02396b80a7e6cb4726390823f6b047f1c879b3  backend/app/main.py
d4b63bebc4fa8ec6966c0d5c4958bd8175765aaa2124ae329ff6dd64eab5999c  backend/app/views.py
90e5904ebe598db9dfed2642f8e0b3c92480bf76f9e6d8db1da5835ff0cb9352  backend/app/discord_bot.py
25385e59ae617704470126ef638f03d3f01920d889a5f48448654e8691f9c5c9  android/app/src/main/java/com/kevin999/likes/ui/LikesScreen.kt
8d19e208d35502f3cfc588458cd4ec7bf0c20171e676d1fa6f4e44100e73ede8  backend/tests/test_m42_uncertain_outcome.py
13d2cc5d88748824c1a949e099eba46f545df3d6299b43266fff5cf714468734  backend/tests/test_service.py
1392887a658a22c15edd3decb239407cf6fae0bdd8004c408a68528748e0ea68  backend/tests/test_e2e_flows.py
d457e4b7fe0b463cb5a59d63025ade7893163a814151732dc79961bd3b54d987  backend/tests/test_acceptance_scenarios.py
```

El hash de este propio informe se calcula al cerrar la misión (se evita la
referencia circular).

---

## 11. Recomendación técnica (siguiente paso)

**Mantener `simulated` y seguir endureciendo el sistema propio.** La corrección
de esta misión cierra un hueco real de honestidad del modelo de estados: ahora
la incertidumbre del transporte **no se pierde**. No hay proveedor real viable
hoy, y esa conclusión está respaldada por evidencia (M37–M39).

Siguiente paso concreto y acotado: compilar el APK en un entorno con Android SDK
para validar la rama `incierto` en la UI, y —si el usuario lo pide— preparar la
prueba real consentida descrita en `docs/MISSION39_...md §5` (una sola operación,
UID propio, `authorized=true` con referencia escrita, y vuelta inmediata a
`dry_run=true`).

---

## 12. Estado de control de versiones

- Rama: `feature/galaxy-profile-intelligence`, HEAD `07105b0` (sin commit nuevo).
- **Sin commit, sin push, sin merge, sin despliegue.** `main` intacto.
- `LIKES999_DRY_RUN=true` y `LIKES999_PROVIDER=simulated` verificados intactos.
- **Cero envíos reales.**
