"""Usage provider: normalization, credentials, and the lazy fallback poll.

Primary data comes from usage_feed.json (written by statusline_feed.py). When
that feed is stale and a window's reset is due, the bot may fall back to the
undocumented GET /api/oauth/usage endpoint — see should_poll_usage_api().
"""
import datetime
import json
import logging
import os
import subprocess
import sys
import urllib.error
import urllib.request

log = logging.getLogger("usage")

USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
ANTHROPIC_BETA = "oauth-2025-04-20"
# Used in User-Agent when the feed has no version yet (POLL-1).
FALLBACK_CC_VERSION = "2.1.177"

# Human-readable window names (TARIFF-2). Unknown keys fall back to a prettified
# version of the key, so new windows need no code change.
WINDOW_NAMES = {
    "five_hour": "5-часовое",
    "seven_day": "недельное",
    "seven_day_opus": "недельное (Opus)",
    "seven_day_sonnet": "недельное (Sonnet)",
}


def window_display_name(name):
    return WINDOW_NAMES.get(name, name.replace("_", " "))


class UsageError(Exception):
    """Generic usage-source failure (network, parse, etc.)."""


class AuthError(UsageError):
    """401 from the usage endpoint — token likely expired."""


class RateLimited(UsageError):
    """429 from the usage endpoint."""

    def __init__(self, retry_after):
        super().__init__("rate limited")
        self.retry_after = retry_after  # seconds, or None


# --- Normalization -----------------------------------------------------------

def _to_epoch(resets_at):
    """Accept Unix timestamp (statusLine) or ISO 8601 string (API)."""
    if isinstance(resets_at, (int, float)):
        return int(resets_at)
    if isinstance(resets_at, str):
        s = resets_at.replace("Z", "+00:00")
        return int(datetime.datetime.fromisoformat(s).timestamp())
    raise ValueError("unsupported resets_at: %r" % (resets_at,))


def normalize_windows(rate_limits):
    """Map a rate_limits dict (either source format) to a list of windows
    {name, util_pct, resets_at_epoch}. Broken windows are logged and skipped,
    never crash the whole process (TARIFF-1)."""
    out = []
    for name, win in (rate_limits or {}).items():
        try:
            pct = win.get("used_percentage")
            if pct is None:
                pct = win["utilization"]
            out.append({
                "name": name,
                "util_pct": float(pct),
                "resets_at_epoch": _to_epoch(win["resets_at"]),
            })
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            log.warning("skipping malformed window %r: %s", name, e)
    return out


# --- Credentials -------------------------------------------------------------

def read_access_token(credentials_path=None):
    """Read Claude Code OAuth access token. macOS -> Keychain, else -> file.
    Re-read on every fallback request (the token rotates often, 4.3).
    Raises UsageError on any failure; never logs the token."""
    try:
        if sys.platform == "darwin":
            raw = subprocess.check_output(
                ["security", "find-generic-password", "-s",
                 "Claude Code-credentials", "-w"],
                stderr=subprocess.DEVNULL,
            ).decode()
        else:
            path = credentials_path or os.path.expanduser("~/.claude/.credentials.json")
            with open(os.path.expanduser(path)) as f:
                raw = f.read()
        token = json.loads(raw)["claudeAiOauth"]["accessToken"]
        if not token:
            raise UsageError("empty access token")
        return token
    except (subprocess.CalledProcessError, FileNotFoundError,
            json.JSONDecodeError, KeyError) as e:
        raise UsageError("cannot read access token: %s" % type(e).__name__)


# --- Fallback HTTP client ----------------------------------------------------

def fetch_usage_api(token, cc_version=None):
    """GET /api/oauth/usage and return normalized windows.
    Raises AuthError (401), RateLimited (429), or UsageError (network/parse)."""
    ua = "claude-code/%s" % (cc_version or FALLBACK_CC_VERSION)
    req = urllib.request.Request(USAGE_URL, headers={
        "Authorization": "Bearer %s" % token,
        "anthropic-beta": ANTHROPIC_BETA,
        "User-Agent": ua,  # POLL-1: mandatory, else instant 401/429.
    })
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode())
        return normalize_windows(data)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise AuthError("401 unauthorized")
        if e.code == 429:
            ra = e.headers.get("Retry-After") if e.headers else None
            try:
                ra = int(ra) if ra is not None else None
            except ValueError:
                ra = None
            raise RateLimited(ra)
        raise UsageError("HTTP %s" % e.code)
    except (urllib.error.URLError, json.JSONDecodeError, ValueError) as e:
        raise UsageError("usage fetch failed: %s" % type(e).__name__)


# --- Lazy poll policy (POLL-2, section 1.5) ----------------------------------

def should_poll_usage_api(state, feed_age, now, config):
    """Decide whether the fallback endpoint may be queried right now.

    All must hold: at least one known window; the nearest known reset is due
    (with buffer); the feed is missing/stale; not inside a 429 backoff; and the
    min interval since the last poll has elapsed. feed_age is seconds since the
    feed was written, or None if there is no feed."""
    windows = state.get("windows") or {}
    seen = [w.get("last_seen_resets_at") for w in windows.values()
            if w.get("last_seen_resets_at")]
    if not seen:
        return False
    if now < min(seen) + config.reset_buffer_sec:
        return False
    if feed_age is not None and feed_age <= config.feed_stale_sec:
        return False  # fresh statusLine feed — no API call (acceptance #7).

    poll = state.get("polling") or {}
    blocked = poll.get("usage_poll_blocked_until")
    if blocked and now < blocked:
        return False
    last = poll.get("last_usage_poll_at")
    if last and now - last < config.min_usage_poll_interval_sec:
        return False
    return True
