import email.message
import io
import json
import os
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import usage  # noqa: E402


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_error(code, retry_after=None):
    hdrs = email.message.Message()
    if retry_after is not None:
        hdrs["Retry-After"] = retry_after
    return urllib.error.HTTPError("u", code, "err", hdrs, None)


class TestFetchUsageApi(unittest.TestCase):
    def test_200_normalizes_and_sets_headers(self):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["req"] = req
            return FakeResp(json.dumps(
                {"five_hour": {"utilization": 6.0, "resets_at": 1782570000}}
            ).encode())

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            out = usage.fetch_usage_api("tok", "2.1.180")
        self.assertEqual(out[0]["util_pct"], 6.0)
        req = captured["req"]
        self.assertEqual(req.headers["Authorization"], "Bearer tok")
        self.assertEqual(req.headers["Anthropic-beta"], usage.ANTHROPIC_BETA)
        self.assertEqual(req.headers["User-agent"], "claude-code/2.1.180")

    def test_429_with_retry_after(self):
        with mock.patch("urllib.request.urlopen",
                        side_effect=http_error(429, "120")):
            with self.assertRaises(usage.RateLimited) as cm:
                usage.fetch_usage_api("tok")
        self.assertEqual(cm.exception.retry_after, 120)

    def test_429_without_retry_after(self):
        with mock.patch("urllib.request.urlopen", side_effect=http_error(429)):
            with self.assertRaises(usage.RateLimited) as cm:
                usage.fetch_usage_api("tok")
        self.assertIsNone(cm.exception.retry_after)

    def test_401(self):
        with mock.patch("urllib.request.urlopen", side_effect=http_error(401)):
            with self.assertRaises(usage.AuthError):
                usage.fetch_usage_api("tok")

    def test_network_error(self):
        with mock.patch("urllib.request.urlopen",
                        side_effect=urllib.error.URLError("boom")):
            with self.assertRaises(usage.UsageError):
                usage.fetch_usage_api("tok")


if __name__ == "__main__":
    unittest.main()
