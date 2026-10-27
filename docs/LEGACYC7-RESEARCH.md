# Investigación: "LegacyC7" / "Legacy7"

**Fecha de consulta:** 2026-10-27
**Estado:** candidato **identificado**, pero **no confirmado** como el servicio
que el usuario recuerda. No se ha integrado nada.
**Confianza de que "LegacyC7 Loja" sea el servicio buscado:** **media**.

> Resumen en una frase: existe un servicio brasileño real llamado **LegacyC7**
> (`legacyc7.com.br`) que **vende likes de Free Fire por UID**, sin pedir la
> contraseña del jugador. Es el candidato más fuerte hallado hasta ahora, pero
> **no hay evidencia independiente** de que sea el mismo "Legacy7" que recuerda
> el usuario, ni de que exista una API pública integrable.

---

## 1. Punto de partida y método

El usuario recordaba el servicio como «Legacy7» o «Legacy 7». La instrucción era
explícita: **identificar primero el sitio o proyecto exacto** y **no asumir que
un nombre parecido es el correcto**.

Pasos seguidos, todos reproducibles con `curl` y las APIs públicas:

1. Búsqueda en la API de GitHub de repositorios y usuarios con `LegacyC7`,
   `legacy7`, `freefire`, `Regiis7x`, `comunidade7x`.
2. Comprobación de existencia y redirección de dominios candidatos
   (`legacyc7.com`, `legacyc7.com.br`, `legacy7.com`, `legacy7.com.br`, etc.).
3. Descarga y análisis del HTML/Next.js de los dominios vivos.
4. Consulta **RDAP** (registro `.br`) para titularidad y fechas.
5. Consulta **crt.sh** para subdominios y emisores de certificado.
6. Consulta a **Wayback Machine** por snapshots históricos.
7. Contraste con los repositorios ya auditados (`nyckson06/likesff-v2`).

No se ejecutó **ninguna** llamada a un endpoint de envío. No se probó ningún
pago. No se creó ninguna cuenta.

---

## 2. Hallazgo principal: "LegacyC7 Loja"

**Sitio:** `https://legacyc7.com.br/` (HTTP 200; `http://` responde 301 → `https://`)

Es una tienda Next.js en portugués (`lang="pt-BR"`) que se autodescribe en su
`manifest.webmanifest` como **"Sua central Free Fire"**. Vende productos
digitales con pago por **Pix** y entrega automática.

### 2.1 Catálogo observado (extracto literal)

Las categorías publicadas son: `conta bot`, `Likes`, `Passe`, `Craftland`,
`Guilda`. Entre los productos, los relevantes para este proyecto:

| Producto | Precio | Descripción publicada |
|---|---|---|
| `2.000 likes` | R$ 20,00 | "2.000 likes no perfil do Free Fire, enviados após o pagamento." |
| `Turbo likes` | R$ 4,50 | "De 500 a 1.000 likes no perfil. **A quantidade exata varia a cada envio.**" |
| `Passe Booyah` | R$ 4,50 | "Passe Booyah liberado na sua conta. **Informe o ID do Free Fire.**" |
| `Up de guilda` | — | "Up da guilda para o nível 7. Informe o ID da guilda." |
| `2/4/6/8/10 Contas Bot` | R$ 2–10 | Pacotes de contas bot para Free Fire. |

### 2.2 Qué es relevante aquí, y qué no

- **Relevante:** el modelo de negocio confirma que un servicio "solo UID"
  (sin contraseña) es viable en el mercado BR, y que **el envío es de pago**.
- **Relevante:** el propio catálogo admite que en "Turbo likes" **la cantidad
  exacta varía a cada envío**. Es decir, ni el propio vendedor garantiza una
  cifra exacta. Esto refuerza la regla del proyecto: no mostrar una cantidad
  como "entregada" sin medición real.
- **No relevante / fuera de alcance:** vende **"contas bot"** (granjas de
  cuentas). Eso es exactamente el patrón que este proyecto prohíbe: depender de
  cuentas de terceros. Aunque quisiéramos integrar el servicio, su operación se
  apoya en cuentas-bot, lo que lo descalifica por el criterio 4 de
  `docs/PROVIDERS.md`.

### 2.3 Términos de uso publicados (extracto)

La página `/terms` dice, entre otras cosas:

> "O acesso é feito exclusivamente pela Conta Google. Use apenas informações e
> **IDs de jogador que você tenha autorização para informar**. O LegacyC7
> **nunca solicita senha do Free Fire**."

Y en `/privacy`:

> "Usamos os dados necessários para autenticar a conta Google, fornecer os
> recursos contratados, registrar solicitações e manter a segurança da
> plataforma."

Lectura de ingeniería: el sitio **no pide la contraseña de Free Fire** (bien) y
exige que el usuario esté autorizado a informar el ID (bien), pero **no publica
ningún ToS de API, ni documentación de endpoints, ni autorización para
integración por terceros**. Es una tienda, no una API.

### 2.4 Datos registrales y de infraestructura (verificados)

| Dato | Valor | Fuente |
|---|---|---|
| Registrante (RDAP) | **<titular registral>** (org) | `rdap.registro.br/domain/legacyc7.com.br` |
| Contacto técnico | `<correo personal redactado>` | RDAP (público) |
| Registrador | HSTDOMAINS | RDAP |
| Fecha de registro | **2026-04-07** | RDAP |
| Última modificación | 2026-04-08 | RDAP |
| Expiración | 2027-04-07 | RDAP |
| Estado | `active` | RDAP |
| DNS | Cloudflare (`carter.ns`, `gina.ns`) | RDAP + DNS |
| Hosting | Cloudflare delante de Next.js (`x-powered-by: Next.js`) | cabeceras HTTP |
| Subdominios en CT | `legacyc7.com.br`, `www`, `*.legacyc7.com.br` | crt.sh (29 entradas) |
| Emisores de certificado | Let's Encrypt, Google Trust Services, Sectigo | crt.sh |
| Snapshots en Wayback | **ninguno** | `archive.org/wayback/available` |
| Contacto público | WhatsApp `wa.me/<número redactado>` | HTML del sitio |

Nota: el registro es **de abril de 2026**, es decir **muy reciente** (unos seis
meses antes de esta consulta). Un servicio "legacy" con dominio tan nuevo es una
contradicción de nombres que conviene tener presente: el nombre puede ser
marketing, no antigüedad.

### 2.5 API del sitio: **no encontrada**

Se probaron rutas habituales y no existe ninguna API pública documentada:

| Ruta | Resultado |
|---|---|
| `/api` | 404 |
| `/api/health` | 404 |
| `/api/products` | 404 |
| `/api/produtos` | 404 |
| `/api/categorias` | 404 |
| `/robots.txt` | 404 (devuelve el HTML de la app) |
| `/sitemap.xml` | 404 |
| `/app` (panel) | 200 pero renderiza la pantalla 404 interna |
| `/terms`, `/privacy`, `/refund` | 200 (páginas legales) |
| `/produto/2000-likes`, `/produto/turbo-likes` | 200 (fichas de producto) |

Los chunks de JavaScript del sitio no contienen ninguna URL de API, host de
backend, ni clave. El sitio es una tienda; la lógica de entrega vive en su
servidor y no se expone.

**Conclusión técnica: no hay nada integrable aquí.** Ni endpoints, ni
documentación, ni licencia de integración.

---

## 3. La pista `@Regiis7x` / `comunidade7x`: qué es y qué no es

Al auditar `nyckson06/likesff-v2` (ya reportado en `docs/RESEARCH.md` §4) se
encontraron dos pistas:

- `LICENSE`: **MIT, © 2025 `comunidade7x`**.
- `README.md`: el contacto de desarrollo es **`@Regiis7x`**, en cuatro ejemplos
  de respuesta y en la línea "Mantido por @Regiis7x".

El README documenta un endpoint de terceros:
`GET https://botlikesff.rexapi.com.br/api/v2/likes?uid=...`.

### 3.1 Qué se pudo verificar

| Comprobación | Resultado |
|---|---|
| Usuario GitHub `Regiis7x` | **No existe** (404) |
| Usuario GitHub `comunidade7x` | **No existe** (404) |
| Búsqueda de código por `Regiis7x` | 0 resultados |
| Usuario GitHub `07regis` (búsqueda por `Regiis7x`) | **Existe**; su campo `name` es literalmente **`@Regiis7x 🦜`** y su bio dice "Ceo of noragami System" |
| Repos de `07regis` | 1: `07regis/NORAGAMI` (descripción "Borav kkkk", sin código, sin licencia) |
| Usuario GitHub `Legacyc7` | **Existe**; **0 repos**, sin bio, sin nombre, sin sitio web |
| `botlikesff.rexapi.com.br` | **No resuelve por DNS** (NODATA) |
| `rexapi.com.br` | No registrado en RDAP `.br` (404) |
| Repos que contengan `rexapi` | 7, **ninguno relacionado** con Free Fire |

### 3.2 Qué significa (y qué no)

- **Sí** podemos afirmar: el alias `@Regiis7x` está asociado a la cuenta de
  GitHub **`07regis`** (su propio campo de nombre lo dice). Es un vínculo
  **verificable** entre el alias y una identidad pública.
- **No** podemos afirmar que `07regis` / `comunidade7x` / el endpoint
  `rexapi` sean el mismo servicio que "LegacyC7". No hay **ninguna** evidencia
  que los conecte: distinto titular registral (`<titular registral>` vs. alias
  `@Regiis7x`), distinta infraestructura (Cloudflare/Next.js vs. `rexapi.com.br`
  que ni resuelve), distinto dominio.
- **Sí** podemos afirmar que el endpoint del README (`botlikesff.rexapi.com.br`)
  **no está operativo**: su DNS no resuelve. Es un hallazgo negativo útil:
  el servicio al que apunta la documentación ya no existe.

**Vínculo entre "Legacy7" y "LegacyC7":** solo **semejanza de texto**. El usuario
recordaba "Legacy7"; el candidato se llama "LegacyC7". Comparten "Legacy" y un
siete. Eso **no es prueba**, y este documento no lo presenta como tal.

---

## 4. Grado de confianza por afirmación

| Afirmación | Confianza | Evidencia |
|---|---|---|
| Existe un sitio `legacyc7.com.br` que vende likes de Free Fire por UID | **Alta** | HTML del catálogo descargado (2026-10-27) |
| No pide contraseña de Free Fire | **Alta** | Su `/terms` lo declara |
| No expone API pública | **Alta** | 8 rutas probadas, todas 404; JS sin URLs |
| Titular registral `<titular registral>`, contacto `<correo personal redactado>` | **Alta** | RDAP `.br` |
| Dominio registrado en 2026-04 | **Alta** | RDAP |
| Vende "contas bot" (granjas de cuentas) | **Alta** | Catálogo: categoría `conta bot` |
| "LegacyC7" **es** el "Legacy7" que recuerda el usuario | **Baja/media** | Solo semejanza de nombre; sin vínculo independiente |
| `@Regiis7x` corresponde a la cuenta `07regis` | **Media** | El propio `name` de `07regis` es `@Regiis7x` |
| `@Regiis7x` / `comunidade7x` operan "LegacyC7" | **Ninguna** | Sin evidencia; titular distinto |
| El endpoint `botlikesff.rexapi.com.br` del README está caído | **Alta** | El DNS no resuelve (2026-10-27) |

---

## 5. Hallazgos negativos (también son resultado)

Documentar lo que **no** existe evita que una futura sesión lo dé por hecho:

1. **No hay repositorios** con "LegacyC7" ni "legacy7 freefire" en GitHub
   (`total_count: 0`).
2. **No hay Wayback snapshots** de `legacyc7.com.br`.
3. **No hay API ni documentación** de integración del sitio.
4. **No hay ToS de API**: sus términos son de tienda, no de plataforma para
   desarrolladores.
5. **No hay vínculo verificable** entre el alias `@Regiis7x` y el titular de
   `legacyc7.com.br`.
6. El endpoint público citado por el README auditado (`rexapi.com.br`) **no
   resuelve**: la documentación apunta a un servicio muerto.

---

## 6. Riesgos si se intentara integrar

Aunque el sitio no pide contraseña, **no es un candidato integrable** por estas
razones, que son las mismas que aplican a todos los demás:

1. **Es un revendedor cerrado, no una API.** No hay contrato técnico ni
   licencia que autorice a un tercero a enviar likes a través suyo.
2. **Su operación se apoya en "contas bot"** (criterio 4 de `docs/PROVIDERS.md`:
   prohibido depender de cuentas de terceros).
3. **No hay verificación de antes/después** disponible para nosotros: solo ellos
   ven el contador. No podríamos distinguir "confirmado" de "no confirmado".
4. **Riesgo de phishing de la escena:** el nombre "legacy" más un servicio que
   pide iniciar sesión (aquí, con Google) es un patrón habitual de robo de
   cuentas. Aunque este sitio declare no pedir la contraseña de Free Fire, la
   recomendación operativa sigue siendo no introducir credenciales de juego en
   servicios de terceros.
5. **Titularidad y antigüedad:** dominio de 2026, titularidad de una persona
   física/organización sin trayectoria verificable.

---

## 7. Conclusión y siguiente paso

- **Identificado:** el candidato más fuerte para "Legacy7" es **LegacyC7 Loja**
  (`legacyc7.com.br`), una tienda BR que vende likes de Free Fire por UID.
- **No confirmado:** no hay evidencia independiente de que sea el mismo
  servicio que el usuario recuerda.
- **No integrable:** no expone API, no publica ToS de integración y depende de
  cuentas-bot.
- **Acción recomendada:** mantener el envío **desactivado**. Si el usuario
  quiere avanzar con este servicio, el único camino legítimo es **contactar a su
  soporte y pedir por escrito** (a) permiso de integración, (b) documentación de
  endpoints y (c) un mecanismo de lectura del contador para verificar. Sin esos
  tres elementos, no se integra.

**Pendiente de confirmar por el usuario:** ¿"Legacy7" era este sitio, o era otra
cosa (un bot, un canal, un grupo)? Si el usuario aporta una captura, una URL o
el nombre exacto con el que lo recuerda, la identificación se puede cerrar.
