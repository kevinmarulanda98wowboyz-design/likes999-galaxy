# Limitaciones, riesgos y tareas pendientes

**Actualizado:** 2026-10-28 (Misión 8).

## Limitaciones (por diseño)

0. **Portal y panel (Misión 4).**
   - **No hay proveedor autorizado**: el envío real está deshabilitado y el
     portal lo declara con el estado `no_disponible`. No se simula un envío.
   - **El limitador por IP vive en memoria**: se reinicia con el proceso y no se
     comparte entre instancias. Antes de desplegar varias instancias hace falta
     un almacén común (Redis o equivalente).
   - **Sin 2FA y con un único usuario administrador**, configurado por entorno.
   - **`python-multipart` es una dependencia nueva**, imprescindible para que
     FastAPI lea los formularios HTML del portal y del login.
   - **Sesiones sin almacén**: son tokens firmados sin estado, así que no se
     pueden revocar individualmente antes de su caducidad.

1. **No se envían likes reales.** No existe un proveedor autorizado; el envío
   está desactivado y solo hay un adaptador simulado. Ver `docs/RESEARCH.md`.
2. **La región de un UID no siempre se puede deducir.** El resolutor de Fase 2
   identifica el perfil y el clúster, pero los códigos de envío permitidos
   (`BR, SAC, US, NA`) comparten clúster: la región exacta **debe** elegirla el
   operador. Ante ambigüedad el sistema reporta `ambigua` con candidatas, nunca
   una región por defecto. Ver `docs/REGION-DETECTION.md`.
3. **El catálogo de perfiles por defecto es offline y de prueba.** El resolutor
   activo (`offline-catalog`) es determinista y sin red; sus datos no son
   perfiles reales. Un resolutor remoto (`remote-http`) está disponible pero
   deshabilitado por defecto y sin credenciales configuradas.
4. **La verificación requiere un proveedor que sepa leer.** Sin una lectura de
   contador independiente, el estado máximo alcanzable es `no_confirmado`.
5. **El envío real está bloqueado por código, no solo por configuración.** La
   puerta `dispatch_allowed` (Fase 3) rechaza cualquier adaptador con efectos
   reales que no esté autorizado y acreditado, incluso con
   `LIKES999_DRY_RUN=false`. El esqueleto `providers/template.py` no tiene
   endpoints y está fuera del registro por defecto.
6. **Los límites de tasa por IP siguen en memoria.** La *idempotencia* y el
   *cooldown* ya son correctos entre procesos (Misión 7: índice único +
   `BEGIN IMMEDIATE`), pero el limitador de tasa por IP es por proceso y no se
   comparte entre instancias. En un despliegue con varias instancias hace falta
   un almacén común (Redis) para que sea global de verdad. Nota adicional: SQLite
   serializa todas las admisiones con `BEGIN IMMEDIATE`; es correcto y suficiente
   para el prototipo, pero para producción corresponde PostgreSQL.
7. **Sin pruebas instrumentadas (Android) ni en dispositivo físico en esta
   sesión.** Se compiló el APK y se ejecutaron las 35 pruebas unitarias; la
   instalación en un dispositivo concreto no se pudo verificar aquí. La Misión 8
   tampoco pudo probarlo: sigue pendiente el procedimiento de
   `docs/ANDROID-DEVICE-TESTING.md`.
7b. **Copia de seguridad y retención (Misión 8).** Ya existe un procedimiento de
   respaldo en caliente y verificación (`backend/scripts/backup_db.py`), probado
   con escritura concurrente. Lo que **no** existe todavía es su automatización:
   nadie programa el respaldo; lo lanza el operador. Para una beta más grande
   hace falta una tarea programada y una política de conservación (cuántos
   respaldos se guardan y cuánto tiempo), y borrar los respaldos cuando caduque
   la retención, porque contienen UIDs. Ver `docs/MISION-8-BETA-PRIVADA.md`.
8. **La clave API vive en el dispositivo del operador.** El APK no lleva
   secretos y el almacén está cifrado con el Keystore, pero un dispositivo
   comprometido (root, malware con el Keystore desbloqueado) sigue siendo un
   vector. Mitigación: claves de rol mínimo y rotación periódica.

## Riesgos

| Riesgo | Nivel | Mitigación |
|---|---|---|
| Exponer el backend sin auth | **Cerrado** | Auth por clave API + roles + panel con Basic. Verificado: sin credenciales `401`, rol insuficiente `403` |
| Que alguien conecte un proveedor no autorizado | Medio | Solo se registra `simulated`; los adaptadores reales requieren revisión explícita |
| Uso del sistema para spam | Medio | Límites por UID/IP/global + cooldown + auditoría |
| Fuga de datos del panel admin | **Cerrado** | Panel exige Basic; no muestra secretos y redacta payloads |
| Fuga de la clave API por volcado de BD | Bajo | Solo se guarda HMAC-SHA256 con pepper; la clave en claro se muestra una vez |
| Secretos filtrados al repositorio | Bajo | `.gitignore` cubre `.env`; se añadió `.env.example` sin valores |
| SQLite no apto para alta concurrencia | Bajo | Suficiente para prototipo; migrar a Postgres en producción |
| Dispositivo del operador comprometido | Medio | Clave en Keystore cifrado; usar rol mínimo y rotar claves |
| Fuerza bruta contra el login del panel | **Cerrado** | Límite por IP (`LIKES999_ADMIN_LOGIN_ATTEMPTS_PER_HOUR`), probado en vivo (`429`). Ver `docs/MISION-5-VALIDACION-BETA.md` §D-M5-2 |
| Evasión de límites con `X-Forwarded-For` falsificado | **Cerrado** | La cabecera solo se confía con `LIKES999_TRUST_FORWARDED_FOR=true`. §D-M5-3 |
| Divulgación del mapa de rutas por `/docs` | **Cerrado** | `LIKES999_ENABLE_API_DOCS` desactivado en producción. §D-M5-4 |
| Retención de la IP tras retirar el consentimiento | **Cerrado** | `withdraw` borra `client_ip`. §D-M5-1 |
| Desbordamiento del panel en móvil | **Cerrado** | `.row > * { min-width: 0 }`; auditoría a 360/390/400 px sin desbordamiento. §D-M5-5 |
| El compose no arranca en producción | **Cerrado** | `LIKES999_SESSION_SECRET` exigida en `docker-compose.yml`. §D-M5-6 |
| Solicitudes duplicadas por reintento concurrente | **Cerrado** | Índice único parcial `uq_requests_idempotency_key` + `BEGIN IMMEDIATE`. Verificado entre procesos. Ver `docs/MISION-7-INTEGRIDAD-TRANSACCIONAL.md` §D-M7-1 |
| Cooldown y límites eludidos en concurrencia | **Cerrado** | `begin_immediate` serializa comprobar+insertar entre conexiones y procesos. §D-M7-1 |
| `idempotency_key` sin restricción única en BD | **Cerrado** | Índice único parcial con predicado `idempotency_key != ''`. §D-M7-1 |
| `bandit` no se ejecuta en CI | **Cerrado** | Job `security` en `.github/workflows/ci.yml` con gate propio (`scripts/bandit_gate.py`). §D-M7-4 |
| Candado en memoria no cruza procesos | **Cerrado** | La garantía vive en la BD; el candado pasa a ser solo optimización. §D-M7-1 |
| Migración del índice sobre datos con duplicados | **Cerrado** | La migración se detiene con error y huellas SHA-256, sin borrar filas. §D-M7-2 |

## Tareas pendientes

1. ~~**Autenticación y autorización** de la API y del panel admin.~~ **Hecho**:
   clave API + roles `viewer`/`operator`/`admin`, panel con HTTP Basic, secretos
   por variables de entorno y rechazo de arranque inseguro en producción.
2. **Rate limiting distribuido** (Redis) si se despliega en varias instancias.
3. **Migración a PostgreSQL** para producción (el código ya usa SQLAlchemy).
4. **Adaptador de proveedor real**, solo si aparece uno con ToS compatibles
   (checklist en `docs/PROVIDERS.md`).
5. **Confirmación del servicio "Legacy7"/"LegacyC7".** La tienda
   (`legacyc7.com.br`) está identificada pero no confirmada como *el mismo*
   servicio que el bot; y el bot ("LEGACYC7 Bot", comando `/like UID`) está
   confirmado como servicio real por capturas del usuario, pero **sin evidencia
   de que sea el mismo sistema que la web**. Ninguno es integrable (sin API
   pública, sin ToS de integración). Ver `docs/LEGACYC7-RESEARCH.md` §8.
   Pendiente: que el usuario aporte un enlace cruzado (bot→web o web→grupo) para
   cerrar la identidad.
6. **Pruebas instrumentadas en Android** y prueba en dispositivo físico. El
   procedimiento está en `docs/ANDROID-DEVICE-TESTING.md`; **no ejecutado** en
   esta sesión por no haber un dispositivo conectado.
7. **Firma de release** con el procedimiento de `docs/BUILD.md`.
8. **CI** que ejecute `pytest`, el smoke test y `gradlew test` en cada push.
   **Hecho en parte (Misión 7):** el workflow ejecuta tests, smoke y `gradlew`,
   y añade un job `security` con el gate de Bandit. No se ha visto correr en
   GitHub porque este clon no tiene remoto. Ver
   `docs/MISION-7-INTEGRIDAD-TRANSACCIONAL.md` §D-M7-4.
9. **Adaptador real del bot de WhatsApp.** La lógica de decisión (`/like UID`)
   está implementada y probada en `backend/app/whatsapp.py`, con endpoint de
   simulación. Falta el transporte (sesión de WhatsApp) y el despliegue; ver
   `docs/WHATSAPP-INTEGRATION.md`.
10. **Autorización de un proveedor real.** Única vía: permiso escrito de Garena.
    Estado y fuentes en `docs/PROVIDER-AUTHORIZATION.md`.
11b. **Prueba privada con voluntarios (Misión 8).** El procedimiento está listo
    (`backend/scripts/beta_rehearsal.py` y `docs/MISION-8-BETA-PRIVADA.md` §5),
    pero la prueba con personas reales no se ha ejecutado: requiere que la
    persona operadora autorice el grupo. Pendiente también automatizar el
    respaldo (ver 7b) y cerrar los puntos de §7.2 antes de ampliar el grupo.
11c. **Auditoría de la Misión 9.** Informe en `docs/MISION-9-AUDITORIA.md`.
    Corregidos dos problemas de gravedad media: el respaldo se creaba legible
    por otros usuarios (ahora 600/700) y no había restauración reproducible
    (ahora `backup_db.py --restore`, que nunca sobrescribe un archivo). Sigue
    pendiente la prueba en un dispositivo Android físico: este entorno no tiene
    JDK, SDK ni `adb`, y esa prueba no se simula.
11d. **Cierre y preparación (Misión 10).** Informe en `docs/MISION-10-CIERRE.md`.
    Documentos nuevos: `docs/BACKUP-POLICY.md` (política de copias, sin
    automatizar), `docs/ANDROID-TEST-CHECKLIST.md` (Redmi 15C, sin ejecutar) y
    `docs/BETA-READINESS.md`. No se modificó código. Pendientes: prueba física
    Android, decisión del operador sobre copias, hoja de invitación y detener
    dos procesos `uvicorn` residuales de misiones anteriores (puertos 18091 y
    18801, solo loopback, `DRY_RUN=true`, bases en `/tmp`).
11e. **Auditoría de producto y web (Misión 11).** Informe en
    `docs/MISION-11-RESULTADO.md`. Se añadió una página de inicio pública en
    `/`, se muestra el motivo real cuando una solicitud es rechazada, y una
    navegación de navegador sin sesión va al formulario de login en lugar del
    JSON 401. **Los dos procesos `uvicorn` residuales (PID 52605 y 68323) se
    detuvieron** con `kill` dirigido; sus bases en `/tmp` no se borraron. No se
    habilitó el envío real ni se desplegó nada. Pendiente: prueba física en el
    Redmi 15C (sin cambios).
11f. **Validación operativa desde Android (Misión 12).** Informe en
    `docs/MISION-12-VALIDACION-ANDROID.md`. Se añadió
    `backend/scripts/run_test_server.sh` (lanzador de prueba en red local con
    secretos efímeros y `DRY_RUN=true`). El host de vista previa del entorno se
    descartó: es **público y sin autenticación** (verificado leyéndolo desde un
    servicio externo). La validación del flujo en un servidor real pasó
    (consentimiento, token, aislamiento, consulta, retirada). Hallazgos de
    privacidad F1, F2 y F3, **corregidos en la Misión 13** (ver 11g). La prueba
    física en el Redmi 15C sigue pendiente (sin dispositivo en el entorno).

11g. **Borrado y retención de datos personales (Misión 13).** Informe en
    `docs/MISION-13-PRIVACIDAD-RETENCION.md`. Se corrigieron los tres hallazgos
    de la Misión 12:
    - **(F1) Retirada con borrado real en todas las tablas.** `withdraw()` ahora
      delega en `app.privacy.erase_submission()`, que vacía la fila del portal,
      la fila de `like_requests` ligada a la solicitud y **cualquier otra fila
      de `like_requests` del mismo UID e IP** (incluidos intentos duplicados
      rechazados), y anonimiza las `counter_observations` de ese UID. Es
      transaccional e idempotente. Verificado: tras retirar, ninguna tabla
      contiene el UID ni la IP (`scripts/verify_m13_privacy.py`).
    - **(F2) Un rechazo no crea fila ni token.** Un envío duplicado (o cualquier
      rechazo por límite/validación) ya no crea una fila `active` en
      `public_submissions` ni emite un token; devuelve un estado HTTP honesto
      (429 para el límite, 409 para la clave de idempotencia, 400 para
      validación) y una página "Solicitud no aceptada". La carrera concurrente
      sigue colapsando a una sola fila.
    - **(F3) Página de privacidad pública** en `/privacidad`, enlazada desde el
      portal y la portada: qué datos se recopilan, para qué, qué es obligatorio,
      el token y el acceso privado, qué ocurre al retirar, plazos de retención y
      el estado real de entrega. **No inventa** identidad legal: sin
      `LIKES999_PRIVACY_CONTROLLER` y `LIKES999_PRIVACY_CONTACT` muestra un
      marcador explícito y deja constancia de que la beta pública queda
      bloqueada.
    - **Retención ampliada.** `POST /api/public/purge` (rol admin) aplica ahora
      tres reglas: `public_submissions` (retiradas **y** activas caducadas),
      `like_requests` (con sus `audit_events`) y `counter_observations`. Nuevas
      variables: `LIKES999_REQUEST_RETENTION_DAYS` y
      `LIKES999_OBSERVATION_RETENTION_DAYS` (por defecto 30, `0` desactiva).
    - **Honestidad.** El texto del portal ya no promete una purga inexistente:
      coincide con el comportamiento real.

11h. **Purga programada y preparación operativa (Misión 14).** Informe en
    `docs/MISION-14-RESULTADO.md`.
    - **No hay planificador activo en este entorno.** No existe un servicio
      residente que purgue: PID 1 es el agente y no hay `cron`, `systemd`, `at`
      ni `anacron`. La purga se ejecuta **a mano** con
      `backend/scripts/run_purge.py`. Las plantillas de `deploy/scheduler/` son
      **opcionales** y el operador debe instalarlas en su propio host.
    - **Una sola purga a la vez.** El runner toma un bloqueo `flock` no
      bloqueante; las ejecuciones solapadas salen con código `2`. El kernel
      libera el bloqueo si el proceso muere.
    - **El estado no lleva datos personales.** El archivo de estado (permisos
      `0600`, escritura atómica) guarda solo conteos, tiempos, ventanas de
      retención y el *tipo* de error, nunca un UID, IP, token ni contenido de
      filas.
    - **`0` desactiva, no borra todo.** `LIKES999_PUBLIC_RETENTION_DAYS`,
      `LIKES999_REQUEST_RETENTION_DAYS` y `LIKES999_OBSERVATION_RETENTION_DAYS`
      a `0` desactivan su regla. Verificado.
    - **`--dry-run` no cambia nada.** Cuenta lo que se borraría y hace rollback;
      el informe devuelto lleva `dry_run: true` para no confundirlo con una purga
      real. También disponible como `POST /api/public/purge?dry_run=true`.
    - **La purga no toca las copias de seguridad.** Una copia antigua puede
      contener datos ya borrados de la base viva; por eso `docs/BACKUP-POLICY.md`
      §6 manda eliminar las copias vencidas.
    - **Evidencia y regresiones.** `backend/scripts/verify_m14_purge.py`
      (reproducible, base desechable) y `backend/tests/test_m14_purge_runner.py`
      (23 pruebas). Suite completa: 745 pasan.

## Limitaciones de la fase GALAXY (explorador de perfiles)

11. **No hay proveedor de perfiles reales configurado.** La fuente por defecto es
    `offline-sample`, que genera datos de ejemplo marcados `is_real_data: false`.
    La fuente `remote-http` existe y está probada contra un servidor local, pero
    necesita `LIKES999_PROFILE_API_BASE_URL` y `LIKES999_PROFILE_API_KEY` de un
    servicio real con condiciones de uso compatibles. Hasta entonces, **todo
    perfil que se ve en la app es de ejemplo y así se etiqueta**.
12. **No existe render del personaje.** La vista previa es una composición de
    iconos de catálogo, con aviso explícito de que no es un render oficial. La
    app no construye ninguna URL de render: solo la aceptaría de un servicio
    verificado.
13. **La cobertura de iconos es del 95 %**, medida sobre una muestra aleatoria de
    60 objetos. No es una garantía sobre los 30.588. Los objetos sin icono se
    muestran con un marcador "sin imagen" (nunca con el icono de otro objeto).
14. **Los iconos vienen de un CDN de terceros** (`AfnanTawsif/ff-catalog` vía
    jsDelivr). Su disponibilidad y licencia no dependen de este proyecto. Si el
    CDN desaparece, los iconos dejan de verse; el resto de la app sigue igual.
15. **Las estadísticas de partida** (partidas, victorias, eliminaciones) quedan
    `no_consultado`: el endpoint de perfil no las devuelve y no hay fuente
    integrada. La app lo explica en pantalla en vez de mostrar ceros.
16. **El catálogo no se refresca solo.** Es un archivo generado
    (`backend/scripts/import-catalog.py`, versión `2025-09-06`). Actualizarlo
    requiere volver a ejecutar el importador.
17. **La caché de perfiles es en proceso.** Con varias instancias del backend, cada
    una tiene la suya. Para producción haría falta un almacén compartido (Redis),
    igual que con el rate limiting.
18. **La interfaz de Discord es de solo lectura.** `POST /api/discord/simulate` y
    `POST /api/discord/result-card` parsean, planifican y renderizan; no envían
    nada y no pueden alcanzar la puerta de envío (no la importan). No hay bot de
    Discord conectado: no existe un `DISCORD_BOT_TOKEN` en este repositorio, y no
    debe añadirse hasta que haya un proveedor autorizado.
19. **El servidor «Hyper Ultra» sí existe, pero el bot «HYPER LIKE APP» no tiene
    rastro público.** La invitación `discord.gg/hyperultra` resuelve sin
    autenticación al servidor `1429128806559649794` (~2132 miembros, creado el
    2025-10-18). En cambio, ni el ID del servidor ni el nombre del bot aparecen
    en ningún repositorio público, y el bot no está listado en directorios
    (ver `docs/HYPERLIKE-PUBLIC-SOURCES.md` y
    `docs/evidence/hyperlike-observational.md`). No es un proveedor.
19b. **El «después» que muestra el bot es una suma calculada, no una medición.**
    En la muestra reportada, `23511 + 194 = 23705` de forma exacta. Ese mensaje
    no puede demostrar por sí solo que el contador del juego haya subido. Es la
    razón por la que `is_confirmed()` exige una lectura independiente antes y
    después, y no acepta un estado ni un delta del llamante.
20. **La búsqueda web general no pudo completarse** en este entorno: DuckDuckGo
    devolvió CAPTCHA (HTTP 202), Mojeek HTTP 403, Marginalia redirección, Top.gg
    403 (Cloudflare), y la cuota de Tavily estaba agotada. La ausencia de
    resultados web es una limitación del entorno, no prueba de que el bot no
    exista.
20b. **El canal de likes aportado por el usuario no se pudo leer.** El enlace
    `discord.com/channels/…` es un enlace de cliente: sin sesión la API devuelve
    HTTP 401 y la página HTML es un cascarón SPA sin contenido. El widget
    público del servidor está deshabilitado (HTTP 403). No se afirma nada sobre
    el contenido de ese canal.
20c. **`likesff.online` está caído.** El dominio sigue registrado y pagado hasta
    2027, pero sus nameservers devuelven SERVFAIL (no NXDOMAIN): la zona no
    responde. No hay servicio al que conectarse. Ver
    `docs/LIKESFF-ONLINE-RESEARCH.md`.
20d. **El ecosistema de clones de `likesff.online` contiene material peligroso.**
    `kratosstore280-web/Likes-premium` publica una **sesión completa de WhatsApp**
    (`auth_info/` con `creds.json` y cientos de pre-keys), y tres repositorios
    incrustan claves de API `LIKESFF-…`. **No clonar ni usar ninguno de esos
    repositorios.** No se ha leído el contenido de `auth_info/` ni se ha usado
    ninguna clave.
20e. **No hay ninguna evidencia pública que vincule a Guild Manager / GM Studios
    con Hyper Ultra ni con el bot.** El ID del servidor y el nombre del bot dan
    0 resultados en código público; los repositorios llamados «Guild Manager»
    son de otros juegos. Si existe relación, no es pública. Ver
    `docs/GUILD-MANAGER-INQUIRY.md`.
20f. **EMON AXC (`api.freefirelike.com`) no cubre nuestras regiones.** El
    proveedor documenta soporte para BD, Nepal, SG, MENA, PK, TH, VN, TW, ID, EU
    y CIS. Nuestra allowlist es `BR, SAC, US, NA`. **La interseccion es vacia.**
    Es el proveedor mejor documentado examinado hasta ahora (referencia publica,
    contrato de errores verificable, changelog tecnico), pero no puede atender a
    usuarios de LATAM ni de Brasil. Ver `docs/EMON-AXC-RESEARCH.md`.
20g. **EMON AXC no ofrece lectura del contador de likes del jugador.** Sus
    endpoints de lectura (`/details`, `/states`, `/statesraw`, `/track`) informan
    sobre el **uso de la clave**, no sobre el perfil. Sin una lectura
    independiente del contador, `is_confirmed()` no puede alcanzar «confirmado»
    y el resultado de cualquier prueba queda como **no confirmado**.
20h. **EMON AXC no publica precios ni autorizacion de integracion.** El modelo
    es exclusivo para revendedores y todo se negocia por WhatsApp o Telegram. No
    hay entidad legal, jurisdiccion ni correo electronico publicados. Tampoco
    hay endpoint publico que liste los paquetes disponibles. **No se llamo a
    `/like` ni a `/api/logs/{id}/resend`** (los dos unicos endpoints con efectos
    reales) ni se accedio al panel de administracion.
20i. **Ningun proveedor examinado cubre hoy BR y LATAM con API documentada.** De
    11 candidatos, ninguno cumple a la vez: region documentada, sin credenciales
    del jugador, precio o autorizacion publicos, y verificacion independiente
    posible. Dos hosts estan muertos (hubsdev.com, rexapi.com.br), varios usan
    cuentas invitado o pools de tokens ajenos, y los dos servicios reales vivos
    (FFDEV y LikesFF Global) **no ofrecen API de terceros**. Ver
    `docs/LATAM-PROVIDER-RESEARCH.md`.
20j. **FFDEV lista BR, SAC y NA en su README, pero en el sitio vivo los tres
    botones estan deshabilitados** («BR region is under maintenance»). Es un caso
    concreto de por que no se debe inferir compatibilidad por el nombre, el
    idioma o la documentacion sin comprobar el servicio en funcionamiento.
20k. **`ffinfo.site` (ecosistema FFDEV) si lee el contador de likes por UID.**
    Es la primera capacidad de verificacion independiente encontrada en todo el
    proyecto, y resolveria el bloqueante que descalifico a EMON AXC. Pero **no
    es una API publica documentada** (usa un token derivado de una semilla) y no
    se ha probado ni se ha usado.
20l. **`likesff.com.br` cubre BR y publica precios** (R$ 2-70), con terminos de
    14 secciones, LGPD y jurisdiccion brasilena (fuero Goiania/GO). Pero **no
    tiene API** y sus terminos **exigen autorizacion expresa** para automatizar.
    No es un descarte definitivo: es una pregunta que hay que hacer. **No se ha
    enviado ningun mensaje ni creado ninguna cuenta.**
20m. **Ningun candidato permite verificar de forma independiente el aumento del
    contador.** En likesff-v2, Frifas y el bot de Hyper Ultra, el valor «despues»
    es aritmetica del propio servicio que envia (`antes + enviados`). No se ha
    presentado como prueba en ningun informe.
21. **La cuota diaria del interfaz de Discord no está implementada como
    contador.** `quota_view()` formatea un valor que se le pasa; no hay todavía
    un almacén de cuota por UID/día. La lógica de límites existente
    (`service._check_limits`) aplica a las solicitudes de likes, no a las
    consultas de perfil.

## Lo que NO se hará

- No se implementará el envío no autorizado de likes.
- **El pool de invitados ES la vía de entrega.** El alta es **manual** y con
  consentimiento revocable (ver `docs/garena/VOLUNTARIOS.md`): no hay registro
  automatizado de cuentas ni granjas de bots.
- **La capa externa es opcional y nunca confirma** (T-49). Con
  `GUESTS_DELIVERY_CHAIN=external,pool` la API externa (si está configurada y
  tiene cuota) va primero y lo que no cubre pasa al pool; sin clave/URL la
  cadena se reduce a `pool`. Una aceptación externa no es una entrega: el
  resultado agregado jamás es `confirmado`.
- No se almacenan contraseñas de cuentas personales ni tokens de terceros. Un
  voluntario puede ceder la contraseña de su **invitado** en modo `credencial`
  (T-48): se guarda cifrada con AES-GCM y nunca se imprime ni se registra.
- No se inventarán endpoints, claves ni resultados.
- No se automatizarán cuentas personales de Discord para simular un bot
  (automatización de usuario o «self-bot»), ni se extraerán tokens, cookies o
  sesiones.
- No se presentará un resultado simulado como si fueran likes reales.

## Fase GALAXY CORE (2026-10-27)

22. **`validation_state` de un seguidor nunca pasa a `validado`.** No existe
    ninguna fuente autorizada que valide que un UID existe. Todos los registros
    quedan en `pendiente`; no se marca `validado` por optimismo.
23. **`verified_region` permanece siempre vacío.** Es la columna que un lector
    autorizado debería rellenar. Sin él, un seguidor solo tiene región
    **declarada**, y el sistema no la promueve a verificada.
24. **El motor de verificación no tiene entrada real.** `app/verification.py`
    está implementado y probado con 16 pruebas, pero la fuente que debería
    alimentarlo (una lectura de contador autorizada e independiente) no existe.
    Hasta entonces, todo resultado real es `no_verificable` o `inconcluso`.
    **No se ha inventado un endpoint para tapar este hueco.**
25. **`INDEPENDENT_SOURCES = {PROFILE_READ, MANUAL}`** es una decisión de
    diseño, no una medición. `MANUAL` cuenta como independiente porque lo aporta
    una persona, pero una captura de pantalla puede falsificarse. El sistema no
    puede distinguirlo; queda registrado como limitación, no como garantía.
26. **No hay adaptador para ningún proveedor real.** `app/providers/template.py`
    sigue siendo un esqueleto sin endpoints. El gateway
    (`capabilities.py` + `gateway.py`) está listo para gobernar un adaptador,
    pero no hay ninguno que gobernar.
27. **La clasificación de errores es una tabla mantenida a mano.** Un código que
    no figure en `_ERROR_CLASSES` se trata como `PERMANENTE`, que es el sesgo
    seguro, pero significa que un error transitorio nuevo no se reintentaría.
    Preferible a lo contrario.
28. **No hay rate limiting en el gateway HTTP.** Los límites de negocio existen
    dentro de `submit_request`, pero no un middleware que corte antes de parsear
    el cuerpo de la petición.
29. **La IP se toma de `X-Forwarded-For` sin verificar el proxy.** Sin un proxy
    de confianza delante, un cliente puede falsificar su IP y evadir el límite
    por IP. Los límites por UID y global siguen aplicando.
30. **SQLite no es adecuado para producción concurrente.** El prototipo lo usa;
    `database_url` es configurable, pero no se ha probado contra PostgreSQL.
31. **La app Android no tiene UI para Follower Lab ni para verificación.** La
    API está lista y probada; la interfaz no existe todavía. No se modificó el
    APK en esta fase.
32. **No hay pruebas de carga.** No se midió el comportamiento bajo
    concurrencia sostenida; SQLite lo limitaría de todos modos. Sí existen
    pruebas de **carrera** (registro de seguidores, 8 hilos concurrentes) que
    verifican que el índice único parcial garantiza una sola fila.
32b. **Observaciones concurrentes idénticas aún pueden duplicarse.** A
    diferencia de los seguidores, no se añadió índice único: dos lecturas del
    mismo valor en momentos distintos son datos legítimos. El motor compara por
    `id` explícito, así que no afecta a la corrección. Ver
    `docs/MISION-2-AUDIT.md` §9.
33. **No se ha auditado el APK con herramientas de decompilación** (p. ej.
    MobSF). Se revisó el código fuente Kotlin; el binario no.
34. **El tope de lecturas administrativas es por proceso, no distribuido.** Con
    varios workers el límite efectivo se multiplica por el número de workers.
    Moverlo a un almacén compartido (Redis) es la tarea pendiente documentada.
    Ver `docs/MISION-3-REGISTRY.md`.
35. **La purga de retención no es automática.** Existe el endpoint
    (`POST /api/followers/purge`, solo admin) y la función
    (`purge_expired_deleted`), pero no un planificador. En el prototipo se
    invoca a mano o desde cron externo.
36. **La validación real de UID no existe.** No hay fuente autorizada, así que
    el estado honesto es `pendiente`. El catálogo offline no es autoritativo y
    nunca afirmará `validado` ni `no_encontrado` sobre un UID real.
37. **`X-Forwarded-For` se sigue tomando sin verificar el proxy** (ver 29); el
    tope de lecturas usa el nombre del cliente, no la IP, así que no depende de
    esa cabecera.
