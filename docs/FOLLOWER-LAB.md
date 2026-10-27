# FOLLOWER LAB — Registro de seguidores voluntarios

Módulo: `backend/app/followers.py` · Modelos: `backend/app/db.py`
Pruebas: `backend/tests/test_followers.py` (22) + escenarios 18 en
`test_acceptance_scenarios.py`

---

## Qué hace

Registra participantes que **dan su consentimiento explícito** para que se les
observe el contador de likes. No envía nada. No pide nada más que el UID.

## Qué NO hace (por diseño)

- No pide contraseña, cookie, sesión ni código de acceso. Nunca.
- No guarda datos personales: no hay nombre real, correo, teléfono ni IP.
- No deduce una región. Si falta, es un error, no un valor por defecto.
- No confunde región **declarada** con región **verificada**.
- No devuelve registros borrados en ningún listado.

---

## Campos

| Campo | Tipo | Origen | Nota |
|---|---|---|---|
| `id` | int | interno | — |
| `uid` | str | participante | Único identificador. Público en el juego |
| `declared_region` | str | participante | De la lista permitida |
| `verified_region` | str | fuente autorizada | Vacío hasta que se confirme. Nunca se infiere |
| `nickname` | str | participante | Opcional |
| `validation_state` | str | sistema | `pendiente`/`validado`/`invalido`/`no_encontrado` |
| `state` | str | sistema | `active`/`paused`/`deleted` |
| `consent_given` | bool | participante | Sin valor por defecto |
| `consent_at` | datetime | sistema | Cuándo se dio |
| `last_likes` | int | **observación** | Nunca un valor declarado por un proveedor |
| `last_likes_source` | str | observación | Procedencia obligatoria |
| `last_observed_at` | datetime | observación | — |

Cada cambio relevante se añade a `follower_events` (append-only).

---

## Consentimiento

### Otorgar

`POST /api/followers` con `consent: true` (booleano literal).

- `consent: false` → `400 consentimiento_requerido`
- `consent: "yes"` → `400 consentimiento_requerido` (una cadena no es
  consentimiento; solo un booleano `true` lo es)
- `consent` ausente → `400 consentimiento_requerido`

No hay valor por defecto. Un cliente que olvide el campo recibe un error, no un
registro accidental.

### Retirar

`DELETE /api/followers/{id}`:

1. Se añade un evento `consentimiento_retirado` (auditable).
2. Se borran: `nickname`, `verified_region`, `last_likes`, `last_likes_source`,
   `last_observed_at`, `consent_at`, `consent_reference`.
3. `consent_given = false`, `state = "deleted"`.
4. El registro desaparece de todos los listados y `GET` devuelve `404`.

La fila se conserva en estado `deleted` por dos razones: la retirada queda
auditada, y el UID puede volver a registrarse más adelante si la persona quiere.
Un registro eliminado no puede reactivarse (`400 seguidor_eliminado`).

---

## Deduplicación

Clave: `(uid, declared_region)`, ignorando registros `deleted`.

- Mismo UID + misma región → `409 seguidor_duplicado`
- Mismo UID + región distinta → permitido (un jugador puede cambiar de servidor)
- Tras retirada → el UID puede registrarse de nuevo

---

## Paginación y filtros

`GET /api/followers?page=1&page_size=25&state=active&region=BR&uid=1234`

- `page_size` máximo **100**, impuesto en el servidor independientemente de lo
  que pida el cliente (`min(100, lo_pedido)`).
- Filtros: `state`, `region`, `uid` (coincidencia parcial).
- Orden: `id DESC`.
- Respuesta: `{items, total, page, page_size, pages}`.

---

## Consultas parametrizadas

Todo el acceso usa el ORM de SQLAlchemy con parámetros vinculados. No hay
concatenación de SQL en ninguna parte del módulo. El filtro `uid` usa
`.like(f"%{valor}%")`, que SQLAlchemy parametriza; el valor nunca se interpola
en la cadena.

---

## Errores

| Código | HTTP | Cuándo |
|---|---|---|
| `consentimiento_requerido` | 400 | Falta consentimiento explícito |
| `uid_requerido` / `uid_invalido` / `uid_longitud_invalida` | 400 | UID mal formado |
| `region_requerida` / `region_invalida` / `region_no_soportada` | 400 | Región ausente o fuera de la lista |
| `seguidor_duplicado` | 409 | Ya existe activo con ese UID y región |
| `estado_invalido` | 400 | Estado no reconocido |
| `seguidor_eliminado` | 400 | Se intentó reactivar un registro borrado |
| `fuente_requerida` | 400 | Observación sin procedencia |
| `contador_invalido` | 400 | Contador negativo o no entero |

Ningún error de entrada bloquea la aplicación: todos son respuestas 4xx con un
código estructurado.

---

## Cómo probarlo

```bash
cd backend
../.venv/bin/python -m pytest tests/test_followers.py -v -p no:warnings
```

Y de extremo a extremo, con el servidor levantado:

```bash
# registrar (requiere clave operator)
curl -s -X POST http://127.0.0.1:12000/api/followers \
  -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"uid":"123456789","region":"BR","consent":true}'

# listar
curl -s "http://127.0.0.1:12000/api/followers?page=1&page_size=10" -H "X-API-Key: $KEY"

# retirar consentimiento
curl -s -X DELETE http://127.0.0.1:12000/api/followers/1 -H "X-API-Key: $KEY"
```

---

## Pendiente

- `validation_state` existe pero ninguna fuente autorizada puede validar UIDs
  todavía; todos los registros quedan en `pendiente`. No se marca `validado` por
  optimismo.
- `verified_region` permanece vacío por la misma razón.
- No hay interfaz Android para el Follower Lab. La API está lista; la UI no.
