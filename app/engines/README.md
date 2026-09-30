# Engines

This folder starts and stops vLLM and makes sure only one model occupies the GPU at a time.

## Files

- `base.py` defines the abstract classes `Engine` (start, stop, health check) and `ChatEngine`, which adds `generate` and `generate_stream`.
- `vllm.py` holds `VLLMEngine`, the only implementation. It runs `vllm serve` as a subprocess and relays chat requests to it over HTTP.
- `manager.py` holds `EngineRegistry`, which maps engine IDs to engines, and `GPUSlotManager`, which enforces the one-active-engine rule.

There is no image engine.

## How it works

At startup, `app/main.py` creates one `VLLMEngine` per chat model in the registry of `app/config.py`. Each engine gets its own port, `ENGINE_VLLM_BASE_PORT` (8000) plus the model's offset, unless `ENGINE_VLLM_PORT_<MODEL>` sets one. No vLLM process runs at that point.

When a chat request arrives, `app/api/routes_chat.py` calls `GPUSlotManager.ensure_active()`. Under an `asyncio` lock, the manager:

1. returns the engine at once if it is already active and its process is alive,
2. otherwise stops the active engine (SIGTERM, then SIGKILL after 10 seconds),
3. starts the requested engine and polls its `/v1/models`, then `/health`, every 2 seconds until one answers or `ENGINE_STARTUP_TIMEOUT` (300 seconds by default) runs out.

On a timeout, the engine logs the last 20 lines of vLLM's output and terminates the process. The manager records each start and stop in the `engine_events` table, and each failure as an `error` event.

`VLLMEngine` launches `vllm serve <model_path>` with the format options set on the model's registry entry, plus `--max-model-len` and `--gpu-memory-utilization` from `ENGINE_VLLM_MAX_MODEL_LEN` and `ENGINE_VLLM_GPU_MEMORY_UTILIZATION`. It forwards requests to vLLM's `/v1/chat/completions` and replaces the `model` field of each answer or stream chunk with the name the client asked for.

## Adding a model

A model that vLLM can serve only needs a new `EngineSpec` entry in `app/config.py`. A new kind of engine needs a subclass of `ChatEngine` or `Engine`, and a change in `app/main.py`, which only creates `VLLMEngine` instances for entries whose `engine_type` is `chat`.

## Model switches

Switching models stops one vLLM process and starts another, which takes several minutes. See [Known limitations in the main README](../../README.md#known-limitations).
