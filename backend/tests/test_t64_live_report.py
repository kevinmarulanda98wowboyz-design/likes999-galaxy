"""T-64 — procedencia en el informe y `verificado_en` solo tras un 2xx real."""

from __future__ import annotations

import datetime as dt

import pytest

from app.guests import garena, live_report

WHEN = dt.datetime(2026, 3, 1, 12, 0, tzinfo=dt.timezone.utc)
LATER = dt.datetime(2026, 3, 2, 9, 30, tzinfo=dt.timezone.utc)


def _yaml(tmp_path, *, procedencia="repos", verificado_en=""):
    body = f'''version: 1
endpoints:
  refresh:
    estado: capturado
    procedencia: "{procedencia}"
    verificado_en: "{verificado_en}"
    modo: credencial
    host: "https://client.example"
    method: "POST"
    path: "/refresh"
    headers: {{}}
    body: {{}}
    response_fields: ["access_token"]
  like:
    estado: capturado
    procedencia: "{procedencia}"
    verificado_en: "{verificado_en}"
    host: "https://client.example"
    method: "POST"
    path: "/like"
    headers: {{}}
    body: {{}}
    response_fields: ["transaction_id"]
  profile:
    estado: capturado
    procedencia: "{procedencia}"
    verificado_en: "{verificado_en}"
    host: "https://read.example"
    method: "GET"
    path: "/profile"
    headers: {{}}
    body: {{}}
    response_fields: ["likes"]
  register:
    estado: pendiente
    procedencia: ""
    verificado_en: ""
    host: ""
    method: ""
    path: ""
    headers: {{}}
    body: {{}}
    response_fields: []
'''
    path = tmp_path / "garena.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def _initial(verified: bool) -> dict:
    return {
        name: {"procedencia": "repos", "verificado": verified, "verificado_en": ""}
        for name in ("refresh", "like", "profile")
    }


class TestMarkVerified:
    def test_a_real_2xx_fills_the_date_and_the_endpoint_counts(self, tmp_path):
        path = _yaml(tmp_path)
        assert garena.load_endpoints(path)["like"].verified is False

        assert (
            live_report.mark_verified(
                "like", result_status="aceptado", when=WHEN, path=path
            )
            is True
        )
        endpoint = garena.load_endpoints(path)["like"]
        assert endpoint.verificado_en == "2026-03-01T12:00:00+00:00"
        assert endpoint.verified is True
        # Solo el endpoint que contestó: los demás siguen sin verificar.
        assert garena.load_endpoints(path)["refresh"].verificado_en == ""

        # La fecha del primer 2xx no se reescribe en corridas posteriores.
        assert (
            live_report.mark_verified(
                "like", result_status="aceptado", when=LATER, path=path
            )
            is False
        )
        assert garena.load_endpoints(path)["like"].verificado_en == (
            "2026-03-01T12:00:00+00:00"
        )

    @pytest.mark.parametrize("status", ["fallido", "rechazado", "pendiente", "error", ""])
    def test_anything_but_a_2xx_leaves_the_yaml_untouched(self, tmp_path, status):
        path = _yaml(tmp_path)
        before = path.read_text(encoding="utf-8")
        assert (
            live_report.mark_verified("like", result_status=status, when=WHEN, path=path)
            is False
        )
        assert path.read_text(encoding="utf-8") == before


class TestReport:
    def test_a_order_on_unverified_endpoints_is_never_reported_confirmed(self):
        """Aunque el contador suba: la corrida que verifica no cobra."""
        report = live_report.build_report(
            order_id="go-live-1",
            uid="123456789",
            region="BR",
            solicitados=3,
            entregados=3,
            estado_adapter="aceptado",
            detalle="",
            contador_antes=100,
            contador_despues=103,
            procedencia_inicial=_initial(verified=False),
        )
        assert report["delta"] == 3
        assert report["confirmado_por_contador"] is True
        assert report["confirmado"] is False
        assert report["motivo_no_confirmado"] == "endpoint_no_verificado:refresh,like,profile"
        assert report["procedencia"] == {
            "refresh": "repos",
            "like": "repos",
            "profile": "repos",
        }

        # Con los mismos números y los endpoints ya verificados, sí confirma.
        verified = live_report.build_report(
            order_id="go-live-2",
            uid="123456789",
            region="BR",
            solicitados=3,
            entregados=3,
            estado_adapter="aceptado",
            detalle="",
            contador_antes=103,
            contador_despues=106,
            procedencia_inicial=_initial(verified=True),
        )
        assert verified["confirmado"] is True
        assert verified["motivo_no_confirmado"] == ""
