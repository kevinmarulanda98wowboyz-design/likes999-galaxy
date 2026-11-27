# MISIÓN 73 — CONFIGURACIÓN DE DESPLIEGUE CLOUD Y ARCHIVOS DE PRODUCCIÓN

> **Nota de vigencia (2026-11-22):** este documento es histórico. Render ya no es
> producción; el VPS `64.225.121.178` es la única producción oficial. Render se
> conserva como infraestructura secundaria sin automatismos. Ver
> `docs/RENDER_LEGACY_REUSE.md`.


**Fecha:** 2026-10-27
**Rama:** `feature/galaxy-profile-intelligence`
**Rol:** Ingeniero DevOps + Desarrollador FastAPI Senior.
**Invariantes respetados:** `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
despacho real de likes **DESHABILITADO**, `webhooks_enabled=false`, despacho del
sandbox deshabilitado, `/portal` **intacto**. **Sin** commit/push/merge/deploy.
Sin datos reales de jugadores. Sin credenciales de terceros. Ningún secreto en
el repositorio.

> Resumen en una frase: se preparó, **sin desplegar nada**, la infraestructura de
> archivos para publicar LIKES999 GALAXY en **Render** (plan gratuito) desde el
> repositorio de GitHub: un *Blueprint* `render.yaml`, un generador de secretos
> que nunca imprime el texto plano, un *script* de verificación reproducible que
> arranca el servicio con el mismo comando que usaría Render y un documento de
> despliegue. Se añadieron **33 pruebas** nuevas; la suite de backend completa
> pasa (**2091**) y el *gate* de Bandit sigue en verde.

---

## 1. Línea base comprobada antes de escribir nada

Todo lo que sigue se verificó **leyendo el código real** de la rama, no de memoria.

| Elemento | Hallazgo (con fuente) |
|---|---|
| Arranque | `backend/app/main.py` → `@app.on_event("startup")` llama a `settings.validate_for_environment()`; si devuelve problemas, **lanza `RuntimeError`** y el proceso no arranca. Después `init_db()`. |
| Versión de Python | El intérprete local es **3.13.15** y todo el proyecto se probó contra él. `Dockerfile` usa `python:3.13-slim`. |
| Config estricta | `backend/app/config.py::Settings.validate_for_environment`. En `production` exige `LIKES999_API_KEY_PEPPER` (≥16), `LIKES999_SESSION_SECRET` (≥32), `LIKES999_ADMIN_PASSWORD_HASH` o `LIKES999_ADMIN_PASSWORD`, `LIKES999_SESSION_COOKIE_SECURE=true`, `LIKES999_TEST_MODE` inactivo. |
| Backend de datos | **Solo `sqlite` está implementado.** `app/repository.py::PostgresRepository` lanza `RepositoryNotImplemented` a propósito. Declarar Postgres **rompe el arranque** (comprobado en `validate_for_environment`). |
| Base de datos en disco | `sqlite:///./likes999.db` es relativa al *working directory*. El `Dockerfile` usa `/data/likes999.db`. |
| Catálogo | `app/config.py::catalog_path = "catalog/catalog.json"`, **relativo al CWD**. Por eso el despliegue debe arrancar con CWD = `backend/`. |
| Rutas existentes | `/health` (pública), `/robots.txt` (M72), `/portal`, `/galaxy`, `/admin/login`, `/api/*` (todas exigen clave salvo salud/portal). |
| `/docs` en producción | `enable_api_docs` por defecto **falso** cuando `LIKES999_ENV=production`. Comprobado en vivo: `/docs` y `/openapi.json` → **404**. |
| Cookies | Con `SESSION_COOKIE_SECURE=true`, la cookie `likes999_session` sale con flag `Secure` **y** `HttpOnly`. Comprobado en vivo. |
| HSTS | `app/main.py::_security_headers`: HSTS sólo se emite si el **esquema ASGI** es `https`, nunca por cabecera falsificada. Por eso no se emite en HTTP plano. |
| Cabeceras de proxy | `uvicorn` por defecto confía en `X-Forwarded-*` **sólo desde loopback**. En Render no se activa `--proxy-headers`. |
| Cabeceras de seguridad | `_SECURITY_HEADERS` + CSP con *nonce* por respuesta, siempre presentes. |
| Secretos | `.gitignore` ya ignora `.env`, `*.env`, `*.pem`, `*.key`, `secrets/`. |
| CI | `.github/workflows/ci.yml`: jobs `backend` (pytest + smoke), `security` (Bandit) y `android` (gradlew), con `permissions: contents: read`. |

**Conclusión de la línea base:** el backend ya es *deployable* tal cual. M73 no
tocó la lógica de la aplicación: añadió únicamente los archivos que una
plataforma necesita para construir y arrancar lo que ya existe.

---

## 2. Decisión de plataforma y arquitectura

### 2.1 Por qué Render (plan gratuito)

| Criterio | Render | Motivo |
|---|---|---|
| Python 3.13 nativo | **Sí** | `PYTHON_VERSION` (o `.python-version`) admite cualquier versión desde 3.7.3. Se fija **3.13.15**, la que se probó. |
| Despliegue desde GitHub | **Sí** | *Blueprint* (`render.yaml`) versionado, o conexión manual. |
| Coste | **0 €** | Plan `free` (0.1 CPU / 512 MB) e instancias gratuitas. |
| HTTPS | **Sí** | Render termina TLS y sirve por HTTPS; la cookie `Secure` funciona. |
| *Health check* | **Sí** | `healthCheckPath` en el *Blueprint* (HTTP GET a `/health`). |
| Escala pequeña | **Sí** | Suficiente para el prototipo/beta (límites de tasa ya en código). |

**Limitaciones gratuitas asumidas y documentadas** (no son errores de
configuración):

1. **Suspensión por inactividad.** Un *web service* gratuito se **duerme a los
   15 minutos sin tráfico** y tarda ~1 minuto en volver. Aceptable para beta.
2. **Sistema de archivos efímero.** El plan gratuito **no puede montar disco
   persistente**. La base SQLite `likes999.db` se pierde en cada *reinicio /
   redespliegue / suspensión*. Se resuelve a futuro migrando a **Render
   Postgres** (cuando exista el adaptador) o aceptando el borrado en beta.
3. **750 horas-instancia/mes** y expiración de bases Postgres gratuitas a 30 días.
4. Render **puede reiniciar** un servicio gratuito en cualquier momento.

### 2.2 Arquitectura del despliegue

```
GitHub repo (rama feature/galaxy-profile-intelligence)
        │  push (autoDeployTrigger: off → NO despliega solo)
        ▼
Render Blueprint (render.yaml)
        │  build: pip install -r requirements.txt      (rootDir: backend)
        │  start: uvicorn app.main:app --host 0.0.0.0 --port $PORT
        ▼
Web Service (free) ── HTTPS ──▶ /health  (healthCheckPath)
        │                          /portal, /galaxy, /admin, /api/* (autenticado)
        ▼
SQLite efímero (likes999.db)  ← se pierde al reiniciar (limitación conocida)
        +
Secretos gestionados por Render (generateValue / sync:false), NUNCA en git
```

Se eligió el **runtime Python nativo**, no el `Dockerfile`, porque:

- es la vía documentada y más barata para el plan gratuito;
- deja el `Dockerfile` existente **intacto** para quien prefiera desplegar en
  Docker (local, VPS, o Render con `runtime: docker` cambiando una línea);
- evita construir una imagen en cada despliegue gratuito.

Ambas rutas son válidas y conviven; la elección está justificada en
`render.yaml` y en este documento.

---

## 3. Entregables de código

### 3.1 `render.yaml` (nuevo) — *Blueprint* de Render

Un único *web service* gratuito, con `rootDir: backend` para que CWD = `backend/`
y tanto `catalog/catalog.json` como `requirements.txt` resuelvan sin rutas
absolutas. Campos clave y por qué:

| Campo | Valor | Motivo |
|---|---|---|
| `runtime` / `plan` / `region` | `python` / `free` / `oregon` | Nativo, gratuito, región válida de Render. |
| `rootDir` | `backend` | app/, requirements y catálogo viven ahí; replica el CWD del Dockerfile. |
| `buildCommand` | `pip install --upgrade pip && pip install -r requirements.txt` | Instala lo declarado; sin dependencias nuevas. |
| `startCommand` | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` | `$PORT` lo inyecta Render; `0.0.0.0` es obligatorio. **Sin** flags de proxy. |
| `healthCheckPath` | `/health` | Ruta real ya existente. |
| `autoDeployTrigger` | `off` | Un push **no** despliega solo; el operador decide. |

Variables de entorno (16), todas sin valor secreto salvo las tres declaradas:

| Variable | Valor/forma | Rol |
|---|---|---|
| `PYTHON_VERSION` | `3.13.15` | Versión probada, totalmente cualificada (Render lo exige así). |
| `LIKES999_ENV` | `production` | Activa la validación estricta de arranque. |
| `LIKES999_DATABASE_URL` | `sqlite:///./likes999.db` | Único backend implementado. Efímero (limitación conocida). |
| `LIKES999_ALLOWED_REGIONS` | `BR,SAC,US,NA` | *Allowlist* ya usada por el código. |
| `LIKES999_DRY_RUN` | `true` | **Invariante**: nada se despacha. |
| `LIKES999_PROVIDER` | `simulated` | **Invariante**: único adaptador registrado. |
| `LIKES999_WEBHOOKS_ENABLED` | `false` | Webhooks B2B apagados. |
| `LIKES999_SANDBOX_DISPATCH_ENABLED` | `false` | Sandbox de despacho apagado. |
| `LIKES999_ENABLE_API_DOCS` | `false` | `/docs` y `/openapi.json` cerrados en producción. |
| `LIKES999_SESSION_COOKIE_SECURE` | `true` | Cookie `Secure` (obligatoria en producción). |
| `LIKES999_TRUST_FORWARDED_FOR` | `false` | No confiar en `X-Forwarded-For` (fail-closed; ver §6). |
| `LIKES999_TEST_MODE` | `false` | Nunca activo en producción. |
| `LIKES999_ADMIN_USERNAME` | `admin` | Usuario del panel. |
| `LIKES999_API_KEY_PEPPER` | `generateValue: true` | **Secreto**: Render genera 256 bits y no se imprime. |
| `LIKES999_SESSION_SECRET` | `generateValue: true` | **Secreto**: firma de sesión/CSRF, 256 bits generados. |
| `LIKES999_ADMIN_PASSWORD_HASH` | `sync: false` | **Secreto**: hash PBKDF2, se pide una vez en el *Dashboard*. |

No aparece **ningún** valor de secreto en el archivo. Los tres secretos se
declaran como generados por la plataforma o pedidos en el panel.

### 3.1.1 Media en Render y en el VPS

`LIKES999_UPLOADS_DIR` no se define en `render.yaml`: Render Free no ofrece un
disco persistente y definir la variable sin un volumen solo trasladaría el
problema. En ese entorno la media sigue siendo efímera y no debe considerarse
almacenamiento duradero.

La producción oficial en el VPS usa el volumen `/data`:

| Concepto | Valor |
|---|---|
| Directorio físico | `/data/uploads` |
| Variable | `LIKES999_UPLOADS_DIR=/data/uploads` |
| URL pública | `/static/uploads/<archivo>` |
| Propietario | UID/GID `10001` (usuario `appuser` del contenedor) |

La variable se declara en el compose real `.vps` no versionado. El compose
versionado no define esa variable; solo documenta la ruta. No se crea el
directorio desde Render. El arranque valida la ruta y falla con un error
operativo claro si no puede crearla o escribir en ella. La migración de archivos
antiguos y el backup separado están descritos en `docs/BACKUP-POLICY.md`.

### 3.2 `backend/scripts/render_secrets.py` (nuevo) — generador de secretos

Dos utilidades offline (sin red, sin escribir en el repositorio):

- `--hash-only`: pide la contraseña del panel por terminal (`getpass`, sin eco),
  y **sólo imprime el hash** `pbkdf2_sha256$...`, que es lo único que se pega en
  el *Dashboard*. Nunca imprime el texto plano ni lo guarda.
- `--random-only`: imprime valores listos de `LIKES999_API_KEY_PEPPER` y
  `LIKES999_SESSION_SECRET` (256 bits, URL-safe) para quien prefiera no usar
  `generateValue`.
- `--password-stdin`: entrada por *stdin* para *pipelines* y pruebas.

Usa el mismo `app.security.hash_password` que valida el arranque, así que el hash
generado es **verificado por el propio backend**, no un formato inventado.

### 3.3 `backend/scripts/render_boot_check.sh` (nuevo) — verificación reproducible

Comprueba, **sin tocar Render**, que la configuración es desplegable:

1. Parsea `render.yaml` y **valida los invariantes** (dry-run, proveedor,
   `production`, `autoDeployTrigger: off`, y ausencia de secretos literales).
2. Construye el entorno de producción con secretos de usar y tirar.
3. **Arranca el servicio con el `startCommand` del propio Blueprint**, desde su
   `rootDir`. Es el mismo comando y el mismo entorno que usaría Render.
4. Sondea por HTTP: `/health` arriba, `/docs` y `/openapi.json` en 404, datos sin
   clave en 401, portal y `robots.txt` en 200, login correcto en 303, cookie
   `HttpOnly`+`Secure`, HSTS ausente en HTTP plano, y **`simulated` como único
   proveedor**.
5. Apaga el servicio e informa; sale con 0 si todo pasa.

### 3.4 `backend/tests/test_m73_render_deploy.py` (nuevo) — 33 pruebas

Cubren: forma y validez del *Blueprint*; que no hay secretos comprometidos; que
el endurecimiento de producción está declarado; que **el despacho sigue
deshabilitado**; que el entorno del *Blueprint* pasa `validate_for_environment()`
con **0 problemas**; que el generador de secretos produce un hash verificable y
nunca filtra el texto plano; y que el *script* de arranque pasa de extremo a
extremo contra el servicio real.

---

## 4. Evidencia de ejecución (todo local, nada desplegado)

### 4.1 El Blueprint pasa la validación de producción

```
$ LIKES999_ENV=production ... python -c "from app.config import settings; \
    print(settings.validate_for_environment())"
problems: []                      # 0 bloqueos
env: production  dry_run: True  provider: simulated
docs: False      cookie_secure: True
```

### 4.2 El servicio arranca con el comando del Blueprint y responde

```
$ bash backend/scripts/render_boot_check.sh
== 1. Invariantes del Blueprint ==
  PROBLEMS=none
  ok   invariantes del Blueprint
== 3. Arranque con el startCommand del Blueprint ==
  ok   el servicio responde en el healthCheckPath
== 4. Comportamiento en produccion ==
  ok   health status ok
  ok   dry_run sigue activo
  ok   proveedor simulado
  ok   DSN oculto
  ok   /docs cerrado
  ok   /openapi.json cerrado
  ok   datos sin clave = 401
  ok   portal publico = 200
  ok   robots.txt = 200
  ok   panel login = 200
  ok   login con el hash generado = 303
  ok   cookie de sesion HttpOnly
  ok   cookie de sesion Secure
  ok   HSTS no se envia por HTTP plano
  ok   solo simulated registrado
  ok   portal declara envio deshabilitado
RENDER BOOT CHECK OK
```

### 4.3 Pruebas

| Suite | Resultado |
|---|---|
| `tests/test_m73_render_deploy.py` | **33 passed** |
| Suite de backend completa | **2091 passed** (0 fallos) |
| Gate de Bandit (`backend/scripts/bandit_gate.py`) | **OK**, sin hallazgos medio/alto |
| Bandit sobre los archivos nuevos | 0 medio / 0 alto |

### 4.4 El generador de secretos

```
$ printf 'demo-pass\n' | python scripts/render_secrets.py --hash-only --password-stdin
  pbkdf2_sha256$240000$<salt>$<hash>        # salt y hash omitidos a proposito
# (texto plano nunca impreso; contraseña vacía → salida 1)
```

> El hash real no se reproduce aquí: pertenece a la contraseña desechable
> `demo-pass` de una prueba local, pero el repositorio **no** guarda ningún
> hash PBKDF2 completo, ni siquiera de una contraseña de prueba. El formato es
> `pbkdf2_sha256$<iteraciones>$<salt_b64>$<hash_b64>`, como en `app/security.py`.

---

## 5. Instrucciones de despliegue (documentadas, **no ejecutadas**)

> El usuario indicó expresamente **no** desplegar. Estas instrucciones son para
> que el operador las ejecute cuando lo decida.

### 5.1 Preparar los secretos (en la máquina del operador)

```bash
python backend/scripts/render_secrets.py            # hash del panel + valores aleatorios
# Guarda el hash y los valores en un gestor de contraseñas. NO los subas al repo.
```

### 5.2 Crear el servicio en Render

1. Entra en `https://dashboard.render.com` y conecta el repositorio de GitHub.
2. *New → Blueprint*: Render detecta `render.yaml` en la raíz.
3. Cuando lo pida, pega **`LIKES999_ADMIN_PASSWORD_HASH`** (el que generaste).
   Los otros dos secretos los genera Render solo.
4. Guarda la contraseña del panel en tu gestor; no se vuelve a mostrar.

### 5.3 Verificar en producción (tras el primer despliegue)

```bash
curl -s https://<servicio>.onrender.com/health      # {"status":"ok","dry_run":true,...}
curl -s -o /dev/null -w '%{http_code}\n' https://<servicio>.onrender.com/docs   # 404
```

**Importante:** el **primer arranque con la base vacía y sin
`LIKES999_BOOTSTRAP_API_KEY`** deja el panel `/admin` operativo con las
credenciales Basic (usuario `admin` + contraseña del hash). No se crea ninguna
clave API inicial; se crean luego desde `POST /api/clients` (rol `admin`) o desde
el panel. Esto **reduce superficie**: no hay clave de arranque que filtrar.

### 5.4 Redepliegue

Con `autoDeployTrigger: off`, un push a la rama **no** despliega. Para publicar
un cambio: *Dashboard → Manual Deploy → Deploy latest commit* (o cambia el
trigger a `checksPass` para desplegar sólo cuando el CI pasa).

### 5.5 Alternativa con Docker (opcional)

El `Dockerfile` existente sigue válido. Para usarlo en Render basta cambiar en
`render.yaml` `runtime: python` por `runtime: docker` (y quitar
`buildCommand`/`startCommand`, que pasan al Dockerfile). En local:

```bash
docker build -t likes999 .
docker run -p 8000:8000 -e LIKES999_ENV=production \
  -e LIKES999_API_KEY_PEPPER=... -e LIKES999_SESSION_SECRET=... \
  -e LIKES999_ADMIN_PASSWORD_HASH=... likes999
```

---

## 6. Seguridad: qué se comprobó y por qué

| Punto | Comprobación |
|---|---|
| **Sin secretos en el repositorio** | `render.yaml` no contiene ningún valor secreto; los tres secretos van por `generateValue`/`sync:false`. Los tests fallan si aparece un hash literal o un valor largo con pinta de token. |
| **Sin secretos en el APK** | No se tocó la app Android. Los secretos del proveedor siguen en el backend. |
| **Arranque inseguro rechazado** | `validate_for_environment()` bloquea el arranque en producción si falta pepper, secreto de sesión, credenciales del panel o `cookie_secure`. Verificado en vivo. |
| **`X-Forwarded-For` (fail-closed)** | `LIKES999_TRUST_FORWARDED_FOR=false` y **sin** `--proxy-headers` en el `startCommand`. Uvicorn por defecto sólo confía en cabeceras desde loopback; en Render eso significa que **no** se reescribe la IP del cliente desde una cabecera que el borde no garantice. Un atacante no obtiene una cubeta de *rate-limit* nueva por petición. |
| **HSTS** | Sólo se emite si el esquema ASGI es `https`; una cabecera falsificada no lo activa. Ausente en HTTP plano (comprobado). |
| **CSP** | `default-src 'none'` con *nonce* por respuesta (M70/M72), intacto. |
| **`/docs` cerrado** | `enable_api_docs=false` en producción; comprobado 404 en vivo. |
| **Datos efímeros** | La limitación de SQLite efímero está documentada como riesgo, no ocultada. |
| **Bandit** | Gate en verde; 0 medio/alto. |

**Nota honesta sobre `X-Forwarded-For` en Render:** el *rate-limit* por IP usa la
IP de conexión (la del borde de Render) mientras `TRUST_FORWARDED_FOR=false`. Es
la opción **segura**: preferimos agrupar bajo la IP del proxy a aceptar una
cabecera falsificable. Si en el futuro se desea la IP real del cliente, hay que
**verificar primero** cómo trata Render la cabecera y activar
`--forwarded-allow-ips` con el rango del borde — nunca `*` — y volver a probarlo.
Esa decisión no se tomó en M73.

---

## 7. Limitaciones y riesgos

| Limitación | Impacto | Mitigación |
|---|---|---|
| SQLite efímero en el plan gratuito | Los datos se pierden al reiniciar/redesplegar | Beta aceptable; migrar a Render Postgres cuando exista el adaptador (hoy `PostgresRepository` no está implementado). |
| Suspensión a los 15 min de inactividad | Primer acceso lento (~1 min) | Aceptable en beta. |
| 750 h-instancia/mes | Puede suspenderse a fin de mes | Uso moderado; vigilar el *Dashboard*. |
| `rate-limit` en memoria (ya documentado) | No es global entre instancias | El plan gratuito corre **una** instancia; irrelevante por ahora. |
| Un solo *health check* TCP/HTTP | Nada más | `/health` ya valida la app. |
| Sin disco persistente gratuito | No se pueden guardar evidencias en disco | Base → efímera; evidencias → no aplican en producción. |
| PostgreSQL no implementado | No se puede usar la base gestionada de Render | Decide no activarlo: el arranque lo rechaza con mensaje claro. |

---

## 8. Archivos producidos

| Archivo | Estado |
|---|---|
| `render.yaml` | **Nuevo** — *Blueprint* de Render. |
| `backend/scripts/render_secrets.py` | **Nuevo** — generador de secretos. |
| `backend/scripts/render_boot_check.sh` | **Nuevo** — verificación reproducible. |
| `backend/tests/test_m73_render_deploy.py` | **Nuevo** — 33 pruebas. |
| `docs/MISSION73_DEPLOYMENT_CONFIG.md` | **Nuevo** — este documento. |
| `docs/SHA256SUMS.txt` | Regenerado (incluye los archivos nuevos). |
| `AGENTS.md` | Actualizado con la nota de M73. |
| `backend/app/**`, `android/**`, `/portal` | **Sin tocar.** |

---

## 9. Qué queda pendiente

1. **Ejecutar el despliegue real** en Render (no autorizado en esta misión).
2. **Migrar a Postgres** (implementar `PostgresRepository`) para persistencia real.
3. **Distribuir la caché de `rate-limit`** (Redis) si algún día hay >1 instancia.
4. **Decidir la IP de cliente** en Render (ver §6) tras verificar el borde.
5. **Probar el APK en un dispositivo** (sigue pendiente de misiones anteriores).
6. **Firma de release** del APK con el procedimiento de `docs/BUILD.md`.

---

## 10. Recomendación técnica de siguiente paso

El próximo paso, **si el usuario lo autoriza**, es desplegar el *Blueprint* en
Render, pegar el hash del panel, y ejecutar la lista de verificación de §5.3
(`/health`, `/docs` en 404, datos sin clave en 401). Antes de cualquier uso con
usuarios reales, corresponde **decidir la persistencia** (Postgres) y **cerrar la
prueba en dispositivo** del APK. El sistema se entrega **funcional y honesto**:
gestiona y audita solicitudes por UID, con el **envío real deshabilitado** y sin
fingir que despacha likes.
