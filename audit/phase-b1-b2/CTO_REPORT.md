# GRIID 2.0 — Cierre CTO Bloque 1 + Bloque 2

Fecha: 2026-11-25  
Rama: `integration/griid2-prep-20261122`  
Alcance: shell global, Inicio, Administración, 404, rutas canónicas y eliminación de duplicados.  
Entorno de verificación: backend `127.0.0.1:8001` + frontend Vite `127.0.0.1:5173` con base `/v2/`.

## 1. Resultado ejecutivo

Bloque 1 y Bloque 2 quedan cerrados en el shell React:

- Una sola navegación global (`AppShell`) para Inicio, Administración, 404 y páginas funcionales.
- Inicio consume datos reales de `/api/v1/v2/home` y `/api/v1/v2/tournaments`; no inventa métricas ni fechas.
- Administración es una página React real, con login de operador, métricas de base de datos, usuarios, moderación y auditoría.
- Las rutas antiguas redirigen a la ruta canónica conservando query string.
- Se eliminaron las páginas React duplicadas de Administración, NotFound y el `Layout` antiguo.
- La capa Stitch se conserva como fuente de fidelidad visual para las rutas que todavía no tienen página React nativa; no se reescribieron 54 pantallas en este bloque.

## 2. Qué se encontró

### Repo `likes999-galaxy`

- Monorepo con backend FastAPI (`backend/`) y SPA React/Vite (`frontend/`).
- El backend expone API v2 bajo `/api/v1/v2` y `/api/v2`; el health real es `GET /health` (no `/api/health`).
- La SPA monta `BrowserRouter` con `basename="/v2"`.
- Existían dos capas de UI:
  - páginas React antiguas (`pages/`, `griid/pages/`) con estilos legacy;
  - páginas Stitch (`frontend/src/stitch/*.html`) servidas mediante `StitchFrame`/iframe.
- Había duplicados de Administración y NotFound, y rutas alias que renderizaban una segunda copia en lugar de redirigir.

### Render

- El servicio actual sigue separado del VPS y no se tocó en este bloque.
- La app local reproduce el contrato de Render: FastAPI + SPA, health, sesión, admin y base de datos.
- Variables relevantes para el despliegue siguen siendo las documentadas en `docs/` (`LIKES999_*`, `DATABASE_URL`, `SESSION_SECRET`, etc.).

### VPS `64.225.121.178`

- No se modificó `agente.griid.online`, `/srv/griid-ai-agente` ni `grid-ai-studio`.
- Este bloque se ejecutó en el workspace de integración; la migración de Render al VPS queda como siguiente fase de infraestructura, no como cambio de este cierre visual.

## 3. Cambios principales

### Shell y navegación

- `frontend/src/components/navigation/AppShell.tsx`
  - Navegación de escritorio, drawer/mobile y barra inferior.
  - Estado activo por ruta.
  - Modo `admin` con rail de Administración y chip de rol.
- `frontend/src/components/navigation/navigation.ts`
  - Navegación primaria, secundaria y secciones de admin.
- `frontend/src/App.tsx`
  - Rutas canónicas y redirecciones con query string.
  - `/buscar` → `/explorar/buscar`
  - `/publicaciones` → `/explorar/publicaciones`
  - `/videos` → `/explorar/videos`
  - `/perfiles` y `/comunidad/personas` → `/directorio`
  - `/posts/:id` → `/p/:id`
  - `/perfil` → perfil del usuario o `/entrar`
  - `/monedas` → `/wallet`
  - `/cuenta/feed` → `/comunidad`
  - `/cuenta/perfil` → `/cuenta`
- Páginas eliminadas por duplicadas y sin uso:
  - `frontend/src/components/Layout.tsx`
  - `frontend/src/pages/Admin.tsx`
  - `frontend/src/pages/NotFound.tsx`
  - `frontend/src/griid/pages/Admin.tsx`
  - `frontend/src/griid/pages/NotFound.tsx`

### Inicio

- `frontend/src/features/home/HomePage.tsx`
  - Feed real de `/api/v1/v2/home`.
  - Torneos reales de `/api/v1/v2/tournaments`.
  - Hero del torneo con fecha segura (`Fecha por confirmar` si no hay fecha).
  - Skeletons de carga.
  - Estado `GRIID • ACTIVA`.
  - Historias, rail de torneos, filtros y feed con assets reales.
- `frontend/src/features/home/HomePage.module.css`
  - Hero responsive, CTA, estados, skeletons, ajustes 640/1024 px.

### Administración

- `frontend/src/features/admin/AdminPage.tsx`
  - Login con `api.adminLogin`.
  - Sesión admin con CSRF.
  - Panel de control: métricas reales de `/api/v1/v2/admin/metrics`.
  - Usuarios: búsqueda, silenciar y quitar verificación contra API.
  - Moderación: reportes reales y resolución.
  - Auditoría: últimas acciones reales.
  - Bloqueo si `must_change_password`.
  - Logout.
- `frontend/src/features/admin/AdminPage.module.css`
  - Layout responsive, métricas 2/3/4 columnas, tablas y pestañas móviles 2×2.

### 404 y fundamentos

- `frontend/src/features/not-found/NotFoundPage.tsx` + CSS.
- `frontend/src/components/foundation/Badge.tsx` + CSS.

## 4. Pruebas y estado en vivo

### Backend real

```text
GET /health                                  -> HTTP 200
{"status":"ok","app":"GRIID","version":"0.6.0","provider":"simulated","dry_run":true}

GET /api/v1/v2/home                          -> HTTP 200
Feed con post oficial real (id=6).

GET /api/v1/v2/tournaments                   -> HTTP 200
1 torneo real: copa-cto-local, 16 cupos, 2026-11-29T18:00:00+00:00
```

Métricas de administración leídas con la sesión real del navegador:

```json
{"users":12,"posts":10,"comments":6,"stories":6,"conversations":0,"messages":0,"tournaments":1,"tickets":0,"open_tickets":0,"rewards":0,"redemptions":0,"reports":0,"open_reports":0,"credits_total":0,"payments":"off","checkout_enabled":false}
```

### Redirecciones verificadas en navegador

```text
/v2/buscar?q=nova                 -> /v2/explorar/buscar?q=nova
/v2/posts/6?x=1                  -> /v2/p/6?x=1
/v2/perfiles?tab=all             -> /v2/directorio?tab=all
/v2/comunidad/personas?q=zeta    -> /v2/directorio?q=zeta
```

### Build y tipos

```text
npx tsc --noEmit                 -> rc=0
npm run build                    -> rc=0
dist/assets/index-D0ncdTLS.css   -> 103.24 kB
dist/assets/index-BeisqoCX.js    -> 2,144.46 kB
```

### Pruebas backend relevantes

```text
pytest -q \
  tests/test_m20_admin_audit.py \
  tests/test_m73_render_deploy.py \
  tests/test_m98_env_parsing_robust.py \
  tests/test_operator_auth.py \
  tests/test_m110_canonical_routes.py \
  tests/test_m112_griid2_navigation.py \
  tests/test_m92_visual_polish.py \
  tests/test_m115_noir_visual_integration.py

132 passed
```

### Evidencia visual

En `audit/phase-b1-b2/evidence-cto/`:

- `home-390x844-final.png`
- `home-768x1024-final.png`
- `home-1366x900-final.png`
- `home-1900x1080.png`
- `admin-login-1900x1080.png`
- `admin-overview-1900x1080.png`
- `admin-users-1900x1080.png`
- `admin-reports-1900x1080.png`
- `admin-audit-1900x1080.png`
- `admin-390x844.png`
- `notfound-390x844.png`
- `notfound-1900x1080.png`

## 5. Riesgos y siguiente bloque

- Las rutas Stitch siguen usando `StitchFrame` (iframe) para no romper 54 pantallas en un solo cambio. La siguiente fase debe migrar módulo por módulo a páginas React nativas, empezando por Explorar y Directorio.
- La migración Render → VPS no se ejecutó aquí. El servicio local valida el contrato; el corte de DNS/proxy y la migración de datos requieren una ventana de infraestructura separada y respaldo en `/srv/backups/`.
- No se deben introducir cifras demo en superficies nuevas. Las métricas del panel salen de la base; el seed local de 12 usuarios es de desarrollo y debe permanecer desactivado en producción.

## 6. Cómo seguir trabajando

Backend local:

```bash
cd backend
/workspace/project/repo/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Frontend local:

```bash
cd frontend
npm run dev
# abrir http://127.0.0.1:5173/v2/
```

Antes de cada cierre de bloque:

```bash
cd frontend && npx tsc --noEmit && npm run build
cd backend && /workspace/project/repo/.venv/bin/pytest -q tests/test_m110_canonical_routes.py tests/test_m112_griid2_navigation.py tests/test_operator_auth.py
```
