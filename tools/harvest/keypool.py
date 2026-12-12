#!/usr/bin/env python3
"""CLI del KeyPool de credenciales públicas (``~/.ff_keys.json``).

Uso:
    python3 tools/harvest/keypool.py summary
    python3 tools/harvest/keypool.py put --provider likesffx --kind anon_key --value ...
    python3 tools/harvest/keypool.py get --provider likesffx --kind anon_key
    python3 tools/harvest/keypool.py import-report drafts/harvest/sitio.json --provider likesffx

``get`` enmascara el valor salvo que se pase ``--reveal`` de forma explícita.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.wire.keypool import KeyPool, KeyPoolError, mask  # noqa: E402


def _pool(path: str) -> KeyPool:
    return KeyPool(path or None)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", default="", help="Ruta del pool (por defecto ~/.ff_keys.json)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("summary", help="Resumen enmascarado")
    sub.add_parser("path", help="Ruta y permisos del pool")

    put = sub.add_parser("put", help="Añade una clave")
    put.add_argument("--provider", required=True)
    put.add_argument("--kind", required=True)
    put.add_argument("--value", default="")
    put.add_argument("--value-file", default="")
    put.add_argument("--source", default="")

    add = sub.add_parser("add", help="Alias corto de put para claves públicas")
    add.add_argument("provider")
    add.add_argument("value")
    add.add_argument("--kind", default="anon_key")
    add.add_argument("--source", default="")

    get = sub.add_parser("get", help="Lee una clave (enmascarada por defecto)")
    get.add_argument("--provider", required=True)
    get.add_argument("--kind", required=True)
    get.add_argument("--reveal", action="store_true")

    acquire = sub.add_parser("acquire", help="Rota y marca una clave")
    acquire.add_argument("--provider", required=True)
    acquire.add_argument("--kind", required=True)
    acquire.add_argument("--reveal", action="store_true")

    imp = sub.add_parser("import-report", help="Importa un reporte de bundle.py")
    imp.add_argument("report")
    imp.add_argument("--provider", default="")

    delete = sub.add_parser("delete", help="Borra claves de un proveedor y tipo")
    delete.add_argument("--provider", required=True)
    delete.add_argument("--kind", required=True)

    args = parser.parse_args(argv)
    try:
        pool = _pool(args.path)
    except KeyPoolError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2

    if args.command == "summary":
        print(json.dumps(pool.summary(), ensure_ascii=False, indent=2))
        return 0
    if args.command == "path":
        print(json.dumps({"path": str(pool.path), "permissions": pool.permissions()}))
        return 0
    if args.command == "put":
        value = args.value
        if args.value_file:
            value = Path(args.value_file).read_text(encoding="utf-8").strip()
        record = pool.put(args.provider, args.kind, value, source=args.source)
        print(json.dumps(record.masked(), ensure_ascii=False))
        return 0
    if args.command == "add":
        record = pool.put(args.provider, args.kind, args.value, source=args.source)
        print(json.dumps(record.masked(), ensure_ascii=False))
        return 0
    if args.command == "get":
        value = pool.get(args.provider, args.kind)
        print(value if args.reveal else mask(value))
        return 0 if value else 1
    if args.command == "acquire":
        value = pool.acquire(args.provider, args.kind)
        print(value if args.reveal else mask(value))
        return 0 if value else 1
    if args.command == "delete":
        print(json.dumps({"removed": pool.delete(args.provider, args.kind)}))
        return 0
    if args.command == "import-report":
        report = json.loads(Path(args.report).read_text(encoding="utf-8"))
        provider = args.provider or str(report.get("provider") or "")
        if provider:
            report = {**report, "provider": provider}
        from tools.harvest.bundle import import_to_keypool

        print(json.dumps(import_to_keypool(report, pool), ensure_ascii=False))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
