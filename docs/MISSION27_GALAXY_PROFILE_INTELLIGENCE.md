# Misión 27 — Galaxy Profile Intelligence (ampliación de campos y región solicitada vs devuelta)

Estado: implementado en la rama `feature/galaxy-profile-intelligence`.
Sin commit, sin push, sin merge, sin despliegue. `main` intacto.
`LIKES999_DRY_RUN=true` y `LIKES999_PROVIDER=simulated` intactos.
Envío real de likes: **deshabilitado**, como en todas las misiones anteriores.

Este documento es el único entregable escrito de la misión. Describe qué se
comprobó, qué se cambió, qué se probó y qué queda pendiente.

---

## 1. Punto de partida (lo que ya existía)

La misión GALAXY anterior ya había entregado una base funcional de consulta de
perfiles por UID, de solo lectura:

| Componente | Archivo | Estado al empezar |
|---|---|---|
| Modelo de perfil con estado por campo | `backend/app/player_profile.py` | existía |
| Parser del payload documentado | `backend/app/profile_source.py` | existía |
| Caché TTL acotada | `backend/app/galaxy.py` | existía |
| Endpoint público `POST /api/public/profile` | `backend/app/main.py` | existía |
| Página premium `/consulta` | `backend/app/galaxy_page.py` | existía |
| Esquemas de respuesta | `backend/app/schemas.py` | existían |

Línea base medida antes de tocar nada: **895 pruebas, todas en verde**.

## 2. Huecos reales encontrados

Al comparar la misión con el código, aparecieron cuatro huecos concretos. No
son fallos de seguridad; son omisiones de datos que el payload documentado sí
trae y que el sistema estaba descartando o mezclando.

### H1 — Región solicitada y región devuelta se mezclaban

El parser escribía la región solicitada dentro del mismo campo que la devuelta
por el servicio (`profile.region`). Efecto: si se pedía `BR` y el servicio
respondía `SG`, el sistema **no podía detectar la discrepancia**, porque un
valor había pisado al otro. Es exactamente el tipo de dato que la misión pide
no ocultar.

### H2 — Campos documentados sin parsear

El payload documentado incluye `primePrivilegeDetail`, `showRank` /
`showBrRank` / `showCsRank` y `creditScoreInfo.creditScore`. Ninguno se
leía. No se inventaban, pero tampoco se mostraban cuando la fuente los traía.

### H3 — 401/403 indistinguibles de otros errores

El adaptador HTTP remoto trataba cualquier código distinto de 200/404/429 como
"error genérico". Una credencial rechazada (401/403) merece un mensaje propio:
el UID puede existir, pero no se nos permitió consultarlo.

### H4 — Riesgo de leer "no recibido" como "oculto"

Al añadir los flags de visibilidad de rango, el primer borrador del render JS
usaba `Number(...) === 0`. En JavaScript `Number(null)` es `0`, así que un flag
**ausente** se habría pintado como "el jugador oculta su rango". Es una
afirmación falsa sobre una persona. Se corrigió antes de dar la misión por
cerrada (ver §5).

## 3. Cambios aplicados (aditivos, sin romper contratos)

### 3.1 Modelo de perfil — `backend/app/player_profile.py`

Campos nuevos, todos con el mismo patrón `Field` + `FieldStatus`:

| Campo | Sección | Significado |
|---|---|---|
| `prime_privilege` | `basic` | Código crudo de suscripción, tal cual lo da el servicio |
| `show_rank` / `show_br_rank` / `show_cs_rank` | `ranks` | Si el perfil muestra cada rango |
| `credit_score` | `credit` (nueva) | Puntuación de crédito, solo si viene |
| `requested_region` | `basic` | La región que pidió el llamador, separada de la devuelta |

`ProfileFetch` incorpora `requested_region` y la propiedad `region_mismatch`,
que solo es `True` cuando **ambas** regiones se conocen y difieren.

### 3.2 Parser — `backend/app/profile_source.py`

- Lee los campos de §3.1 sin inventar ninguno. Una sección ausente
  (`creditScoreInfo`) queda `no_consultado`; un campo ausente dentro de una
  sección presente queda `ausente`. La distinción se mantiene.
- La región devuelta por el payload tiene prioridad; `region_hint` solo rellena
  cuando el payload calla, y se registra aparte.
- El adaptador HTTP ahora distingue **401/403** (credencial rechazada) de 404
  (no encontrado) y de 429 (límite).
- El payload de ejemplo incluye los campos nuevos, para que la ruta de parseo
  se ejercite de verdad y no solo en pruebas.

### 3.3 Contrato de API — `backend/app/schemas.py` y `backend/app/main.py`

`ProfileResponseOut` gana dos campos con valor por defecto, así que el contrato
privado `/api/profile` no se rompe:

- `requested_region: str | None`
- `region_mismatch: bool`

`ProfileFullOut` gana la sección `credit`. El shaper público añade al
`region_note` una frase explícita cuando hay discrepancia, en lugar de sustituir
una región por la otra.

### 3.4 Página premium — `backend/app/galaxy_page.py`

- Insignia `Prime: <código>` solo si la fuente trajo el código.
- Tarjeta de estadística "Credito" (solo si hay valor; si no, "no disponible").
- Aviso "El jugador oculta su rango: BR, CS" **solo** ante un `0` numérico
  explícito.
- Banner "Region no coincidente" cuando `region_mismatch` es verdadero.

## 4. Pruebas

| Suite | Resultado |
|---|---|
| Suite completa de backend | **916 passed**, 1 warning (105,69 s) |
| Pruebas nuevas de esta misión | 21 |
| `python backend/scripts/bandit_gate.py` | OK, sin hallazgos medios/altos |
| `bash backend/scripts/smoke.sh` | SMOKE OK |

Las 21 pruebas nuevas cubren, sobre código real (sin mocks de nuestro código):

- Parseo de `primePrivilegeDetail`, flags de rango y `creditScoreInfo`.
- Ausencia honesta: campo ausente queda `ausente`, sección ausente queda
  `no_consultado`, y **ningún** flag ausente se lee como "oculto".
- Región solicitada vs devuelta: coincidencia, discrepancia, ausencia de
  solicitud, y el fallback de `region_hint` solo cuando el payload calla.
- 401/403 como error de credencial con su código HTTP.
- Sobre la API real: los dos campos de región siempre presentes, la sección
  `credit` con su valor de ejemplo, y los textos nuevos en la página.

## 5. Evidencia de ejecución real

Se arrancó el servidor real (`uvicorn app.main:app`) en modo prueba y se
consultó la API y la página con `curl`. Resultados literales:

```
requested_region = BR
region_mismatch  = False
credit           = {'credit_score': {'value': 92, 'status': 'disponible', 'note': ''}}
prime            = {'value': 'Prime_Level_2', 'status': 'disponible', 'note': ''}
show_cs_rank     = {'value': 0, 'status': 'disponible', 'note': ''}
sections         = {'basico': 'disponible', 'social': 'disponible', 'ranks': 'disponible',
                    'clan': 'disponible', 'mascota': 'disponible', 'equipamiento': 'disponible',
                    'credito': 'disponible'}
```

La página `/consulta` contiene las cuatro cadenas nuevas (`Region no
coincidente`, `oculta su rango`, `Credito`, `typeof brShow`), verificado con
`grep -c` sobre la respuesta del servidor real.

Nota de honestidad: la fuente activa sigue siendo `offline-sample`, así que
estos datos son de **ejemplo** y la respuesta lo declara (`is_real_data: false`).
Lo que se ha verificado es el **camino de datos y presentación**, no el perfil
de un jugador real.

## 6. El bug que las pruebas encontraron

La prueba `test_missing_show_flags_stay_absent_not_hidden` falló en la primera
ejecución porque esperaba `no_consultado` donde el parser, correctamente,
producía `ausente`. Al revisarlo apareció el bug hermano del lado del cliente:
el render JS usaba `Number(valor) === 0`, y `Number(null)` es `0`. Eso habría
mostrado "el jugador oculta su rango" para **cualquier** perfil cuyo payload no
trajera el flag — una afirmación falsa sobre una persona real.

Corrección: el render ahora comprueba `typeof x === "number" && x === 0`. La
prueba de página fija el arreglo (`typeof brShow` debe aparecer en el HTML).

## 7. Limitaciones y tareas pendientes

1. **No hay fuente real configurada.** Todo perfil sigue siendo de ejemplo
   (`offline-sample`). Configurar `remote-http` requiere una URL y una clave de
   un servicio autorizado, que hoy no existe (ver `docs/PROVIDER-AUTHORIZATION.md`).
2. **La discrepancia de región no se ha observado en un servicio real**, porque
   no hay servicio real. La lógica está probada contra payloads construidos y
   contra el servidor local; la observación empírica queda pendiente.
3. **El significado de `primePrivilegeDetail` y `creditScore` no está
   confirmado** por documentación oficial. Se muestran como códigos crudos, sin
   traducir, precisamente para no afirmar un significado que no consta.
4. **No se ha probado en un dispositivo Android físico** en esta misión.
5. **El envío real de likes sigue sin vía legítima.** Esta misión no lo toca.

## 8. Hash SHA-256 de los archivos finales

```
18d17ecd93df51ff75144d9d54d35e9ccf65587b34208730f897a306e911d55f  backend/app/player_profile.py
49ae80bab8a9fcd0b2dcdb07169e031262a36c60885bf21569a01c72a06efb08  backend/app/profile_source.py
83fdf323f47a8e8539d2f9486aa5ab40d06ce50c7cde3ca5eb1ba800d1e9ab60  backend/app/schemas.py
64efa47843f61731cf48401c27513de04067fb2d4e73ef50c86859f9710f995a  backend/app/main.py
b75da2a75db83f9c5b2ab4dc50784bb3f13c80f40d6fe5488e8ff4c00a78d999  backend/app/galaxy_page.py
4a0d532b7b58a765708039c6aa4c7da695f7f9261be816d03fdce6210036cfc7  backend/tests/test_profile_source.py
b7af0edbd719ee96e029c445f54549edddcbac815edcda0aa0f0080ddd02aafd  backend/tests/test_public_profile.py
```

## 9. Restricciones respetadas

- Rama: `feature/galaxy-profile-intelligence`. Sin commit, push, merge ni despliegue.
- `main` sin modificar.
- `LIKES999_DRY_RUN=true`, `LIKES999_PROVIDER=simulated` intactos.
- El endpoint público sigue siendo de solo lectura y no toca ningún proveedor.
- Sin contraseñas, tokens ni secretos en el código, el APK o la página.

## 10. Recomendación técnica

El siguiente paso de mayor valor es conseguir una **fuente de perfil de solo
lectura autorizada** (`LIKES999_PROFILE_SOURCE=remote-http` con URL y clave) y
repetir la matriz con datos reales. Eso convertiría la discrepancia de región y
el parseo de los campos nuevos de "probado con datos construidos" a "observado
en producción". Mientras no exista esa fuente, el sistema sigue entregando la
gestión honesta: muestra lo que la fuente da, marca lo que no sabe y no finge
enviar ni confirmar likes.
