# CLI

`main.py` is a Typer app for admin tasks on API keys and presets, plus two health checks. Run it with `uv run app/cli/main.py <command>`, and add `--help` to see a command's options.

## Commands

| Command | Behavior |
|---|---|
| `health-check [--api-url <url>]` | Calls `/health` on the running API (localhost port 4000 by default) and prints the status and the database state. |
| `db-health` | Runs `SELECT 1` against PostgreSQL. |
| `create-api-key <name>` | Generates a random key with the `sk-` prefix, stores its SHA-256 hash and prints the key once. It cannot be shown again. |
| `list-api-keys` | Lists active keys with their name, the start of their ID and their creation date. |
| `create-preset <name> --model-name <model> [--parameters-json <json>] [--description <text>]` | Stores a named set of parameters for a model. |
| `list-presets [--model-name <model>]` | Lists presets, for one model or for all. |
| `list-engines` | Not implemented. It only prints a placeholder message. |

Presets are stored but have no effect on requests: the chat route lets the request's `temperature` and `max_tokens` override them (see `app/api/routes_chat.py`).

There is no command to revoke a key. To disable one, set `is_active` to false in the `api_keys` table.

## How it works

Each database command opens its own async session and runs it with `asyncio.run()`. Only `health-check` needs the API server. The other commands talk to PostgreSQL directly, with the `DATABASE_URL` read by `app/config.py`, so they work while the API is down. A failed command prints the error to stderr and exits with status 1.

## Examples

```bash
# Check API health
uv run app/cli/main.py health-check

# Create an API key
uv run app/cli/main.py create-api-key "my-key-name"

# Create a preset
uv run app/cli/main.py create-preset "default-chat" \
  --model-name "ministral-3-8b" \
  --parameters-json '{"temperature": 0.7, "max_tokens": 512}'

# List presets
uv run app/cli/main.py list-presets
```
