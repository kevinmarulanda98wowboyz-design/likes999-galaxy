# GRIID 2.0 — Próximos pasos

**Última actualización:** 2026-11-22
**Commit de referencia:** `3846aa2`

> Esta lista es una brújula, no una promesa de roadmap. Ningún punto funcional
> se ejecuta sin autorización del propietario. No incluye despliegues,
> migraciones ni cambios de VPS.

---

## P0 — Inmediato y sin riesgo funcional

1. **Revisar y aprobar este sistema documental.**
   - Leer `PROJECT_MASTER.md`, `DEVELOPMENT_STATUS.md`, `KNOWN_ISSUES.md` y la
     última entrada de `SESSION_LOG.md`.
   - Confirmar que la separación “implementado / parcial / planificado” es
     correcta.
   - Decidir si se commitea y se publica en `main`; esta sesión no hace push ni
     despliegue.

2. **Mantener la disciplina de fuente de verdad.**
   - Antes de tocar UI: leer `DESIGN_SYSTEM.md`.
   - Antes de tocar arquitectura: leer `ARCHITECTURE.md`.
   - Antes de proponer una funcionalidad: comprobar si ya existe.
   - Al terminar: actualizar estado, changelog y bitácora.

3. **No confundir documentación con implementación.**
   - Un documento de misión puede describir una maqueta que el código actual ya
     no usa.
   - La verdad operativa es `/health` + código + tests.

4. **Cerrar el desacoplamiento de Render en dashboard.**
   - Revisar Deploy Hooks de `likes999-galaxy` y revocar solo si no hay
     consumidores necesarios.
   - Desconectar el repositorio GitHub del servicio Render.
   - No desinstalar la GitHub App ni tocar otros proyectos.
   - Ver `docs/RENDER_INDEPENDENCE_CHECKLIST.md`.

---

## P1 — Deuda documental y de verificación

4. **Reconciliar documentos históricos con el código actual.**
   - `LIMITATIONS.md` todavía afirma que el rate limit es en memoria; el código
     usa `rate_limit_counters` persistente. Corregir solo si el propietario
     autoriza una pasada documental.
   - `README.md` puede tener cifras de pruebas antiguas; no usarlas como estado
     actual.
   - `MISSION95_HOME_AND_BANNER.md` describe una Home separada; el código actual
     sirve la consola en `/`. Marcarlo como histórico o actualizarlo.
   - `AGENTS.md` menciona una paleta menta de M83; el código actual usa carbón y
     dorado. La referencia visual vigente es `DESIGN_SYSTEM.md`.

5. **Verificar el despliegue antes de diagnosticar UI.**
   - `curl -s https://griid.online/health`.
   - Comparar `revision` con `git rev-parse HEAD`.
   - Si coincide, revisar caché/cliente; si no, hay un despliegue pendiente.

6. **Mantener la coherencia de la marca.**
   - Nombre visible: GRIID.online.
   - Repositorio: `likes999-galaxy`.
   - Variables: `LIKES999_*` por compatibilidad.
   - No renombrar variables ni rutas sin una migración planificada.

---

## P2 — Producto, solo con decisión explícita

Estos puntos **no están implementados**. Se listan para que una sesión futura no
los invente ni los presente como terminados.

7. **Historias efímeras**
   - Hoy existe un carrusel de cuentas oficiales en `/explorar`.
   - Un visor de historias requiere modelo, caducidad, publicación, moderación,
     permisos y UI de secuencia. No es un cambio cosmético.

8. **Videos 9:16**
   - Hoy hay clips de 30 s y tarjetas 9/13.
   - Falta recorte/validación de aspecto, reproducción vertical y política de
     almacenamiento. Decidir antes de tocar uploads o feed.

9. **Torneos**
   - Hoy `/torneos` es un estado vacío honesto.
   - Un motor real requiere modelo de evento, inscripción, brackets, resultados,
     premios y auditoría. No rellenar con datos de ejemplo.

10. **Proveedor real de perfiles**
    - La fuente `remote-http` existe pero requiere credenciales y una fuente
      verificada.
    - Sin ella, la respuesta honesta es `fuente_no_configurada`, no un perfil de
      demostración.

11. **Cobro real**
    - `PAYMENTS_ENABLED=false` por defecto.
    - No habilitar PayPal/live sin proveedor autorizado, precios aprobados y
      revisión de seguridad.

12. **Persistencia y media**
    - Postgres no está implementado (`PostgresRepository` lanza
      `RepositoryNotImplemented`).
    - La media vive en disco local; no hay CDN ni retención automática.
    - Backups automáticos siguen pendientes.

---

## Lo que no se debe hacer sin autorización

- Activar despacho real de likes o registrar un proveedor no autorizado.
- Cambiar variables, secretos, puertos, proxy o configuración del VPS.
- Alterar la base de datos de producción o ejecutar migraciones.
- Borrar documentación histórica.
- Desplegar, reiniciar servicios o tocar `agente.griid.online`.
- Convertir una maqueta o un dato de ejemplo en una cifra de producción.

---

## Criterio de cierre de una sesión

Una sesión está cerrada cuando:

- el código compila y las pruebas afectadas pasan;
- `DEVELOPMENT_STATUS.md` refleja el estado real;
- `CHANGELOG.md` registra el cambio;
- `NEXT_STEPS.md` y `KNOWN_ISSUES.md` están al día;
- `SESSION_LOG.md` tiene una entrada con commit, pruebas, despliegue (si lo hubo)
  y preguntas abiertas;
- no quedan secretos ni temporales sensibles en disco.
