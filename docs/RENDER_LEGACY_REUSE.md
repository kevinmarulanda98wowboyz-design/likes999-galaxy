# Render como infraestructura legada

> Decisión oficial: 2026-11-22.  
> Producción oficial: VPS `64.225.121.178`.  
> Render: se conserva como infraestructura histórica y alternativa futura.  

> **Estado Fase 7 (2026-11-22):** aceptada con los resultados actuales. No se
> harán más llamadas de modificación a Render. La desconexión del repositorio y
> la revisión de Deploy Hooks requieren intervención manual en el dashboard.
> Checklist de independencia: `docs/RENDER_INDEPENDENCE_CHECKLIST.md`.

> Alcance: solo `likes999-galaxy`. No se toca `IAN-Inteligence-` ni `escuta-ai`.

## 1. Decisión

Render **no se elimina**. Se conservan cuenta, servicios, Blueprints,
variables, dominios declarados, configuraciones e historial.

Lo que se elimina es la **dependencia operativa automática**:

- sin auto-deploy desde GitHub;
- sin auto-sync del Blueprint;
- sin dependencia automática GitHub–Render para LIKES999;
- sin Deploy Hooks de producción que permitan despliegues accidentales.

La desconexión física del repositorio y la revisión de Deploy Hooks quedan
pendientes de intervención manual en el dashboard; hasta entonces, la conexión
existe como configuración histórica, pero no despliega automáticamente.

El VPS sigue siendo la única producción de `griid.online`. No se modifica DNS,
no se modifica el VPS, no se modifica la base de datos y no se cambian variables
de producción.

## 1.1 Arquitectura oficial

| Componente | Rol oficial |
|---|---|
| VPS `64.225.121.178` | Única infraestructura de producción de `griid.online` |
| GitHub `likes999-galaxy` | Repositorio y control de versiones |
| OpenHands | Agente de desarrollo, auditoría y verificación |
| Render | Infraestructura secundaria conservada, sin automatismos conectados al repositorio |

Render no es producción. Se conserva para una reutilización manual futura.


## 2. Estado verificado antes de ejecutar

| Elemento | Estado |
|---|---|
| `likes999-galaxy` | `srv-dbhrdbkipgvc73dhkerg` |
| `autoDeploy` | `yes` |
| `autoDeployTrigger` | `checksPass` |
| `suspended` | `not_suspended` |
| Blueprint `Likesgalaxy999` | `exs-dbhrbhbbc2fs73a3tthg` |
| `autoSync` | `true` |
| Dominios Render | `griid.online`, `www.griid.online`, ambos `unverified` |
| DNS | VPS |
| `griid.online/health` | HTTP 200 |
| `agente.griid.online` | HTTP 200 |

## 2.1 Estado actual tras la ejecución parcial

| Elemento | Estado |
|---|---|
| Blueprint `autoSync` | `false` |
| Blueprint estado | `paused` |
| Servicio `autoDeploy` | `no` |
| Servicio `autoDeployTrigger` | `off` |
| Servicio suspendido | `not_suspended` |
| Variables | 25, conservadas |
| Dominios Render | 2, conservados |
| Historial de deploys | Conservado; último live sin cambios |
| Repositorio GitHub | Aún conectado; desconexión pendiente |
| Deploy Hooks | Pendientes de inspección en dashboard |

## 3. Operaciones exactas a ejecutar tras autorización

> **Ejecución parcial 2026-11-22:** 2.1 y 2.2 completadas y verificadas.
> 2.3 y 2.4 quedaron bloqueadas porque no hay sesión autenticada en el dashboard
> y la API pública no expone Deploy Hooks ni desconexión de repositorio. No se
> intentó ninguna alternativa no documentada.

Orden recomendado: primero Auto-Sync, después Auto-Deploy, después Deploy Hooks
y finalmente desconexión de GitHub.

### 3.1 Desactivar Auto-Sync

**API**

```http
PATCH https://api.render.com/v1/blueprints/exs-dbhrbhbbc2fs73a3tthg
Authorization: Bearer $RENDER_API_KEY
Content-Type: application/json

{"autoSync": false}
```

**Dashboard**

Blueprint `Likesgalaxy999` → Settings → Auto-Sync → Off.

**Consecuencia**

- Un push a `main` ya no sincroniza el Blueprint.
- No se recrean ni modifican recursos desde `render.yaml`.
- El servicio, las variables y el historial se conservan.
- El sync manual sigue disponible para una recuperación futura.
- Reversible con `{"autoSync": true}`.

### 3.2 Desactivar Auto-Deploy

**API**

```http
PATCH https://api.render.com/v1/services/srv-dbhrdbkipgvc73dhkerg
Authorization: Bearer $RENDER_API_KEY
Content-Type: application/json

{"autoDeployTrigger": "off"}
```

**Dashboard**

Servicio `likes999-galaxy` → Settings → Build & Deploy → Auto-Deploy → Off.

**Consecuencia**

- No se crean deploys nuevos por push ni por checks.
- El deploy live actual se conserva.
- El servicio no se reinicia ni se elimina.
- Un deploy manual sigue siendo posible si Kevin lo decide.
- Reversible con `{"autoDeployTrigger": "checksPass"}`.

### 3.3 Revocar Deploy Hooks

**Dashboard**

Servicio `likes999-galaxy` → Settings → Deploy Hook → Revoke/Delete.

La API pública consultada no expone un endpoint de Deploy Hooks.

**Estado 2026-11-22:** pendiente. No se revocó nada. Los 53 deploys históricos
no muestran ningún trigger `deploy_hook`, pero eso no prueba que no exista un
hook sin usar. La inspección requiere el dashboard.

Evidencia de consumidores revisada:

- el repositorio no contiene referencias a `RENDER_DEPLOY_HOOK` ni a Deploy
  Hooks;
- los workflows son `ci.yml` y `keepalive.yml`; `keepalive` consulta
  `https://griid.online/healthz`, que es el VPS, no Render;
- los 53 deploys históricos se reparten en `manual` (25), `new_commit` (20),
  `blueprint_sync` (6) y `rollback` (2); ninguno es `deploy_hook`;
- la lista de secretos de GitHub devolvió HTTP 403 por permisos, así que no se
  puede descartar un consumidor externo que use un secreto.

**Consecuencia**

- Las URLs de hook existentes dejan de disparar despliegues.
- El servicio, el historial y las variables se conservan.
- Un hook revocado no se recupera: si se necesita en el futuro, se crea uno
  nuevo.
- Antes de revocar hay que confirmar que ningún automatismo externo lo usa.

### 3.4 Desconectar GitHub

**Dashboard**

Servicio `likes999-galaxy` → Settings → Build & Deploy → Repository →
Disconnect.

No hay un endpoint público documentado para “desconectar repositorio”. No se
debe intentar un `PATCH` con `repo: ""` como sustituto.

**Estado 2026-11-22:** pendiente. El servicio sigue mostrando `repo:
https://github.com/kevinmarulanda98wowboyz-design/likes999-galaxy`. La
desconexión requiere el dashboard.

**Consecuencia**

- Render deja de recibir eventos de GitHub para LIKES999.
- El servicio, el deploy live, las variables y el historial se conservan.
- No se podrá desplegar desde Git hasta volver a conectar el repositorio.
- Reversible volviendo a conectar el repositorio y la rama `main`.
- La integración de otros proyectos no se toca.

### 3.5 Lo que NO se hará

- No eliminar la cuenta de Render.
- No eliminar el servicio `likes999-galaxy`.
- No eliminar el Blueprint `Likesgalaxy999`.
- No eliminar variables ni dominios declarados.
- No suspender el servicio.
- No borrar el historial de deploys.
- No eliminar el entorno GitHub `main - likes999-galaxy`.
- No modificar DNS.
- No modificar el VPS.
- No modificar bases de datos.
- No modificar contraseñas administrativas.
- No tocar `IAN-Inteligence-` ni `escuta-ai`.
- No hacer push, merge ni despliegue.

## 4. Verificación posterior

| Comprobación | Resultado esperado |
|---|---|
| `GET /v1/services/srv-dbhrdbkipgvc73dhkerg` | `autoDeployTrigger: "off"` |
| `GET /v1/services/srv-dbhrdbkipgvc73dhkerg` | `suspended: "not_suspended"` |
| `GET /v1/blueprints/exs-dbhrbhbbc2fs73a3tthg` | `autoSync: false` |
| Último deploy | Sin deploy nuevo; el live actual se conserva |
| Dashboard | Repositorio desconectado; hook revocado |
| `https://griid.online/health` | HTTP 200 |
| `https://agente.griid.online/` | HTTP 200 |
| DNS | Sin cambios; VPS |

## 5. Cómo volver a utilizar Render en el futuro

1. Confirmar que Kevin quiere usar Render como alternativa.
2. Revisar el respaldo cifrado y la configuración histórica.
3. En Render, reconectar el repositorio `likes999-galaxy`, rama `main`,
   root directory `backend`.
4. Revisar las variables del servicio: la configuración live tenía 25 variables;
   `render.yaml` declara algunas que no estaban en live y tiene duplicados.
5. Revisar que el runtime siga siendo Python y el health check `/health`.
6. Volver a activar Auto-Deploy solo si se desea: `{"autoDeployTrigger":"checksPass"}`.
7. Volver a activar Auto-Sync del Blueprint solo si se desea:
   `{"autoSync":true}`.
8. Crear un Deploy Hook nuevo solo si hace falta; el anterior no se recupera.
9. Hacer un deploy manual y verificar `/health`.
10. Si se va a usar como producción, cambiar DNS de forma controlada y con
    ventana de mantenimiento. Eso no forma parte de esta fase.

### Advertencias para una reutilización

- Render usaba SQLite sin disco persistente; no es una base de datos durable.
- Las variables de Render y del VPS son independientes; no copiar secretos sin
  revisar.
- `render.yaml` tiene variables duplicadas y variables declaradas que no estaban
  en el servicio live.
- El VPS usa `LIKES999_ADMIN_PASSWORD`; Render usaba
  `LIKES999_ADMIN_PASSWORD_HASH`. No son intercambiables sin revisar el código.
- El servicio Render live estaba en el commit `9abddab`, no en el `main` actual.

## 6. Seguridad pendiente, fuera de esta fase

- La API Key de Render expuesta debe rotarse desde el dashboard.
- El env group `Cale API 3` de IAN tiene 27 credenciales pendientes de rotación.
- El respaldo cifrado y su passphrase se conservan; no se borran.
- No se incluyen valores de credenciales en este documento.

## 7. Estado de autorización

Kevin autorizó las operaciones 2.1 a 2.4. Se ejecutaron 2.1 y 2.2. Las
operaciones 2.3 y 2.4 requieren una sesión autenticada en el dashboard de Render
o que Kevin las ejecute directamente. No se ha improvisado ninguna alternativa.

## 8. Intervención manual requerida

La Fase 7 queda aceptada con los resultados actuales. No se harán más llamadas
de modificación a Render.

Quedan dos operaciones manuales, solo en el dashboard:

1. **Deploy Hooks:** servicio `likes999-galaxy` → Settings → Deploy Hook.
   Documentar si existe, qué etiqueta tiene y qué consumidores podría tener.
   Revocar solo si se confirma que no hay consumidores necesarios.
2. **GitHub:** servicio `likes999-galaxy` → Settings → Build & Deploy →
   Repository → Disconnect. No desinstalar la GitHub App ni revocar permisos
   generales.

Hasta completarlas, el desacoplamiento es funcional pero no total. Ver
`docs/RENDER_INDEPENDENCE_CHECKLIST.md`.
