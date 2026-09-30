# API layer

This folder holds the FastAPI routes of Hermes-Relay and the dependencies they share: database sessions and API key checks.

## Files

- `routes.py` serves `GET /health` and `GET /v1/models`.
- `routes_chat.py` serves `POST /v1/chat/completions`.
- `deps.py` provides the `get_db` session dependency and the key checks `verify_api_key` and `optional_api_key`.

The routers are registered in `app/main.py`, which also answers `GET /` with the service name and version.

## Endpoints

| Route | Key | Behavior |
|---|---|---|
| `GET /health` | Optional | Returns `healthy` or `degraded` depending on the database connection, plus `"authenticated": true` when a valid key is sent. |
| `GET /v1/models` | Required | Lists the models of the registry in `app/config.py`, in the OpenAI format. |
| `POST /v1/chat/completions` | Required | OpenAI-style chat completion, sent as server-sent events when the request sets `"stream": true`. |

There is no image generation route.

## Authentication

`verify_api_key` reads the `Authorization` header, either as `Bearer <key>` or as the bare key. It looks up the key's SHA-256 hash among the active rows of `api_keys`, then falls back to comparing it with `HERMES_API_KEY` from the environment. A missing or unknown key gets a 401.

## Chat completions

1. The `model` field must name a registry entry (`ministral-3-8b` or `rnj-1-instruct`), otherwise the route returns 404.
2. The route asks the GPU slot manager in `app/engines/` to make that model's engine active. If another model is loaded, the manager stops it first. Starting a model takes minutes, and a failed start returns 503.
3. The request goes to the local vLLM server. The answer keeps the OpenAI format, with `model` set to the name the client sent.

The request schema keeps `model`, `messages` (role and text content), `temperature` (1.0 by default), `max_tokens`, `stream` and a non-standard `preset` field. Other OpenAI parameters, such as `top_p` or `stop`, are dropped without an error.

A `preset` must exist for the requested model, or the route returns 404. Its values still have no effect, because the request's `temperature` and `max_tokens` override them, defaults included.

Metrics are written for non-streamed responses only: `request_latency_ms` (engine start time included), `request_count` and `total_tokens` in `system_metrics`.
