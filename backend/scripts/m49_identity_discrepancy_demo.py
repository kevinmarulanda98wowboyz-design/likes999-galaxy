"""Mission 49: reproducible identity-confusion demonstration.

Runs offline (no network, no credentials, no account) and shows, in order, the
identity discrepancies this mission hunted and the rule that now refuses each
one. Every check is a real call into the shipped code, not a mock.

Usage:
    python scripts/m49_identity_discrepancy_demo.py
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.counter_source import observe_counter
from app.player_profile import (
    Field,
    FieldStatus,
    PlayerProfile,
    ProfileFetch,
    ProfileFetchStatus,
)
from app.profile_source import parse_documented_profile

NOW = dt.datetime(2026, 10, 27, 12, 0, tzinfo=dt.timezone.utc)
UID = "100000001"


def _fetch(*, reported_uid: str, issuer: str, likes: int = 1000) -> ProfileFetch:
    p = PlayerProfile(uid=UID, source="real-http")
    p.reported_uid = reported_uid
    p.reported_uid_issuer = issuer
    p.region = Field("BR", FieldStatus.DISPONIBLE)
    p.likes = Field(likes, FieldStatus.DISPONIBLE)
    return ProfileFetch(uid=UID, status=ProfileFetchStatus.COMPLETA, profile=p, region="BR")


def _line(label: str, cand) -> None:
    verdict = "ELEGIBLE" if cand.eligible_for_confirmation else "RECHAZADA"
    print(f"  {label:52} -> {verdict}")
    print(f"       motivo: {cand.reason}")


def main() -> int:
    print("M49 — identidad: Facebook != UID de Free Fire\n")

    print("1. El parser registra el emisor de la identidad")
    ff = parse_documented_profile(
        UID, {"basicInfo": {"accountId": UID, "region": "BR", "liked": 5000}},
        source_key="real-http", region_hint="BR",
    )
    fb = parse_documented_profile(
        UID,
        {"basicInfo": {"region": "BR", "liked": 5000}, "socialInfo": {"facebookId": "5551234567"}},
        source_key="real-http", region_hint="BR",
    )
    print(f"  accountId  -> reported_uid={ff.profile.reported_uid} emisor={ff.profile.reported_uid_issuer}")
    print(f"  facebookId -> reported_uid={fb.profile.reported_uid} emisor={fb.profile.reported_uid_issuer}\n")

    print("2. Confusiones de identidad y la regla que las rechaza")
    _line("identidad Facebook usada como UID", observe_counter(_fetch(reported_uid="5551234567", issuer="facebook"), uid=UID, region="BR"))
    _line("Facebook id numericamente igual al UID", observe_counter(_fetch(reported_uid=UID, issuer="facebook"), uid=UID, region="BR"))
    _line("perfil de OTRO UID de Free Fire", observe_counter(_fetch(reported_uid="999999999", issuer="free_fire"), uid=UID, region="BR"))
    _line("fuente 'real' sin identidad reportada", observe_counter(_fetch(reported_uid="", issuer=""), uid=UID, region="BR"))
    _line("identidad Free Fire coincidente (correcto)", observe_counter(_fetch(reported_uid=UID, issuer="free_fire"), uid=UID, region="BR"))

    print("\n3. Conclusión")
    print("  Una vinculacion/inicio de sesion NO es evidencia de una operacion de likes.")
    print("  La unica lectura elegible exige identidad Free Fire verificable y contador disponible.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
