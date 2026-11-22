# Auditoría del entorno real — Fase A (M63)

**Fecha:** 2026-10-29
**Rama:** `feature/galaxy-profile-intelligence` · **commit:** `07105b0`
**Método:** inspección directa del contenedor y del repositorio (sin suposiciones).
**Invariantes:** `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated`,
`ready_for_real_dispatch=false`.

> Resumen: el entorno es un **contenedor de desarrollo** con Python 3.13, Node 24,
> Docker 29 y Docker Compose v5, **sin PostgreSQL ni Redis instalados**, con
> almacenamiento persistente en `/workspace` (25 GB) y capacidad de procesos en
> segundo plano. **No** hay un VPS ni un proveedor de hosting identificable en la
> configuración. La plataforma actual es SQLite + aplicación única; el camino a
> Postgres/Redis/Compose queda **preparado, no ejecutado**.

> **Nota de vigencia (2026-11-22):** este documento es histórico y refleja la
> auditoría del 2026-10-29. Desde la decisión oficial, el VPS
> `64.225.121.178` es la única producción de `griid.online`; GitHub es el
> repositorio/VCS; OpenHands es el agente de desarrollo; Render se conserva como
> infraestructura secundaria sin automatismos. Ver
> `docs/RENDER_LEGACY_REUSE.md`.

---

## 1. Control de versiones

| Dato | Valor |
|---|---|
| Rama | `feature/galaxy-profile-intelligence` |
| Commit | `07105b0` |
| Archivos modificados/sin seguimiento | **176** (trabajo local, sin commitear) |
| Política | Sin commit/push/merge/deploy sin autorización explícita |

Los 176 cambios locales son el trabajo acumulado de misiones anteriores. **No se
tocaron ni se revirtieron.**

## 2. Frameworks y estructura

| Componente | Estado real |
|---|---|
| Frontend | **HTML renderizado por el propio backend** (`HTMLResponse` en `app/main.py`, módulos `views.py`, `galaxy_page.py`, `public_portal.py`). No hay SPA ni framework JS. |
| Backend | **Python 3.13 + FastAPI**, aplicación única `app/main.py` (60 rutas). |
| Gestor de paquetes | `pip` + `requirements.txt` / `requirements-dev.txt` (rangos `>=`, sin lock). |
| Base de datos | **SQLAlchemy 2.0 sobre SQLite** (`sqlite:///./likes999.db`), con `create_all` + migraciones ligeras idempotentes. **Sin Alembic.** |

## 3. Versiones disponibles (comprobadas)

| Herramienta | Versión |
|---|---|
| Python | 3.13.15 (`.venv` del proyecto) |
| Node.js | v24.21.0 |
| npm | 11.21.0 |
| Docker | 29.9.2 |
| Docker Compose | v5.6.1 |
| PostgreSQL (`psql`) | **ausente** |
| Redis (`redis-server`, `redis-cli`) | **ausente** |

## 4. Comandos de ejecución y prueba

| Acción | Comando |
|---|---|
| Arrancar backend | `cd backend && ../.venv/bin/python -m uvicorn app.main:app` (o `bash scripts/smoke.sh` para un arranque efímero) |
| Suite completa | `cd backend && ../.venv/bin/python -m pytest` |
| Puerta de seguridad | `cd backend && ../.venv/bin/python scripts/bandit_gate.py` |
| Smoke no destructivo | `cd backend && bash scripts/smoke.sh` |
| CLI del motor | `cd backend && ../.venv/bin/python scripts/galaxy_engine.py status` |

## 5. Alojamiento y URL

| Pregunta | Hallazgo |
|---|---|
| URL pública de la web | **UNKNOWN.** No hay Procfile, `railway.*`, `render.*`, `vercel.*` ni `fly.*`. El `Dockerfile` y `docker-compose.yml` publican **solo en `127.0.0.1:8000`**. |
| Proveedor de hosting | **UNKNOWN.** La configuración no lo identifica. Los vídeos de M62C mencionan Vercel/Railway, pero para **bots de terceros**, no para este proyecto. |
| Cómo verificarlo | Revisar la consola del proveedor donde se desplegó; el repo no lo declara. **No se asume VPS ni SSH.** |

## 6. Almacenamiento y recursos

| Recurso | Valor real |
|---|---|
| Almacenamiento persistente | **Sí**, `/workspace` monta `/dev/nvme0n2`, **25 GB**, 24 GB libres |
| CPU | 4 núcleos |
| Memoria | 15 GiB total, 13 GiB disponibles |
| Procesos en segundo plano | **Sí** (se ejecutaron procesos `nohup` en misiones previas) |
| Docker / Compose | **Disponibles** |
| Límites de la plataforma | No expuestos por la API del contenedor → **UNKNOWN** |

## 7. Base de datos y cola

| Capacidad | Estado |
|---|---|
| PostgreSQL administrado | **No disponible** localmente. Si el hosting gratuito ofrece uno, hay que **verificar cuotas y persistencia antes** de configurarlo. |
| Redis / cola administrada | **No disponible** localmente. |
| Alternativa en uso | Cola **persistente en SQLite** (`app/task_queue.py`, WAL, `BEGIN IMMEDIATE`). Es persistente y segura ante caídas **en un solo host**; **no** es una cola distribuida y así se documenta. |

## 8. Secretos y variables

- Se cargan por entorno con prefijo `LIKES999_` (`app/config.py`, tipado y validado).
- `.env.example` documenta cada variable; **no** hay `.env` versionado.
- En producción, el arranque **se niega** si faltan `LIKES999_API_KEY_PEPPER` o
  `LIKES999_SESSION_SECRET` (`Settings.validate_for_environment`).
- **Ninguna** contraseña de Free Fire, token de invitado ni clave privada se
  solicita ni se almacena.

## 9. Logs y despliegue

| Punto | Hallazgo |
|---|---|
| Logs | `logging` estándar (`logger = logging.getLogger("likes999")`); logs estructurados por evento. |
| Despliegue actual | `Dockerfile` + `docker-compose.yml` (loopback) y `deploy/scheduler/` con unidades **systemd/cron para VPS** (preparación, no ejecutadas). |
| Tareas programadas | El alojamiento actual **no** expone un scheduler; se usa el mecanismo disponible o se documenta la limitación. No se simula una tarea que no se ejecutó. |

## 10. Pruebas y estado de salud

| Prueba | Resultado real |
|---|---|
| Suite completa | **1783 passed**, 1 warning |
| Puerta bandit | **exit 0** (LOW conocidos y justificados; 0 medio/alto) |
| Smoke | **SMOKE OK** |
| Estado del motor | `verdict: bloqueado`, dry-run activo |

## 11. Tabla de capacidades: comprobado vs. desconocido

| Capacidad | Estado | Cómo verificarla sin riesgo |
|---|---|---|
| SQLite persistente | **OK** | Ya en uso |
| Postgres/Redis locales | **AUSENTE** | `which psql redis-server` → vacío |
| Docker/Compose | **OK** | `docker --version`, `docker compose version` |
| Procesos en segundo plano | **OK** | `nohup` ya usado |
| Almacenamiento persistente | **OK** | `df -h /workspace` |
| Scheduler persistente | **UNKNOWN** | Consultar la plataforma; hoy no se asume |
| URL pública / hosting | **UNKNOWN** | Consola del proveedor; el repo no lo declara |
| Límites de CPU/memoria | **UNKNOWN** | No expuestos por la API del contenedor |
| Postgres/Redis administrados gratuitos | **UNKNOWN** | Verificar cuotas del proveedor **antes** de configurar |

## 12. Consecuencias para el plan

1. **Nivel A (recursos actuales) es el nivel real de hoy.** SQLite + app única.
2. **Nivel B no es ejecutable hoy** (no hay Postgres ni Redis). Se deja la
   configuración lista y **no se finge** una cola distribuida.
3. **Nivel C (VPS) queda preparado**: `docker-compose.yml` y `deploy/scheduler/`
   existen, pero **no se contrata ni se despliega** nada.
4. No se cambia de dominio, no se activan servicios de pago y no se migra el
   almacenamiento.

## 13. Riesgos identificados

| Riesgo | Mitigación ya presente |
|---|---|
| SQLite no soporta alta concurrencia de escritura | WAL + `BEGIN IMMEDIATE`; documentado como limitación, no ocultado |
| Ausencia de lock de dependencias | Rangos fijados por major; CI dependiente de Bandit |
| Hosting no identificado | Marcado **UNKNOWN**; nada se despliega a ciegas |
| Secretos | Fuera del repo; arranque se niega sin ellos en producción |
