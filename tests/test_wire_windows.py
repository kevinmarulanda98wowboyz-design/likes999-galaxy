"""Pruebas de ventanas horarias y selección de superficie abierta."""
from __future__ import annotations

import datetime as dt
import tempfile
import unittest
from pathlib import Path

from backend.app.wire.windows import SurfaceWindow, Window, WindowSchedule


def _utc(*args: int) -> dt.datetime:
    return dt.datetime(*args, tzinfo=dt.timezone.utc)


class WindowTests(unittest.TestCase):
    def test_daytime_window_and_next_open(self) -> None:
        window = SurfaceWindow(
            "surf",
            windows=(Window(start=dt.time(8, 0), end=dt.time(18, 0)),),
        )
        monday = _utc(2026, 12, 14, 12, 0)  # lunes
        self.assertTrue(window.is_open(monday))
        self.assertFalse(window.is_open(_utc(2026, 12, 14, 19, 0)))
        self.assertEqual(
            window.next_open(_utc(2026, 12, 14, 19, 0)),
            _utc(2026, 12, 15, 8, 0),
        )

    def test_overnight_window(self) -> None:
        window = SurfaceWindow(
            "surf",
            windows=(Window(start=dt.time(22, 0), end=dt.time(2, 0)),),
        )
        self.assertTrue(window.is_open(_utc(2026, 12, 14, 23, 0)))
        self.assertTrue(window.is_open(_utc(2026, 12, 15, 1, 0)))
        self.assertFalse(window.is_open(_utc(2026, 12, 15, 3, 0)))
        self.assertEqual(
            window.next_open(_utc(2026, 12, 15, 3, 0)),
            _utc(2026, 12, 15, 22, 0),
        )

    def test_closed_surface_never_opens(self) -> None:
        window = SurfaceWindow("surf", closed=True)
        self.assertFalse(window.is_open(_utc(2026, 12, 14, 12, 0)))
        self.assertIsNone(window.next_open(_utc(2026, 12, 14, 12, 0)))

    def test_schedule_loads_yaml_and_selects_soonest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "windows.yaml"
            config.write_text(
                "version: 1\n"
                "ventanas:\n"
                "  abierta:\n"
                "    franjas:\n"
                "      - {dias: [0,1,2,3,4,5,6], inicio: '00:00', fin: '23:59'}\n"
                "  cerrada:\n"
                "    cerrada: true\n"
                "  tarde:\n"
                "    franjas:\n"
                "      - {dias: [0,1,2,3,4,5,6], inicio: '18:00', fin: '20:00'}\n",
                encoding="utf-8",
            )
            schedule = WindowSchedule.from_path(config)
        moment = _utc(2026, 12, 14, 12, 0)
        self.assertTrue(schedule.is_open("abierta", moment))
        self.assertFalse(schedule.is_open("cerrada", moment))
        self.assertEqual(schedule.open_names(["abierta", "cerrada"], moment), ["abierta"])
        self.assertEqual(schedule.soonest(["cerrada", "tarde"], moment)[0], "tarde")

    def test_unknown_surface_is_open_for_backward_compatibility(self) -> None:
        schedule = WindowSchedule()
        self.assertTrue(schedule.is_open("desconocida", _utc(2026, 12, 14, 12, 0)))


if __name__ == "__main__":
    unittest.main()
