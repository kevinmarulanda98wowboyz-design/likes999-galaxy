# MISIÓN 9 — Auditoría final de estabilidad y preparación de beta privada

Fecha: 2026-10-28
Alcance: revisión independiente de LIKES 999 GALAXY tras la Misión 8. Sin
funciones nuevas, sin despliegue, sin push, sin WhatsApp, sin proveedores
externos y con el envío real bloqueado.

---

## 0. Resumen para quien decide

**Decisión: beta privada todavía bloqueada.** El sistema es estable, seguro en
lo esencial y reproducible, pero no está listo para invitar voluntarios. Falta
una prueba en un teléfono Android real y cerrar dos dependencias operativas
(verificación del resultado de likes y política de respaldos). Nada de esto es
un fallo de código: son comprobaciones que aún no se han podido hacer en este
entorno.

Durante la auditoría se encontraron y corrigieron dos problemas reales de
privacidad y recuperación (H-M9-1 y H-M9-2). Ambos están cubiertos por pruebas.

| Área | Estado |
| --- | --- |
| Estabilidad (suite, smoke, E2E, ensayo) | Verde |
| Privacidad del portal (UID no revela token) | Verde |
| Respaldo y restauración | Verde (corregido en esta misión) |
| Envío real bloqueado (fail-closed) | Verde |
| Prueba en dispositivo Android físico | **Pendiente (sin JDK/SDK/adb)** |
| Verificación de likes antes/después | **Pendiente (sin proveedor autorizado)** |

---

## 1. Estado del repositorio (Fase 1)

### 1.1 Commit y rama

- Commit inicial de la misión: `932ac57` (Misión 8).
- Commit final: el HEAD de `master` al cierre de la misión (el commit que
  introduce este informe). Se lee con `git log -1 --format=%H`.
- Rama: `master`. Sin remotos configurados (`git remote -v` vacío).
- Árbol limpio al inicio (`git status --porcelain` = 0 líneas).
- `932ac57` presente en el historial: confirmado.

```
$ git rev-parse HEAD
932ac579eab904d986f66ae1a9c033e011e9eccf
$ git branch --show-current
master
$ git log --oneline | grep -c 932ac57
1
```

### 1.2 Diff de la Misión 8

```
$ git diff --name-status 18fb63a 932ac57
M  backend/app/views.py
A  backend/scripts/backup_db.py
A  backend/scripts/beta_rehearsal.py
A  backend/tests/test_m8_beta.py
M  backend/tests/test_portal_admin.py
M  docs/LIMITATIONS.md
A  docs/MISION-8-BETA-PRIVADA.md
M  docs/SHA256SUMS.txt
M  scripts/hash-artifacts.sh
```

El cambio en `backend/app/views.py` es **solo texto** (explica el propósito del
registro y para qué se guarda cada dato). No cambia comportamiento.

### 1.3 Verificación de integridad de los artefactos

```
$ sha256sum -c docs/SHA256SUMS.txt
172 líneas "OK"; 0 discrepancias.
```

### 1.4 Pruebas ejecutadas (comandos exactos y resultados reales)

| Prueba | Comando | Resultado |
| --- | --- | --- |
| Suite completa | `python -m pytest -p no:warnings` | **680 passed** (antes de cambios de M9) |
| Smoke | `bash backend/scripts/smoke.sh` | `SMOKE OK` |
| E2E | `python scripts/e2e_validate.py` | `27 ok, 0 fallos` |
| Ensayo de beta | `python scripts/beta_rehearsal.py` | `39 ok, 0 fallos` |
| Bandit | `python scripts/bandit_gate.py` | `OK: sin hallazgos medio/alto` |
| Auditoría móvil | `python scripts/mobile_audit.py http://127.0.0.1:18802` | `SIN DESBORDAMIENTO` |
| Suite tras cambios M9 | `python -m pytest -p no:warnings` | **688 passed** |

Dependencias: `sqlite3` (stdlib), `urllib` (stdlib), `httpx`, `bandit`,
Chromium headless para la auditoría móvil. El binario `sqlite3` de línea de
comandos no está instalado; se usó la API de Python.

---

## 2. Respaldo y restauración (Fase 2)

### 2.1 Revisión de `backend/scripts/backup_db.py`

- Rutas: `--db` (o `LIKES999_DATABASE_URL`), `--out` (por defecto `./backups`).
- Integridad: `PRAGMA integrity_check` + comprobación de tablas esperadas
  (`api_clients, audit_events, counter_observations, followers, like_requests,
  public_submissions`).
- Manejo de errores: fuente ausente, archivo corrupto y tablas faltantes se
  rechazan sin excepción no controlada.
- Copia en caliente con `sqlite3.Connection.backup` (no `cp`), correcto bajo
  escritura concurrente.

### 2.2 Hallazgos y correcciones

**H-M9-1 (gravedad media, CORREGIDO).** El respaldo se creaba con permisos
`-rw-r--r--` (644) y el directorio `drwxr-xr-x` (755). El archivo contiene UIDs
e IPs (datos personales). Cualquier usuario local podía leerlos.

Antes:
```
-rw-r--r-- 1 openhands openhands 143360 ... likes999-20261028-020018.db
drwxr-xr-x 2 openhands openhands   4096 ... /tmp/m9_bk
```

Corrección: el archivo se crea con `os.open(..., 0o600)` antes de abrirlo con
SQLite (nunca es legible en un instante intermedio) y el directorio con
`mode=0o700`. Después:
```
-rw------- 1 openhands openhands 143360 ... likes999-20261028-020210.db
drwx------ 2 openhands openhands   4096 ... /tmp/m9_bk2
```

**H-M9-2 (gravedad media, CORREGIDO).** No existía un procedimiento
reproducible de restauración a una base separada. La única instrucción era
"copia el respaldo sobre la base actual", que puede destruir la base viva si el
respaldo es defectuoso.

Corrección: nueva función `restore()` y CLI `--restore <respaldo> --dest <ruta>`.
Regla de seguridad: **nunca sobrescribe un destino existente**; rechaza
respaldos que no verifican; verifica el archivo escrito, no solo el origen.

### 2.3 Prueba de respaldo y restauración (datos sintéticos)

Con una base de datos desechable (`/tmp/m9_live.db`), UID sintéticos
(`920000002`, `930000003`):

```
$ python scripts/backup_db.py --out /tmp/m9_bk2
Respaldo verificado: integridad correcta y tablas presentes.

$ python scripts/backup_db.py --restore <respaldo> --dest /tmp/m9_restore/likes999.db
Restauracion completada: /tmp/m9_restore/likes999.db
  integrity_check: ok
```

**Restauración fallida no destruye la base original.** Intento de restaurar
sobre la base viva:

```
$ python scripts/backup_db.py --restore <respaldo> --dest /tmp/m9_live.db
El destino ya existe y NO se sobrescribe: /tmp/m9_live.db
```
Hash de la base viva antes y después: `35da050b271a36ac...` → idéntico. Intacta.

Respaldo corrupto:
```
$ python scripts/backup_db.py --restore /tmp/m9_bad.db --dest /tmp/m9_restore2/x.db
El respaldo no es valido (integrity=archivo no valido: file is not a database...).
No se restaura nada.
```
El destino no se creó.

### 2.4 Datos personales y secretos en copias y registros

Contenido real de `public_submissions` en un respaldo: `uid`, `declared_region`,
`client_ip` (datos personales), `token_hash`. **No hay tokens en claro ni
contraseñas.** `token_hash` es SHA-256 de un token de 32 bytes de entropía
(no reversible). `api_clients.key_hash` es un HMAC con *pepper* del servidor
(no reversible sin el pepper). `audit_events` no contiene UID ni IP.

Conclusión: un respaldo **sí contiene datos personales** y debe tratarse como
material sensible (permisos 600, ubicación cifrada). No contiene secretos
reutilizables.

No se programaron tareas automáticas ni se borraron copias en esta misión.

---

## 3. Seguridad del portal (Fase 3)

Pruebas en vivo contra `uvicorn` real (`127.0.0.1:18802`), UID sintéticos, sin
credenciales de Free Fire.

| Comprobación | Método | Resultado |
| --- | --- | --- |
| Registro sin consentimiento | `POST /portal/solicitud` | **400** (rechazado) |
| Registro con consentimiento | `POST /portal/solicitud` | 200 + token |
| Consulta por UID | `POST /portal/consulta` con `uid=` | **404** (no existe esa vía) |
| UID usado como token | `POST /portal/consulta` `token=<UID>` | **404** |
| GET con `?uid=` / `?token=` | `GET /portal/consulta` | Ignorado; el formulario no muestra datos |
| Fuerza bruta de tokens | 20 tokens aleatorios | **20/20 → 404** |
| Control positivo (token propio) | `POST /portal/consulta` | 200; muestra solo su propio UID |
| Aislamiento entre participantes | token A | Ve su UID; **no** ve el UID de B |
| Retirada de consentimiento | `POST /portal/retirar` | 200; luego consulta → **404** |
| Borrado real de datos | inspección de BD | `uid=''`, `region=''`, `ip=''`, `state=deleted` |
| Límite de lectura | 65 consultas | 404 hasta el umbral, luego **429** |
| CSRF en el panel | `POST /admin/logout` sin token válido | **403** |
| Sesión manipulada | cookie inválida | **401** |
| Panel sin sesión | `GET /admin` | **401** |

**La pregunta clave de la misión:** conocer el UID de otra persona **no**
permite consultar su solicitud ni obtener su token. El token solo se acepta por
POST (cuerpo), nunca por URL; el lookup es exclusivamente por `token_hash`.

### 3.1 Observación de privacidad en registros (H-M9-3, informativo)

El *access log* de uvicorn registra la URL completa. Ninguna ruta de la
aplicación coloca el UID o el token en la URL: todas usan POST con cuerpo. Los
únicos `?uid=` que aparecieron en el log durante esta auditoría fueron los que
este auditor envió a propósito para probar que se ignoran.

Recomendación (no aplicada, no urgente): si en el futuro se ejecuta uvicorn con
logs en un destino compartido, conviene silenciar el access log o filtrar la
query string, como defensa en profundidad.

---

## 4. Preparación para Android (Fase 4)

### 4.1 Cómo ejecutar el portal hoy (sin alojamiento público)

No hay alojamiento público y no debe asumirse que exista. Procedimiento de
prueba local:

```
cd backend
LIKES999_DRY_RUN=true \
LIKES999_API_KEY_PEPPER=<valor-de-prueba> \
LIKES999_SESSION_SECRET=<valor-de-prueba-32+> \
LIKES999_ADMIN_USERNAME=admin \
LIKES999_ADMIN_PASSWORD=<clave-de-prueba> \
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

El APK apunta por defecto a `http://10.0.2.2:8000` (el host visto desde el
emulador Android). Para un teléfono físico en la misma red Wi-Fi, se recompila
con `DEFAULT_API_BASE_URL` apuntando a la IP local del ordenador.

### 4.2 Diseño adaptable y flujo de registro en móvil

`scripts/mobile_audit.py` (Chromium headless) sobre el servidor en vivo:

- `/portal` a 360/390/400 px: `scrollWidth == viewport` → **sin desbordamiento**.
- `/portal/consulta` a 360/390/400 px: sin desbordamiento.
- `/admin/login`: sin desbordamiento.
- Páginas de panel autenticadas: renderizan HTML real; sin desbordamiento.

Observación menor (H-M9-4, informativo): las páginas del panel no declaran
`<meta name="viewport">`, por lo que el navegador usa un viewport por defecto de
980 px. No hay desbordamiento, pero en pantallas estrechas el panel puede verse
reducido. No afecta al flujo de registro del participante.

Enlaces de navegación de 18 px de alto: por debajo del objetivo táctil
recomendado (44 px). Es una mejora de usabilidad, no un bloqueo.

### 4.3 Dispositivo físico: **pendiente, no simulado**

Este entorno **no** tiene JDK, Android SDK ni `adb`:

```
$ which java    → (nada)
$ which adb     → (nada)
$ ls /home/openhands/Android → (no existe)
```

Por tanto **no** se ha compilado ni instalado el APK en un dispositivo real, y
**no se simula** esa prueba. Existe un APK de depuración previo
(`android/app/build/outputs/apk/debug/app-debug.apk`, del 2026-10-27) que no se
ha recompilado en esta misión. Comprobado: no contiene cadenas de secretos
(`pepper`, `session_secret`) y el campo visual "contraseña" de la app es para la
**clave de API propia** (`k999_...`), no para la contraseña de Free Fire.

### 4.4 Instrucciones seguras para que el operador pruebe desde su teléfono

1. En el ordenador, arranca el portal como en §4.1, pero con `--host 0.0.0.0`.
2. Averigua la IP local del ordenador (`ip addr` / `ifconfig`).
3. Recompila el APK con `DEFAULT_API_BASE_URL="http://<IP-local>:8000"`.
4. Instala el APK en el teléfono (`adb install app-debug.apk`).
5. Únete a la misma red Wi-Fi. Usa **solo datos de prueba**.
6. Usa el entorno de **prueba**, no una cuenta real: el envío real está
   desactivado y no se enviará nada.
7. Al terminar, detén el servidor y borra la base de datos de prueba.

---

## 5. Criterios para autorizar una beta privada (Fase 5)

### 5.1 Verificaciones aprobadas

- [x] Suite completa verde (688 pruebas).
- [x] Smoke, E2E (27 ok) y ensayo de beta (39 ok) verdes.
- [x] Bandit sin hallazgos medio/alto.
- [x] Auditoría móvil sin desbordamiento.
- [x] Consentimiento obligatorio y retirada con borrado real.
- [x] Aislamiento entre participantes verificado en vivo.
- [x] El UID no permite consultar ni obtener el token de otra persona.
- [x] Límites de lectura y de escritura activos (429).
- [x] CSRF y sesiones del panel verificados (403/401).
- [x] Envío real **fail-closed**: único proveedor `simulated`
      (`performs_real_side_effects=False`); `has_authorized_provider=False`.
- [x] Respaldo y restauración reproducibles; una restauración fallida no
      destruye la base original.
- [x] Sin contraseñas de Free Fire en el código, el APK ni la base de datos.

### 5.2 Pendiente antes de invitar voluntarios

1. **Prueba en un teléfono Android físico.** Requiere JDK + SDK + `adb`.
   No se ha hecho y no se simula.
2. **Verificación del resultado de likes.** Sin proveedor autorizado no se puede
   comprobar un contador antes/después. Toda cifra seguirá siendo "no
   confirmada".
3. **Política de respaldos.** El procedimiento existe; falta decidir frecuencia,
   retención y ubicación cifrada.
4. **Datos sintéticos primero.** La primera ronda debe usar exclusivamente UIDs
   de prueba; ninguna cifra se presentará como entrega confirmada.

### 5.3 Datos que deben usarse primero

UID sintéticos (por ejemplo, `9100000xx`), regiones declaradas BR/SAC/US/NA como
etiquetas de prueba, y ninguna cuenta real de Free Fire. El sistema debe
mostrar siempre el estado real: hoy, `no_disponible` / `simulado`.

---

## 6. Hallazgos clasificados por gravedad

| ID | Gravedad | Descripción | Estado |
| --- | --- | --- | --- |
| H-M9-1 | Media | Respaldo y directorio legibles por todos (644/755) con datos personales dentro | **Corregido** (600/700 + pruebas) |
| H-M9-2 | Media | Sin procedimiento reproducible de restauración; el único consejo podía destruir la base viva | **Corregido** (`--restore`, nunca sobrescribe + 7 pruebas) |
| H-M9-3 | Informativa | El access log de uvicorn registra la URL completa | Documentado; sin cambios (ninguna ruta pone UID/token en la URL) |
| H-M9-4 | Informativa | Panel sin `<meta viewport>` (980 px) y enlaces de 18 px | Documentado; no bloquea |

No se encontraron vulnerabilidades de gravedad alta.

### 6.1 Observaciones del entorno (no son hallazgos del proyecto)

- Este entorno tiene **dos procesos `uvicorn` residuales** de misiones
  anteriores (puertos 18091 y 18801), arrancados antes de esta auditoría. No los
  inició esta misión y **no se han terminado** para no interferir con trabajo
  previo. Se recomienda al operador detenerlos.
- No hay JDK, Android SDK ni `adb`, por lo que la compilación e instalación del
  APK en un dispositivo físico no se han podido hacer aquí.

---

## 7. Riesgos que continúan abiertos

1. Sin proveedor autorizado: el sistema gestiona, pero no entrega.
2. Verificación de likes no confirmable hoy.
3. Prueba física Android pendiente en este entorno.
4. SQLite serializa escrituras; adecuado para beta pequeña, no para público.
5. Límites por IP en memoria del proceso (se reinician con el proceso; con
   varios procesos no se comparten).
6. Sin 2FA en el panel ni firma de *release* del APK.
7. Sin transporte de WhatsApp ni anuncios (fuera de alcance de esta misión).

---

## 8. Archivos modificados en esta misión

| Archivo | Cambio |
| --- | --- |
| `backend/scripts/backup_db.py` | Permisos 600/700; nueva `restore()`; CLI `--restore/--dest` |
| `backend/tests/test_m8_beta.py` | +8 pruebas (permisos de respaldo; restauración segura) |
| `docs/MISION-9-AUDITORIA.md` | Este informe (nuevo) |

---

## 9. Recomendación técnica sobre el siguiente paso

1. **No autorizar todavía la beta privada.** Está muy cerca, pero faltan la
   prueba en teléfono físico y la decisión sobre la política de respaldos.
2. **Preparar el entorno Android** (JDK + SDK + `adb`) y compilar/instalar el
   APK en un dispositivo de prueba, siguiendo §4.4. Es el bloqueo principal y no
   depende de terceros.
3. **Hacer una primera ronda con datos 100% sintéticos** y con el envío real
   desactivado, para validar el flujo extremo a extremo desde el teléfono.
4. **Mantener `dispatch_allowed` fail-closed y `simulated` como único
   proveedor** hasta que exista autorización escrita de un proveedor.
5. No iniciar la Misión 10 sin instrucción del operador.
