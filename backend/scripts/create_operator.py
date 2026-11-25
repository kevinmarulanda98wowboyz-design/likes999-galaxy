#!/usr/bin/env python3
"""Create a human GRIID administrative operator.

This is the explicit bootstrap path for the first owner. It never writes the
plaintext password to the database or to a project file. Use
``--generate-password`` for a one-time random credential, or pass the password
through stdin to avoid it appearing in the process list.

Examples (run from ``backend/``)::

    python scripts/create_operator.py --username owner --email owner@griid.online \
        --role owner --generate-password

    printf '%s\n' "$PASSWORD" | python scripts/create_operator.py \
        --username editor --role editor --password-stdin
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from pathlib import Path

# Make ``app`` importable when this file is executed directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import operators  # noqa: E402
from app import db  # noqa: E402


def _read_password(args: argparse.Namespace) -> tuple[str, bool]:
    if args.generate_password:
        return secrets.token_urlsafe(32), True
    if args.password_stdin:
        value = sys.stdin.readline().rstrip("\n")
        if not value:
            raise SystemExit("No se recibió contraseña por stdin.")
        return value, False
    raise SystemExit(
        "Usa --generate-password o --password-stdin. No se acepta una contraseña "
        "en la línea de comandos."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Crea un operador administrativo GRIID.")
    parser.add_argument("--username", required=True)
    parser.add_argument("--email", default="")
    parser.add_argument("--display-name", default="")
    parser.add_argument(
        "--role",
        default=operators.ROLE_EDITOR,
        choices=sorted(operators.ROLES),
    )
    parser.add_argument("--generate-password", action="store_true")
    parser.add_argument("--password-stdin", action="store_true")
    parser.add_argument(
        "--must-change-password",
        action="store_true",
        default=False,
        help="Marca la cuenta para cambiar la contraseña en el próximo acceso.",
    )
    args = parser.parse_args()

    password, generated = _read_password(args)
    operators.ensure_schema(db._engine)
    session = db.SessionLocal()
    try:
        operator = operators.create_operator(
            session,
            username=args.username,
            email=args.email,
            password=password,
            role=args.role,
            display_name=args.display_name,
            must_change_password=args.must_change_password,
        )
        print("OPERADOR CREADO")
        print(f"id={operator.id}")
        print(f"username={operator.username}")
        print(f"email={operator.email or '(sin correo)'}")
        print(f"role={operator.role}")
        print(f"active={operator.active}")
        if generated:
            print(f"password={password}")
            print("Guarda esta contraseña ahora: no se ha almacenado en texto plano.")
        else:
            print("password=(recibida por stdin; no se imprime)")
    except operators.OperatorError as exc:
        print(f"ERROR: {exc.code}: {exc.message}", file=sys.stderr)
        return 2
    finally:
        session.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
