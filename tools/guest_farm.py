"""Granja de cuentas propias: crear (uid+password), medir nivel/XP y probar elegibilidad con un canario.

Solo opera cuentas propias con credencial uid+password (grant GOP). El veredicto de elegibilidad
es el contador del canario (campo 21): si sube tras el like, la cuenta es elegible.
"""

import argparse
import csv
import json
import os
import secrets
import time

from app.guests import cipher, oauth, register
from app.guests.garena import GarenaClient

BASE = os.environ.get("FF_FARM_DIR", "/app/data")
ACC = os.path.join(BASE, "farm.csv")
STATE = os.path.join(BASE, "eligibility.json")
LEDGER = os.path.join(BASE, "ledger.json")


def _ensure():
    os.makedirs(BASE, exist_ok=True)


def _accounts():
    if not os.path.exists(ACC):
        return []
    out = []
    with open(ACC, newline="") as f:
        for row in csv.reader(f):
            if len(row) >= 2 and row[0].strip():
                region = row[2].strip().upper() if len(row) > 2 and row[2].strip() else "US"
                out.append((row[0].strip(), row[1].strip(), region))
    return out


def _load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def _save(path, data):
    _ensure()
    with open(path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _fields(raw):
    for off in range(0, min(len(raw), 32)):
        try:
            f = register.decode_fields(raw[off:])
            if f:
                return f
        except ValueError:
            continue
    return {}


def _login(uid, pw, region="US"):
    tok = oauth.grant_token(uid=uid, password=pw)
    client = GarenaClient()
    ses = client.major_login(
        open_id=tok.open_id, login_token=tok.access_token, access_token=tok.access_token
    )
    client.base_url = ses.server_url
    eff = region
    if not ses.account_id:
        for reg in ("", region):
            r = client.logindata(ses.token, reg)
            if r is not None and r.status_code == 200:
                f = _fields(r.raw)
                ids = f.get(1)
                if ids and isinstance(ids[0], int):
                    ses = type(ses)(
                        token=ses.token,
                        server_url=ses.server_url,
                        account_id=str(ids[0]),
                        lock_region=ses.lock_region,
                    )
                    r3 = f.get(3)
                    if r3 and isinstance(r3[0], (bytes, bytearray)) and r3[0]:
                        eff = bytes(r3[0]).decode("utf-8", "replace").upper()
                    break
    return client, ses, eff


def _self_level(client, ses, region):
    r = client.read_profile(str(ses.account_id), region, access_token=ses.token)
    if r is None or r.status_code != 200:
        return None, None
    try:
        f = register.decode_fields(r.raw)
        inner = register.decode_fields(f[1][0]) if f.get(1) and isinstance(f[1][0], bytes) else {}
    except ValueError:
        inner = {}
    lv = inner.get(6)
    xp = inner.get(7)
    return (
        lv[0] if lv and isinstance(lv[0], int) else None,
        xp[0] if xp and isinstance(xp[0], int) else None,
    )


def _canary_likes(client, ses, canary, region):
    r = client.read_profile(canary, region, access_token=ses.token)
    if r is None or r.status_code != 200:
        return None, None
    return register.decode_likes(r.raw), r.raw


def _target_region(raw, fallback):
    try:
        f = register.decode_fields(raw)
        if f.get(1) and isinstance(f[1][0], bytes):
            inner = register.decode_fields(f[1][0])
            r5 = inner.get(5)
            if r5 and isinstance(r5[0], (bytes, bytearray)) and r5[0]:
                return bytes(r5[0]).decode("utf-8", "replace").upper()
    except (ValueError, AttributeError):
        pass
    return fallback


def _like(client, ses, canary, region):
    before, raw = _canary_likes(client, ses, canary, region)
    if before is None:
        return None
    tr = _target_region(raw, region)
    body = register.encode_fields({2: [int(canary)], 4: [tr.encode()]})
    original = cipher.build_message
    cipher.build_message = lambda u, rg, *, count=1, now=None: body
    try:
        client.send_like(ses.token, canary, region)
    finally:
        cipher.build_message = original
    return before


def cmd_create(a):
    _ensure()
    with open(ACC, "a", newline="") as f:
        w = csv.writer(f)
        for _ in range(a.create):
            uid, pw = oauth.register_guest()
            try:
                tok = oauth.grant_token(uid=uid, password=pw)
                client = GarenaClient()
                client.major_register(
                    open_id=tok.open_id,
                    access_token=tok.access_token,
                    nickname="P" + str(secrets.randbelow(9000000) + 1000000),
                    region=a.region.upper(),
                )
            except Exception as exc:
                print("register_game_fail", uid, exc)
            w.writerow([uid, pw, a.region.upper()])
            f.flush()
            print("created", uid)
            time.sleep(a.pause)


def cmd_list(a):
    for uid, pw, region in _accounts():
        try:
            client, ses, eff = _login(uid, pw, region)
            region = eff
            lv, xp = _self_level(client, ses, region)
            print(f"{uid}\tlevel={lv}\txp={xp}")
        except Exception as exc:
            print(f"{uid}\tERR\t{exc}")


def cmd_probe(a):
    state = _load(STATE, {})
    ledger = _load(LEDGER, {})
    canaries = [c.strip() for c in a.canary if c.strip()]
    today = time.strftime("%Y-%m-%d")
    print("uid\tlevel\txp\tcanary\tbefore\tafter\tdelta\telegible")
    for uid, pw, region in _accounts():
        if a.uid and uid != a.uid:
            continue
        try:
            client, ses, eff = _login(uid, pw, region)
            region = eff
            lv, xp = _self_level(client, ses, region)
            if lv is not None and lv < a.min_level:
                print(f"{uid}\t{lv}\t{xp}\t-\t-\t-\t-\tskip(<{a.min_level})")
                continue
            chosen = next((c for c in canaries if f"{uid}->{c}" not in ledger), None)
            if chosen is None:
                print(f"{uid}\t{lv}\t{xp}\t-\t-\t-\t-\tskip(sin canario libre)")
                continue
            before = _like(client, ses, chosen, region)
            if before is None:
                print(f"{uid}\t{lv}\t{xp}\t{chosen}\t-\t-\t-\tERR(canario)")
                continue
            time.sleep(a.wait)
            after, _ = _canary_likes(client, ses, chosen, region)
            delta = (after - before) if (after is not None and before is not None) else None
            elig = bool(delta and delta > 0)
            now = int(time.time())
            ledger[f"{uid}->{chosen}"] = now
            entry = state.setdefault(uid, {})
            entry.update({"level": lv, "xp": xp, "eligible": elig, "probe_at": now})
            entry.setdefault("history", []).append(
                {
                    "date": today,
                    "canary": chosen,
                    "before": before,
                    "after": after,
                    "delta": delta,
                    "eligible": elig,
                }
            )
            print(
                f"{uid}\t{lv}\t{xp}\t{chosen}\t{before}\t{after}\t{delta}\t"
                f"{'SI' if elig else 'no'}"
            )
        except Exception as exc:
            print(f"{uid}\tERR\t{exc}")
    _save(STATE, state)
    _save(LEDGER, ledger)


def cmd_threshold(a):
    state = _load(STATE, {})
    rows = sorted(
        (v.get("level"), v.get("eligible"), k)
        for k, v in state.items()
        if v.get("level") is not None
    )
    for lv, elig, uid in rows:
        print(f"level={lv}\telegible={'SI' if elig else 'no'}\t{uid}")
    levels = [lv for lv, e, _ in rows if e]
    print(
        f"\nmin eligible level observado: {min(levels)}"
        if levels
        else "\nsin niveles elegibles observados"
    )


def cmd_history(a):
    state = _load(STATE, {})
    for uid, v in sorted(state.items()):
        print(
            f"\n{uid}\tlevel={v.get('level')}\txp={v.get('xp')}\t"
            f"ultimo={'SI' if v.get('eligible') else 'no'}"
        )
        for h in v.get("history", []):
            print(
                f"  {h.get('date')}\tcanary={h.get('canary')}\tdelta={h.get('delta')}\t"
                f"{'SI' if h.get('eligible') else 'no'}"
            )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--create", type=int, default=0)
    p.add_argument("--list", action="store_true")
    p.add_argument("--probe", action="store_true")
    p.add_argument("--threshold", action="store_true")
    p.add_argument("--history", action="store_true")
    p.add_argument("--uid", default="")
    p.add_argument("--canary", nargs="+", default=[])
    p.add_argument("--region", default="US")
    p.add_argument("--min-level", type=int, default=0)
    p.add_argument("--wait", type=int, default=40)
    p.add_argument("--pause", type=float, default=1.5)
    a = p.parse_args()
    if a.create:
        cmd_create(a)
    elif a.list:
        cmd_list(a)
    elif a.probe:
        if not a.canary:
            p.error("--probe requiere --canary")
        cmd_probe(a)
    elif a.threshold:
        cmd_threshold(a)
    elif a.history:
        cmd_history(a)
    else:
        p.print_help()


if __name__ == "__main__":
    main()
