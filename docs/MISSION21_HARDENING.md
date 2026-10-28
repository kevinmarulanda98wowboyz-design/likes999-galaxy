# MISIÓN 21 — Cierre de riesgos residuales y endurecimiento operativo

Estado: **completada**. Rama `audit/m21-hardening`, creada desde `1975b77`
(M20). Sin remotos, sin push, sin despliegue. Envío real de likes: **desactivado**
(solo dry-run), como en todo el proyecto.

Este documento cierra, uno por uno, los riesgos que quedaron abiertos al terminar
M20. Cada hallazgo lleva su identificador (`F-M21-n`), la evidencia y la prueba
que lo fija, de forma que una misión futura no pueda reabrirlo sin que un test
falle.

---

## 1. Punto de partida

Antes de tocar nada se inspeccionó el repositorio en el estado de M20:

* HEAD `1975b77` en la rama `audit/m20-admin`; ramas `audit/m19-nucleo`
  (`b96a6d4`) y `master` (`3f3fed7`); **sin remotos**.
* Árbol limpio. Suite base: 820 tests, todos en verde.
* Módulos revisados: `app/sessions.py`, `app/ratelimit.py`, `app/db.py`,
  `app/config.py`, `app/main.py`, `tests/conftest.py`, y el paquete
  Termux/`portal_server.py`.

De esa lectura salieron los riesgos residuales que M21 debía cerrar. El hilo
común: dos controles de seguridad que M20 introdujo (revocación de sesión y
límite de lecturas administrativas) vivían **solo en memoria del proceso**, y el
proyecto ya soportaba más de un proceso.

---

## 2. Hallazgos y cierre

### F-M21-1 — El presupuesto de rate limit se reiniciaba por proceso

**Riesgo.** `app/ratelimit.py` guardaba los contadores en un diccionario del
proceso. Con varios workers (uvicorn `--workers`, gunicorn, o varios procesos),
el límite efectivo se multiplicaba por el número de workers, y cualquier reinicio
devolvía el presupuesto completo a un atacante. Enumeración y fuerza bruta
recuperaban velocidad.

**Cierre.** El contador se movió a la base de datos que la aplicación ya usa
(tabla `rate_limit_counters`), en el nuevo módulo `app/shared_state.py`. El
incremento es una sola sentencia atómica:

```sql
INSERT INTO rate_limit_counters (bucket, window_start, count)
VALUES (:bucket, :window_start, 1)
ON CONFLICT (bucket, window_start) DO UPDATE SET count = count + 1
RETURNING count
```

La sintaxis la aceptan SQLite (>= 3.24) y PostgreSQL sin cambios, así que no hay
rama por dialecto. La ventana es fija de una hora, alineada al epoch, de modo que
todos los procesos coinciden en los mismos límites de ventana sin coordinarse.

**Prueba.** `TestSharedRateLimit::test_budget_is_shared_with_another_process`
gasta el presupuesto en un **proceso hijo real** y comprueba que el padre queda
bloqueado; `test_budget_survives_a_restart` simula un reinicio y verifica que el
presupuesto sigue gastado. Un diccionario en memoria no puede pasar ninguna de
las dos.

### F-M21-2 — La revocación de sesión no era compartida ni persistente

**Riesgo.** `app/sessions.py` revocaba el token en un conjunto del proceso. Un
cookie robado que se hubiera cerrado sesión en un worker seguía siendo válido en
otro worker, y cualquier reinicio olvidaba todas las revocaciones. La cookie
robada se podía reutilizar hasta su expiración.

**Cierre.** La revocación se persiste en `revoked_sessions` (módulo
`app/shared_state.py`). Se guarda **solo el SHA-256 del token**, nunca el token,
así que un volcado de esa tabla no se puede reproducir como sesión. El registro
en memoria se conserva como respaldo para el caso de que la escritura en base
falle; ese respaldo está documentado como lo que es: solo ve lo de este proceso.

**Prueba.** `TestSharedRevocation::test_revocation_is_shared_with_another_process`
revoca desde un **proceso hijo real** y comprueba que el padre ya no valida el
token (limpiando antes el respaldo en memoria, para que solo la tabla pueda
explicar el resultado). `test_logout_through_the_http_api_stays_revoked` hace lo
mismo por el flujo HTTP real de login + logout con CSRF.

### F-M21-3 — Incremento no atómico bajo concurrencia

**Riesgo.** Un contador implementado como "leer, comparar, escribir" deja que
varios hilos lean a la vez "voy por debajo del límite" y pasen todos.

**Cierre.** El incremento es una única sentencia UPSERT (ver F-M21-1); no hay
ventana entre leer y escribir.

**Prueba.** `TestAtomicity::test_concurrent_increments_never_exceed_the_limit`
lanza 24 hilos contra un bucket con límite 5 y exige **exactamente 5** aprobados.

### F-M21-4 — HSTS ausente y, si se añadía a lo bruto, peligroso

**Riesgo.** El backend no enviaba `Strict-Transport-Security`. Añadirlo sin más
es peor que no tenerlo: enviarlo por HTTP lo ignoran los navegadores, y un
`max-age` equivocado fija un HTTPS roto durante todo ese tiempo. El panel puede
servirse en local por HTTP.

**Cierre.** `hsts_max_age_seconds` (por defecto **0 = desactivado**) y
`hsts_include_subdomains` (por defecto off). El middleware emite la cabecera
**solo** cuando el operador la activó **y** la petición llega por HTTPS según el
`scope` ASGI (no según una cabecera `X-Forwarded-Proto`, que un cliente podría
falsificar). En producción, activar HSTS con la cookie de sesión sin `Secure` se
rechaza al arrancar.

**Prueba.** `TestHsts`: ausente por defecto; **no** se envía por HTTP aunque esté
activado; se envía por HTTPS con el valor exacto; `includeSubDomains` solo cuando
se pide; y la validación de producción rechaza la combinación incoherente.

### F-M21-5 — La cookie de logout no reproducía los atributos de la cookie

**Riesgo.** El login ponía la cookie con `Path=/admin`, `HttpOnly`, `SameSite=lax`
y `Secure` según entorno; el logout la borraba con solo `Path`. El navegador
puede conservar una cookie residual con atributos distintos.

**Cierre.** `delete_cookie` recibe ahora los mismos atributos con los que se puso.

**Prueba.** `TestLogoutCookie::test_delete_cookie_matches_set_attributes` compara
las cabeceras `Set-Cookie` del login y del logout.

### F-M21-6 — Un reset de tests podía borrar filas de una base real

**Riesgo.** Al mover el estado compartido a la base de datos, un reset automático
de tests que se ejecutara *antes* de reapuntar el motor habría borrado filas de la
base de desarrollo real (`likes999.db`).

**Cierre.** El reset compartido ocurre **solo** en la fixture `temp_db`, después
de reapuntar el motor al archivo temporal. La fixture autouse limpia únicamente
los respaldos en memoria (`shared=False`). Se añadió un parámetro explícito
`shared:` a ambos resets para que el comportamiento peligroso no sea el implícito.

**Prueba.** `TestResetSafety::test_in_process_reset_does_not_write_to_the_database`
inserta una fila centinela y comprueba que sobrevive a un reset `shared=False`.
Además, la suite completa deja `likes999.db` con el mismo MD5 que antes de
ejecutarla (ver informe de pruebas).

---

## 3. Decisiones de arquitectura

**Por qué la base de datos y no Redis.** El proyecto tiene una restricción dura:
sin infraestructura externa. Redis sería un servicio nuevo que desplegar, con su
propio ciclo de vida, y el backend ya tiene una base de datos con escrituras
serializadas y `busy_timeout` de 5 s. Reutilizarla da estado compartido y
persistente sin añadir una dependencia ni un despliegue. La única consulta nueva
que importa (el UPSERT) es atómica en los dos motores que el proyecto contempla
(SQLite hoy, PostgreSQL si algún día se migra), así que la elección no ata el
proyecto a SQLite.

**Coste asumido.** Cada comprobación de límite y cada validación de sesión hace
una lectura/escritura en base. Es más caro que un diccionario. A cambio, el
control es correcto con varios workers y sobrevive a un reinicio, que es
exactamente el riesgo que M21 debía cerrar. El respaldo en memoria evita que una
caída de la base deje a todo el mundo fuera.

**Sesiones.** Siguen siendo firmadas y sin estado en el caso normal; la tabla de
revocación es el único estado añadido, y solo contiene hashes.

---

## 4. Ficheros producidos

| Fichero | Cambio |
| --- | --- |
| `backend/app/shared_state.py` | **nuevo** — estado compartido (revocación + límites) |
| `backend/app/db.py` | modelos `RevokedSession`, `RateLimitCounter` |
| `backend/app/sessions.py` | revocación persistente + respaldo documentado |
| `backend/app/ratelimit.py` | contador persistente + respaldo por proceso |
| `backend/app/config.py` | `hsts_max_age_seconds`, `hsts_include_subdomains`, validación |
| `backend/app/main.py` | HSTS condicional; `delete_cookie` con atributos completos |
| `backend/tests/conftest.py` | reset seguro: lo compartido se limpia tras reapuntar el motor |
| `backend/tests/test_m21_hardening.py` | **nuevo** — 17 tests |
| `scripts/build-termux-package.py` | incluye `app/shared_state.py` en el paquete |
| `docs/MISSION21_HARDENING.md` | este informe |
| `docs/MISSION21_TEST_REPORT.md` | informe de pruebas |
| `docs/SHA256SUMS.txt` | regenerado |

---

## 5. Limitaciones y tareas pendientes

* **Respaldo en memoria.** Si la base de datos no está disponible, el límite y la
  revocación vuelven a ser por proceso. Es deliberado (mejor degradar que dejar
  fuera a todos) y está registrado en el log, pero conviene vigilarlo.
* **Aún no hay `--workers > 1`** en el `Dockerfile` ni en el servicio de ejemplo.
  El código ya es correcto con varios workers; la configuración de despliegue no
  lo aprovecha todavía. Es una decisión de operación, no un bloqueo.
* **Podado del estado compartido.** Se ejecuta como máximo una vez cada 5 minutos
  por proceso y es idempotente. Con muchos procesos hay podados redundantes; es
  barato y no requiere coordinación, pero no es óptimo.
* **HSTS sigue desactivado por defecto.** Activarlo es una decisión del operador
  (implica servir el panel por HTTPS). El código lo soporta; el despliegue actual
  no lo necesita.
* **Migración de PostgreSQL.** No hay driver Postgres instalado y no se ha
  probado contra él. El UPSERT es compatible, pero eso está razonado, no medido.
* **Sin envío real de likes.** No cambia respecto a misiones anteriores: el envío
  real sigue desactivado y el proveedor activo es el simulado.
