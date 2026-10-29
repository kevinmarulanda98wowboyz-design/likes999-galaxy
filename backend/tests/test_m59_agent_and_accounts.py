"""M59 — account registry and Android agent tests."""

from __future__ import annotations

import pytest

from app.account_registry import AccountRegistry, AccountRegistryError
from app.android_agent import ActionKind, AndroidAgent


# --------------------------------------------------------------------------- #
# Account registry: never stores secrets
# --------------------------------------------------------------------------- #
@pytest.fixture()
def registry(tmp_path):
    return AccountRegistry(tmp_path / "accounts.json")


def test_add_and_list_accounts(registry):
    registry.add("ana", uid="123456789", region="BR", label="cuenta propia")
    accounts = registry.list()
    assert len(accounts) == 1
    assert accounts[0].alias == "ana"
    assert accounts[0].uid == "123456789"
    assert accounts[0].region == "BR"


def test_persistence_round_trip(tmp_path):
    path = tmp_path / "accounts.json"
    AccountRegistry(path).add("ana", uid="123456789", region="BR")
    reloaded = AccountRegistry(path)
    assert reloaded.get("ana").uid == "123456789"


def test_credential_like_field_is_refused(registry):
    for key in ("password", "api_key", "token", "session", "cookie", "secret"):
        with pytest.raises(AccountRegistryError) as exc:
            registry._make("ana", {"uid": "123456789", key: "x"})
        assert exc.value.code == "campo_prohibido"


def test_invalid_uid_is_refused(registry):
    with pytest.raises(AccountRegistryError):
        registry.add("ana", uid="no-es-numero")
    with pytest.raises(AccountRegistryError):
        registry.add("ana", uid="12")


def test_invalid_alias_is_refused(registry):
    with pytest.raises(AccountRegistryError):
        registry.add("alias con espacios", uid="123456789")


def test_remove(registry):
    registry.add("ana", uid="123456789")
    assert registry.remove("ana") is True
    assert registry.remove("ana") is False


def test_find_by_uid(registry):
    registry.add("ana", uid="123456789", region="BR")
    registry.add("beto", uid="123456789", region="SAC")
    assert len(registry.find_by_uid("123456789")) == 2


def test_registry_has_no_secret_field():
    from app.account_registry import Account

    assert not hasattr(Account("a", "1"), "password")
    assert set(Account("a", "1").to_dict()) == {"alias", "uid", "region", "label"}


# --------------------------------------------------------------------------- #
# Android agent
# --------------------------------------------------------------------------- #
def _fake_android(outputs: dict[str, tuple[int, str]]):
    def runner(command: str) -> tuple[int, str]:
        return outputs.get(command, (1, ""))

    return runner


def test_non_android_host_reports_unavailable():
    agent = AndroidAgent(runner=lambda c: (1, ""), platform_name="linux")
    assert agent.is_android is False
    info = agent.device_info()
    assert info["is_android"] is False
    assert agent.installed_packages()["available"] is False
    assert agent.process_state()["available"] is False


def test_android_detects_package_and_version():
    outputs = {
        "pm list packages": (0, "package:com.dts.freefireth\npackage:com.other.app"),
        "dumpsys package com.dts.freefireth": (0, "  versionName=1.104.1\n"),
        "getprop ro.build.version.release": (0, "16\n"),
        "ps -A": (0, "u0_a123 1234 com.dts.freefireth"),
    }
    agent = AndroidAgent(runner=_fake_android(outputs), platform_name="android")
    packages = agent.installed_packages()
    assert packages["available"] is True
    assert packages["installed"] == {"com.dts.freefireth": "1.104.1"}
    assert agent.device_info()["android_release"] == "16"


def test_process_running_is_not_a_session():
    outputs = {"ps -A": (0, "u0_a123 1234 com.dts.freefireth")}
    agent = AndroidAgent(runner=_fake_android(outputs), platform_name="android")
    state = agent.process_state()
    assert state["running"] is True
    assert "no demuestra sesion autenticada" in state["note"]


def test_process_not_running():
    agent = AndroidAgent(runner=_fake_android({"ps -A": (0, "init\nsystem")}), platform_name="android")
    assert agent.process_state()["running"] is False


def test_manual_actions_are_recorded_self_reported():
    agent = AndroidAgent(runner=lambda c: (1, ""), platform_name="linux")
    agent.record_action(ActionKind.OPEN_APP, note="abri la app")
    agent.record_action("check_counter", uid="123456789")
    assert len(agent.actions) == 2
    assert agent.actions[0].kind == "open_app"


def test_diagnostics_keeps_facts_separate():
    agent = AndroidAgent(runner=lambda c: (1, ""), platform_name="linux")
    diag = agent.diagnostics()
    assert diag["facts_are_separate"]["session_authenticated"].startswith("NO observado")
    assert diag["facts_are_separate"]["operation_completed"].startswith("NO observado")

    # No *field* may name a secret. (The honesty note may mention the words it
    # refuses to read, so match keys, not substrings of prose.)
    def keys(node):
        if isinstance(node, dict):
            for k, v in node.items():
                yield str(k).lower()
                yield from keys(v)
        elif isinstance(node, list):
            for item in node:
                yield from keys(item)

    for key in keys(diag):
        assert not any(bad in key for bad in ("password", "token", "cookie", "secret")), key


def test_agent_never_reads_app_data():
    """The only commands the agent may run are read-only system queries."""
    import ast
    import inspect

    import app.android_agent as mod

    source = inspect.getsource(mod)
    tree = ast.parse(source)
    literals = {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    forbidden = ("/data/data", "run-as", "su ", "pm clear", "pm uninstall", "cat /data")
    for text in literals:
        low = text.lower()
        assert not any(bad in low for bad in forbidden), text
