import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import usage  # noqa: E402


def write(text):
    fd, path = tempfile.mkstemp()
    with os.fdopen(fd, "w") as f:
        f.write(text)
    return path


class TestCredentials(unittest.TestCase):
    def setUp(self):
        # Force the file path (non-macOS) branch regardless of host OS.
        p = mock.patch.object(usage.sys, "platform", "linux")
        p.start()
        self.addCleanup(p.stop)

    def test_reads_token_from_file(self):
        path = write(json.dumps({"claudeAiOauth": {"accessToken": "tok-123"}}))
        self.addCleanup(os.remove, path)
        self.assertEqual(usage.read_access_token(path), "tok-123")

    def test_missing_file_raises(self):
        with self.assertRaises(usage.UsageError):
            usage.read_access_token("/no/such/credentials.json")

    def test_malformed_no_token_raises(self):
        path = write(json.dumps({"claudeAiOauth": {}}))
        self.addCleanup(os.remove, path)
        with self.assertRaises(usage.UsageError):
            usage.read_access_token(path)


if __name__ == "__main__":
    unittest.main()
