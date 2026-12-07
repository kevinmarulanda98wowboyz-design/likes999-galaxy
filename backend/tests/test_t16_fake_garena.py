"""T-16 — el Garena falso local ejercita el pipeline completo."""

from __future__ import annotations

import base64
import importlib.util
import json
import sys
import threading
from pathlib import Path

import pytest

from app.guests import adapter, counter, crypto, garena, importer, store
from app.guests.canary import run_canary

ROOT = Path(__file__).resolve().parents[2]
KEY = base64.b64encode(b"k" * 32).decode()


def _load_fake():
    spec = importlib.util.spec_from_file_location(
        "fake_garena", ROOT / "tools" / "fake_garena.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def fake(monkeypatch):
    module = _load_fake()
    module.COUNTERS.clear()
    module.OPTIONS.update(
        latencia=0.0, fallo_5xx=False, fallo_401=False, congelado=False
    )
    like_server = module.serve(0)
    profile_server = module.serve(0)
    like_port = like_server.server_address[1]
    profile_port = profile_server.server_address[1]
    for server in (like_server, profile_server):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    yield module, like_port, profile_port
    for server in (like_server, profile_server):
        server.shutdown()
        server.server_close()


def _config(tmp_path, like_port, profile_port):
    data = {
        "version": 1,
        "endpoints": {
            "refresh": {
                "estado": "capturado",
                "host": f"http://127.0.0.1:{like_port}",
                "method": "POST",
                "path": "/refresh",
                "headers": {"Content-Type": "application/json"},
                "body": {"refresh_token": "{refresh_token}"},
                "response_fields": ["access_token"],
            },
            "like": {
                "estado": "capturado",
                "host": f"http://127.0.0.1:{like_port}",
                "method": "POST",
                "path": "/like",
                "headers": {"Authorization": "Bearer {access_token}"},
                "body": {"uid": "{target_uid}", "region": "{region}"},
                "response_fields": ["transaction_id"],
            },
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
def pool(tmp_path, monkeypatch):
    monkeypatch.setenv("GUEST_TOKEN_KEY", KEY)
    monkeypatch.setenv("GUEST_TOKEN_KEY_VERSION", "1")
    monkeypatch.setenv("LIKES999_GUEST_REGIONS", "BR")
    path = tmp_path / "guests.db"
    csv_text = "uid,region,access_token,refresh_token,huella,dispositivo,creado_en,lote,nota\n"
    for index in range(4):
        csv_text += (
            f"9100000{index},BR,ACCESS-{index},REFRESH-{index},H{index},emu,"
            "2026-03-01T00:00:00+00:00,test,\n"
        )
    importer.import_csv(csv_text, db_path=path, cooldown_hours=0)
    return path


class TestLoopbackHosts:
    def test_http_solo_en_bucle_local(self):
        assert garena._host_allowed("http://127.0.0.1:8801")
        assert garena._host_allowed("http://localhost:8801")
        assert not garena._host_allowed("http://evil.example.com")
        assert not garena._host_allowed("http://127.0.0.1.evil.com")
        assert garena._host_allowed("https://gw.example.com")

    def test_el_adaptador_no_despacha_contra_un_host_http_externo(self, tmp_path):
        data = {
            "version": 1,
            "endpoints": {
                "refresh": {
                    "estado": "capturado",
                    "host": "http://evil.example.com",
                    "method": "POST",
                    "path": "/r",
                    "response_fields": ["access_token"],
                },
                "like": {
                    "estado": "capturado",
                    "host": "http://evil.example.com",
                    "method": "POST",
                    "path": "/l",
                    "response_fields": ["transaction_id"],
                },
                "profile": {"estado": "pendiente"},
                "register": {"estado": "pendiente"},
            },
        }
        path = tmp_path / "g.yaml"
        path.write_text(json.dumps(data), encoding="utf-8")
        guard = adapter.GuestPoolAdapter(db_path=tmp_path / "g.db", endpoints_path=path)
        allowed, reason = guard.dispatch_allowed()
        assert allowed is False
        assert reason.startswith("endpoint_pendiente")


class TestPipelineCompleto:
    def test_canario_y_pedido_se_confirman_por_el_contador(self, tmp_path, fake, pool):
        module, like_port, profile_port = fake
        config = _config(tmp_path, like_port, profile_port)
        reader = counter.IndependentCounter(endpoints_path=config)
        guard = adapter.GuestPoolAdapter(
            db_path=pool, endpoints_path=config, client=garena.GarenaClient(endpoints_path=config, retries=0)
        )
        guard._worker = guard._worker.__class__(
            client=garena.GarenaClient(endpoints_path=config, retries=0),
            db_path=pool,
            sleep=lambda seconds: None,
        )

        canary = run_canary(
            counter=reader,
            uid="777000999",
            region="BR",
            worker=guard._worker,
            wait=lambda seconds: None,
        )
        assert canary.green is True

        before = reader.read("777000111", "BR")
        result = guard.dispatch(
            order_id="t16-1", uid="777000111", region="BR", amount=2
        )
        after = reader.read("777000111", "BR")
        assert result.status == "aceptado"
        assert result.entregados == 2
        assert after.likes - before.likes == 2

    def test_contador_congelado_no_confirma(self, tmp_path, fake, pool):
        module, like_port, profile_port = fake
        module.OPTIONS["congelado"] = True
        config = _config(tmp_path, like_port, profile_port)
        reader = counter.IndependentCounter(endpoints_path=config)
        guard = adapter.GuestPoolAdapter(
            db_path=pool, endpoints_path=config, client=garena.GarenaClient(endpoints_path=config, retries=0)
        )
        guard._worker = guard._worker.__class__(
            client=garena.GarenaClient(endpoints_path=config, retries=0),
            db_path=pool,
            sleep=lambda seconds: None,
        )
        run_canary(
            counter=reader,
            uid="777000999",
            region="BR",
            worker=guard._worker,
            wait=lambda seconds: None,
        )
        # El canario tambien falla con el contador congelado: el despacho queda
        # cerrado y el pedido no se envia.
        before = reader.read("777000111", "BR")
        result = guard.dispatch(order_id="t16-2", uid="777000111", region="BR", amount=1)
        after = reader.read("777000111", "BR")
        assert result.status != "aceptado"
        assert after.likes == before.likes


class TestCaptureCheck:
    def _run(self, config, capsys):
        sys.path.insert(0, str(ROOT))
        spec = importlib.util.spec_from_file_location(
            "capture_check", ROOT / "tools" / "capture_check.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        code = module.main(["--config", str(config), "--json"])
        return code, json.loads(capsys.readouterr().out)

    def test_el_yaml_local_esta_completo(self, capsys):
        code, payload = self._run(ROOT / "config" / "garena.local.yaml", capsys)
        assert code == 0
        assert payload["listo"] is True

    def test_el_yaml_real_esta_capturado_pero_no_cobrable(self, capsys):
        code, payload = self._run(ROOT / "config" / "garena.yaml", capsys)
        assert code == 0
        assert payload["listo"] is True
        assert payload["cobrable"] is False
        assert set(payload["sin_verificar"]) >= {"refresh", "like"}
