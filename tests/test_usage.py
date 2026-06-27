import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import usage  # noqa: E402


class TestNormalize(unittest.TestCase):
    def test_statusline_format(self):
        out = usage.normalize_windows(
            {"five_hour": {"used_percentage": 51, "resets_at": 1782570000}})
        self.assertEqual(out[0],
                         {"name": "five_hour", "util_pct": 51.0,
                          "resets_at_epoch": 1782570000})

    def test_api_format_iso(self):
        out = usage.normalize_windows(
            {"seven_day": {"utilization": 35.0,
                           "resets_at": "2026-06-27T03:59:59+00:00"}})
        self.assertEqual(out[0]["util_pct"], 35.0)
        self.assertEqual(out[0]["resets_at_epoch"], 1782532799)

    def test_iso_with_z(self):
        out = usage.normalize_windows(
            {"x": {"utilization": 1, "resets_at": "2026-06-27T03:59:59Z"}})
        self.assertEqual(out[0]["resets_at_epoch"], 1782532799)

    def test_unknown_window_and_opus_included(self):
        out = usage.normalize_windows({
            "seven_day_opus": {"utilization": 0.0, "resets_at": 1782570000},
            "seven_day_haiku": {"utilization": 2.0, "resets_at": 1782570000},
        })
        names = {w["name"] for w in out}
        self.assertEqual(names, {"seven_day_opus", "seven_day_haiku"})

    def test_broken_window_skipped_others_kept(self):
        out = usage.normalize_windows({
            "good": {"used_percentage": 10, "resets_at": 1782570000},
            "bad": {"used_percentage": 10, "resets_at": "not-a-date"},
        })
        self.assertEqual([w["name"] for w in out], ["good"])

    def test_missing_window_no_crash(self):
        self.assertEqual(usage.normalize_windows({}), [])
        self.assertEqual(usage.normalize_windows(None), [])


class TestDisplayNames(unittest.TestCase):
    def test_known(self):
        self.assertEqual(usage.window_display_name("five_hour"), "5-часовое")

    def test_unknown_prettified(self):
        self.assertEqual(usage.window_display_name("seven_day_haiku"),
                         "seven day haiku")


if __name__ == "__main__":
    unittest.main()
