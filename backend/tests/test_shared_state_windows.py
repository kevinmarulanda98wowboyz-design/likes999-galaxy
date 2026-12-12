"""Ventanas de contador que no empiezan a medianoche UTC."""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from app import shared_state

BRT = ZoneInfo("America/Sao_Paulo")
BUCKET = "public-like:uid:123456789"


def _epoch(moment: dt.datetime) -> int:
    return int(moment.timestamp())


def test_window_start_keeps_daily_counter_across_utc_midnight(temp_db):
    before_reset = dt.datetime(2026, 12, 13, 12, 59, tzinfo=BRT)
    after_reset = dt.datetime(2026, 12, 13, 13, 1, tzinfo=BRT)
    previous_start = _epoch(dt.datetime(2026, 12, 12, 13, 0, tzinfo=BRT))
    current_start = _epoch(dt.datetime(2026, 12, 13, 13, 0, tzinfo=BRT))

    allowed, retry = shared_state.check_and_increment(
        BUCKET,
        1,
        window_seconds=86_400,
        now=_epoch(before_reset),
        window_start=previous_start,
    )
    assert allowed is True
    assert retry == 0

    denied, retry = shared_state.check_and_increment(
        BUCKET,
        1,
        window_seconds=86_400,
        now=_epoch(before_reset) + 30,
        window_start=previous_start,
    )
    assert denied is False
    assert retry == 30

    assert (
        shared_state.peek(
            BUCKET,
            window_seconds=86_400,
            now=_epoch(after_reset),
            window_start=current_start,
        )
        == 0
    )
    allowed, _ = shared_state.check_and_increment(
        BUCKET,
        1,
        window_seconds=86_400,
        now=_epoch(after_reset),
        window_start=current_start,
    )
    assert allowed is True


def test_prune_keeps_rows_for_the_longest_window(temp_db):
    start = _epoch(dt.datetime(2026, 12, 13, 13, 0, tzinfo=BRT))
    moment = start + 3600
    shared_state.check_and_increment(
        BUCKET,
        1,
        window_seconds=86_400,
        now=moment,
        window_start=start,
    )

    shared_state._last_prune = 0.0
    shared_state._maybe_prune(start + 2 * 3600)

    assert (
        shared_state.peek(
            BUCKET,
            window_seconds=86_400,
            now=start + 2 * 3600,
            window_start=start,
        )
        == 1
    )
