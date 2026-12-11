"""Materializa un guest en el shard: ChooseRegion -> GetLoginData -> perfil -> nick."""

import argparse
import random
import string
import sys

from app.guests.garena import (
    GarenaAuthError,
    GarenaClient,
    GarenaRejectedError,
    GarenaServerError,
    GarenaTransportError,
)


def _nick():
    return "ff" + "".join(random.choices(string.ascii_lowercase + string.digits, k=7))


def _call(label, fn):
    try:
        r = fn()
        print(f"{label} -> {r.status_code} len={len(r.raw)}")
        return r
    except GarenaRejectedError as exc:
        print(f"{label} -> {exc.status_code}")
    except GarenaAuthError as exc:
        print(f"{label} -> {exc.status_code} (auth)")
    except (GarenaServerError, GarenaTransportError) as exc:
        print(f"{label} -> error ({exc})")
    return None


def _fields(raw):
    from app.guests.register import decode_fields

    for off in range(0, min(len(raw), 32)):
        try:
            fields = decode_fields(raw[off:])
            if fields:
                return fields
        except ValueError:
            continue
    return {}


def _target_region(raw, fallback):
    from app.guests.register import decode_fields

    if not raw:
        return fallback
    for off in range(0, min(len(raw), 160)):
        try:
            fields = decode_fields(raw[off:])
        except ValueError:
            continue
        basic = fields.get(1)
        if not basic or not isinstance(basic[0], (bytes, bytearray)):
            continue
        try:
            inner = decode_fields(bytes(basic[0]))
        except ValueError:
            continue
        reg = inner.get(5)
        if reg and isinstance(reg[0], (bytes, bytearray)) and reg[0]:
            return bytes(reg[0]).decode("utf-8", "replace").upper()
    return fallback


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--token", default="")
    p.add_argument("--open-id", default="")
    p.add_argument("--uid", default="")
    p.add_argument("--password", default="")
    p.add_argument("--region", default="US")
    p.add_argument("--like-uid", default="")
    p.add_argument("--read-uid", default="")
    p.add_argument("--wire", default="2i4", choices=["1i2", "1s2", "2i4", "2s4"])
    p.add_argument("--wait", type=int, default=60)
    p.add_argument("--like-self", action="store_true")
    p.add_argument("--read-self", action="store_true")
    a = p.parse_args()
    region = a.region.upper()
    if a.password:
        from app.guests import oauth

        tok = oauth.grant_token(uid=a.uid, password=a.password)
        open_id, token = tok.open_id, tok.access_token
    else:
        open_id, token = open_id, token
    if not open_id or not token:
        p.error("faltan credenciales: --token/--open-id o --uid/--password")

    client = GarenaClient()
    ses = client.major_login(open_id=open_id, login_token=token, access_token=token)
    print(
        f"login ok | lock_region={ses.lock_region!r} | "
        f"server_url={ses.server_url} | account_id={ses.account_id!r}"
    )
    jwt = ses.token
    client.base_url = ses.server_url

    if (
        ses.lock_region
        and ses.lock_region.upper() != region
        and ses.lock_region.upper() not in {"NA", "US", "SAC"}
    ):
        r = _call("choose_region", lambda: client.choose_region(jwt, region))
        if r is None:
            return 2
        ses = client.major_login(open_id=open_id, login_token=token, access_token=token)
        print(f"relogin lock_region={ses.lock_region!r}")
        jwt = ses.token
        client.base_url = ses.server_url

    lock_region = (ses.lock_region or region).upper()
    login_data = None
    for label, reg in (("vacio", ""), ("region", region)):
        r = _call(f"logindata[{label}]", lambda reg=reg: client.logindata(jwt, reg))
        if r is not None and r.status_code == 200:
            login_data = r
            break
    else:
        return 3

    if not ses.account_id:
        ids = _fields(login_data.raw).get(1)
        if ids and isinstance(ids[0], int):
            ses = type(ses)(
                token=ses.token,
                server_url=ses.server_url,
                account_id=str(ids[0]),
                lock_region=ses.lock_region,
            )
            print(f"account_id desde logindata: {ses.account_id}")
    if not ses.account_id:
        print("NO CONDICIONADA (sin account_id)")
        return 4

    def perfil():
        return client.read_profile(str(ses.account_id), region, access_token=jwt)

    r = _call("perfil propio", perfil)
    if r is None or r.status_code != 200:
        _call("update_profile", lambda: client.update_profile(jwt, _nick()))
        r = _call("perfil propio tras nick", perfil)

    ok = r is not None and r.status_code == 200
    print("CONDICIONADA" if ok else "NO CONDICIONADA")

    if ok and (a.like_uid or a.like_self):
        import time

        from app.guests import cipher, register

        target_uid = str(ses.account_id) if a.like_self else a.like_uid
        before = _call(
            "perfil target", lambda: client.read_profile(target_uid, region, access_token=jwt)
        )
        if before is not None:
            print("likes antes:", register.decode_likes(before.raw))
        target_region = _target_region(before.raw if before is not None else b"", region)
        print(f"target_region={target_region!r} wire={a.wire}")

        def _msg(uid, _region, *, count=1, now=None):
            reg = target_region.encode()
            if a.wire == "1i2":
                return register.encode_fields({1: [int(uid)], 2: [reg]})
            if a.wire == "1s2":
                return register.encode_fields({1: [str(uid).encode()], 2: [reg]})
            if a.wire == "2i4":
                return register.encode_fields({2: [int(uid)], 4: [reg]})
            return register.encode_fields({2: [str(uid).encode()], 4: [reg]})

        original = cipher.build_message
        cipher.build_message = _msg
        try:
            _call("like", lambda: client.send_like(jwt, target_uid, region))
        finally:
            cipher.build_message = original
        time.sleep(a.wait)
        after = _call(
            "perfil target", lambda: client.read_profile(target_uid, region, access_token=jwt)
        )
        if after is not None:
            print("likes despues:", register.decode_likes(after.raw))

    if ok and (a.read_uid or a.read_self):
        from app.guests import register

        def _fmt(v):
            return v if isinstance(v, int) else v[:12]

        read_uid = str(ses.account_id) if a.read_self else a.read_uid
        r = _call(
            "perfil target",
            lambda: client.read_profile(read_uid, region, access_token=jwt),
        )
        if r is not None:
            print("READ likes:", register.decode_likes(r.raw))
            f = register.decode_fields(r.raw)
            print("READ top:", {k: [_fmt(x) for x in v] for k, v in f.items()})
            inner = f.get(1)
            if inner and isinstance(inner[0], bytes):
                try:
                    fi = register.decode_fields(inner[0])
                    print("READ inner:", {k: [_fmt(x) for x in v] for k, v in fi.items()})
                except ValueError:
                    pass

    return 0 if ok else 4


if __name__ == "__main__":
    sys.exit(main())
