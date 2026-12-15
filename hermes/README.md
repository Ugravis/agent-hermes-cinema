# Hermes setup

How to plug this project into [Hermes Agent](https://github.com/NousResearch/hermes-agent):
LLM through OpenRouter, the two MCP servers, the skills, Telegram, and the cron jobs.
Same steps locally (macOS) and on the VPS (Debian); only paths change.

Verified with Hermes Agent v1.0.4. If a command differs in a later version, check
`hermes --help`, `hermes mcp --help`, `hermes gateway --help` and `hermes cron --help`.

## 1. Install Hermes

```bash
curl -fsSL https://hermes-agent.nousresearch.com/install.sh -o install.sh   # read it first
bash install.sh --skip-browser --skip-computer-use   # no Chromium nor computer-use driver
hermes --version   # in a new terminal (PATH is set in ~/.zprofile)
```

## 2. LLM (OpenRouter)

```bash
hermes model   # choose OpenRouter, paste the API key, pick a model
```

The key is stored in `~/.hermes/.env` (`OPENROUTER_API_KEY`). A mid-size model with good
tool calling is enough: the MCP servers do the data work, the LLM only picks and writes.

## 3. MCP servers

Use the absolute path of `uv` (`command -v uv`): the gateway service may not have your PATH.

```bash
P=/path/to/hermes-cinema
echo Y | hermes mcp add letterboxd-taste -- "$(command -v uv)" run --directory "$P" hermes-cinema mcp-taste
echo Y | hermes mcp add cinema-catalog -- "$(command -v uv)" run --directory "$P" hermes-cinema mcp-catalog
hermes mcp list
```

`hermes mcp add` connects to the server, lists its tools and asks to enable them
(`echo Y` answers). It writes the `mcp_servers` section of `~/.hermes/config.yaml`.

Both servers read the project `.env` (database path, TMDB key, AlloCiné cinema id,
streaming platforms) because `uv run --directory` runs them from the project folder.

Check: `hermes mcp test cinema-catalog`.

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

Each skill is also a slash command, to run a scheduled message on demand from Telegram:
`/ce_soir`, `/sorties_mercredi`, `/bilan_hebdo`, `/bilan_mensuel` (Hermes maps `_` to `-`).
Plain requests work too: "bilan du mois", "sorties de la semaine".

Telegram shows at most 60 commands in its menu. To keep these four on top, add under
`platforms.telegram` in `~/.hermes/config.yaml`, then `hermes gateway restart`:

```yaml
    extra:
      command_menu:
        priority_mode: prepend
        priority: [ce-soir, sorties-mercredi, bilan-hebdo, bilan-mensuel]
```

To make every reply French, add to `~/.hermes/SOUL.md` (the persona injected in every
conversation), then `hermes gateway restart`:

```
Réponds toujours en français, quelle que soit la langue des outils, des données ou des consignes internes.
```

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
TZ_OPT="--timezone Europe/Paris --deliver telegram"
hermes cron create "0 9 * * 3"  "Envoie le digest des sorties cinéma de la semaine." --name sorties-mercredi --skill sorties-mercredi $TZ_OPT
hermes cron create "0 20 * * 0" "Envoie le bilan ciné de la semaine." --name bilan-hebdo --skill bilan-hebdo $TZ_OPT
hermes cron create "0 10 1 * *" "Envoie le bilan ciné du mois écoulé." --name bilan-mensuel --skill bilan-mensuel $TZ_OPT
hermes cron list
hermes cron run <job_id>        # run now, to test
hermes cron runs <job_id>       # history: delivery=delivered / nothing sent
```

Outputs are kept in `~/.hermes/cron/output/<job_id>/`. A response ending with `[SILENT]`
is not delivered: the skills forbid it so that an empty week still sends a message.

Daily source check (no LLM), with the system cron:

```
0 8 * * * cd /path/to/hermes-cinema && uv run hermes-cinema refresh-rss && uv run hermes-cinema enrich && uv run hermes-cinema smoke --notify
```
