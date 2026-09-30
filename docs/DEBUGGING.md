# Debugging guide

Commands and queries for finding out what Hermes-Relay and its vLLM process are doing. Setup and tests are described in the [main README](../README.md).

The examples assume the Docker Compose setup of `docker/docker-compose.yml`: the `api` service runs in the `hermes-api` container on port 4000, and PostgreSQL listens on port 5432. `$HERMES_API_KEY` stands for a valid API key, and `$PGURL` for the PostgreSQL URL set under [Database queries](#database-queries).

## Containers and processes

```bash
# Check running containers
docker compose -f docker/docker-compose.yml ps

# View API logs (real-time)
docker compose -f docker/docker-compose.yml logs -f api

# View PostgreSQL logs
docker compose -f docker/docker-compose.yml logs -f postgres

# Check vLLM processes inside container
docker exec hermes-api ps aux | grep vllm

# Check GPU usage
nvidia-smi

# Interactive shell in API container
docker exec -it hermes-api /bin/bash
```

## Logs

Logs are JSON lines by default. Set `LOG_FORMAT=text` in `.env` for plain text.

The request middleware logs each request twice, on arrival and with its status code, and returns the request ID in the `X-Request-ID` response header. Other log lines get a random ID, so searching for a request ID only finds those two lines.

vLLM's own output goes to a pipe that the relay reads only when the process exits during startup or misses the startup timeout. In those two cases the relay copies it into its log (the last 20 lines after a timeout). Otherwise vLLM's output does not show up in `docker compose logs`.

```bash
# Filter for engine-related logs
docker compose -f docker/docker-compose.yml logs api | grep -i engine

# Filter for vLLM startup
docker compose -f docker/docker-compose.yml logs api | grep -i "vllm\|starting\|registered"

# Filter for errors only
docker compose -f docker/docker-compose.yml logs api | grep -i error

# Filter for one request (ID from the X-Request-ID response header)
docker compose -f docker/docker-compose.yml logs api | grep "<request-id>"

# Last 100 lines with errors
docker compose -f docker/docker-compose.yml logs api --tail 100 | grep -i error
```

## Database queries

Connect with the credentials from your `.env`:

```bash
export PGURL=postgresql://<POSTGRES_USER>:<POSTGRES_PASSWORD>@localhost:5432/hermes
psql "$PGURL"
```

Metrics exist only for non-streamed chat requests, and `request_latency_ms` includes the model load when the request triggered one.

```sql
-- Recent engine events
SELECT engine_id, event_type, message, created_at
FROM engine_events
ORDER BY created_at DESC
LIMIT 20;

-- Engine errors only
SELECT engine_id, event_type, message, event_metadata, created_at
FROM engine_events
WHERE event_type = 'error'
ORDER BY created_at DESC;

-- Recent metrics
SELECT metric_name, model_name, value, timestamp
FROM system_metrics
ORDER BY timestamp DESC
LIMIT 50;

-- Latency per model
SELECT
    metric_name,
    model_name,
    AVG(value) as avg_value,
    MIN(value) as min_value,
    MAX(value) as max_value,
    COUNT(*) as count
FROM system_metrics
WHERE metric_name = 'request_latency_ms'
GROUP BY metric_name, model_name;

-- API keys (only hashes are stored)
SELECT id, name, is_active, created_at, updated_at
FROM api_keys;

-- Presets
SELECT name, model_name, parameters, description
FROM model_presets;

-- Presets for one model
SELECT name, parameters, description
FROM model_presets
WHERE model_name = 'ministral-3-8b';
```

## API requests

```bash
# Health check (no key needed)
curl http://localhost:4000/health

# List models
curl -H "Authorization: Bearer $HERMES_API_KEY" \
  http://localhost:4000/v1/models

# Chat completion, with verbose output
curl -v -X POST http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer $HERMES_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "ministral-3-8b",
    "messages": [{"role": "user", "content": "Test"}],
    "max_tokens": 50
  }'

# Streamed response (server-sent events)
curl -N -X POST http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer $HERMES_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "ministral-3-8b",
    "messages": [{"role": "user", "content": "Count to 10"}],
    "stream": true,
    "max_tokens": 100
  }'
```

The OpenAPI schema lists every route. The same routes appear in the [interactive docs on localhost:4000](http://localhost:4000/docs).

```bash
curl http://localhost:4000/openapi.json | jq '.paths | keys'
```

## Engine lifecycle

Check whether an engine is running:

```bash
# Check vLLM process
docker exec hermes-api ps aux | grep vllm

# Check engine events in DB
psql "$PGURL" -c \
  "SELECT engine_id, event_type, created_at FROM engine_events ORDER BY created_at DESC LIMIT 5;"
```

Stop a stuck engine. If you kill the vLLM process, the relay sees it as stopped and starts it again on the next request for that model.

```bash
# Find vLLM process
docker exec hermes-api ps aux | grep vllm

# Kill specific process (replace PID)
docker exec hermes-api kill -9 <PID>

# Or restart the API container
docker compose -f docker/docker-compose.yml restart api
```

Watch an engine start:

```bash
# Make a request and watch logs
curl -X POST http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer $HERMES_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "ministral-3-8b", "messages": [{"role": "user", "content": "Test"}], "max_tokens": 10}' &

# Watch logs in another terminal
docker compose -f docker/docker-compose.yml logs -f api | grep -i "engine\|vllm"
```

## Configuration

```bash
# Environment variables seen by the API container
docker exec hermes-api env | grep -E "ENGINE_|API_|DATABASE_|LOG_"

# Model registry
grep -A 10 "model_registry" app/config.py

# Ports in use: API, first vLLM port (the second model uses 8001), PostgreSQL
lsof -i :4000
lsof -i :8000
lsof -i :5432

# Settings as the app loads them
uv run python -c "
from app.config import settings
print('API Host:', settings.api.host)
print('API Port:', settings.api.port)
print('Models:', list(settings.model_registry.keys()))
"
```

## Network

vLLM listens on 127.0.0.1 inside the container, on port 8000 for `ministral-3-8b` and 8001 for `rnj-1-instruct`.

```bash
# From inside API container
docker exec hermes-api curl http://127.0.0.1:8000/v1/models

# Check if vLLM server is responding
docker exec hermes-api curl http://127.0.0.1:8000/health

# Database connectivity, from the API container
docker exec hermes-api uv run python -c "
import asyncio
from app.persistence.db import check_db_health
print(asyncio.run(check_db_health()))
"
```

## Performance

```bash
# Time one request
time curl -X POST http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer $HERMES_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "ministral-3-8b", "messages": [{"role": "user", "content": "Test"}], "max_tokens": 50}'

# Average recorded latency
psql "$PGURL" -c \
  "SELECT AVG(value) as avg_latency_ms FROM system_metrics WHERE metric_name = 'request_latency_ms';"

# GPU memory, refreshed every second
watch -n 1 nvidia-smi

# GPU memory, one snapshot
nvidia-smi --query-gpu=memory.used,memory.total --format=csv
```

## Development workflows

The Docker image copies the code at build time and the Compose file mounts only `models/` and `.env`. After changing Python code, rebuild the image, since a plain restart runs the old code.

```bash
docker compose -f docker/docker-compose.yml up -d --build api
docker compose -f docker/docker-compose.yml logs -f api
```

Then send a test request, or check a route:

```bash
curl -v http://localhost:4000/v1/models \
  -H "Authorization: Bearer $HERMES_API_KEY"
```

Tables are created at startup with `create_all`, which never alters an existing table. After changing `app/persistence/models.py`, drop the database volume (development only). Compose waits for PostgreSQL to be healthy before it starts the API.

```bash
docker compose -f docker/docker-compose.yml down -v
docker compose -f docker/docker-compose.yml up -d --build
psql "$PGURL" -c "\d"
```

### Running without Docker

Faster to iterate, but the machine needs an NVIDIA GPU for vLLM. Pass `--port 4000`, because uvicorn defaults to 8000, the first vLLM port.

```bash
docker compose -f docker/docker-compose.yml up -d postgres
uv sync
uv run uvicorn app.main:app --reload --port 4000
```

vLLM is a project dependency, so `uv run` puts its `vllm` command on the PATH. Check it with `uv run vllm --version`.

### Debug logging and breakpoints

`LOG_LEVEL=DEBUG` in `.env` adds the vLLM health-check attempts, which source accepted an API key (database or environment), the preset parameters and failed metric writes.

A `breakpoint()` (or `import pdb; pdb.set_trace()`) needs a terminal attached to the process. That works with the local uvicorn above. `docker compose up` does not pass your keyboard input to the container.

## Common errors

### Engine startup timeout

The log shows `startup timeout after N seconds`, then the last 20 lines of vLLM's stdout and stderr. The relay then terminates the vLLM process and the client gets a 503.

```bash
# vLLM output copied into the API log
docker compose -f docker/docker-compose.yml logs api | grep -A 20 "vLLM"
```

Fixes, depending on that output:

- raise `ENGINE_STARTUP_TIMEOUT` in `.env` (300 seconds by default), since a first start may also download the weights
- free GPU memory (check with `nvidia-smi`)
- check the model path in `app/config.py`

### Port already in use

The error says `Address already in use`.

```bash
lsof -i :8000
netstat -tulpn | grep 8000
```

Stop the process holding the port (`kill -9 <PID>`), or move vLLM to other ports. `ENGINE_VLLM_BASE_PORT=8001` shifts every model, and `ENGINE_VLLM_PORT_MINISTRAL_3_8B=8001` moves only one.

### Database connection

`/health` returns `degraded` and the log shows database errors.

```bash
docker compose -f docker/docker-compose.yml ps postgres
psql "$PGURL" -c "SELECT 1;"
```

Restart PostgreSQL with `docker compose -f docker/docker-compose.yml restart postgres`, then check that `DATABASE_URL` in `.env` matches the credentials of the `postgres` service. Inside Compose, the API's `DATABASE_URL` is overridden to use the host name `postgres`.

## Full request check

```bash
# 1. Health check
curl http://localhost:4000/health

# 2. List models
curl -H "Authorization: Bearer $HERMES_API_KEY" http://localhost:4000/v1/models

# 3. Chat request
curl -X POST http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer $HERMES_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "ministral-3-8b", "messages": [{"role": "user", "content": "Hello"}], "max_tokens": 50}'

# 4. Latest engine event (new only if step 3 started or switched a model)
psql "$PGURL" -c \
  "SELECT engine_id, event_type FROM engine_events ORDER BY created_at DESC LIMIT 1;"

# 5. Latest metrics (step 3 is not streamed, so it writes three rows)
psql "$PGURL" -c \
  "SELECT metric_name, value FROM system_metrics ORDER BY timestamp DESC LIMIT 3;"
```

To restart everything:

```bash
docker compose -f docker/docker-compose.yml down && docker compose -f docker/docker-compose.yml up -d
```

## Reporting a problem

Include:

- the last 100 to 200 lines of the API log (`docker compose -f docker/docker-compose.yml logs api --tail 200`)
- recent engine events (`SELECT * FROM engine_events ORDER BY created_at DESC LIMIT 20;`)
- recent latency metrics
- the relevant environment variables, with keys and passwords removed
- the output of `nvidia-smi`
- the container status (`docker compose -f docker/docker-compose.yml ps`)
