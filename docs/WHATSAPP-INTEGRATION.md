> ACTUALIZAR: el bot ya traduce a despacho real cuando hay contrato observado.

# Integración con WhatsApp: comando `/like UID`

Diseño de la interfaz de chat para LIKES 999. El bot **no envía likes**: traduce
un comando en un *plan* transparente y, solo cuando exista un proveedor
autorizado, llegará a enviar. Hoy no existe, así que todo termina en
`PLANIFICADA`.

> **Por qué existe esta forma.** El bot observado "LEGACYC7 Bot" usa
> exactamente `/like UID` (ver `docs/LEGACYC7-RESEARCH.md` §8). Se toma como
> referencia de *forma*, no como integración: no hay autorización ni endpoints.

---

## 1. Comandos

| Comando | Efecto |
|---|---|
| `/like <UID>` | Consulta el perfil (solo lectura) y prepara la solicitud. |
| `/like <UID> <REGION>` | Igual, con la región fijada explícitamente. |
| `/help`, `/ayuda`, `/start` | Ayuda. |
| Cualquier otro texto | `Comando no reconocido`. |

Reglas de análisis (implementadas en `backend/app/whatsapp.py`):

- El comando no distingue mayúsculas (`/LIKE` vale).
- El UID debe ser numérico; se normalizan los ceros a la izquierda para que la
  deduplicación sea estable.
- La región, si se da, se normaliza a mayúsculas y se valida contra la
  allowlist.
- **Nunca** se acepta una contraseña ni ningún otro argumento.
- Un mensaje de más de 120 caracteres se rechaza: no es un comando.

---

## 2. Detección de región: solo con evidencia suficiente

El bot **nunca inventa** una región. El orden es:

1. Si el operador escribió una región, se usa esa (`region_status: seleccionada`).
2. Si no, se consulta el resolutor de solo lectura:
   - `resuelta` → se usa la región que devuelve.
   - `ambigua` → `region: null` y se listan las candidatas; **se pide al
     operador que elija**.
   - `indeterminada` / `no_encontrado` / `uid_invalido` → `region: null`; se
     explica el motivo.

Motivo de fondo: `BR`, `SAC`, `US` y `NA` comparten clúster, así que un sondeo
no puede elegir uno. Ver `docs/REGION-DETECTION.md`.

Ejemplo de respuesta ambigua:

```
LIKES 999
UID: 100000001
Region: desconocida
Candidatas: BR, SAC, US, NA
Indica la region: /like 100000001 BR
Estado: PLANIFICADA (no enviada).
Envio real desactivado: no existe proveedor autorizado. No se enviara ningun like.
Nada fue enviado ni cobrado.
```

---

## 3. Límites diarios y cuota

El bot **reutiliza** los límites del backend; no inventa un contador propio.

| Límite | Variable | Alcance |
|---|---|---|
| Máximo por UID en 24 h | `LIKES999_MAX_PER_UID_PER_DAY` (5) | Un UID no puede pedir sin fin. |
| Cooldown por UID+región | `LIKES999_DEDUP_COOLDOWN_SECONDS` (900) | Evita ráfagas del mismo UID. |
| Máximo por IP en 1 h | `LIKES999_MAX_PER_IP_PER_HOUR` (30) | Aplica por IP del bot. |
| Máximo global en 1 h | `LIKES999_MAX_GLOBAL_PER_HOUR` (200) | Backstop antiabuso. |

La cuota que muestra el bot sale de contar las solicitudes aceptadas del UID en
las últimas 24 h, no de un número que el bot guarde aparte. Así lo que dice y lo
que aplica son lo mismo.

---

## 4. Deduplicación

Dos capas, ya existentes en el backend:

1. **Cooldown** por `(UID, región)`: la misma combinación dentro de la ventana se
   rechaza con `duplicado_en_espera`.
2. **Idempotencia** por `idempotency_key`: el adaptador del bot debe enviar una
   clave estable derivada del mensaje (por ejemplo
   `sha256(chat_id + message_id)`) para que un reintento del transporte no cree
   una segunda solicitud.

El bot nunca reintenta "a ciegas": si recibe un error de red, muestra el error y
deja que el usuario repita.

---

## 5. Estados transparentes

El bot usa el mismo vocabulario que la app y la API. Ninguno implica una entrega
no medida.

| Estado mostrado | Significa | ¿Entrega confirmada? |
|---|---|---|
| `PLANIFICADA` | Se entendió el comando; **no** se envió nada. | No |
| `RECHAZADA` | Validación, límite o duplicado. Se explica cuál. | No |
| `SIMULADO` | Se ejecutó en modo prueba. | No |
| `ENVIADO AL PROVEEDOR (sin verificar)` | Un proveedor aceptó la operación. | No |
| `NO CONFIRMADO` | El proveedor dijo éxito pero el contador no cambió. | No |
| `CONFIRMADO` | El contador subió y se midió. | **Sí, con evidencia** |

Regla fija: el bot **solo** dice `CONFIRMADO` cuando existen `likes_before` y
`likes_after` medidos y `after > before`. Es la misma condición que
`LikeRequest.is_confirmed`.

---

## 6. Contrato del adaptador

El módulo `backend/app/whatsapp.py` es puro (sin red, sin base de datos). El
adaptador del bot (futuro) hará:

```
mensaje entrante
   -> parse_command(mensaje)          # app.whatsapp
   -> plan_command(parsed, resolver=active_resolver(), send_enabled=False)
   -> render_reply(plan, available=cuota)   # texto a publicar
   -> [SOLO si send_enabled] submit_request(...)
```

Mientras `send_enabled` sea `False`, el adaptador no puede llamar a
`submit_request` en modo real: el backend lo rechazaría igualmente con
`proveedor_no_autorizado`. El bot no es una vía para saltarse la puerta.

### 6.1 Endpoint de simulación

Para desarrollar el bot sin teléfono:

```bash
curl -s -X POST http://127.0.0.1:8000/api/whatsapp/simulate \
  -H "X-API-Key: <clave-viewer>" -H "Content-Type: application/json" \
  -d '{"message":"/like 123456789 BR"}' | python3 -m json.tool
```

Devuelve `reply` (lo que el bot publicaría) más los campos de decisión
(`action`, `uid`, `region`, `region_status`, `would_dispatch`). **No** crea
filas ni envía nada. `would_dispatch` es siempre `false` hoy.

### 6.2 Requisitos de seguridad del adaptador

- La sesión de WhatsApp del bot es una credencial: se guarda fuera del
  repositorio, nunca en el APK ni en el código.
- El bot solo debe atender a miembros autorizados del grupo. El filtro de
  membresía es del adaptador, no de este módulo.
- Nada de contraseñas de jugador, ni en el comando ni en la conversación.
- Las claves de proveedor viven en el backend, jamás en el adaptador.

---

## 7. Qué queda pendiente

1. El adaptador real de WhatsApp (biblioteca, sesión, despliegue) **no** está
   implementado: solo su lógica de decisión, probada.
2. La cuota mostrada depende de un contador por UID que hoy se calcula desde las
   solicitudes aceptadas; con un proveedor real habría que decidir si la cuota
   la impone el proveedor o nosotros (hoy: nosotros).
3. El envío real sigue bloqueado. Este diseño no lo desbloquea.
