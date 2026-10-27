# HYPER LIKE APP — investigación desde el servidor de Discord

Fecha: 2026-10-27
Fase: investigación desde el enlace `discord.gg/hyperultra`.
Evidencia cruda: `docs/evidence/hyperlike-observational.md` y
`docs/evidence/hyperultra-invite.json`.

Este informe responde a las tareas A–G de la petición y sustituye al informe
anterior en todo lo que lo contradiga. La conclusión de la fase anterior
(«no existe artefacto público») se mantiene, pero ahora con un dato nuevo y
verificable: **el servidor sí existe y está identificado**.

---

## A. La captura y la respuesta, como evidencia observacional

Se registra como **reportada por el usuario**, no como prueba independiente.
No se adjuntó captura ni transcripción; los números provienen del texto de la
petición.

| Campo | Reportado |
|---|---|
| Likes anteriores | `23511` |
| Likes enviados | `+194` |
| Likes posteriores | `23705` |
| Cuota diaria | presente |
| Apodo | presente |

### El dato más útil de toda la fase

```
23511 + 194 = 23705   → exacto
23705 − (23511 + 194) = 0
```

El «después» es **exactamente** la suma de «antes» y «enviados». Es decir: el
bot no lee un contador posterior de forma independiente; lo **calcula**. Un
mensaje así, por sí solo, no puede demostrar que el contador del juego haya
subido, porque el número que lo sugeriría está derivado del que ya tenía.

Esto encaja con la hipótesis H3 de la fase anterior («los campos provienen del
contador público, no de una confirmación independiente») y la refuerza: aquí ni
siquiera hay dos lecturas, hay una lectura y una suma.

No es acusación de fraude. Es una limitación probatoria: para marcar
`CONFIRMADO` sigue haciendo falta leer el contador por una vía separada, antes
y después. Es exactamente lo que ya exige `is_confirmed()`.

## B. Fuentes públicas: cada hallazgo con su atribución

Todo lo siguiente se obtuvo **sin autenticación**, de endpoints públicos de
Discord y de la API de GitHub.

| # | Hallazgo | Fuente exacta | Fecha | Confianza |
|---|---|---|---|---|
| B1 | La invitación `hyperultra` existe | `GET https://discord.com/api/v10/invites/hyperultra` → 200 | 2026-10-27 | Alta |
| B2 | El servidor se llama «𝗛𝘆𝗽𝗲𝗿そ𝗨𝗹𝘁𝗿𝗮» | `guild.name` | 2026-10-27 | Alta |
| B3 | ID del servidor `1429128806559649794` | `guild.id` | 2026-10-27 | Alta |
| B4 | ~2132 miembros, 41 en línea | `approximate_member_count`, `approximate_presence_count` | 2026-10-27 | Alta |
| B5 | Nivel de verificación 4 (el más alto), 44 boosts, tier 3 | `guild.verification_level`, `premium_subscription_count` | 2026-10-27 | Alta |
| B6 | Creado el 2025-10-18 15:27:39 UTC | Decodificación del snowflake | 2026-10-27 | Alta |
| B7 | Canal de bienvenida: `📜┃𝗥𝗘𝗚𝗟𝗔𝗦` (`1502450868757332019`) | Campo `channel` de la invitación | 2026-10-27 | Alta |
| B8 | **El ID del servidor no aparece en ningún repositorio público** | Búsqueda de código GitHub `"1429128806559649794"` → 0 | 2026-10-27 | Alta |
| B9 | **«HYPER LIKE APP» no aparece en ningún repositorio público** | Búsqueda de código GitHub `"HYPER LIKE APP"` → 0 | 2026-10-27 | Alta |
| B10 | No está en el directorio `discord.bots.gg` | Búsquedas `hyper`, `hyper like`, `freefire` → sin coincidencia | 2026-10-27 | Media |
| B11 | El widget público está deshabilitado | `GET guilds/…/widget.json` → 403 «Widget Disabled» | 2026-10-27 | Alta |
| B12 | El canal aportado es un snowflake válido, creado 2026-07-30 23:02:24 UTC | Decodificación del snowflake | 2026-10-27 | Alta (fecha sí; nombre no) |

Detalle completo y limitaciones: `docs/evidence/hyperlike-observational.md`.

## C. ¿Existe una API oficialmente documentada?

**No se ha encontrado ninguna.** Ni documentación, ni sitio, ni repositorio, ni
listado en directorios, ni endpoint citado en fuente pública alguna (B8–B10).

**Condiciones de uso: no se pueden evaluar porque no están publicadas.** No
existe un documento de términos al que remitirse. Sin condiciones de uso
publicadas, no hay forma legítima de asumir que el uso desde este proyecto esté
permitido.

Conviene distinguir tres cosas que suelen confundirse:

1. **Una invitación pública no es una autorización de uso.** Que el servidor sea
   accesible no significa que su bot pueda usarse desde otro sistema.
2. **Que el bot funcione en el servidor no documenta nada.** El funcionamiento
   observado no es una API; es una interfaz de chat sin contrato público.
3. **Una API de terceros podría existir sin ser pública.** Es la hipótesis H2
   de la fase anterior. Sigue sin poder confirmarse, y por eso sigue sin
   integrarse.

## D. Información que debemos solicitar al desarrollador

Mensaje sugerido, en tono neutro y sin pedir nada que comprometa a nadie:

> Hola. Mantengo un proyecto privado de gestión de solicitudes de likes que
> **no envía nada todavía**, precisamente porque no quiero hacerlo sin permiso.
> Antes de considerar cualquier integración, necesitaría saber:
>
> 1. ¿Tienes una **API o servicio documentado** que pueda consultar? ¿URL base?
> 2. ¿Cómo se **autentica** (cabecera, formato de clave, rotación)?
> 3. ¿Qué **regiones** admite (BR, LATAM, SAC, US, NA, IND…)?
> 4. ¿Existe un endpoint de **solo lectura** del contador, separado del de envío?
> 5. ¿Qué **límites** aplicas por UID, por IP y por día?
> 6. ¿Qué **formato de respuesta y códigos de error** devuelve el servicio?
> 7. ¿Cuál es el **comportamiento en mantenimiento**, para no confundir error con entrega?
> 8. ¿Bajo qué **condiciones de uso o licencia** autorizas el consumo desde un tercero?
> 9. ¿Hay una **referencia de autorización por escrito** que pueda citar?
> 10. ¿Autorizas una **prueba con un UID de mi propiedad**, con lectura antes y después?

Y las preguntas específicas sobre el propio bot:

| # | Pregunta |
|---|---|
| 11 | ¿Cuál es el **ID de aplicación** del bot, para citarlo correctamente? |
| 12 | ¿De dónde toma el campo «likes posteriores»? ¿Es una lectura nueva del contador o el resultado de `anteriores + enviados`? |
| 13 | ¿Cómo se obtiene «likes enviados»? ¿Lo informa el juego o lo asume el bot? |
| 14 | La «cuota diaria», ¿la impone el bot o el juego? ¿Cuál es el valor real? |
| 15 | ¿Qué ocurre si el contador real no sube? ¿Lo reporta como fallo o como éxito? |

La pregunta 12 es la decisiva. Según la evidencia A, la respuesta más probable
es «es una suma». Si el desarrollador lo confirma, sabremos que el mensaje no
sirve como verificación y habrá que exigir una lectura independiente.

## E. Estado de la integración

**Sin cambios: solo lectura, envío real desactivado.** No se ha añadido ningún
adaptador, ninguna URL, ninguna credencial ni ningún token. La puerta
`dispatch_allowed` sigue intacta y *fail-closed* (verificado por prueba, ver
§G). No existe `DISCORD_BOT_TOKEN` en el repositorio y no debe añadirse.

## F. Límites que se han respetado

* No se extrajo ningún token, sesión, cookie ni tráfico privado.
* No se intentó eludir permisos ni límites. Cuando la API devolvió 401, se
  registró el 401 como resultado, no como obstáculo a rodear.
* No se accedió a ninguna cuenta ajena.
* No se automatizó ninguna cuenta de usuario (self-bot).
* No se inventaron endpoints ni se atribuyó al bot ningún repositorio. En
  particular, `blinover/HyperLikeSite` se descarta explícitamente: solo coincide
  por nombre.
* No se llamó a ningún endpoint de envío de terceros.

## G. Pruebas ejecutadas

| Suite | Resultado |
|---|---|
| Backend completo | `369 passed` |
| Solo Discord (unitaria + integración) | `41 passed` |
| Smoke test | `SMOKE OK` (11 secciones) |
| Puerta de envío | `simulated` con `performs_real_side_effects=false`; proveedor con efectos reales sin referencia → registro **rechazado** |

No se ha modificado código funcional en esta fase: era de investigación. Las
pruebas se ejecutan para demostrar que **no hay regresiones** y que la puerta
sigue cerrada.

## Hechos, hipótesis y bloqueantes

### Hechos (con fuente)

* El servidor «Hyper Ultra» existe, ID `1429128806559649794`, ~2132 miembros,
  creado el 2025-10-18 (B1–B6).
* El canal de bienvenida es `📜┃𝗥𝗘𝗚𝗟𝗔𝗦` (B7).
* El bot no tiene rastro público: ni repositorio, ni documentación, ni listado,
  ni sitio (B8–B10).
* El widget público está deshabilitado (B11).
* El enlace de canal aportado no es legible sin sesión (E3.1).
* El «después» reportado es exactamente `antes + enviados` (A).

### Hipótesis (no confirmadas)

* **H1.** El bot es de uso interno del servidor, sin API pública. Consistente
  con B8–B10 y B11, no probado.
* **H2.** Envuelve una API de terceros que recibe `uid + region + amount + key`.
  Sostenida por el prior art auditado de fases anteriores, no probada aquí.
* **H3** *(reforzada).* Los campos provienen del contador público, y el
  «después» se calcula en lugar de medirse. La aritmética exacta de A lo apoya.
* **H4.** La «cuota diaria» la impone el bot, no el juego. No probada.

### Bloqueantes

| # | Bloqueante | Se resuelve con |
|---|---|---|
| 1 | No hay endpoint ni documentación | Respuesta del desarrollador (D.1) |
| 2 | No hay contrato de autenticación | D.2 |
| 3 | No hay referencia de autorización por escrito | D.9 |
| 4 | No hay UID de prueba consentido | D.10 |
| 5 | No se puede leer el canal sin sesión | Acceso legítimo, o capturas del usuario |
| 6 | El «después» no es una medición independiente | D.12 |

Los bloqueantes 1, 2, 3 y 4 son los mismos de la fase anterior. Esta fase **no
los ha eliminado**; ha añadido el 6, que es nuevo y relevante.

## Siguiente paso más útil

**Una sola cosa:** enviar el mensaje de §D al desarrollador del servidor
«Hyper Ultra», empezando por la pregunta 1 (¿existe API documentada?) y la 12
(¿de dónde sale el «después»?).

Es más útil que cualquier búsqueda adicional, porque:

* Las búsquedas públicas ya se han agotado con resultado negativo (B8–B10).
* El servidor es privado por diseño (verificación nivel 4, widget apagado).
* Solo el desarrollador puede autorizar, y sin autorización el envío sigue
  desactivado de todos modos.

Mientras tanto, la alternativa razonable es usar la vía que **sí** está
verificada: el explorador de perfiles por UID (`POST /api/resolve`) y el
catálogo GALAXY, que son de solo lectura y no dependen de ningún proveedor
externo.

Si consigues capturas del canal de likes, tráeme al menos: el mensaje completo
del bot con su autor (para ver si es un bot o un webhook), y si aparece alguna
vez un fallo donde el contador no sube. Eso último distinguiría un servicio real
de uno que solo suma.
