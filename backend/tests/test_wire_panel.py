"""ADR-0011 — captura autenticada de panel.

La cookie es del operador; el contrato decide la superficie. Un GET de lectura
no gasta cupo y el envío real se limita a uno por sesión.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.wire.contracts import SurfaceContract, load_surface_contracts
from app.wire.panel import (
    PanelAuth,
    PanelCaptureSession,
    capture,
    fetch_csrf_token,
    redact_text,
)
from app.wire.quota import Quota


class FakeResponse:
    def __init__(self, status: int = 200, text: str = "{}") -> None:
        self.status_code = status
        self.text = text
        self.headers = {"content-type": "application/json"}


class FakeTransport:
    def __init__(self, *responses: FakeResponse) -> None:
        self.responses = list(responses) or [FakeResponse()]
        self.calls: list[dict] = []

    def __call__(self, method: str, url: str, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        return self.responses.pop(0)


def _surface(**overrides) -> SurfaceContract:
    data = {
        "name": "likeffbr_panel",
        "host": "likeff.com.br",
        "url": "https://likeff.com.br/painel/autolike/novo",
        "method": "POST",
        "auth": "session_cookie",
        "limite_dia": 1,
        "region_soportada": ("BR",),
        "provenance": "pendiente",
    }
    data.update(overrides)
    return SurfaceContract(**data)


def _auth() -> PanelAuth:
    return PanelAuth("session_cookie", "azul_sessao=operador", "explicita")


def test_session_cookie_is_sent_and_never_leaks() -> None:
    transport = FakeTransport(FakeResponse(200, '{"ok":true}'))
    result = capture(_surface(), _auth(), transport=transport)

    assert result.ok
    assert transport.calls[0]["headers"]["Cookie"] == "azul_sessao=operador"
    assert result.auth_kind == "session_cookie"
    rendered = json.dumps(result.to_dict(), ensure_ascii=False)
    assert "azul_sessao=operador" not in rendered
    assert "<REDACTADO>" in rendered


def test_get_reads_are_free_and_only_one_send_is_allowed(tmp_path: Path) -> None:
    quota = Quota(tmp_path)
    transport = FakeTransport(
        FakeResponse(200, "lectura"),
        FakeResponse(200, "lectura"),
        FakeResponse(200, "lectura"),
        FakeResponse(200, '{"ok":true}'),
    )
    session = PanelCaptureSession(_surface(), _auth(), quota=quota, transport=transport)

    for _ in range(3):
        assert session.get("/painel/autolike").ok
    assert quota.used("likeffbr_panel") == 0

    first = session.send("/painel/autolike/novo", form_body={"uid": "449151906", "regiao": "BR"})
    assert first.ok
    assert quota.used("likeffbr_panel") == 1

    second = session.send("/painel/autolike/novo", form_body={"uid": "449151906", "regiao": "BR"})
    assert second.error == "un_envio_por_prueba"
    assert quota.used("likeffbr_panel") == 1
    assert len(transport.calls) == 4


def test_csrf_is_read_from_a_free_get_and_sent_as_a_form_field() -> None:
    transport = FakeTransport(
        FakeResponse(200, '<form><input type="hidden" name="_csrf" value="tok-123"></form>'),
        FakeResponse(200, '{"ok":true}'),
    )
    token, field = fetch_csrf_token(_surface(), _auth(), url="/painel/autolike", transport=transport)
    assert (token, field) == ("tok-123", "_csrf")

    capture(
        _surface(),
        _auth(),
        url="/painel/autolike/novo",
        form_body={"uid": "449151906", "regiao": "BR", "_csrf": token},
        transport=transport,
    )
    assert transport.calls[1]["data"]["_csrf"] == "tok-123"
    assert transport.calls[0]["method"] == "GET"


def test_401_marks_the_cookie_as_needs_relink() -> None:
    class Vault:
        marked = ""

        def mark_session_cookie_relink(self, surface: str) -> None:
            self.marked = surface

    vault = Vault()
    result = capture(_surface(), _auth(), transport=FakeTransport(FakeResponse(401)), vault=vault)

    assert result.needs_relink
    assert result.error == "needs_relink"
    assert vault.marked == "likeffbr_panel"


def test_contract_accepts_session_cookie_and_keeps_the_observed_route(tmp_path: Path) -> None:
    contract = tmp_path / "mirror.surfaces.yaml"
    contract.write_text(
        """
superficies:
  - nombre: likeffbr_panel
    procedencia: pendiente
    habilitado_cobro: false
    host: likeff.com.br
    metodo: POST
    url: https://likeff.com.br/painel/autolike/novo
    auth: session_cookie
    titularidad: operador
    limite_dia: 1
    region_soportada: [BR]
""".strip(),
        encoding="utf-8",
    )
    surface = load_surface_contracts(contract)[0]

    assert surface.auth == "session_cookie"
    assert surface.url == "https://likeff.com.br/painel/autolike/novo"
    assert surface.limite_dia == 1
    assert surface.can_charge() is False


def test_evidence_records_the_operator_without_the_cookie(tmp_path: Path) -> None:
    session = PanelCaptureSession(
        _surface(),
        _auth(),
        transport=FakeTransport(FakeResponse(200, '<html>panel</html>')),
        evidence_root=str(tmp_path),
        write_evidence=True,
        operador="kevin",
    )

    result = session.get("/painel/autolike")
    assert result.evidence_dir
    meta = Path(result.evidence_dir) / "meta.yaml"
    request = Path(result.evidence_dir) / "request.curl"
    assert "operador: kevin" in meta.read_text(encoding="utf-8")
    assert "azul_sessao=operador" not in request.read_text(encoding="utf-8")
    assert "<REDACTADO>" in request.read_text(encoding="utf-8")


def test_redaction_removes_tokens_from_json_headers_and_html() -> None:
    text = (
        '{"access_token":"secreto","Cookie":"azul_sessao=secreto","ok":true}'
        '<input type="hidden" name="_csrf" value="csrf-secreto">'
        '<meta name="csrf-token" content="meta-secreto">'
    )
    redacted = redact_text(text)

    assert "secreto" not in redacted
    assert redacted.count("<REDACTADO>") >= 4


def test_redaction_keeps_already_redacted_curl_intact() -> None:
    curl = (
        "curl -sS -X POST \\\n"
        "  https://likeff.com.br/painel/autolike/novo \\\n"
        "  -H 'Cookie: <REDACTADO>' \\\n"
        "  --data-raw 'uid=449151906&regiao=BR&_csrf=<REDACTADO>'"
    )

    assert redact_text(curl) == curl
