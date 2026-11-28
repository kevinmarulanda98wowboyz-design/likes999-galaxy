"""Una variable de entorno mal escrita no puede tumbar el arranque.

El Blueprint de Render deja varios valores en manos del operador
(``LIKES999_ADSTERRA_*``, ``LIKES999_WEBHOOK_TIMEOUT_SECONDS``). Un dedo de mas
al pegarlos en el Dashboard no debe producir un "Application startup failed.
Exiting" (exit 3) sin causa legible: cada lector de entorno degrada a su valor
por defecto y sigue. El unico rechazo legitimo en produccion es la falta de un
*secreto* obligatorio, y ese lo decide ``validate_for_environment``.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from app.config import _env_bool, _env_float, _env_int

_BACKEND = Path(__file__).resolve().parents[1]

#: Secretos que un despliegue de produccion si exige. Sin ellos el arranque
#: debe negarse: es la unica caida intencionada y esta cubierta aparte.
_SECRETS = {
    "LIKES999_ENV": "production",
    "LIKES999_API_KEY_PEPPER": "a" * 32,
    "LIKES999_SESSION_SECRET": "b" * 36,
    "LIKES999_ADMIN_PASSWORD_HASH": "pbkdf2_sha256$1$x$y",
    "LIKES999_SESSION_COOKIE_SECURE": "true",
    "LIKES999_DATABASE_URL": "sqlite://",
}


class TestFloatReaderIsTolerant:
    @pytest.mark.parametrize("raw", ["abc", "", "   ", "5s", "1,5", "NaN?"])
    def test_a_bad_value_falls_back_to_the_default(self, raw, monkeypatch):
        monkeypatch.setenv("LIKES999_WEBHOOK_TIMEOUT_SECONDS", raw)
        assert _env_float("LIKES999_WEBHOOK_TIMEOUT_SECONDS", 5.0) == 5.0

    def test_a_good_value_is_used(self, monkeypatch):
        monkeypatch.setenv("LIKES999_WEBHOOK_TIMEOUT_SECONDS", " 7.5 ")
        assert _env_float("LIKES999_WEBHOOK_TIMEOUT_SECONDS", 5.0) == 7.5

    def test_an_absent_value_returns_the_default(self, monkeypatch):
        monkeypatch.delenv("LIKES999_WEBHOOK_TIMEOUT_SECONDS", raising=False)
        assert _env_float("LIKES999_WEBHOOK_TIMEOUT_SECONDS", 5.0) == 5.0

    @pytest.mark.parametrize(
        "var, default",
        [
            ("LIKES999_WEBHOOK_TIMEOUT_SECONDS", 5.0),
            ("LIKES999_PROVIDER_TIMEOUT", 15.0),
            ("LIKES999_PROFILE_API_TIMEOUT", 10.0),
        ],
    )
    @pytest.mark.parametrize("raw", ["abc", "", "15s", "1,5"])
    def test_no_timeout_can_break_settings_construction(
        self, var, default, raw, monkeypatch
    ):
        """Los tres timeouts se leen igual: basura -> defecto, nunca ValueError."""
        monkeypatch.setenv(var, raw)
        assert _env_float(var, default) == default

    def test_a_bad_timeout_does_not_break_a_real_settings_object(self, monkeypatch):
        monkeypatch.setenv("LIKES999_PROVIDER_TIMEOUT", "15s")
        monkeypatch.setenv("LIKES999_PROFILE_API_TIMEOUT", "")
        monkeypatch.setenv("LIKES999_WEBHOOK_TIMEOUT_SECONDS", "no")
        # Reconstruir Settings de verdad: es lo que hacia el proceso al arrancar.
        from app.config import Settings

        fresh = Settings()
        assert fresh.provider_timeout_seconds == 15.0
        assert fresh.profile_api_timeout_seconds == 10.0
        assert fresh.webhook_timeout_seconds == 5.0

    def test_the_other_readers_keep_the_same_shape(self, monkeypatch):
        monkeypatch.setenv("LIKES999_WEBHOOK_MAX_ATTEMPTS", "tres")
        monkeypatch.setenv("LIKES999_ADS_ENABLED", "quizas")
        assert _env_int("LIKES999_WEBHOOK_MAX_ATTEMPTS", 3) == 3
        # ``_env_bool`` no adivina: solo "0/false/no/off" son falsos, el resto
        # es verdadero. Un interruptor mal escrito no rompe nada porque las
        # unidades de anuncios siguen exigiendo URL y contenedor.
        assert _env_bool("LIKES999_ADS_ENABLED", False) is True

    def test_a_false_like_value_turns_the_switch_off(self, monkeypatch):
        monkeypatch.setenv("LIKES999_ADS_ENABLED", "OFF")
        assert _env_bool("LIKES999_ADS_ENABLED", True) is False


class TestAdsVariablesNeverBreakBoot:
    @pytest.mark.parametrize(
        "overrides",
        [
            {"LIKES999_ADS_ENABLED": "quizas"},
            {"LIKES999_ADS_ENABLED": "true", "LIKES999_ADSTERRA_INVOKE_URL": "no-es-url"},
            {
                "LIKES999_ADS_ENABLED": "true",
                "LIKES999_ADSTERRA_INVOKE_URL": "javascript:alert(1)",
                "LIKES999_ADSTERRA_CONTAINER": "x",
            },
            {
                "LIKES999_ADS_ENABLED": "true",
                "LIKES999_ADSTERRA_INVOKE_URL": "http://pl1.example.com/a/invoke.js",
                "LIKES999_ADSTERRA_CONTAINER": "a",
            },
            {
                "LIKES999_ADS_ENABLED": "true",
                "LIKES999_ADSTERRA_INVOKE_URL": "https://pl1.example.com/a/invoke.js",
            },
            {
                "LIKES999_ADS_ENABLED": "true",
                "LIKES999_ADSTERRA_INVOKE_URL": "   ",
                "LIKES999_ADSTERRA_CONTAINER": "  ",
            },
        ],
    )
    def test_boot_completes_with_hostile_ads_values(self, overrides):
        env = {**_SECRETS, **overrides}
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "from fastapi.testclient import TestClient;"
                "from app.main import app;"
                "c = TestClient(app); c.__enter__();"
                "print('BOOT OK'); c.__exit__(None, None, None)",
            ],
            env=env,
            capture_output=True,
            text=True,
            cwd=str(_BACKEND),
        )
        combined = proc.stdout + proc.stderr
        assert "BOOT OK" in proc.stdout, combined[-800:]
        assert proc.returncode == 0, combined[-800:]

    def test_a_missing_optional_ads_value_is_not_a_crash(self):
        env = {**_SECRETS, "LIKES999_ADS_ENABLED": "false"}
        proc = subprocess.run(
            [sys.executable, "-c", "from app.config import settings; print(settings.ads_enabled)"],
            env=env,
            capture_output=True,
            text=True,
            cwd=str(_BACKEND),
        )
        assert proc.returncode == 0, (proc.stdout + proc.stderr)[-400:]
        assert proc.stdout.strip().endswith("False")


class TestMissingSecretsStillRefuseToStart:
    def test_boot_fails_only_for_the_missing_secret(self):
        env = {"LIKES999_ENV": "production", "LIKES999_DATABASE_URL": "sqlite://"}
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "from fastapi.testclient import TestClient;"
                "from app.main import app;"
                "TestClient(app).__enter__()",
            ],
            env=env,
            capture_output=True,
            text=True,
            cwd=str(_BACKEND),
        )
        combined = proc.stdout + proc.stderr
        assert proc.returncode != 0
        assert "LIKES999_API_KEY_PEPPER" in combined, combined[-600:]
        assert "Configuracion insegura" in combined, combined[-600:]


class TestSessionCookieDefaults:
    @pytest.mark.parametrize("environment", ["dev", "development", "local"])
    def test_development_spellings_keep_http_working(self, environment, monkeypatch):
        monkeypatch.setenv("LIKES999_ENV", environment)
        monkeypatch.delenv("LIKES999_SESSION_COOKIE_SECURE", raising=False)
        from app.config import Settings

        assert Settings().session_cookie_secure is False

    def test_production_still_marks_the_cookie_secure(self, monkeypatch):
        monkeypatch.setenv("LIKES999_ENV", "production")
        monkeypatch.delenv("LIKES999_SESSION_COOKIE_SECURE", raising=False)
        from app.config import Settings

        assert Settings().session_cookie_secure is True
