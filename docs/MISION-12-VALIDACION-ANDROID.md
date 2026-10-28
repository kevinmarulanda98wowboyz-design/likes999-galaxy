# Misión 12 — Validación operativa de LIKES 999 GALAXY desde Android

**Fecha:** 2026-10-28
**Commit de partida:** `41ee6556d8fd31e38a78f816dfbfc74f6b817f1f` (`master`, árbol limpio)
**Alcance:** determinar *cómo* un teléfono Android alcanza el portal en un
entorno de prueba local, ejecutar esa validación de forma reproducible y
registrar con evidencia lo que aparezca por el camino.

**Fuera de alcance (a propósito):** despliegue público, envío real de likes,
proveedores externos, bot de WhatsApp, cambios de comportamiento en el borrado
de datos.

> Regla de honestidad: solo se reporta lo que se observó ejecutando comandos.
> Lo que exige un teléfono físico se marca como **pendiente** y no se presenta
> como verificado. Un `HTTP 200` no se interpreta como prueba de entrega.

---

## 1. Qué se ha comprobado en esta misión

| # | Comprobación | Resultado |
|---|---|---|
| 1 | Estado del repositorio (HEAD, rama, árbol, historial) | `41ee655`, `master`, limpio |
| 2 | Suite completa, smoke, E2E, ensayo de beta, bandit | 700 pasan · OK · 27/0 · 39/0 · 0 hallazgos |
| 3 | ¿El host de vista previa del entorno sirve para probar desde Android? | **No** — es público y sin autenticación (§3) |
| 4 | Método de prueba viable y seguro | **Sí** — lanzador en red local (§4) |
| 5 | Flujo del participante contra el servidor de prueba | OK: consentimiento, token, aislamiento, consulta, retirada |
| 6 | Retirada de consentimiento: ¿borra todos los datos? | **No del todo** — hallazgo F1 (§6.1) |
| 7 | Envío duplicado: ¿qué se guarda? | **Fila activa con UID e IP** — hallazgo F2 (§6.2) |
| 8 | ¿Existe página de privacidad y datos de contacto? | **No** — hallazgo F3 (§6.3) |
| 9 | Prueba en teléfono físico | **Pendiente** — no hay dispositivo en este entorno |

---

## 2. Estado inicial (antes de tocar nada)

| Dato | Valor observado |
|---|---|
| HEAD | `41ee6556d8fd31e38a78f816dfbfc74f6b817f1f` |
| Rama | `master` |
| Árbol | limpio (0 cambios) |
| Remoto | ninguno |
| Últimos commits | `41ee655` → `a00aaea` → `9d9ff5c` (Misión 11) |

Coincide con el estado esperado. No hubo diferencias que obligaran a detenerse.

### Controles ejecutados (línea base)

```text
pytest -q                        700 passed  (1 warning de deprecación)
scripts/smoke.sh                 SMOKE OK
scripts/e2e_validate.py          27 ok / 0 fail
scripts/beta_rehearsal.py        39 ok / 0 fail
scripts/bandit_gate.py           0 hallazgos
```

Ningún control cambió de estado respecto a la Misión 11.

---

## 3. ¿Sirve el host de vista previa del entorno? — **No**

El entorno ofrece dos hosts de trabajo (`work-1` → puerto 12000, `work-2` →
puerto 12001). Antes de usarlos para la prueba desde el teléfono comprobé si
están protegidos.

**Método.** Levanté un servidor estático en el puerto 12000 con un contenido
único y aleatorio, y pedí ese contenido **desde un servicio externo de lectura
web** (no desde la propia máquina):

```text
Token aleatorio: b1ae7db746094a267e8ec91b
Contenido servido: "UNIQUE-b1ae7db746094a267e8ec91b"
Lectura externa (r.jina.ai):  http=200  →  "UNIQUE-b1ae7db746094a267e8ec91b"
```

**Conclusión.** El host es alcanzable **desde Internet sin autenticación**: no
hay login, token ni filtro. Cualquier persona con la URL podría abrir el portal
y, con él, el panel de administración. Además:

- La sonda solo responde si el servidor enlaza en `0.0.0.0`; con `127.0.0.1`
  el host devuelve `502`.
- El propio *runtime* no ofrece ningún túnel o proxy privado (revisé las rutas
  de su API: no existe endpoint de *preview*, *tunnel* ni *share*).

**Decisión.** El host público del entorno **queda descartado** para la prueba.
Exponer el portal (con su panel admin y sus datos) a Internet abierta violaría
las reglas de seguridad de la misión y las de la propia checklist Android.

---

## 4. Método de prueba viable y seguro: backend en red local

La vía correcta —y la que ya describía `docs/ANDROID-TEST-CHECKLIST.md`— es
levantar el backend **en un equipo de la misma red Wi-Fi que el teléfono**, sin
salir a Internet. Para que eso sea reproducible y no dependa de recordar ocho
variables de entorno, añadí un lanzador:

**`backend/scripts/run_test_server.sh`**

Qué garantiza:

- **Genera secretos aleatorios de un solo uso** (pepper, secreto de sesión y
  clave de admin) en cada arranque. No se guardan en ningún archivo.
- **Usa una base SQLite desechable** en `/tmp` y la borra al arrancar.
- **Fuerza `LIKES999_DRY_RUN=true` y el proveedor `simulado`**: no se puede
  enviar un like real desde este servidor.
- **Muestra la URL exacta** para escribir en el teléfono, detectando la IP de la
  red local. Si se enlaza solo a loopback, lo dice en vez de mostrar una IP
  inalcanzable (evita un dato engañoso).
- **No contiene ningún secreto incrustado.**

Uso:

```bash
cd backend
bash scripts/run_test_server.sh            # puerto 8000, toda la LAN
bash scripts/run_test_server.sh 8080       # otro puerto
LIKES999_TEST_BIND=127.0.0.1 bash scripts/run_test_server.sh   # solo local
```

Salida (ejemplo real de esta sesión):

```text
==============================================================
 LIKES 999 - SERVIDOR DE PRUEBA (modo simulacion)
==============================================================
 Envio real:        DESACTIVADO (dry-run, proveedor simulado)
 Base de datos:     /tmp/likes999-prueba.db (desechable; borrala al terminar)
 Escuchando en:     0.0.0.0:8000
--------------------------------------------------------------
 Usuario del panel: admin
 Clave del panel:   <aleatoria, se muestra solo aqui>
--------------------------------------------------------------
 Abre esta direccion en el telefono (misma red Wi-Fi):
   http://10.2.51.4:8000/
--------------------------------------------------------------
```

**Advertencia incluida en el propio script:** mientras escucha en `0.0.0.0`,
cualquier dispositivo de la misma Wi-Fi puede abrir el portal. Debe usarse en
una red de confianza y detenerse al terminar.

---

## 5. Validación del flujo del participante (servidor de prueba real)

Servidor real `uvicorn` con base desechable, peticiones HTTP reales, UID
sintéticos. Nada simulado salvo el proveedor (que es el `simulado` por diseño).

| Paso | Acción | Resultado observado |
|---|---|---|
| 1 | `POST /portal/solicitud` sin consentimiento | `400` — pide el consentimiento |
| 2 | `POST /portal/solicitud` con consentimiento (UID `910000001`, BR) | `200` — token de 43 caracteres |
| 3 | Repetir el mismo envío (duplicado) | `200` — "Tu solicitud no fue aceptada" + "Espera 900 segundos" |
| 4 | `POST /portal/consulta` con el token propio | `200` — muestra el UID propio, estado `no_disponible` |
| 5 | Registrar un segundo participante (UID `910000002`) | `200` — token distinto |
| 6 | Consultar con el token de A: ¿aparece el UID de B? | **No**: 1 aparición de A, **0** de B |
| 7 | Usar el UID ajeno como si fuera token | `404` — "No se encontró ninguna solicitud" |
| 8 | ¿La respuesta afirma una entrega? | **No**: 0 apariciones de "entrega confirmada" |
| 9 | `POST /portal/retirar` con el token propio | `200` — "Consentimiento retirado. Tus datos han sido borrados." |
| 10 | Volver a consultar con el token retirado | `404` |
| 11 | ¿Estado en la base tras la retirada? | Fila del portal vaciada… **pero ver §6.1** |

Rutas verificadas: `/`, `/portal`, `/portal/consulta`, `/admin/login`,
`/health` → todas `200`. `health` informa `dry_run: true`, `provider: simulated`.

**Lo que esto demuestra:** el aislamiento entre participantes, el
consentimiento estricto, la honestidad de estados y el corte del token tras la
retirada funcionan en un servidor real. **Lo que no demuestra:** ninguna
entrega de likes (no hay proveedor autorizado; sigue `no_disponible`).

---

## 6. Hallazgos de privacidad y honestidad

Los tres se descubrieron al validar el flujo. Se documentan con su reproducción
exacta; **no se ha cambiado el comportamiento de borrado en esta misión** (fuera
de alcance). Se recomienda abordarlos en la siguiente.

### 6.1 F1 — La retirada no borra el registro de auditoría `like_requests`

**Qué promete el sistema.** El portal dice al participante: *"Tus datos se
borrarán"* (`app/views.py`). El informe de la Misión 9 y `BETA-READINESS.md`
afirman "retirada con borrado real".

**Qué ocurre de verdad.** La retirada vacía la fila del portal
(`public_submissions`), pero **no toca la tabla `like_requests`**, que conserva
el UID y la IP del intento. Y **no existe ninguna purga** para esa tabla.

Reproducción mínima (una sola solicitud, UID sintético `930000001`):

```text
PASO 2 (antes de retirar):
  public_submissions: 1 fila
  like_requests     : 1 fila
  like_requests.uid/ip: [('930000001', '127.0.0.1')]

PASO 3: retirar con el token  → 200

PASO 4 (después de retirar):
  public_submissions: [('', 'deleted', '')]        ← vaciada, correcto
  like_requests.uid/ip: [('930000001', '127.0.0.1')]  ← sigue ahí
```

**Verificación en código.** `public_portal.withdraw()` vacía la fila del portal.
`purge_expired()` solo borra `PublicSubmission`. Una búsqueda de purga o
anonimización de `LikeRequest` en `backend/app` no devuelve nada.

**Impacto.** El UID (identificador público de jugador) y la IP del intento
sobreviven indefinidamente a una retirada de consentimiento. Es una brecha de
privacidad (GDPR/LGPD) y una discrepancia entre lo que el portal promete y lo
que hace. La propia `docs/BACKUP-POLICY.md` ya advierte que `like_requests`
"puede incluir UID", pero no hay política de retención para esa tabla.

**Matiz de honestidad.** La propia documentación del proyecto se contradice
sobre si el UID es dato personal: `docs/BACKUP-POLICY.md` marca la fila del
portal como "**Datos personales**: UID e IP son identificables" (y de
`like_requests` dice que "puede incluir UID"), mientras que
`docs/GALAXY-CORE-ARCHITECTURE.md` dice del UID "Ninguno (UID es público)". El
núcleo defendible de F1 **no depende de esa disputa**: la **IP** es dato
personal y sobrevive a la retirada, y el texto que ve el participante afirma que
"el registro residual de auditoría se purga pasado el plazo de retención"
cuando, para `like_requests`, no existe tal purga.

**Gravedad estimada.** Media-alta (privacidad + honestidad).

### 6.2 F2 — Un envío duplicado crea una fila activa con UID e IP

**Qué ocurre.** Cuando alguien repite la solicitud del mismo UID+región, el
rechazo (`duplicado_en_espera`) **crea una segunda fila** en
`public_submissions`, en estado `active`, que conserva UID, región e IP, y
**emite un token nuevo**.

Reproducción:

```text
1) primera solicitud UID 920000001        → 200, token_A = iJDolTvqNOP0...
2) duplicado (mismo UID)                  → 200, token_B = OSpjjaTKWM6f... (distinto)

filas ANTES de retirar:
  (1, '920000001', 'active', 'no_disponible', '127.0.0.1')
  (2, '920000001', 'active', 'rechazada',     '127.0.0.1')

4) retirar SOLO el token A                → 200
filas TRAS retirar A:
  (1, '',          'deleted', 'no_disponible', '')        ← vaciada
  (2, '920000001', 'active',  'rechazada',     '127.0.0.1')  ← intacta

5) consultar con token B                  → 200, sigue mostrando 920000001
```

**Impacto.** Como la purga solo borra filas `state='deleted'`, esta fila
`active` con UID+IP **nunca se purga**. Se acumula una fila por cada intento
duplicado. Combinado con F1, el efecto es el mismo: UID e IP persisten sin
límite.

**Gravedad estimada.** Media (privacidad + acumulación).

### 6.3 F3 — No hay página de privacidad ni datos de contacto

El portal informa de qué datos guarda y de la retención, pero **no existe**
página de privacidad ni un contacto o responsable del tratamiento. Para una
prueba con personas reales (y más aún con menores, público habitual de Free
Fire) esto es un requisito habitual de GDPR/LGPD.

**Gravedad estimada.** Media (cumplimiento / transparencia).

### 6.4 Causa raíz común de F1 y F2

La política de retención solo alcanza a `public_submissions` con
`state='deleted'`. Todo lo demás que contiene UID+IP —la tabla `like_requests`
completa y las filas no retiradas del portal— queda fuera. Es un único defecto
de diseño de la retención con dos manifestaciones.

---

## 7. Qué queda pendiente (no ejecutado aquí)

1. **Prueba en el Redmi 15C real.** No hay dispositivo conectado a este
   entorno. Los pasos están en `docs/ANDROID-TEST-CHECKLIST.md`; ahora pueden
   apoyarse en `run_test_server.sh`.
2. **Decisión sobre F1/F2/F3.** No se ha modificado el comportamiento de
   borrado (fuera de alcance de esta misión). Recomendación en §8.
3. **APK.** Existe `dist/app-debug.apk` (build de depuración, Misión previa).
   Su URL por defecto es `http://10.0.2.2:8000` (loopback del emulador) y **es
   editable en la propia app**, así que sirve para apuntar al servidor de la
   LAN. No se ha recompilado en esta misión.

---

## 8. Recomendación técnica

1. **Corregir la retención (F1+F2) como una sola tarea.** Extender la política
   para que (a) al retirar el consentimiento se anonimicen también las filas de
   `like_requests` ligadas a esa solicitud (o se les aplique la misma ventana de
   retención), y (b) las filas del portal no retiradas caduquen por antigüedad,
   no solo las `deleted`. Añadir pruebas que cuenten filas en ambas tablas.
2. **Añadir una página de privacidad con contacto (F3)** antes de invitar a
   personas reales.
3. **No exponer el portal a Internet.** El host de vista previa del entorno es
   público; usar siempre red local (o un túnel autenticado bajo control propio).
4. **Después**, ejecutar la prueba física en el Redmi 15C con
   `run_test_server.sh` y cerrar el bloqueo de `BETA-READINESS.md`.

---

## 9. Archivos producidos / tocados en esta misión

| Archivo | Cambio |
|---|---|
| `backend/scripts/run_test_server.sh` | **Nuevo.** Lanzador de prueba seguro (red local, secretos efímeros, dry-run). |
| `docs/MISION-12-VALIDACION-ANDROID.md` | **Nuevo.** Este informe. |
| `docs/LIMITATIONS.md` | Entrada 11f con los hallazgos F1/F2/F3. |
| `docs/ANDROID-TEST-CHECKLIST.md` | Nota que apunta al lanzador. |

No se modificó código de la aplicación, no se añadieron dependencias, no se
desplegó nada y no se hizo `push`.
