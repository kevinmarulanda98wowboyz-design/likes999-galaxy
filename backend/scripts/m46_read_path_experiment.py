"""M46 experiment: the read path never writes; only the authority moves the counter.

This runs the *whole* legitimate pipeline against the local read-only profile
sandbox over a real loopback socket:

    sandbox (authoritative counter)
      -> HttpProfileSource.fetch (GET only)
        -> parse_documented_profile
          -> counter_source.observe_counter (bridge)
            -> verification_service.record_observation (persisted)
              -> LikeVerificationEngine.compare (verdict)

It answers, with evidence, the four questions of M46 Route C:

1. Does repeated reading change the counter?   -> No (three reads, same value).
2. Does the read path perform any write?        -> No (sandbox rejects POST 405).
3. Can the pipeline confirm an increase?        -> Only when the *authority*
   (the sandbox) changes the value, i.e. an independent "before/after" pair.
4. What would a real write require?             -> A change made by something
   that is *not* the read path: the exact interface that does not exist today.

It sends no likes, contacts no external host, and uses no credential. Run:

    python -m scripts.m46_read_path_experiment
"""

from __future__ import annotations

import datetime as dt
import json
import sys

sys.path.insert(0, ".")

from app.catalog import ItemCatalog
from app.counter_source import observe_counter
from app.galaxy import GalaxyService, ProfileCache
from app.profile_sandbox import ProfileSandbox, ProfileSandboxState
from app.profile_source import HttpProfileSource
from app.verification import LikeVerificationEngine


def _catalog() -> ItemCatalog:
    return ItemCatalog.from_bytes(json.dumps({"version": "t", "items": []}).encode())


def _service(sandbox: ProfileSandbox) -> GalaxyService:
    src = HttpProfileSource(
        base_url=sandbox.base_url,
        api_key=sandbox.state.api_key,
        catalog=_catalog(),
    )
    return GalaxyService(
        catalog=_catalog(),
        source=src,
        cache=ProfileCache(ttl_seconds=0),
        max_concurrent_fetches=4,
    )


def _read(service: GalaxyService, uid: str, region: str):
    fetch, _cache = service.fetch_profile(uid, region)
    return observe_counter(fetch, uid=uid, region=region)


def main() -> int:
    uid = "100000001"
    state = ProfileSandboxState(uid=uid, likes=1000, region="BR")
    engine = LikeVerificationEngine()
    ok = True

    with ProfileSandbox(state) as sandbox:
        service = _service(sandbox)
        now = dt.datetime.now(dt.timezone.utc)

        print("== Ruta C: la lectura no escribe ==")
        reads = []
        for i in range(3):
            cand = _read(service, uid, "BR")
            reads.append(cand)
            print(f"  lectura {i + 1}: likes={cand.likes} elegible={cand.eligible_for_confirmation}")
        same = {c.likes for c in reads} == {1000}
        print(f"  contador autoritativo tras 3 lecturas: {state.likes}")
        print(f"  tres lecturas devuelven el mismo valor: {same}")
        ok = ok and same and state.likes == 1000

        print("\n== Ruta C: el camino de lectura no puede escribir ==")
        import httpx

        resp = httpx.post(sandbox.base_url + "/info", content=b"x", timeout=5.0)
        print(f"  POST rechazado con HTTP {resp.status_code} (el sandbox es solo lectura)")
        ok = ok and resp.status_code == 405

        print("\n== Ruta C: confirmacion solo si cambia la autoridad ==")
        before = _read(service, uid, "BR").to_observation()
        # The authority changes: this is what a real like would have to cause.
        state.likes = 1050
        after = _read(service, uid, "BR").to_observation()
        result = engine.compare(before, after, now=now)
        print(f"  before={before.likes} after={after.likes}")
        print(f"  veredicto={result.verdict.value} confirmed={result.confirmed} delta={result.delta}")
        ok = ok and result.confirmed is True and result.delta == 50

        print("\n== Ruta C: un cuerpo de error con HTTP 200 no es un perfil ==")
        state.mode = "auth"
        cand = _read(service, uid, "BR")
        print(f"  likes={cand.likes} elegible={cand.eligible_for_confirmation}")
        print(f"  motivo={cand.reason}")
        ok = ok and cand.eligible_for_confirmation is False and cand.likes is None
        state.mode = "ok"

        print(f"\n  llamadas /info servidas: {state.info_calls}")

    print("\nRESULTADO:", "OK" if ok else "FALLO")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
