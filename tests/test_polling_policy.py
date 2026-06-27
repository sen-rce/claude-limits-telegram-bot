import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import usage  # noqa: E402

CFG = types.SimpleNamespace(reset_buffer_sec=30, feed_stale_sec=600,
                            min_usage_poll_interval_sec=300)
NOW = 1_000_000


def state(last_seen=None, polling=None):
    windows = {}
    if last_seen is not None:
        windows["five_hour"] = {"last_seen_resets_at": last_seen}
    return {"windows": windows, "polling": polling or {}}


class TestPollPolicy(unittest.TestCase):
    def test_no_known_windows(self):
        self.assertFalse(usage.should_poll_usage_api(state(), None, NOW, CFG))

    def test_fresh_feed_no_poll(self):
        # Reset is due, but feed is fresh -> never poll (acceptance #7).
        s = state(last_seen=NOW - 100)
        self.assertFalse(usage.should_poll_usage_api(s, feed_age=10, now=NOW, config=CFG))

    def test_stale_feed_near_reset_polls(self):
        s = state(last_seen=NOW - 100)
        self.assertTrue(usage.should_poll_usage_api(s, feed_age=999, now=NOW, config=CFG))

    def test_reset_not_due_no_poll(self):
        s = state(last_seen=NOW + 5000)
        self.assertFalse(usage.should_poll_usage_api(s, feed_age=None, now=NOW, config=CFG))

    def test_429_backoff_no_poll(self):
        s = state(last_seen=NOW - 100, polling={"usage_poll_blocked_until": NOW + 500})
        self.assertFalse(usage.should_poll_usage_api(s, feed_age=None, now=NOW, config=CFG))

    def test_min_interval_not_elapsed(self):
        s = state(last_seen=NOW - 100, polling={"last_usage_poll_at": NOW - 100})
        self.assertFalse(usage.should_poll_usage_api(s, feed_age=None, now=NOW, config=CFG))


if __name__ == "__main__":
    unittest.main()
