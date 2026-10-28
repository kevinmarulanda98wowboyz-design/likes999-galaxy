# MISIÓN 10 — Cierre de pendientes y preparación segura

Fecha: 2026-10-28
Punto de partida: commit `0c1e40c`, rama `master`, árbol limpio, sin remoto.
Envío real: **bloqueado** (único proveedor `simulated`).

Esta misión es de **documentación y verificación**. No se ha modificado código
de aplicación: no se encontró ningún problema de seguridad real que lo exigiera
(ver §5).

---

## 1. Estado del repositorio

Verificado antes de empezar:

```
$ git rev-parse HEAD
0c1e40cacc2132ef00455fcd41762f84dc8203ad
$ git branch --show-current
master
$ git status --porcelain | wc -l
0
$ git log --oneline | grep -c 0c1e40c
1
$ git remote -v
(vacío)
```

El estado coincide exactamente con el esperado: HEAD `0c1e40c`, rama `master`,
árbol limpio, sin remoto, `0c1e40c` presente en el historial.

### 1.1 Pruebas ejecutadas (sin tocar datos reales)

| Prueba | Comando | Resultado |
| --- | --- | --- |
| Suite completa | `python -m pytest -p no:warnings` | **688 passed** |
| Smoke | `bash backend/scripts/smoke.sh` | `SMOKE OK` |
| E2E | `python scripts/e2e_validate.py` | `27 ok, 0 fallos` |
| Ensayo de beta | `python scripts/beta_rehearsal.py` | `39 ok, 0 fallos` |
| Bandit | `python scripts/bandit_gate.py` | `OK: sin hallazgos medio/alto` |

Todas usan bases de datos desechables y UID sintéticos.

---

## 2. Política de copias de seguridad

Creado `docs/BACKUP-POLICY.md`. Cubre: contenido de las copias y quién accede,
ubicación y permisos (0600/0700), frecuencia y conservación propuestas,
restauración a ruta separada con verificación, eliminación de copias vencidas
sin afectar la base activa, y qué hacer si una copia se pierde o se expone.

No se automatizó nada, no se borraron copias y no se cambió la retención de la
base. No se inventaron obligaciones legales: se listan en §7 los puntos a
revisar con asesoría antes de operar públicamente.

---

## 3. Prueba desde Android

Creado `docs/ANDROID-TEST-CHECKLIST.md` con pasos concretos para el Redmi 15C:
arranque del entorno, consentimiento y registro sintético, token propio,
consulta, comprobación de aislamiento, retirada y borrado, errores, recarga,
navegación atrás, diseño móvil y parada segura.

El documento **separa** lo automático de lo que requiere el teléfono y declara
expresamente que **no** se ha ejecutado nada en un teléfono físico en este
entorno. No se expone el servicio a Internet ni se usan datos reales.

---

## 4. Procesos Uvicorn residuales (puertos 18091 y 18801)

Investigados con las herramientas disponibles. **Siguen activos** en el momento
de esta misión.

| Campo | PID 52605 (18091) | PID 68323 (18801) |
| --- | --- | --- |
| Comando | `/workspace/project/.venv/bin/python3 .../uvicorn app.main:app --host 127.0.0.1 --port 18091 --no-proxy-headers` | `/workspace/project/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 18801` |
| Directorio de trabajo | `/workspace/project/backend` | `/workspace/project/backend` |
| Proceso padre (PPID) | `1` (huérfano; su shell original desapareció) | `1` (huérfano) |
| Estado | `S` (durmiendo, escuchando) | `S` (durmiendo, escuchando) |
| Arranque | 2026-10-28 00:29:50 | 2026-10-28 01:34:32 |
| `/health` | `200` | `200` |
| `LIKES999_DATABASE_URL` | `sqlite:////tmp/m6b/m.db` | `sqlite:////tmp/m8_live.db` |
| `LIKES999_DRY_RUN` | `true` | `true` |

Interpretación:

- **Pertenecen a esta aplicación**: mismo `app.main:app`, mismo directorio
  `backend`, y `/health` responde `200` con la app.
- **Están abandonados**: PPID=1 (huérfanos), arrancados por misiones anteriores
  (Misión 6 en 18091, Misión 8 en 18801), escuchando solo en `127.0.0.1`.
- **No tocan datos reales**: usan bases desechables en `/tmp` y `DRY_RUN=true`.
  No hay riesgo de datos personales ni de envío real.
- Riesgo actual: bajo (solo loopback, sin datos reales), pero consumen recursos y
  ocupan puertos. Se recomienda detenerlos.

**No se han terminado** (la misión lo prohíbe sin autorización).

### 4.1 Comando exacto para detenerlos (solo tras confirmar y autorizar)

Confirmar primero que el PID sigue siendo el mismo proceso:

```bash
ps -o pid,ppid,cmd -p 52605 68323
```

Si la salida coincide con la tabla de arriba, detener **cada PID concreto**
(no usar comodines amplios):

```bash
kill 52605    # uvicorn en 127.0.0.1:18091 (Misión 6, /tmp/m6b/m.db)
kill 68323    # uvicorn en 127.0.0.1:18801 (Misión 8, /tmp/m8_live.db)
```

Comprobar que ya no responden:

```bash
curl -s -m 3 http://127.0.0.1:18091/health || echo "18091 detenido"
curl -s -m 3 http://127.0.0.1:18801/health || echo "18801 detenido"
```

No se ejecutaron estos `kill` en esta misión.

---

## 5. Problema de seguridad real

**No se encontró ninguno** que exigiera tocar código. Los hallazgos de la
Misión 9 (permisos de copia y restauración segura) ya están corregidos y
cubiertos por pruebas. Por eso esta misión solo modifica documentación.

Observaciones menores ya documentadas, sin acción necesaria:

- El *access log* de uvicorn registra la URL completa, pero ninguna ruta de la
  app pone UID ni token en la URL (todo va en el cuerpo del POST).
- El panel no declara `<meta viewport>`; no hay desbordamiento.

---

## 6. Condiciones de beta

Creado `docs/BETA-READINESS.md` con requisitos y estado:

| Requisito | Estado |
| --- | --- |
| Seguridad y aislamiento de participantes | Cumplido |
| Restauración probada | Cumplido |
| Política de copias definida | Cumplido (documentada) |
| Prueba física en Android | **Pendiente** |
| Información clara para voluntarios | Parcial (falta hoja de invitación) |
| Proveedor autorizado (si se ofrecen likes reales) | No existe |

Decisión: **beta privada todavía BLOQUEADA** hasta completar la prueba en el
Redmi 15C, confirmar la política de copias y redactar la hoja de invitación. El
envío real permanece bloqueado.

---

## 7. Archivos creados / modificados en esta misión

| Archivo | Cambio |
| --- | --- |
| `docs/BACKUP-POLICY.md` | **Nuevo** — política de copias y restauración |
| `docs/ANDROID-TEST-CHECKLIST.md` | **Nuevo** — checklist para el Redmi 15C |
| `docs/BETA-READINESS.md` | **Nuevo** — requisitos y estado de la beta |
| `docs/MISION-10-CIERRE.md` | **Nuevo** — este informe |
| `docs/LIMITATIONS.md` | Entrada de la Misión 10 |
| `docs/SHA256SUMS.txt` | Hashes regenerados |

No se modificó código de aplicación.

---

## 8. Pendientes (no ejecutados en esta misión)

1. **Prueba física en el Redmi 15C** (`docs/ANDROID-TEST-CHECKLIST.md`).
2. **Decisión del operador** sobre la política de copias y su programación.
3. **Hoja de invitación** para voluntarios.
4. **Detener los procesos residuales** (requiere autorización; comandos en §4.1).
5. **Primera ronda con datos sintéticos**, con el operador presente.

No se ha hecho push, ni despliegue, ni conexión de proveedores/WhatsApp/anuncios.
No se inicia otra misión.
