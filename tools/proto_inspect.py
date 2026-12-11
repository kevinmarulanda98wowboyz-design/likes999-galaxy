"""Lista mensajes y campos de un módulo *_pb2.py compilado (sin root, sin ejecutar la app).

Uso:
    python tools/proto_inspect.py ruta/FreeFire_pb2.py --grep mail
    python tools/proto_inspect.py ruta/main_pb2.py --grep mission

Sirve para descubrir el mensaje/campos de endpoints como GetMailList o Claim
reutilizando protos públicos (0xMe, iamnilechakraborty, kaifcodec, etc.).
"""

import argparse
import importlib.util


def _load(path):
    spec = importlib.util.spec_from_file_location("pbmod", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"no se pudo cargar {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _walk(message, grep, prefix=""):
    name = prefix + message.name
    if not grep or grep.lower() in name.lower():
        print(f"\nmessage {name}")
        for field in message.fields:
            print(f"  {field.number}: {field.name} ({field.type})")
    for nested in message.nested_types:
        _walk(nested, grep, name + ".")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    parser.add_argument("--grep", default="")
    args = parser.parse_args()
    descriptor = _load(args.path).DESCRIPTOR
    for message in descriptor.message_types_by_name.values():
        _walk(message, args.grep)


if __name__ == "__main__":
    main()
