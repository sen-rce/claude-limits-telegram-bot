import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot  # noqa: E402

TZ = "UTC"


class TestFormatting(unittest.TestCase):
    def test_reset_message(self):
        ev = {"name": "five_hour", "kind": "reset",
              "resets_at": 1782570000, "util_pct": 6.0}
        msg = bot.format_reset(ev, TZ)
        self.assertIn("5-часовое", msg)
        self.assertIn("6%", msg)
        self.assertIn("Следующий сброс", msg)

    def test_warn_message(self):
        ev = {"name": "seven_day", "kind": "warn",
              "resets_at": 1782570000, "util_pct": 85.0}
        msg = bot.format_warn(ev, TZ, 80.0)
        self.assertIn("недельное", msg)
        self.assertIn("85%", msg)

    def test_status_lists_windows(self):
        windows = [
            {"name": "five_hour", "util_pct": 51.0, "resets_at_epoch": 1782570000},
            {"name": "seven_day", "util_pct": 25.0, "resets_at_epoch": 1783170000},
        ]
        msg = bot.format_status(windows, TZ)
        self.assertIn("5-часовое", msg)
        self.assertIn("недельное", msg)
        self.assertIn("51%", msg)

    def test_status_empty(self):
        self.assertIn("Нет свежих данных", bot.format_status([], TZ))

    def test_unknown_command_returns_none(self):
        self.assertIsNone(bot.handle_command("/frobnicate", [], TZ))

    def test_status_command(self):
        self.assertIn("Нет свежих данных", bot.handle_command("/status", [], TZ))


if __name__ == "__main__":
    unittest.main()
