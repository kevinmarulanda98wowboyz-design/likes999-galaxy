# HYPER LIKE APP — Informe de evidencias

> **Actualizado el 2026-10-27.** Este informe corresponde a la primera búsqueda,
> hecha *sin* enlace de servidor. La fase siguiente aportó
> `discord.gg/hyperultra`, que permitió identificar el servidor. Ver el informe
> vigente: **`docs/HYPERLIKE-PUBLIC-SOURCES.md`**, con la evidencia cruda en
> `docs/evidence/hyperlike-observational.md`. Donde ambos difieran, manda el
> informe vigente. El resultado principal no cambia: sigue sin haber proveedor
> autorizado y el envío real sigue desactivado.

Fecha de la investigación: 2026-10-27
Alcance: identificar el servicio, sus comandos y su formato de respuesta, y
decidir si es integrable en LIKES 999 GALAXY.

> **Nota sobre las evidencias.** En la petición se anunciaban «evidencias
> públicas del bot HYPER LIKE APP de Discord», pero no se adjuntó ninguna
> captura, enlace ni transcripción. Todo lo que sigue proviene de búsqueda
> pública propia, no de material aportado por el usuario. Las conclusiones se
> rebajarán o cambiarán si aparecen esas evidencias.

## 1. Método

Se buscó, en este orden y con estas herramientas:

| Fuente | Consulta | Resultado |
|---|---|---|
| API de GitHub (repositorios) | `hyper like free fire`, `hyperlike`, `hyper-like`, `hyper_like`, `hyperlikes`, `hyperlike freefire`, `hyper likes ff`, `hyperlike bot` | Ningún repositorio relevante |
| API de GitHub (código) | `"HYPER LIKE APP"`, `"hyper like app"`, `"hyperlike" discord`, `"Hyper Like" discord bot` | 0 resultados pertinentes |
| API de GitHub (código) | `"likes enviados"`, `"likes anteriores" free fire`, `"likes posteriores"`, `"cuota diaria" free fire` | Prior art relevante (ver §3) |
| Web (DuckDuckGo, Bing, lite) | `"HYPER LIKE APP" discord free fire`, `"hyper like app" bot` | Bloqueado por CAPTCHA en los tres |
| Tavily (búsqueda) | varias | Cuota del plan agotada (HTTP 432) |

La búsqueda web general **no pudo completarse**: los tres motores devolvieron
CAPTCHA. Por tanto, la ausencia de resultados web no es evidencia de que el
servicio no exista; es una limitación de este entorno, declarada aquí en lugar
de disimulada.

## 2. Qué es un hecho comprobado

1. **No existe ningún repositorio público llamado «HYPER LIKE APP».** Cero
   resultados en búsqueda de repositorios y de código con las variantes
   anteriores.
2. **El único resultado que coincide por nombre no tiene relación con Free
   Fire.** `blinover/HyperLikeSite` es un andamiaje por defecto de Vue 3 (creado
   2025-06-27, último push 2025-06-28, 0 estrellas, sin licencia) más un
   `backend/main.py` que devuelve `{"message": "Hello from FastAPI!"}`. Su
   `README.md` es el texto genérico de la plantilla de Vue. Se descarta.
3. **No hay documentación oficial ni API autorizada publicada** con ese nombre.
4. **Los nombres «HYPER LIKE APP» y «Legacy7» no aparecen en ningún artefacto
   público** que se haya podido consultar.

## 3. Prior art real y relevante (no es el servicio, pero explica la forma)

Estos sí existen y son auditables. Se usan como referencia de **forma** de la
respuesta, nunca como integración.

### 3.1 `voidh7/Gregory-BotV1` — `src/commands/member/likeff.js`

Bot de WhatsApp (JavaScript, 1 estrella, licencia NOASSERTION, último push
2025-09-29). Implementa `/likeff <uid>` y llama a
`https://world-ecletix.onrender.com/api/likesff?id=<uid>`.

Lo importante es el **formato de respuesta que consume**, porque coincide campo
a campo con lo descrito en la petición:

```
ID do Jogador, Apelido, Região, Nível, Experiência,
Likes Antes, Likes Depois, Likes Enviados
```

Además maneja tres estados: sistema en mantenimiento, ID inválido, y «ya recibió
likes hoy» (detectado cuando `Likes Enviados` empieza por `0`).

Nivel de confianza: **alto** para el formato del mensaje (el código está
publicado). **Nulo** para la existencia del servicio: el host responde `404` en
su raíz (comprobado 2026-10-27, sin llamar al endpoint de envío).

### 3.2 `cauaitalo432-wq/Bot-frefire` — `like.js`

Bot de Telegram (HTML, 1 estrella, sin licencia, último push 2026-04-10).
Llama a `https://salatwo.squareweb.app/api/bot/add-like?key=...&region=br&uid=...&amount=200`.

Dos observaciones:

* **Tiene credenciales reales incrustadas en el código** (token de Telegram y
  `apiKey` de proveedor). No se reproducen aquí y no se han usado.
* El host responde `408` en su raíz (comprobado 2026-10-27).

Nivel de confianza: **alto** para el patrón `key + region + uid + amount`;
**nulo** para la disponibilidad del servicio.

### 3.3 `silvereszno7/api-free-fire-likes`

Flask, 4 archivos, descrito como «API verificada para checar likes no Free Fire».
Al leer `main.py`, el propio código dice `# ==================== DADOS SIMULADOS
====================` y sirve un `PLAYER_DATABASE` hardcodeado con tres jugadores
ficticios (`123456`, `789012`, `345678`).

Nivel de confianza: **alto**. Es un ejemplo didáctico simulado que se anuncia
como «API verificada». Ilustra exactamente el riesgo de tomar un `success: true`
por una entrega real.

### 3.4 `User090807/freefire-like-bot-discord`

«Integración planeada» entre un bot de Discord y una API de likes. Su propio
`README.md` dice que **no es ejecutable** (faltan `main.py` y
`requirements.txt`), y `jobs.py` contiene `simulate_job_progress`, que duerme
0,5 s y marca `completed` sin contactar a nadie. Su `.env.example` declara
`MAX_LIKES_PER_DAY=100` y `FREEFIRE_REGION=IND`.

Nivel de confianza: **alto**. Es una simulación con envoltorio de Discord; sirve
como referencia para el diseño de cuota y de estados de trabajo.

## 4. Hipótesis (no hechos)

* **H1.** «HYPER LIKE APP» es un bot privado o de invitación, sin repositorio ni
  documentación pública. *No verificable con las herramientas disponibles.*
* **H2.** Los bots de este tipo envuelven una API de terceros que recibe
  `uid + region + amount + key`. Sostenida por §3.1, §3.2 y §3.4, pero no prueba
  nada sobre «HYPER LIKE APP».
* **H3.** Los campos «likes antes/después» que muestra el bot provienen del
  contador público de perfil, no de una confirmación independiente. Si es así,
  un `+200` mostrado podría no corresponder a likes realmente añadidos.
* **H4.** La «cuota diaria» es una decisión del propio bot (como
  `MAX_LIKES_PER_DAY=100` en §3.4), no una garantía del juego.

Ninguna de las cuatro se ha podido confirmar. No se ha escrito código que
dependa de ellas.

## 5. Respuesta a los objetivos 1 y 2

* **Objetivo 1 (comandos públicos y parámetros):** no verificable. No hay
  artefacto público de «HYPER LIKE APP» que inspeccionar. Los comandos
  *análogos* observados en prior art son `/like <uid>`, `/like <uid> <region>` y
  variantes con prefijo (`!like`, `/likeff`).
* **Objetivo 2 (respuestas por UID):** no verificable para ese servicio. La
  forma reportada (apodo, likes antes, likes enviados, likes después, cuota
  diaria) coincide con §3.1, lo que es consistente pero **no** prueba identidad
  ni funcionamiento.

## 6. Conclusión

No hay evidencia pública que permita tratar a «HYPER LIKE APP» como proveedor
autorizado, ni documentación, ni endpoint verificable, ni licencia. Por la
regla del proyecto, el envío real permanece **desactivado**.

Lo que sí se ha podido hacer con base firme es implementar el **equivalente
funcional de solo lectura**: comandos, plan, tarjeta de resultado antes/después
y cuota, con la regla de que nada se marca CONFIRMADO sin un aumento medido del
contador. Ver `docs/DISCORD-INTEGRATION.md`.

## 7. Qué falta para confirmar el proveedor

Ver la lista priorizada en `docs/DISCORD-INTEGRATION.md` §5. En resumen: una URL
base documentada, el contrato de autenticación, los códigos de región admitidos,
una referencia de autorización por escrito, y un UID de prueba consentido con
lectura de contador antes y después.
