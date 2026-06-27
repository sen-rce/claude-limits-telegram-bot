#!/usr/bin/env python3
"""Claude limits Telegram bot — single-threaded daemon.

Reads usage from the statusLine feed (usage.py), detects window resets, and
pushes a Telegram notification on each reset. A getUpdates long-poll doubles as
both the command handler and the "sleep until next reset", so the rate-limited
fallback endpoint is left alone while the feed is fresh.
"""
import datetime
import json
import logging
import os
import signal
import time
import urllib.parse
import urllib.request

from usage import (
    normalize_windows, read_access_token, fetch_usage_api,
    should_poll_usage_api, window_display_name,
    UsageError, AuthError, RateLimited,
)

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

log = logging.getLogger("bot")
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
TG_API = "https://api.telegram.org/bot%s/%s"


# --- Config ------------------------------------------------------------------

class ConfigError(Exception):
    pass


class Config:
    pass


def parse_env_file(path):
    """Minimal .env parser: KEY=VALUE, ignoring blanks, comments, and quotes."""
    out = {}
    if not os.path.exists(path):
        return out
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            val = val.strip().strip('"').strip("'")
            out[key.strip()] = val
    return out


def _resolve(path):
    return path if os.path.isabs(path) else os.path.join(PROJECT_DIR, path)


def load_config(environ=None, env_file=None):
    environ = os.environ if environ is None else environ
    env_file = os.path.join(PROJECT_DIR, ".env") if env_file is None else env_file
    file_vals = parse_env_file(env_file)

    def get(key, default=None):
        # Real environment overrides .env (TASK-0.2).
        return environ.get(key, file_vals.get(key, default))

    def get_int(key, default):
        raw = get(key, None)
        if raw in (None, ""):
            return default
        try:
            return int(raw)
        except ValueError:
            raise ConfigError("%s must be an integer, got %r" % (key, raw))

    c = Config()
    c.tg_bot_token = get("TG_BOT_TOKEN")
    c.tg_chat_id = get("TG_CHAT_ID")
    if not c.tg_bot_token:
        raise ConfigError("TG_BOT_TOKEN is required (see .env.example)")
    if not c.tg_chat_id:
        raise ConfigError("TG_CHAT_ID is required (see .env.example)")
    try:
        c.tg_chat_id = int(c.tg_chat_id)
    except ValueError:
        raise ConfigError("TG_CHAT_ID must be an integer")

    c.usage_feed_path = _resolve(get("USAGE_FEED_PATH", "usage_feed.json"))
    c.state_file = _resolve(get("STATE_FILE", "bot_state.json"))
    c.feed_stale_sec = get_int("FEED_STALE_SEC", 600)
    c.reset_buffer_sec = get_int("RESET_BUFFER_SEC", 30)
    c.poll_backoff_sec = get_int("POLL_BACKOFF_SEC", 600)
    c.min_usage_poll_interval_sec = get_int("MIN_USAGE_POLL_INTERVAL_SEC", 300)
    c.error_alert_cooldown_sec = get_int("ERROR_ALERT_COOLDOWN_SEC", 21600)
    warn = get("WARN_THRESHOLD", "")
    c.warn_threshold = float(warn) if warn not in (None, "") else None
    c.claude_credentials_path = get("CLAUDE_CREDENTIALS_PATH", None)
    c.timezone = get("TIMEZONE", None) or None
    c.log_level = get("LOG_LEVEL", "INFO")
    return c


# --- Secrets / logging -------------------------------------------------------

def mask_secret(s):
    if not s or len(s) < 8:
        return "***"
    return "%s...%s" % (s[:4], s[-4:])


def setup_logging(level):
    logging.basicConfig(
        level=getattr(logging, str(level).upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


# --- State store -------------------------------------------------------------

def default_state():
    return {
        "version": 1,
        "telegram": {"last_update_id": 0},
        "windows": {},
        "alerts": {},
        "polling": {},
    }


def load_state(path):
    if not os.path.exists(path):
        return default_state()
    try:
        with open(path) as f:
            state = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        raise ConfigError("state file %s is corrupt (%s); fix or delete it"
                          % (path, type(e).__name__))
    for k, v in default_state().items():
        state.setdefault(k, v)
    return state


def save_state(path, state):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, path)


# --- Telegram ----------------------------------------------------------------

def _tg_call(token, method, params, timeout):
    url = TG_API % (token, method)
    data = urllib.parse.urlencode(params).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=timeout) as r:
        return json.loads(r.read().decode())


def tg_send_message(token, chat_id, text, retries=3):
    for attempt in range(retries):
        try:
            _tg_call(token, "sendMessage",
                     {"chat_id": chat_id, "text": text}, timeout=20)
            return True
        except Exception as e:
            log.warning("sendMessage failed (attempt %d/%d): %s",
                        attempt + 1, retries, type(e).__name__)
            time.sleep(2)
    log.error("sendMessage giving up; will retry next cycle")
    return False


def tg_get_updates(token, offset, timeout):
    try:
        resp = _tg_call(token, "getUpdates",
                        {"offset": offset, "timeout": timeout},
                        timeout=timeout + 10)
        return resp.get("result", [])
    except Exception as e:
        log.warning("getUpdates failed: %s", type(e).__name__)
        return []


# --- Usage acquisition -------------------------------------------------------

def read_feed(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def get_usage(state, config, now):
    """Return (windows, source, alerts). Uses the fresh feed; only falls back
    to the API when policy allows (acceptance #7)."""
    alerts = []
    feed = read_feed(config.usage_feed_path)
    feed_age = (now - feed["written_at"]) if feed and feed.get("written_at") else None
    feed_windows = normalize_windows(feed.get("rate_limits")) if feed else []

    if should_poll_usage_api(state, feed_age, now, config):
        poll = state.setdefault("polling", {})
        poll["last_usage_poll_at"] = now
        try:
            token = read_access_token(config.claude_credentials_path)
            version = feed.get("version") if feed else None
            windows = fetch_usage_api(token, version)
            log.info("fallback usage poll ok (%d windows)", len(windows))
            return windows, "api", alerts
        except RateLimited as e:
            wait = e.retry_after or config.poll_backoff_sec
            poll["usage_poll_blocked_until"] = now + wait
            log.warning("usage endpoint 429, backoff %ss", wait)
        except AuthError:
            poll["usage_poll_blocked_until"] = now + config.poll_backoff_sec
            alerts.append(("credentials",
                "⚠️ Claude Code: токен истёк, нужен повторный вход "
                "(запустите `claude` и /login). Уведомления о сбросе через "
                "statusLine продолжают работать."))
            log.warning("usage endpoint 401 — token expired")
        except UsageError as e:
            poll["usage_poll_blocked_until"] = now + config.poll_backoff_sec
            log.warning("usage poll failed: %s", e)
    return feed_windows, ("feed" if feed_windows else "none"), alerts


# --- Reset detection / dedup (section 7) -------------------------------------

def process_usage(state, windows, now, config):
    """Mutate state for newly-seen windows and sliding tracking; return a list
    of pending events. Events are NOT committed here — the caller commits only
    after a successful send, so a Telegram failure never loses a reset."""
    events = []
    wstate = state.setdefault("windows", {})
    for w in windows:
        name, cur, util = w["name"], w["resets_at_epoch"], w["util_pct"]
        st = wstate.get(name)
        if st is None:
            # Cold start / new window: seed silently, never notify (FR-6).
            wstate[name] = {"last_seen_resets_at": cur,
                            "last_notified_resets_at": None,
                            "warned_for_resets_at": None}
            continue

        last_seen = st.get("last_seen_resets_at")
        if cur > last_seen:
            if now >= last_seen + config.reset_buffer_sec:
                # Old window expired AND a later window began -> real reset.
                if st.get("last_notified_resets_at") != cur:
                    events.append({"name": name, "kind": "reset",
                                   "resets_at": cur, "util_pct": util})
            else:
                # resets_at moved before the old window expired -> sliding,
                # not a reset; track silently (no false positive).
                st["last_seen_resets_at"] = cur

        if config.warn_threshold is not None and util >= config.warn_threshold:
            if st.get("warned_for_resets_at") != cur:
                events.append({"name": name, "kind": "warn",
                               "resets_at": cur, "util_pct": util})
    return events


def commit_event(state, ev):
    st = state["windows"][ev["name"]]
    if ev["kind"] == "reset":
        st["last_seen_resets_at"] = ev["resets_at"]
        st["last_notified_resets_at"] = ev["resets_at"]
    elif ev["kind"] == "warn":
        st["warned_for_resets_at"] = ev["resets_at"]


def maybe_alert(state, key, now, cooldown):
    """Rate-limit duplicate error alerts (section 1.9)."""
    alerts = state.setdefault("alerts", {})
    k = "last_%s_alert_at" % key
    last = alerts.get(k)
    if last and now - last < cooldown:
        return False
    alerts[k] = now
    return True


# --- Formatting --------------------------------------------------------------

def fmt_local(epoch, tz_name):
    dt = datetime.datetime.fromtimestamp(epoch, tz=datetime.timezone.utc)
    if tz_name and ZoneInfo:
        try:
            return dt.astimezone(ZoneInfo(tz_name)).strftime("%d.%m %H:%M")
        except Exception:
            pass
    return dt.astimezone().strftime("%d.%m %H:%M")


def format_reset(ev, tz):
    return ("♻️ Лимит сброшен: %s\nИспользовано сейчас: %d%%\n"
            "Следующий сброс: %s" % (window_display_name(ev["name"]),
                                     round(ev["util_pct"]),
                                     fmt_local(ev["resets_at"], tz)))


def format_warn(ev, tz, threshold):
    return ("⚠️ %s: использовано %d%% (порог %g%%)\nСброс: %s"
            % (window_display_name(ev["name"]), round(ev["util_pct"]),
               threshold, fmt_local(ev["resets_at"], tz)))


def format_status(windows, tz):
    if not windows:
        return ("Нет свежих данных о лимитах. Поработайте немного в Claude Code, "
                "чтобы statusLine обновил фид.")
    lines = ["\U0001f4ca Текущие лимиты:"]
    for w in sorted(windows, key=lambda x: x["resets_at_epoch"]):
        lines.append("• %s: %d%% — сброс %s" % (
            window_display_name(w["name"]), round(w["util_pct"]),
            fmt_local(w["resets_at_epoch"], tz)))
    return "\n".join(lines)


HELP_TEXT = ("Команды:\n/status — текущие лимиты\n/start — проверка связи\n"
             "/help — эта справка")


def handle_command(text, windows, tz):
    cmd = text.strip().split()[0].lower().split("@")[0]
    if cmd == "/start":
        return "✅ Бот активен. Уведомлю, когда лимиты Claude сбросятся.\n\n" + HELP_TEXT
    if cmd == "/status":
        return format_status(windows, tz)
    if cmd == "/help":
        return HELP_TEXT
    return None


# --- Main loop ---------------------------------------------------------------

def _next_timeout(state, now):
    seen = [w.get("last_seen_resets_at") for w in state.get("windows", {}).values()
            if w.get("last_seen_resets_at")]
    if not seen:
        return 25
    return max(0, min(25, min(seen) - now))


def run_once(state, config, token, chat_id):
    """One iteration of the loop (extracted for testing)."""
    now = int(time.time())
    updates = tg_get_updates(token, state["telegram"]["last_update_id"] + 1,
                             _next_timeout(state, now))
    now = int(time.time())
    windows, _source, alerts = get_usage(state, config, now)

    for u in updates:
        state["telegram"]["last_update_id"] = max(
            state["telegram"]["last_update_id"], u["update_id"])
        msg = u.get("message") or {}
        if (msg.get("chat") or {}).get("id") != chat_id:
            continue  # ignore everyone but the owner
        text = msg.get("text")
        if not text:
            continue
        cmd = text.strip().split()[0].lower().split("@")[0]
        if cmd == "/status" and not windows:
            # On-demand: a manual /status forces a fresh API poll instead of
            # nagging about the statusLine feed when no fresh data is cached.
            try:
                windows = fetch_usage_api(
                    read_access_token(config.claude_credentials_path))
            except (UsageError, AuthError, RateLimited) as e:
                log.warning("on-demand /status poll failed: %s", e)
        reply = handle_command(text, windows, config.timezone)
        if reply:
            tg_send_message(token, chat_id, reply)

    for key, txt in alerts:
        if maybe_alert(state, key, now, config.error_alert_cooldown_sec):
            tg_send_message(token, chat_id, txt)

    for ev in process_usage(state, windows, now, config):
        txt = (format_reset(ev, config.timezone) if ev["kind"] == "reset"
               else format_warn(ev, config.timezone, config.warn_threshold))
        if tg_send_message(token, chat_id, txt):
            commit_event(state, ev)

    save_state(config.state_file, state)


def run():
    config = load_config()
    setup_logging(config.log_level)
    state = load_state(config.state_file)
    log.info("started; token=%s chat_id=%s", mask_secret(config.tg_bot_token),
             config.tg_chat_id)

    stop = {"flag": False}
    signal.signal(signal.SIGTERM, lambda *_: stop.__setitem__("flag", True))

    while not stop["flag"]:
        try:
            run_once(state, config, config.tg_bot_token, config.tg_chat_id)
        except KeyboardInterrupt:
            break
        except Exception:
            log.exception("loop error; continuing")
            time.sleep(5)
    log.info("shutting down")


if __name__ == "__main__":
    try:
        run()
    except ConfigError as e:
        raise SystemExit("Config error: %s" % e)
