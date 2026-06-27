# Build & set up this bot with Claude Code

**This is the one file you hand to an AI agent (Claude Code).** Open this repo
in Claude Code and paste the prompt below (or just say *"follow AGENT_BUILD.md"*).
The agent will build the bot from the spec and walk you through setup
interactively — creating the Telegram bot, finding your chat ID, registering the
statusLine feed, and installing autostart.

A finished **reference implementation** already lives in this repo
(`bot.py`, `usage.py`, `statusline_feed.py`, `tests/`, `deploy/`). The agent may
use it as a guide or rebuild it cleanly — either way, the spec in
[docs/SPEC.md](docs/SPEC.md) and [docs/TASKS.md](docs/TASKS.md) is the source of
truth.

---

## The prompt

> You are setting up the **Claude limits Telegram bot** for me on my machine.
>
> **Read first:** `docs/SPEC.md` (the full spec, v2.0) and `docs/TASKS.md` (the
> task backlog + test plan). A reference implementation is already in this repo;
> treat it as the target output. Honor the spec's constraints: **Python 3.9+,
> standard library only, no third-party packages**, single-threaded loop,
> secrets never committed.
>
> **Then do these steps, pausing for my input where needed:**
>
> 1. **Verify the code.** Make sure `bot.py`, `usage.py`, `statusline_feed.py`,
>    `tests/`, and `deploy/` match the spec. Run `python3 -m unittest discover -s tests`
>    and confirm all tests pass. If anything is missing or diverges from the
>    spec, implement/fix it (stdlib only).
>
> 2. **Telegram bot.** Tell me how to create a bot via @BotFather and ask me for
>    the token. Create `.env` from `.env.example` (chmod 600) and write the token
>    in — never print the token back to me, mask it in any output.
>
> 3. **Chat ID.** Ask me to send a message to my bot, then call Telegram
>    `getUpdates` (read the token from `.env`) to find my numeric `TG_CHAT_ID`
>    and write it into `.env`. Send me a test message to confirm delivery.
>
> 4. **statusLine feed.** Add `statusline_feed.py` to my `~/.claude/settings.json`
>    under the `statusLine` key using the **absolute** path (quote it if it has
>    spaces). Back up the existing settings first and warn me if I already have a
>    custom `statusLine`. Tell me I must restart Claude Code for it to activate.
>
> 5. **Autostart.** Fill the deploy template with my absolute paths and install
>    it: launchd user-agent in `gui/$UID` on macOS, or a systemd `--user` service
>    on Linux. Verify exactly one instance is running and the log is clean.
>
> 6. **Demonstrate.** Show me a real reset notification by running one cycle on a
>    crafted "window just reset" scenario, and prove de-duplication (one reset =
>    one message). Confirm no tokens appear in logs and that the rate-limited
>    `/api/oauth/usage` endpoint is NOT polled while the statusLine feed is fresh.
>
> **Rules:** ask me for any secret you need (don't invent values); never commit
> `.env` or any token; keep messages on Telegram short and human-readable.

---

## If you'd rather not use an agent

You can just run the reference implementation directly — see the
**Manual setup** section in [README.md](README.md).
