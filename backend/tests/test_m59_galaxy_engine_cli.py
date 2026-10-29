"""M59 — galaxy_engine CLI tests.

They drive the CLI the way an operator would, through ``main(argv)``, and pin
the honesty rules: a blocked real observation exits non-zero, a lab observation
is tagged synthetic, and no command ever claims a real dispatch.
"""

from __future__ import annotations

import json

import pytest

from scripts import galaxy_engine


@pytest.fixture()
def home(tmp_path):
    return str(tmp_path / "likes999")


def _run(argv, capsys):
    code = galaxy_engine.main(argv)
    out = capsys.readouterr().out
    return code, json.loads(out) if out.strip() else {}


# --------------------------------------------------------------------------- #
# status / doctor
# --------------------------------------------------------------------------- #
def test_status_reports_blocked_and_dry_run(home, capsys):
    code, payload = _run(["--home", home, "status"], capsys)
    assert code == galaxy_engine.EXIT_OK
    assert payload["execution"]["dry_run"] is True
    assert payload["execution"]["active_provider"] == "simulated"
    assert payload["verdict"] == "bloqueado"
    assert payload["provider_readiness"]["ready_for_real_dispatch"] is False


def test_doctor_flags_provider_as_blocking(home, capsys):
    code, payload = _run(["--home", home, "doctor"], capsys)
    assert code == galaxy_engine.EXIT_BLOCKED
    assert "proveedor_autorizado" in payload["blocking_failures"]
    # Android is reported but not blocking on a non-Android host.
    names = {c["name"]: c for c in payload["checks"]}
    assert names["android"]["blocking"] is False


# --------------------------------------------------------------------------- #
# accounts
# --------------------------------------------------------------------------- #
def test_accounts_add_list_remove(home, capsys):
    code, payload = _run(
        ["--home", home, "accounts", "add", "ana", "--uid", "100000001", "--region", "BR"],
        capsys,
    )
    assert code == galaxy_engine.EXIT_OK and payload["ok"] is True

    code, payload = _run(["--home", home, "accounts", "list"], capsys)
    assert payload["count"] == 1
    assert payload["accounts"][0]["uid"] == "100000001"

    code, payload = _run(["--home", home, "accounts", "remove", "ana"], capsys)
    assert code == galaxy_engine.EXIT_OK and payload["ok"] is True


def test_accounts_add_rejects_invalid_uid(home, capsys):
    code, payload = _run(
        ["--home", home, "accounts", "add", "ana", "--uid", "abc"], capsys
    )
    assert code == galaxy_engine.EXIT_ERROR
    assert payload["code"] == "uid_invalido"


# --------------------------------------------------------------------------- #
# observe / report
# --------------------------------------------------------------------------- #
def test_observe_lab_is_synthetic_and_completes(home, capsys):
    code, payload = _run(
        ["--home", home, "observe", "--uid", "100000001", "--region", "BR", "--mode", "lab", "--ticks", "2"],
        capsys,
    )
    assert code == galaxy_engine.EXIT_OK
    assert payload["ok"] is True
    assert payload["synthetic"] is True
    assert len(payload["readings"]) == 2


def test_observe_real_is_blocked_when_no_source(home, capsys):
    code, payload = _run(
        ["--home", home, "observe", "--uid", "100000001", "--region", "BR", "--mode", "real"],
        capsys,
    )
    assert code == galaxy_engine.EXIT_BLOCKED
    assert payload["ok"] is False
    assert payload["code"] == "fuente_real_no_configurada"


def test_observe_rejects_non_numeric_uid(home, capsys):
    code, payload = _run(
        ["--home", home, "observe", "--uid", "no-numerico", "--mode", "lab"], capsys
    )
    assert code == galaxy_engine.EXIT_ERROR
    assert payload["code"] == "uid_invalido"


def test_report_after_observe_produces_files(home, capsys):
    _run(
        ["--home", home, "observe", "--uid", "100000001", "--region", "BR", "--mode", "lab"],
        capsys,
    )
    code, payload = _run(["--home", home, "report", "--latest"], capsys)
    assert code == galaxy_engine.EXIT_OK
    assert payload["ok"] is True
    assert "json" in payload["files"] and "markdown" in payload["files"]


def test_report_without_sessions_is_an_error(home, capsys):
    code, payload = _run(["--home", home, "report", "--latest"], capsys)
    assert code == galaxy_engine.EXIT_ERROR
    assert payload["code"] == "sin_sesiones"


# --------------------------------------------------------------------------- #
# tasks
# --------------------------------------------------------------------------- #
def test_tasks_after_observe_shows_a_completed_task(home, capsys):
    _run(
        ["--home", home, "observe", "--uid", "100000001", "--mode", "lab", "--ticks", "1"],
        capsys,
    )
    code, payload = _run(["--home", home, "tasks", "list"], capsys)
    assert payload["count"] >= 1
    assert payload["stats"].get("completada", 0) >= 1


def test_tasks_recover_runs_clean(home, capsys):
    code, payload = _run(["--home", home, "tasks", "recover"], capsys)
    assert code == galaxy_engine.EXIT_OK
    assert payload["ok"] is True


def test_no_command_claims_a_real_dispatch(home, capsys):
    """Every status-like output must keep dry-run honest."""
    _, payload = _run(["--home", home, "status"], capsys)
    assert payload["execution"]["dry_run"] is True
    assert "No envia likes" in payload["note"]
