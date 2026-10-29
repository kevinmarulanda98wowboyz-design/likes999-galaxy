"""M61 — Guided session tests.

Drives the real module and the real CLI with a temporary home. Captures are
synthetic. Nothing contacts a network.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from synthetic_captures import SynthPacket, build_pcap  # noqa: E402

from app.guided_session import (  # noqa: E402
    SessionError,
    SessionStore,
    begin,
    enqueue_comparison,
    finish,
    record_step,
    session_hashes,
)
from app.task_queue import TaskQueue  # noqa: E402
from app.traffic_lab import sha256_file  # noqa: E402
from scripts import galaxy_engine  # noqa: E402

BASE = SynthPacket("10.0.0.2", "10.0.0.1", 50000, 443, "tcp", ts=100.0)


@pytest.fixture()
def store(tmp_path):
    return SessionStore(tmp_path)


@pytest.fixture()
def capture(tmp_path):
    p = tmp_path / "accion.pcap"
    p.write_bytes(build_pcap([BASE]))
    return p


def _run(capsys, argv):
    code = galaxy_engine.main(argv)
    out = capsys.readouterr().out
    return code, json.loads(out) if out.strip() else {}


# --------------------------------------------------------------------------- #
# Module
# --------------------------------------------------------------------------- #
def test_begin_creates_open_session(store):
    s = begin(store, "t1", uid="100000001", region="BR", client_version="1.0")
    assert s.state == "abierta"
    assert s.has_step("begin")
    assert store.exists("t1")


def test_begin_requires_uid(store):
    with pytest.raises(SessionError) as exc:
        begin(store, "t1")
    assert exc.value.code == "uid_requerido"


def test_begin_refuses_to_overwrite_without_resume(store):
    begin(store, "t1", uid="1")
    with pytest.raises(SessionError) as exc:
        begin(store, "t1", uid="1")
    assert exc.value.code == "ensayo_ya_existe"


def test_resume_continues_without_duplicating(store):
    s = begin(store, "t1", uid="1")
    record_step(store, s, "perfil_abierto")
    s2 = begin(store, "t1", uid="1", resume=True)
    assert s2.has_step("perfil_abierto")
    assert len(s2.events) == 2  # begin + perfil_abierto


def test_declared_steps_are_marked_declared(store):
    s = begin(store, "t1", uid="1")
    event, created = record_step(store, s, "pulsacion_like", detail="pulse")
    assert created and event.origin == "declarado_por_usuario"


def test_capture_step_is_observed_and_hashed(store, capture):
    s = begin(store, "t1", uid="1")
    event, _ = record_step(
        store, s, "capture",
        payload={"capture_path": str(capture), "sha256": sha256_file(capture)},
    )
    assert event.origin == "observado"
    assert session_hashes(s)[str(capture)] == sha256_file(capture)


def test_repeated_step_does_not_duplicate(store):
    s = begin(store, "t1", uid="1")
    _, first = record_step(store, s, "pulsacion_like")
    _, second = record_step(store, s, "pulsacion_like")
    assert first is True and second is False
    assert len([e for e in s.events if e.step == "pulsacion_like"]) == 1


def test_invalid_step_is_rejected(store):
    s = begin(store, "t1", uid="1")
    with pytest.raises(SessionError) as exc:
        record_step(store, s, "paso_inventado")
    assert exc.value.code == "paso_invalido"


def test_finish_closes_and_writes_forensic_record(store, tmp_path):
    s = begin(store, "t1", uid="1")
    record_step(store, s, "perfil_abierto")
    payload = finish(store, s, forensic_home=tmp_path)
    assert payload["state"] == "finalizada"
    assert (tmp_path / "sessions" / "records.jsonl").exists()


def test_cancel_marks_cancelled_and_keeps_events(store):
    s = begin(store, "t1", uid="1")
    record_step(store, s, "perfil_abierto")
    payload = finish(store, s, cancel=True)
    assert payload["state"] == "cancelada"
    assert len(payload["events"]) >= 2


def test_closed_session_refuses_more_steps(store):
    s = begin(store, "t1", uid="1")
    finish(store, s)
    with pytest.raises(SessionError) as exc:
        record_step(store, s, "pulsacion_like")
    assert exc.value.code == "ensayo_cerrado"


def test_declared_vs_observed_are_separated(store):
    s = begin(store, "t1", uid="1")
    record_step(store, s, "pulsacion_like")
    record_step(store, s, "contador_actualizado", payload={"likes": 150})
    d = s.to_dict()["declared_vs_observed"]
    assert "pulsacion_like" in d["declarado_por_usuario"]
    assert "contador_actualizado" in d["observado"]


def test_enqueue_comparison_is_idempotent(store, tmp_path):
    s = begin(store, "t1", uid="1")
    queue = TaskQueue(tmp_path / "tasks.db")
    _, first = enqueue_comparison(queue, s, control_sha="a" * 32, action_sha="b" * 32)
    _, second = enqueue_comparison(queue, s, control_sha="a" * 32, action_sha="b" * 32)
    assert first is True and second is False


def test_load_missing_session_raises(store):
    with pytest.raises(SessionError) as exc:
        store.load("no-existe")
    assert exc.value.code == "ensayo_inexistente"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def test_cli_full_flow(capsys, tmp_path, capture):
    home = str(tmp_path / "h")
    _, b = _run(capsys, ["--home", home, "session", "begin", "--trial", "t1", "--uid", "1", "--region", "BR"])
    assert b["ok"] and b["session"]["state"] == "abierta"
    _, p = _run(capsys, ["--home", home, "session", "perfil_abierto", "--trial", "t1"])
    assert p["event"]["origin"] == "declarado_por_usuario"
    _, c = _run(capsys, ["--home", home, "session", "capture", "--trial", "t1", "--path", str(capture)])
    assert c["event"]["payload"]["sha256"] == sha256_file(capture)
    _, k = _run(capsys, ["--home", home, "session", "contador_actualizado", "--trial", "t1", "--likes", "150"])
    assert k["ok"]
    _, f = _run(capsys, ["--home", home, "session", "finish", "--trial", "t1"])
    assert f["session"]["state"] == "finalizada"


def test_cli_begin_duplicate_fails(capsys, tmp_path):
    home = str(tmp_path / "h")
    _run(capsys, ["--home", home, "session", "begin", "--trial", "t1", "--uid", "1"])
    code, out = _run(capsys, ["--home", home, "session", "begin", "--trial", "t1", "--uid", "1"])
    assert code == 1 and out["code"] == "ensayo_ya_existe"


def test_cli_capture_requires_existing_file(capsys, tmp_path):
    home = str(tmp_path / "h")
    _run(capsys, ["--home", home, "session", "begin", "--trial", "t1", "--uid", "1"])
    code, out = _run(capsys, ["--home", home, "session", "capture", "--trial", "t1", "--path", "/no/existe.pcap"])
    assert code == 1 and out["code"] == "archivo_inexistente"


def test_cli_list_shows_session(capsys, tmp_path):
    home = str(tmp_path / "h")
    _run(capsys, ["--home", home, "session", "begin", "--trial", "t1", "--uid", "1"])
    _, out = _run(capsys, ["--home", home, "session", "list"])
    assert "t1" in out["sessions"]


def test_cli_diagnose_from_session(capsys, tmp_path):
    home = str(tmp_path / "h")
    _run(capsys, ["--home", home, "session", "begin", "--trial", "t1", "--uid", "1", "--region", "BR"])
    _run(capsys, ["--home", home, "session", "pulsacion_like", "--trial", "t1"])
    _run(capsys, ["--home", home, "session", "contador_actualizado", "--trial", "t1", "--likes", "150"])
    code, out = _run(capsys, ["--home", home, "diagnose", "--session", "t1"])
    assert code == 0 and out["ok"]
    codes = {d["code"] for d in out["discrepancies"]}
    assert "D09_EVENTO_UI_SIN_CAMBIO" in codes  # declared press, single read
    assert "D11_FUENTE_REAL_NO_CONFIGURADA" in codes


def test_cli_diagnose_standalone_context(capsys, tmp_path):
    code, out = _run(
        capsys,
        ["--home", str(tmp_path / "h"), "diagnose", "--region", "BR", "--returned-region", "SAC",
         "--http-status", "200", "--app-error", "rate_limit"],
    )
    assert code == 0
    codes = {d["code"] for d in out["discrepancies"]}
    assert "D03_REGION_DECLARADA_DISTINTA" in codes
    assert "D06_HTTP_OK_CON_ERROR_APLICACION" in codes
