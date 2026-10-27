# Evidencia observacional — HYPER LIKE APP

Recopilado: 2026-10-27
Clasificación: **observacional**, no prueba independiente de envío real.

Este documento separa tres cosas que es fácil confundir:

1. lo que el **usuario reportó** haber visto,
2. lo que **este proyecto comprobó** en fuentes públicas, y
3. lo que **no se pudo comprobar** y por qué.

## E1. Lo que el usuario reportó (no verificado por este proyecto)

| Campo | Valor reportado |
|---|---|
| Bot | «HYPER LIKE APP» (nombre visible) |
| Comando | consulta por UID |
| Likes anteriores | `23511` |
| Likes enviados | `+194` |
| Likes posteriores | `23705` |
| Cuota diaria | presente en la respuesta |
| Captura | **no adjuntada** (se anunció, no llegó) |
| Canal indicado | `discord.com/channels/1429128806559649794/1532523791681589271` |

Estado de esta evidencia: **reportada por el usuario**. No hay captura, no hay
registro de red, no hay transcripción literal. No se trata como prueba de que
se enviaran likes.

### Comprobación aritmética (esto sí es verificable)

```
23511 + 194 = 23705   → coincide exactamente
23705 − (23511 + 194) = 0
```

**Consecuencia importante.** El «después» no es una lectura independiente del
contador: es exactamente el resultado de sumar los enviados a los anteriores.
Un bot que calcula el después de esta forma **no puede demostrar por sí mismo**
que el contador del juego haya cambiado. Muestra `antes + enviados`.

Esto no prueba que el bot mienta. Prueba que su mensaje, por sí solo, **no
aporta evidencia independiente**. Para confirmar un aumento hace falta leer el
contador por una vía separada, antes y después, como ya exige
`is_confirmed()` en `backend/app/discord_bot.py`.

## E2. Lo que este proyecto comprobó en fuentes públicas

| # | Hecho | Fuente | Fecha | Confianza |
|---|---|---|---|---|
| E2.1 | La invitación `discord.gg/hyperultra` existe y resuelve sin autenticación | `GET discord.com/api/v10/invites/hyperultra` → HTTP 200 | 2026-10-27 | Alta |
| E2.2 | El servidor es «𝗛𝘆𝗽𝗲𝗿そ𝗨𝗹𝘁𝗿𝗮» (Hyper Ultra) | Campo `guild.name` de la misma respuesta | 2026-10-27 | Alta |
| E2.3 | ID del servidor: `1429128806559649794` | Campo `guild.id` | 2026-10-27 | Alta |
| E2.4 | ~2132 miembros, 41 en línea | `approximate_member_count` / `approximate_presence_count` | 2026-10-27 | Alta (aproximado por diseño de Discord) |
| E2.5 | Servidor creado el 2025-10-18 15:27:39 UTC | Decodificación del snowflake del gremio | 2026-10-27 | Alta |
| E2.6 | Canal de bienvenida público: `📜┃𝗥𝗘𝗚𝗟𝗔𝗦`, ID `1502450868757332019` | Campo `channel` de la invitación | 2026-10-27 | Alta |
| E2.7 | El canal aportado por el usuario (`1532523791681589271`) existe como snowflake válido, creado el 2026-07-30 23:02:24 UTC | Decodificación del snowflake | 2026-10-27 | Alta (la fecha sí; el nombre del canal **no**) |
| E2.8 | El ID del servidor no aparece en **ningún** repositorio público | Búsqueda de código en GitHub: `"1429128806559649794"` → 0 resultados | 2026-10-27 | Alta |
| E2.9 | «HYPER LIKE APP» no aparece en ningún repositorio público | Búsqueda de código en GitHub: `"HYPER LIKE APP"` → 0 resultados | 2026-10-27 | Alta |
| E2.10 | El bot no está listado en directorios públicos de bots | `discord.bots.gg` con `hyper`, `hyper like`, `freefire` → sin coincidencia | 2026-10-27 | Media (un directorio; otros bloquean) |
| E2.11 | El widget público del servidor está **deshabilitado** | `GET guilds/…/widget.json` → HTTP 403 «Widget Disabled» | 2026-10-27 | Alta |
| E2.12 | `blinover/HyperLikeSite` no tiene relación con Free Fire | Inspección del repo: andamiaje Vue por defecto | 2026-10-27 | Alta |

### Nota sobre el enlace del canal

El enlace `discord.com/channels/…` que aportó el usuario es un enlace de
**cliente**, no una fuente pública. Abrirlo sin sesión devuelve una página SPA
genérica de Discord con **cero** contenido del canal (comprobado: 0 menciones
de «hyper» o «like app» en el HTML). Por eso E2.7 solo confirma que el ID es un
snowflake válido y su fecha de creación; **no** confirma el nombre del canal ni
su contenido.

## E3. Lo que no se pudo comprobar, y por qué

| # | No comprobado | Motivo exacto |
|---|---|---|
| E3.1 | Contenido del canal de likes | La API de Discord devuelve HTTP 401 «Unauthorized» sin sesión. Comprobado para `channels/<id>`, `channels/<id>/messages` y `guilds/<id>/channels`. |
| E3.2 | Nombre del canal `1532523791681589271` | El widget está deshabilitado (E2.11) y la API exige autenticación (E3.1). |
| E3.3 | Comandos exactos del bot | No hay documentación pública ni el bot está listado. |
| E3.4 | ID de la aplicación del bot | No visible sin acceder al servidor. |
| E3.5 | Desarrollador, sitio web, repositorio | No se encontró ninguno vinculado por evidencia. |
| E3.6 | Endpoint o API del servicio | No documentado en ninguna fuente pública consultada. |
| E3.7 | Regiones admitidas y límites | No publicados. |
| E3.8 | Que el «+194» corresponda a un aumento real del contador | Sin acceso al contador del juego por vía independiente. Además E1 muestra que el «después» es una suma calculada. |

### Limitaciones de las herramientas en esta fase

* Búsqueda web general: **no disponible**. DuckDuckGo (`html.duckduckgo.com`)
  devolvió HTTP 202 con CAPTCHA; Mojeek, HTTP 403; Marginalia, redirección.
  Top.gg devolvió 403 «Just a moment…» (Cloudflare).
* Tavily: cuota agotada en la fase anterior.
* La ausencia de resultados web es una limitación del entorno, **no** prueba de
  que el bot no exista.

## E4. Conclusión de la evidencia

* El **servidor** existe y está identificado con certeza (E2.1–E2.6).
* El **bot** no tiene rastro público: ni repositorio, ni documentación, ni
  listado en directorios, ni sitio (E2.8–E2.10, E3.3–E3.6).
* La **respuesta reportada** es consistente en forma con el prior art ya
  documentado, pero su «después» es aritméticamente derivado (E1), así que no
  constituye prueba de envío real.
* El **canal** concreto no se pudo leer (E3.1, E3.2). No se afirma nada sobre
  su contenido.

Por tanto: la integración sigue en **solo lectura** y el envío real sigue
**desactivado**.
