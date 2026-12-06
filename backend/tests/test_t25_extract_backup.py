"""T-25 — extractor del token de invitado desde un backup HyperOS."""

from __future__ import annotations

import csv
import html
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
TOOL = ROOT / "tools" / "extract_from_backup.py"

ACCESS = "eyJhbGciOiJIUzI1NiJ9.access-token-de-prueba-0123456789"
REFRESH = "eyJyZWZyZXNoIjoxfQ.refresh-token-de-prueba-9876543210"
OPEN_ID = "123456789"


def _load_tool():
    sys.path.insert(0, str(ROOT))
    if "extract_from_backup" in sys.modules:
        return sys.modules["extract_from_backup"]
    spec = importlib.util.spec_from_file_location("extract_from_backup", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules["extract_from_backup"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def tool():
    return _load_tool()


def _payload(**overrides) -> dict:
    data = {
        "authToken": ACCESS,
        "refreshToken": REFRESH,
        "openId": OPEN_ID,
        "expiryTimestamp": 1799999999000,
        "refresh_expiry_time": 1800000000,
        "platform": "android",
    }
    data.update(overrides)
    return data


def _prefs(*entries: tuple[str, object]) -> str:
    body = "".join(
        f'<string name="{name}">{html.escape(value if isinstance(value, str) else json.dumps(value))}</string>'
        for name, value in entries
    )
    return (
        '<?xml version="1.0" encoding="utf-8" standalone="yes" ?>'
        '<map><string name="com.garena.msdk.guest_id">g-1</string>'
        f"{body}</map>"
    )


def _zip(tmp_path: Path, files: dict[str, str], name: str = "backup.zip") -> Path:
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as archive:
        for inner, text in files.items():
            archive.writestr(inner, text)
    return path


def _run(tool, capsys, argv):
    code = tool.main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


class TestExtraction:
    def test_a_real_xml_yields_a_complete_row(self, tmp_path, tool, capsys):
        payload = _payload()
        archive = _zip(
            tmp_path,
            {
                "apps/com.garena.msdk/sp/com.garena.msdk_preferences.xml": _prefs(
                    ("com.garena.msdk.guest_token", payload)
                )
            },
        )
        out = tmp_path / "guests.csv"
        code, stdout, stderr = _run(
            tool,
            capsys,
            [str(archive), "--out", str(out), "--allow-unknown-region"],
        )
        assert code == 0, stderr

        rows = list(csv.DictReader(out.open(encoding="utf-8")))
        assert len(rows) == 1
        row = rows[0]
        assert row["uid"] == OPEN_ID
        assert row["access_token"] == ACCESS
        assert row["refresh_token"] == REFRESH
        assert row["region"] == ""
        assert row["token_blob"]
        # El blob es el JSON original completo, no una reconstruccion.
        assert json.loads(row["token_blob"]) == payload
        assert row["caduca_en"].startswith("2027-01-")
        assert row["refresh_caduca_en"].startswith("2027-01-")
        assert row["caduca_en"].endswith("+00:00")

    def test_guest_token_wins_over_token(self, tmp_path, tool, capsys):
        preferred = _payload(openId="111111111")
        fallback = _payload(openId="222222222")
        archive = _zip(
            tmp_path,
            {
                "apps/com.dti.freefire/sp/prefs.xml": _prefs(
                    ("com.garena.msdk.token", fallback),
                    ("com.garena.msdk.guest_token", preferred),
                )
            },
        )
        out = tmp_path / "g.csv"
        code, _, stderr = _run(
            tool, capsys, [str(archive), "--out", str(out), "--allow-unknown-region"]
        )
        assert code == 0, stderr
        rows = list(csv.DictReader(out.open(encoding="utf-8")))
        assert [row["uid"] for row in rows] == ["111111111"]
        assert "guest_token" in rows[0]["nota"]

    def test_token_is_used_when_guest_token_is_absent(self, tmp_path, tool, capsys):
        archive = _zip(
            tmp_path,
            {
                "apps/com.dti.freefire/sp/prefs.xml": _prefs(
                    ("com.garena.msdk.token", _payload(openId="333333333"))
                )
            },
        )
        out = tmp_path / "g.csv"
        code, _, stderr = _run(
            tool, capsys, [str(archive), "--out", str(out), "--allow-unknown-region"]
        )
        assert code == 0, stderr
        rows = list(csv.DictReader(out.open(encoding="utf-8")))
        assert rows[0]["uid"] == "333333333"
        assert "com.garena.msdk.token" in rows[0]["nota"]

    def test_the_csv_header_matches_the_importer_contract(self, tmp_path, tool, capsys):
        archive = _zip(
            tmp_path,
            {"apps/com.garena.msdk/sp/p.xml": _prefs(("com.garena.msdk.guest_token", _payload()))},
        )
        out = tmp_path / "g.csv"
        _run(tool, capsys, [str(archive), "--out", str(out), "--allow-unknown-region"])
        header = out.read_text(encoding="utf-8").splitlines()[0]
        assert header.split(",") == list(tool.CSV_COLUMNS)
        for required in ("uid", "region", "access_token", "refresh_token", "token_blob"):
            assert required in tool.CSV_COLUMNS

    def test_the_token_is_never_printed_whole(self, tmp_path, tool, capsys):
        archive = _zip(
            tmp_path,
            {"apps/com.garena.msdk/sp/p.xml": _prefs(("com.garena.msdk.guest_token", _payload()))},
        )
        code, stdout, _ = _run(
            tool, capsys, [str(archive), "--out", str(tmp_path / "g.csv"), "--allow-unknown-region"]
        )
        assert code == 0
        assert ACCESS not in stdout
        assert REFRESH not in stdout
        assert ACCESS[:12] in stdout
        assert ACCESS[-6:] in stdout


class TestExitCodes:
    def test_a_corrupt_zip_exits_two(self, tmp_path, tool, capsys):
        bad = tmp_path / "roto.zip"
        bad.write_bytes(b"no soy un zip")
        code, _, stderr = _run(tool, capsys, [str(bad), "--allow-unknown-region"])
        assert code == 2
        assert "ZIP" in stderr

    def test_a_backup_without_sp_exits_three(self, tmp_path, tool, capsys):
        archive = _zip(tmp_path, {"apps/com.garena.msdk/other.xml": "<map/>"})
        code, _, stderr = _run(tool, capsys, [str(archive), "--allow-unknown-region"])
        assert code == 3
        assert "sp/" in stderr

    def test_broken_xml_exits_two(self, tmp_path, tool, capsys):
        archive = _zip(tmp_path, {"apps/com.garena.msdk/sp/p.xml": "<map><string"})
        code, _, _ = _run(tool, capsys, [str(archive), "--allow-unknown-region"])
        assert code == 2

    def test_a_token_that_is_not_json_exits_two(self, tmp_path, tool, capsys):
        archive = _zip(
            tmp_path,
            {"apps/com.garena.msdk/sp/p.xml": _prefs(("com.garena.msdk.guest_token", "no-json"))},
        )
        code, _, stderr = _run(tool, capsys, [str(archive), "--allow-unknown-region"])
        assert code == 2
        assert "JSON" in stderr

    def test_a_token_without_open_id_exits_four(self, tmp_path, tool, capsys):
        payload = _payload()
        payload.pop("openId")
        archive = _zip(
            tmp_path,
            {"apps/com.garena.msdk/sp/p.xml": _prefs(("com.garena.msdk.guest_token", payload))},
        )
        code, _, stderr = _run(tool, capsys, [str(archive), "--allow-unknown-region"])
        assert code == 4
        assert "openId" in stderr

    def test_without_region_and_without_the_flag_it_exits_five(self, tmp_path, tool, capsys):
        archive = _zip(
            tmp_path,
            {"apps/com.garena.msdk/sp/p.xml": _prefs(("com.garena.msdk.guest_token", _payload()))},
        )
        out = tmp_path / "g.csv"
        code, _, stderr = _run(tool, capsys, [str(archive), "--out", str(out)])
        assert code == 5
        assert "resolve_identity" in stderr
        assert not out.exists()


class TestDates:
    def test_seconds_and_milliseconds_are_normalised(self, tool):
        seconds = tool._parse_epoch(1800000000)
        millis = tool._parse_epoch(1800000000000)
        assert seconds == millis
        assert seconds.endswith("+00:00")

    def test_iso_with_z_is_accepted(self, tool):
        assert tool._parse_epoch("2027-01-15T00:00:00Z").startswith("2027-01-15")

    def test_garbage_is_an_empty_date_not_a_crash(self, tool):
        assert tool._parse_epoch("mañana") == ""
        assert tool._parse_epoch(None) == ""
