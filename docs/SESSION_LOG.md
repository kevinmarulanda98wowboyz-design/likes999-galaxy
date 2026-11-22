# GRIID 2.0 — Bitácora de sesiones y protocolo de continuidad

**Última actualización:** 2026-11-22

Este documento permite que ChatGPT, OpenHands o el propietario retomen el
proyecto sin depender de una conversación anterior. La bitácora se escribe al
final de cada sesión; el protocolo se lee al inicio.

---

## 1. Protocolo de inicio de sesión

### Paso 1 — Leer la documentación central

En este orden:

1. `PROJECT_MASTER.md`
2. `DEVELOPMENT_STATUS.md`
3. `NEXT_STEPS.md`
4. `KNOWN_ISSUES.md`
5. la última entrada de este archivo
6. `ARCHITECTURE.md` y `DESIGN_SYSTEM.md` si se tocará código o UI

### Paso 2 — Identificar rama y último commit

```bash
git status --short
git branch --show-current
git log -1 --format='%h %ad %s' --date=short
git rev-parse HEAD
```

Registrar el SHA corto. Si hay cambios sin commit, no mezclarlos con trabajo
nuevo sin decidir qué hacer con ellos.

### Paso 3 — Recuperar tareas pendientes

Leer `NEXT_STEPS.md` y `KNOWN_ISSUES.md`. Separar:

- lo que está implementado;
- lo que está parcial;
- lo que está planificado;
- lo que está bloqueado por una decisión del propietario.

### Paso 4 — Consultar decisiones anteriores

Antes de proponer un cambio, buscar en:

- `PROJECT_MASTER.md` §6 (decisiones aprobadas);
- `AGENTS.md` (reglas técnicas e invariantes);
- `DESIGN_SYSTEM.md` (si es visual);
- `ARCHITECTURE.md` (si es estructural);
- el documento de misión correspondiente (evidencia histórica).

No se reabre una decisión cerrada sin una razón nueva y explícita.

### Paso 5 — Verificar el estado real, no el recuerdo

Para producción:

```bash
curl -s https://griid.online/health
curl -s https://griid.online/ | grep likes999-build
curl -sSL -o /dev/null -w '%{http_code}\n' https://agente.griid.online/
```

Comparar `revision` con `git rev-parse HEAD`. No confundir “el push salió” con
“el despliegue llegó”.

### Paso 6 — Ejecutar la tarea

- Hacer cambios mínimos y localizados.
- No tocar producción, base de datos, VPS ni secretos sin autorización.
- No crear ramas nuevas si el propietario trabaja solo en `main`.
- No duplicar documentación: enlazar la existente.
- Añadir o actualizar pruebas cuando cambie comportamiento.

### Paso 7 — Actualizar el progreso

Al terminar:

- `DEVELOPMENT_STATUS.md`: qué cambió y qué sigue pendiente;
- `CHANGELOG.md`: entrada con fecha y commit;
- `NEXT_STEPS.md`: nuevas prioridades o bloqueos;
- `KNOWN_ISSUES.md`: errores nuevos, cerrados o deuda documental;
- `DESIGN_SYSTEM.md` si cambió una superficie visual;
- `ARCHITECTURE.md` si cambió una capa, ruta o dependencia.

### Paso 8 — Generar el resumen de continuidad

Añadir una entrada nueva en este archivo con la plantilla de §2. No borrar
entradas anteriores.

---

## 2. Plantilla de resumen de continuidad

```markdown
## YYYY-MM-DD — Título breve de la sesión

**Commit base:** `<sha>`
**Commit de cierre:** `<sha>` o `sin commit`
**Rama:** `main`
**Despliegue:** sí/no; URL y revisión verificada
**Cambios funcionales:** sí/no

### Objetivo
Una frase.

### Hecho
- Cambio 1.
- Cambio 2.

### Evidencia
- Tests: comando y resultado.
- Salud: `/health`, rutas y códigos.
- Capturas o revisión visual, si aplica.

### Decisiones
- Decisión tomada y por qué.

### Pendiente
- Qué queda y qué bloquea.

### Riesgos / notas
- Cualquier efecto colateral, deuda o cosa que no se debe repetir.

### Próximo paso recomendado
Una acción concreta.
```

---

## 3. Reglas de la bitácora

- Una entrada por sesión, no una por commit.
- Se escribe al final, con el estado real; no se planifica en pasado.
- Si no hubo cambios funcionales, se dice.
- Si no se ejecutaron pruebas, se dice.
- Si no se desplegó, se dice.
- No se guardan tokens, contraseñas, cookies, claves privadas ni datos
  personales.
- Los enlaces a documentos son preferibles a copiar su contenido.
- Las decisiones se registran con su motivo, no solo con su resultado.

---

## 4. Entradas

### 2026-11-22 — Sistema central de memoria y continuidad

**Commit base:** `24682bd`
**Commit de cierre:** commit de documentación de esta sesión (ver `git log -1`)
**Rama:** `main`
**Despliegue:** no
**Cambios funcionales:** no

#### Objetivo

Crear una fuente de verdad documental para que GRIID 2.0 se pueda retomar desde
ChatGPT, OpenHands o una sesión nueva sin perder decisiones ni avances.

#### Hecho

- Se auditó la documentación existente: `AGENTS.md`, `README.md`,
  `GALAXY-CORE-ARCHITECTURE.md`, `GALAXY.md`, misiones M70/M72/M76/M77/M95,
  `LIMITATIONS.md`, `BETA-READINESS.md`, entre otros.
- Se auditó el código real de rutas, páginas, diseño, datos, auth y despliegue.
- Se crearon los ocho documentos centrales:
  `PROJECT_MASTER.md`, `ARCHITECTURE.md`, `DESIGN_SYSTEM.md`,
  `DEVELOPMENT_STATUS.md`, `CHANGELOG.md`, `NEXT_STEPS.md`, `SESSION_LOG.md` y
  `KNOWN_ISSUES.md`.
- Se separó explícitamente lo implementado de lo parcial y de lo planificado.
- Se documentó el protocolo de inicio y cierre de sesión.

#### Evidencia

- No se modificó código funcional, base de datos, VPS ni producción.
- No se ejecutaron pruebas funcionales porque no hubo cambios de código.
- La documentación se contrastó contra el árbol en `24682bd`: rutas, módulos,
  tokens, configuración y despliegue.

#### Decisiones

- El código y los tests mandan sobre la documentación histórica.
- `AGENTS.md` sigue siendo la memoria técnica extensa; los documentos centrales
  son el índice y el estado.
- Los documentos de misión no se borran: se marcan como históricos cuando
  contradicen el código actual.
- No se inventan funcionalidades para “completar” la memoria de diseño.

#### Pendiente

- Revisión y aprobación del propietario.
- Decidir push; esta sesión no despliega.
- Reconciliar documentos históricos si se autoriza una pasada documental.
- Decidir el alcance de historias, 9:16 y torneos antes de implementarlos.

#### Riesgos / notas

- `LIMITATIONS.md`, `README.md`, `MISSION95_HOME_AND_BANNER.md` y algunas notas
  de `AGENTS.md` contienen afirmaciones desactualizadas. La referencia vigente es
  `DEVELOPMENT_STATUS.md` + código.
- El script de VPS depende de `.vps/docker-compose.yml`, que no está versionado
  en este árbol; es una dependencia del host.
- No se debe confundir el carrusel de “Cuentas oficiales” con un visor de
  historias efímeras.

#### Próximo paso recomendado

Revisar `PROJECT_MASTER.md` y `DEVELOPMENT_STATUS.md`, confirmar que el estado
descrito es correcto y decidir si se commitea el sistema documental en `main`.
