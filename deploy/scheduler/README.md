# Plantillas de programación de la purga de retención (Misión 14)

Estas plantillas son **opcionales**. El proyecto no instala ni habilita ningún
planificador: la purga se ejecuta cuando el operador la lanza o cuando el
operador instala una de estas plantillas en **su propio host**.

> **Estado real de la automatización.** En el entorno de desarrollo donde se
> construyó esta misión **no hay ningún planificador persistente activo**
> (PID 1 es el agente; no hay `cron`, `systemd`, `at` ni `anacron`). Por eso no
> se puede afirmar que "la purga está automatizada" aquí. Lo que existe es:
> el runner (`backend/scripts/run_purge.py`), probado, y estas plantillas para
> que el operador las active donde sí tenga un planificador.

## Qué ejecuta

Siempre el mismo comando: `backend/scripts/run_purge.py`. No hay SQL en las
plantillas ni en el runner; ambas cosas llaman a la lógica centralizada
`app.privacy.purge_expired_data`.

```bash
cd /ruta/a/LIKES999/backend
/path/to/venv/bin/python scripts/run_purge.py
```

El runner:

- aplica la política de retención una sola vez y sale (no es un servicio);
- toma un bloqueo exclusivo (`flock`) para que **como máximo una instancia**
  purgue a la vez; las demás salen con código **2** sin tocar nada;
- escribe un archivo de estado **sin datos personales** (solo conteos, tiempos y
  el *tipo* de error) para poder comprobar el último resultado;
- **nunca** se ejecuta en el arranque de la aplicación.

## Códigos de salida

| Código | Significado | Qué hacer |
| --- | --- | --- |
| `0` | Purga completada (o `--status` mostró un resultado) | Nada; revisar el estado |
| `1` | La purga falló | Revisar el registro del servidor; reintentar |
| `2` | Ya hay una purga en curso | Normal; la otra ejecución la hará |
| `3` | Uso incorrecto o la base no existe | Revisar `LIKES999_DATABASE_URL` / `--db` |

## Antes de instalar

1. Decide **dónde** corre el backend y con **qué usuario**. No lo ejecutes como
   `root` si el backend corre como otro usuario: el archivo de base de datos debe
   ser accesible por ese usuario.
2. Fija las rutas reales: el intérprete del venv y el directorio del backend.
3. Ajusta la **retención** por entorno (ver `.env.example`):
   `LIKES999_PUBLIC_RETENTION_DAYS`, `LIKES999_REQUEST_RETENTION_DAYS`,
   `LIKES999_OBSERVATION_RETENTION_DAYS`. **`0` desactiva** la regla
   correspondiente; no significa "borrar todo".
4. Prueba primero en simulación: `python scripts/run_purge.py --dry-run`.

---

## Opción A — cron

Ver `deploy/scheduler/cron.d-likes999-purge` para el ejemplo de `/etc/cron.d/`,
y `deploy/scheduler/crontab-user-likes999-purge` para un `crontab -e` de usuario.

Puntos clave:

- Usa **rutas absolutas** y un usuario concreto (campo 6 en `/etc/cron.d/`).
- Registra la salida a un archivo de log del operador (nunca a la salida del
  portal). El runner ya no imprime datos personales.
- El bloqueo interno hace que un solapamiento (p. ej. una ejecución lenta) no
  cause daño: la segunda sale con código 2.

## Opción B — systemd timer

Ver `deploy/scheduler/likes999-purge.service` y
`deploy/scheduler/likes999-purge.timer`.

Puntos clave:

- `Type=oneshot` con `User=`/`Group=` concretos.
- `RandomizedDelaySec` reparte la carga si hay varias máquinas.
- `Persistent=true` recupera una ejecución perdida por un reinicio.
- El bloqueo interno sigue protegiendo frente a solapamientos.

---

## Comprobar el último resultado (sin datos personales)

```bash
cd /ruta/a/LIKES999/backend
/path/to/venv/bin/python scripts/run_purge.py --status
```

Muestra el contenido del archivo de estado: `last_run_utc`, `ok`, conteos por
categoría, ventanas de retención y, si falló, el tipo de error. **Nunca** muestra
UID, IP, tokens ni contenido de filas.

Con systemd, además:

```bash
systemctl status likes999-purge.timer     # ¿está programado?
systemctl list-timers likes999-purge.timer
journalctl -u likes999-purge.service -n 50
```

Con cron: revisa el log que hayas configurado y el archivo de estado.

## Si una ejecución falla

1. El runner sale con código **1** y escribe `"ok": false` y `"error": "<Tipo>"`.
2. Busca en el registro del servidor la línea `Fallo al purgar <categoria>`; ahí
   está el detalle técnico (sin datos personales).
3. Corrige la causa (permisos del archivo `.db`, espacio en disco, base
   bloqueada) y vuelve a lanzar el runner a mano.
4. La purga es **idempotente**: repetirla no borra nada que ya se borrara, así
   que reintentar es seguro.

## Cómo evitar que dos instancias hagan daño

El propio runner lo impide con un bloqueo `flock` no bloqueante. Aunque el
planificador lance dos copias (o haya dos hosts sobre el mismo archivo SQLite),
solo una purga; el resto termina con código 2. No hace falta coordinar nada más
para un despliegue de un solo host. Con SQLite compartido en red, además, el
motor serializa la escritura.

## Prueba segura con datos sintéticos

Nunca pruebes contra la base real. Crea una desechable:

```bash
cd /ruta/a/LIKES999/backend
# 1) Base desechable con datos de ejemplo (usa tu propio intérprete)
TMPDB="$(mktemp -d)/prueba.db"
LIKES999_DATABASE_URL="sqlite:///$TMPDB" /path/to/venv/bin/python -c "from app import db; db.init_db()"

# 2) Previsualiza sin borrar nada
/path/to/venv/bin/python scripts/run_purge.py --db "$TMPDB" --dry-run

# 3) Ejecuta de verdad sobre la base desechable
/path/to/venv/bin/python scripts/run_purge.py --db "$TMPDB"

# 4) Borra la base de prueba
rm -rf "$(dirname "$TMPDB")"
```

El proyecto trae una evidencia reproducible que hace exactamente esto (más
concurrencia, fallo controlado y semántica del `0`):

```bash
/path/to/venv/bin/python scripts/verify_m14_purge.py
```

## Desactivar de forma reversible

- **cron:** elimina la línea de `crontab -e`, o borra
  `/etc/cron.d/likes999-purge`.
- **systemd:**
  ```bash
  sudo systemctl disable --now likes999-purge.timer
  sudo rm /etc/systemd/system/likes999-purge.{service,timer}
  sudo systemctl daemon-reload
  ```
- **Sin planificador:** simplemente no instales nada. La purga sigue disponible
  a mano.

Desactivar la programación **no** borra datos ni altera la política: solo deja de
lanzar la tarea automáticamente.
