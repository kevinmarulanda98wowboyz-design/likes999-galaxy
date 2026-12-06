"""T-10 — "Potenciar cuenta" en modo medicion, de punta a punta.

Usa el pipeline real: ``credits.send_likes`` -> ``submit_request`` ->
``GuestPoolProvider`` -> adaptador/worker/store del pool -> contador
independiente -> ``refund_partial``. El unico doble es el servidor Garena
falso local (T-16), que es un servidor HTTP real en bucle local.
"""

from __future__ import annotations

import base64
import datetime as dt
import importlib.util
import json
import threading
from pathlib import Path

import pytest

from app import accounts, credits, refunds
from app.db import CreditLedger, LikeRequest
from app.domain import RequestStatus
from app.guests import adapter, counter, crypto, garena, importer, store
from app.guests.canary import run_canary
from app.guests.provider import GuestPoolProvider

ROOT = Path(__file__).resolve().parents[2]
KEY = base64.b64encode(b"k" * 32).decode()


@pytest.fixture(autouse=True)
def _policy():
    from app.config import settings

    keys = (
        "send_cost_credits",
        "send_likes",
        "send_cooldown_seconds",
        "max_sends_per_day",
        "target_cooldown_seconds",
        "dry_run",
    )
    snapshot = {key: getattr(settings, key) for key in keys}
    for key, value in (
        ("send_cost_credits", 50),
        ("send_likes", 2),
        ("send_cooldown_seconds", 0),
        ("max_sends_per_day", 3),
        ("target_cooldown_seconds", 0),
        ("dry_run", False),
    ):
        object.__setattr__(settings, key, value)
    yield settings
    for key, value in snapshot.items():
        object.__setattr__(settings, key, value)


@pytest.fixture()
def user(session):
    user, _ = accounts.register(
        session, email="potenciar@example.com", password="contrasena123"
    )
    user.credits_balance = 100
    session.commit()
    return user


def _load_fake():
    spec = importlib.util.spec_from_file_location(
        "fake_garena_t10", ROOT / "tools" / "fake_garena.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _config(tmp_path, like_port, profile_port):
    captured = {
        "estado": "capturado",
        "host": f"http://127.0.0.1:{like_port}",
        "method": "POST",
        "path": "/like",
        "headers": {"Authorization": "Bearer {access_token}"},
        "body": {"uid": "{target_uid}", "region": "{region}"},
        "response_fields": ["transaction_id"],
    }
    data = {
        "version": 1,
        "endpoints": {
            "refresh": {
                **captured,
                "path": "/refresh",
                "body": {"refresh_token": "{refresh_token}"},
                "headers": {"Authorization": "Bearer {refresh_token}"},
                "response_fields": ["access_token"],
            },
            "like": captured,
            "profile": {
                "estado": "capturado",
                "host": f"http://127.0.0.1:{profile_port}",
                "method": "GET",
                "path": "/profile",
                "headers": {},
                "body": {"uid": "{uid}", "region": "{region}"},
                "response_fields": ["likes", "uid"],
            },
            "register": {"estado": "pendiente"},
        },
    }
    path = tmp_path / "garena.yaml"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture()
def stack(tmp_path, monkeypatch):
    module = _load_fake()
    module.COUNTERS.clear()
    module.OPTIONS.update(latencia=0.0, fallo_5xx=False, fallo_401=False, congelado=False)
    like_server = module.serve(0)
    profile_server = module.serve(0)
    for server in (like_server, profile_server):
        threading.Thread(target=server.serve_forever, daemon=True).start()

    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")
    monkeypatch.setenv("LIKES999_GUEST_REGIONS", "BR")

    config = _config(
        tmp_path, like_server.server_address[1], profile_server.server_address[1]
    )
    pool = tmp_path / "guests.db"
    csv_text = "uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota\n"
    for index in range(6):
        csv_text += (
            f"9200000{index},BR,ACCESS-{index},REFRESH-{index},H{index},emu,"
            "2026-03-01T00:00:00+00:00,t10,\n"
        )
    importer.import_csv(csv_text, db_path=pool, cooldown_hours=0)

    client = garena.GarenaClient(endpoints_path=config, retries=0)
    guard = adapter.GuestPoolAdapter(
        client=client, db_path=pool, endpoints_path=config
    )
    guard._worker = guard._worker.__class__(
        client=garena.GarenaClient(endpoints_path=config, retries=0),
        db_path=pool,
        sleep=lambda seconds: None,
    )
    reader = counter.IndependentCounter(endpoints_path=config)
    provider = GuestPoolProvider(adapter=guard, counter=reader)

    canary = run_canary(
        counter=reader, uid="700000999", region="BR", worker=guard._worker, wait=lambda s: None
    )
    assert canary.green is True

    monkeypatch.setattr(credits, "_active_pool_provider", lambda: provider)
    yield {"provider": provider, "pool": pool, "reader": reader, "fake": module}
    for server in (like_server, profile_server):
        server.shutdown()
        server.server_close()


def _ledger(session, user, reason):
    return (
        session.query(CreditLedger)
        .filter(CreditLedger.user_id == user.id, CreditLedger.reason == reason)
        .all()
    )


class TestConfirmacion:
    def test_pedido_completo_confirma_solo_por_el_contador(self, session, user, stack):
        result = credits.send_likes(session, user, uid="700000111", region="BR")
        assert result["status"] == RequestStatus.CONFIRMADO.value
        assert result["confirmed"] is True
        assert result["delivered_likes"] == 2
        assert result["simulated"] is False
        session.refresh(user)
        assert int(user.credits_balance) == 50
        request = session.get(LikeRequest, int(result["operation_id"].split("-")[1]))
        assert request.likes_before is not None and request.likes_after is not None
        assert request.likes_after > request.likes_before

    def test_entrega_parcial_no_confirma_y_reembolsa_la_fraccion(
        self, session, user, stack, _policy
    ):
        # 6 guests: el canario gasta uno, quedan 5 entregables para un pedido
        # de 8. Se entrega lo que hay y se devuelve la fraccion no medida.
        object.__setattr__(_policy, "send_likes", 8)
        result = credits.send_likes(session, user, uid="700000222", region="BR")
        # Se entrega lo que el pool puede; el contador confirma el aumento
        # parcial y se devuelve la fraccion no medida (nunca se dice 8/8).
        assert result["status"] == RequestStatus.CONFIRMADO.value
        assert result["delivered_likes"] == 5
        assert result["refund"]["amount"] == 19  # ceil(50 * 3 / 8)
        session.refresh(user)
        assert int(user.credits_balance) == 69

    def test_contador_congelado_no_confirma_y_devuelve_todo(
        self, session, user, stack
    ):
        stack["fake"].OPTIONS["congelado"] = True
        result = credits.send_likes(session, user, uid="700000333", region="BR")
        assert result["status"] == RequestStatus.REEMBOLSADO.value
        assert result["confirmed"] is False
        session.refresh(user)
        assert int(user.credits_balance) == 100


class TestPuertas:
    def test_sin_proveedor_cae_al_simulado_sin_error(
        self, session, user, monkeypatch
    ):
        monkeypatch.setattr(credits, "_active_pool_provider", lambda: None)
        result = credits.send_likes(session, user, uid="700000444", region="BR")
        # Sin pool el flujo cae al simulador y jamas se presenta como entrega.
        assert result["confirmed"] is False
        assert result["delivered_likes"] == 0
        assert result["simulated"] is True
        assert result["status"] == RequestStatus.SIMULADO.value

    def test_sin_uid_se_rechaza(self, session, user, stack):
        with pytest.raises(credits.CreditError) as exc:
            credits.send_likes(session, user, uid="", region="BR")
        assert exc.value.status_code in (400, 429)

    def test_saldo_insuficiente(self, session, user, stack):
        user.credits_balance = 0
        session.commit()
        with pytest.raises(credits.CreditError) as exc:
            credits.send_likes(session, user, uid="700000555", region="BR")
        assert exc.value.status_code == 402

    def test_limite_diario(self, session, user, stack):
        today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
        user.send_day = today
        user.sends_today = 3
        session.commit()
        with pytest.raises(credits.CreditError) as exc:
            credits.send_likes(session, user, uid="700000666", region="BR")
        assert exc.value.status_code == 429
        assert "limite" in exc.value.code

    def test_cooldown(self, session, user, stack, _policy):
        object.__setattr__(_policy, "send_cooldown_seconds", 3600)
        user.last_send_at = dt.datetime.now(dt.timezone.utc)
        session.commit()
        with pytest.raises(credits.CreditError) as exc:
            credits.send_likes(session, user, uid="700000777", region="BR")
        assert exc.value.code == "cooldown_activo"


class TestIdempotencia:
    def test_la_misma_clave_no_cobra_ni_despacha_dos_veces(
        self, session, user, stack
    ):
        first = credits.send_likes(
            session, user, uid="700000888", region="BR", idempotency_key="k1"
        )
        second = credits.send_likes(
            session, user, uid="700000888", region="BR", idempotency_key="k1"
        )
        assert second["replayed"] is True
        assert second["operation_id"] == first["operation_id"]
        session.refresh(user)
        assert int(user.credits_balance) == 50
        charges = _ledger(session, user, "free_send")
        assert len(charges) == 1

    def test_otro_usuario_con_la_misma_clave_no_ve_la_ajena(self, session, user, stack):
        first = credits.send_likes(
            session, user, uid="700000997", region="BR", idempotency_key="shared"
        )
        other, _ = accounts.register(
            session, email="otro@example.com", password="contrasena123"
        )
        other.credits_balance = 100
        session.commit()
        result = credits.send_likes(
            session, other, uid="700000996", region="BR", idempotency_key="shared"
        )
        assert result["operation_id"] != first["operation_id"]
        assert result["replayed"] is False
        assert int(other.credits_balance) == 50
