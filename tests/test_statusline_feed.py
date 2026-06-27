import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "statusline_feed.py")
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "statusline_input.json")


class TestStatuslineFeed(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.feed = os.path.join(self.dir, "usage_feed.json")
        self.env = dict(os.environ, USAGE_FEED_PATH=self.feed)

    def run_feed(self, stdin_bytes):
        return subprocess.run([sys.executable, SCRIPT], input=stdin_bytes,
                              env=self.env, capture_output=True)

    def test_valid_stdin_writes_feed(self):
        with open(FIXTURE, "rb") as f:
            r = self.run_feed(f.read())
        self.assertEqual(r.returncode, 0)
        with open(self.feed) as f:
            data = json.load(f)
        self.assertIn("written_at", data)
        self.assertEqual(data["version"], "2.1.177")
        self.assertIn("five_hour", data["rate_limits"])
        self.assertTrue(r.stdout.strip())  # non-empty status line

    def test_broken_stdin_keeps_previous_feed(self):
        with open(FIXTURE, "rb") as f:
            self.run_feed(f.read())
        before = open(self.feed).read()
        r = self.run_feed(b"{not json")
        self.assertEqual(r.returncode, 0)  # never crashes the status bar
        self.assertEqual(open(self.feed).read(), before)  # untouched


if __name__ == "__main__":
    unittest.main()
