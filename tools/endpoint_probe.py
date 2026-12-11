"""Sonda rutas de Garena con TU propia cuenta (clasifica, no adivina).

Uso:
  python tools/endpoint_probe.py --uid <uid> --password <hex> --region US --out probe.json
  python tools/endpoint_probe.py --jwt <jwt> --base https://client.us.freefiremobile.com --uid <uid>

Clasificación: 200 EXISTE | 400 existe-cuerpo-mal | 404 no-existe | 401/403 auth |
429 rate-limit | SignError (versión/firma). Un 400 es buena señal: la ruta existe.
"""

import argparse
import json
import os
import sys

import httpx

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.guests import cipher, register, version
from guest_farm import _login

HIGH_CONFIDENCE = ["/GetMailList", "/GetLevelRewardsConfig", "/GetEPInfo"]
FULL_PATHS = [
    "/GetMailList", "/ClaimMail", "/MailClaim", "/ClaimMailReward", "/GetMailDetail",
    "/GetLevelRewardsConfig", "/GetLevelRewardsDisplayConfig", "/ClaimLevelReward",
    "/GetEPInfo", "/GetElitePassInfo", "/ClaimEPReward",
    "/GetDailyTask", "/GetMissionList", "/ClaimMissionReward",
    "/GetVipInfo", "/ClaimVipReward", "/GetSignInInfo", "/ClaimSignIn",
    "/GetProfileInfo", "/GetAccountInfo", "/GetPlayerStats",
]


def bodies(uid):
    base = {
        "vacio": b"",
        "uid": register.encode_fields({1: [uid]}),
    }
    if os.environ.get("PROBE_FULL_BODIES"):
        base.update(
            {
                "pb0": register.encode_fields({}),
                "cero": register.encode_fields({1: [0]}),
                "uno": register.encode_fields({1: [1]}),
                "uid+1": register.encode_fields({1: [uid], 2: [1]}),
                "raw7": b"\x08\x07",
            }
        )
    return base


def classify(code, raw):
    if raw[:9] == b"SignError":
        return "SignError(version/firma)"
    if code == 200:
        return "EXISTE"
    if code == 400:
        return "existe-cuerpo-mal"
    if code == 404:
        return "no-existe"
    if code in (401, 403):
        return "auth"
    if code == 429:
        return "rate-limit"
    return f"otro-{code}"


def _show_decrypted(raw):
    plain = None
    try:
        plain = cipher.decrypt(raw)
    except Exception:
        pass
    data = plain if plain is not None else raw
    tag = "dec" if plain is not None else "raw"
    try:
        fields = register.decode_fields(data)
        keys = {k: len(v) for k, v in fields.items()}
    except Exception:
        keys = "?"
    print(f"   {tag} {len(data)}B hex={data[:120].hex()} fields={keys}")


def _headers(jwt):
    return {
        "User-Agent": version.UA_LOGIN,
        "Content-Type": "application/octet-stream",
        "Authorization": f"Bearer {jwt}",
        "X-GA": "v1 1",
        "X-GA-SV": "1",
        "ReleaseVersion": version.RELEASE,
        "X-Unity-Version": version.UNITY,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--uid", default="")
    p.add_argument("--password", default="")
    p.add_argument("--jwt", default="")
    p.add_argument("--base", default="")
    p.add_argument("--region", default="US")
    p.add_argument("--out", default="probe.json")
    p.add_argument("--full", action="store_true", help="todas las rutas candidatas")
    p.add_argument("--paths", default="", help="rutas separadas por coma")
    p.add_argument("--decrypt", action="store_true", help="descifra respuestas 200")
    a = p.parse_args()

    if not cipher.configured():
        sys.exit("faltan GARENA_MAIN_KEY/GARENA_MAIN_IV")

    if a.uid and a.password:
        client, ses, eff = _login(a.uid, a.password, a.region)
        jwt = ses.token
        base = a.base or client.base_url
        acct = int(ses.account_id)
        region = eff
    elif a.jwt and a.uid:
        jwt = a.jwt
        base = a.base or "https://client.us.freefiremobile.com"
        acct = int(a.uid)
        region = a.region
    else:
        sys.exit("usa --uid/--password o --jwt/--uid/--base")

    paths = [x.strip() for x in a.paths.split(",") if x.strip()] or (FULL_PATHS if a.full else HIGH_CONFIDENCE)
    headers = _headers(jwt)
    print(f"base={base} account={acct} region={region} rutas={len(paths)}")
    out = {}
    for path in paths:
        out[path] = {}
        for name, body in bodies(acct).items():
            try:
                r = httpx.post(base.rstrip("/") + path, headers=headers, content=cipher.encrypt(body), timeout=12)
                out[path][name] = classify(r.status_code, r.content)
                if a.decrypt and r.status_code == 200:
                    _show_decrypted(r.content)
            except Exception as exc:
                out[path][name] = f"ERR:{type(exc).__name__}"
        print(path.ljust(34), out[path])
    json.dump(out, open(a.out, "w"), indent=2)
    print("guardado:", a.out)


if __name__ == "__main__":
    main()
