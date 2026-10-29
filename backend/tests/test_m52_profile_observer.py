"""M52 tests: the persistent profile observer, its store and its reports.

These exercise the *real* code paths: a real :class:`ForensicStore` on disk, a
real loopback profile sandbox behind a real ``HttpProfileSource``, real state
files and a real PID file. Nothing is mocked except the clock, where a fixed
clock is needed to make timings deterministic.
"""

from __future__ import annotations

import datetime as dt
import json
import os

import pytest

from app.forensic_store import (
    GENESIS_HASH,
    ForensicStore,
    SCHEMA_VERSION,
    sanitise_payload,
    verify_file,
)
from app.profile_observer import (
    MAX_INTERVAL_SECONDS,
    MIN_INTERVAL_SECONDS,
    OBSERVER_VERSION,
    Command,
    ObserverConfig,
    ObserverMode,
    ObserverState,
    ProfileObserver,
    SessionPaths,
    check_liveness,
    render_report_markdown,
)
from app.profile_readings import ReadingStatus, reading_from_fetch


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _observer(tmp_path, *, likes=1000, mode=ObserverMode.LAB, uid="100000001", **kw):
    config = ObserverConfig(
        uid=uid, region="BR", mode=mode, interval_seconds=15, lab_initial_likes=likes, **kw
    )
    return ProfileObserver(SessionPaths(tmp_path / "session"), config)


# --------------------------------------------------------------------------- #
# Forensic store
# --------------------------------------------------------------------------- #
def test_store_appends_and_verifies(tmp_path):
    store = ForensicStore(tmp_path / "r.jsonl")
    store.open()
    store.append("a", session_id="s", at="2026-10-27T00:00:00Z", payload={"x": 1})
    store.append("b", session_id="s", at="2026-10-27T00:00:01Z", payload={"x": 2})
    report = store.verify()
    assert report.ok and report.records == 2
    records = store.records()
    assert [r.seq for r in records] == [1, 2]
    assert records[0].prev_hash == GENESIS_HASH
    assert records[1].prev_hash == records[0].hash


def test_store_detects_tampering(tmp_path):
    path = tmp_path / "r.jsonl"
    store = ForensicStore(path)
    store.open()
    store.append("a", session_id="s", at="2026-10-27T00:00:00Z", payload={"likes": 1})
    store.append("b", session_id="s", at="2026-10-27T00:00:01Z", payload={"likes": 2})
    lines = path.read_text(encoding="utf-8").splitlines()
    obj = json.loads(lines[1])
    obj["likes"] = 9999
    lines[1] = json.dumps(obj)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    report = verify_file(path)
    assert not report.ok
    assert report.first_bad_seq == 2


def test_store_detects_reordered_records(tmp_path):
    path = tmp_path / "r.jsonl"
    store = ForensicStore(path)
    store.open()
    for i in range(3):
        store.append("e", session_id="s", at=f"2026-10-27T00:00:0{i}Z", payload={"i": i})
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([lines[0], lines[2], lines[1]]) + "\n", encoding="utf-8")
    report = verify_file(path)
    assert not report.ok


def test_store_recovers_from_torn_final_line(tmp_path):
    path = tmp_path / "r.jsonl"
    store = ForensicStore(path)
    store.open()
    store.append("a", session_id="s", at="2026-10-27T00:00:00Z", payload={"x": 1})
    # Simulate a crash mid-write: a truncated JSON object with no newline.
    with open(path, "a", encoding="utf-8") as fh:
        fh.write('{"schema":1,"seq":2,"event_type":"b","at":"2026-10-2')
    report = verify_file(path)
    # The intact record survives; the torn line is quarantined, not parsed.
    assert report.records == 1
    assert report.quarantined_lines == (2,)
    resumed = ForensicStore(path)
    resumed.open()
    rec = resumed.append("c", session_id="s", at="2026-10-27T00:00:02Z", payload={"x": 3})
    assert rec.seq == 2  # continues the chain, no rewrite of history


def test_store_collapses_injection_characters(tmp_path):
    store = ForensicStore(tmp_path / "r.jsonl")
    store.open()
    payload = sanitise_payload(
        {"uid": "1000\nFAKE", "note": "a\u0085b\u2028c\u2029d\ufeffe"}
    )
    assert "\n" not in payload["uid"]
    assert payload["note"] == "a b c d e"
    rec = store.append("e", session_id="s", at="2026-10-27T00:00:00Z", payload=payload)
    raw = (tmp_path / "r.jsonl").read_text(encoding="utf-8")
    assert raw.count("\n") == 1  # exactly one record, one newline


def test_store_redacts_secrets_before_persisting(tmp_path):
    path = tmp_path / "r.jsonl"
    store = ForensicStore(path)
    store.open()
    store.append(
        "e",
        session_id="s",
        at="2026-10-27T00:00:00Z",
        payload={"api_key": "sk-super-secret-value", "note": "Authorization: Bearer abcdefghijklmnopqrstuvwxyz012345"},
    )
    raw = path.read_text(encoding="utf-8")
    assert "sk-super-secret-value" not in raw
    assert "abcdefghijklmnopqrstuvwxyz012345" not in raw
    assert "<redactado>" in raw


def test_store_reserved_keys_cannot_be_overwritten(tmp_path):
    store = ForensicStore(tmp_path / "r.jsonl")
    store.open()
    rec = store.append(
        "real_event",
        session_id="s",
        at="2026-10-27T00:00:00Z",
        payload={"seq": 999, "hash": "deadbeef", "event_type": "forged"},
    )
    assert rec.seq == 1
    assert rec.event_type == "real_event"
    assert rec.payload["campo_seq"] == 999
    assert store.verify().ok


def test_store_manifest_reports_chain(tmp_path):
    store = ForensicStore(tmp_path / "r.jsonl")
    store.open()
    store.append("a", session_id="s", at="2026-10-27T00:00:00Z", payload={})
    manifest = store.manifest()
    assert manifest["schema_version"] == SCHEMA_VERSION
    assert manifest["records"] == 1 and manifest["chain_ok"] is True


# --------------------------------------------------------------------------- #
# Reading normalization
# --------------------------------------------------------------------------- #
def test_reading_from_fetch_marks_sample_as_not_real(tmp_path):
    observer = _observer(tmp_path)
    reading = observer.snapshot()
    assert reading.provenance.value == "sample"
    assert reading.status is ReadingStatus.VALIDA
    assert reading.is_usable and not reading.is_real


def test_reading_missing_counter_is_none_not_zero(tmp_path):
    from app.profile_sandbox import ProfileSandbox, ProfileSandboxState
    from app.profile_source import HttpProfileSource
    from app.catalog import ItemCatalog

    state = ProfileSandboxState(uid="100000001", likes=0, region="BR", mode="missing_counter")
    catalog = ItemCatalog.from_bytes(b'{"version":"t","items":[]}')
    with ProfileSandbox(state) as sandbox:
        source = HttpProfileSource(base_url=sandbox.base_url, api_key=state.api_key, catalog=catalog)
        fetch = source.fetch("100000001", "BR")
        reading = reading_from_fetch(fetch, target_uid="100000001", returns_real_data=True)
    assert reading.likes is None
    assert reading.status is ReadingStatus.SIN_DATO


def test_reading_http200_with_error_body_is_not_a_reading(tmp_path):
    from app.profile_sandbox import ProfileSandbox, ProfileSandboxState
    from app.profile_source import HttpProfileSource
    from app.catalog import ItemCatalog

    state = ProfileSandboxState(uid="100000001", region="BR", mode="error_body")
    catalog = ItemCatalog.from_bytes(b'{"version":"t","items":[]}')
    with ProfileSandbox(state) as sandbox:
        source = HttpProfileSource(base_url=sandbox.base_url, api_key=state.api_key, catalog=catalog)
        fetch = source.fetch("100000001", "BR")
        reading = reading_from_fetch(fetch, target_uid="100000001", returns_real_data=True)
    assert not reading.is_usable
    assert reading.likes is None


def test_reading_identity_mismatch_is_flagged(tmp_path):
    from app.profile_sandbox import ProfileSandbox, ProfileSandboxState
    from app.profile_source import HttpProfileSource
    from app.catalog import ItemCatalog

    state = ProfileSandboxState(uid="100000001", region="BR", mode="wrong_account")
    catalog = ItemCatalog.from_bytes(b'{"version":"t","items":[]}')
    with ProfileSandbox(state) as sandbox:
        source = HttpProfileSource(base_url=sandbox.base_url, api_key=state.api_key, catalog=catalog)
        fetch = source.fetch("100000001", "BR")
        reading = reading_from_fetch(fetch, target_uid="100000001", returns_real_data=True)
    assert reading.identity_mismatch
    assert not reading.is_usable


# --------------------------------------------------------------------------- #
# Observer lifecycle and state
# --------------------------------------------------------------------------- #
def test_selftest_passes_offline(tmp_path):
    result = _observer(tmp_path).selftest()
    assert result["ok"], result
    assert all(c["ok"] for c in result["checks"])
    assert result["state"] == ObserverState.PREPARADO.value


def test_selftest_does_not_write_records_file(tmp_path):
    observer = _observer(tmp_path)
    observer.selftest()
    assert not observer.paths.records.exists()


def test_state_is_preparado_before_start(tmp_path):
    observer = _observer(tmp_path)
    assert observer.status()["state"] == ObserverState.PREPARADO.value


def test_start_writes_pid_and_state(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    liveness = check_liveness(observer.paths)
    assert liveness.alive and liveness.pid == os.getpid()
    assert observer.status()["state"] == ObserverState.LABORATORIO_LISTO.value
    assert observer.paths.state.exists()


def test_lab_state_is_laboratorio_listo_not_esperando_prueba(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    observer.snapshot()
    # Even with a valid reading, a lab source must never claim a real test.
    assert observer.status()["state"] == ObserverState.LABORATORIO_LISTO.value


def test_real_mode_without_source_is_bloqueado(tmp_path, set_setting):
    set_setting("profile_api_base_url", "")
    set_setting("profile_api_key", "")
    observer = _observer(tmp_path, mode=ObserverMode.REAL)
    observer.start()
    assert observer.status()["state"] == ObserverState.BLOQUEADO_SIN_FUENTE_REAL.value


def test_interrupted_session_is_distinct_from_stopped(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    # Simulate a crash: the PID no longer belongs to a live process.
    observer.paths.pid.write_text(
        json.dumps({"pid": 999_999_999, "hostname": __import__("socket").gethostname(), "runtime": "linux"}),
        encoding="utf-8",
    )
    fresh = _observer(tmp_path)
    state = fresh.status()["state"]
    assert state == ObserverState.SESION_INTERRUMPIDA.value
    assert state != ObserverState.DETENIDO.value


def test_resume_continues_chain_without_duplicates(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    observer.snapshot()
    seq_before = observer.store.manifest()["last_seq"]
    observer.resume()
    manifest = observer.store.manifest()
    assert manifest["chain_ok"] is True
    assert manifest["last_seq"] > seq_before
    types = [r.event_type for r in observer.store.records()]
    assert types.count("session_resume") == 1


def test_stop_is_safe_and_removes_pid(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    observer.stop()
    assert not observer.paths.pid.exists()
    assert observer.status()["state"] == ObserverState.DETENIDO.value
    assert observer.store.manifest()["chain_ok"] is True


def test_stop_is_idempotent(tmp_path):
    """A second STOP (control channel + daemon finally) must not duplicate records."""
    observer = _observer(tmp_path)
    observer.start()
    observer.snapshot()
    observer.stop()
    observer.stop()
    types = [r.event_type for r in observer.store.records()]
    assert types.count("session_stop") == 1
    assert observer.store.verify().ok


def test_status_never_claims_alive_from_a_dead_pid(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    observer.paths.pid.write_text(
        json.dumps({"pid": 999_999_999, "hostname": __import__("socket").gethostname(), "runtime": "linux"}),
        encoding="utf-8",
    )
    status = _observer(tmp_path).status()
    assert status["liveness"]["alive"] is False
    assert status["state"] != ObserverState.EJECUTANDO.value


def test_status_reports_readings_from_store_in_fresh_process(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    observer.snapshot()
    observer.snapshot()
    fresh = _observer(tmp_path)
    status = fresh.status()
    assert status["readings"] == 2
    assert status["last_reading"] is not None


def test_started_at_survives_a_separate_process_command(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    observer.snapshot()
    fresh = _observer(tmp_path)
    fresh.snapshot()  # a different "process" writes state again
    persisted = json.loads((tmp_path / "session" / "state.json").read_text(encoding="utf-8"))
    assert persisted["started_at"] is not None


# --------------------------------------------------------------------------- #
# Marks and correlation through the observer
# --------------------------------------------------------------------------- #
def test_marks_are_recorded_and_ordered(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    observer.mark_start()
    observer.snapshot()
    observer.mark_end()
    marks = json.loads((tmp_path / "session" / "marks.json").read_text(encoding="utf-8"))
    assert marks["mark_start"] < marks["mark_end"]
    types = [r.event_type for r in observer.store.records()]
    assert "mark_start" in types and "mark_end" in types


def test_lab_authority_change_is_observed_and_not_confirmed(tmp_path):
    observer = _observer(tmp_path, likes=1000)
    observer.start()
    observer.mark_start()
    observer.snapshot()
    observer.lab_set_likes(1250)
    observer.snapshot()
    observer.mark_end()
    report = observer.report()
    corr = report["correlation"]
    assert corr["net_delta"] == 250
    # A movement near the window is a correlation, never a confirmed delivery.
    assert corr["verdict"] in ("correlacion_temporal", "cambio_observado")
    assert corr["verdict"] not in ("confirmacion_independiente", "evidencia_de_proveedor")
    assert "causalidad_no_demostrada" in corr["labels"] or "correlacion_temporal" in corr["labels"]


def test_lab_set_likes_refused_in_real_mode(tmp_path):
    observer = _observer(tmp_path, mode=ObserverMode.REAL)
    with pytest.raises(ValueError):
        observer.lab_set_likes(500)


def test_lab_set_likes_rejects_invalid_value(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    with pytest.raises(ValueError):
        observer.lab_set_likes(-1)
    with pytest.raises(ValueError):
        observer.lab_set_likes("many")


def test_report_writes_json_and_markdown(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    observer.mark_start()
    observer.snapshot()
    observer.lab_set_likes(1030)
    observer.snapshot()
    observer.mark_end()
    report = observer.report()
    files = report["report_files"]
    assert os.path.exists(files["json"]) and os.path.exists(files["markdown"])
    md = open(files["markdown"], encoding="utf-8").read()
    assert "El observador solo lee" in md
    assert render_report_markdown(report).startswith("# Informe de observacion")


def test_report_honesty_block_says_no_dispatch(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    observer.snapshot()
    report = observer.report()
    assert report["honesty"]["dispatch_performed"] is False


# --------------------------------------------------------------------------- #
# Rate limiting and backoff
# --------------------------------------------------------------------------- #
def test_interval_is_floored(tmp_path):
    config = ObserverConfig(uid="100000001", region="BR", interval_seconds=1)
    assert config.normalised_interval() == MIN_INTERVAL_SECONDS


def test_backoff_grows_on_errors_and_resets(tmp_path):
    observer = _observer(tmp_path)
    base = observer.next_interval()
    observer._consecutive_errors = 1
    assert observer.next_interval() > base
    observer._consecutive_errors = 99
    assert observer.next_interval() <= MAX_INTERVAL_SECONDS
    observer._consecutive_errors = 0
    assert observer.next_interval() == base


def test_run_bounded_ticks_records_readings(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    observer.run(max_ticks=3, sleep=lambda _s: None)
    assert len([r for r in observer.store.records() if r.event_type == "reading"]) == 3


def test_stop_flag_halts_the_loop(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    (observer.paths.control / "stop.flag").write_text("stop", encoding="utf-8")
    assert observer.should_continue() is False


def test_control_file_command_is_answered(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    cmd = observer.paths.control / "cmd-1-SNAPSHOT.json"
    cmd.write_text(json.dumps({"command": "SNAPSHOT"}), encoding="utf-8")
    observer._drain_control()
    results = list(observer.paths.control.glob("result-*.json"))
    assert results, "el daemon debe responder al comando"
    payload = json.loads(results[0].read_text(encoding="utf-8"))
    assert payload["reading"]["likes"] == 1000
    assert not cmd.exists()


def test_control_file_unknown_command_reports_error(tmp_path):
    observer = _observer(tmp_path)
    observer.start()
    cmd = observer.paths.control / "cmd-1-NONSENSE.json"
    cmd.write_text(json.dumps({"command": "NONSENSE"}), encoding="utf-8")
    observer._drain_control()
    result = json.loads(next(observer.paths.control.glob("result-*.json")).read_text(encoding="utf-8"))
    assert "error" in result


# --------------------------------------------------------------------------- #
# CLI dispatch (in-process, no daemon)
# --------------------------------------------------------------------------- #
def test_cli_selftest_exit_code(tmp_path):
    from scripts.profile_observer import main

    assert main(["SELFTEST", "--dir", str(tmp_path / "s")]) == 0


def test_cli_start_foreground_then_status(tmp_path):
    from scripts.profile_observer import main

    d = str(tmp_path / "s")
    assert main(["START", "--dir", d, "--uid", "100000001", "--region", "BR", "--foreground"]) == 0
    assert main(["STATUS", "--dir", d, "--uid", "100000001"]) == 0


def test_cli_snapshot_requires_uid(tmp_path):
    from scripts.profile_observer import main

    assert main(["SNAPSHOT", "--dir", str(tmp_path / "s")]) == 2


def test_cli_unknown_command_is_error(tmp_path):
    from scripts.profile_observer import main

    with pytest.raises(SystemExit):
        main(["BOGUS", "--dir", str(tmp_path / "s")])


# --------------------------------------------------------------------------- #
# Command enum coverage
# --------------------------------------------------------------------------- #
def test_all_required_commands_exist():
    for name in (
        "START", "STATUS", "SNAPSHOT", "MARK_START", "MARK_END",
        "STOP", "REPORT", "SELFTEST",
    ):
        assert name in {c.value for c in Command}


def test_handle_rejects_unknown_command(tmp_path):
    observer = _observer(tmp_path)
    with pytest.raises(ValueError):
        observer.handle("NOPE")


def test_observer_version_is_declared():
    assert OBSERVER_VERSION and OBSERVER_VERSION[0].isdigit()
