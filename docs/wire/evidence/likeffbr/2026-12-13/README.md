# likeff.com.br — evaluación Tier B

- Fecha: 2026-12-13
- Tier: B (candidato; no activado)
- Autorizado: captura con sesión del operador (ADR-0011); producción pendiente
  de `LIKESFFBR_API_KEY`
- Referencia: este documento y `docs/adr/ADR-0011-captura-autenticada-panel.md`
- Mecanismo de auth: cookie de sesión del panel (`session_cookie`) para probar;
  API key `lk_...` de un plan activo para producción
- Contrato público: `GET /v1/like?uid=<uid>&qtd=<n>&region=<región>`
- Contrato del panel observado: `POST /painel/autolike/novo` con `_csrf`,
  `uid` y `regiao` (formulario HTML; no es `/v1`)
- Estado: **GET autenticado verificado**; `POST` de activación probado y
  rechazado por el lookup del ID

## Lo que es

`https://likeff.com.br/painel/autolike` es el panel de Likesff (Brasil). Sin
sesión redirige a la portada. El acceso es con Google (`/entrar/google`) y no
hay formulario de registro. El panel muestra plan, claves, pedidos y Autolike;
el Autolike es un envío programado a las 04:05, no un envío gratuito.

## Precio y clave

- Los planes de API publicados empiezan en **R$ 29,90/mes** (Start).
- La documentación exige un plan activo para crear la clave: «Crie sua chave
  em Painel → Chaves de API (precisa de um plano ativo)». La clave empieza por
  `lk_`.
- La clave va en el servidor (`X-Api-Key`, `Authorization: Bearer` o `?key=`);
  nunca en el navegador.

## Contrato

`https://likeff.com.br/docs` documenta:

- `GET /v1/like` con `uid` (5 a 20 dígitos), `qtd` (1 a 2.000, por defecto 100)
  y `region` (por defecto `BR`).
- Respuesta con `sucesso`, `likes_antes`, `likes_depois`, `likes_enviados` y
  `uso` (límites diario/mensual).
- Un mismo ID no recibe de nuevo hasta 24 h después de la última entrega
  (`ID_COOLDOWN`, sin descuento).
- La respuesta del like puede tardar hasta ~90 s; recomienda timeout de 110 s.
- Límites diarios/mensuales según el plan; llamadas 60/min por clave.

## Sondas realizadas

| Petición | Resultado |
|---|---|
| `GET /v1/like?uid=999999999999999` sin clave | `401 SEM_CHAVE` |
| `GET /v1/like?uid=999999999999999&key=x` | `401 CHAVE_INVALIDA` |
| `GET /v1/info?uid=999999999999999&key=x` | `401 CHAVE_INVALIDA` |
| `GET /v1/like?uid=999999999999999&key=lk_sua_chave` | `401 CHAVE_INVALIDA` (es el marcador de `/docs`, no una clave viva) |
| `GET /v1/info?uid=999999999999999&key=lk_sua_chave` | `401 CHAVE_INVALIDA` |
| `GET /painel/autolike` sin sesión | redirige a la portada |
| `GET /api/autolike`, `/api/like`, `/painel/autolike/like`, `/api/painel/autolike`, `/v1/autolike` sin sesión | `404` HTML (la ruta interna no se revela sin cookie) |
| `GET /painel/autolike` con cookie de operador | `200`, misma URL, 169.444 bytes, marcadores `sair`/`painel`/`autolike` |
| `--map` autenticado | 0 rutas `/api/`; bundles `autolike.js`, `app.js`, `site.js` |
| Formulario de `/painel/autolike` | `POST /painel/autolike/novo` con `_csrf`, `uid`, `regiao` |
| CSRF del formulario | `_csrf` oculto de 32 caracteres; el mismo valor en los 3 formularios |
| `POST /painel/autolike/conferir` con `uid=449151906` en BR, US, SAC, IND, ID, TH, VN, ME, MX | los 9 devuelven `200 {"ok":false,"erro":"Não deu pra consultar esse ID agora. Tente de novo em instantes."}` |
| `POST /painel/autolike/novo` con `uid=449151906`, `regiao=US`, `_csrf` | `302` a `/painel/autolike?erro=Não deu pra consultar esse ID agora...`; final `200` con `Seus IDs 0 · Nenhum ID ainda` |
| `POST /painel/autolike/conferir` con `uid=8587184740` en las 9 regiones, más reintento US a los 60 s | todos `200 {"ok":false,"erro":"Não deu pra consultar esse ID agora. Tente de novo em instantes."}` |

No se envió ningún like: el panel no pudo validar ninguno de los dos IDs y no
los agregó. El `conferir` autenticado responde JSON (no `419`), así que la
cookie y el CSRF funcionan; el fallo es del lookup del jugador, no de la
autenticación. No es solo una región: las 9 regiones del selector fallan igual
para ambos IDs, y un reintento de `8587184740` en US a los 60 s dio el mismo
error. El primer intento de activación con `regiao=BR` también fue rechazado y
redirigió a la portada.

## Rutas de captura revisadas

- **Vía 1, clave en `/docs`:** no hay ninguna clave viva. El único texto que
  coincide con `lk_` es el marcador `lk_sua_chave` de los ejemplos.
- **Vía 3, bundles autenticados de `/painel/autolike`:** el mapa no encontró
  rutas `/api/`. `autolike.js` sí revela `POST /painel/autolike/conferir` para
  consultar un jugador; el formulario HTML apunta a
  `POST /painel/autolike/novo` con `_csrf`, `uid` y `regiao`. Regiones del
  selector: `BR`, `US`, `SAC`, `IND`, `ID`, `TH`, `VN`, `ME`, `MX`.
- **Vía 2, cookie de sesión del panel:** **autorizada para probar** por
  ADR-0011 (2026-12-13). La cookie es del operador que abrió su propia sesión,
  no de un tercero. Se guarda cifrada en el vault con permisos `0600`, se usa
  para `GET` de lectura y se limita a **un envío por prueba**. Una sesión
  caducada o abierta desde otro dispositivo produce `needs_relink` al `401`;
  no se reintenta a ciegas. Este panel usa un `_csrf` oculto, no una cookie
  `XSRF-TOKEN`; el `POST` debe incluir ese campo. Un `409` es el cooldown de
  24 h por UID y no significa que la vía esté rota. No se automatiza el login
  de Google del panel con cookies de Google. El `GET` autenticado ya se
  verificó; el `POST` de activación sigue sin ejecutarse.

## Decisión

- Contrato `likeffbr`: `procedencia: probing`, `limite_dia: 200`,
  regiones `[BR, US, SAC, NA]`, `auth: api_key` y `habilitado_cobro: false`.
  `probing` permite probar, no cobrar.
- Contrato `likeffbr_panel`: `POST /painel/autolike/novo`, `auth:
  session_cookie`, `limite_dia: 1`, región `[BR]`, `habilitado_cobro: false`.
  Es una vía de captura/prueba, no la vía pública de producción.
- **Probar ya no exige plan de pago** (ADR-0011). Cobrar o automatizar el
  envío público sigue exigiendo la clave `lk_...` de un plan activo o una
  autorización escrita; la cookie del panel es solo para captura y prueba.
- Es técnicamente mejor que likesffx para el envío público: no exige captcha,
  no vincula la cuenta del usuario, la clave vive en el servidor y el propio
  proveedor devuelve `likes_antes`/`likes_depois` (no necesita el medidor de
  Garena).
- El cupo diario es de la clave, compartido por todos los usuarios de GRIID.
  Si la comunidad crece, hay que dimensionar el plan o rotar claves.
- Si el panel y `/v1` divergen, manda la ruta capturada en `contracts/`, no la
  intuición de que `/v1/like` es el mismo backend.
- La sesión caduca: el operador debe volver a entrar y actualizar la cookie del
  vault. El estado `needs_relink` es explícito, no un 401 opaco.

## Captura pendiente (ADR-0011)

1. La cookie del operador ya está disponible en este sandbox como el secreto
   `TOKEN_FFBR` (cookie `azul_sessao`). No se imprime ni se copia al repo.
   Para producción, guardarla cifrada en el vault (el archivo queda `0600`):
   ```bash
   python tools/panel_capture.py --surface likeffbr_panel \
     --vault /data/wire/vault.json --store-cookie \
     --cookie-file ~/.panel.cookies --ttl 3600
   ```
2. Los `GET` de lectura ya se mapearon: no hay rutas `/api/`; el formulario
   apunta a `POST /painel/autolike/novo`. Antes del envío, `--csrf-page` hace
   un `GET` libre y añade el `_csrf` oculto al cuerpo del formulario:
   ```bash
   python tools/panel_capture.py --surface likeffbr_panel \
     --vault /data/wire/vault.json \
     --get /painel/autolike --csrf-page /painel/autolike \
     --send /painel/autolike/novo \
     --form uid=<UID_PROPIO> --form regiao=BR
   ```
   Sin `--vault`, usar `--cookie "$TOKEN_FFBR"`; el `GET` de `--csrf-page` no
   consume cupo.
3. Ejecutar **un solo** envío con un UID propio. El contrato ya apunta a la
   ruta observada; no se usa `/v1/like` para el panel. Un `409` es cooldown de
   24 h; un `419` indica que falta `_csrf`; un `401` pide `needs_relink`.
   El 2026-12-13 se probó `uid=449151906` en las 9 regiones: todas devolvieron
   el mismo `ok:false`; el `POST` de activación con `US` respondió `302` con
   `?erro=Não deu pra consultar esse ID agora...` y no agregó el ID. No
   reintentar a ciegas; primero verificar el UID y esperar a que `conferir`
   devuelva `ok:true`.
4. Guardar `request.curl` y `response.txt` redactados en esta carpeta y anotar
   el resultado. Si el panel y `/v1` divergen, manda el contrato observado.

## Para activarlo en producción

1. Contratar un plan y crear una clave `lk_...` en el panel.
2. Guardarla como `LIKESFFBR_API_KEY` en `.vps/.env` (nunca en el repo) o en el
   vault como `api_key` de la superficie `likeffbr`.
3. Implementar el proveedor `likeffbr` y un endpoint público sin captcha.
4. Probar un envío real con un UID propio y confirmar `likes_enviados > 0`.

## Actualización 2026-12-21: activación aceptada

La sesión del operador seguía válida y el lookup del panel volvió a responder.
`POST /painel/autolike/conferir` devolvió `ok:true` para `449151906` (BR y US) y
para `8587184740` (US). Con esa validación se ejecutó **un solo**
`POST /painel/autolike/novo` con `uid=449151906`, `regiao=BR` y `_csrf`: el
panel respondió `200` y agregó el ID (`Seus IDs 1`). La verificación posterior
quedó en `docs/wire/evidence/likeffbr_panel/2026-12-21/`.

Esto demuestra que la ruta observada del contrato funciona con
`auth: session_cookie`. No demuestra una entrega de likes: el panel es un
autolike programado a las 04:05 y no se midió un delta independiente. El
contrato `likeffbr_panel` sigue `pendiente` y sin cobro.
