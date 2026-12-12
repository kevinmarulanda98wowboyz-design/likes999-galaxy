from pathlib import Path


def test_adr0010_agents_and_runbook_exist():
    adr = Path("docs/adr/ADR-0010-ejecucion-sondas.md")
    runbook = Path("docs/wire/EJECUCION.md")
    agents = Path("AGENTS.md")
    turnstile = Path("tools/harvest/turnstile.py")

    assert adr.exists()
    assert runbook.exists()
    assert turnstile.exists()
    assert "ADR-0010" in agents.read_text(encoding="utf-8")
    assert "cf-turnstile-response" in turnstile.read_text(encoding="utf-8")
