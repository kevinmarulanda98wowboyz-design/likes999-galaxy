"""Tests for the WhatsApp ``/like UID`` command interface (Phase 4).

These tests pin the *transparency contract*: the bot must never imply a real
send, must never invent a region, and must never present a provider claim as a
confirmed delivery. Everything here is pure logic — no network, no database.
"""

from __future__ import annotations

import pytest

from app.whatsapp import (
    COMMAND_PREFIX,
    parse_command,
    plan_command,
    render_reply,
)


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #
def test_parses_like_with_uid_only():
    parsed = parse_command("/like 123456789")
    assert parsed.kind == "like"
    assert parsed.uid == "123456789"
    assert parsed.region is None


def test_parses_like_with_explicit_region():
    parsed = parse_command("/like 123456789 BR")
    assert parsed.kind == "like"
    assert parsed.region == "BR"


def test_region_is_case_insensitive_and_normalized():
    assert parse_command("/like 123456789 sac").region == "SAC"


def test_uid_is_normalized_by_stripping_leading_zeros():
    # Dedup stability: 0123... and 123... are the same account.
    assert parse_command("/like 00123456789").uid == "123456789"


def test_command_word_is_case_insensitive():
    assert parse_command("/LIKE 123456789").kind == "like"


@pytest.mark.parametrize("text", ["/help", "/ayuda", "help", "ayuda", "/start"])
def test_help_variants(text):
    assert parse_command(text).kind == "help"


@pytest.mark.parametrize("text", ["", "   ", None])
def test_empty_message(text):
    assert parse_command(text).kind == "empty"


def test_plain_chat_is_unknown_not_an_error():
    assert parse_command("hola que tal").kind == "unknown"


def test_missing_uid_is_invalid_with_reason():
    parsed = parse_command("/like")
    assert parsed.kind == "invalid"
    assert parsed.error_code == "uid_requerido"


def test_non_numeric_uid_is_invalid():
    parsed = parse_command("/like abc123")
    assert parsed.kind == "invalid"
    assert parsed.error_code == "uid_invalido"


def test_too_many_arguments_is_invalid():
    parsed = parse_command("/like 123456789 BR extra")
    assert parsed.kind == "invalid"
    assert parsed.error_code == "demasiados_argumentos"


def test_overlong_message_is_rejected():
    parsed = parse_command("/like 123456789 " + "x" * 500)
    assert parsed.kind == "invalid"
    assert parsed.error_code == "mensaje_largo"


def test_password_never_enters_the_command():
    """A password-looking argument must not be silently accepted as a region."""
    parsed = parse_command("/like 123456789 hunter2secret")
    assert parsed.kind == "invalid"


# --------------------------------------------------------------------------- #
# Planning: region is never guessed
# --------------------------------------------------------------------------- #
class _StubResolver:
    def __init__(self, status, region=None, candidates=None):
        self._result = type(
            "R", (), {"status": status, "region": region,
                      "candidate_regions": candidates or []}
        )()

    def resolve(self, uid):
        return self._result


def test_explicit_region_is_used_as_is():
    plan = plan_command(parse_command("/like 123456789 BR"))
    assert plan.region == "BR"
    assert plan.region_status == "seleccionada"


def test_resolver_single_region_is_used():
    resolver = _StubResolver("resuelta", region="BR")
    plan = plan_command(parse_command("/like 123456789"), resolver=resolver)
    assert plan.region == "BR"
    assert plan.region_status == "resuelta"


def test_ambiguous_resolver_does_not_pick_a_region():
    resolver = _StubResolver("ambigua", region=None, candidates=["BR", "US", "NA", "SAC"])
    plan = plan_command(parse_command("/like 123456789"), resolver=resolver)
    assert plan.region is None
    assert plan.region_status == "ambigua"
    assert "BR" in plan.candidate_regions


def test_no_resolver_means_region_unknown_not_defaulted():
    plan = plan_command(parse_command("/like 123456789"))
    assert plan.region is None
    assert plan.region_status == "falta"


def test_plan_never_dispatches_while_send_is_disabled():
    plan = plan_command(parse_command("/like 123456789 BR"))
    assert plan.would_dispatch is False
    assert any("desactivado" in n for n in plan.notes)


def test_plan_marks_dispatch_only_when_explicitly_enabled():
    plan = plan_command(parse_command("/like 123456789 BR"), send_enabled=True)
    assert plan.would_dispatch is True


# --------------------------------------------------------------------------- #
# Reply: the transparency contract
# --------------------------------------------------------------------------- #
def test_reply_states_nothing_was_sent_when_disabled():
    plan = plan_command(parse_command("/like 123456789 BR"))
    reply = render_reply(plan)
    assert "Nada fue enviado ni cobrado." in reply
    assert "PLANIFICADA" in reply
    assert "123456789" in reply
    assert "BR" in reply


def test_reply_asks_for_region_when_ambiguous():
    resolver = _StubResolver("ambigua", candidates=["BR", "US"])
    plan = plan_command(parse_command("/like 123456789"), resolver=resolver)
    reply = render_reply(plan)
    assert "desconocida" in reply
    assert "BR, US" in reply


def test_reply_never_claims_confirmation():
    plan = plan_command(parse_command("/like 123456789 BR"), send_enabled=True)
    reply = render_reply(plan)
    # Even in the (future) enabled path the reply must say "sin verificar".
    assert "sin verificar" in reply
    assert "confirmado" not in reply.lower()


def test_reply_rejects_with_reason():
    plan = plan_command(parse_command("/like abc"))
    reply = render_reply(plan)
    assert "RECHAZADA" in reply
    assert "digitos" in reply


def test_reply_for_help_lists_the_command():
    reply = render_reply(plan_command(parse_command("/help")))
    assert COMMAND_PREFIX in reply
    assert "desactivado" in reply


def test_reply_includes_quota_when_available():
    plan = plan_command(parse_command("/like 123456789 BR"))
    reply = render_reply(plan, available=2)
    assert "Disponibles hoy: 2" in reply
