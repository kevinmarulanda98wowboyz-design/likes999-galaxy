# MISIÓN 23 — Configuración de despliegue para Blitz Cloud (solo preparación)

Referencia: commit publicado `07105b031f39864ac35f7e5e2ae19b0bdbfd545d`.
**No se ha desplegado, no se ha tocado GitHub, no se ha comprado ningún plan.**
Envío real de likes sigue desactivado (`LIKES999_DRY_RUN=true`, proveedor
`simulated`).

Fuentes revisadas (todas en ese commit):

* `backend/app/config.py` — definición de `Settings`.
* `backend/app/main.py` — `@app.on_event("startup")` y `_startup()`.
* `backend/app/security.py` — `ensure_bootstrap_admin`, `require_admin_credentials`,
  `hash_password`, `verify_password`, `generate_api_key`.
* `backend/app/db.py` — `init_db`, `_build_engine`, `_harden_sqlite`.
* `backend/app/providers/__init__.py` — registro de proveedores y resolvedores.
* `.env.example`, `Dockerfile`, `docker-compose.yml`, `.dockerignore`.

## 0. Aclaración sobre el número de variables

El enunciado menciona "19 variables". El código real de `config.py` lee **45
variables distintas** con prefijo `LIKES999_`. Las 19 probablemente se refieran a
un subconjunto (p. ej. las de `.env.example` visibles o las de una misión
anterior). Trabajo con **las 45 reales**, que es lo que el proceso lee. Además,
hay 4 variables que **no** lee `config.py` sino los scripts
(`LIKES999_TEST_BIND`, `LIKES999_TEST_DB`, `LIKES999_PURGE_LOCK`,
`LIKES999_PURGE_STATUS`); se documentan aparte y **no** hacen falta en Blitz.

Comprobación empírica (ejecutada localmente sobre ese commit):

* `LIKES999_ENV=production` **sin** secretos → `validate_for_environment()`
  devuelve **3 bloqueos** y el arranque lanza `RuntimeError`.
* Con los secretos recomendados → **0 bloqueos**.

## 1. Cómo se inicializa la autenticación administrativa

Hay **dos esquemas independientes**:

1. **Panel HTML (`/admin`)** — HTTP Basic + sesión por cookie.
   * Usuario: `LIKES999_ADMIN_USERNAME` (default `admin`).
   * Contraseña: `LIKES999_ADMIN_PASSWORD_HASH` (PBKDF2, preferido) o
     `LIKES999_ADMIN_PASSWORD` (texto plano, solo desarrollo).
   * En `production`, `validate_for_environment()` **exige** que exista uno de los
     dos; si no, el proceso no arranca.
   * La cookie de sesión se firma con `LIKES999_SESSION_SECRET`.

2. **API (`X-API-Key` / `Bearer`)** — claves con rol, guardadas como HMAC
   (pepper = `LIKES999_API_KEY_PEPPER`). Se crean con `POST /api/clients`
   (rol `admin`).

**`LIKES999_BOOTSTRAP_API_KEY`: es OPCIONAL y puede omitirse.** Su único efecto
está en `ensure_bootstrap_admin()`: en el **primer arranque**, si la tabla de
clientes está **vacía** y la variable está definida, crea un cliente
`bootstrap-admin` con rol `admin`. Si la variable está vacía, **no hace nada** y
la app arranca igual. Además, si ya existe **cualquier** cliente, la ignora (una
clave filtrada no puede resucitar una cuenta).

Consecuencia práctica: si se omite, no hay cliente API inicial, pero el panel
`/admin` sigue funcionando con las credenciales Basic y desde él (o vía
`POST /api/clients` con una clave admin) se crean clientes. **Recomendación para
el primer despliegue: omitirla** (menos superficie) o, si se usa, rotarla de
inmediato.

## 2. Tabla de variables (las 45 de `config.py`)

Leyenda: **Obl.** = obligatoria en `production`; **Def.** = valor predeterminado
real en el código; **Sec.** = contiene secreto.

### 2.1 Secretos

| Variable | Obl. | Def. real | Sec. | Depende de servicio externo | Valor recomendado (inicial) |
| --- | --- | --- | --- | --- | --- |
| `LIKES999_API_KEY_PEPPER` | **Sí** (prod) | `""` (vacío) | **Sí** | No | Generar `secrets.token_urlsafe(32)` (≥16 exigido; 32+ recomendado). Secreto. |
| `LIKES999_SESSION_SECRET` | **Sí** (prod) | `""` (vacío; en dev genera uno efímero por proceso) | **Sí** | No | Generar `secrets.token_urlsafe(48)` (≥32 exigido). Secreto. |
| `LIKES999_ADMIN_PASSWORD_HASH` | **Sí** (prod)\* | `""` | **Sí** (derivado de contraseña) | No | PBKDF2 de una contraseña fuerte, generado con `hash_password()`. Secreto. |
| `LIKES999_ADMIN_PASSWORD` | Solo si no hay hash | `""` | **Sí** | No | **No usar.** Alternativa en claro, solo desarrollo. |
| `LIKES999_BOOTSTRAP_API_KEY` | No | `""` | **Sí** | No | **Omitir** en el primer despliegue (o rotar de inmediato si se usa). |
| `LIKES999_PROFILE_API_KEY` | No | `""` | **Sí** | **Sí** (servicio de perfil, si `remote-http`) | Vacío. Solo se rellena si existe un servicio de perfil verificado. |

\* El código exige *hash o* password; el hash es el camino recomendado.

### 2.2 Entorno, operación y base de datos

| Variable | Obl. | Def. real | Sec. | Depende de servicio externo | Valor recomendado (inicial) |
| --- | --- | --- | --- | --- | --- |
| `LIKES999_ENV` | No | `dev` | No | No | `production` (activa las comprobaciones). |
| `LIKES999_DATABASE_URL` | No | `sqlite:///./likes999.db` | No | No | `sqlite:////data/likes999.db` (volumen persistente; ya en el `Dockerfile`). |
| `LIKES999_ADMIN_USERNAME` | No | `admin` | No | No | Cambiar a un usuario no obvio, p. ej. `kevin999`. |
| `LIKES999_EXPOSE_DATABASE_DSN` | No | `false` | No | No | `false`. |
| `LIKES999_ALLOWED_REGIONS` | No | `BR,SAC,US,NA` | No | No | `BR,SAC,US,NA` (solo validación; no implica soporte real por proveedor). |
| `LIKES999_PROVIDER` | No | `simulated` | No | No | `simulated` (**único adaptador implementado**). |
| `LIKES999_DRY_RUN` | No | `true` | No | No | `true` (**mantener**). |
| `LIKES999_PROFILE_RESOLVER` | No | `offline-catalog` | No | Solo si `remote-http` | `offline-catalog`. |
| `LIKES999_PROFILE_SOURCE` | No | `offline-sample` | No | Solo si `remote-http` | `offline-sample`. |
| `LIKES999_PROFILE_API_BASE_URL` | No | `""` | No | **Sí** (si se usa) | **Vacío.** No inventar URL. |
| `LIKES999_PROFILE_API_TIMEOUT` | No | `10` (¡`config.py` dice 10, `.env.example` dice 15!) | No | No | `10`. |
| `LIKES999_CATALOG_PATH` | No | `catalog/catalog.json` | No | No | Dejar el default (el `Dockerfile` copia el catálogo). |
| `LIKES999_ICON_CDN_BASE` | No | `https://cdn.jsdelivr.net/gh/AfnanTawsif/ff-catalog@main/Item-icons` | No | **Sí** (CDN público, solo referencias) | Dejar el default. |
| `LIKES999_ENABLE_API_DOCS` | No | `false` en production | No | No | `false`. |
| `LIKES999_TEST_MODE` | No | `false` | No | No | `false` (en production no puede estar en true). |

### 2.3 Límites antiabuso y validación

| Variable | Obl. | Def. real | Sec. | Depende de servicio externo | Valor recomendado (inicial) |
| --- | --- | --- | --- | --- | --- |
| `LIKES999_DEDUP_COOLDOWN_SECONDS` | No | `900` | No | No | `900`. |
| `LIKES999_MAX_PER_UID_PER_DAY` | No | `5` | No | No | `5`. |
| `LIKES999_MAX_PER_IP_PER_HOUR` | No | `30` | No | No | `30`. |
| `LIKES999_MAX_GLOBAL_PER_HOUR` | No | `200` | No | No | `200`. |
| `LIKES999_UID_MIN_LENGTH` | No | `6` | No | No | `6`. |
| `LIKES999_UID_MAX_LENGTH` | No | `12` | No | No | `12`. |
| `LIKES999_API_KEY_MIN_LENGTH` | No | `32` | No | No | `32`. |
| `LIKES999_ADMIN_LOGIN_ATTEMPTS_PER_HOUR` | No | `20` | No | No | `20`. |
| `LIKES999_ADMIN_READS_PER_HOUR` | No | `120` | No | No | `120`. |
| `LIKES999_ADMIN_MAX_PAGE_SIZE` | No | `100` | No | No | `100`. |
| `LIKES999_PUBLIC_READS_PER_HOUR` | No | `60` | No | No | `60`. |
| `LIKES999_PUBLIC_WRITES_PER_HOUR` | No | `20` | No | No | `20`. |

### 2.4 Sesiones, HSTS y cabeceras

| Variable | Obl. | Def. real | Sec. | Depende de servicio externo | Valor recomendado (inicial) |
| --- | --- | --- | --- | --- | --- |
| `LIKES999_SESSION_TTL` | No | `3600` | No | No | `3600`. |
| `LIKES999_SESSION_COOKIE_SECURE` | **Sí** en prod (debe ser true) | `true` fuera de `dev` | No | No | `true`. |
| `LIKES999_HSTS_MAX_AGE` | No | `0` (desactivado) | No | No | `0` al inicio; activar solo con `--proxy-headers`. |
| `LIKES999_HSTS_INCLUDE_SUBDOMAINS` | No | `false` | No | No | `false`. |
| `LIKES999_TRUST_FORWARDED_FOR` | No | `false` | No | No | `true` **solo** detrás del proxy de Blitz con `--proxy-headers`. |

### 2.5 Retención de datos (privacidad)

| Variable | Obl. | Def. real | Sec. | Depende de servicio externo | Valor recomendado (inicial) |
| --- | --- | --- | --- | --- | --- |
| `LIKES999_FOLLOWER_RETENTION_DAYS` | No | `30` | No | No | `30`. |
| `LIKES999_PUBLIC_RETENTION_DAYS` | No | `30` | No | No | `30`. |
| `LIKES999_REQUEST_RETENTION_DAYS` | No | `30` | No | No | `30`. |
| `LIKES999_OBSERVATION_RETENTION_DAYS` | No | `30` | No | No | `30`. |
| `LIKES999_PRIVACY_CONTROLLER` | No | `""` | No | No | Rellenar antes de uso público (hoy bloquea la beta). |
| `LIKES999_PRIVACY_CONTACT` | No | `""` | No | No | Rellenar antes de uso público. |

### 2.6 Variables de scripts (NO leídas por `config.py`, no necesarias en Blitz)

| Variable | Obl. | Def. real | Sec. | Nota |
| --- | --- | --- | --- | --- |
| `LIKES999_TEST_BIND` | No | `127.0.0.1` | No | Solo `scripts/run_test_server.sh`. |
| `LIKES999_TEST_DB` | No | `/tmp/likes999-prueba.db` | No | Solo `scripts/run_test_server.sh`. |
| `LIKES999_PURGE_LOCK` | No | `./.purge.lock` | No | Solo `scripts/run_purge.py`. |
| `LIKES999_PURGE_STATUS` | No | `./.purge-status.json` | No | Solo `scripts/run_purge.py`. |

## 3. Cómo generar los secretos y dónde introducirlos

Generar (no imprimir en informes ni en el historial):

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"   # API_KEY_PEPPER
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # SESSION_SECRET
python3 -c "from app.security import hash_password; print(hash_password('TU_PASSWORD_FUERTE'))"  # ADMIN_PASSWORD_HASH
```

Introducción segura en Blitz Cloud: en la pestaña **Environment** de la app, que
guarda los valores cifrados y los aplica al reiniciar. **Nunca** en el repositorio
ni en el `Dockerfile`. `.env` está en `.gitignore` y `.dockerignore`.

## 4. Persistencia de SQLite

* `init_db()` crea las tablas y aplica migraciones ligeras idempotentes al
  arrancar (`@app.on_event("startup")`).
* El `Dockerfile` declara `VOLUME ["/data"]` y
  `LIKES999_DATABASE_URL=sqlite:////data/likes999.db`, de modo que la BD vive en
  el volumen.
* `_harden_sqlite()` configura `busy_timeout` y `BEGIN IMMEDIATE`; sirve para un
  solo proceso, que es el caso.

**¿Blitz proporciona almacenamiento persistente para esta app? No puedo
verificarlo desde el código.** El informe M22 documenta, según la documentación
pública de Blitz (consultada el 2026-10-27, sin conexión), que el sistema de
archivos del contenedor se descarta al reiniciar y solo persisten las carpetas
declaradas como persistentes/`VOLUME`. El `Dockerfile` ya declara `/data` como
volumen, así que *si* Blitz respeta los `VOLUME` de la imagen, la BD persiste.
**Esto debe confirmarse en el asistente de Blitz antes de confiar en los datos.**
En el plan gratuito, además, la copia nocturna cubre bases gestionadas, **no**
archivos de app, así que una SQLite en `/data` no tendría copia automática
(opciones: plan Pro, o `backend/scripts/backup_db.py` propio).

## 5. Discrepancias y cosas que no se pueden verificar desde el código

1. **`LIKES999_PROFILE_API_TIMEOUT`**: `config.py` usa `10`, `.env.example` usa
   `15`. No es un fallo de arranque; conviene unificar. Uso el valor del código
   (`10`).
2. **Puerto**: el `Dockerfile` fija `--port 8000` y **no** lee `$PORT`. Si Blitz
   inyecta `PORT` y exige escuchar ahí, el arranque no coincidirá. No se puede
   verificar sin el asistente de Blitz. Ajuste pendiente (no aplicado):
   `--proxy-headers --forwarded-allow-ips="*"` y, si hiciera falta, leer `$PORT`.
3. **Persistencia real de `/data` en Blitz**: no verificable desde el código
   (ver §4).
4. **`LIKES999_TRUST_FORWARDED_FOR`**: ponerlo en `true` solo si el proxy de Blitz
   reescribe siempre `X-Forwarded-For`; si no, es un vector para evadir límites.
5. **Blitz y la variable `PORT`**: ver punto 2.
6. **No existe ningún archivo de configuración específico de Blitz** en el repo
   (ni `blitz.json`, ni similar). El despliegue se basaría en el `Dockerfile`.

## 6. Valores mínimos recomendados para el primer despliegue

```
LIKES999_ENV=production
LIKES999_DRY_RUN=true
LIKES999_PROVIDER=simulated
LIKES999_DATABASE_URL=sqlite:////data/likes999.db
LIKES999_ALLOWED_REGIONS=BR,SAC,US,NA
LIKES999_API_KEY_PEPPER=<generar>
LIKES999_SESSION_SECRET=<generar>
LIKES999_ADMIN_PASSWORD_HASH=<generar>
LIKES999_ADMIN_USERNAME=<usuario no obvio>
LIKES999_SESSION_COOKIE_SECURE=true
LIKES999_ENABLE_API_DOCS=false
LIKES999_EXPOSE_DATABASE_DSN=false
LIKES999_TRUST_FORWARDED_FOR=false   # true solo con --proxy-headers
LIKES999_HSTS_MAX_AGE=0              # activar tras verificar HTTPS real
# LIKES999_BOOTSTRAP_API_KEY -> omitir
# LIKES999_PROFILE_API_BASE_URL / _API_KEY -> vacíos
```

## 7. Resultado

Preparación **completa y verificada desde el código**. Nada desplegado, nada
publicado, ningún plan comprado. Pendiente de decisión del usuario: aplicar (o
no) los ajustes del `Dockerfile` (§5.2) y confirmar en Blitz la persistencia de
`/data` (§4) antes de un despliegue real.
