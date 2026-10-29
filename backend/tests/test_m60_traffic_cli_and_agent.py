"""M60 — CLI and Client Observer tests.

Drives the real command line with synthetic captures and a temporary home, so
the task queue and the forensic records are exercised for real. No network, no
Free Fire, no real capture.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from synthetic_captures import SynthPacket, build_pcap, build_pcapng  # noqa: E402

from app.android_agent import AndroidAgent, VisibleError, CaptureLink  # noqa: E402
from app.traffic_lab import load_capture  # noqa: E402
from scripts import android_agent as agent_cli  # noqa: E402
from scripts import traffic_lab_cli  # noqa: E402

BASE = SynthPacket("10.0.0.2", "10.0.0.1", 50000, 443, "tcp", ts=100.0)
NEW = SynthPacket("10.0.0.2", "34.0.0.9", 50100, 5228, "tcp", ts=100.4)
DNS = SynthPacket("10.0.0.2", "8.8.8.8", 50001, 53, "udp", ts=100.5, dns_name="ff.example")


@pytest.fixture()
def captures(tmp_path):
    control = tmp_path / "control.pcap"
    action = tmp_path / "action.pcap"
    control.write_bytes(build_pcap([BASE]))
    action.write_bytes(build_pcap([BASE, NEW, DNS]))
    return control, action


def _run(capsys, argv):
    code = traffic_lab_cli.main(argv)
    out = capsys.readouterr().out
    return code, json.loads(out) if out.strip() else {}


# --------------------------------------------------------------------------- #
# traffic_lab_cli
# --------------------------------------------------------------------------- #
def test_analyze_reports_connections(capsys, tmp_path, captures):
    _, action = captures
    code, payload = _run(capsys, ["--home", str(tmp_path / "h"), "analyze", "--pcap", str(action)])
    assert code == 0 and payload["ok"] is True
    assert len(payload["connections"]) == 3
    assert payload["capture"]["dns_names"] == ["ff.example"]


def test_analyze_rejects_bad_file(capsys, tmp_path):
    bad = tmp_path / "basura.pcap"
    bad.write_bytes(b"NOTAPCAP" + b"\x00" * 40)
    code, payload = _run(capsys, ["--home", str(tmp_path / "h"), "analyze", "--pcap", str(bad)])
    assert code == 1 and payload["ok"] is False
    assert payload["code"] == "formato_no_soportado"


def test_compare_writes_reports_and_enqueues_task(capsys, tmp_path, captures):
    control, action = captures
    home = tmp_path / "h"
    code, payload = _run(
        capsys,
        [
            "--home", str(home), "compare",
            "--control", str(control), "--action", str(action),
            "--trial", "t1", "--mark", "100.3:pulsar", "--out", str(tmp_path / "r"),
        ],
    )
    assert code == 0 and payload["ok"] is True
    assert Path(payload["files"]["json"]).exists()
    assert Path(payload["files"]["markdown"]).exists()
    # the forensic record was written for the trial
    records = home / "traffic_lab" / "records.jsonl"
    assert records.exists()
    assert "t1" in records.read_text(encoding="utf-8")


def test_compare_is_idempotent(capsys, tmp_path, captures):
    control, action = captures
    home = tmp_path / "h"
    argv = [
        "--home", str(home), "compare",
        "--control", str(control), "--action", str(action),
        "--trial", "t1", "--out", str(tmp_path / "r"),
    ]
    _run(capsys, argv)
    _, second = _run(capsys, argv)
    assert second.get("reused") is True


def test_compare_rejects_invalid_mark(capsys, tmp_path, captures):
    control, action = captures
    code, payload = _run(
        capsys,
        [
            "--home", str(tmp_path / "h"), "compare",
            "--control", str(control), "--action", str(action),
            "--trial", "t1", "--mark", "no-es-fecha",
        ],
    )
    assert code == 1 and payload["code"] == "marca_invalida"


def test_report_reads_back_json_and_markdown(capsys, tmp_path, captures):
    control, action = captures
    out = tmp_path / "r"
    _run(
        capsys,
        ["--home", str(tmp_path / "h"), "compare", "--control", str(control),
         "--action", str(action), "--trial", "t1", "--out", str(out)],
    )
    code, payload = _run(capsys, ["--home", str(tmp_path / "h"), "report", "--json", str(out / "trial_t1.json")])
    assert code == 0 and payload["ok"] is True
    assert payload["sha256"]
    assert payload["markdown_preview"]


def test_patterns_needs_two_trials(capsys, tmp_path, captures):
    control, action = captures
    out = tmp_path / "r"
    for trial in ("t1", "t2"):
        _run(
            capsys,
            ["--home", str(tmp_path / "h"), "compare", "--control", str(control),
             "--action", str(action), "--trial", trial, "--out", str(out)],
        )
    code, payload = _run(
        capsys,
        ["--home", str(tmp_path / "h"), "patterns",
         "--json", str(out / "trial_t1.json"), "--json", str(out / "trial_t2.json")],
    )
    assert code == 0 and len(payload["patterns"]) == 2  # NEW and DNS both repeat


def test_patterns_refuses_single_trial(capsys, tmp_path, captures):
    control, action = captures
    out = tmp_path / "r"
    _run(
        capsys,
        ["--home", str(tmp_path / "h"), "compare", "--control", str(control),
         "--action", str(action), "--trial", "t1", "--out", str(out)],
    )
    code, payload = _run(capsys, ["--home", str(tmp_path / "h"), "patterns", "--json", str(out / "trial_t1.json")])
    assert code == 1 and payload["code"] == "pocos_ensayos"


def test_pcapng_is_accepted_by_the_cli(capsys, tmp_path):
    p = tmp_path / "a.pcapng"
    p.write_bytes(build_pcapng([BASE, NEW]))
    code, payload = _run(capsys, ["--home", str(tmp_path / "h"), "analyze", "--pcap", str(p)])
    assert code == 0 and payload["capture"]["kind"] == "pcapng"


# --------------------------------------------------------------------------- #
# Client observer extensions
# --------------------------------------------------------------------------- #
def test_agent_observe_reports_separate_facts():
    agent = AndroidAgent(runner=lambda cmd: (1, ""), platform_name="linux")
    obs = agent.observe()
    assert set(obs["note"])  # has an honesty note
    assert "manual_actions" in obs and "visible_errors" in obs and "capture_links" in obs


def test_agent_records_visible_error_without_app_internals():
    agent = AndroidAgent(runner=lambda cmd: (1, ""), platform_name="linux")
    err = agent.record_error("juego", "FF_ERR_42", "carga fallida")
    assert isinstance(err, VisibleError)
    assert err.code == "FF_ERR_42"
    assert agent.diagnostics()["visible_errors"][0]["code"] == "FF_ERR_42"


def test_agent_links_capture_by_identity_only(tmp_path):
    agent = AndroidAgent(runner=lambda cmd: (1, ""), platform_name="linux")
    link = agent.link_capture("/sdcard/Download/ff.pcap", sha256="deadbeef", note="antes")
    assert isinstance(link, CaptureLink)
    assert link.sha256 == "deadbeef"
    assert agent.observe()["capture_links"][0]["capture_path"] == "/sdcard/Download/ff.pcap"


def test_agent_diagnostics_do_not_claim_session_or_delivery():
    agent = AndroidAgent(runner=lambda cmd: (1, ""), platform_name="linux")
    facts = agent.diagnostics()["facts_are_separate"]
    assert "NO observado" in facts["session_authenticated"]
    assert "NO observado" in facts["operation_completed"]


def test_agent_cli_observe_links_capture(capsys):
    code = agent_cli.main(["observe", "--capture", "/sdcard/ff.pcap", "--sha256", "abc"])
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["ok"] is True
    assert out["observation"]["capture_links"][0]["sha256"] == "abc"


def test_agent_cli_error_records_code(capsys):
    code = agent_cli.main(["error", "--source", "juego", "--code", "E1"])
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["recorded"]["code"] == "E1"


def test_capture_link_hash_matches_the_real_file(tmp_path):
    # A capture linked by the agent can be re-hashed by the lab and compared.
    p = tmp_path / "a.pcap"
    p.write_bytes(build_pcap([BASE]))
    cap = load_capture(p)
    agent = AndroidAgent(runner=lambda cmd: (1, ""), platform_name="linux")
    link = agent.link_capture(str(p), sha256=cap.sha256)
    assert link.sha256 == cap.sha256
