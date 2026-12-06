"""T-47 — la clave se valida descifrando el like, no por confianza."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

KEY = bytes(range(32))
IV = bytes(range(16))
NOW = dt.datetime(2026, 4, 1, 12, 0, tzinfo=dt.timezone.utc)


def _load():
    name = "cipher_key_check"
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / "cipher_key_check.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def checker():
    return _load()


def _fixture(tmp_path, uid="7340922937", region="BR"):
    from app.guests import cipher

    plaintext = cipher.build_message(uid, region, count=30, now=NOW)
    path = tmp_path / "like_body.bin"
    path.write_bytes(cipher.encrypt_cbc(plaintext, KEY, IV))
    return path


def test_the_right_key_is_clave_valida(tmp_path, checker, capsys):
    fixture = _fixture(tmp_path)
    code = checker.main(
        ["--fixture", str(fixture), "--key", KEY.hex(), "--iv", IV.hex()]
    )
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["veredicto"] == "clave_valida"
    assert out["region_presente"] is True
    assert out["count"] == 30


def test_a_wrong_key_fails_with_padding_or_parse(tmp_path, checker, capsys):
    fixture = _fixture(tmp_path)
    wrong = bytes([7] * 32).hex()
    code = checker.main(["--fixture", str(fixture), "--key", wrong, "--iv", IV.hex()])
    assert code == 1
    out = json.loads(capsys.readouterr().out)
    assert out["veredicto"] in ("padding_invalido", "parseo_invalido")


def test_padding_ok_but_not_protobuf_is_parseo_invalido(tmp_path, checker, capsys):
    from app.guests import cipher

    path = tmp_path / "basura.bin"
    path.write_bytes(cipher.encrypt_cbc(b"\xff" * 20, KEY, IV))
    code = checker.main(["--fixture", str(path), "--key", KEY.hex(), "--iv", IV.hex()])
    assert code == 1
    assert json.loads(capsys.readouterr().out)["veredicto"] == "parseo_invalido"


def test_a_message_without_uid_is_not_valid(tmp_path, checker, capsys):
    from app.guests import cipher
    from app.guests.proto.like_profile_pb2 import LikeProfile

    # El constructor de cipher exige uid; aquí se arma el mensaje a mano para
    # probar el caso "parsea pero no trae destino".
    plaintext = LikeProfile(uid="", region="BR", timestamp=1, count=1).SerializeToString()
    path = tmp_path / "sin_uid.bin"
    path.write_bytes(cipher.encrypt_cbc(plaintext, KEY, IV))
    code = checker.main(["--fixture", str(path), "--key", KEY.hex(), "--iv", IV.hex()])
    assert code == 1
    assert json.loads(capsys.readouterr().out)["veredicto"] == "uid_ausente"


def test_it_never_prints_the_key_or_the_plaintext(tmp_path, checker, capsys):
    fixture = _fixture(tmp_path)
    checker.main(["--fixture", str(fixture), "--key", KEY.hex(), "--iv", IV.hex()])
    captured = capsys.readouterr()
    assert KEY.hex() not in captured.out
    assert IV.hex() not in captured.out
    assert "7340922937" not in captured.out
    # Una clave con longitud invalida es un error de uso, no un veredicto.
    assert checker.main(["--fixture", str(fixture), "--key", "00", "--iv", IV.hex()]) == 2
