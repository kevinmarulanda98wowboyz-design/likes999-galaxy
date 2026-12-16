"""Genera el par VAPID para Web Push.

Uso recomendado, sin imprimir la clave privada en la terminal:

    python backend/scripts/generate_vapid_keys.py > /tmp/vapid.env
    cat /tmp/vapid.env >> .vps/.env
    rm /tmp/vapid.env

La privada sale en base64 de una sola línea para que quepa en un archivo
``.env``; la pública sale en base64url sin relleno, que es lo que espera
``PushManager.subscribe``.
"""

from __future__ import annotations

import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def main() -> None:
    private_key = ec.generate_private_key(ec.SECP256R1())
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_raw = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    private_b64 = base64.b64encode(private_pem).decode("ascii")
    public_b64 = base64.urlsafe_b64encode(public_raw).decode("ascii").rstrip("=")
    print(f"LIKES999_VAPID_PRIVATE_KEY={private_b64}")
    print(f"LIKES999_VAPID_PUBLIC_KEY={public_b64}")
    print("LIKES999_VAPID_SUBJECT=mailto:soporte@griid.online")


if __name__ == "__main__":
    main()
