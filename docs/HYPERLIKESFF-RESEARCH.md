# MISION: Investigación HyperLikes y alternativa gratuita

Fecha: 2026-10-28
Proyecto: LIKES 999 GALAXY (backend v0.4.0)
Rama: `feature/galaxy-profile-intelligence`
Alcance: **solo lectura y solo documentación**. Ningún envío real, ningún pago,
ninguna cuenta creada, ninguna `key` obtenida.

> Este es el **único entregable escrito** de la misión, como pide el encargo.
> Las misiones son secuenciales y producen un solo documento cada una.

---

## 0. Aviso previo: las capturas no llegaron

El encargo dice "analiza las capturas del panel de HyperLikes". **No se adjuntó
ninguna imagen** al mensaje; solo llegó texto. No se ha inventado su contenido.
Todo lo de abajo sale de **fuentes públicas verificables por mí**, no de las
capturas. Si el usuario las aporta, se contrastarán con esto.

---

## 1. Qué se investigó y cómo

Objetivo: saber qué información técnica se puede usar **legítimamente** para
diseñar nuestro módulo de likes, **sin pagar** y **sin fingir** que tenemos
acceso al servicio.

Método (reproducible, sin credenciales):

| Paso | Comando / fuente | Resultado |
|---|---|---|
| Resolver el dominio | DoH de Cloudflare, `type=A` | `hyperlikessff.com` (dos "s") = **NXDOMAIN** |
| Resolver el dominio real | `curl -I` | `hyperlikesff.com` (una "s") = **HTTP 200**, detrás de Cloudflare |
| Leer la venta | `curl https://hyperlikesff.com/` | HTTP 200 |
| Leer la API | `curl https://hyperlikesff.com/docs` | HTTP 200, contrato completo |
| Leer lo legal | `curl https://hyperlikesff.com/terminos` | HTTP 200, ToS completo |
| Sonda no destructiva | `curl https://hyperlikesff.com/api/v1/check` (sin `key`) | HTTP 200 `{"ok":false,"error":"Key requerida"}` |

Evidencia cruda: `docs/evidence/hyperlikesff-public-probe.md`.

**Importante:** el nombre correcto es `hyperlikesff.com`, con **una** "s". El
dominio con dos "s" no existe. Y **no** es el proyecto "HYPER LIKE APP"
(Discord `discord.gg/hyperultra`) de `docs/HYPERLIKE-RESEARCH.md`: son cosas
distintas que coinciden en la palabra "Hyper".

---

## 2. Qué declara el servicio (documentación pública)

Todo lo de esta sección está en `/docs` y `/terminos`, y es **lo que el
proveedor dice**, no lo que yo he comprobado que haga.

### 2.1 Contrato de API declarado

- Base: `https://hyperlikesff.com/api/v1`
- **Envío:** `GET /api/v1/like?key=<KEY>&target=<UID>&region=<REGION>`
  - `key` requerido, `target` requerido (solo números), `region` opcional
    (por defecto `BR`).
- **Consulta de la key:** `GET /api/v1/check?key=<KEY>`
- Cada envío = **220 likes**. Un mismo UID se puede reusar cada **24 horas**.
- La `key` tiene un **cupo de envíos por día** según el plan.

Respuesta declarada de `/like` (éxito):

```json
{
  "ok": true,
  "apodo": "NombreDelJugador",
  "nivel": 62,
  "likes_antes": 1200,
  "likes_enviados": 220,
  "likes_despues": 1420,
  "tiempo_respuesta_seg": 3.4,
  "proximo_envio": "23h 59m 59s"
}
```

Respuesta declarada de `/check` (éxito):

```json
{
  "ok": true, "apodo": "Pepe",
  "creada_en": "2026-10-13", "expira_en": "2026-11-12",
  "envios_hoy": 3, "envios_restantes_hoy": 7, "envios_max_dia": 10,
  "likes_por_envio": 220, "dias_restantes": 30
}
```

### 2.2 Observación crítica sobre la respuesta declarada

`likes_despues` **no es una medición independiente**: en el propio ejemplo,
`1200 + 220 = 1420`. Es un valor **derivado** de la suma, no una lectura aparte
del contador. Esto coincide **exactamente** con el patrón que este proyecto ya
documentó y prohíbe: *un proveedor no puede marcarse su propia tarea*. Por eso,
en nuestro contrato, un número así solo puede alimentar el campo **"reportado"**
(nunca `confirmado`), y hace falta una lectura independiente para confirmar.

### 2.3 Regiones: la home y los términos se contradicen

- La página de venta dice que sirve "para Brasil y todo el mundo".
- Los **términos** dicen: *"la API de HyperLikes funciona **solo** para
  jugadores de las regiones **US, NA, SAC y BR**. Si el ID es de otra región, no
  recibirá likes y no hay reembolso por ese motivo."*

Regla aplicada: ante contradicción, se toma **la fuente más restrictiva**. Por
tanto, cobertura real declarada = **US, NA, SAC, BR** (cubre BR y buena parte de
LATAM; **no** cubre regiones fuera de esas cuatro).

### 2.4 Condiciones legales y económicas relevantes

- **No afiliado a Garena ni a Free Fire.** Servicio de terceros.
- Planes de API: **25, 50 y 100 envíos por día, durante 30 días**. La `key` se
  crea **solo tras verificar el pago**.
- Pago con Binance Pay / USDT BEP20 / PayPal. **Compra final: sin reembolsos.**
- Prohibición explícita de *"buguear, abusar, hackear, explotar fallos"* contra
  su plataforma o su API (sección 11). No hay cláusula que autorice integrar su
  API en otro producto ni revenderla.
- Riesgo del juego asumido por el cliente; pueden darse caídas del servicio.

---

## 3. Qué se puede usar legítimamente (y qué no)

### 3.1 Sí se puede usar (hecho)

- **El contrato como especificación de diseño.** Saber que un servicio de este
  tipo trabaja con `GET`, `key` en query, `target` (UID), `region`, y que
  responde `likes_antes` / `likes_enviados` / `likes_despues`, nos sirve para
  diseñar **nuestro** modelo de datos y **nuestro** adaptador. Un contrato
  publicado es información, y usarlo para diseñar no es copiar código ni
  apropiarse del servicio.
- **La lección de verificación.** Refuerza nuestra regla: *"reportado" ≠
  "confirmado"*. Un `likes_despues` calculado no confirma nada.

### 3.2 No se puede usar (ni se ha usado)

- **No hay integración.** Sus términos no autorizan integrar su API en otro
  producto, y prohíben el uso indebido. No se registra adaptador real.
- **No hay alternativa gratuita real.** No existe una vía pública, autorizada y
  verificable para enviar likes a un UID **sin** una `key` de pago. Cualquier
  repo que prometa eso cae en uno de los casos ya auditados: exige credenciales
  del jugador, usa cuentas-bot, o está muerto/comprometido (ver
  `docs/PROVIDERS.md`).
- **No se paga ni se crea cuenta.** El sistema sigue en `simulated`.

### 3.3 La "alternativa gratuita" que sí entregamos

En vez de fingir acceso, entregamos lo que **sí** es gratis y verificable:

1. **Nuestro propio adaptador de referencia** con el contrato documentado
   (`TemplateLikeProvider`), sin endpoints y deshabilitado.
2. **Un contrato de proveedor ampliado** que ya soporta exactamente los campos
   que un servicio así devolvería, sin confundir "reportado" con "confirmado".
3. **Un simulador** que reproduce el flujo completo (validación → dedup →
   envío → verificación → auditoría) sin tocar ninguna cuenta real.

---

## 4. Lo que se implementó en esta misión (código)

Cambios **incrementales**; no se reconstruyó nada.

### 4.1 Contrato de proveedor ampliado

`backend/app/providers/base.py`

- `DispatchResult` gana dos campos:
  - `provider_request_id`: el id propio de la operación, cuando el proveedor lo
    devuelve. Permite que una consulta de estado o un ticket se refieran a **la
    misma** operación en lugar de a un reenvío.
  - `reported_likes`: lo que el proveedor **afirma** que entregó. Es una
    afirmación, nunca una medición; **jamás** mueve una solicitud a
    `confirmado`.
- Nuevo `StatusQueryResult` (solo lectura) y método `query_status()` en la
  interfaz, con implementación por defecto **fail-closed**: si el adaptador no
  declara `STATUS_QUERY`, no responde nada. Evita una "consulta" que en realidad
  reenvíe.

### 4.2 Adaptadores

- `backend/app/providers/simulated.py`: devuelve un `request_id` estable y
  `reported_likes`, e implementa `query_status()` sin reenviar.
- `backend/app/providers/template.py`: extrae `request_id` y el monto declarado
  (`likes_enviados` / `likes_sent`) de la respuesta real, **separados** del
  contador medido.

### 4.3 Persistencia y API

- `backend/app/db.py`: nuevas columnas `provider_request_id` y
  `reported_likes` en `like_requests`, con migración ligera idempotente
  (patrón ya existente para `actor`).
- `backend/app/service.py`: persiste ambos campos en cada solicitud.
- `backend/app/schemas.py`: `LikeRequestOut` los expone y añade un campo
  derivado `reported_matches_measurement`, que queda en `None` salvo que existan
  **a la vez** una afirmación y una medición. Así "sin datos" nunca se lee como
  "el proveedor dijo la verdad".

### 4.4 Pruebas

`backend/tests/test_provider_integration.py` (+8) y
`backend/tests/test_m7_integrity.py` (inserciones crudas actualizadas +2
aserciones de migración).

---

## 5. Resultados de las pruebas

| Prueba | Antes | Ahora |
|---|---|---|
| Suite completa | 887 pasan | **895 pasan** |
| `test_provider_integration.py` | 18 | **26** |
| `test_m7_integrity.py` | 16 | **16** |
| Bandit (`-r app`) | 1 LOW conocido | **1 LOW conocido** (sin cambios) |
| Smoke (`backend/scripts/smoke.sh`) | OK | **OK** |

Comandos usados:

```bash
cd backend && ../.venv/bin/python -m pytest
cd backend && ../.venv/bin/python -m bandit -r app -q
bash backend/scripts/smoke.sh
```

---

## 6. Limitaciones, riesgos y tareas pendientes

1. **No hay proveedor real.** `dispatch_allowed` sigue *fail-closed* y el
   registro contiene solo `simulated`. Cualquier envío real seguirá
   desactivado.
2. **Sin confirmación de entrega.** No se ha probado `/api/v1/like` (exige
   `key` de pago). La entrega real queda **no verificada**.
3. **Capturas ausentes.** No se pudieron analizar; si llegan, se contrastan.
4. **Cobertura regional acotada.** Aun si se pagara, solo cubriría US, NA, SAC,
   BR según los términos.
5. **Riesgo de ToS.** Integrar un revendedor no afiliado a Garena sigue
   prohibido por las reglas del proyecto.

Tareas pendientes (propuestas, no ejecutadas):
- Si el usuario aporta las capturas, contrastarlas con este informe.
- Si algún día se busca proveedor real, exigir los **cinco criterios** de
  `docs/PROVIDERS.md`; hoy ninguno los cumple.

## 7. Recomendación técnica

**No integrar HyperLikes.** Es el candidato mejor documentado hasta la fecha,
pero sus términos no autorizan la integración, exige pago sin reembolso y no
ofrece verificación independiente. La vía correcta y **gratuita** es seguir con
el sistema propio (`simulated` + contrato ampliado), que ya modela con honestidad
la diferencia entre "el proveedor dice" y "nosotros medimos". Si en el futuro
aparece un proveedor con API autorizada y lectura independiente, el contrato
ampliado de esta misión ya está listo para conectarlo sin tocar el resto.

---

## 8. Archivos producidos / modificados en esta misión

| Archivo | Cambio |
|---|---|
| `backend/app/providers/base.py` | `provider_request_id`, `reported_likes`, `StatusQueryResult`, `query_status()` fail-closed |
| `backend/app/providers/simulated.py` | id de operación, afirmación reportada, `query_status()` |
| `backend/app/providers/template.py` | extrae id y monto declarado de la respuesta real |
| `backend/app/providers/__init__.py` | exporta `StatusQueryResult` |
| `backend/app/db.py` | columnas nuevas + migración ligera |
| `backend/app/service.py` | persiste los campos nuevos |
| `backend/app/schemas.py` | expone los campos + `reported_matches_measurement` |
| `backend/tests/test_provider_integration.py` | +8 pruebas del contrato |
| `backend/tests/test_m7_integrity.py` | inserciones crudas y aserciones de migración |
| `docs/PROVIDERS.md` | fila y sección de HyperLikes |
| `docs/evidence/hyperlikesff-public-probe.md` | evidencia de las sondas |
| `docs/HYPERLIKESFF-RESEARCH.md` | **este informe** |

---

## 9. Hash SHA-256 de los archivos de la misión

```
5e5c88738f60eb6966da57738c44249b198b271496792304dd5566b47bc0c0be  backend/app/providers/base.py
6bdf4aa5de386cc3a398c57beed57eb0c6f915e6a03f545cce502f708858f095  backend/app/providers/simulated.py
167346a3cea101b3bd42a9f0beb48c7704770fae01501c9719a777ca1e8dabc4  backend/app/providers/template.py
9b237fab0f89ac98455a0e4593d0dc855c3b6fefb028117c0fd7296319507adc  backend/app/providers/__init__.py
749886d679adb2b9b3c22a18646535e94acbc9754ca7a527925faf63cafea6c7  backend/app/db.py
b26ac9a6568edbe61dbc91657721f2fe5f5a4b9eb2ed7fa1edd423b41651953f  backend/app/service.py
c505362d679cfc5fd6e7a851f8c638c62f933a945e9c65892aff90653371108c  backend/app/schemas.py
bff5c0b356e009e183bd6fe80fe1272635fc7d262057c8c8d008716b4415ac29  backend/tests/test_provider_integration.py
e3b2bb150c18a5c6a10a1f2927961073dd771957e4dac9ada61ef9e7e654bdec  backend/tests/test_m7_integrity.py
cbc3e2707772987a7185e51d9cf2b56d255f997ed08f540642e5cff657b022af  docs/PROVIDERS.md
178915c070b4391cc7cb711937ac60f2b57f85bf6c457f6445f6f45c50ceea4c  docs/evidence/hyperlikesff-public-probe.md
```

El hash de este propio informe se calcula al cerrar la misión (no se incluye
aquí para evitar una referencia circular).

---

## 10. Estado de control de versiones

- Rama: `feature/galaxy-profile-intelligence`
- **Sin commit, sin push, sin merge, sin despliegue.** `main` intacto.
- `DRY_RUN=true` y `PROVIDER=simulated` intactos. **Cero envíos reales.**
