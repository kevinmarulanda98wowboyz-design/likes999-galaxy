Generador de invitados Garena por API (Termux)
=============================================

Requisitos:
- Python 3 en Termux (solo usa librería estándar).
- Variable de entorno GARENA_CLIENT_SECRET exportada antes de ejecutar.
- Región obligatoria (--region, por ejemplo SAC).

Uso básico (1 invitado con pausa):
  export GARENA_CLIENT_SECRET="tu_secreto"
  bash packaging/termux/guestgen/run.sh --region SAC --cantidad 1 --out lote01.csv

Verificar archivo generado y permisos (0600):
  python tools/guest_provision.py --check --out lote01.csv

Importar luego en el VPS:
  1. Copiar lote01.csv con chmod 600 al VPS.
  2. Importar con tools/import_guests.py (--cooldown-horas 0).
  3. Borrar lote01.csv en Termux y en el VPS tras importar.
