"""Persistencia de uploads: una sola ruta fisica, URL publica invariante."""

from __future__ import annotations

import base64
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
from starlette.routing import Mount

from app import uploads
from app.config import Settings, settings
from app.main import app

#: Ruta absoluta capturada antes de que cualquier prueba pueda cambiar el CWD.
REPO_ROOT = Path(__file__).resolve().parents[2]


PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 40


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


def _register(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={
            "email": email,
            "password": "clave-segura-123",
            "display_name": "Media",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _url_path(url: str) -> Path:
    return uploads.UPLOADS_DIR / url.rsplit("/", 1)[-1]


def test_default_uploads_dir_is_project_tree():
    assert uploads.configured_dir("") == uploads.DEFAULT_UPLOADS_DIR.resolve()
    assert uploads.ensure_uploads_dir().is_dir()


def test_configured_dir_reads_absolute_environment_value(tmp_path, monkeypatch):
    configured = tmp_path / "env-uploads"
    monkeypatch.setenv("LIKES999_UPLOADS_DIR", str(configured))

    fresh = Settings()

    assert fresh.uploads_dir == str(configured)
    assert uploads.configured_dir(fresh.uploads_dir) == configured.resolve()
    assert configured.is_dir()


def test_configured_dir_rejects_relative_path():
    with pytest.raises(uploads.UploadConfigError, match="absoluta"):
        uploads.configured_dir("static/uploads")


def test_configured_dir_creates_nested_directory(tmp_path):
    configured = tmp_path / "new" / "nested" / "uploads"

    result = uploads.configured_dir(str(configured))

    assert result == configured.resolve()
    assert result.is_dir()


def test_storage_and_staticfiles_share_one_directory():
    from app import api_v2

    assert api_v2.UPLOADS_DIR == uploads.UPLOADS_DIR
    assert uploads.UPLOADS_DIR == uploads.configured_dir(settings.uploads_dir)

    mounted = next(
        route
        for route in app.routes
        if isinstance(route, Mount) and route.path == "/static/uploads"
    )
    assert Path(mounted.app.directory).resolve() == uploads.UPLOADS_DIR


def test_image_upload_is_served_by_public_url(client):
    account = _register(client, "upload-image@example.com")
    created: list[Path] = []
    try:
        response = client.post(
            "/api/v2/uploads/image",
            files={"file": ("Mi Foto!.PNG", PNG, "image/png")},
            headers={"X-CSRF-Token": account["csrf"]},
        )
        assert response.status_code == 200, response.text
        url = response.json()["url"]
        assert url.startswith("/static/uploads/")
        assert url.endswith(".png")

        path = _url_path(url)
        created.append(path)
        assert path.read_bytes() == PNG

        served = client.get(url)
        assert served.status_code == 200
        assert served.content == PNG
    finally:
        for path in created:
            path.unlink(missing_ok=True)


def test_video_upload_is_served_by_public_url(client):
    account = _register(client, "upload-video@example.com")
    created: list[Path] = []
    try:
        response = client.post(
            "/api/v2/uploads/video",
            files={"file": ("clip.mp4", MP4, "video/mp4")},
            headers={"X-CSRF-Token": account["csrf"]},
        )
        assert response.status_code == 200, response.text
        url = response.json()["url"]
        assert url.startswith("/static/uploads/")
        assert url.endswith(".mp4")

        path = _url_path(url)
        created.append(path)
        assert path.read_bytes() == MP4

        served = client.get(url)
        assert served.status_code == 200
        assert served.content == MP4
    finally:
        for path in created:
            path.unlink(missing_ok=True)


def _fake_tool(path: Path, body: str) -> Path:
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)
    return path


def test_store_video_compresses_when_ffmpeg_is_available(tmp_path, monkeypatch):
    fake = _fake_tool(
        tmp_path / "ffmpeg",
        'out=""\n'
        'prev=""\n'
        'for arg in "$@"; do\n'
        '  if [ "$prev" = "-i" ]; then in="$arg"; fi\n'
        '  prev="$arg"\n'
        '  out="$arg"\n'
        "done\n"
        "printf '\\000\\000\\000\\030ftypmp42' > \"$out\"\n"
        "printf 'comprimido' >> \"$out\"\n",
    )
    monkeypatch.setenv("LIKES999_FFMPEG_BIN", str(fake))
    monkeypatch.setattr(uploads, "VIDEO_COMPRESS_THRESHOLD_BYTES", 1)
    original = MP4 + b"x" * 4096

    url = uploads.store_video(original, raw_name="clip.mp4", upload_dir=tmp_path)

    stored = (tmp_path / url.rsplit("/", 1)[-1]).read_bytes()
    assert stored.startswith(b"\x00\x00\x00\x18ftypmp42")
    assert len(stored) < len(original)


def test_store_video_keeps_original_without_ffmpeg(tmp_path, monkeypatch):
    monkeypatch.setenv("LIKES999_FFMPEG_BIN", str(tmp_path / "no-existe"))
    monkeypatch.setattr(uploads, "VIDEO_COMPRESS_THRESHOLD_BYTES", 1)

    url = uploads.store_video(MP4, raw_name="clip.mp4", upload_dir=tmp_path)

    assert (tmp_path / url.rsplit("/", 1)[-1]).read_bytes() == MP4


def test_store_video_rejects_over_two_minutes_with_ffprobe(tmp_path, monkeypatch):
    fake = _fake_tool(tmp_path / "ffprobe", "echo 121\n")
    monkeypatch.setenv("LIKES999_FFPROBE_BIN", str(fake))

    with pytest.raises(uploads.UploadError) as caught:
        uploads.store_video(MP4, raw_name="clip.mp4", upload_dir=tmp_path)

    assert caught.value.code == "demasiado_largo"


def test_existing_public_url_format_is_preserved(tmp_path):
    url = uploads.store_image(PNG, raw_name="compat.png", upload_dir=tmp_path)

    assert url.startswith(f"{uploads.PUBLIC_UPLOADS_URL}/")
    assert url.count("/") == 3
    assert url.rsplit("/", 1)[-1].endswith(".png")
    assert (tmp_path / url.rsplit("/", 1)[-1]).is_file()


def test_staticfiles_serves_the_same_stored_url(tmp_path):
    url = uploads.store_image(PNG, raw_name="static.png", upload_dir=tmp_path)
    test_app = FastAPI()
    test_app.mount(
        "/static/uploads",
        StaticFiles(directory=str(tmp_path)),
        name="uploads",
    )

    with TestClient(test_app) as client:
        response = client.get(url)

    assert response.status_code == 200
    assert response.content == PNG


def test_validation_of_type_size_and_name_is_unchanged(tmp_path):
    with pytest.raises(uploads.UploadError) as empty:
        uploads.store_image(b"", raw_name="empty.png", upload_dir=tmp_path)
    assert empty.value.code == "vacio"

    with pytest.raises(uploads.UploadError) as disguised:
        uploads.store_image(b"<script>x</script>", raw_name="x.png", upload_dir=tmp_path)
    assert disguised.value.code == "formato_no_soportado"

    oversized = PNG + b"\x00" * (uploads.MAX_UPLOAD_BYTES + 1)
    with pytest.raises(uploads.UploadError) as large:
        uploads.store_image(oversized, raw_name="large.png", upload_dir=tmp_path)
    assert large.value.code == "demasiado_grande"

    with pytest.raises(uploads.UploadError) as bad_video:
        uploads.store_video(b"<script>x</script>", raw_name="x.mp4", upload_dir=tmp_path)
    assert bad_video.value.code == "formato_no_soportado"

    assert "/" not in uploads.safe_stem("../../etc/passwd")
    assert ".." not in uploads.safe_stem("../../etc/passwd")


def test_configured_dir_reports_a_file_instead_of_directory(tmp_path):
    blocked = tmp_path / "not-a-directory"
    blocked.write_text("occupied", encoding="utf-8")

    with pytest.raises(uploads.UploadConfigError, match="no es un directorio"):
        uploads.configured_dir(str(blocked))


def test_storage_reports_unavailable_directory(tmp_path):
    blocked = tmp_path / "not-a-directory"
    blocked.write_text("occupied", encoding="utf-8")

    with pytest.raises(uploads.StorageError) as exc:
        uploads.store_image(PNG, raw_name="x.png", upload_dir=blocked)

    assert exc.value.code == "almacenamiento"


def test_configured_dir_rejects_non_writable_directory(tmp_path, monkeypatch):
    read_only = tmp_path / "read-only"
    read_only.mkdir()
    monkeypatch.setattr(uploads.os, "access", lambda *args, **kwargs: False)

    with pytest.raises(uploads.UploadConfigError, match="no es escribible"):
        uploads.configured_dir(str(read_only))


def test_environment_is_read_when_uploads_module_starts(tmp_path):
    configured = tmp_path / "process-uploads"
    environment = os.environ.copy()
    environment["LIKES999_UPLOADS_DIR"] = str(configured)
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from app import uploads; "
                "from app.main import app; "
                "from starlette.routing import Mount; "
                "uploads.ensure_uploads_dir(); "
                "mount=next(r for r in app.routes if isinstance(r, Mount) and r.path=='/static/uploads'); "
                "print(uploads.UPLOADS_DIR); print(mount.app.directory)"
            ),
        ],
        cwd=Path(__file__).resolve().parents[1],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    lines = result.stdout.strip().splitlines()
    assert Path(lines[0]) == configured.resolve()
    assert Path(lines[1]).resolve() == configured.resolve()
    assert configured.is_dir()


def test_import_only_calculates_the_uploads_path(tmp_path):
    configured = tmp_path / "not-created-yet"
    environment = os.environ.copy()
    environment["LIKES999_UPLOADS_DIR"] = str(configured)
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from app import uploads; print(uploads.UPLOADS_DIR); print(uploads.UPLOADS_DIR.exists())",
        ],
        cwd=Path(__file__).resolve().parents[1],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    path_line, exists_line = result.stdout.strip().splitlines()
    assert Path(path_line) == configured.resolve()
    assert exists_line == "False"
    assert not configured.exists()


def test_upload_tests_use_an_isolated_temporary_directory():
    assert uploads.UPLOADS_DIR == Path(os.environ["LIKES999_UPLOADS_DIR"]).resolve()
    assert str(uploads.UPLOADS_DIR).startswith(tempfile.gettempdir())
    assert REPO_ROOT not in uploads.UPLOADS_DIR.parents
    assert uploads.ensure_uploads_dir().is_dir()


def test_storage_failure_cleans_partial_file(tmp_path, monkeypatch):
    def fail_after_partial_write(self, data):
        with open(self, "wb") as handle:
            handle.write(data[:1])
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(Path, "write_bytes", fail_after_partial_write)

    with pytest.raises(uploads.StorageError) as exc:
        uploads.store_image(PNG, raw_name="parcial.png", upload_dir=tmp_path)

    assert "No space left" not in str(exc.value)
    assert list(tmp_path.iterdir()) == []


def _fail_write(*args, **kwargs):
    raise OSError(28, "No space left on device")


def _api_upload(client: TestClient, account: dict, path: str, filename: str, payload: bytes, content_type: str):
    return client.post(
        path,
        files={"file": (filename, payload, content_type)},
        headers={"X-CSRF-Token": account["csrf"]},
    )


def test_api_image_storage_failure_returns_503(client, monkeypatch):
    account = _register(client, "storage-image@example.com")
    monkeypatch.setattr(Path, "write_bytes", _fail_write)

    response = _api_upload(client, account, "/api/v2/uploads/image", "foto.png", PNG, "image/png")

    assert response.status_code == 503, response.text
    assert response.json()["detail"]["code"] == "almacenamiento"
    assert "No space left" not in response.text


def test_api_video_storage_failure_returns_503(client, monkeypatch):
    account = _register(client, "storage-video@example.com")
    monkeypatch.setattr(Path, "write_bytes", _fail_write)

    response = _api_upload(client, account, "/api/v2/uploads/video", "clip.mp4", MP4, "video/mp4")

    assert response.status_code == 503, response.text
    assert response.json()["detail"]["code"] == "almacenamiento"
    assert "No space left" not in response.text


def _login_for_html_upload(client: TestClient, email: str) -> str:
    _register(client, email)
    login = client.post(
        "/cuenta/entrar",
        data={"email": email, "password": "clave-segura-123"},
        follow_redirects=False,
    )
    assert login.status_code in (302, 303), login.text
    page = client.get("/cuenta/feed")
    assert page.status_code == 200
    marker = 'name="csrf_token" value="'
    start = page.text.find(marker)
    assert start >= 0, "No se encontro el token CSRF en el formulario del feed."
    start += len(marker)
    end = page.text.find('"', start)
    assert end > start
    return page.text[start:end]


def test_html_image_storage_failure_returns_503(client, monkeypatch):
    csrf = _login_for_html_upload(client, "storage-html-image@example.com")
    monkeypatch.setattr(Path, "write_bytes", _fail_write)

    response = client.post(
        "/cuenta/feed/subir",
        data={"csrf_token": csrf},
        files={"file": ("foto.png", PNG, "image/png")},
    )

    assert response.status_code == 503, response.text
    assert response.json()["code"] == "almacenamiento"


def test_html_clip_storage_failure_returns_503(client, monkeypatch):
    csrf = _login_for_html_upload(client, "storage-html-clip@example.com")
    monkeypatch.setattr(Path, "write_bytes", _fail_write)

    response = client.post(
        "/cuenta/feed/subir-clip",
        data={"csrf_token": csrf},
        files={"file": ("clip.mp4", MP4, "video/mp4")},
    )

    assert response.status_code == 503, response.text
    assert response.json()["code"] == "almacenamiento"


def test_startup_rejects_relative_uploads_dir(tmp_path):
    environment = os.environ.copy()
    environment["LIKES999_UPLOADS_DIR"] = "relative/uploads"
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])

    result = subprocess.run(
        [sys.executable, "-c", "from app.main import _startup; _startup()"],
        cwd=Path(__file__).resolve().parents[1],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "Configuracion de uploads invalida" in result.stderr
    assert "LIKES999_UPLOADS_DIR debe ser una ruta absoluta" in result.stderr


def test_startup_rejects_a_file_as_uploads_dir(tmp_path):
    blocked = tmp_path / "blocked"
    blocked.write_text("not a directory", encoding="utf-8")
    environment = os.environ.copy()
    environment["LIKES999_UPLOADS_DIR"] = str(blocked)
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])

    result = subprocess.run(
        [sys.executable, "-c", "from app.main import _startup; _startup()"],
        cwd=Path(__file__).resolve().parents[1],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "Configuracion de uploads invalida" in result.stderr
    assert "no es un directorio" in result.stderr
