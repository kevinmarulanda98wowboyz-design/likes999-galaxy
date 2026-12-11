> SUPERADO: "vía prohibida" del token de invitado ya no aplica; ver ADR-0007.

# Misión 47 — Deep discrepancy hunt & counter validation

**Proyecto:** LIKES 999 GALAXY · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-27 · **Estado:** completada · **Entregable único de la misión**

---

## 0. Veredicto en una frase

La caza encontró **siete discrepancias reales**, todas en el verificador, y todas
del mismo tipo peligroso: hacían que el sistema pudiera **reportar una entrega
que no midió**. Las siete están corregidas y fijadas con 16 pruebas de regresión
nuevas. La más grave (D14) era invisible: el *parser* **sobrescribía la identidad
con el UID solicitado**, de modo que la comprobación de identidad que ya existía
**nunca podía dispararse con datos reales**. El resultado: 1145 pruebas en verde,
bandit sin hallazgos medio/alto, smoke OK, invariantes intactas.

---

## 1. Preservación del estado (hecho antes de tocar nada)

| Comprobación | Resultado |
|---|---|
| Copia recuperable | `/tmp/likes999_recovery/m47_worktree_20261029T020641Z.tgz` (1,3 MB) |
| Rama | `feature/galaxy-profile-intelligence` |
| HEAD | `07105b031f39864ac35f7e5e2ae19b0bdbfd545d` |
| Cambios de M47 | `counter_source.py`, `verification.py`, `player_profile.py`, `profile_source.py` + 2 archivos de test + este informe |
| Cambios previos (no de M47) | trabajo de M44–M46 ya presente en el árbol; no se revirtió nada |
| Commit / push / deploy | **ninguno** (restricción) |

---

## 2. Fase 2 — Discrepancias encontradas (todas reproducidas)

Cada una se reprodujo con un script ejecutado sobre el código **antes** de la
corrección. El patrón común: el motor aceptaba lecturas que no debía.

### D1 — Identidad no comprobada de verdad (crítica)
Una lectura de un UID se aceptaba aunque el perfil fuera de otro. La comprobación
`profile.uid != uid` comparaba el UID solicitado **consigo mismo**, porque el
parser lo copiaba al perfil.
**Reproducción:** `observe_counter(fetch_uid='111111111', uid='999999999')` →
`elegible=True` (antes) / `False` (después).

### D14 — El parser lava la identidad (crítica, causa raíz de D1)
`parse_documented_profile()` construía `PlayerProfile(uid=<el solicitado>)` e
**ignoraba `accountId`** del payload. La única evidencia capaz de detectar que un
servicio responde sobre otra cuenta se destruía al parsear.
**Reproducción:** payload con `accountId='999999999'` consultado como
`'100000001'` → `profile.uid == '100000001'` (antes). Ahora
`profile.reported_uid == '999999999'` y el puente **rechaza** la lectura.

### D2 — La región solicitada pisaba la del perfil
El puente etiquetaba la lectura con la región **pedida**, no con la que el perfil
reportaba. Un perfil `US` consultado como `BR` se guardaba como `BR`.
**Reproducción:** `observe_counter(perfil US, region='BR')` → `region='BR'`
(antes) / `region='US'`, `region_mismatch=True` (después).

### D4 — El motor comparaba regiones distintas
`compare()` solo miraba el UID. Dos contadores del **mismo número de UID en
servidores distintos** (BR vs US) se comparaban como si fueran el mismo.
**Reproducción:** `compare(obs BR 100, obs US 200)` → `confirmado` (antes) /
`no_verificable` (después).

### D6 — Pares fuera de orden se confirmaban
Un "antes" leído **después** del "después" seguía produciendo `confirmado`, con
delta positivo, atribuyendo al envío un incremento que ocurrió antes.
**Reproducción:** `compare(before observed_at=now, after observed_at=now-30s)` →
`confirmado` (antes) / `no_verificable` (después).

### D12 — Marcas de tiempo futuras
Un "antes" con hora futura y un "después" anterior pasaban la comprobación.
Cubierto por la misma regla de orden (D6).

### D10 — La frescura se reiniciaba al parsear (alta)
El puente sellaba la observación con `now()` del momento de **interpretar**, no
con `profile.fetched_at` del momento de **leer**. Un perfil cacheado o retrasado
2 horas se registraba como recién leído y **confirmaba** una entrega.
**Reproducción:** perfil `fetched_at = now-2h` → `before.validity=valida`,
`confirmado=True` (antes) / `obsoleta`, `inconcluso` (después).

### Comprobaciones que NO mostraron defecto (se verificaron y quedaron bien)
Contador `0` (válido, distinto de ausencia); contador ausente/nulo/negativo/no
numérico/enorme (rechazados o marcados); cuerpo de error con HTTP 200 en varias
formas (rechazado); fuente de perfil OK con contador que falla (no produce
observación); fuente no independiente (no confirma); duplicados y delta 0
(`sin_cambio`).

---

## 3. Fase 5 — Correcciones aplicadas

| Discrepancia | Corrección | Archivo |
|---|---|---|
| D14 | `PlayerProfile.reported_uid`; el parser guarda el `accountId` real | `player_profile.py`, `profile_source.py` |
| D1 | El puente compara `reported_uid` contra el UID pedido y rechaza si difiere | `counter_source.py` |
| D2 | `region` = la del perfil (autoritativa); `requested_region` y `region_mismatch` aparte | `counter_source.py` |
| D4 | `compare()` exige la misma región | `verification.py` |
| D6/D12 | `compare()` exige `before.observed_at <= after.observed_at` | `verification.py` |
| D10 | La observación se sella con `profile.fetched_at` | `counter_source.py` |

Todas las correcciones son **fail-closed**: ante duda, se rechaza o se marca, en
ningún caso se confirma.

---

## 4. Fase 3 — Lectura real autorizada

**Resultado: bloqueada por autorización, sin inventar datos.**

- No hay en el entorno una fuente de perfil **autorizada** ni credenciales de
  cuenta propia verificables (`LIKES999_PROFILE_API_BASE_URL` y clave siguen sin
  definir; `HttpProfileSource.configured == False`).
- No se buscaron, leyeron ni imprimieron secretos.
- El experimento se ejecutó en **sandbox** (M46) y aquí se repitió la validación
  con la fuente real *mockeada por transporte* en las pruebas de integración.

Clasificación del resultado según lo pedido:
`sin_cambio` / `cambio_observado` / `inconcluso` / `error` son exactamente los
estados que el motor ya distingue (`SIN_CAMBIO`, `CONFIRMADO`=cambio con
evidencia, `INCONCLUSO`, `ERROR`/`NO_VERIFICABLE`). **Un cambio observado no se
presenta como causal**: eso lo reserva el contrato a dos lecturas independientes,
frescas, de la misma región y en orden.

**Requisito exacto que falta:** una fuente de perfil **documentada y autorizada**
(o consentimiento del propietario del UID) que devuelva el contador en solo
lectura. Sin eso, M47 no puede producir una lectura real y lo declara.

---

## 5. Fase 4 — Alternativas sin revendedores

Reafirmado desde M45/M46 con la misma evidencia de código:

| Candidato | Tipo | Autenticación | Veredicto |
|---|---|---|---|
| `itz-paglu/Free-Fire-Like-API` | envío real | token de sesión de invitado | **descartado** (vía prohibida) |
| `kaifcodec/freefire-like-and-guest-api` | granja Frida | uid/pass de invitados | **descartado** |
| `astafofo/free-api-like-freefire` | envío | tokens de invitado | **descartado** |
| `paulafredo/*`, `90xExe/*` | solo README | — | **sin código** |
| Free Fire API Hub (Playground) | consulta | clave no emitida; prohíbe producción | **solo lectura, no autorizado a producción** |

No existe SDK oficial ni contrato de socio documentado. No se infiere autorización
de una ruta observada. Sin cuota de búsqueda web (Tavily 432); evidencia obtenida
por API de GitHub.

---

## 6. Pruebas ejecutadas (resultados reales)

| Suite | Resultado |
|---|---|
| `test_m47_discrepancy_regressions.py` | **14 passed** |
| `test_m47_identity_api.py` | **2 passed** |
| Suite completa | **1145 passed** (M46 dejó 1129; **+16**) |
| `scripts/bandit_gate.py` | **0 medio/alto** (29 bajos, preexistentes) |
| `scripts/smoke.sh` | **SMOKE OK** |
| Invariantes | `dry_run=True`, `provider=simulated`, `performs_real_side_effects=False`, `authorized=False` |

### Hashes SHA-256 (archivos de M47)

```
ef1c05458a82f934e2345db0d721fdcdaee76b2fff73976d44f1c86695aeecb2  backend/app/counter_source.py
224dca7293eba362b6706f03a61f9a08c974a9314ac7a95b14d5beb34b6180c4  backend/app/verification.py
093e3debfc0fe4d531aa9a2b8319d3f8087731bb4c40a452372aa3d9e97288be  backend/app/player_profile.py
9c851f19987021e4d2d7fc9d7a62890c3221794cd50fc187f0d691ff0a342d6d  backend/app/profile_source.py
803794f39a7419595828f56c31c04050c1cd7c7fbff4baa87fe1bb9e8d3c9610  backend/tests/test_m47_discrepancy_regressions.py
a5ac56d960e19709590c843fe400f52619f6fb049fe7c64215bc0145a4922b5d  backend/tests/test_m47_identity_api.py
```

---

## 7. Demostrado / hipótesis / descartado

- **Demostrado:** el verificador aceptaba lecturas de otra cuenta, de otra región
  y fuera de orden, y reseteaba la frescura al parsear. Corregido y probado.
- **Hipótesis pendiente:** si el parser de un proveedor real cambia el nombre del
  campo de identidad, `reported_uid` quedaría vacío y la comprobación no se
  aplicaría. Mitigación propuesta: exigir identidad **presente** en fuentes que
  declaren datos reales (ver siguiente experimento).
- **Descartado:** reutilizar sesiones/tokens, granjas de invitados, cualquier vía
  que dependa de credenciales de terceros.

---

## 8. Siguiente experimento concreto (mayor valor técnico)

**M48 (ya iniciada):** trazar el flujo del botón «Me gusta» de la **cuenta
propia** y, sobre todo, **cerrar la hipótesis de identidad ausente**: probar que
una fuente real **debe** reportar un `accountId` y que, si no lo hace, la lectura
se clasifica como `inconcluso` (no confirmable) en lugar de aceptarse. Es
comprobable sin cuenta real, con el transporte mockeado y el sandbox.
