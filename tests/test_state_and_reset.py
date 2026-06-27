import os
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot  # noqa: E402

CFG = types.SimpleNamespace(reset_buffer_sec=30, warn_threshold=None)
NOW = 1_000_000


def win(name, resets_at, util=10.0):
    return {"name": name, "resets_at_epoch": resets_at, "util_pct": util}


class TestColdStart(unittest.TestCase):
    def test_empty_state_seeds_without_notifying(self):
        st = bot.default_state()
        events = bot.process_usage(st, [win("five_hour", NOW + 1000)], NOW, CFG)
        self.assertEqual(events, [])
        self.assertEqual(st["windows"]["five_hour"]["last_seen_resets_at"], NOW + 1000)


class TestReset(unittest.TestCase):
    def setUp(self):
        self.st = bot.default_state()
        self.st["windows"]["five_hour"] = {
            "last_seen_resets_at": NOW - 100,  # already in the past
            "last_notified_resets_at": None,
            "warned_for_resets_at": None,
        }

    def test_detects_reset_once(self):
        events = bot.process_usage(self.st, [win("five_hour", NOW + 5000)], NOW, CFG)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["kind"], "reset")
        # Caller commits on successful send; then a re-run is a no-op (dedup).
        bot.commit_event(self.st, events[0])
        again = bot.process_usage(self.st, [win("five_hour", NOW + 5000)], NOW, CFG)
        self.assertEqual(again, [])

    def test_sliding_window_no_false_positive(self):
        # resets_at moved forward but old window not yet expired.
        self.st["windows"]["five_hour"]["last_seen_resets_at"] = NOW + 10
        events = bot.process_usage(self.st, [win("five_hour", NOW + 20)], NOW, CFG)
        self.assertEqual(events, [])
        self.assertEqual(self.st["windows"]["five_hour"]["last_seen_resets_at"], NOW + 20)

    def test_new_extra_window_seeded_silently(self):
        events = bot.process_usage(
            self.st,
            [win("five_hour", NOW - 100), win("seven_day_opus", NOW + 9000)],
            NOW, CFG)
        self.assertEqual(events, [])
        self.assertIn("seven_day_opus", self.st["windows"])

    def test_disappeared_window_no_crash(self):
        # five_hour known in state but absent from usage -> must not raise.
        events = bot.process_usage(self.st, [], NOW, CFG)
        self.assertEqual(events, [])


class TestWarnThreshold(unittest.TestCase):
    def test_warns_once_per_window(self):
        cfg = types.SimpleNamespace(reset_buffer_sec=30, warn_threshold=80.0)
        st = bot.default_state()
        st["windows"]["five_hour"] = {"last_seen_resets_at": NOW + 1000,
                                      "last_notified_resets_at": None,
                                      "warned_for_resets_at": None}
        evs = bot.process_usage(st, [win("five_hour", NOW + 1000, util=85)], NOW, cfg)
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0]["kind"], "warn")
        bot.commit_event(st, evs[0])
        evs2 = bot.process_usage(st, [win("five_hour", NOW + 1000, util=90)], NOW, cfg)
        self.assertEqual(evs2, [])


class TestStateStore(unittest.TestCase):
    def test_load_save_roundtrip(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "bot_state.json")
        self.assertEqual(bot.load_state(path), bot.default_state())  # missing -> default
        st = bot.default_state()
        st["telegram"]["last_update_id"] = 77
        bot.save_state(path, st)
        self.assertEqual(bot.load_state(path)["telegram"]["last_update_id"], 77)

    def test_corrupt_state_raises_clear_error(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "bot_state.json")
        with open(path, "w") as f:
            f.write("{not json")
        with self.assertRaises(bot.ConfigError):
            bot.load_state(path)


if __name__ == "__main__":
    unittest.main()
