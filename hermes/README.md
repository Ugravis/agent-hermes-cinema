# Hermes setup

How to plug this project into [Hermes Agent](https://github.com/NousResearch/hermes-agent):
LLM through OpenRouter, the two MCP servers, the skills, Telegram, and the cron jobs.
Same steps locally (macOS) and on the VPS (Debian); only paths change.

Commands below follow the Hermes docs at the time of writing. If one differs, check
`hermes --help`, `hermes gateway --help` and `hermes cron --help`.

## 1. Install Hermes

```bash
curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash
source ~/.zshrc   # or ~/.bashrc
hermes --version
```

## 2. LLM (OpenRouter)

```bash
hermes model   # choose OpenRouter, paste the API key, pick a model
```

The key is stored in `~/.hermes/.env` (`OPENROUTER_API_KEY`). A mid-size model with good
tool calling is enough: the MCP servers do the data work, the LLM only picks and writes.

## 3. MCP servers

In `~/.hermes/config.yaml` (replace the path):

```yaml
mcp_servers:
  letterboxd-taste:
    command: uv
    args: ["run", "--directory", "/path/to/hermes-cinema", "hermes-cinema", "mcp-taste"]
  cinema-catalog:
    command: uv
    args: ["run", "--directory", "/path/to/hermes-cinema", "hermes-cinema", "mcp-catalog"]
```

Both servers read the project `.env` (database path, TMDB key, AlloCiné cinema id,
streaming platforms) because `uv run --directory` runs them from the project folder.

Check in a Hermes chat: "liste tes outils letterboxd-taste et cinema-catalog".

## 4. Skills

```bash
mkdir -p ~/.hermes/skills
cp -R hermes/skills/* ~/.hermes/skills/
```

| Skill | Trigger |
|---|---|
| `ce-soir` | "ce soir": 5 streamable watchlist films with reasons and critics |
| `sorties-mercredi` | Wednesday cron, or "sorties de la semaine" |
| `bilan-hebdo` | Sunday cron, or "bilan de la semaine" |
| `bilan-mensuel` | cron on the 1st, or "bilan du mois" |

Re-run the `cp` after changing a skill in the repo.

## 5. Telegram

1. In Telegram, @BotFather → `/newbot` → copy the token.
2. @userinfobot → copy your numeric user id.
3. Configure and start the gateway:

   ```bash
   hermes gateway setup   # Telegram: token + allowed user id
   hermes gateway         # foreground; `hermes gateway install` for a background service
   ```

   Or by hand in `~/.hermes/.env`: `TELEGRAM_BOT_TOKEN=...`, `TELEGRAM_ALLOWED_USERS=<id>`.
4. Send `/sethome` to the bot: cron results are delivered to that chat.

Send "ce soir" to the bot to test.

For source alerts (`hermes-cinema smoke --notify`), put the same token and your id in the
project `.env` as `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.

## 6. Cron jobs

Cron jobs run inside the gateway, which must be running. Times are local.

```bash
hermes cron create "0 9 * * 3"  "Utilise le skill sorties-mercredi." --deliver telegram
hermes cron create "0 20 * * 0" "Utilise le skill bilan-hebdo."      --deliver telegram
hermes cron create "0 10 1 * *" "Utilise le skill bilan-mensuel."    --deliver telegram
hermes cron list
```

Or from the Telegram chat: `/cron add`. Daily source check (no LLM), with the system cron:

```
0 8 * * * cd /path/to/hermes-cinema && uv run hermes-cinema refresh-rss && uv run hermes-cinema enrich && uv run hermes-cinema smoke --notify
```
