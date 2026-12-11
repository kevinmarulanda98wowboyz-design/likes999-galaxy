"""Promueve una carpeta de evidencia verificando archivos y hashes SHA-256."""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

REQ = ("request.curl", "response.txt", "meta.yaml")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--surface", required=True)
    parser.add_argument("--dir", required=True)
    args = parser.parse_args()

    ev_dir = Path(args.dir)
    missing = [name for name in REQ if not (ev_dir / name).is_file()]
    if missing:
        sys.exit(f"faltan: {\x27, \x27.join(missing)}")

    for name in REQ:
        digest = hashlib.sha256((ev_dir / name).read_bytes()).hexdigest()
        print(f"{name}: {digest[:16]}")
    print(f"enlaza estas rutas en la superficie {args.surface} y marca observado")


if __name__ == "__main__":
    main()
