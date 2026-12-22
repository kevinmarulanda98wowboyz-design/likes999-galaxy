"""Entrada de T-08: el mapa de endpoints manda y lo PENDIENTE falla cerrado."""

from __future__ import annotations

import pytest

from app.guests import garena


def _map(tmp_path, **overrides):
    base = {
        "version": 1,
        "endpoints": {
            "refresh": {"estado": "pendiente"},
            "like": {"estado": "pendiente"},
            "profile": {"estado": "pendiente"},
        },
    }
    for name, data in overrides.items():
        base["endpoints"][name].update(data)
    path = tmp_path / "garena.yaml"
    import yaml

    path.write_text(yaml.safe_dump(base), encoding="utf-8")
    return path


CAPTURED = {
    "estado": "capturado",
    "host": "https://gw.example.test",
    "method": "POST",
    "path": "/v1/like",
    "headers": {"Authorization": "Bearer {access_token}"},
    "body": {"uid": "{target_uid}", "region": "{region}"},
    "response_fields": ["txn_id"],
}


class TestPendingEndpoints:
    def test_el_mapa_del_repositorio_marca_lo_verificado(self):
        status = garena.endpoints_status()
        for name in ("refresh", "like", "profile"):
            assert status[name]["estado"] == "capturado"
            assert status[name]["procedencia"] == "repos"
        assert status["like"]["verificado"] is True
        for name in ("refresh", "profile"):
            assert status[name]["verificado"] is False

    def test_un_endpoint_pendiente_no_se_llama(self, tmp_path):
        path = _map(tmp_path)
        with pytest.raises(garena.EndpointPending) as exc:
            garena.endpoint("like", path=path)
        assert "PENDIENTE" in str(exc.value)
        assert "estado:capturado" in exc.value.missing

    def test_sin_fichero_todo_es_pendiente(self, tmp_path):
        missing = tmp_path / "no-existe.yaml"
        assert garena.load_endpoints(missing)["like"].missing()

    def test_un_host_con_credenciales_se_rechaza(self, tmp_path):
        path = _map(tmp_path, like={**CAPTURED, "host": "https://u:p@gw.example.test"})
        with pytest.raises(garena.EndpointPending):
            garena.endpoint("like", path=path)

    def test_sin_https_se_rechaza(self, tmp_path):
        path = _map(tmp_path, like={**CAPTURED, "host": "http://gw.example.test"})
        with pytest.raises(garena.EndpointPending) as exc:
            garena.endpoint("like", path=path)
        assert "host(https)" in exc.value.missing


class TestCapturedEndpoints:
    def test_un_endpoint_capturado_se_lee(self, tmp_path):
        path = _map(tmp_path, like=CAPTURED)
        ep = garena.endpoint("like", path=path)
        assert ep.captured
        assert ep.method == "POST"
        assert ep.path == "/v1/like"

    def test_la_plantilla_se_rellena_sin_filtrar_tokens(self, tmp_path):
        values = {"access_token": "T", "target_uid": "123", "region": "BR"}
        rendered = garena.render_template(
            {"Authorization": "Bearer {access_token}", "uid": "{target_uid}"}, values
        )
        assert rendered == {"Authorization": "Bearer T", "uid": "123"}

    def test_un_marcador_desconocido_falla(self):
        with pytest.raises(garena.EndpointTemplateError):
            garena.render_template({"x": "{cookie}"}, {"cookie": "p"})

    def test_un_marcador_sin_valor_falla(self):
        with pytest.raises(garena.EndpointTemplateError):
            garena.render_template({"x": "{region}"}, {})


class TestClientFailsClosed:
    def test_el_cliente_no_abre_socket_si_esta_pendiente(self, tmp_path):
        path = _map(tmp_path)
        client = garena.GarenaClient(endpoints_path=path)
        with pytest.raises(garena.EndpointPending):
            client.send_like("token", "123", "BR")

    def test_el_cliente_lee_la_forma_del_yaml(self, tmp_path):
        path = _map(tmp_path, like=CAPTURED)
        seen: dict = {}

        def handler(request):  # httpx.MockTransport handler
            import httpx

            seen["url"] = str(request.url)
            seen["auth"] = request.headers.get("authorization")
            return httpx.Response(200, json={"txn_id": "abc"})

        import httpx

        client = garena.GarenaClient(
            endpoints_path=path, transport=httpx.MockTransport(handler)
        )
        response = client.send_like("TOKEN", "987654321", "BR")
        assert response.field("txn_id") == "abc"
        assert seen["url"] == "https://gw.example.test/v1/like"
        assert seen["auth"] == "Bearer TOKEN"
