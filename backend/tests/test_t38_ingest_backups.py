"""T-38 — ingesta de backups en lote y alta guiada (sin crear cuentas)."""

from __future__ import annotations

import csv
import importlib.util
import json
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load_ingest():
    spec = importlib.util.spec_from_file_location(
        "ingest_backups", ROOT / "tools" / "ingest_backups.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["ingest_backups"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def ingest():
    return _load_ingest()


def _backup(path: Path, *, open_id: str, access: str = "ACCESS", refresh: str = "REFRESH"):
    payload = {
        "openId": open_id,
        "authToken": access,
        "refreshToken": refresh,
        "expiryTimestamp": 1893456000,
        "refresh_expiry_time": 1893456000,
    }
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n<map>\n'
        '  <string name="com.garena.msdk.guest_token">'
        f"{json.dumps(payload)}"
        "</string>\n</map>\n"
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("apps/com.dti.freefire/sp/com.garena.msdk.xml", xml)
    return path


def test_three_backups_with_a_repeated_openid_give_two_rows(tmp_path, ingest):
    folder = tmp_path / "backups"
    folder.mkdir()
    _backup(folder / "a.zip", open_id="openid-1")
    _backup(folder / "b.zip", open_id="openid-2")
    _backup(folder / "c.zip", open_id="openid-1")
    out = tmp_path / "guests.csv"
    report = ingest.ingest(folder, out=out)
    assert report["ficheros"] == 3
    assert report["filas"] == 2
    assert report["duplicados"] == 1
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert [row["uid"] for row in rows] == ["openid-1", "openid-2"]


def test_the_csv_has_exactly_one_header(tmp_path, ingest):
    folder = tmp_path / "backups"
    folder.mkdir()
    for index in range(3):
        _backup(folder / f"{index}.zip", open_id=f"openid-{index}")
    out = tmp_path / "guests.csv"
    ingest.ingest(folder, out=out)
    lines = out.read_text(encoding="utf-8").splitlines()
    header = lines[0]
    assert header.startswith("uid,region,access_token,refresh_token")
    assert header not in lines[1:]
    assert len(lines) == 4


def test_a_corrupt_zip_is_reported_without_aborting_the_batch(tmp_path, ingest):
    folder = tmp_path / "backups"
    folder.mkdir()
    _backup(folder / "bueno.zip", open_id="openid-ok")
    (folder / "roto.zip").write_bytes(b"no es un zip")
    report = ingest.ingest(folder, out=tmp_path / "guests.csv")
    assert report["filas"] == 1
    assert len(report["errores"]) == 1
    assert report["errores"][0]["fichero"] == "roto.zip"


def test_an_empty_folder_exits_3(tmp_path, ingest):
    folder = tmp_path / "vacia"
    folder.mkdir()
    assert ingest.main([str(folder), "--out", str(tmp_path / "guests.csv")]) == 3
    assert not (tmp_path / "guests.csv").exists()


def test_the_scripts_guide_but_never_create_accounts():
    onboard = (ROOT / "tools" / "onboard_guest.sh").read_text(encoding="utf-8")
    assert "pm clear com.dti.freefire" in onboard
    assert "am start" in onboard
    assert "extract_from_backup.py" in onboard
    # Ninguna llamada a un registro de cuentas ni a un endpoint del juego.
    assert "register" not in onboard.lower()
    assert "curl" not in onboard
    ingest_sh = (ROOT / "tools" / "ingest_backups.sh").read_text(encoding="utf-8")
    assert "--cooldown-horas 0" in ingest_sh
    docs = (ROOT / "docs" / "garena" / "ALTA-INVITADOS.md").read_text(encoding="utf-8")
    assert "40" in docs and "modo avión" in docs
