# MISIÓN 74 — SINCRONIZACIÓN CON GITHUB Y PREPARACIÓN DEL DESPLIEGUE EN RENDER

**Fecha:** 2026-10-27
**Rama:** `feature/galaxy-profile-intelligence` → publicada en `main`
**Rol:** Ingeniero DevOps Senior.
**Invariantes respetados:** `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
despacho real de likes **DESHABILITADO**, `webhooks_enabled=false`, sandbox de
despacho deshabilitado. Ningún valor secreto en el repositorio. `/portal`
intacto.

> Resumen en una frase: se verificó que todo estaba impecable (**2091** pruebas
> en verde, **Bandit rc=0**, *boot check* OK, sin secretos en el árbol), se hizo
> **un commit consolidado** de las misiones M67–M74 (240 archivos) y se publicó
> en el repositorio privado del usuario; queda documentado el paso a paso que el
> usuario debe seguir en la interfaz de Render para conectar y desplegar el
> servicio.

---

## 1. Verificación previa al push (condición de la Dirección Técnica)

Se ejecutó **antes** de cualquier operación de git. Es la puerta que autorizaba
el push.

| Comprobación | Comando | Resultado |
|---|---|---|
| Suite completa de backend | `python -m pytest -q` (en `backend/`) | **2091 passed**, 0 fallos, 3 avisos preexistentes (`on_event`/TestClient, ya documentados) |
| Puerta de seguridad | `python backend/scripts/bandit_gate.py` | **rc=0** — sin hallazgos medio/alto |
| Arranque de producción | `bash backend/scripts/render_boot_check.sh` | **RENDER BOOT CHECK OK** (17 sondas) |
| Integridad de artefactos | `sha256sum -c docs/SHA256SUMS.txt` | **0 problemas** tras regenerar |

### 1.1 Aislamiento confirmado

`render.yaml` y el entorno de arranque fijan, y las pruebas lo pinchan:

* `LIKES999_DRY_RUN=true` y `LIKES999_PROVIDER=simulated` → **no hay despacho real**.
* `LIKES999_WEBHOOKS_ENABLED=false`, `LIKES999_SANDBOX_DISPATCH_ENABLED=false`.
* `/portal` es solo lectura y no se tocó.

### 1.2 Auditoría de secretos antes del commit

Se escanearon el árbol de trabajo **y el contenido que se iba a subir** (los
blobs del índice), buscando material sensible:

| Patrón | Resultado |
|---|---|
| Hash PBKDF2 completo (`pbkdf2_sha256$<n>$<salt>$<hash>`) | **0** |
| Claves privadas (`BEGIN ... PRIVATE KEY`) | **0** en archivos a subir |
| Tokens de plataforma (`ghp_`, `AKIA`, `sk-`, `xox`, `AIza`) | **0** |
| Correos personales reales | **0** |
| Bases de datos, `.env`, `.pem`, `.key`, keystores, `.apk` | **0** (ignorados por `.gitignore` y ausentes del índice) |

Se corrigió **un** hallazgo previo: `docs/MISSION73_DEPLOYMENT_CONFIG.md`
reproducía un hash PBKDF2 completo de una contraseña desechable (`demo-pass`) de
una prueba local. Aunque no era una credencial real, el repositorio **no guarda
ningún hash completo**; se sustituyeron `salt` y `hash` por marcadores y se
explicó el formato. Cero hashes completos en el repo.

---

## 2. Commit y push

### 2.1 Commit consolidado

| Campo | Valor |
|---|---|
| SHA | **`bb4ea211cd9462c7a8923ce6f3d57624fb5473e9`** |
| SHA corto | `bb4ea21` |
| Autor | `openhands <openhands@all-hands.dev>` |
| Mensaje | `feat: LIKES999 GALAXY listo para despliegue en Render (M67-M74)` |
| Archivos | **240** (196 nuevos, 43 modificados, 1 renombrado) |
| Líneas | +58 530 / −140 |

Qué entró (resumen por área):

* **Despliegue (M73/M74):** `render.yaml`, `backend/scripts/render_secrets.py`,
  `backend/scripts/render_boot_check.sh`,
  `backend/tests/test_m73_render_deploy.py`,
  `docs/MISSION73_DEPLOYMENT_CONFIG.md`.
* **Motor GALAXY (M59–M72):** `app/galaxy*.py`, `app/verification*.py`,
  `app/services/profile_scanner.py`, `app/banners.py`, `app/button_trace.py`.
* **Integración:** `app/whatsapp/` (M66), `app/discord*.py` (M53),
  `app/webhooks*.py` (M63), `app/api_versioning.py` (M67), `backend/alembic/` (M67).
* **Investigación/evidencia:** laboratorios M50–M62C y sus documentos.
* **Android:** pantallas GALAXY, DTOs de escaneo y pruebas unitarias.
* **Documentación:** 55 documentos de misión en `docs/`.

Se **excluyeron** deliberadamente (por `.gitignore`): `.venv/`, `*.db`, `dist/`
(APKs y ZIP de entrega), `.agent_tmp/`, `android/build/`, `*.apk`, `*.jks`.

### 2.2 Push

Se publicó en la rama principal del repositorio privado, con verificación previa
en seco:

```
$ git push --dry-run <remote> HEAD:main
   07105b0..bb4ea21  HEAD -> main        # solo esta ref; nada más

$ git push <remote> HEAD:main
   07105b0..bb4ea21  HEAD -> main        # rc=0
```

### 2.3 Verificación del remoto (post-push)

| Comprobación | Resultado |
|---|---|
| `refs/heads/main` en GitHub | `bb4ea211cd9462c7a8923ce6f3d57624fb5473e9` = **HEAD local** ✔ |
| Último commit en `main` (API) | `bb4ea21`, mensaje correcto, **240 archivos** ✔ |
| `render.yaml` en `main` (API) | presente, 4591 bytes, sha `f7cbab56b8de…` ✔ |
| Árbol remoto completo (467 rutas) | **cero** archivos sensibles (`.env`/`.db`/`.pem`/`.key`/`.apk`/`.jks`) ✔ |
| Visibilidad del repositorio | **`private: true`**, rama por defecto `main` ✔ |
| `pushed_at` | `2026-10-29T21:02:10Z` ✔ |

El push fue **fast-forward** (la rama local era descendiente directa de
`origin/main`), sin reescritura de historial ni fuerza.

---

## 3. Pasos finales en la interfaz de Render (para el usuario)

> Nada de esto se ejecutó: son los pasos que el usuario debe dar cuando decida
> desplegar. El repositorio ya está listo.

### Paso 0 — Generar el hash del panel (en tu máquina)

```bash
python backend/scripts/render_secrets.py
```

Pide la contraseña del panel (sin eco) y muestra:

* `LIKES999_ADMIN_PASSWORD_HASH=pbkdf2_sha256$...` → **este** es el que pegas en Render.
* `LIKES999_API_KEY_PEPPER=...` y `LIKES999_SESSION_SECRET=...` → opcionales;
  Render puede generarlos solo (`generateValue`).

Guarda estos valores en un gestor de contraseñas. **No** los subas al repositorio.

### Paso 1 — Conectar el repositorio

1. Entra en <https://dashboard.render.com> e inicia sesión.
2. *New* → **Blueprint**.
3. Conecta tu cuenta de GitHub y autoriza el acceso al repositorio
   **privado** `kevinmarulanda98wowboyz-design/likes999-galaxy`.
   (Si es la primera vez, Render pide instalar su *GitHub App* y darle permiso
   sobre ese repositorio concreto.)
4. Selecciona el repositorio. Render detecta `render.yaml` en la raíz y previsualiza
   **1 servicio web** (`likes999-galaxy`, *free*, Oregón).

### Paso 2 — Rellenar el secreto que Render no genera

En la pantalla del Blueprint, Render marca como *pendientes* las variables
declaradas con `sync: false`:

| Variable | Acción |
|---|---|
| `LIKES999_ADMIN_PASSWORD_HASH` | Pega el hash del **Paso 0**. |

`LIKES999_API_KEY_PEPPER` y `LIKES999_SESSION_SECRET` **no** se piden: Render los
genera (256 bits) y no se muestran.

### Paso 3 — Aplicar y esperar el primer despliegue

1. Pulsa **Apply** / **Create Resources**.
2. Render ejecuta: `pip install --upgrade pip && pip install -r requirements.txt`
   desde `backend/`, y arranca con
   `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
3. Espera a que el *health check* (`/health`) responda 200. La primera vez tarda
   unos minutos (instala dependencias).

### Paso 4 — Verificar en producción

```bash
BASE=https://likes999-galaxy.onrender.com      # la URL que te dé Render

curl -s $BASE/health                           # {"status":"ok","dry_run":true,"provider":"simulated",...}
curl -s -o /dev/null -w '%{http_code}\n' $BASE/docs        # 404 (cerrado en producción)
curl -s -o /dev/null -w '%{http_code}\n' $BASE/api/metrics # 401 (exige API key)
curl -s -o /dev/null -w '%{http_code}\n' $BASE/portal      # 200 (público, solo lectura)
```

Las credenciales del panel son **usuario `admin`** + **la contraseña que usaste
en el Paso 0** (Basic Auth en `/admin`).

### Paso 5 — Redepliegues

Con `autoDeployTrigger: off`, un push **no** despliega solo. Para publicar un
cambio: *Dashboard → tu servicio → Manual Deploy → Deploy latest commit*. Si
prefieres que despliegue sólo cuando pase el CI, cambia en `render.yaml`
`autoDeployTrigger: "off"` por `"checksPass"` y vuelve a aplicar el Blueprint.

### Advertencias honestas

1. **El servicio gratuito se duerme a los 15 minutos** sin tráfico; el primer
   acceso tras dormir tarda ~1 minuto.
2. **El sistema de archivos es efímero** en el plan gratuito: `likes999.db`
   (solicitudes, clientes, auditoría) **se pierde** en cada reinicio o
   redespliegue. Es una limitación del plan, no un error. Para persistencia real
   hay que implementar `PostgresRepository` (hoy no existe) y usar Render Postgres.
3. **El envío real de likes sigue deshabilitado**: un despliegue correcto
   **no** convierte esto en un despachador. Sólo gestiona, valida y audita.

---

## 4. Estado final

| Elemento | Valor |
|---|---|
| Commit publicado (consolidado) | `bb4ea211cd9462c7a8923ce6f3d57624fb5473e9` |
| SHA-256 de este informe | ver la línea `docs/MISSION74_GITHUB_PUSH.md` en `docs/SHA256SUMS.txt` |
| Rama remota | `main` (repositorio **privado**) |
| Rama local | `feature/galaxy-profile-intelligence` (siguiendo `origin/main`) |
| Árbol de trabajo | limpio (tras el commit de este documento, `dry_run=true`, `simulated`) |
| Pruebas | 2091 passed |
| Bandit | rc=0 |
| Despacho real | **DESHABILITADO** |
| Secretos en el repo | **ninguno** |
| Despliegue en Render | **no ejecutado** (lo inicia el usuario) |

El push se hizo en **dos commits** sobre `main`, para separar el código de la
documentación: `bb4ea21` (código + despliegue M67–M74) y uno posterior con este
informe, `AGENTS.md` y `SHA256SUMS.txt`. Ambos son *fast-forward*, sin reescritura
de historial ni fuerza. El tip exacto se comprueba con
`git ls-remote <remote> refs/heads/main`.

---

## 5. Qué queda pendiente

1. **Ejecutar el despliegue** en Render siguiendo §3 (acción del usuario).
2. **Persistencia real**: implementar `PostgresRepository` + Render Postgres.
3. **Decidir la IP de cliente** en el borde de Render (ver M73 §6) antes de
   fiarse del *rate-limit* por IP con cabeceras de proxy.
4. **Probar el APK en un dispositivo** y **firmar el release**.
5. **Unificar la doble fuente de migración** (`init_db` + Alembic), pendiente de M67.

---

## 6. Recomendación técnica

El repositorio está **listo y sincronizado**. El siguiente paso lo tiene el
usuario: crear el *Blueprint* en Render (§3) y verificar `/health` y `/docs`.
Antes de abrir el uso a terceros, corresponde **resolver la persistencia** y
**cerrar la prueba en dispositivo** del APK. Mientras eso no ocurra, el sistema
se entrega **funcional, verificable y honesto**: gestiona y audita solicitudes
por UID, con el envío real desactivado.
