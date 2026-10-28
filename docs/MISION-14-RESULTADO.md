# Misión 14 — Purga programada, revisión de privacidad y preparación operativa

Estado: **completa**. Rama `master`, commit local (sin remoto, sin push).
Versión del backend: `0.4.0`.

Esta misión convierte la retención de la Misión 13 —que ya borraba bien— en algo
que un operador puede **ejecutar de forma fiable, previsualizar y comprobar**,
sin fingir una automatización que en este entorno no existe.

---

## 1. Qué se ha comprobado (con evidencia)

Todo lo que sigue se ha ejecutado contra bases **desechables** creadas en
`tempfile.mkdtemp()`. Ninguna prueba toca una base real o de producción.

| Comprobación | Método | Resultado |
| --- | --- | --- |
| `--dry-run` no cambia filas, esquema ni contenido | conteo + `sqlite_master` + SHA-256 del archivo, antes/después | sin cambios |
| Purga real: vencidos fuera, recientes dentro | sembrado sintético a 40 y 1 días | 2→1 en cada tabla |
| Retención `0` desactiva (no borra todo) | las tres variables a `0`, datos a 400 días | intacto |
| `--status` no toca la base ni inicia tareas | SHA-256 antes/después | sin cambios |
| Una sola purga activa a la vez | `flock` tomado por el padre + subproceso real | salida `2` |
| Carrera real de 6 procesos | `Popen` simultáneos | `[0, 0, 2, 2, 2, 2]` |
| El bloqueo se libera tras terminar | ejecución posterior | salida `0` |
| El bloqueo se libera tras un fallo | base corrupta → fallo → nueva ejecución | salida `0` |
| Fallo controlado: código y estado | base que no es SQLite | salida `1`, `ok:false` |
| El estado no contiene datos personales | búsqueda de `uid`/`ip`/`token`/SQL | ausentes |
| Permisos restrictivos de bloqueo y estado | `os.stat` | `0600` en ambos |

Evidencia reproducible (imprime todo lo anterior):

```bash
cd backend && python scripts/verify_m14_purge.py    # -> RESULTADO: OK
```

Regresiones automatizadas: `backend/tests/test_m14_purge_runner.py` (**23
pruebas**). Suite completa: **745 pasan** (antes 722).

---

## 2. Códigos de salida (contrato del runner)

| Código | Significado |
| --- | --- |
| `0` | Purga completada, o `--status` mostró un resultado |
| `1` | La purga falló (queda registrado el *tipo* de error, nunca el mensaje) |
| `2` | Ya hay una purga en curso (bloqueo tomado) |
| `3` | Uso incorrecto o la base no existe |

---

## 3. Qué se ha construido

### 3.1 Una sola fuente de verdad para el borrado

`app/privacy.py` sigue siendo el único sitio con el SQL de borrado. La Misión 14
solo añade a `purge_expired_data()` (y a cada regla) un parámetro `dry_run`:
cuando es `True`, cuenta los candidatos y **hace rollback**, sin escribir nada.
El informe devuelto lleva `dry_run` para que un consumidor nunca confunda una
previsualización con una purga real.

### 3.2 El runner `backend/scripts/run_purge.py`

- Aplica la política una vez y sale: **no es un servicio residente**.
- **Nunca** se ejecuta en el arranque de la aplicación.
- Bloqueo `flock` no bloqueante → como máximo una purga a la vez (código `2` para
  el resto). El kernel libera el bloqueo si el proceso muere: no hay bloqueos
  obsoletos.
- Archivo de estado **atómico** (`os.replace`) y con permisos `0600`, con solo
  conteos, tiempos, ventanas de retención y el tipo de error. Sin UID, IP, token
  ni contenido de filas.
- Opciones: `--dry-run`, `--status`, `--db`, `--lock`, `--status-file`.

### 3.3 Previsualización por API

El endpoint admin `POST /api/public/purge` acepta ahora `?dry_run=true`: cuenta
lo que se borraría y no borra nada. Sin el parámetro, se comporta como antes.

### 3.4 Plantillas de programación (opcionales)

En `deploy/scheduler/`: `README.md`, `cron.d-likes999-purge`,
`crontab-user-likes999-purge`, `likes999-purge.service`,
`likes999-purge.timer`. **No se instala ni habilita nada**; son plantillas para
que el operador las active en su propio host, con instrucciones de rutas, usuario,
logs, comprobación, desactivación y prueba segura.

---

## 4. Estado real de la automatización (sin exagerar)

Hay que distinguir tres cosas, y este informe no las mezcla:

1. **Purga manual:** disponible ya, con `python scripts/run_purge.py`. Es lo
   único que está activo **por defecto**.
2. **Programación opcional del operador:** las plantillas de `deploy/scheduler/`.
   Existen, están probadas como *texto*, pero **no están instaladas**.
3. **Automatización realmente activa en este entorno:** **ninguna.** En el
   entorno donde se construyó esta misión no hay planificador persistente
   (PID 1 es el agente; no hay `cron`, `systemd`, `at` ni `anacron`; `systemd`
   está `offline`). Por tanto **no se afirma** que la purga esté programada aquí.

La página pública `/privacidad` se ha ajustado para reflejar exactamente esto:
dice que el operador puede lanzar la purga a mano o programarla en su servidor, y
que el servicio **no afirma** que esa programación esté activa.

---

## 5. Retención: variables y significado de `0`

| Variable | Qué limita | Por defecto |
| --- | --- | --- |
| `LIKES999_PUBLIC_RETENTION_DAYS` | Fichas del portal (retiradas **y** activas caducadas) | 30 |
| `LIKES999_REQUEST_RETENTION_DAYS` | Registro interno de solicitudes (+ sus eventos de auditoría) | 30 |
| `LIKES999_OBSERVATION_RETENTION_DAYS` | Lecturas de contador | 30 |

`0` **desactiva** la regla correspondiente. No significa "borrar todo". Esto está
cubierto por una prueba dedicada (`test_zero_retention_disables_each_rule`) y por
el paso 3 de la evidencia.

---

## 6. Revisión de privacidad (`GET /privacidad`)

- La página es pública, no inventa identidad legal y muestra un **marcador
  explícito** mientras falten `LIKES999_PRIVACY_CONTROLLER` y
  `LIKES999_PRIVACY_CONTACT`.
- Mientras falten esos datos, la **beta pública queda bloqueada** (no se habilita
  aquí; ver `docs/BETA-READINESS.md`).
- El texto de retención se ha corregido para no prometer una automatización
  inexistente (ver §4). Una prueba nueva lo verifica
  (`test_privacy_page_does_not_claim_automation_is_active`).
- No se ha introducido ningún dato personal en la documentación ni en los
  ejemplos: todos los UID/IP son sintéticos.

---

## 7. Limitaciones y tareas pendientes

- **Sin planificador activo en este entorno.** El operador debe instalar y
  habilitar cron o un systemd timer donde sí exista. No se puede verificar aquí
  la ejecución periódica real.
- **SQLite de un solo host.** El bloqueo protege dentro de un host. Con varios
  hosts sobre el mismo archivo en red, el motor serializa la escritura, pero no
  se ha probado ese escenario.
- **`--status` lee un archivo local.** Si el planificador corre en otra máquina,
  el estado no es visible desde aquí.
- **La purga no borra lo que aún no ha vencido.** Es intencionado: la retención
  es un mínimo, no un borrado agresivo.

---

## 8. Archivos producidos / tocados

Nuevos:
- `backend/scripts/run_purge.py`
- `backend/scripts/verify_m14_purge.py`
- `backend/tests/test_m14_purge_runner.py`
- `deploy/scheduler/README.md`, `cron.d-likes999-purge`,
  `crontab-user-likes999-purge`, `likes999-purge.service`, `likes999-purge.timer`
- `docs/MISION-14-RESULTADO.md` (este informe)

Modificados:
- `backend/app/privacy.py` (parámetro `dry_run`, `PurgeReport.dry_run`)
- `backend/app/main.py` (`?dry_run` en `POST /api/public/purge`)
- `backend/app/views.py` (texto de retención de `/privacidad`)
- `docs/BETA-READINESS.md`, `docs/BACKUP-POLICY.md`, `docs/LIMITATIONS.md`
- `docs/SHA256SUMS.txt` (regenerado)

---

## 9. Recomendación

1. Antes de cualquier uso público, el operador **rellena** el responsable y el
   contacto (`LIKES999_PRIVACY_CONTROLLER`, `LIKES999_PRIVACY_CONTACT`); hasta
   entonces la beta pública sigue bloqueada.
2. Instala **una** de las plantillas de `deploy/scheduler/` en el host real y
   verifica con `--status` que el último resultado es `ok:true`.
3. Mantén el envío real de likes **desactivado**: esta misión no lo toca.
