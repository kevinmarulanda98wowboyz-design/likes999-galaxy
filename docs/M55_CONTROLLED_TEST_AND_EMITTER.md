# M55 — Fase 7/8: prueba controlada y definición del emisor propio

## Parte A — El primer experimento real (procedimiento manual)

Objetivo: obtener **evidencia nueva** sobre el caso +86 con el mínimo de pasos y
**sin** gastar créditos automáticamente ni tocar cuentas ajenas.

### A.0 Riesgos y criterio de éxito (leer antes de empezar)

**Riesgos:**
* Solicitar likes a un bot de terceros puede incumplir los ToS de Garena.
* Compartir credenciales con un tercero las expone. **No lo hagas.**
* Un «éxito» del bot **no** demuestra que el contador del juego subió.

**Criterio de éxito (honesto):** el experimento es útil si distingue con claridad
entre lo **declarado** por el bot y lo **medido** de forma independiente. No exige
que el contador suba. Un resultado `SIN_CAMBIO` o `FUENTE_NO_CONFIGURADA` es un
resultado válido y valioso.

### A.1 Requisitos
* Una **cuenta propia** (o con titular que autorice).
* La región correcta (`BR`, `SAC`, `US`, `NA`).
* Una **fuente de perfil de solo lectura autorizada** configurada en el backend.
  Si no existe, el procedimiento queda **bloqueado en el Paso 4** (ver §A.5).

### A.2 Pasos

```bash
cd backend

# Paso 1 — Lectura inicial real (software, no el usuario).
python -m scripts.experiment start --dir /tmp/prueba --uid <TU_UID> --region BR --mode real
#   -> si responde blocked:true, NO HAY FUENTE REAL: ver §A.5.
#   -> si responde baseline_likes, anota el número y la hora.

# Paso 2 — Tú solicitas el like en el bot, manualmente, con tu cuenta.
#   NO compartas credenciales. Copia el mensaje que devuelva el bot a tarjeta.txt.

# Paso 3 — Registrar la respuesta del proveedor (no es una confirmación del juego).
python -m scripts.experiment event --dir /tmp/prueba --uid <TU_UID> --text-file tarjeta.txt \
    --source-ref "https://discord.com/channels/<guild>/<channel>"

# Paso 4 — Lectura de cierre independiente + informe.
python -m scripts.experiment close --dir /tmp/prueba --uid <TU_UID>

# Paso 5 — Releer más tarde para comprobar persistencia y retrasos.
python -m scripts.experiment report --dir /tmp/prueba --uid <TU_UID>
```

### A.3 Cómo interpretar (según la realidad, no según lo deseado)

| Si el contador medido… | Estado | Significado |
|---|---|---|
| sube exactamente lo declarado | `CAMBIO_OBSERVADO` | Correlación temporal; **no** causalidad |
| sube distinto | `DISCREPANCIA` | Lo declarado no cuadra con lo medido |
| no sube | `SIN_CAMBIO` | El bot declaró un envío que no se ve |
| no hay fuente real | `FUENTE_NO_CONFIGURADA` | No se pudo medir |

### A.4 Reglas de seguridad de la prueba
1. Cuenta propia o autorizada. Nunca credenciales ajenas.
2. La operación externa (pedir el like) queda **bajo control manual** del usuario.
3. No repetir la operación si el resultado es incierto: primero investigar estado.
4. No pruebas masivas. No evadir límites, CAPTCHA ni autenticación.
5. La respuesta del proveedor se registra como **afirmación**, no como confirmación.

### A.5 Punto exacto donde se bloquea la automatización

```
Paso 1 (start --mode real)  ──►  FUENTE_NO_CONFIGURADA  (exit 3)
```

Falta `LIKES999_PROFILE_API_BASE_URL` + `LIKES999_PROFILE_API_KEY` de una fuente
autorizada (ver `docs/M55_READ_BLOCKER.md`). Sin eso, los Pasos 1–5 no pueden
obtener una medición independiente; solo queda la observación del usuario.

---

## Parte B — Definición del emisor propio

Un emisor de likes legítimo exigiría **todas** estas condiciones antes de escribir
una sola línea de envío:

| # | Condición | ¿Se cumple hoy? |
|---|---|---|
| 1 | Interfaz de escritura **documentada y autorizada** | **No** |
| 2 | Método de autenticación legítimo (no cuentas de invitado incrustadas) | **No** |
| 3 | Contrato de solicitud y respuesta publicado | **No** |
| 4 | Identidad del destinatario validada (UID reportado == UID pedido) | Sí (diseño) |
| 5 | Protección frente a duplicados (idempotencia por `request_id`) | Sí (diseño, probado en el laboratorio) |
| 6 | Tratamiento de errores y estados inciertos | Sí (diseño) |
| 7 | Confirmación independiente del resultado | Depende de la fuente de lectura |
| 8 | Respeto a los ToS del juego y del proveedor | Pendiente de autorización |

### B.1 Qué implementaría LIKES999 si (1)–(3) llegaran a existir

Un **adaptador local desactivado** que:
* declara `performs_real_side_effects = True`, `authorized = True` y una
  `authorization_reference` **no vacía**;
* se niega a construir si falta la referencia de autorización;
* **no** se activa por defecto (`dry_run=True`);
* exige idempotencia (`request_id`) y validación de identidad del destinatario;
* nunca confirma por sí mismo: la confirmación viene de una lectura independiente.

Hoy ese adaptador **no se implementa** porque (1)–(3) no se cumplen. Escribirlo
sería código especulativo sobre una interfaz inexistente, exactamente lo que la
misión prohíbe.

### B.2 Bloqueo técnico exacto

> No existe una interfaz de escritura **autorizada y documentada** para modificar
> likes de Free Fire por UID. El bloqueo es de **autorización**, no de ingeniería.
> El requisito a obtener es una autorización por escrito de Garena (o de un
> revendedor que la posea y la ceda) junto con el contrato de su API.
