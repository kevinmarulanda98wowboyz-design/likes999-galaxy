# Render legado — inventario y respaldo

> **Actualización 2026-11-22:** decisión oficial de Kevin: Render **no se
> elimina**. Se conserva como infraestructura histórica y alternativa futura.
> Solo se elimina la dependencia automática de LIKES999. El plan vigente está en
> `docs/RENDER_LEGACY_REUSE.md`; la comprobación de independencia está en
> `docs/RENDER_INDEPENDENCE_CHECKLIST.md`.
>
> Estado: **auditoría y respaldo completados**. Render sigue existiendo; no se ha
> eliminado ni suspendido nada. Auto-Deploy y Auto-Sync están desactivados; el
> repositorio sigue conectado y la revisión de Deploy Hooks queda pendiente de
> dashboard. El VPS es la única producción efectiva de `griid.online`.
>
> Fecha de auditoría: 2026-11-22 (UTC).  
> Repositorio: `kevinmarulanda98wowboyz-design/likes999-galaxy`.  
> Fase 7A de seguridad: ver `docs/SECURITY_ROTATION_2026-11-22.md`.

## 1. Identificador proporcionado

El identificador `tea-dbhr2p4s728c73dda040` **no es un env group**: es el
owner/team de Render (`My Workspace`). El único env group visible es
`Cale API 3` (`evg-dbl95b3ncjis73d5cdqg`), vinculado a `IAN-Inteligence-`, no a
LIKES999.

## 2. Inventario de recursos Render

### Servicios

| Servicio | ID | Tipo | Repo | Rama | Auto-deploy |
|---|---|---|---|---|---|
| `likes999-galaxy` | `srv-dbhrdbkipgvc73dhkerg` | `web_service` | `likes999-galaxy` | `main` | `yes` / `checksPass` |
| `IAN-Inteligence-` | `srv-dbl4g81srm7s738pg0s0` | `web_service` | `IAN-Inteligence-` | `main` | `yes` / `commit` |
| `escuta-ai` | `srv-dbr2290n74is73d3lfp0` | `static_site` | `escuta-ai` | `main` | `yes` / `commit` |

Solo `likes999-galaxy` pertenece a GRIID. Los otros dos servicios son proyectos
distintos y no se incluyen en el respaldo de secretos de GRIID.

### Servicio `likes999-galaxy`

| Campo | Valor |
|---|---|
| ID | `srv-dbhrdbkipgvc73dhkerg` |
| Runtime | `python` |
| Región | `oregon` |
| Plan | `free` |
| Root directory | `backend` |
| Build command | `pip install --upgrade pip && pip install -r requirements.txt` |
| Start command | `gunicorn app.main:app --worker-class uvicorn.workers.UvicornWorker --workers 2 --bind 0.0.0.0:$PORT --timeout 120 --graceful-timeout 30 --access-logfile -` |
| Health check | `/health` |
| URL Render | `https://likes999-galaxy.onrender.com` |
| Auto-deploy | `yes` |
| Trigger | `checksPass` |
| Suspendido | No |
| Último deploy live | `9abddab52f94095e747b0b97b793c8451cfb011e` — 2026-11-09 |
| Estado del deploy | `live`, pero **no corresponde al `main` actual** |

### Blueprint

| Campo | Valor |
|---|---|
| Nombre | `Likesgalaxy999` |
| ID | `exs-dbhrbhbbc2fs73a3tthg` |
| Repo | `likes999-galaxy` |
| Rama | `main` |
| Path | `render.yaml` |
| Auto-sync | `true` |
| Estado | `in_sync` |
| Último sync | 2026-11-03 |

### Dominios personalizados de Render

| Dominio | Tipo | Estado |
|---|---|---|
| `griid.online` | apex | `unverified` |
| `www.griid.online` | subdomain | `unverified` |

El DNS público apunta al VPS, no a Render. Los dominios se conservan declarados
en Render como configuración histórica; no se retiran en esta fase y el DNS no
se toca.

### Otros recursos

| Recurso | Resultado |
|---|---|
| Background workers | Ninguno |
| Cron jobs | Ninguno |
| Discos persistentes | Ninguno |
| PostgreSQL | Ninguno |
| Redis | Ninguno |
| Key Value | Ninguno |
| Env groups | `Cale API 3`, vinculado a IAN; no a LIKES999 |
| Proyectos | `IAN AI` |
| Blueprints | `Likesgalaxy999`, `escuta-ai` |
| Deploy hooks | No expuestos por la API consultada (`404`) |

## 3. Variables del servicio `likes999-galaxy`

La API devolvió **25 variables** con valor. Se clasificaron **3 como secretas**
y **22 como configuración**.

### Secretas

- `LIKES999_ADMIN_PASSWORD_HASH`
- `LIKES999_API_KEY_PEPPER`
- `LIKES999_SESSION_SECRET`

### Configuración

- `LIKES999_ADMIN_USERNAME`
- `LIKES999_ADSTERRA_CONTAINER`
- `LIKES999_ADSTERRA_INVOKE_URL`
- `LIKES999_ADS_ENABLED`
- `LIKES999_ALLOWED_REGIONS`
- `LIKES999_AUTO_MIGRATE`
- `LIKES999_DATABASE_URL`
- `LIKES999_DEMO_SEED`
- `LIKES999_DRY_RUN`
- `LIKES999_ENABLE_API_DOCS`
- `LIKES999_ENV`
- `LIKES999_FORWARDED_FOR_HOPS`
- `LIKES999_PAYMENTS_ENABLED`
- `LIKES999_PROFILE_RESOLVER`
- `LIKES999_PROFILE_SOURCE`
- `LIKES999_PROVIDER`
- `LIKES999_SANDBOX_DISPATCH_ENABLED`
- `LIKES999_SESSION_COOKIE_SECURE`
- `LIKES999_TEST_MODE`
- `LIKES999_TRUST_FORWARDED_FOR`
- `LIKES999_WEBHOOKS_ENABLED`
- `PYTHON_VERSION`

Los valores no se reproducen en este documento.

### Variables declaradas en `render.yaml` que no están en el servicio live

- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`
- `LIKES999_PAYPAL_BASE_URL`
- `LIKES999_PRIVACY_CONTACT`
- `LIKES999_PRIVACY_CONTROLLER`
- `LIKES999_PROFILE_API_BASE_URL`
- `LIKES999_PROFILE_API_KEY`
- `PAYPAL_CLIENT_ID`
- `PAYPAL_CLIENT_SECRET`

`render.yaml` también declara dos veces `LIKES999_PAYMENTS_ENABLED` y
`LIKES999_PAYPAL_BASE_URL`. Es una deuda histórica del Blueprint; no se ha
modificado en esta fase.

## 4. Comparación Render vs VPS

Comparación por SHA-256 contra el entorno real del contenedor
`likes999-backend`; no se copiaron valores.

| Resultado | Cantidad |
|---|---:|
| Variables en Render | 25 |
| Variables en el contenedor VPS | 25 |
| Coinciden | 18 |
| Difieren | 4 |
| Solo en Render | 3 |
| Solo en VPS | 3 |

### Coinciden (18)

- `LIKES999_ADMIN_USERNAME`
- `LIKES999_ADS_ENABLED`
- `LIKES999_ALLOWED_REGIONS`
- `LIKES999_AUTO_MIGRATE`
- `LIKES999_DEMO_SEED`
- `LIKES999_DRY_RUN`
- `LIKES999_ENABLE_API_DOCS`
- `LIKES999_ENV`
- `LIKES999_FORWARDED_FOR_HOPS`
- `LIKES999_PAYMENTS_ENABLED`
- `LIKES999_PROFILE_RESOLVER`
- `LIKES999_PROFILE_SOURCE`
- `LIKES999_PROVIDER`
- `LIKES999_SANDBOX_DISPATCH_ENABLED`
- `LIKES999_SESSION_COOKIE_SECURE`
- `LIKES999_TEST_MODE`
- `LIKES999_TRUST_FORWARDED_FOR`
- `LIKES999_WEBHOOKS_ENABLED`

### Difieren

- `LIKES999_API_KEY_PEPPER`
- `LIKES999_DATABASE_URL`
- `LIKES999_SESSION_SECRET`
- `PYTHON_VERSION`

`LIKES999_API_KEY_PEPPER` y `LIKES999_SESSION_SECRET` deben ser independientes
entre entornos. `LIKES999_DATABASE_URL` difiere por la ruta SQLite del VPS.
`PYTHON_VERSION` puede variar por la imagen; no es un secreto.

### Solo en Render

- `LIKES999_ADMIN_PASSWORD_HASH`
- `LIKES999_ADSTERRA_CONTAINER`
- `LIKES999_ADSTERRA_INVOKE_URL`

### Solo en VPS

- `LIKES999_ADMIN_PASSWORD`
- `LIKES999_GIT_COMMIT`
- `RENDER_GIT_COMMIT`

`RENDER_GIT_COMMIT` y `LIKES999_GIT_COMMIT` tienen el mismo valor en el VPS. El
compose del VPS los mapea explícitamente; no hay llamada a Render.

### Hallazgos de seguridad

- El VPS usa `LIKES999_ADMIN_PASSWORD` en texto plano; Render usa
  `LIKES999_ADMIN_PASSWORD_HASH`. No se debe copiar ninguno de los dos.
- `LIKES999_ADSTERRA_*` existe en Render pero no en el VPS. Las funciones de
  anuncios están apagadas; no es un bloqueo de producción.
- No se copió ninguna variable al VPS.

## 5. Respaldo cifrado

| Elemento | Valor |
|---|---|
| Formato | GPG simétrico, AES-256 |
| Archivo | `/workspace/project/render-retirement-2026-11-22/encrypted/likes999-render-retirement-2026-11-22.tar.gz.gpg` |
| SHA-256 | `054db0a3e6dee3e1fb21b418ec491dc144b8e900932fc306422dd540fdc2d17e` |
| Passphrase | Custodiada por Kevin fuera del respaldo, en un gestor seguro |
| Manifiesto | 21 archivos verificados con `sha256sum -c` |
| Prueba de descifrado | Correcta; no se revelaron valores |
| Variables detectadas | 25 |
| Variables con valor recuperado | 25 |
| Secretos recuperables | 3 de 3 |
| Secretos no recuperables | 0 |
| Deploy hooks recuperados | 0; la API no expone ese endpoint |

El respaldo contiene los valores reales de las 25 variables del servicio, el
detalle del servicio, dominios, Blueprint, historial de deploys y la comparación
con el VPS. **No contiene** los valores del env group `Cale API 3` de IAN.

## 6. Recursos que deben conservarse

- El archivo cifrado y su passphrase separada.
- El `render.yaml` histórico y este documento.
- El historial de deploys de Render mientras se valida la retirada.
- La configuración del VPS: `.vps/.env`, `.vps/docker-compose.yml`,
  `.vps/data/likes999.db`, certificados y configuración de `griid-edge`.
- Los respaldos existentes en `/srv/backups`.
- Los registros DNS actuales y los certificados Let's Encrypt.

## 7. Recursos que se conservan

La decisión oficial es **no eliminar Render**. Se conservan:

1. Cuenta y owner de Render.
2. Servicio `likes999-galaxy`.
3. Blueprint `Likesgalaxy999`.
4. Variables y configuración.
5. Dominios declarados.
6. Historial de deploys.
7. Entorno GitHub `main - likes999-galaxy`.
8. Servicios `IAN-Inteligence-` y `escuta-ai`.

Solo se desactiva la dependencia automática de LIKES999. El plan vigente está en
`docs/RENDER_LEGACY_REUSE.md`.

## 8. Limitaciones

- La API de Render no expone deploy hooks en los endpoints consultados.
- No se exportaron logs de Render.
- El env group `Cale API 3` pertenece a IAN y no se incluyó.
- La API key y algunos valores ajenos quedaron visibles durante la sesión de
  auditoría; deben rotarse por seguridad. No se reproducen aquí.
- No se modificó DNS, VPS, base de datos, código ni configuración de producción.

## 9. Procedimiento de recuperación

1. Recuperar la passphrase desde el gestor seguro de Kevin.
2. Descifrar:

   ```bash
   gpg --decrypt likes999-render-retirement-2026-11-22.tar.gz.gpg \
     > likes999-render-retirement-2026-11-22.tar.gz
   ```

3. Extraer en un directorio privado y verificar `MANIFEST.sha256`.
4. No copiar variables al VPS sin comparar y obtener autorización.
5. Si se perdió la passphrase, el respaldo no se puede recuperar.

## 10. Plan vigente: desacoplar sin destruir

El plan histórico de retirada queda sustituido por la decisión oficial de
conservar Render. El procedimiento vigente, con operaciones exactas y
consecuencias, está en `docs/RENDER_LEGACY_REUSE.md`.

Resumen:

1. Desactivar Auto-Sync del Blueprint.
2. Desactivar Auto-Deploy del servicio.
3. Revocar Deploy Hooks de producción.
4. Desconectar GitHub de LIKES999.
5. Conservar servicio, Blueprint, variables, dominios e historial.
6. No suspender, no eliminar y no tocar DNS/VPS/DB.
7. Verificar que `griid.online` siga en el VPS y que Render no reciba deploys
   automáticos.
