#!/usr/bin/env python3
"""Generate the secrets a deployment needs, without ever printing a plaintext one.

Two jobs, both offline (no network, no repository writes):

1. A PBKDF2 hash for ``LIKES999_ADMIN_PASSWORD_HASH``. The operator types the
   admin password at the prompt; only the hash is printed, in the exact
   ``pbkdf2_sha256$rounds$salt$hash`` format ``app.security.verify_password``
   expects. That hash is the only thing that goes into the Render Dashboard.

2. Ready-to-paste ``LIKES999_API_KEY_PEPPER`` / ``LIKES999_SESSION_SECRET``
   values, for the case where an operator prefers to supply their own instead of
   Render's ``generateValue``. Both are 256-bit, URL-safe.

The plaintext password is read with ``getpass`` (no echo) and is never written
to disk, to the shell history, or to stdout.

Usage:
    python backend/scripts/render_secrets.py            # hash + two random values
    python backend/scripts/render_secrets.py --hash-only
    python backend/scripts/render_secrets.py --random-only
"""

from __future__ import annotations

import argparse
import getpass
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.security import hash_password  # noqa: E402

#: Minimum the startup check enforces for the session secret.
MIN_SECRET_LENGTH = 32


def _random_token(nbytes: int = 32) -> str:
    """A URL-safe token with at least ``MIN_SECRET_LENGTH`` characters."""
    token = secrets.token_urlsafe(nbytes)
    while len(token) < MIN_SECRET_LENGTH:  # token_urlsafe(32) is always longer
        token = secrets.token_urlsafe(nbytes)
    return token


def _read_password(prompt: str, *, from_stdin: bool) -> str:
    """Read one password, from a TTY prompt or from stdin.

    ``--password-stdin`` exists so the script is usable from a pipeline or an
    automated test. It is still never echoed and never written anywhere.
    """
    if from_stdin:
        line = sys.stdin.readline()
        return line.rstrip("\n")
    return getpass.getpass(prompt)


def _print_hash(*, from_stdin: bool) -> int:
    pw = _read_password("Admin password (input hidden): ", from_stdin=from_stdin)
    if not pw:
        print("No password given; nothing to do.", file=sys.stderr)
        return 1
    if from_stdin:
        confirm = pw
    else:
        confirm = _read_password("Repeat it: ", from_stdin=False)
    if pw != confirm:
        print("The two entries differ; nothing was generated.", file=sys.stderr)
        return 1
    print("\nPaste this into the Render Dashboard as LIKES999_ADMIN_PASSWORD_HASH:")
    print(f"\n  {hash_password(pw)}\n")
    print("The plaintext password was not stored anywhere. Keep it in a password manager.")
    return 0


def _print_random() -> int:
    print("Generated values (only needed if you do NOT use Render's generateValue):\n")
    print(f"  LIKES999_API_KEY_PEPPER={_random_token()}")
    print(f"  LIKES999_SESSION_SECRET={_random_token()}\n")
    print("Store them in the platform's secret manager. Never commit them.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hash-only", action="store_true", help="only the admin hash")
    parser.add_argument("--random-only", action="store_true", help="only the random values")
    parser.add_argument(
        "--password-stdin",
        action="store_true",
        help="read the password from stdin instead of a TTY prompt (for pipelines/tests)",
    )
    args = parser.parse_args()

    if args.hash_only:
        return _print_hash(from_stdin=args.password_stdin)
    if args.random_only:
        return _print_random()

    rc = _print_hash(from_stdin=args.password_stdin)
    print("-" * 68)
    _print_random()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
