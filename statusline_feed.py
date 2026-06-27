#!/usr/bin/env python3
"""Claude Code statusLine script.

Registered in ~/.claude/settings.json under "statusLine". On every turn Claude
Code pipes a JSON object to this script's stdin. We persist `rate_limits` and
`version` to usage_feed.json (atomically) and print a short status line to
stdout (Claude Code renders whatever we print).

Must never crash: a failure here would break the user's status bar. On any
error we still print a status line and leave any previous feed untouched.
"""
import json
import os
import sys
import time

# Feed lives next to this script by default so it works regardless of cwd.
DEFAULT_FEED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "usage_feed.json")
FEED_PATH = os.environ.get("USAGE_FEED_PATH", DEFAULT_FEED)


def _write_atomic(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def _status_line(rate_limits):
    """Short human string for Claude Code's status bar, e.g. '5h 51% | 7d 25%'."""
    short = {"five_hour": "5h", "seven_day": "7d", "seven_day_opus": "7d-opus"}
    parts = []
    for name, win in rate_limits.items():
        pct = win.get("used_percentage", win.get("utilization"))
        if pct is None:
            continue
        parts.append("%s %d%%" % (short.get(name, name), round(float(pct))))
    return " | ".join(parts) if parts else "claude limits: n/a"


def main():
    try:
        payload = json.load(sys.stdin)
        rate_limits = payload.get("rate_limits") or {}
        feed = {
            "written_at": int(time.time()),
            "version": payload.get("version"),
            "rate_limits": rate_limits,
        }
        _write_atomic(FEED_PATH, feed)
        print(_status_line(rate_limits))
    except Exception:
        # Never break the status bar; previous feed (if any) is left intact.
        print("claude limits: feed error")


if __name__ == "__main__":
    main()
