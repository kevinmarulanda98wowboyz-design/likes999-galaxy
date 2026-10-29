#!/usr/bin/env python3
"""Verify that an egress service satisfies the LIKES 999 contract (M45).

This is the operational entry point for :mod:`app.providers.conformance`. Point
it at a service you are authorized to use; it checks the written contract and
prints a pass/fail report. It performs REAL dispatches, so it refuses to run
without ``--i-have-authorization``.

Example (only with written authorization):

    python backend/scripts/m45_conformance_check.py \
        --base-url https://service.example --api-key "$LIKES999_PROVIDER_API_KEY" \
        --read-path /v1/counter --dispatch-path /v1/like --regions BR \
        --uid 123456789 --amount 1 --i-have-authorization

Exit codes: 0 = contract satisfied, 1 = contract violated, 2 = refused.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.providers.conformance import _main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(_main())
