<div style="text-align: center;">
# Hermes Relay ⚚
</div>

![404 ERROR: Under Construction](./assets/images/under_dev.png)

**AI Engine Router** - Unified OpenAI-style API for LLM and image generation models on a single GPU.

Hermes Relay manages multiple heavy AI models on a single-GPU machine by automatically loading/unloading engines, exposing a single unified API, and optimizing for fast inference.

## Features

- **Unified OpenAI-style API** for chat and image generation
- **Automatic GPU management** - ensures only one GPU-heavy engine runs at a time
- **Extensible architecture** - easy to add new models via vLLM, llama.cpp, or custom engines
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
   │(llama)│       │(vLLM)  │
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
   cp .env.example .env.local
   ```

3. **Update `.env.local` with your configuration**
   ```bash
   # Set your API key
   HERMES_API_KEY=your-secret-api-key-here
   
   # Database credentials (all managed in .env.local)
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

### Example: Image Generation

```bash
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

## Configuration

Configuration is managed via environment variables (see `.env.example`):

- **Database**: PostgreSQL connection settings
- **API**: Server host/port, API keys, CORS
- **Engine**: Model directories, timeouts, GPU settings
- **Logging**: Log level, format, request ID inclusion

## Current Status

**Phase 0 (MVP Foundation)** ✅

- [x] Project structure
- [x] FastAPI application with health endpoint
- [x] PostgreSQL database with SQLAlchemy
- [x] API key authentication (DB + env fallback)
- [x] CLI utilities for admin tasks
- [x] Docker Compose setup
- [x] Testing infrastructure

**Next Phases**

- Phase 1: Chat engine integration (llama.cpp)
- Phase 2: Image engine integration (vLLM-Omni)
- Phase 3: Preset system
- Phase 4: Enhanced logging and metrics
- Phase 5: Production polish

## License

[Free for now I'll have to update]

## Contributing

[Contributing Guidelines: XXX]

