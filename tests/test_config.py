import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot  # noqa: E402


def write_env(text):
    fd, path = tempfile.mkstemp(suffix=".env")
    with os.fdopen(fd, "w") as f:
        f.write(text)
    return path


class TestConfig(unittest.TestCase):
    def test_parses_env_with_comments_blanks_quotes(self):
        path = write_env('# comment\n\nTG_BOT_TOKEN="abc123"\nTG_CHAT_ID=42\n')
        self.addCleanup(os.remove, path)
        c = bot.load_config(environ={}, env_file=path)
        self.assertEqual(c.tg_bot_token, "abc123")
        self.assertEqual(c.tg_chat_id, 42)

    def test_environ_overrides_env_file(self):
        path = write_env("TG_BOT_TOKEN=fromfile\nTG_CHAT_ID=111\n")
        self.addCleanup(os.remove, path)
        c = bot.load_config(environ={"TG_CHAT_ID": "999"}, env_file=path)
        self.assertEqual(c.tg_chat_id, 999)
        self.assertEqual(c.tg_bot_token, "fromfile")

    def test_missing_token_raises(self):
        path = write_env("TG_CHAT_ID=1\n")
        self.addCleanup(os.remove, path)
        with self.assertRaises(bot.ConfigError):
            bot.load_config(environ={}, env_file=path)

    def test_bad_int_raises(self):
        path = write_env("TG_BOT_TOKEN=x\nTG_CHAT_ID=1\nFEED_STALE_SEC=notanumber\n")
        self.addCleanup(os.remove, path)
        with self.assertRaises(bot.ConfigError):
            bot.load_config(environ={}, env_file=path)

    def test_mask_secret(self):
        self.assertNotIn("secret", bot.mask_secret("supersecrettoken1234"))
        self.assertEqual(bot.mask_secret("short"), "***")


if __name__ == "__main__":
    unittest.main()
