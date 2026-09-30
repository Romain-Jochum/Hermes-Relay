# Hermes-Relay: a FastAPI relay in front of vLLM for a single GPU

Hermes-Relay is a Python service (FastAPI) that puts an OpenAI-format chat API in front of [vLLM](https://github.com/vllm-project/vllm) servers and keeps only one model loaded at a time on a one-GPU machine. It lets a client such as OpenWebUI use several local models without starting and stopping the servers by hand.

Personal project by Romain Jochum, built in December 2025. Status: prototype. License: MIT.

## What it does

- Exposes `GET /v1/models` and `POST /v1/chat/completions`, as a full response or as an SSE stream (`"stream": true`). The OpenAI format comes from vLLM: Hermes-Relay forwards the request to the `vllm serve` process of the requested model and returns its answer.
- Keeps one vLLM engine running. When a request asks for another model, the GPU slot manager stops the current vLLM process, then starts the one for the requested model.
- Requires an API key on every `/v1/*` route. The CLI creates the keys, PostgreSQL stores only their SHA-256 hash, and the `HERMES_API_KEY` variable works as a fallback key. `GET /health` stays public.
- Records each engine start, stop or error in PostgreSQL. For non-streamed responses it also records latency and token counts.
- Ships an admin CLI (Typer) to manage API keys and presets and to check the API or the database.
- Declares two chat models: `ministral-3-8b` (`mistralai/Ministral-3-8B-Instruct-2512`) and `rnj-1-instruct` (`Doradus/RnJ-1-Instruct-FP8`).
- Runs with Docker Compose: one PostgreSQL 16 container, and one API container that gets the GPU and also runs the vLLM processes.

## Preview

The routes, as FastAPI describes them in its OpenAPI schema (the service's `/docs` page):

![OpenAPI page of Hermes-Relay 0.1.0 listing GET /health, GET /v1/models, POST /v1/chat/completions and GET /](docs/images/api-openapi.png)

The admin CLI:

```text
$ uv run app/cli/main.py --help
 Hermes Relay CLI utilities

 Commands
 health-check    Check API health endpoint.
 list-engines    List registered engines (placeholder).
 create-api-key  Create a new API key.
 list-api-keys   List all active API keys.
 create-preset   Create a model preset.
 list-presets    List model presets.
 db-health       Check database connectivity.
```

## Architecture

```mermaid
flowchart LR
  accTitle: Hermes-Relay architecture
  accDescr: An OpenAI-compatible client sends a request with an API key. FastAPI checks the key, the GPU slot manager starts or replaces the vLLM process of the requested model, then the request is relayed to it. PostgreSQL stores keys, presets, events and metrics.
  C["OpenAI-compatible client (OpenWebUI, curl)"] -->|"HTTP + API key"| A["FastAPI: /v1/models, /v1/chat/completions"]
  A --> DB[("PostgreSQL: keys, presets, events, metrics")]
  A --> G["GPU slot manager: one engine at a time"]
  G -->|"stop, then vllm serve"| V1["vLLM: ministral-3-8b"]
  G -.->|"if the other model is requested"| V2["vLLM: rnj-1-instruct"]
  A -->|"HTTP or SSE relay (httpx)"| V1
```

The same flow, step by step:

1. The client sends `POST /v1/chat/completions` with an API key.
2. FastAPI checks the key, first by its hash in the database, then against `HERMES_API_KEY`.
3. The GPU slot manager checks which model is loaded. If it is the wrong one, it stops the running vLLM process and runs `vllm serve <model>`, then waits until `/v1/models` answers, for at most `ENGINE_STARTUP_TIMEOUT` seconds.
4. The request is relayed to the vLLM server with `httpx`. The response, or the SSE stream, goes back to the client under Hermes-Relay's model name.
5. Engine events and metrics are written to PostgreSQL.

## Quick start

You need Linux (Ubuntu or Debian for the setup script), an NVIDIA GPU whose driver supports CUDA 13.0 (check with `nvidia-smi`), and Docker with Compose.

```bash
git clone https://github.com/Romain-Jochum/Hermes-Relay.git
cd Hermes-Relay
sudo ./docker/setup-nvidia-docker.sh   # once: NVIDIA Container Toolkit
cp .env.example .env                   # set HERMES_API_KEY
docker compose -f docker/docker-compose.yml up -d
curl http://localhost:4000/health
```

First call, with the key set in `.env`:

```bash
curl http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer <HERMES_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"model": "ministral-3-8b", "messages": [{"role": "user", "content": "Hello"}]}'
```

The first call downloads the model from Hugging Face and then loads it, which takes several minutes. Past `ENGINE_STARTUP_TIMEOUT` (300 seconds in `.env.example`) the API answers 503, so raise that value for the first download.

To create a named API key, for example for OpenWebUI:

```bash
docker exec hermes-api uv run app/cli/main.py create-api-key "openwebui"
```

To work on the API outside Docker (Linux with a GPU):

```bash
uv sync --extra dev
docker compose -f docker/docker-compose.yml up -d postgres
uv run uvicorn app.main:app --reload --port 4000
```

### Tests

`uv run pytest` runs 6 tests. They cover authentication and `/health`, plus the key and preset repositories. They run on in-memory SQLite, with no GPU or PostgreSQL, and pass (checked on 30 September 2026). The relay to vLLM and the model switch need a GPU and have no tests.

## Design choices

vLLM already ships an OpenAI-compatible server, so Hermes-Relay does not reimplement one. It starts vLLM as a subprocess (`subprocess.Popen`), waits until it answers, then relays requests with `httpx`. The project's own code covers what surrounds that server: API keys, the one-model-at-a-time rule, and logging.

Only one engine runs, guarded by an `asyncio` lock. Each vLLM process reserves most of the GPU memory (`ENGINE_VLLM_GPU_MEMORY_UTILIZATION` is 0.9 by default and 0.95 in `.env.example`), so two models cannot fit at once. The lock stops two concurrent requests from triggering two switches.

Persistence uses async SQLAlchemy, on PostgreSQL (asyncpg) in service and on in-memory SQLite (aiosqlite) in tests. API keys are hashed: only their SHA-256 digest is stored, and a key is shown once, when it is created.

The model registry lives in code (`app/config.py`), with one port per model that an environment variable can override (`ENGINE_VLLM_PORT_<MODEL>`). Dependencies are pinned in `uv.lock` (vLLM 0.12.0, PyTorch 2.9.0), and the Docker image starts from `nvidia/cuda:13.0.0-runtime-ubuntu24.04`.

## Known limitations

- Switching models stops one vLLM process and starts another. In my tests a switch took more than 5 minutes (weights, KV cache, compilation). Nothing is preloaded.
- While a model is loading, OpenWebUI does not show the answer to the first request. A client-side timeout is the likely cause, not confirmed. Later requests display normally.
- There is no `/v1/images/generations` route. `scripts/download_models.py` can download Z-Image-Turbo, but no engine uses it.
- Presets saved with the CLI have no effect: in `app/api/routes_chat.py` the request's values override the preset's, defaults included (`temperature` 1.0, no `max_tokens`).
- Latency and tokens are recorded for non-streamed responses only.
- There is no rate limiting or quota, CORS is open (`*`) by default, and `.env.example` ships the PostgreSQL credentials `postgres/postgres`. Change them before exposing anything on a network.
- The original `uv.lock` was not versioned. This one was regenerated for the public release with the versions available on 14 December 2025, and the Docker image has not been rebuilt since.
- The `list-engines` command is not implemented and only prints a placeholder message.
- vLLM's standard output and error go to pipes that the relay reads only when a start fails. During a long run, a full pipe buffer could block vLLM. Sending that output to a log file would fix it.

## How it was built

I built Hermes-Relay with AI coding assistants. I set the scope and the phases, then reviewed the code. I ran the service on my GPU machine with OpenWebUI, and the limitations above come from those runs.

## More documentation

- [Connecting OpenWebUI to Hermes-Relay behind nginx](docs/OPENWEBUI_INTEGRATION.md)
- [Debugging guide: logs, SQL queries, vLLM processes](docs/DEBUGGING.md)
- Module READMEs: [`app/api`](app/api/README.md), [`app/engines`](app/engines/README.md), [`app/persistence`](app/persistence/README.md) and [`app/cli`](app/cli/README.md)

## FAQ

**Does Hermes-Relay replace vLLM?** No. vLLM serves the models and provides the OpenAI-compatible API. Hermes-Relay picks which vLLM server runs, controls access and keeps logs.

**Can it serve two models at the same time?** No. One model is loaded at a time, and asking for the other one triggers a switch that takes several minutes.

**Are model weights in the repository?** No. vLLM downloads them from Hugging Face on first start, and each model's license applies.

## Author

Romain Jochum: [GitHub profile](https://github.com/Romain-Jochum) and [LinkedIn profile](https://www.linkedin.com/in/romain-jochum/).

## License

[MIT License](LICENSE), © 2025 Romain Jochum.
