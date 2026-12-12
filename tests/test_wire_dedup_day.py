"""El dedup del pipeline puede seguir un ciclo distinto al UTC."""

from __future__ import annotations

import datetime as dt
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

from backend.app.wire.pending import DailyDedup

BRT = ZoneInfo("America/Sao_Paulo")


def _cycle_day(moment: dt.datetime) -> str:
    local = moment.astimezone(BRT)
    return (local - dt.timedelta(hours=13)).strftime("%Y-%m-%d")


def test_daily_dedup_resets_at_13_brt() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        dedup = DailyDedup(Path(tmp) / "dedup.json", day_fn=_cycle_day)
        before = dt.datetime(2026, 12, 13, 12, 59, tzinfo=BRT)
        after = dt.datetime(2026, 12, 13, 13, 0, tzinfo=BRT)

        dedup.mark("123456789", "likesffx", now=before)

        assert dedup.seen("123456789", "likesffx", now=before) is not None
        assert dedup.seen("123456789", "likesffx", now=after) is None
