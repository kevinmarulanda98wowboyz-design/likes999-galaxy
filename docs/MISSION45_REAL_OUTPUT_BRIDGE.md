# Misión 45 — Cerrar la brecha entre el proveedor nativo y una salida real

**Proyecto:** LIKES 999 · **Rama:** `feature/galaxy-profile-intelligence`
**Fecha:** 2026-10-27 · **Estado:** completada · **Entregable único de la misión**

---

## 1. Veredicto en una frase

No existe hoy una **interfaz de salida legítima** a la que conectar el proveedor
nativo: Garena no publica API para Free Fire, y el único candidato con API
documentada es un revendedor no autorizado. Por tanto **no se ha habilitado
ninguna salida real** —la invariante `dry_run=True` / `provider=simulated` sigue
intacta— y en su lugar se ha cerrado la brecha de forma verificable: el contrato
de egreso es ahora **ejecutable** (especificación + verificador + sandbox local),
de modo que cualquier servicio legítimo futuro se **comprueba**, no se confía.

La regla que gobierna todo: **un HTTP 200 o un `success: true` no son una
entrega**. La única prueba admitida es que el contador suba en una **lectura
independiente**.

---

## 2. Qué se verificó en esta misión (evidencia)

No se repitieron las auditorías generales de M34–M38; se cerró la pregunta
concreta "¿hay a qué conectarse?" con comprobaciones puntuales y actuales:

| Comprobación | Método | Resultado |
|---|---|---|
| Portal oficial de desarrolladores de Garena | DNS de `developer.garena.com`, `developers.garena.com`, `api.garena.com` | **NXDOMAIN** en las tres: no existe API oficial pública |
| Condiciones de uso de Garena | ToS vigentes (última modificación 29-jun-2026) | Prohíben uso comercial/beneficio de terceros (h) y superar medidas de autenticación (j); solo admiten *prior written consent* |
| Candidato con API de likes documentada (revendedor) | `hyperlikesff.com/docs` | HTTP 200 — **API real pero no autorizada**; integra granjas de cuentas invitadas |
| Ecosistema de likes LATAM | Conclusión consolidada de M37/M39 | Todo el ecosistema con cobertura BR/US/NA/SAC se apoya en **cuentas invitadas**, no en API por clave |

**Conclusión técnica:** la brecha no es de ingeniería nuestra, es de
**autorización del proveedor**. Ningún código que escribamos convierte un
revendedor no autorizado en una vía legítima. Lo que sí podemos hacer —y es lo
que aporta valor real— es dejar el punto de conexión **especificado, ejecutable y
verificable**, listo para el día en que exista autorización.

---

## 3. La brecha real que sí se ha cerrado

El proveedor nativo (M44) hablaba por un único costurón, `DispatchTransport`.
Dos carencias concretas quedaban entre ese costurón y una salida real:

### 3.1 La clave de idempotencia no llegaba al servicio

El pipeline deduplica en proceso y en base de datos, pero un servicio externo no
podía deduplicar: si la respuesta se perdía y el operador reintentaba tras un
reinicio, el servicio podía volver a aplicar. Ahora `HttpJsonTransport` envía la
operación en la cabecera `x-operation-id`.

- Es **aditivo**: un servicio que la ignore sigue siendo usable (la deduplicación
  interna permanece); un servicio que la honre cierra la última ventana de doble
  envío.
- Se declara con el nuevo atributo informativo `honours_operation_id` en
  `DispatchTransport`, que el verificador comprueba cuando el servicio lo reclama.

### 3.2 No existía forma de *probar* que un servicio cumple el contrato

Se añade un banco de conformidad en tres piezas:

| Pieza | Archivo | Función |
|---|---|---|
| Especificación | `app/providers/conformance.py` (`CONTRACT`) | El contrato, **como dato**: campos obligatorios, formato de petición/respuesta, regiones, autorización |
| Verificador | `app/providers/conformance.py` (`run_conformance`) | Ejercita el contrato y emite un informe pass/fail |
| Sandbox | `app/providers/conformance_sandbox.py` | Servicio de referencia en proceso (loopback), incluidos los **casos adversarios** |
| Herramienta operativa | `scripts/m45_conformance_check.py` | CLI para verificar un servicio real, con salvaguarda de autorización |

El sandbox **no es un servicio de likes ni está cableado en la aplicación**: es un
doble local que habla el protocolo documentado, para probar el transporte sobre un
socket real (`127.0.0.1`) sin host, clave ni cuenta externos.

---

## 4. El contrato de egreso (qué debe ofrecer un servicio legítimo)

Esto es el resultado más reutilizable de la misión: la especificación concreta
que un proveedor autorizado tendría que cumplir para que LIKES 999 se conecte.

| Campo | ¿Obligatorio? | Definición |
|---|---|---|
| `base_url` | Sí | Origen HTTPS. **Sin valor por defecto**: sin él el transporte queda inerte |
| `api_key` | Sí | Credencial por operador, obtenida legítimamente. Cabecera `x-api-key`. Nunca en el APK ni en el repo |
| `read_path` | Sí | `GET` que devuelve el contador. Query `uid`,`region`. Cuerpo `{"likes": <int>}`. **Debe leer por una fuente independiente** del camino de envío |
| `dispatch_path` | Sí | `POST` que aplica likes. Cabeceras `x-api-key`, `x-operation-id`. Cuerpo `{"uid","region","amount"}`. Éxito: `{"success": true, "request_id": <str>, "likes_enviados": <int>}` |
| `regions` | Sí | Códigos de región **soportados explícitamente**. El silencio no es cobertura: BR, SAC, US y NA deben declararse uno a uno |
| `authorization_reference` | Sí | Cláusula, ticket o URL que pruebe que el operador puede integrar el servicio. Sin esto, `dispatch_allowed` es *fail-closed* |
| `operation_id_honoured` | Recomendado | Si es `true`, el servicio deduplica por `x-operation-id` |

**Criterios de verificación (los aplica el verificador):**

1. `transport_configured` — URL, clave y rutas presentes.
2. `region_declared` — la región pedida está declarada por el servicio.
3. `read_counter` — la lectura independiente devuelve un entero.
4. `independent_reads_declared` — el transporte declara lectura independiente.
5. `dispatch_accepted` — el envío se acepta y trae `request_id`.
6. `counter_increased` — **el contador sube en la lectura independiente** (la única prueba de entrega).
7. `duplicate_not_reapplied` — con el mismo `operation_id`, el contador no vuelve a subir.

---

## 5. Pruebas ejecutadas y evidencia

- **Suite completa del backend: 1105 passed** (antes 1086; +19 nuevos).
- **Tests de conformidad: 19/19 verdes** en `tests/test_m45_conformance.py`,
  incluyendo integración **real por socket** del `HttpJsonTransport` contra el
  sandbox local, y los casos adversarios: 401, 429→`cuota_excedida`,
  503→`proveedor_error`, *timeout*, 200 con cuerpo de error, y contador que no
  sube.
- **Gate de bandit: OK** (0 medio/alto; sin hallazgos bajos nuevos). Se
  *eliminaron* dos hallazgos en lugar de justificarlos: el `assert` del sandbox
  pasó a `RuntimeError`, y el literal del demo M44 se sustituyó por un valor
  neutro con clave no sensible (`trace`), conservando la demostración de
  redacción (`'trace': '<redactado>'`).
- **Empaquetado Termux reconstruido** (`scripts/build-termux-package.py` incluye
  ahora `conformance.py`); `test_m18_termux_kit` y `test_m19_bandit_gate` verdes.
- **Smoke: OK**.
- **CLI con salvaguarda**: sin `--i-have-authorization` rechaza con código 2 y no
  realiza ningún envío; contra el sandbox local emite informe `6/6` con
  `antes=1000 despues=1050`.

**Invariantes comprobadas al cierre:**

```
dry_run: True | provider: simulated | registrados: ['simulated']
```

---

## 6. Cobertura LATAM

La misión **no declara** compatibilidad regional de ningún proveedor. El contrato
exige que cada servicio **declare** sus regiones, y el verificador falla si la
región pedida no está declarada. Esto impide el error clásico de asumir que lo
que funciona en Brasil (BR) funciona en Colombia o en todo LATAM: SAC, US y NA
se comprueban por separado, y ninguno se da por cubierto sin declaración.

---

## 7. Limitaciones y riesgos

1. **Sin salida real habilitada.** No hay proveedor autorizado; `dry_run=True` y
   `provider=simulated` permanecen. No se finge ninguna entrega.
2. **La autorización es el cuello de botella, no el código.** El contrato está
   listo; falta un servicio legítimo.
3. **El sandbox es un doble, no un servicio.** Prueba que el transporte habla el
   protocolo; no prueba que exista un proveedor real que lo cumpla.
4. **`x-operation-id` es una recomendación, no una garantía** del servicio: solo
   elimina la ventana de doble envío si el servicio la honra.
5. **Riesgo de dependencia de terceros:** cualquier integración futura debe
   revisar licencia, tratamiento de credenciales y autorización antes de
   considerarse (ya señalado en `PROVIDER-AUTHORIZATION.md`).

---

## 8. Próximo paso mínimo y concreto

**Obtener un servicio que cumpla el contrato y verificarlo.** No requiere código
nuevo, solo ejecutar el verificador contra un servicio autorizado:

```bash
python backend/scripts/m45_conformance_check.py \
  --base-url https://<servicio> --api-key "$LIKES999_PROVIDER_API_KEY" \
  --read-path /v1/counter --dispatch-path /v1/like --regions BR \
  --uid <UID_AUTORIZADO> --amount 1 --i-have-authorization
```

- Si devuelve `6/6`, se configura `LIKES999_PROVIDER=native` con las credenciales
  del servicio (solo en el backend) y se hace **una** prueba consentida
  antes/después.
- Si devuelve cualquier fallo, el informe indica exactamente qué campo del
  contrato incumple el servicio.

Vía alternativa legítima, si se quiere evitar a terceros: obtener el
*prior written consent* de Garena, o desplegar un servicio propio que aplique
likes por vías permitidas. En ambos casos, el contrato y el verificador ya están
listos para comprobarlo.

---

## 9. Archivos producidos (SHA-256)

| Archivo | SHA-256 |
|---|---|
| `backend/app/providers/conformance.py` | `018221aaf648b80dfba2c5cf6107515bf6ef05d8c6f98fe1a9d228a29a4c5717` |
| `backend/app/providers/conformance_sandbox.py` | `e3f30d870fdb5c6ad475dd75ba0e0024f0be94d259db41a100703d36963ba1fc` |
| `backend/app/providers/native.py` | `b2079c10a771e64f2114f29aa17aa01fb39b6ac1da1facebed02837599768f82` |
| `backend/app/providers/__init__.py` | `af3123226a5199c74c19163ea4b3141f6bc0eb6bbbf0a90a929f046385ecf2f4` |
| `backend/tests/test_m45_conformance.py` | `579b6a5b5f1369c31a79462215669009c3cae658e83469bbe3c13dd8ab6c06b6` |
| `backend/scripts/m45_conformance_check.py` | `803939578f8b2c8f2b166fb148353484d00d3619e5ac3bcf56a540afd7909b15` |
| `backend/scripts/m44_native_demo.py` | `f23a9a4097fc9985b6c0dbf0b7453bf256c99ea622fcb437fdb6863e507dcada` |
| `scripts/build-termux-package.py` | `24dba0ab60b36a98a7595cdedc90687cf831ecb3032ff8fd77f540a7c5d72e4c` |

> Los hashes se calculan con `sha256sum` sobre el árbol de trabajo; un cambio
> posterior de contenido los invalida.

---

## 10. Qué se comprobó / qué queda pendiente

**Comprobado**

- No existe interfaz oficial de Garena (DNS NXDOMAIN; ToS). Evidencia en §2.
- El contrato de egreso es ejecutable y verificable; el transporte real habla el
  protocolo sobre un socket local.
- La regla "sin subida del contador no hay entrega" está codificada y probada.
- Suite 1105 verde, gate de bandit OK, smoke OK, invariantes de dry-run intactas.

**Pendiente**

- Un servicio legítimo que cumpla el contrato (no depende de este repositorio).
- Cuando exista: ejecutar el verificador, configurar el proveedor nativo y hacer
  una prueba consentida antes/después.
