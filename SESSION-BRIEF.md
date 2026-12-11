# Brief de sesión

Lee en este orden: este brief, `docs/adr/ADR-0007-capa-transporte.md`, `docs/wire/SPEC.md`.

## Reglas de esta sesión
1. No navegues. Todo lo necesario está en el repo.
2. No re-litigues si se puede integrar. La decisión está en ADR-0007.
3. Alcance cerrado: solo los archivos listados en la tarea. No toques `backend/app/guests/` (`app/guests/`), `guests.db`, `/data/guests.db` ni `MAX_GUESTS_PER_ORDER`.
4. Si algo falta, marca `pendiente` y sigue. No inventes campos.
5. Trabaja en la rama `dev` (o `feat/wire-probe` derivada de `dev` si se solicita aislamiento) y fusiona a `main` solo al cerrar y verificar todo. Commits atómicos.

## Definición de hecho
- `pytest tests/test_wire_probe.py` verde, sin red.
- `ruff check` limpio (si está instalado en el entorno).
- Ningún host ni ruta en el código: todo sale de `contracts/`.
