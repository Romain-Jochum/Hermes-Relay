# Hermes Relay ⚚

![404 ERROR: Under Construction](./assets/images/under_dev.png)

**AI Engine Router** - Unified OpenAI-style API for LLM and image generation models on a single GPU.

Hermes Relay manages multiple heavy AI models on a single-GPU machine by automatically loading/unloading engines, exposing a single unified API, and optimizing for fast inference.

## Features

- **Unified OpenAI-style API** for chat and image generation
- **Automatic GPU management** - ensures only one GPU-heavy engine runs at a time
- **Extensible architecture** - easy to add new models via vLLM or custom engines
- **Performance-optimized** - minimal latency, fast model inference
- **PostgreSQL backend** - production-ready database for presets, API keys, and admin logging
- **Simple deployment** - Docker Compose setup

## Architecture

```
┌─────────────┐
│ HTTP Client │
└──────┬──────┘
       │
       ▼
┌─────────────────────────────────────┐
│      FastAPI Application            │
│  ┌───────────────────────────────┐  │
│  │  API Routes                   │  │
│  │  /v1/chat/completions         │  │
│  │  /v1/images/generations       │  │
│  └───────────┬───────────────────┘  │
│              │                      │
│  ┌───────────▼───────────────────┐  │
│  │  GPU Slot Manager             │  │
│  │  (Ensures single active)      │  │
│  └───────────┬───────────────────┘  │
│              │                      │
└──────────────┼──────────────────────┘
               │
       ┌───────┴───────┐
       │               │
   ┌───▼───┐       ┌───▼────┐
   │ LLM   │       │ Image  │
   │ Engine│       │ Engine │
   │(vLLM) │       │(vLLM)  │
   └───────┘       └────────┘
```

## Quick Start

### Prerequisites

- Docker and Docker Compose
- NVIDIA GPU with CUDA 13.0 support
- NVIDIA drivers installed (verify with `nvidia-smi`)

**GPU Setup (one-time, required for engine integration):**

Run the NVIDIA Container Toolkit setup script:

```bash
sudo ./docker/setup-nvidia-docker.sh
```

This installs and configures GPU passthrough for Docker containers.

### Setup

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd hermes-relay
   ```

2. **Copy environment file**
   ```bash
   cp .env.example .env
   ```

3. **Update `.env` with your configuration**
   ```bash
   # Set your API key
   HERMES_API_KEY=your-secret-api-key-here
   
   # Database credentials (all managed in .env)
   POSTGRES_USER=postgres
   POSTGRES_PASSWORD=postgres
   POSTGRES_DB=hermes
   # ... other settings from .env.example
   ```

4. **Start services**
   ```bash
   docker compose -f docker/docker-compose.yml up -d
   ```

5. **Check health**
   ```bash
   curl http://localhost:4000/health
   ```

6. **View API documentation**
   ```
   http://localhost:4000/docs
   ```

### Database Connection (TablePlus)

Connect to PostgreSQL using TablePlus:

- **Host**: `localhost`
- **Port**: `5432`
- **Database**: `hermes`
- **User**: `postgres`
- **Password**: `postgres`
- **Connection String**: `postgresql://postgres:postgres@localhost:5432/hermes`

## Development

### Local Development (without Docker)

1. **Install dependencies**
   ```bash
   uv sync
   ```

2. **Start PostgreSQL** (via Docker)
   ```bash
   docker compose -f docker/docker-compose.yml up -d postgres
   ```

3. **Run the API server**
   ```bash
   uv run uvicorn app.main:app --reload
   ```

4. **Run tests**
   ```bash
   uv run pytest
   ```

### CLI Commands

The CLI provides admin utilities:

```bash
# Check API health
uv run ./app/cli/main.py health-check

# Create an API key
uv run app/cli/main.py create-api-key "my-key-name"

# List API keys
uv run app/cli/main.py list-api-keys

# Create a preset
uv run app/cli/main.py create-preset "default-chat" \
  --model-name "ministral-3-8b" \
  --parameters-json '{"temperature": 0.7, "max_tokens": 512}'

# List presets
uv run app/cli/main.py list-presets

# Check database health
uv run app/cli/main.py db-health
```

### Download Models

Use the download script to fetch models:

```bash
# Download Ministral model
uv run scripts/download_models.py ministral-3-8b

# Download Z-Image-Turbo model
uv run scripts/download_models.py z-image-turbo

# List downloaded models
uv run scripts/download_models.py list-models
```

## API Usage

### Authentication

All API requests (except `/health`) require authentication via API key:

```bash
curl -H "Authorization: Bearer YOUR_API_KEY" \
  http://localhost:4000/v1/chat/completions
```

### Example: Chat Completion

```bash
curl -X POST http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "ministral-3-8b",
    "messages": [
      {"role": "user", "content": "Hello!"}
    ],
    "temperature": 0.7,
    "max_tokens": 512
  }'
```

### Example: Image Generation (Phase 2 - Not Yet Implemented)

```bash
# This endpoint will be available in Phase 2
curl -X POST http://localhost:4000/v1/images/generations \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "z-image-turbo",
    "prompt": "a cat in a spacesuit",
    "n": 1,
    "size": "1024x1024"
  }'
```

## Project Structure

```
hermes-relay/
├── app/
│   ├── api/           # HTTP routes and dependencies (see app/api/README.md)
│   ├── engines/       # Model engines and GPU management (see app/engines/README.md)
│   ├── models/        # Pydantic schemas (see app/models/README.md)
│   ├── persistence/   # PostgreSQL models and repositories (see app/persistence/README.md)
│   ├── cli/           # CLI utilities (see app/cli/README.md)
│   ├── config.py      # Configuration
│   ├── logging.py     # Logging setup
│   └── main.py        # FastAPI application
├── docker/            # Docker configuration
├── scripts/           # Utility scripts
├── tests/             # Test suite
├── assets/            # Project Assets
├── pyproject.toml     # Dependencies
├── BLUEPRINT.md       # Architecture and design philosophy
└── README.md          # This file
```

Each major folder contains a README.md explaining its responsibilities and how it integrates with the rest of the system.

For debugging and development helpers, see [docs/DEBUGGING.md](docs/DEBUGGING.md).

## Configuration

Configuration is managed via environment variables (see `.env.example`):

- **Database**: PostgreSQL connection settings
- **API**: Server host/port, API keys, CORS
- **Engine**: Model directories, timeouts, GPU settings
- **Logging**: Log level, format, request ID inclusion

Example configuration:

```bash
# Database Configuration
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=hermes
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/hermes

# API Configuration
API_HOST=0.0.0.0
API_PORT=4000
HERMES_API_KEY=your-secret-api-key-here

# Engine Configuration
MODEL_DIR=./models
ENGINE_STARTUP_TIMEOUT=300
ENGINE_HEALTH_CHECK_TIMEOUT=5

# vLLM Engine Configuration
ENGINE_VLLM_BASE_PORT=8000
ENGINE_VLLM_HOST=127.0.0.1
# Optional: Per-model port (e.g., ENGINE_VLLM_PORT_MINISTRAL_3_8B=8001)

# Logging Configuration
LOG_LEVEL=INFO
LOG_FORMAT=json
LOG_INCLUDE_REQUEST_ID=true
```

## Current Status

**Phase 0 (MVP Foundation)** ✅

- [x] Project structure
- [x] FastAPI application with health endpoint
- [x] PostgreSQL database with SQLAlchemy
- [x] API key authentication (DB + env fallback)
- [x] CLI utilities for admin tasks
- [x] Docker Compose setup
- [x] Testing infrastructure

**Phase 1 (Chat Engine Integration)** ✅

- [x] vLLM engine integration for chat models
- [x] Support for Ministral-3-8B-Instruct-2512 model
- [x] Support for RnJ-1-Instruct-FP8 model
- [x] GPU Slot Manager for automatic engine lifecycle
- [x] OpenAI-compatible `/v1/chat/completions` endpoint
- [x] Streaming support (Server-Sent Events)
- [x] OpenAI-compatible `/v1/models` endpoint
- [x] Model registry configuration system
- [x] Per-model port configuration via environment variables
- [x] OpenWebUI integration support

**Next Phases**

- Phase 2: Image engine integration (vLLM-Omni)
- Phase 3: Preset system
- Phase 4: Enhanced logging and metrics
- Phase 5: Production polish

## Troubleshooting

> **Quick Reference**: For detailed debugging commands, database queries, and development workflows, see [docs/DEBUGGING.md](docs/DEBUGGING.md).


## Known Issues & Future Improvements

**Phase 1 MVP is functional and tested**. The following issues and improvements have been identified for future optimization:

### 1. First Request Not Displayed in OpenWebUI

**Issue**: The first request (when changing model or just loading vLLM) is never displayed in OpenWebUI. This might be because:
- The model loading takes too long (2-5 minutes) and OpenWebUI times out
- The streaming response doesn't start until the model is fully loaded
- Network/proxy timeout issues

**Status**: Under investigation

**Workaround**: 
- Wait for the first request to complete (even if not visible in UI)
- Subsequent requests will work normally and display correctly
- Consider pre-loading models (see improvement #3 below)

### 2. Model Switching Performance

**Issue**: vLLM model switching (e.g., Ministral to RnJ or any other model) is too slow, taking 5+ minutes minimum. This includes:
- Stopping the current model
- Loading the new model into GPU memory
- Initializing KV cache and model compilation

**Status**: Needs optimization

**Potential Solutions** (to be explored):
- Model pre-loading/warming strategies
- Faster model unloading techniques
- Parallel model loading where possible
- Caching strategies for frequently used models

### 3. Model Pre-initialization Command

**Enhancement Request**: Ability to pre-initialize/pre-load models via CLI command to optimize workflows.

**Use Case**: 
- Setup workflow to use Model A
- While Model A is being used, pre-load Model B in background
- When switching to Model B, it's already loaded and ready
- This reduces workflow inference time by overlapping model loading with inference

**Status**: Planned for future implementation

**Proposed Implementation**:
```bash
# Pre-load a model without making it active
uv run app/cli/main.py preload-model "ministral-3-8b"

# Check which models are pre-loaded
uv run app/cli/main.py list-loaded-models

# Force unload a model
uv run app/cli/main.py unload-model "ministral-3-8b"
```

This would allow users to:
1. Start workflow with Model A
2. Use external model (not served by Hermes) for some tasks
3. Pre-load Model B during external model usage
4. Switch to Model B when ready (already loaded, fast switch)

## License

Currently free to use. I'll have to update to an actual licence but IDK how it works 😅

## Contributing

[Contributing Guidelines: XXX]