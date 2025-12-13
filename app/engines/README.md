# Engines Layer

This folder contains the model engine implementations and GPU management logic.

## Responsibilities

- **Engine Abstraction**: Base classes for different engine types (chat, image, etc.)
- **GPU Management**: GPU Slot Manager ensures only one GPU-heavy engine runs at a time
- **Engine Lifecycle**: Start, stop, and health check management for model engines
- **Model Integration**: Specific implementations for llama.cpp, vLLM-Omni, and future engines

## Structure

Phase 1 (Chat Engine Integration) - Implemented:
- `base.py` - Abstract base classes (`Engine`, `ChatEngine`)
- `vllm.py` - `VLLMEngine` implementation for chat models (supports Ministral, RnJ, and other vLLM-compatible models)
- `manager.py` - `EngineRegistry` and `GPUSlotManager` for GPU slot management

Future (Phase 2+):
- `ImageEngine` base class (to be added in `base.py`)
- Image generation engine implementations

## Design Philosophy

**Extensibility First**: The engine architecture is designed for easy extension. Adding new models (vLLM, llama.cpp, or custom engines) requires only implementing the base classes — routing logic remains unchanged.

**Performance Priority**: Engine switching is optimized for minimal latency. The GPU Slot Manager ensures fast stop/start operations with pre-validation.

## How It Works

1. **Engine Registration**: Engines are registered in the `EngineRegistry` during application startup (from model registry in config)
2. **GPU Slot Management**: When a chat completion request arrives:
   - GPU Slot Manager checks if the required engine is active
   - If a different engine is active, it stops the old one
   - Starts the requested engine and waits for health check
3. **Request Forwarding**: API routes forward requests to the active engine's local HTTP endpoint (vLLM server)
4. **Response Normalization**: Engine responses are normalized to OpenAI-compatible format

## Integration

- Called by `app/api/routes.py` when handling chat/image requests
- Uses `app/persistence/` for logging engine events
- Reads configuration from `app/config.py` for model paths and timeouts

