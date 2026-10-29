# MISION MAESTRA — Analisis de referencias, Region Auto y Like Engine

Rama: `feature/galaxy-profile-intelligence`. Sin commit, sin push, sin merge, sin
despliegue. `main` intacto. `LIKES999_DRY_RUN=true` y
`LIKES999_PROVIDER=simulated` intactos. Envio real de likes desactivado.

## 1. Que se descubrio en cada referencia

Las tres se analizaron leyendo su HTML y su JavaScript publico (no se ejecuto
ninguna operacion de envio, no se resolvio ningun CAPTCHA, no se reutilizaron
sesiones ni cookies de terceros).

### 1.1 clanmc.com/perfil

Generador de tarjetas de perfil, no un buscador de datos.

- **Campos**: un `input#uid` (`inputmode="numeric"`, `maxlength="15"`). Tambien
  permite elegir tema (masculino/femenino/libre).
- **Region**: no hay selector de region. El usuario no la elige ni se muestra.
- **Flujo observado** (en `https://clanmc.com/app.js`, publico): primero
  `POST https://api.clanmc.com/auth/humano` con un token de
  **Cloudflare Turnstile** obtenido de `GET /auth/turnstile/config`; solo despues
  llama a `GET /tarjeta/datos?uid=<uid>` y `GET /tarjeta/duo?uid=<uid>`.
- **Autenticacion**: obligatoria. Sin resolver Turnstile no hay datos.
- **Que devuelve**: datos para pintar una tarjeta (campos `principal`,
  `companero`, `lista`, `participantes`, `pase`, `duraMs`). No expone contador de
  likes ni historial.
- **Conclusion**: **no es integrable**. Requiere CAPTCHA y no ofrece
  documentacion, API publica ni terminos de integracion. Cualquier intento de
  automatizarlo seria evadir un control antiabuso, que esta prohibido.

### 1.2 freefiremania.com.br/buscador-de-cuenta-free-fire-por-id.html

Buscador de cuenta por ID con seleccion manual de region.

- **Campos**: `input#id_jogador` (numerico) + `select#pfi_region` **obligatorio**.
- **Regiones ofrecidas** (leidas del `<select>`, no inventadas): `br`, `sac`
  (marcada por defecto, "SAC - Latinoamerica"), `na`, `us`, `europe`, `ru`,
  `ind`, `pk`, `bd`, `sg`, `id`, `th`, `vn`, `tw`, `me`.
- **Flujo observado**: `POST /paginas/perfil-free-fire-check-id.php` con
  `id`, `region` (mayusculas) y `cf-turnstile-response` (token de Cloudflare
  Turnstile). Responde JSON con `success`, `found` y, si existe,
  `player.region`. El cliente entonces navega a una URL de perfil anadiendo
  `?region=<detectada>`.
- **Observacion util y legitima**: la propia pagina trata `sac` como region
  "por defecto" y solo anade `region=` cuando la deteccion devuelve un codigo
  distinto de `sac`. Es decir, **su propio comportamiento confirma que la region
  no siempre se puede determinar y hay que aportarla o aceptar un valor por
  defecto**. Esto respalda el diseno de LIKES999 (declarada vs. confirmada).
- **Conclusion**: **no es integrable**. Turnstile + sin API publica + sin
  terminos de integracion. La lista de codigos de region si es un dato publico
  aprovechable como referencia.

### 1.3 freefiremania.com.br/likes-en-free-fire.html

Pagina de solicitud de likes.

- **Flujo observado**: `POST paginas/free-fire-ferramenta-ganhar-likes-add.php`
  con JSON `{id, regiao, "cf-turnstile-response", cookielikes}`. Respuesta con
  `status`, `sucessos_enviados`, `nickname_utilizado`,
  `likes_acumulados_no_banco`. Tambien `GET .../carregar.php` para una tabla
  publica de `{player_id, nickname, likes, enviados}`.
- **Confirmacion de resultado**: la propia pagina **no verifica un contador
  antes/despues**. Muestra `sucessos_enviados` y `likes_acumulados_no_banco`,
  que son valores que declara su backend, no una medicion independiente. Un
  `status: "success"` aqui **no demuestra** que se hayan anadido likes.
- **Conclusion**: **no es integrable** (Turnstile, sin API/terminos, y su
  "exito" no es verificable). Es una referencia de UX, no un proveedor. Automatizar
  su formulario estaria prohibido por el enunciado y por el sentido comun.

### 1.4 Sobre "Legacy7"

En la investigacion previa del proyecto (`docs/LEGACYC7-RESEARCH.md`) se
identifico el candidato como **LegacyC7**; no aparecio ningun servicio llamado
"Legacy7". No se ha encontrado documentacion oficial, API publica ni terminos de
integracion. **No se ha inventado ningun endpoint.** Queda como no verificado.

## 2. Mecanismos verificables y no verificables

| Referencia | Flujo visible | API publica | Terminos de integracion | Verificacion de contador | Integrable |
|---|---|---|---|---|---|
| clanmc.com | Si | No | No | No | **No** |
| freefiremania buscador | Si | No | No | n/a | **No** |
| freefiremania likes | Si | No | No | **No** | **No** |
| LegacyC7 | No hallado | No | No | No | **No** |

Verificable: los **codigos de region publicos** y el hecho de que la region a
menudo no se puede fijar sin aportarla. No verificable: cualquier endpoint de
envio de likes autorizado y cualquier contador antes/despues fiable.

## 3. Fuente real y autoritativa

**No se ha encontrado ninguna fuente autoritativa de envio de likes.** Las tres
referencias exigen CAPTCHA y no publican API ni terminos. Por tanto, conforme al
punto 10 de los criterios, se entrega el sistema de gestion funcional **sin
fingir que envia likes**.

La unica fuente "real" que el proyecto puede usar hoy es la de resolucion de
perfil configurable (`LIKES999_PROFILE_RESOLVER=remote-http` con base URL y clave
del entorno), que sigue **inerte** por defecto y no hace ninguna llamada de red.

## 4. Mejoras implementadas

Fase 2 (auto-region e inteligencia de perfil) y Fase 4 (experiencia GALAXY):

- **UID 6-12 digitos**: ya configurado (`LIKES999_UID_MIN_LENGTH=6`,
  `MAX=12`); verificado.
- **Region manual como alternativa**: ya existia; ahora se muestra como
  "declarada" con nota explicita de que no esta verificada.
- **Deteccion automatica solo con fuente fiable**: intacta; `confirmada` solo si
  el resolver devuelve un unico codigo.
- **Nunca asignar region por suposicion**: `ambigua`/`desconocida` nunca
  exponen un codigo (se anula `region` cuando no hay datos reales).
- **Origen y fecha de consulta** (nuevo): el endpoint publico devuelve
  `data_origin` y `consulted_at` (ISO-8601 UTC). La pagina muestra la linea
  "Fuente: … · Consultado: …".
- **Nota de evidencia de region** (nuevo): la tarjeta muestra `region_note`
  ("El perfil esta en el cluster 'us', que agrupa varias regiones…").
- **Reintento** (nuevo): los estados de error/limite/timeout ofrecen un boton
  "Reintentar" que repite la ultima consulta sin reescribir el UID.
- **Datos insuficientes** (nuevo): si la fuente responde sin perfil, se muestra
  un estado "Datos insuficientes", no una tarjeta inventada.
- **Like Boost** (nuevo): seccion independiente con estado "No operativo", sin
  boton de envio, y la **lista explicita de requisitos pendientes** para
  activarlo.
- **Cache y limites**: se mantienen el limite por IP (`check_public_read`) y la
  cache del servicio GALAXY.

Archivos tocados:

- `backend/app/schemas.py` — `PublicProfileResponse`: +`consulted_at`,
  +`data_origin`.
- `backend/app/main.py` — `_public_profile_response`: rellena ambos campos.
- `backend/app/galaxy_page.py` — procedencia, reintento, datos insuficientes,
  nota de region, seccion Like Boost con requisitos.
- `backend/tests/test_public_profile.py` — +11 pruebas (total 50).
- `docs/MISSION-GALAXY-MASTER.md` — este informe.

## 5. Pruebas ejecutadas y resultados

| Prueba | Comando | Resultado |
|---|---|---|
| Suite completa | `python -m pytest` | **887 passed** |
| Pruebas publicas | `pytest tests/test_public_profile.py` | **50 passed** (39 + 11) |
| Seguridad | `python backend/scripts/bandit_gate.py` | OK, sin hallazgos medios/altos |
| Smoke | `bash backend/scripts/smoke.sh` | **SMOKE OK** |
| Vista real | navegador sobre `/consulta` | tarjeta + 13 fichas + filtros + procedencia + Like Boost |

Cobertura nueva: procedencia (`data_origin`/`consulted_at`), UID invalido tambien
con fecha, estado "Datos insuficientes", presencia de "Reintentar", Like Boost
"No operativo", ausencia de boton de envio, ausencia de secretos en la pagina,
y `dry_run`/`provider=simulated` por defecto.

## 6. Limitaciones y riesgos

- No existe proveedor autorizado: **no se envia ningun like** y no se declara
  ninguna entrega como confirmada.
- La fuente activa es `offline-sample`: los perfiles son de EJEMPLO, declarado
  en pantalla y en `is_real_data=false`.
- La deteccion de region sigue en modo catalogo offline: los UID de prueba caen
  en el cluster US (ambiguo). Con una fuente real devolveria `confirmada`.
- Algunos iconos del CDN publico dan 404; se muestra "Imagen no disponible".
- No probado en Android fisico en esta mision.
- Riesgo: los sitios de referencia podrian cambiar; el analisis es una foto
  fechada (2026-10-27/28).

## 7. Camino mas corto a una version funcional

1. **Proveedor autorizado**: obtener uno con documentacion publica y
   autorizacion escrita; rellenar en `app/providers/template.py` solo
   `base_url`, `authorized` y `authorization_reference`, y las dos rutas HTTP.
2. **Fuente de region real**: configurar `LIKES999_PROFILE_RESOLVER=remote-http`
   con una fuente autorizada para pasar de `ambigua` a `confirmada`.
3. **Verificacion**: usar el contador antes/despues del propio pipeline; sin
   contador, marcar como no confirmado.
4. Repetir la matriz de pruebas y este informe.

Mientras (1) y (2) no existan, el sistema entrega gestion honesta, region
honesta y cero envios: es la version funcional correcta hoy.

## 8. Hash SHA-256 de los archivos finales

```
8740865ffe09d93bba253480903bd28da9059a3bcccb5980993b5cc5c6a94ce9  backend/app/galaxy_page.py
d0fca21a03b35dda072c69359e2798edc92d57ae164ffb4e43c479cd82793409  backend/app/main.py
c6a17c75b97b43ec651047fc94469c0f8a000b8f715fd620da551a1559b50ab3  backend/app/schemas.py
ca7580fedcda2a37a5e93a0efcbbd2c71d60fed218ba333e08b346d209cb9fb2  backend/app/views.py
a8f1f2f0561c0557e5d9c49c605262ee634a199b8b0f4843cddf8b21fbcaf76c  backend/tests/test_public_profile.py
```
