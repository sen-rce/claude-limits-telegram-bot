# Claude Limits Telegram Bot

> Get a **Telegram message the moment your Claude Code limits reset** — stop
> refreshing `/usage` by hand. You don't build it: hand one file to Claude Code
> and the agent builds and sets it all up for you.

- 🤖 **Set up by an AI agent** — you answer ~2 questions, it does the rest.
- 🪶 **Pure Python 3.9+ standard library.** No `pip install`, no dependencies.
- 🔔 Notifies on 5-hour, weekly, and any extra windows (`seven_day_opus`, …).
- 🔒 One owner, one chat. Your token never leaves your machine.

---

## 🚀 Quick start (with Claude Code)

```bash
git clone https://github.com/<you>/claude-limits-telegram-bot.git
cd claude-limits-telegram-bot
# open this folder in Claude Code, then send:
#   follow AGENT_BUILD.md
```

That's it. The agent reads the spec, checks the code, and **walks you through the
whole setup interactively** — then shows you a real reset notification to prove
it works.

### ✅ What's required *from you* (only this)

The agent handles the code, `.env`, statusLine registration, autostart, tests,
and the demo. From you it needs just three small things — it will ask at the
right moment:

1. **A Telegram account.**
2. **Create a bot** in [@BotFather](https://t.me/BotFather) (`/newbot`) and paste
   the **token** to the agent when asked. *(This is the only secret you provide.)*
3. **Send any message** to your new bot — so the agent can detect your chat ID.

Total time: ~5 minutes. After setup you only need to **restart Claude Code once**
so the limit feed starts flowing.

---

## How it works (30 seconds)

While you use Claude Code, its official `statusLine` feed reports your limit
usage for free (no token, no rate limit). A tiny background daemon watches that
feed and pushes you a Telegram message when a window resets. When you're idle, it
lazily falls back to the undocumented `/api/oauth/usage` endpoint just long
enough to catch the reset — never on a timer.

The spec the agent follows: [docs/SPEC.md](docs/SPEC.md) ·
[docs/TASKS.md](docs/TASKS.md). A finished reference implementation
(`bot.py`, `usage.py`, `statusline_feed.py`) is included at the repo root.

---

## Prefer to do it by hand?

You can skip the agent and run the reference implementation directly.

<details>
<summary><b>Manual setup steps</b></summary>

### Requirements
- Claude Code **2.1.80+**, installed and logged in.
- Python 3.9+ (`python3` — already on macOS).
- A Telegram account.

### 1. Telegram bot
Open [@BotFather](https://t.me/BotFather), `/newbot`, copy the token — that's
`TG_BOT_TOKEN`.

### 2. Chat ID
Send your bot a message, open
`https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates`, find
`"chat":{"id":NNNNNNN}` — that's `TG_CHAT_ID`.

### 3. Register the statusLine feed
Add to `~/.claude/settings.json` (absolute path, quoted if it has spaces):
```json
{
  "statusLine": {
    "type": "command",
    "command": "python3 \"/absolute/path/to/claude-limits-telegram-bot/statusline_feed.py\""
  }
}
```
⚠️ Overwrites an existing custom `statusLine`. **Restart Claude Code** to
activate; after your next turn a `usage_feed.json` appears next to the script.

### 4. Secrets
```bash
cp .env.example .env
chmod 600 .env
# fill in TG_BOT_TOKEN and TG_CHAT_ID
```

### 5. Run
```bash
python3 bot.py
```
Send `/start`, `/status`, `/help` to your bot.

### Run permanently
- **macOS (launchd):** [deploy/claude-limits-bot.plist](deploy/claude-limits-bot.plist) —
  install as a user-agent in `gui/$UID` (Keychain access for the fallback token).
- **Linux (systemd):** [deploy/claude-limits-bot.service](deploy/claude-limits-bot.service).

</details>

---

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
| `TIMEZONE` | tz for message times (e.g. `Europe/London`) | system |
| `LOG_LEVEL` | `INFO` / `DEBUG` / ... | `INFO` |

## Troubleshooting

- **`/status` says "no fresh data"** — do a turn in Claude Code so the feed
  populates, and make sure you restarted Claude Code after registering statusLine.
- **No reset notification while idle** — the fallback endpoint needs a readable
  Claude token; on macOS make sure the daemon runs in `gui/$UID`.
- **Token expired alert** — run `claude` and `/login` again. statusLine keeps
  working meanwhile.

## A note on the fallback endpoint

`/api/oauth/usage` is **undocumented** and aggressively rate-limited. It's only
used lazily (never on a timer), and the `anthropic-beta` header is versioned — it
may break someday. If it does, the bot degrades gracefully to the statusLine feed.

## Tests

```bash
python3 -m unittest discover -s tests
```

## License

MIT — see [LICENSE](LICENSE).
