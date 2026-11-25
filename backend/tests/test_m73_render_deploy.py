"""M73 — tests for the Render deploy configuration and the production files.

This mission adds no runtime behaviour to the app. It adds the files a platform
needs to build and run the *existing* app, and these tests pin down two things:

1. The Blueprint (``render.yaml``) is valid and keeps the safety invariants:
   real dispatch disabled, ``production`` environment, no secret value committed
   to the repository, secrets declared as generated or prompted.
2. The Blueprint's own ``buildCommand``/``startCommand`` describe a service that
   can actually boot with production settings — checked by starting the real app
   with the Blueprint's env values and probing it over HTTP.

The last class re-asserts the isolation invariants, so no deployment file can
quietly turn dry-run off.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
BLUEPRINT = ROOT / "render.yaml"
SECRETS_SCRIPT = ROOT / "backend" / "scripts" / "render_secrets.py"
BOOT_CHECK = ROOT / "backend" / "scripts" / "render_boot_check.sh"


def _blueprint() -> dict:
    return yaml.safe_load(BLUEPRINT.read_text(encoding="utf-8"))


def _service() -> dict:
    return _blueprint()["services"][0]


def _env_map() -> dict[str, dict]:
    return {e["key"]: e for e in _service()["envVars"]}


# =========================================================================== #
# 1. The Blueprint is valid and deploys the real app
# =========================================================================== #
class TestBlueprintShape:
    def test_file_exists_and_is_valid_yaml(self):
        assert BLUEPRINT.is_file()
        doc = _blueprint()
        assert isinstance(doc, dict) and "services" in doc

    def test_single_free_python_web_service(self):
        svc = _service()
        assert svc["type"] == "web"
        assert svc["runtime"] == "python"
        assert svc["plan"] == "free"

    def test_region_is_a_render_region(self):
        # Values Render documents for `region`; a typo would fail at deploy time.
        assert _service()["region"] in {"oregon", "ohio", "virginia", "frankfurt", "singapore"}

    def test_rootdir_is_backend(self):
        # app/, requirements.txt and catalog/ all live under backend/, and the
        # default catalog path is relative to the working directory.
        assert _service()["rootDir"] == "backend"

    def test_branch_is_pinned_to_main(self):
        """The deploy source must be declared, not inherited from the Dashboard.

        Without `branch`, Render uses whatever branch was picked by hand in the
        Dashboard. A service left on an old mission branch keeps redeploying
        that old code while every manual deploy reports success — production
        served a three-mission-old UI (byte-identical to an old branch tip)
        while `main` already carried the new one. Declaring the branch here
        makes the Blueprint, not a hidden Dashboard field, decide what ships.
        """
        assert _service()["branch"] == "main"

    def test_start_command_binds_port_and_host(self):
        """El servidor escucha en 0.0.0.0 y en el $PORT que da Render.

        El binario cambio de ``uvicorn`` a ``gunicorn`` con
        ``UvicornWorker`` (M93): el invariante no es "usar uvicorn", es "escuchar
        en todas las interfaces y en el puerto que inyecta la plataforma".
        """
        start = _service()["startCommand"]
        assert "app.main:app" in start
        assert "0.0.0.0" in start
        assert "$PORT" in start
        assert "UvicornWorker" in start

    def test_health_check_path_matches_a_real_route(self):
        assert _service()["healthCheckPath"] == "/health"

    def test_build_command_installs_requirements(self):
        assert "requirements.txt" in _service()["buildCommand"]

    def test_auto_deploy_waits_for_checks(self):
        """Un push a `main` despliega **solo** si la CI esta verde.

        Antes era ``off``: un push no desplegaba nunca. Ahora es ``checksPass``,
        que delega la decision en los checks de GitHub (``.github/workflows/ci.yml``).
        El invariante que se conserva es que un build rojo **no** llega a
        produccion; lo que cambia es quien espera: la plataforma en vez de una
        persona.
        """
        assert _service()["autoDeployTrigger"] == "checksPass"

    def test_python_version_is_fully_qualified_and_pinned_to_3_13(self):
        value = _env_map()["PYTHON_VERSION"]["value"]
        assert re.fullmatch(r"3\.13\.\d+", value), value


# =========================================================================== #
# 2. No secret in the repository; secrets declared as generated or prompted
# =========================================================================== #
class TestNoSecretsCommitted:
    def test_no_pbkdf2_hash_literal(self):
        assert not re.search(r"value:\s*pbkdf2_sha256\$", BLUEPRINT.read_text(encoding="utf-8"))

    def test_no_long_opaque_value(self):
        # A committed API key / pepper / session secret looks like a long
        # base64-ish token assigned to `value:`.
        assert not re.search(
            r"value:\s*[A-Za-z0-9+/=_-]{40,}", BLUEPRINT.read_text(encoding="utf-8")
        )

    @pytest.mark.parametrize(
        "key", ["LIKES999_API_KEY_PEPPER", "LIKES999_SESSION_SECRET"]
    )
    def test_pepper_and_session_secret_are_generated(self, key):
        entry = _env_map()[key]
        assert entry.get("generateValue") is True
        assert "value" not in entry

    def test_admin_hash_is_prompted_not_stored(self):
        entry = _env_map()["LIKES999_ADMIN_PASSWORD_HASH"]
        assert entry.get("sync") is False
        assert "value" not in entry

    def test_plaintext_admin_password_is_never_referenced(self):
        raw = BLUEPRINT.read_text(encoding="utf-8")
        assert "LIKES999_ADMIN_PASSWORD:" not in raw
        assert not re.search(r"key:\s*LIKES999_ADMIN_PASSWORD\s*$", raw, re.MULTILINE)


# =========================================================================== #
# 3. Production hardening declared explicitly
# =========================================================================== #
class TestProductionHardening:
    def test_environment_is_production(self):
        assert _env_map()["LIKES999_ENV"]["value"] == "production"

    def test_api_docs_disabled(self):
        assert _env_map()["LIKES999_ENABLE_API_DOCS"]["value"] == "false"

    def test_session_cookie_secure(self):
        assert _env_map()["LIKES999_SESSION_COOKIE_SECURE"]["value"] == "true"

    def test_forwarded_for_is_trusted_behind_the_render_edge(self):
        # Render's edge always appends the real client address as the LAST entry
        # of X-Forwarded-For, and a visitor can only prepend entries to the left.
        # Trusting the header (reading the last entry) gives each visitor their
        # own rate-limit bucket. With it off, every request shares the edge's IP
        # and the whole site drains the 60-reads-per-hour budget at once, so real
        # visitors hit "Demasiadas solicitudes". See _client_ip in app/main.py.
        assert _env_map()["LIKES999_TRUST_FORWARDED_FOR"]["value"] == "true"

    def test_forwarded_for_hops_is_declared(self):
        # One hop = read the last entry. Declared explicitly so an operator
        # cannot leave it at an unsafe value by omission.
        assert _env_map()["LIKES999_FORWARDED_FOR_HOPS"]["value"] == "1"

    def test_test_mode_off(self):
        assert _env_map()["LIKES999_TEST_MODE"]["value"] == "false"

    def test_database_is_sqlite(self):
        # The only backend implemented; declaring anything else would make the
        # startup check refuse to boot.
        assert _env_map()["LIKES999_DATABASE_URL"]["value"].startswith("sqlite:///")


# =========================================================================== #
# 4. Dispatch stays disabled — the whole point
# =========================================================================== #
class TestDispatchStaysDisabled:
    def test_dry_run_true(self):
        assert _env_map()["LIKES999_DRY_RUN"]["value"] == "true"

    def test_provider_is_simulated(self):
        assert _env_map()["LIKES999_PROVIDER"]["value"] == "simulated"

    def test_webhooks_disabled(self):
        assert _env_map()["LIKES999_WEBHOOKS_ENABLED"]["value"] == "false"

    def test_sandbox_dispatch_disabled(self):
        assert _env_map()["LIKES999_SANDBOX_DISPATCH_ENABLED"]["value"] == "false"

    def test_no_authorized_provider_env(self):
        raw = BLUEPRINT.read_text(encoding="utf-8")
        assert "AUTHORIZED" not in raw.upper()


# =========================================================================== #
# 5. The Blueprint env, applied, passes the production startup check
# =========================================================================== #
class TestBlueprintEnvPassesStartupCheck:
    def _apply(self, monkeypatch, tmp_path):
        """Put exactly the Blueprint's env in place, plus throwaway secrets.

        Every other ``LIKES999_*`` variable is removed first, so the check
        reflects the Blueprint and not whatever the developer had exported.
        """
        for key in list(os.environ):
            if key.startswith("LIKES999_"):
                monkeypatch.delenv(key, raising=False)

        secrets = {
            "LIKES999_API_KEY_PEPPER": "0123456789abcdef0123456789abcdef",
            "LIKES999_SESSION_SECRET": "s" * 48,
            "LIKES999_ADMIN_PASSWORD_HASH": _hash_of("blueprint-check"),
        }
        for key, entry in _env_map().items():
            if "value" in entry:
                monkeypatch.setenv(key, entry["value"])
            elif key in secrets:
                monkeypatch.setenv(key, secrets[key])
        monkeypatch.setenv("LIKES999_DATABASE_URL", f"sqlite:///{tmp_path}/bp.db")

    def test_settings_from_blueprint_env_have_no_problem(self, monkeypatch, tmp_path):
        """Build ``Settings`` the way the app does at boot: from the env."""
        self._apply(monkeypatch, tmp_path)
        from app.config import Settings

        fresh = Settings()
        assert fresh.environment == "production"
        assert fresh.is_production is True
        assert fresh.dry_run is True
        assert fresh.active_provider == "simulated"
        assert fresh.validate_for_environment() == []


# =========================================================================== #
# 6. The secrets helper behaves and never prints a plaintext secret
# =========================================================================== #
class TestSecretsHelper:
    def test_random_only_prints_two_values(self):
        out = subprocess.run(
            [sys.executable, str(SECRETS_SCRIPT), "--random-only"],
            capture_output=True, text=True, check=True,
        ).stdout
        pepper = re.search(r"LIKES999_API_KEY_PEPPER=(\S+)", out)
        session = re.search(r"LIKES999_SESSION_SECRET=(\S+)", out)
        assert pepper and session
        assert len(pepper.group(1)) >= 32
        assert len(session.group(1)) >= 32
        assert pepper.group(1) != session.group(1)

    def test_hash_only_produces_a_verifiable_hash(self):
        out = subprocess.run(
            [sys.executable, str(SECRETS_SCRIPT), "--hash-only", "--password-stdin"],
            input="a-strong-test-password\n", capture_output=True, text=True, check=True,
        ).stdout
        match = re.search(r"pbkdf2_sha256\$\d+\$[^$]+\$[^$\s]+", out)
        assert match, out
        from app.security import verify_password

        assert verify_password("a-strong-test-password", match.group(0))
        assert not verify_password("wrong-password", match.group(0))

    def test_empty_password_is_refused(self):
        proc = subprocess.run(
            [sys.executable, str(SECRETS_SCRIPT), "--hash-only", "--password-stdin"],
            input="\n", capture_output=True, text=True,
        )
        assert proc.returncode == 1
        assert "pbkdf2_sha256" not in proc.stdout

    def test_plaintext_never_appears_in_output(self):
        out = subprocess.run(
            [sys.executable, str(SECRETS_SCRIPT), "--hash-only", "--password-stdin"],
            input="plaintext-must-not-leak\n", capture_output=True, text=True, check=True,
        ).stdout
        assert "plaintext-must-not-leak" not in out


# =========================================================================== #
# 7. The boot check script exists and passes end to end
# =========================================================================== #
@pytest.mark.skipif(shutil.which("curl") is None, reason="curl no disponible")
class TestBootCheckScript:
    def test_script_is_executable(self):
        assert BOOT_CHECK.is_file()
        assert os.access(BOOT_CHECK, os.X_OK)

    def test_script_passes_with_the_real_app(self):
        """Runs the Blueprint's startCommand and probes the live service.

        This is the strongest local evidence that the configuration is
        deployable: it is the same command Render would run, with the same
        environment values, checked over HTTP.
        """
        env = dict(os.environ)
        # Never inherit a developer's local overrides for these two.
        env.pop("LIKES999_BOOTSTRAP_API_KEY", None)
        env.pop("LIKES999_TEST_MODE", None)
        # Use the interpreter that is actually running this suite. The script
        # otherwise falls back to the system python, which lacks the app deps.
        env["PYTHON"] = sys.executable
        proc = subprocess.run(
            ["bash", str(BOOT_CHECK)],
            capture_output=True, text=True, env=env, timeout=240,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert "RENDER BOOT CHECK OK" in proc.stdout
        assert "FAIL" not in proc.stdout


def _hash_of(password: str) -> str:
    from app.security import hash_password

    return hash_password(password)
