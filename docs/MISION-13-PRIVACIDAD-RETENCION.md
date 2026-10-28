# Misión 13 — Borrado y retención de datos personales

**Fecha:** 2026-10-27
**Commit de partida:** `e793ad94e0b8984c1bc4c0785cb8b24cb38f433c` (`master`, árbol limpio)
**Alcance:** corregir los tres hallazgos de privacidad de la Misión 12 (F1, F2, F3)
sin cambiar la arquitectura ni habilitar el envío real.

**Fuera de alcance (a propósito):** despliegue, `push`/remoto, proveedores
externos, WhatsApp, publicidad, envío real de likes, recompilación del APK.

> Regla de honestidad: solo se reporta lo observado ejecutando comandos. Cada
> corrección tiene una prueba que la reproduce. Un `HTTP 200` no se interpreta
> como prueba de entrega.

---

## 1. Qué se ha comprobado

| # | Comprobación | Resultado |
|---|---|---|
| 1 | Estado del repositorio (HEAD, rama, árbol) | `e793ad9`, `master`, limpio |
| 2 | Suite completa | **722 pasan** (antes 700; +22 nuevas) |
| 3 | `smoke.sh` | OK |
| 4 | E2E (`e2e_validate.py`) | 27 ok, 0 fallos |
| 5 | Ensayo beta (`beta_rehearsal.py`) | 39 ok, 0 fallos |
| 6 | `bandit` | 0 medio/alto, 1 bajo (conocido, justificado) |
| 7 | Evidencia F1/F2 contra servidor real | `verify_m13_privacy.py` → **OK** |
| 8 | F1 corregido: retirada borra en todas las tablas | Sí (§3) |
| 9 | F2 corregido: un rechazo no crea fila ni token | Sí (§4) |
| 10 | F3 corregido: página de privacidad pública | Sí (§5) |
| 11 | Retención alcanza `like_requests` y observaciones | Sí (§6) |

---

## 2. Causa raíz común de F1 y F2

La retención solo alcanzaba a `public_submissions` con `state='deleted'`. Todo lo
demás con UID+IP quedaba fuera: la tabla `like_requests` completa y las filas no
retiradas del portal. Un único defecto de diseño con dos manifestaciones.

La corrección no parchea cada síntoma por separado: crea un módulo único,
`app/privacy.py`, que concentra **qué se borra** (retirada) y **cuándo caduca**
(retención). Así la regla tiene un solo dueño y no puede volver a divergir entre
tablas.

---

## 3. F1 — La retirada ahora borra en todas las tablas

**Antes.** `withdraw()` vaciaba solo la fila del portal. `like_requests`
conservaba `uid` y `client_ip` sin límite, y no existía purga para esa tabla.

**Ahora.** `withdraw()` delega en `app.privacy.erase_submission()`, que en una
sola transacción:

1. vacía la fila del portal (`public_submissions`);
2. vacía la fila de `like_requests` ligada a la solicitud;
3. vacía **cualquier otra fila de `like_requests` del mismo UID e IP** —incluidos
   los intentos duplicados rechazados, que antes quedaban intactos—;
4. anonimiza las `counter_observations` de ese UID (ligadas a la solicitud o no).

El borrado por UID **e** IP evita tocar la fila de otra persona: solo alcanza a
las solicitudes que ese mismo cliente hizo para ese mismo UID. Es idempotente:
retirar dos veces deja el mismo estado (la segunda vez, el token ya no resuelve).

**Evidencia reproducible** (`backend/scripts/verify_m13_privacy.py`, UID
sintético `930000001`):

```text
ANTES  public_submissions: [{'uid': '930000001', 'state': 'active', 'client_ip': '127.0.0.1'}]
ANTES  like_requests     : [{'uid': '930000001', 'client_ip': '127.0.0.1'}]
retirada = 200
DESPUES public_submissions: [{'uid': '', 'state': 'deleted', 'client_ip': ''}]
DESPUES like_requests     : [{'uid': '', 'client_ip': ''}]
ok   ningun rastro del UID ni de la IP
```

**Pruebas unitarias:** `tests/test_m13_privacy_erasure.py::TestF1WithdrawalErasesEverywhere`
(5 casos), incluida la comprobación de que **ninguna** tabla contiene el UID tras
la retirada (`_count_uid_anywhere`).

---

## 4. F2 — Un rechazo ya no crea fila ni token

**Antes.** Un envío duplicado devolvía `200`, creaba una segunda fila `active` en
`public_submissions` con UID+IP y emitía un token nuevo. Como la purga solo
borraba filas `deleted`, esa fila nunca se eliminaba.

**Ahora.** `create_submission()` distingue aceptación de rechazo:

- si la solicitud **no** fue aceptada, lanza `PublicError` y **no** crea fila ni
  emite token;
- el estado HTTP es honesto: **429** para límite/cooldown, **409** para clave de
  idempotencia repetida, **503** si no hay proveedor autorizado, **400** para
  validación;
- el rechazo (salvo validación) muestra la página «Solicitud no aceptada», que
  explica el motivo y **nunca** muestra un token;
- la carrera concurrente sigue colapsando a una sola fila (el pipeline toma el
  bloqueo de escritura; se conserva la comprobación de `idempotencia_duplicada`).

**Evidencia reproducible** (UID sintético `920000001`):

```text
primera solicitud = 200
duplicado = 429 (honesto)
duplicado sin token
duplicado no se anuncia como exito
filas del UID duplicado: [{'uid': '920000001', 'state': 'active'}]   ← una sola
```

**Pruebas unitarias:** `TestF2RejectedDuplicate` (3 casos), incluida una prueba
de concurrencia con 6 hilos que exige exactamente una fila creada.

---

## 5. F3 — Página de privacidad pública

**Antes.** No existía página de privacidad ni datos de contacto.

**Ahora.** `GET /privacidad` (pública, con el mismo límite por IP que el resto
del portal), enlazada desde la portada y desde el formulario de registro. Explica
en lenguaje llano:

1. qué datos se recopilan (UID, región declarada, fecha, IP, estado/resultados) y
   cuáles son obligatorios;
2. para qué se usa cada uno (limitación de finalidad explícita);
3. el token: se muestra una vez, se guarda solo su hash, y **no** hay consulta
   por UID (para no exponer el historial de otras personas);
4. qué ocurre exactamente al retirar el consentimiento (borrado en todas las
   tablas, inmediato e irreversible);
5. plazos de retención por categoría;
6. qué **puede** y qué **no puede** hacer la plataforma hoy (sin entrega
   confirmada).

**No inventa identidad legal.** Mientras falten `LIKES999_PRIVACY_CONTROLLER` y
`LIKES999_PRIVACY_CONTACT`, la página muestra un marcador explícito
(«Informacion del responsable pendiente») y advierte de que la beta pública queda
bloqueada. Esto es intencionado: no se fabrica un responsable ni se afirma
cumplimiento normativo.

**Pruebas unitarias:** `TestF3PrivacyPage` (5 casos), que cubren ambos estados
(configurado y pendiente) y el enlace desde el portal.

---

## 6. Retención ampliada

`POST /api/public/purge` (rol `admin`) aplica ahora tres reglas, cada una con su
ventana y todas idempotentes:

| Categoría | Qué borra | Variable | Defecto |
|---|---|---|---|
| `public_submissions` | retiradas (desde `updated_at`) **y** activas caducadas (desde `created_at`) | `LIKES999_PUBLIC_RETENTION_DAYS` | 30 |
| `like_requests` | filas caducadas **con sus `audit_events`** | `LIKES999_REQUEST_RETENTION_DAYS` | 30 |
| `counter_observations` | lecturas caducadas | `LIKES999_OBSERVATION_RETENTION_DAYS` | 30 |

`0` desactiva cada regla. La purga de `like_requests` **no** destruye datos de
otras tablas antes de tiempo: antes de borrar la fila, desvincula (pone a `NULL`)
las `public_submissions` y `counter_observations` que la referencian, ya que cada
una tiene su propia retención.

Un fallo en cualquier categoría se registra con su nombre y se propaga (rollback),
de modo que un purge parcial nunca pasa por silencioso.

**Pruebas unitarias:** `TestRetention` (7 casos), incluido el límite exacto del
borde (`created_at + 30d` se conserva; un segundo más se borra), la idempotencia
y el borrado de `audit_events` con su solicitud.

---

## 7. Honestidad del texto

El portal prometía «se borran al retirar el consentimiento» y «el registro
residual de auditoría se purga pasado el plazo de retención». Lo primero era
incompleto (F1) y lo segundo, falso para `like_requests`. El texto ahora coincide
con el comportamiento real y enlaza a `/privacidad`. El test
`test_portal_explains_why_each_datum_is_collected` verifica el texto nuevo.

---

## 8. Cambios de contrato (deliberados)

Estos cambios rompen comportamiento anterior a propósito. Se actualizaron los
tests que lo fijaban:

| Antes | Ahora | Motivo |
|---|---|---|
| Duplicado → `200` con token | `429` sin token | Un rechazo no es un éxito (F2) |
| Fila `active` del portal nunca se purga | Caduca por antigüedad | F1/F2: no debe vivir para siempre |
| `purge_expired()` solo borraba `deleted` | Borra `deleted` y `active` caducadas | Coherencia de la retención |
| Texto «se borran al retirar» | Texto exacto + enlace a privacidad | Honestidad |

Tests actualizados: `test_integrations_seams.py::test_active_rows_are_purged_once_past_the_window`,
`test_portal_admin.py` (texto del portal, token no predecible, honestidad del
duplicado). Ninguno se relajó: cada uno se ajustó al comportamiento correcto y se
añadió la comprobación más fuerte que faltaba (fila única, sin token, sin rastro
del UID).

---

## 9. Limitaciones y tareas pendientes

1. **Identidad del responsable.** Sin `LIKES999_PRIVACY_CONTROLLER` y
   `LIKES999_PRIVACY_CONTACT`, la página lo declara y la beta pública queda
   bloqueada. Decisión del operador.
2. **Purga programada.** La purga es un endpoint administrativo; **no** hay
   planificador activo en esta misión. Mientras no se programe, el operador la
   ejecuta a mano. La página de privacidad lo dice.
3. **Copias de seguridad.** Una copia antigua puede contener datos ya borrados en
   la base viva. Se gestiona por retención de copias
   (`docs/BACKUP-POLICY.md`), no reescribiendo copias.
4. **Base de datos.** SQLite sigue siendo el motor del prototipo; la concurrencia
   distribuida y la retención a gran escala necesitan un motor adecuado.
5. **Prueba física en el Redmi 15C.** Sigue pendiente (sin dispositivo en el
   entorno). No bloquea esta corrección.
6. **Sin verificación legal.** La página no afirma cumplimiento GDPR/LGPD; la
   base jurídica y los plazos definitivos requieren asesoría.

---

## 10. Archivos producidos / tocados

| Archivo | Cambio |
|---|---|
| `backend/app/privacy.py` | **Nuevo.** Borrado en retirada y política de retención. |
| `backend/tests/test_m13_privacy_erasure.py` | **Nuevo.** 22 pruebas de regresión (F1, F2, F3, retención). |
| `backend/scripts/verify_m13_privacy.py` | **Nuevo.** Evidencia reproducible contra servidor real. |
| `backend/app/public_portal.py` | Rechazo sin fila ni token; retirada con borrado completo; purga delegada. |
| `backend/app/config.py` | `request_retention_days`, `observation_retention_days`, identidad del responsable. |
| `backend/app/views.py` | Página de privacidad, página de rechazo, enlaces, texto honesto. |
| `backend/app/main.py` | Ruta `/privacidad`, rechazo con estado honesto, purga por categorías. |
| `backend/tests/conftest.py` | Restaura los nuevos ajustes entre tests. |
| `backend/tests/test_portal_admin.py` | Tests ajustados al contrato corregido. |
| `backend/tests/test_integrations_seams.py` | Test de retención ajustado. |
| `docs/LIMITATIONS.md` | 11f marcado como corregido; nueva entrada 11g. |
| `docs/BACKUP-POLICY.md` | `like_requests`/`counter_observations` como datos personales con retención. |
| `docs/BETA-READINESS.md` | Página de privacidad y nuevo bloqueo (identidad del responsable, purga). |
| `.env.example` | Nuevas variables de retención y de identidad del responsable. |
| `docs/MISION-13-PRIVACIDAD-RETENCION.md` | **Nuevo.** Este informe. |
| `docs/SHA256SUMS.txt` | Regenerado. |

No se desplegó nada, no se hizo `push`, no se añadieron dependencias y no se
habilitó el envío real.

---

## 11. Recomendación

1. **Completar la identidad del responsable** (`LIKES999_PRIVACY_CONTROLLER`,
   `LIKES999_PRIVACY_CONTACT`) y revisar la página de privacidad. Es el bloqueo
   de privacidad que queda abierto.
2. **Programar la purga** (cron o temporizador del operador) y registrar su
   ejecución. Sin esto, la retención depende de una acción manual.
3. **Después**, retomar la prueba física en el Redmi 15C
   (`docs/ANDROID-TEST-CHECKLIST.md` + `run_test_server.sh`).
4. **No** habilitar el envío real: sigue bloqueado por diseño, sin proveedor
   autorizado.
