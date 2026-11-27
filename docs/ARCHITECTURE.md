# GRIID 2.0 — Arquitectura

**Última actualización:** 2026-11-22
**Commit de referencia:** `24682bd`
**Alcance:** arquitectura real del repositorio; no incluye funcionalidades que
solo estén planificadas.

---

## 1. Vista general

GRIID 2.0 es un **monolito FastAPI** que sirve:

- páginas HTML generadas en Python (`HTMLResponse`);
- una API JSON bajo `/api/*` y su alias versionado `/api/v1/*`;
- una consola móvil, un feed social, perfiles, páginas de comunidad y un panel
  administrativo.

No hay SPA, no hay Jinja2 y no hay un paso de build de frontend. El CSS se
compone en una hoja compartida y cada página se construye con funciones Python
que escapan los valores dinámicos. Esta decisión reduce dependencias y mantiene
la CSP cerrada por defecto, a costa de que `main.py` sea un enrutador grande.

```text
Navegador / Android / Bot
          │
          ▼
┌──────────────────────────────────────────────────────────────┐
│ FastAPI (backend/app/main.py)                                │
│  middleware: GZip, CSP + cabeceras, versión de API, test-mode │
│  rutas HTML, API JSON, admin, portal, vendedores              │
└───────────────┬──────────────────────────────────────────────┘
                │
     ┌──────────┼──────────────────────────────┐
     ▼          ▼                              ▼
┌──────────┐ ┌────────────────────┐  ┌─────────────────────────┐
│ Páginas  │ │ Dominio social     │  │ Verificación/proveedores│
│ chrome,  │ │ social_feed,       │  │ service, repository,    │
│ galaxy_*,│ │ social_graph,      │  │ providers, verification,│
│ feed,    │ │ credits, missions, │  │ galaxy, player_profile, │
│ community│ │ clips, moderation  │  │ catalog, evidence       │
└────┬─────┘ └─────────┬──────────┘  └───────────┬─────────────┘
     │                 │                         │
     └─────────────────┴──────────┬──────────────┘
                                  ▼
                    ┌──────────────────────────┐
                    │ SQLAlchemy + SQLite      │
                    │ db.py / Alembic          │
                    │ (Postgres NO implementado)│
                    └──────────────────────────┘
```

---

## 2. Capas y responsabilidades

### 2.1 Entrada y enrutado

`backend/app/main.py` es el punto de entrada. Define la app FastAPI, monta los
middlewares, registra las rutas y compone las respuestas. Es deliberadamente el
único enrutador: no hay blueprints separados.

Responsabilidades:

- resolver la sesión de cuenta (`griid_sid`) y la sesión de vendedor;
- aplicar límites públicos de lectura/escritura por IP;
- aplicar CSRF en escrituras de usuario;
- decidir qué página o API se sirve;
- inyectar el nonce CSP en las páginas que llevan script inline.

### 2.2 Presentación

| Módulo | Superficie |
|---|---|
| `chrome.py` | Hoja visual compartida, `head`, `header`, `footer`, iconos, barra inferior, componentes comunes. |
| `galaxy_app.py` | Consola de UID en `/`, `/consulta`; pantallas Inicio/Likes, hero, saldo, centro Galaxy, modales. |
| `galaxy_theme.py` | CSS específico de la consola, con ámbito `body[data-shell="app"]`. |
| `feed_page.py` | Muro social, tarjetas, compositor, reacciones, comentarios, scripts de mejora progresiva. |
| `community_pages.py` | Directorio, historial, soporte, perfil público y pestañas de perfil. |
| `profile_page.py` | Perfil privado, avatares, marcos, portadas, biografía y editores. |
| `griid2_pages.py` | Explorar, misiones, notificaciones, torneos, recompensas y servicios. |
| `account_page.py` | Alta, acceso, panel de cuenta, envío y modal de anuncio. |
| `settings_page.py` | Ajustes y accesos secundarios. |
| `sessions_page.py` | Sesiones activas del usuario. |
| `plans_page.py` | Planes y estado de pago. |
| `hall_of_fame_page.py` | Podio, marcos y modal de video del Salón de la Fama. |
| `galaxy_web.py` | Adaptador del panel de vendedores; no es una segunda consola. |

Regla: una página no declara su propia paleta ni una segunda hoja global. Usa
`chrome.PREMIUM_STYLE` y, si necesita reglas propias, las añade con ámbito.

### 2.3 Dominio social

| Módulo | Responsabilidad |
|---|---|
| `social_feed.py` | Publicar, listar, borrar, comentar, reaccionar, guardar, compartir; validación de media y reglas de honestidad. |
| `social_graph.py` | Seguir/dejar de seguir, contadores y relaciones. |
| `moderation.py` | Filtro de contenido puro; devuelve un código de bloqueo o `None`. |
| `notifications.py` | Avisos derivados de acciones reales; no inventa eventos. |
| `ticker.py` | Actividad reciente anonimizada. |
| `credits.py` | Saldo, libro de movimientos, anuncios recompensados, deducción atómica. |
| `missions.py` | Catálogo de misiones y progreso medido desde hechos existentes. |
| `clips.py` | Semana ISO del clip, ranking y cierre semanal. |
| `ranks.py` | Rango de actividad del usuario. |
| `referrals.py` | Enlaces, activación y comisiones de referidos. |
| `uploads.py` | Validación por magic bytes, nombre generado por el servidor. |
| `history.py` | Historial de solicitudes y movimientos para la cuenta. |
| `search_page.py` | Búsqueda unificada de páginas, herramientas, objetos y personas. |
| `banners.py`, `ads.py` | Slots propios y unidades de red; apagados o etiquetados. |
| `hall_of_fame.py` | Cálculo del podio desde actividad real. |

### 2.4 Verificación y proveedores

| Módulo | Responsabilidad |
|---|---|
| `service.py` | Orquestación de solicitudes, deduplicación, límites y auditoría. |
| `repository.py` | Repositorio SQLite; `PostgresRepository` existe pero lanza `RepositoryNotImplemented`. |
| `providers/` | Adaptadores de perfil/likes; `simulated` es el único activo. |
| `providers/gateway.py` | Política fail-closed de capacidades, coste y reintentos. |
| `verification.py`, `verification_service.py` | Observaciones, elegibilidad y veredictos honestos. |
| `galaxy.py`, `player_profile.py`, `catalog.py` | Perfil normalizado, catálogo y caché acotada. |
| `profile_source.py` | Fuente `offline-sample` o `remote-http`; nunca inventa campos. |
| `evidence.py`, `dispatch_state.py`, `result_taxonomy.py` | Evidencia tipada, estado de despacho y taxonomía de resultados. |
| `whatsapp/`, `discord_bot.py`, `webhooks.py` | Integraciones de recepción/simulación; sin despacho real. |

### 2.5 Persistencia

`backend/app/db.py` construye el motor a nivel de módulo y expone
`SessionLocal`, modelos y utilidades transaccionales. El único backend
soportado es **SQLite**; un DSN que no empiece por `sqlite` se rechaza con
`UnsupportedDatabaseError` antes de que el proceso arranque.

Tablas principales:

- identidad y acceso: `users`, `api_clients`, `revoked_sessions`;
- social: `social_posts`, `follows`, `post_comments`, `post_likes`,
  `post_saves`, `post_shares`, `notifications`;
- economía: `credit_ledger`, `mission_claims`, `ad_claims`,
  `clip_week_winners`, `referral_events`;
- operación: `like_requests`, `audit_events`, `order_events`,
  `public_submissions`;
- verificación: `followers`, `follower_events`, `counter_observations`;
- integraciones: `whatsapp_identities`, `whatsapp_events`;
- protección: `rate_limit_counters`, `moderation_actions`.

Alembic vive en `backend/alembic/`. `app/auto_migrations.py` decide entre
`upgrade`, `stamp` o `skipped`; nunca aplica un `upgrade` a ciegas sobre una base
poblada sin sello. `LIKES999_AUTO_MIGRATE` está apagado en tests y encendido en
el despliegue que lo necesite.

### 2.6 Seguridad

- Sesión de cuenta: cookie firmada `griid_sid`; el servidor revalida y puede
  revocar sesiones en `revoked_sessions`.
- Escrituras de usuario: token CSRF además de la sesión.
- API de datos: `X-API-Key` o `Authorization: Bearer`; roles `viewer`,
  `operator`, `admin`.
- Panel `/admin`: HTTP Basic.
- Rate limit público: ventana fija persistida en `rate_limit_counters`, con
  respaldo por proceso solo si la base falla.
- Cabeceras: CSP por respuesta con nonce, `X-Frame-Options`, `nosniff`,
  `Referrer-Policy`; HSTS solo si el operador lo activa bajo HTTPS.
- Secretos: variables de entorno; nunca en el repositorio.

---

## 3. Flujo de una página HTML

```text
GET /perfiles
  │
  ├─ middleware: nonce CSP, cabeceras, GZip
  ├─ main.profiles_endpoint
  │    ├─ _public_limit(read)
  │    ├─ _account_user() -> usuario o None
  │    ├─ social_feed / missions / referrals / notifications
  │    └─ galaxy_app.profiles_page(...)
  │         ├─ chrome.head() + chrome.header()
  │         ├─ secciones y componentes
  │         └─ chrome.footer()
  └─ HTMLResponse
```

La página no consulta la base por su cuenta: recibe datos ya resueltos por
`main` y los pinta. Esa separación permite probar la vista sin levantar una base
completa y evita dos fuentes de verdad para el mismo dato.

---

## 4. Rutas y superficies

### Consola y perfiles

| Ruta | Función |
|---|---|
| `/` | Consola principal; `home` en el enrutador. |
| `/index`, `/galaxy` | Alias con redirección 308 a `/`. |
| `/consulta` | La misma consola, enfocada a consultar un UID. |
| `/perfiles` | Perfil de la cuenta con sesión; ficha de invitado sin sesión. |
| `/u/{user_id}` | Perfil público de otra cuenta. |
| `/directorio` | Directorio de cuentas oficiales verificadas. |
| `/historial` | Solicitudes y movimientos de la propia cuenta. |
| `/soporte` | FAQ y estado real del proveedor. |
| `/buscar` | Búsqueda unificada. |
| `/herramientas` | Utilidades y accesos. |

### Social y GRIID 2.0

| Ruta | Función |
|---|---|
| `/comunidad` | Muro completo; pestañas Feed general / Videos / Comunicados. |
| `/cuenta/feed/*` | Publicar, subir imagen/clip, borrar, reaccionar, guardar, compartir, comentar. |
| `/explorar` | Buscador, chips, cuentas oficiales, clips recientes y accesos. |
| `/publicar` | Redirección 303 al compositor de Comunidad. |
| `/monedas` | Redirección 303 al monedero en `/cuenta`. |
| `/misiones` | Misiones diarias, semanales y mensuales. |
| `/recompensas` | Saldo, misiones y accesos de recompensa. |
| `/notificaciones` | Avisos derivados de acciones reales. |
| `/torneos` | Estado honesto: no hay torneos registrados. |
| `/servicios` | Accesos secundarios. |

### Cuenta y administración

| Ruta | Función |
|---|---|
| `/cuenta`, `/cuenta/entrar`, `/cuenta/registro` | Alta, acceso y panel. |
| `/cuenta/perfil` | Edición de perfil, avatar, marco, portada, bio y datos. |
| `/cuenta/ajustes`, `/cuenta/sesiones` | Ajustes y sesiones. |
| `/cuenta/envio` | Envío con créditos y confirmación simulada. |
| `/portal` | Flujo anónimo de solicitud y consulta por token. |
| `/vendedores` | Panel B2B con API Key propia. |
| `/admin` | Panel administrativo con Basic. |
| `/api/*`, `/api/v1/*` | API JSON; `/api/v1` es el prefijo canónico. |

---

## 5. Frontend y entrega de HTML

- Cada página devuelve un documento completo; no hay hidratación de SPA.
- El JavaScript es mínimo y va en un único `<script nonce>` por página cuando
  hace falta (consola, feed, modales).
- Los valores dinámicos se escriben con `textContent`/`setAttribute`, no con
  `innerHTML` sobre datos del backend.
- La media se sirve desde `/static/uploads/`; el nombre lo genera el servidor y
  el tipo se decide por bytes, no por extensión. El directorio físico se
  configura con `LIKES999_UPLOADS_DIR`: vacío usa
  `backend/app/static/uploads`; en el VPS se apunta a `/data/uploads`, dentro
  del volumen persistente y con UID/GID `10001`. La app valida y crea ese
  directorio en el arranque; el import solo calcula la ruta. Las URLs públicas
  no cambian.
- El CSS compartido está en `chrome.PREMIUM_STYLE`; la consola añade
  `galaxy_theme.CONSOLE_CSS` con ámbito. Los tests verifican que no se carguen
  dos hojas rivales.

---

## 6. Despliegue

### Contenedor

`Dockerfile` usa `python:3.13-slim`, instala `backend/requirements.txt`, copia
`app`, `catalog`, `alembic.ini` y `alembic`, y arranca:

```text
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

`docker-compose.yml` publica solo `127.0.0.1:8000`, usa un volumen para
`/data` y exige los secretos por entorno.

### VPS

El VPS es la **única infraestructura oficial de producción** de `griid.online`.
El despliegue documentado actual es:

- host: `64.225.121.178`;
- directorio: `/srv/likes999-galaxy`;
- contenedor: `likes999-backend`;
- dominio: `griid.online`;
- script: `scripts/deploy-vps.sh`.

El script exige la rama de producción viva en el VPS
(`integration/griid2-fase3.5`, configurable con `DEPLOY_BRANCH`), árbol limpio y
`GRIID_SSH_KEY`; reconstruye la clave en un temporal, la destruye al salir y
verifica `/health` contra el SHA. El compose específico del VPS
(`.vps/docker-compose.yml`) no está versionado en este árbol: es una dependencia
del host y debe conservarse allí.

### Render — legado conservado

`render.yaml` sigue en el repositorio como Blueprint histórico/alternativo:
runtime Python, `rootDir: backend`, `branch: main`, SQLite efímero y secretos
generados o pedidos en el Dashboard. **No es producción.**

Estado oficial desde 2026-11-22:

- VPS = única producción;
- Render = infraestructura secundaria conservada para reutilización manual;
- `autoSync: false`;
- `autoDeployTrigger: off`;
- servicio no suspendido;
- 25 variables, dominios e historial conservados;
- sin automatismos conectados al repositorio.

La desconexión del repositorio y la revisión de Deploy Hooks requieren el
dashboard de Render; si no se completan, quedan documentadas como pendientes.
No se debe asumir que Render y el VPS sirven el mismo commit: se comprueba con
`/health`. Ver `docs/RENDER_LEGACY_REUSE.md`.

---

## 7. Observabilidad y diagnóstico

- `/health`: estado, versión, `revision`, proveedor, `dry_run` y backend de base.
- `/healthz`, `/ping`: sondas baratas sin tocar la base.
- `<meta name="likes999-build">`: marcador de build en el HTML.
- `Cache-Control: no-store` en HTML: evita que una página con nonce viejo se
  reutilice tras un despliegue.
- Logs de API versioning: solo método, ruta, reemplazo y estado; nunca cabeceras
  ni cuerpo.

Ante “no veo el diseño nuevo”, el orden es:

1. `curl -s https://griid.online/health` y comparar `revision`;
2. `curl -s https://griid.online/ | grep likes999-build`;
3. solo si ambos coinciden, investigar caché o cliente.

---

## 8. Límites arquitectónicos actuales

- SQLite y un solo host; no hay Postgres operativo ni Redis.
- No hay cola distribuida ni workers separados; el trabajo en segundo plano vive
  en el proceso o en tablas.
- No hay CDN ni almacenamiento de objetos: las subidas van al disco local.
- No hay motor de torneos, visor de historias efímeras ni reproducción 9:16
  forzada.
- No hay proveedor real de likes ni cobro real.
- `main.py` concentra demasiadas rutas; una futura separación en routers es una
  decisión de arquitectura, no un cambio que deba hacerse por impulso.

Ver `KNOWN_ISSUES.md` para el detalle y `GALAXY-CORE-ARCHITECTURE.md` para la
capa de verificación.
