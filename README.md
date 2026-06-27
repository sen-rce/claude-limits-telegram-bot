# claude-limits-bot

A tiny background daemon that pings you on **Telegram the moment your Claude
Code usage limits reset** — so you stop refreshing `/usage` by hand.

It reads your limit state from Claude Code's official `statusLine` feed (free,
no token, no rate limit) while you work, and lazily falls back to the
undocumented `/api/oauth/usage` endpoint only to catch a reset that happens
while you're idle.

- **Pure Python 3.9+ standard library.** No `pip install`, no dependencies.
- One owner, one Telegram chat. Ignores everyone else.
- Works on Pro / Max / Team — extra windows (e.g. `seven_day_opus`) are tracked
  automatically.

---

## Two ways to use this repo

### 1. Build & set it up with an agent (recommended)

This repo is a **build-kit**. Open it in Claude Code and follow
**[AGENT_BUILD.md](AGENT_BUILD.md)** — hand that one file to the agent and it
will verify the code against the spec, then walk you through the whole setup
interactively (BotFather, chat ID, statusLine, autostart) and demonstrate a real
reset notification.

```bash
git clone <this-repo>
cd claude-limits-bot
# open the folder in Claude Code, then: "follow AGENT_BUILD.md"
```

The spec the agent follows lives in [docs/SPEC.md](docs/SPEC.md) and
[docs/TASKS.md](docs/TASKS.md). A finished reference implementation is included
at the repo root.

### 2. Run the reference implementation yourself

Skip the agent and do the manual steps below.

---

## Requirements

- Claude Code **2.1.80+**, installed and logged in.
- Python 3.9+ (`python3` — already present on macOS).
- A Telegram account.

## Manual setup

### 1. Create the Telegram bot

1. Open [@BotFather](https://t.me/BotFather), send `/newbot`, follow the prompts.
2. Copy the token (looks like `123456:ABC-DEF...`). This is your `TG_BOT_TOKEN`.

### 2. Find your chat ID

1. Send any message to your new bot.
2. Open `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` in a browser.
3. Find `"chat":{"id":NNNNNNN}` — that number is your `TG_CHAT_ID`.

### 3. Register the statusLine feed

Add this to `~/.claude/settings.json` (use the **absolute** path; quote it if it
contains spaces):

```json
{
  "statusLine": {
    "type": "command",
    "command": "python3 \"/absolute/path/to/claude-limits-bot/statusline_feed.py\""
  }
}
```

⚠️ If you already have a custom `statusLine`, this overwrites it — this version
does not chain multiple statusLine scripts. The script also prints a short
`5h 51% | 7d 25%` line so your status bar still shows something useful.

**Restart Claude Code** for it to activate. After your next turn a
`usage_feed.json` appears next to the script (verify with
`python3 -m json.tool usage_feed.json`).

### 4. Configure secrets

```bash
cp .env.example .env
chmod 600 .env
# edit .env: fill in TG_BOT_TOKEN and TG_CHAT_ID
```

### 5. Run

```bash
python3 bot.py
```

Send `/start` to your bot — it should reply. Then `/status` for current limits,
`/help` for commands.

## Run it permanently

- **macOS (launchd):** [deploy/claude-limits-bot.plist](deploy/claude-limits-bot.plist).
  Install as a **user-agent** in `gui/$UID` so the daemon can reach the login
  Keychain for the fallback token. If the Keychain is unreachable, the primary
  statusLine path still works without a token.
- **Linux (systemd):** [deploy/claude-limits-bot.service](deploy/claude-limits-bot.service).

## Configuration

All optional except the two tokens; set in `.env` or the environment
(environment wins). Full list in [.env.example](.env.example).

| Variable | Purpose | Default |
|---|---|---|
| `TG_BOT_TOKEN` | Telegram bot token | **required** |
| `TG_CHAT_ID` | Your chat ID | **required** |
| `USAGE_FEED_PATH` | statusLine feed file | `./usage_feed.json` |
| `STATE_FILE` | dedup / offset state | `./bot_state.json` |
| `FEED_STALE_SEC` | feed age before it's "stale" | `600` |
| `RESET_BUFFER_SEC` | wait after reset before verifying | `30` |
| `POLL_BACKOFF_SEC` | backoff on 429 without `Retry-After` | `600` |
| `WARN_THRESHOLD` | optional %-used pre-warning | off |
| `TIMEZONE` | tz for times in messages (e.g. `Europe/London`) | system |
| `LOG_LEVEL` | `INFO` / `DEBUG` / ... | `INFO` |

## Troubleshooting

- **`/status` says "no fresh data"** — do a turn in Claude Code so the feed
  populates, or check the `statusLine` path in `settings.json` (and that you
  restarted Claude Code).
- **No reset notification while idle** — the fallback endpoint needs a readable
  Claude token; on macOS make sure the daemon runs in `gui/$UID`.
- **Token expired alert** — run `claude` and `/login` again. statusLine keeps
  working meanwhile.

## A note on the fallback endpoint

`/api/oauth/usage` is **undocumented** and aggressively rate-limited. It is only
used lazily (never on a timer), and the `anthropic-beta` header is versioned —
it may break someday. If it does, the bot degrades gracefully to the statusLine
feed.

## Tests

```bash
python3 -m unittest discover -s tests
```

## License

MIT — see [LICENSE](LICENSE).
