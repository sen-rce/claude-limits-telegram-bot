import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot  # noqa: E402


class TestSendMessage(unittest.TestCase):
    def test_success(self):
        with mock.patch.object(bot, "_tg_call", return_value={"ok": True}) as m:
            self.assertTrue(bot.tg_send_message("tok", 1, "hi"))
        self.assertEqual(m.call_count, 1)

    def test_transient_then_success(self):
        with mock.patch.object(bot, "_tg_call",
                               side_effect=[RuntimeError("x"), {"ok": True}]), \
             mock.patch.object(bot.time, "sleep"):
            self.assertTrue(bot.tg_send_message("tok", 1, "hi"))

    def test_permanent_failure_returns_false(self):
        with mock.patch.object(bot, "_tg_call", side_effect=RuntimeError("x")), \
             mock.patch.object(bot.time, "sleep"):
            self.assertFalse(bot.tg_send_message("tok", 1, "hi"))


class TestRunOnceCommands(unittest.TestCase):
    def test_ignores_foreign_chat_and_tracks_offset(self):
        cfg = types.SimpleNamespace(
            timezone=None, state_file="/dev/null", reset_buffer_sec=30,
            warn_threshold=None, error_alert_cooldown_sec=21600)
        state = bot.default_state()
        updates = [
            {"update_id": 10, "message": {"chat": {"id": 999}, "text": "/help"}},
            {"update_id": 11, "message": {"chat": {"id": 42}, "text": "/help"}},
        ]
        sent = []
        with mock.patch.object(bot, "tg_get_updates", return_value=updates), \
             mock.patch.object(bot, "get_usage", return_value=([], "none", [])), \
             mock.patch.object(bot, "save_state"), \
             mock.patch.object(bot, "tg_send_message",
                               side_effect=lambda t, c, txt: sent.append((c, txt)) or True):
            bot.run_once(state, cfg, "tok", 42)
        # Only the owner's command produced a reply.
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][0], 42)
        # Offset advanced past both updates.
        self.assertEqual(state["telegram"]["last_update_id"], 11)


if __name__ == "__main__":
    unittest.main()
