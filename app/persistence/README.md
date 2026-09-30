# Persistence

This folder is the PostgreSQL layer, built on async SQLAlchemy. The database holds the four tables below and stores no prompts or completions.

## Files

- `db.py` creates the async engine and the session factory, and defines `get_db_session`, `init_db` and `check_db_health`.
- `models.py` defines the ORM models.
- `repositories.py` holds one repository class per model, such as `APIKeyRepository`, with static async methods.

## Tables

| Model | Table | Columns | Written by |
|---|---|---|---|
| `APIKey` | `api_keys` | `id`, `key_hash` (SHA-256 of the key), `name`, `is_active`, `created_at`, `updated_at` | CLI `create-api-key` |
| `ModelPreset` | `model_presets` | `id`, `name`, `model_name`, `parameters` (JSON), `description`, `created_at`, `updated_at` | CLI `create-preset` |
| `EngineEvent` | `engine_events` | `id`, `engine_id`, `event_type` (`start`, `stop` or `error`), `message`, `event_metadata`, `created_at` | `app/engines/manager.py` |
| `SystemMetric` | `system_metrics` | `id`, `metric_name`, `model_name`, `value`, `timestamp` | `app/api/routes_chat.py`, for non-streamed requests only |

Each `system_metrics` row is one value from one request, not an aggregate. The chat route reads presets, but their values have no effect (see [the API README](../api/README.md)).

## Sessions and schema

`init_db` runs `Base.metadata.create_all` at startup, which creates missing tables. There are no migrations, so in development a changed model needs a fresh database.

The connection pool follows `DATABASE_POOL_SIZE` (10), `DATABASE_MAX_OVERFLOW` (20) and `DATABASE_POOL_TIMEOUT` (30 seconds). A database URL that contains `test` switches to `NullPool`.

The API gets one session per request through `get_db` in `app/api/deps.py`. That session commits if the request succeeds, rolls back if it raises, and is closed at the end. The CLI and the engine manager open their own sessions.

## When PostgreSQL is down

The API still starts. It retries `init_db` five times, five seconds apart, then carries on without it. `/health` then reports `degraded`. The key check falls back to `HERMES_API_KEY` when the database lookup fails. A failed write of an engine event or a metric is logged and does not fail the request. `check_db_health` runs `SELECT 1` for `/health` and for the CLI's `db-health`.
