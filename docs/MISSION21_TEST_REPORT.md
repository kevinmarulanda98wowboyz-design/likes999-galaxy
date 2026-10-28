# MISIÓN 21 — Informe de pruebas

Entorno: contenedor de desarrollo, Python 3.13, SQLAlchemy 2.1.6, SQLite 3.46.1.
Sin red, sin remotos, sin despliegue. Envío real de likes: **desactivado**.

Toda la evidencia de abajo se obtuvo ejecutando los comandos tal cual se indican.

---

## 1. Suite completa

```
cd backend
../.venv/bin/python -m pytest
```

Resultado:

```
837 passed, 1 warning in 107.32s (0:01:47)
```

* Base al terminar M20: **820**.
* Añadidos en M21: **17** (`tests/test_m21_hardening.py`).
* Regresiones: **ninguna**.

El único *warning* es de Starlette sobre el uso de `httpx` en `TestClient`; es
preexistente y ajeno a M21.

## 2. Tests nuevos de M21

```
../.venv/bin/python -m pytest tests/test_m21_hardening.py -v
```

```
17 passed, 1 warning in 3.36s
```

Cobertura por hallazgo:

| Hallazgo | Tests |
| --- | --- |
| F-M21-1 límite compartido/persistente | `test_budget_is_shared_with_another_process`, `test_budget_survives_a_restart`, `test_retry_after_is_within_the_window`, `test_zero_limit_disables_the_cap` |
| F-M21-2 revocación compartida/persistente | `test_revocation_is_shared_with_another_process`, `test_revocation_survives_a_restart`, `test_revocation_does_not_affect_other_tokens`, `test_logout_through_the_http_api_stays_revoked` |
| F-M21-3 atomicidad | `test_concurrent_increments_never_exceed_the_limit` |
| F-M21-4 HSTS | `test_absent_by_default`, `test_not_sent_over_plain_http`, `test_sent_over_https_when_enabled`, `test_includes_subdomains_only_when_asked`, `test_production_rejects_hsts_without_secure_cookies` |
| F-M21-5 cookie de logout | `test_delete_cookie_matches_set_attributes` |
| F-M21-6 reset seguro | `test_in_process_reset_does_not_write_to_the_database` |
| Guarda dry-run | `test_submission_is_dry_run` |

### 2.1 Las dos pruebas entre procesos

Dos hallazgos son *sobre* compartir estado entre procesos, así que no se prueban
con mocks: se lanza un **intérprete hijo real** (`subprocess`) contra el mismo
archivo de base de datos. Un diccionario en memoria no puede pasarlas.

* `test_budget_is_shared_with_another_process`: el hijo gasta el presupuesto
  entero; el padre queda bloqueado.
* `test_revocation_is_shared_with_another_process`: el hijo revoca el token; el
  padre, tras limpiar solo su respaldo en memoria, ya no lo valida.

### 2.2 La prueba de concurrencia

`test_concurrent_increments_never_exceed_the_limit`: 24 hilos contra un bucket con
límite 5. Resultado exigido: **exactamente 5** aprobados. Verifica que el UPSERT
es atómico y que no hay ventana leer-comparar-escribir.

## 3. La base de datos real no se toca

Se comprobó que la suite no modifica `backend/likes999.db`:

```
# antes
caf03e92211f87af2d5eeb46e19eac31  likes999.db
# después de la suite completa
caf03e92211f87af2d5eeb46e19eac31  likes999.db
```

Mismo MD5. El estado compartido de los tests se limpia en la fixture `temp_db`,
después de reapuntar el motor al archivo temporal, nunca antes.

## 4. Puerta de seguridad (bandit)

```
../.venv/bin/python scripts/bandit_gate.py
```

```
OK: sin hallazgos medio/alto; los bajos son los conocidos y justificados.
rc=0
```

Hallazgos LOW en `app/`: **1** (`B311`, generador pseudoaleatorio en el proveedor
simulado; es el mismo de misiones anteriores y no toca material criptográfico).
M21 no añadió ningún hallazgo: un `try/except/pass` inicial (`B110`) en
`shared_state.py` se reescribió para registrar en lugar de silenciar.

## 5. Verificaciones de misiones anteriores (no deben romperse)

```
../.venv/bin/python scripts/verify_m13_privacy.py   → RESULTADO: OK
../.venv/bin/python scripts/verify_m14_purge.py     → RESULTADO: OK
```

Ambas terminan en `RESULTADO: OK` (código de salida 0).

## 6. Arranque real del backend

```
LIKES999_DATABASE_URL="sqlite:///<tmp>/boot.db" ../.venv/bin/python -c "..."
```

```
health 200 True      # dry_run = True
portal 200
```

La aplicación arranca, crea las tablas nuevas y responde. `dry_run` sigue siendo
`True`: no se envía ningún like.

## 7. Paquete Termux

`scripts/build-termux-package.py` se reconstruyó con `app/shared_state.py` en la
lista de módulos (lo importa `ratelimit.py`). Los tests M17/M18 que extraen el
paquete y lo arrancan en un proceso aparte pasan, incluido
`test_extracted_package_serves_public_only`, que fue el que detectó la falta del
módulo.

---

## 8. Cómo reproducir todo

```bash
cd backend
../.venv/bin/python -m pytest                          # 837 passed
../.venv/bin/python scripts/bandit_gate.py             # rc=0
../.venv/bin/python scripts/verify_m13_privacy.py      # RESULTADO: OK
../.venv/bin/python scripts/verify_m14_purge.py        # RESULTADO: OK
cd .. && .venv/bin/python scripts/build-termux-package.py
```

## 9. Lo que NO se ha probado

* Despliegue con `--workers > 1` real. El comportamiento está cubierto con
  procesos hijos que comparten la base, que es el mismo mecanismo, pero no se ha
  levantado uvicorn multiproceso.
* PostgreSQL. No hay driver instalado; la compatibilidad del UPSERT está
  razonada, no medida.
* HSTS contra un navegador real sobre HTTPS. Se comprueba la cabecera en la
  respuesta, que es lo que el backend controla.
