# Checklist de independencia de Render — GRIID 2.0

> Fecha: 2026-11-22.  
> Objetivo: comprobar que `griid.online` puede seguir funcionando sin Render.  
> Alcance: verificación de solo lectura. No suspender, eliminar ni modificar Render.

## Arquitectura oficial

| Componente | Rol |
|---|---|
| VPS `64.225.121.178` | Única producción de `griid.online` |
| GitHub `likes999-galaxy` | Código y control de versiones |
| OpenHands | Desarrollo, auditoría y mantenimiento |
| Render | Respaldo secundario conservado, reutilizable manualmente |

## Leyenda

- ✅ verificado
- ⏸️ pendiente de intervención manual
- ⚠️ riesgo residual
- ❌ fallo

## 1. DNS y TLS

- [x] `griid.online` resuelve a `64.225.121.178`.
- [x] `www.griid.online` resuelve a `64.225.121.178`.
- [x] `agente.griid.online` resuelve a `64.225.121.178`.
- [x] Ninguno de los tres nombres resuelve a Render.
- [x] `https://griid.online/health` valida TLS (`ssl_verify_result=0`).
- [x] `https://agente.griid.online/health` valida TLS (`ssl_verify_result=0`).

Evidencia:

```text
griid.online        -> 64.225.121.178
www.griid.online    -> 64.225.121.178
agente.griid.online -> 64.225.121.178
```

## 2. Salud de la aplicación

- [x] `https://griid.online/health` responde HTTP 200.
- [x] `revision` publicada: `24682bd`.
- [x] `https://agente.griid.online/health` responde HTTP 200.
- [ ] `/healthz` y `/ping` responden 200.
- [ ] La revisión de `/health` coincide con el commit desplegado en el VPS.
- [ ] El `<meta name="likes999-build">` coincide con `/health`.

Comandos de solo lectura:

```bash
curl -fsS https://griid.online/health
curl -fsS https://griid.online/healthz
curl -fsS https://griid.online/ping
curl -fsS https://agente.griid.online/health
```

## 3. Runtime del VPS

- [ ] Contenedor `likes999-backend` en estado `healthy`.
- [ ] `restart: unless-stopped` o política equivalente.
- [ ] Proxy inverso con upstream al contenedor del VPS.
- [ ] Sin upstream ni fallback a `onrender.com`.
- [ ] Logs sin errores de conexión a Render.
- [ ] `scripts/deploy-vps.sh` funciona sin Render.

Comandos de solo lectura:

```bash
ssh root@64.225.121.178 \
  'docker ps --filter name=likes999-backend --format "{{.Names}} {{.Status}}"'
ssh root@64.225.121.178 \
  'docker inspect likes999-backend --format "{{.HostConfig.RestartPolicy.Name}}"'
```

## 4. Datos, variables y secretos

- [x] Render conserva 25 variables.
- [ ] El VPS conserva sus variables de producción.
- [ ] La base de datos del VPS es persistente.
- [ ] Existe respaldo reciente de la base del VPS.
- [ ] Se probó una restauración en un entorno no productivo.
- [ ] Ningún secreto está versionado en el repositorio.
- [ ] El login administrativo funciona sin Render.
- [ ] La cookie de sesión funciona con `Secure`/`HttpOnly`.

## 5. GitHub y CI

- [x] GitHub es el repositorio y control de versiones.
- [x] Los workflows son `ci.yml` y `keepalive.yml`.
- [x] `keepalive.yml` consulta `https://griid.online/healthz` (VPS), no Render.
- [x] El repositorio no contiene `RENDER_DEPLOY_HOOK`.
- [ ] CI no depende de secretos de Render.
- [ ] El despliegue al VPS no depende de la GitHub App de Render.
- [ ] El flujo `dev -> PR -> CI -> main -> VPS` está documentado y probado.

## 6. Render como legado

- [x] `autoSync = false`.
- [x] `autoDeployTrigger = off`.
- [x] `autoDeploy = no`.
- [x] Servicio `not_suspended`.
- [x] Servicio `likes999-galaxy` conservado.
- [x] Blueprint `Likesgalaxy999` conservado.
- [x] 25 variables conservadas.
- [x] 2 dominios conservados.
- [x] Historial de deploys conservado.
- [x] Sin deploy nuevo desde el 2026-11-09.
- [ ] Repositorio GitHub desconectado del servicio Render.
- [ ] Deploy Hooks de LIKES999 inspeccionados y revocados si procede.

**Intervención manual requerida:** la desconexión del repositorio y la revisión
de Deploy Hooks solo se pueden hacer en el dashboard de Render. La API pública no
expone esas operaciones. No se debe intentar un `PATCH` con `repo: ""` ni usar
endpoints no documentados.

## 7. Independencia en tiempo de ejecución

- [x] El código no llama a `api.render.com`.
- [x] El código no llama a `onrender.com`.
- [x] El código no usa `RENDER_API_KEY` ni Deploy Hooks.
- [x] `RENDER_GIT_COMMIT` solo se usa como nombre de variable para publicar la
  revisión; no es una llamada a Render.
- [ ] El compose del VPS define `RENDER_GIT_COMMIT` con el SHA desplegado.
- [x] El health check de producción responde desde el VPS.
- [x] El agente responde desde el VPS.

> `RENDER_GIT_COMMIT` es una deuda de nombres heredada. Si el compose del VPS
> deja de definirla, `/health` mostrará `dev`. No rompe la aplicación, pero
> degrada la trazabilidad del deploy.

## 8. Recuperación

- [x] Respaldo cifrado presente.
- [x] SHA-256 del respaldo verificado:
  `054db0a3e6dee3e1fb21b418ec491dc144b8e900932fc306422dd540fdc2d17e`.
- [x] Passphrase conservada fuera del repositorio.
- [ ] Descifrado y restauración probados en un entorno no productivo.
- [ ] Procedimiento de redeploy del VPS probado.
- [ ] Procedimiento de reutilización manual de Render documentado.

## 9. Criterio de cierre

La producción se considera independiente de Render cuando:

- [x] DNS y TLS apuntan al VPS.
- [x] `griid.online` y `agente.griid.online` responden 200.
- [x] Render no tiene auto-deploy ni auto-sync.
- [x] Render conserva servicio, Blueprint, variables, dominios e historial.
- [ ] El repositorio está desconectado del servicio Render.
- [ ] Los Deploy Hooks están revisados y, si existen, revocados o justificados.

Hasta completar los dos últimos puntos, el desacoplamiento es **funcional pero no
total**. La producción no depende de Render para arrancar ni para servir tráfico;
queda una conexión histórica de configuración y un riesgo residual de Deploy
Hook.

## 10. Registro de verificación

| Fecha | Verificación | Resultado |
|---|---|---|
| 2026-11-22 | DNS de los tres nombres | VPS `64.225.121.178` |
| 2026-11-22 | TLS de GRIID y agente | Válido |
| 2026-11-22 | `griid.online/health` | HTTP 200, `24682bd` |
| 2026-11-22 | `agente.griid.online/health` | HTTP 200 |
| 2026-11-22 | `autoSync` | `false` |
| 2026-11-22 | `autoDeployTrigger` | `off` |
| 2026-11-22 | Servicio Render | `not_suspended` |
| 2026-11-22 | Variables Render | 25 |
| 2026-11-22 | Dominios Render | 2 |
| 2026-11-22 | Historial Render | Conservado |
| 2026-11-22 | Repositorio Render | Pendiente manual |
| 2026-11-22 | Deploy Hooks | Pendiente manual |
| 2026-11-22 | Respaldo cifrado | SHA-256 correcto |
