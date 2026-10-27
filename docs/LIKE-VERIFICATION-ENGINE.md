# LIKE VERIFICATION ENGINE — Verificación honesta

Lógica pura: `backend/app/verification.py`
Persistencia: `backend/app/verification_service.py`
Pruebas: `backend/tests/test_verification.py` (16) + escenarios 4, 5, 11, 12, 13
en `test_acceptance_scenarios.py`

---

## El problema que resuelve

Un proveedor puede responder `HTTP 200` con `{"success": true}` y no haber
entregado nada. Puede incluso devolver `likes_before`, `likes_added` y
`likes_after` calculados por él mismo — y entonces el "aumento" es aritmética,
no medición.

Este motor recibe **observaciones** del contador, con su procedencia, y emite un
veredicto que solo afirma lo que puede sostenerse.

## La regla que lo gobierna todo

> Solo una lectura que **no** venga del canal que envió los likes puede
> confirmar una entrega. Y hacen falta dos: una antes y una después.

---

## Procedencia de una observación

```python
class ObservationSource(str, Enum):
    PROFILE_READ       # consulta de perfil de solo lectura  -> INDEPENDIENTE
    PROVIDER_DISPATCH  # lo dice el proveedor que envio       -> NO independiente
    MANUAL             # lo anoto una persona                 -> INDEPENDIENTE
    SIMULATED          # simulacion                           -> NO independiente

INDEPENDENT_SOURCES = frozenset({PROFILE_READ, MANUAL})
```

Un valor de `PROVIDER_DISPATCH` se **guarda** (para auditoría) pero el motor
nunca lo deja confirmar. Como máximo produce `inconcluso`.

---

## Validez de una observación

| Estado | Cuándo |
|---|---|
| `valida` | Sin problemas |
| `obsoleta` | Más antigua que la ventana de frescura |
| `sospechosa` | Valor por encima del máximo plausible |
| `inconsistente` | Negativa o no entera |
| `parcial` | La fuente reportó una respuesta parcial |

Política explícita (`VerificationPolicy`):

| Parámetro | Valor por defecto |
|---|---|
| `max_baseline_age_seconds` | 3600 |
| `max_after_age_seconds` | 3600 |
| `max_plausible_jump` | 5000 |

---

## Veredictos

| Veredicto | `confirmed` | Significado |
|---|---|---|
| `confirmado` | **True** | Dos lecturas independientes, después > antes, sin banderas |
| `sin_cambio` | False | Las lecturas existen y no hay aumento |
| `descenso` | False | El contador bajó; un envío no lo explica |
| `inconcluso` | False | Hay aumento pero no puede atribuirse con evidencia suficiente |
| `no_verificable` | False | No hay lectura utilizable |

`inconcluso` es el veredicto clave: cubre el caso de un aumento observado con
una fuente no independiente, una lectura obsoleta o un salto implausible. El
sistema **ve** el aumento y aun así se niega a atribuirlo.

---

## Qué NO hace

- No atribuye un incremento a una solicitud concreta. Otros jugadores también
  dan likes. El motor informa del delta y lo dice.
- No acepta `likes_before + likes_added` del proveedor como verificación.
- No convierte un resultado desconocido en éxito.
- No inventa un endpoint de verificación. **Hoy no existe ninguna fuente
  pública autorizada** para consultar el contador (ver
  `docs/LATAM-PROVIDER-RESEARCH.md`), así que el motor funciona con
  observaciones aportadas y con el adaptador simulado.

---

## API

### Registrar una observación

`POST /api/verification/observations` (rol `operator`)

```json
{
  "uid": "123456789",
  "region": "BR",
  "likes": 1500,
  "source": "profile_read",
  "source_detail": "ffinfo.site (ejemplo, no autorizado)",
  "request_id": null,
  "partial": false
}
```

Rechaza:
- `source` desconocida → `400 fuente_desconocida`
- duplicado exacto (mismo uid+source+valor en 30 s) → `409 observacion_duplicada`
- valor negativo → `400 contador_invalido`
- sin fuente → `400 fuente_requerida`

### Evaluar

`POST /api/verification/evaluate` (rol `viewer`)

```json
{"uid": "123456789", "before_id": 1, "after_id": 2}
```

Devuelve `{verdict, confirmed, delta, before, after, reasons}`.

### Historial y política

- `GET /api/verification/observations?uid=...&limit=50`
- `GET /api/verification/policy`

---

## Ejemplo real del motor

Dos lecturas **del propio proveedor**, con un aumento aparente de 200:

```
antes   = 500  (provider_dispatch)
después = 700  (provider_dispatch)
```

Resultado:

```json
{
  "verdict": "inconcluso",
  "confirmed": false,
  "delta": 200,
  "reasons": ["La lectura posterior proviene del propio proveedor que envio; no es verificacion independiente.", ...]
}
```

Dos lecturas **independientes**, mismo aumento:

```
antes   = 1000  (profile_read, hace 120 s)
después = 1150  (profile_read)
```

Resultado:

```json
{"verdict": "confirmado", "confirmed": true, "delta": 150}
```

---

## Fuentes que faltan

El motor está construido y probado, pero **su entrada real no existe todavía**.
Falta un servicio autorizado que lea el contador de likes por UID. Candidato
identificado: `ffinfo.site` (ecosistema FFDEV) lee likes por UID, pero no es una
API pública documentada y no hay autorización. Ver
`docs/LATAM-PROVIDER-RESEARCH.md`, sección «Preguntas que deben resolverse».

**No se ha inventado un endpoint para rellenar este hueco.** Mientras falte, el
estado honesto de cualquier entrega es `no_verificable` o `inconcluso`.

---

## Cómo probarlo

```bash
cd backend
../.venv/bin/python -m pytest tests/test_verification.py -v -p no:warnings
```

El adaptador simulado permite ejercitar el flujo completo sin red. Los tests no
hacen ninguna llamada externa.
