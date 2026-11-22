# GRIID 2.0 — Sistema visual y memoria de diseño

**Última actualización:** 2026-11-22
**Commit de referencia:** `24682bd`
**Regla:** este documento registra lo que está implementado y lo que está
planificado. No convierte una maqueta en una funcionalidad.

---

## 1. Principios visuales

1. **Oscuro, dorado y contenido.** Fondo carbón, superficies elevadas y dorado
   como acento de marca. El color no sustituye la jerarquía.
2. **Móvil primero.** La consola vive en una columna de 480 px y crece en
   escritorio; el perfil público usa una columna más ancha.
3. **Una sola hoja.** `chrome.PREMIUM_STYLE` es la base; la consola añade
   `galaxy_theme.CONSOLE_CSS` con ámbito. No se declaran paletas rivales.
4. **Componentes reconocibles.** Tarjetas, botones, chips, filas, banners,
   estados vacíos y medallas se reutilizan antes de inventar una pieza nueva.
5. **Honestidad visual.** Un dato ausente se ve como ausente; un contenido de
   muestra se etiqueta; un anuncio se etiqueta; un torneo inexistente no se
   rellena con premios falsos.
6. **Sin ruido flotante.** Los banners y avisos van en el flujo normal. La barra
   inferior es la única navegación fija.

---

## 2. Tokens

Fuente: `backend/app/chrome.py`, bloque `:root` de `PREMIUM_STYLE`.

### Color

| Token | Valor | Uso |
|---|---|---|
| `--bg` | `#0a0b0e` | Fondo base. |
| `--bg2` | `#101114` | Segundo plano / degradados. |
| `--card` | `#0f1215` | Tarjeta. |
| `--card2` | `#151a1e` | Tarjeta elevada. |
| `--line` | `#26262c` | Borde normal. |
| `--line2` | `#33333b` | Borde fuerte. |
| `--txt` | `#e9e6df` | Texto principal. |
| `--dim` | `#a49e91` | Texto secundario. |
| `--dim2` | `#7a7469` | Texto terciario. |
| `--gold` | `#c9a34d` | Dorado de marca. |
| `--gold2` | `#e6c169` | Dorado claro / enlaces y acentos. |
| `--gold3` | `#8a6f2f` | Dorado oscuro. |
| `--goldw` | `#e6c169` | Dorado semántico (rango, insignia). |
| `--elite` | `#FFD700` | VIP, créditos y CTA principal. |
| `--violet` | `#a878e8` | Potenciadores y rangos. |
| `--ok` | `#e6c169` | Éxito dentro de la paleta. |
| `--warn` | `#e8a33d` | Aviso. |
| `--bad` | `#e07a8b` | Error. |
| `--info` | `#d9a94d` | Información. |

No se añaden colores de acento crudos en CSS nuevo. Los tests rechazan hex de
acento fuera de tokens en varios módulos.

### Radios, sombras y halos

| Token | Valor |
|---|---|
| `--r` | `18px` |
| `--r-sm` | `12px` |
| `--r-lg` | `22px` |
| `--r-xl` | `26px` |
| `--sh` | `0 22px 55px -28px rgba(0,0,0,.6)` |
| `--sh-2` | Sombra profunda + canto interior. |
| `--sh-in` | `inset 0 1px 0 rgba(255,255,255,.055)` |
| `--halo-gold` | `rgba(230,193,105,.20)` |

### Tipografía

- Cuerpo: `--fbody` = `Inter, Plus Jakarta Sans, Roboto, system-ui...`.
- Títulos: `--fcond` resuelve hoy a la misma familia Inter.
- Escala única:

| Token | Tamaño |
|---|---|
| `--t-h1` | `26px` |
| `--t-h2` | `19px` |
| `--t-h3` | `15px` |
| `--t-body` | `14.5px` |
| `--t-sm` | `12.5px` |
| `--t-xs` | `11px` |

Se cargan fuentes locales Barlow Condensed e Inter desde
`/static/design/fonts/`. Barlow se descarga pero no se usa actualmente en
`--fcond`; es deuda visual, no una decisión de diseño. No introducir tamaños
sueltos: usar los tokens `--t-*`.

### Movimiento

- Transiciones cortas (`.15s`) para color, borde y elevación.
- `prefers-reduced-motion` desactiva el desplazamiento suave.
- La barra inferior usa `backdrop-filter` y `env(safe-area-inset-bottom)`.

---

## 3. Armazón y navegación

### Cabecera

`chrome.header(active=..., user=..., notifications=..., unread=..., right=...)`.

- Marca `.bmark` con emblema y nombre; vuelve a `/`.
- Buscador de escritorio y lupa en móvil.
- Campanita con contador si hay sesión.
- Acceso a cuenta o botón de entrada.
- En superficies internas puede añadir un chip de volver (`chrome.back_chip()`).

### Barra inferior

`chrome.bottom_nav(active=...)` es la **fuente única** de los cinco destinos;
`chrome.tabdock()` la monta resolviendo la ruta activa:

| Clave | Ruta | Icono | Etiqueta |
|---|---|---|---|
| `inicio` | `/` | `home` | Inicio |
| `explorar` | `/explorar` | `search` | Explorar |
| `publicar` | `/publicar` | `plus` | Publicar |
| `monedas` | `/monedas` | `crown` | Monedas |
| `perfiles` | `/perfiles` | `user` | Perfil |

- La consola y las páginas públicas comparten la misma barra `tabdock`; el
  ancho lo adapta el armazón de cada superficie.
- Solo se marca `aria-current="page"` cuando la ruta pertenece al destino. Un
  perfil público `/u/{id}` marca Perfiles; una página legal no marca nada.
- No se pinta una segunda barra en la consola.

### Contenedores

- Consola: `--shellw: 480px`; en escritorio crece a `960px`.
- Perfil público: `--shellw: 780px`; en escritorio `820px`.
- Página estándar: `.wrap` con máximo 1160 px.
- La barra inferior se ancla a la misma columna que el contenido.

---

## 4. Componentes reutilizables

| Componente | Clases / función | Uso |
|---|---|---|
| Tarjeta | `.appcard` | Bloque base de contenido. |
| Tarjeta social | `.gx-card` | Feed y widgets. |
| Botón | `.abtn`, `.abtn.ghost`, `.gx-btn`, `.gx-btn.gx-sec` | Acción primaria/secundaria. |
| Fila de acción | `.pfacts` | Grupo de botones. |
| Fila de dato | `.pfrow` | Historial, misiones, ajustes. |
| Tile | `.tile`, `.g2-tile` | Métricas y accesos. |
| Chip | `.g2-chips a`, `.pill` | Filtros y estados. |
| Banner | `.g2-banner`, `.gx-note` | Aviso o acceso destacado. |
| Estado vacío | `.g2-empty`, `.gx-empty` | Explica por qué no hay datos. |
| Progreso | `.g2-progress` | Misión o meta. |
| Medalla | `.gx-rankbadge`, `_verified_seal` | Rango e insignia oficial. |
| Avatar | `avatar_svg`, `.pf-avatar`, `.gx-cav` | Identidad del jugador. |
| Portada | `.pf-cover` | Cabecera del perfil. |
| Pestañas | `.pftabbar`, `.gx-tabs` | Secciones de perfil y feed. |
| Modal | `.ov`, `.modal`, `openOv/closeOv` | Detalle de objeto o video. |
| Anuncio | `.slot`, `app.ads` | En flujo, etiquetado, apagado por defecto. |

Reglas de implementación:

- Un `<svg>` inline siempre lleva tamaño; la base es `1em` y el contenedor lo
  ajusta. Sin eso, el icono cae a 300×150 y deforma la tarjeta.
- Un botón que parece pulsable debe serlo. Si no hay sesión, se muestra la
  invitación a entrar, no un botón inerte.
- Un estado vacío dice qué falta y por qué; no rellena con contenido de ejemplo.

---

## 5. Memoria de diseño por superficie

### 5.1 Interfaz móvil — implementada

- Consola de una columna, cabecera compacta y barra inferior fija.
- `viewport-fit=cover`, `env(safe-area-inset-bottom)`, sin zoom por pellizco.
- `touch-action: manipulation`, sin selección accidental de texto en la UI.
- En 390 px las pestañas de perfil caben en una fila con scroll horizontal.
- Capturas de referencia: `/perfiles` y `/explorar` a 390×844.

### 5.2 Home / consola — implementada

`/` sirve la consola. Contiene:

- hero cinematográfico con video en bucle y póster de respaldo;
- píldora de estado honesta del proveedor;
- banner oficial de la casa;
- Salón de la Fama y guía de marcos;
- cápsula de saldo;
- centro Galaxy con accesos;
- comunidad y feed de comunicados oficiales;
- widget del Pase Épico semanal;
- formulario de consulta de UID;
- barra inferior de cinco destinos.

`/galaxy` e `/index` redirigen a `/`. No son vistas distintas.

### 5.3 Feed social gamer — implementado

`/comunidad`:

- pestañas **Feed general**, **Videos** y **Comunicados**;
- compositor con texto, UID/región opcionales, imagen y clip de hasta 30 s;
- tarjetas con autor, hora, texto, media, reacciones, comentarios, guardar y
  compartir;
- moderación previa y servidor; los enlaces de spam no se publican;
- métricas de reacciones derivadas de filas reales;
- sin sesión se invita a entrar; no se pinta un compositor falso.

La portada puede mostrar solo publicaciones de cuentas verificadas; el muro
completo es Comunidad.

### 5.4 Historias — implementadas como carrusel, no como visor efímero

En `/explorar`, `griid2_pages._stories()` pinta una tira horizontal de
**Cuentas oficiales**:

- anillo dorado, avatar y nombre;
- enlace real a `/u/{id}` o `/directorio`;
- sin visor a pantalla completa, sin barras de progreso, sin caducidad de 24 h.

**Planificado, no implementado:** visor de historias efímeras con secuencia,
progreso y publicación temporal. No debe describirse como existente.

### 5.5 Videos verticales 9:16 — parcial

Implementado:

- subida de clips cortos (30 s en cliente; el servidor valida tamaño y formato);
- tarjetas de clip en `/explorar` con proporción visual `9/13`;
- reproducción en el feed con `<video>` nativo, `playsinline`, altura máxima
  `70vh`;
- pestaña **Videos** en Comunidad;
- Pase Épico semanal calculado con likes reales de clips.

No implementado:

- recorte forzado a 9:16 en el servidor;
- validación de duración en servidor (solo el cliente la comprueba);
- reproductor vertical a pantalla completa con scroll snap;
- transcodificación o poster generado en servidor.

**Decisión:** no afirmar “9:16 nativo” hasta que exista recorte/reproductor
verificado.

### 5.6 Perfiles — implementados

`/perfiles` (cuenta propia):

- portada, avatar con marco, nombre, handle, rango, bio y métricas;
- pestañas **Publicaciones**, **Media / Videos**, **Información** y
  **Actividad**;
- editor de avatar, marco, portada, bio y datos de jugador;
- privacidad y logout;
- sin sesión: ficha de invitado honesta, no un perfil vacío que parezca real.

`/u/{user_id}` (perfil público):

- identidad pública, insignia verificada, rango y métricas reales;
- publicaciones difundidas al feed;
- botón Seguir/Dejar de seguir con CSRF si hay sesión;
- perfil privado: aviso, sin filtrar publicaciones.

El avatar por defecto de la ficha usa el retrato PNG de la casa; los avatares
personalizados siguen siendo SVG generados. El CSS fuerza `object-fit: cover` y
tamaño completo en `.pf-avatar svg, .pf-avatar img`.

### 5.7 Comunidad — implementada

- `/comunidad`: muro completo.
- `/directorio`: solo cuentas con insignia concedida por un operador; sin
  verificadas, estado vacío.
- `/soporte`: FAQ y estado real del proveedor.
- `/notificaciones`: avisos de seguidores, comentarios y reacciones reales.
- Seguir, reaccionar, comentar, guardar y compartir son escrituras con sesión y
  CSRF.

### 5.8 Torneos — placeholder honesto

`/torneos` existe y declara:

- “Todavía no hay torneos registrados en la base de datos”;
- no muestra clasificaciones, premios ni escuadras inventadas;
- enlaza a Comunidad y Misiones.

**No implementado:** modelo de torneo, inscripción, brackets, resultados,
premios o calendario. Cualquier motor de torneos requiere decisión y migración.

### 5.9 Monedas y recompensas — implementadas

- `/monedas` redirige a `/cuenta` (monedero real).
- `/recompensas` muestra saldo real, resumen de misiones y accesos.
- `/misiones` muestra catálogo y progreso medido.
- Créditos: bono de bienvenida 20; anuncio +15 con tope 10/día; envío cuesta 50
  y declara 80 likes; cooldown 1 h; 3 envíos/día por defecto.
- La moneda 3D es un PNG (`/static/design/coin-3d.png`) con respaldo CSS.
- Los anuncios recompensados son un simulador honesto; no hay red real.

**No implementado:** cobro real, retiro de saldo, conversión a dinero o entrega
real de likes.

### 5.10 Explorador — implementado

`/explorar`:

- hero “Explora. Publica. Crece.”;
- buscador que envía a `/buscar`;
- chips Todo / Clips / Creadores / Torneos / Misiones;
- carrusel de cuentas oficiales;
- rejilla de clips reales;
- tarjetas de acceso a clips, creadores y torneos;
- estado vacío si no hay clips: no se rellena con demo.

### 5.11 Historial — implementado

`/historial`:

- solicitudes propias y movimientos de créditos;
- filtros sin JavaScript;
- sin sesión explica que hace falta entrar;
- no muestra el historial de otra persona;
- enlaza al detalle de solicitud cuando existe.

### 5.12 Navegación — implementada

- Cabecera con marca, búsqueda, campana y cuenta.
- Barra inferior de cinco destinos.
- Ajustes y accesos secundarios viven en `/cuenta/ajustes`, no en una barra
  duplicada.
- `aria-current` solo cuando la ruta corresponde.
- La consola alterna Inicio/Likes con `data-go`; no escribe `#` en la URL.

### 5.13 Sistema visual y componentes — implementado

- Tokens únicos en `chrome.py`.
- Hoja única con ámbito para la consola.
- Iconos SVG inline; sin CDN.
- Emblema/favicon centralizados.
- Tarjetas, botones, chips, banners, filas, medallas, avatares y modales
  reutilizables.
- Estados vacíos y de error con texto honesto.
- CSP deny-by-default y nonce por respuesta.

---
### 5.14 GRIID Noir v1 — fundaciones locales (2026-11-22)

- Se añadió `_NOIR_CSS` dentro de `chrome.PREMIUM_STYLE`; no hay una segunda
  hoja ni un segundo `:root`.
- Tokens `--griid-*` como alias de los tokens existentes.
- `--fcond` pasa a usar Barlow Condensed para marca y titulares; el cuerpo
  sigue en Inter. Esto cierra la deuda KI-14.
- Shell: header compacto, dock táctil con `min-height:44px`, safe-area y
  padding inferior.
- Home usa `data-noir="home"`; Comunidad usa `.griid-community`,
  `.griid-post`, `.griid-composer` y `data-noir="tabs"`.
- Los clips usan `.griid-video-frame` con `aspect-ratio:9/16` y
  `object-fit:contain`; no se recorta ni se deforma. El backend sigue sin
  validar ratio/duración: la capacidad técnica es parcial.
- Las historias efímeras siguen sin implementarse; no se pinta un visor falso.


## 6. Reglas para cambios visuales

1. Reutilizar un componente antes de crear otro.
2. No añadir una segunda hoja global ni un segundo `:root`.
3. No usar hex de acento crudo; usar tokens.
4. No usar `font-size` crudo; usar `--t-*`.
5. No romper la barra inferior ni duplicarla.
6. No tapar contenido con avisos flotantes.
7. Probar a 390 px y en escritorio; revisar que no haya scroll horizontal.
8. Un dato ausente no se pinta como cero; un demo se etiqueta.
9. Un cambio de diseño no puede abrir el despacho real ni relajar la CSP sin
   decisión explícita.
10. Si se cambia una superficie, actualizar la tabla de esta memoria y
    `DEVELOPMENT_STATUS.md`.

---

## 7. Deuda visual conocida

- Barlow Condensed ya se usa en `--fcond`; queda revisar su legibilidad en
  todos los titulares durante la migración por superficies.
- No hay visor de historias efímeras.
- No hay reproductor vertical 9:16 forzado.
- No hay motor de torneos.
- La media subida no tiene CDN ni limpieza automática.
- Hay documentos de misión con descripciones visuales antiguas; este documento
  refleja el código de `24682bd`, no la maqueta original.

Ver `KNOWN_ISSUES.md`.
