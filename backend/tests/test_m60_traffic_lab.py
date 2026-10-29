"""M60 — Traffic Lab tests.

All captures here are **synthetic** (see ``synthetic_captures.py``): hand-built
frames with known addresses. Nothing in this file touches a network, and the
Free Fire infrastructure is never contacted.
"""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from synthetic_captures import SYNTHETIC_NOTE, SynthPacket, build_pcap, build_pcapng  # noqa: E402

from app.traffic_lab import (  # noqa: E402
    Capture,
    CaptureError,
    ManualMark,
    compare_trials,
    load_capture,
    parse_pcap,
    parse_pcapng,
    parse_text_log,
    repeated_patterns,
    render_markdown,
    sha256_file,
    write_report,
)

BASE = SynthPacket("10.0.0.2", "10.0.0.1", 50000, 443, "tcp", ts=100.0)
NEW = SynthPacket("10.0.0.2", "34.0.0.9", 50100, 5228, "tcp", ts=100.4)
DNS = SynthPacket("10.0.0.2", "8.8.8.8", 50001, 53, "udp", ts=100.5, dns_name="ff.example")


# --------------------------------------------------------------------------- #
# Parsing: valid files
# --------------------------------------------------------------------------- #
def test_pcap_parses_connections_and_marks_encryption():
    cap = parse_pcap(build_pcap([BASE, NEW]))
    assert len(cap.connections) == 2
    assert cap.encrypted_flows == 2  # 443 and 5228 are TLS-like
    assert cap.time_range == (100.0, 100.4)


def test_pcapng_matches_pcap_on_the_same_packets():
    a = parse_pcap(build_pcap([BASE, DNS]))
    b = parse_pcapng(build_pcapng([BASE, DNS]))
    assert {(c.dst_ip, c.dst_port) for c in a.connections} == {
        (c.dst_ip, c.dst_port) for c in b.connections
    }


def test_dns_name_is_extracted_from_plain_dns():
    cap = parse_pcap(build_pcap([DNS]))
    assert cap.dns_available is True
    assert cap.dns_names == ["ff.example"]


def test_dns_absent_is_reported_not_invented():
    cap = parse_pcap(build_pcap([BASE, NEW]))
    assert cap.dns_available is False
    assert cap.dns_names == []


def test_text_log_parses_iso_and_epoch_lines():
    text = "2026-10-29T06:00:00Z pulsar uid=100000001\n100.5 espera\n"
    cap = parse_text_log(text)
    assert len(cap.events) == 2
    assert cap.events[0]["label"] == "pulsar"
    assert cap.events[0]["fields"]["uid"] == "100000001"


def test_text_log_accepts_jsonl():
    text = '{"at": "2026-10-29T06:00:01Z", "label": "abrir", "uid": "1"}\n'
    cap = parse_text_log(text)
    assert cap.events[0]["label"] == "abrir"
    assert cap.events[0]["fields"]["uid"] == "1"


# --------------------------------------------------------------------------- #
# Parsing: invalid input must fail loudly
# --------------------------------------------------------------------------- #
def test_empty_file_is_rejected(tmp_path):
    p = tmp_path / "vacio.pcap"
    p.write_bytes(b"")
    with pytest.raises(CaptureError) as exc:
        load_capture(p)
    assert exc.value.code == "archivo_vacio"


def test_bad_magic_is_rejected(tmp_path):
    p = tmp_path / "basura.pcap"
    p.write_bytes(b"NOTAPCAP" + b"\x00" * 40)
    with pytest.raises(CaptureError) as exc:
        load_capture(p)
    assert exc.value.code == "formato_no_soportado"


def test_truncated_pcap_header_is_rejected():
    with pytest.raises(CaptureError) as exc:
        parse_pcap(b"\xd4\xc3\xb2\xa1\x02\x00")
    assert exc.value.code == "pcap_truncado"


def test_missing_file_is_rejected(tmp_path):
    with pytest.raises(CaptureError) as exc:
        load_capture(tmp_path / "no-existe.pcap")
    assert exc.value.code == "archivo_inexistente"


def test_oversized_file_is_refused(tmp_path):
    p = tmp_path / "grande.pcap"
    p.write_bytes(build_pcap([BASE]))
    with pytest.raises(CaptureError) as exc:
        load_capture(p, max_bytes=10)
    assert exc.value.code == "archivo_demasiado_grande"


def test_unsupported_linktype_counts_frames_instead_of_guessing():
    # linktype 999 is not decodable; the frame must be counted, not fabricated.
    data = bytearray(build_pcap([BASE]))
    struct.pack_into("<I", data, 20, 999)
    cap = parse_pcap(bytes(data))
    assert cap.connections == []
    assert cap.unsupported_frames == 1
    assert any("no soportado" in w for w in cap.warnings)


# --------------------------------------------------------------------------- #
# Comparison and classification
# --------------------------------------------------------------------------- #
def test_new_and_persistent_connections_are_separated():
    control = parse_pcap(build_pcap([BASE]))
    action = parse_pcap(build_pcap([BASE, NEW]))
    report = compare_trials("t1", control, action)
    assert len(report.new_connections) == 1
    assert len(report.persistent_connections) == 1


def test_new_connection_without_mark_is_not_correlated():
    control = parse_pcap(build_pcap([BASE]))
    action = parse_pcap(build_pcap([BASE, NEW]))
    report = compare_trials("t1", control, action)
    levels = {f.level for f in report.findings}
    assert "correlacionado" not in levels
    assert "no_demostrado" in levels


def test_new_connection_with_near_mark_is_correlated():
    control = parse_pcap(build_pcap([BASE]))
    action = parse_pcap(build_pcap([BASE, NEW]))  # NEW at 100.4
    report = compare_trials("t1", control, action, marks=[ManualMark("pulsar", 100.3)])
    assert any(f.level == "correlacionado" for f in report.findings)


def test_far_mark_does_not_correlate():
    control = parse_pcap(build_pcap([BASE]))
    action = parse_pcap(build_pcap([BASE, NEW]))  # NEW at 100.4
    report = compare_trials("t1", control, action, marks=[ManualMark("pulsar", 500.0)], correlation_window=5)
    assert not any(f.level == "correlacionado" for f in report.findings)


def test_no_new_connections_says_so():
    control = parse_pcap(build_pcap([BASE]))
    action = parse_pcap(build_pcap([BASE]))
    report = compare_trials("t1", control, action)
    assert report.new_connections == []
    assert "no inventa diferencias" in report.conclusion


def test_encryption_is_a_limitation_not_a_finding():
    control = parse_pcap(build_pcap([BASE]))
    action = parse_pcap(build_pcap([BASE, NEW]))
    report = compare_trials("t1", control, action)
    assert any("cifrados" in lim for lim in report.limitations)


def test_dns_new_name_is_probable_not_correlated():
    control = parse_pcap(build_pcap([BASE]))
    action = parse_pcap(build_pcap([BASE, DNS]))
    report = compare_trials("t1", control, action)
    dns_findings = [f for f in report.findings if f.kind == "dns_nuevo"]
    assert dns_findings and dns_findings[0].level == "probable"


# --------------------------------------------------------------------------- #
# Repeated patterns across trials
# --------------------------------------------------------------------------- #
def test_repeated_pattern_needs_two_trials():
    control = parse_pcap(build_pcap([BASE]))
    action = parse_pcap(build_pcap([BASE, NEW]))
    r1 = compare_trials("t1", control, action)
    r2 = compare_trials("t2", control, action)
    patterns = repeated_patterns([r1, r2])
    assert len(patterns) == 1
    assert patterns[0].level == "probable"
    assert patterns[0].evidence["trials"] == 2


def test_single_trial_yields_no_pattern():
    control = parse_pcap(build_pcap([BASE]))
    action = parse_pcap(build_pcap([BASE, NEW]))
    assert repeated_patterns([compare_trials("t1", control, action)]) == []


# --------------------------------------------------------------------------- #
# Reports, hashes, timezones
# --------------------------------------------------------------------------- #
def test_report_writes_json_and_markdown_with_hashes(tmp_path):
    control = parse_pcap(build_pcap([BASE]))
    action = parse_pcap(build_pcap([BASE, NEW]))
    report = compare_trials("t1", control, action, marks=[ManualMark("pulsar", 100.3)])
    files = write_report(report, tmp_path)
    assert Path(files["json"]).exists() and Path(files["markdown"]).exists()
    assert files["json_sha256"] == sha256_file(files["json"])
    payload = json.loads(Path(files["json"]).read_text(encoding="utf-8"))
    assert payload["trial_id"] == "t1"


def test_mark_keeps_timezone_in_report():
    mark = ManualMark("pulsar", 100.3, tz="UTC")
    report = compare_trials(
        "t1", parse_pcap(build_pcap([BASE])), parse_pcap(build_pcap([BASE, NEW])), marks=[mark]
    )
    assert report.marks[0]["tz"] == "UTC"
    assert report.marks[0]["at_iso"].endswith("+00:00")


def test_markdown_lists_marks_findings_and_conclusion():
    control = parse_pcap(build_pcap([BASE]))
    action = parse_pcap(build_pcap([BASE, NEW]))
    report = compare_trials("t1", control, action, marks=[ManualMark("pulsar", 100.3)])
    md = render_markdown(report)
    assert "## Hallazgos" in md and "## Conclusion" in md
    assert "pulsar" in md


def test_source_hashes_are_recorded(tmp_path):
    p = tmp_path / "a.pcap"
    p.write_bytes(build_pcap([BASE]))
    cap = load_capture(p)
    assert cap.sha256 == sha256_file(p)


# --------------------------------------------------------------------------- #
# Large file handling
# --------------------------------------------------------------------------- #
def test_large_capture_parses_all_packets():
    packets = [
        SynthPacket("10.0.0.2", "10.0.0.1", 50000 + i, 443, "tcp", ts=100.0 + i * 0.001)
        for i in range(2000)
    ]
    cap = parse_pcap(build_pcap(packets))
    assert len(cap.connections) == 2000


# --------------------------------------------------------------------------- #
# The synthetic helper itself is labelled
# --------------------------------------------------------------------------- #
def test_synthetic_captures_are_labelled():
    assert "sintetica" in SYNTHETIC_NOTE


def test_control_capture_object_roundtrips():
    cap = parse_pcap(build_pcap([BASE]))
    assert isinstance(cap, Capture)
    assert cap.to_dict()["kind"] == "pcap"
