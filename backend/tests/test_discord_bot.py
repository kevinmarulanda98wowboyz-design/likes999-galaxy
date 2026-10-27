"""Tests for the Discord command interface and the result card.

The card is where a system is most tempted to lie, so these tests are mostly
*negative*: they assert the card refuses to claim a delivery. Pure logic — no
network, no database.
"""

from __future__ import annotations

import pytest

from app.discord_bot import (
    ResultCardData,
    is_confirmed,
    normalize_prefix,
    parse_discord_command,
    plan_discord_command,
    quota_view,
    render_discord_reply,
    render_help,
    render_result_card,
    strip_mention,
)
from app.domain import RequestStatus, VerificationOutcome


# --------------------------------------------------------------------------- #
# Mention and prefix handling
# --------------------------------------------------------------------------- #
def test_strips_leading_mention():
    assert strip_mention("<@123456789> /like 987654321") == "/like 987654321"


def test_strips_bang_style_mention():
    assert strip_mention("<@!123456789> /like 987654321") == "/like 987654321"


def test_mention_only_stripped_at_start():
    text = "/like 987654321 <@123456789>"
    assert strip_mention(text) == text


def test_legacy_prefix_is_normalized():
    assert normalize_prefix("!like 123456789") == "/like 123456789"
    assert normalize_prefix(".likes 123456789 BR") == "/like 123456789 BR"


def test_non_command_text_is_untouched_by_prefix_step():
    assert normalize_prefix("hola mundo") == "hola mundo"


def test_parses_mention_plus_slash_command():
    parsed = parse_discord_command("<@123> /like 123456789")
    assert parsed.kind == "like"
    assert parsed.uid == "123456789"


def test_parses_legacy_prefix_command():
    parsed = parse_discord_command("!like 123456789 BR")
    assert parsed.kind == "like"
    assert parsed.region == "BR"


def test_parses_quota_command():
    assert parse_discord_command("/cuota").kind == "quota"
    assert parse_discord_command("<@1> !cuota").kind == "quota"


def test_non_string_is_delegated_without_crash():
    assert parse_discord_command(None).kind == "empty"


# --------------------------------------------------------------------------- #
# Planning never dispatches
# --------------------------------------------------------------------------- #
def test_plan_never_dispatches_without_authorized_provider():
    parsed = parse_discord_command("/like 123456789 BR")
    plan = plan_discord_command(parsed, send_enabled=False)
    assert plan.would_dispatch is False


def test_plan_records_send_enabled_but_region_still_never_guessed():
    parsed = parse_discord_command("/like 123456789")
    plan = plan_discord_command(parsed, send_enabled=True)
    assert plan.region is None
    assert plan.region_status == "falta"


def test_quota_plan_has_no_uid_and_no_dispatch():
    plan = plan_discord_command(parse_discord_command("/cuota"))
    assert plan.action == "cuota"
    assert plan.would_dispatch is False


def test_quota_reply_reports_unqueried_quota_honestly():
    plan = plan_discord_command(parse_discord_command("/cuota"))
    reply = render_discord_reply(plan)
    assert "no consultada" in reply


# --------------------------------------------------------------------------- #
# is_confirmed: the core anti-lying rule
# --------------------------------------------------------------------------- #
def test_confirmed_requires_status_and_measured_increase():
    data = ResultCardData(
        uid="1",
        status=RequestStatus.CONFIRMADO.value,
        likes_before=100,
        likes_after=150,
    )
    assert is_confirmed(data) is True


def test_status_alone_is_not_confirmation():
    data = ResultCardData(uid="1", status=RequestStatus.CONFIRMADO.value)
    assert is_confirmed(data) is False


def test_increase_alone_without_confirmed_status_is_not_confirmation():
    data = ResultCardData(
        uid="1",
        status=RequestStatus.ENVIADO.value,
        likes_before=100,
        likes_after=150,
    )
    assert is_confirmed(data) is False


def test_unchanged_counter_is_not_confirmation():
    data = ResultCardData(
        uid="1",
        status=RequestStatus.CONFIRMADO.value,
        likes_before=100,
        likes_after=100,
    )
    assert is_confirmed(data) is False


def test_decreased_counter_is_not_confirmation():
    data = ResultCardData(
        uid="1",
        status=RequestStatus.CONFIRMADO.value,
        likes_before=150,
        likes_after=100,
    )
    assert is_confirmed(data) is False


# --------------------------------------------------------------------------- #
# Rendering the card
# --------------------------------------------------------------------------- #
def test_confirmed_card_shows_measured_delta():
    card = render_result_card(
        ResultCardData(
            uid="123456789",
            region="BR",
            status=RequestStatus.CONFIRMADO.value,
            provider="simulated",
            nickname="Jugador",
            likes_before=1000,
            likes_after=1100,
            likes_added=100,
            verification_outcome=VerificationOutcome.CONFIRMADO.value,
            quota_used=1,
            quota_limit=5,
            attempted_at="2026-10-27T08:00:00Z",
        )
    )
    assert "CONFIRMADO" in card
    assert "+100" in card
    assert "medido" in card


def test_unmeasured_counter_prints_no_medido_not_zero():
    card = render_result_card(
        ResultCardData(uid="1", status=RequestStatus.SIMULADO.value)
    )
    assert "no medido" in card
    # A missing measurement must never be rendered as a real zero.
    assert "Likes antes:   0" not in card


def test_simulated_card_explains_nothing_was_sent():
    card = render_result_card(
        ResultCardData(uid="1", status=RequestStatus.SIMULADO.value)
    )
    assert "NO CONFIRMADO" in card
    assert "no se envio nada" in card


def test_provider_success_without_counter_change_is_called_out():
    card = render_result_card(
        ResultCardData(
            uid="1",
            status=RequestStatus.NO_CONFIRMADO.value,
            likes_before=100,
            likes_after=100,
            verification_outcome=VerificationOutcome.SIN_CAMBIO.value,
        )
    )
    assert "NO CONFIRMADO" in card
    assert "el contador no cambio" in card
    # It must not present the provider's claim as a delivery.
    assert "Likes anadidos: no confirmado" in card


def test_sent_but_unverified_mentions_http_200_is_not_proof():
    card = render_result_card(
        ResultCardData(uid="1", status=RequestStatus.ENVIADO.value)
    )
    assert "no hay evidencia medida" in card
    assert "HTTP 200 no demuestra" in card


def test_unverifiable_card_says_so_explicitly():
    card = render_result_card(
        ResultCardData(
            uid="1",
            status=RequestStatus.NO_CONFIRMADO.value,
            verification_outcome=VerificationOutcome.NO_VERIFICABLE.value,
        )
    )
    assert "no se puede" in card


def test_unknown_region_is_shown_as_desconocida():
    card = render_result_card(ResultCardData(uid="1", status=RequestStatus.SIMULADO.value))
    assert "Region: desconocida" in card


def test_card_never_shows_an_added_quantity_when_unconfirmed():
    card = render_result_card(
        ResultCardData(
            uid="1",
            status=RequestStatus.ENVIADO.value,
            likes_added=500,  # a caller-supplied guess must not be printed as fact
        )
    )
    assert "no confirmado" in card
    assert "+500" not in card


def test_quota_line_only_when_supplied():
    without = render_result_card(ResultCardData(uid="1", status=RequestStatus.SIMULADO.value))
    assert "Cuota diaria" not in without

    with_quota = render_result_card(
        ResultCardData(uid="1", status=RequestStatus.SIMULADO.value, quota_used=2, quota_limit=5)
    )
    assert "Cuota diaria: 2/5" in with_quota


def test_quota_view_never_invents_a_limit():
    assert "no informado" in quota_view(3, None)
    assert "no consultada" in quota_view(None, None)


def test_error_is_shown_when_present():
    card = render_result_card(
        ResultCardData(
            uid="1",
            status=RequestStatus.FALLIDO.value,
            error_code="proveedor_error",
            error_message="El proveedor respondio HTTP 500.",
        )
    )
    assert "proveedor_error" in card


def test_help_states_sending_is_disabled():
    text = render_help()
    assert "DESACTIVADO" in text
    assert "CONFIRMADO" in text
