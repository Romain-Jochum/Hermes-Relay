# PROJECT BLUEPRINT

## 1. IDEA & PROBLEM

### 1.1 Problem Narrative

Running multiple heavy AI models on a single-GPU machine is painful:

* Each model (LLM, image, OCR, TTS, ASR…) tends to assume **it owns the entire GPU**.
* Naively running them all together quickly **OOMs** the GPU or becomes a deployment nightmare (multiple ad-hoc scripts, ports, manual restarts).
* Most frameworks don’t give a simple, unified **OpenAI-style API** across different model types (chat, image, audio, OCR).
* It’s easy to end up with:

  * Multiple mismatched APIs,
  * Manual “stop this server, start that one” routines,
  * No clear separation between **routing**, **GPU management**, and **model servers**.

The project’s goal is to build a **small, production-ready “AI Engine Router”** that:

* Exposes a **single OpenAI-style HTTP API**,
* Runs on **one GPU + CPU**,
* **Automatically loads/unloads** heavyweight model engines (LLM vs image currently),
* Keeps the stack **simple, Python-first, and easily extendable** for later OCR/TTS/ASR engines.

We optimize for **fast shipping and lean operation**, not for theoretical perfection.

### 1.2 Target User & Context

User persona(s)

* Name / role:
	* “Alex” – Backend / MLOps Engineer (or technically savvy indie dev)
* Context:
	* Needs to power a product or internal tooling with **chat** and **image generation** from a single GPU instance (e.g. 16 GB VRAM).
	* Wants to plug in future models (OCR, TTS, ASR) without rewriting everything.
* Technical level:
	* Comfortable with Python, Docker, HTTP APIs.
	* Not interested in building orchestration from scratch every time.

Situation

> “When I try to run multiple AI models (LLM + image, and soon OCR/TTS/ASR) on a single GPU, I struggle with GPU OOMs, ad-hoc scripts, and inconsistent APIs. I waste time debugging infra instead of building product features.”

Desired outcome

> “I’d love to be able to hit a **single OpenAI-like API** that automatically routes to the right model, manages GPU usage, and lets me add new models via configuration — without having to think about which process is running where.”

### 1.3 Scope Guardrails (anti-perfectionism)

**What this project *will* do (for MVP)**

-  Provide a **single HTTP API** (OpenAI-style) for:
	- LLM chat (`/v1/chat/completions`) via `Ministral-3-8B-Instruct-2512-Q8_0.gguf`
	- Image generation (`/v1/images/generations`) via `Tongyi-MAI/Z-Image-Turbo` (with Qwen3-4B text encoder on CPU)
-  Implement a **GPU Slot Manager** that ensures **only one GPU-heavy engine** is active at a time and handles automatic start/stop.
-  Provide a **simple template/preset system** per model to define:
	- Default parameters (e.g. CFG scale, steps, resolution, reference image behavior),
	- Customizable on each request, with preset as a base.
-  Offer a small, well-structured **Python monolith** (FastAPI) that is easy to extend with more model types (OCR/TTS/ASR).
-  Ship reproducible deployment via **Docker + docker-compose**.

**What this project explicitly *won’t* do (at first)**

-  No multi-tenant, multi-org auth / billing in v1 (a simple API key or shared secret is enough).
-  No horizontal scaling across multiple GPU machines (single-node only).
-  No complex job queueing system (Celery, Kafka, etc.) in v1 — synchronous requests only.
-  No fancy web UI or dashboard in v1; basic logging + health endpoints only.
-  No sophisticated autoscaling; manual scaling (more instances / bigger GPU) in future if needed.

## 2. CORE OBJECTIVE & CORE LOOP

### 2.1 Core Objective

> **"This system exposes a unified OpenAI-style API that automatically routes chat, image, and future multimodal requests to the appropriate local model engines, manages GPU usage on a single-GPU machine, and returns structured responses to backend services in real time. Performance and velocity are paramount — every layer is optimized for minimal latency and fast model inference."**

* ACTION: route & execute AI inference
* DATA SOURCES: HTTP JSON requests from client apps
* OUTPUT: OpenAI-style JSON responses (chat, images, etc.)
* USER: backend services / developers
* FREQUENCY: on each API call (continuous, on-demand)

### 2.2 Core Loop

**Core loop (high-level):**
On each API request, the system:

1. **INGEST**

   * Accepts an HTTP request in OpenAI-style JSON (chat or image type).
   * Validates + normalizes via Pydantic models.

2. **ROUTE / PREPARE**

   * Looks up the target **Model Engine** (e.g. `ministral-3-8b`, `z-image-turbo`) from model name.
   * Resolves **parameter template** (preset) and merges with request overrides.
   * Uses **GPU Slot Manager** to ensure the correct engine is active (start/stop underlying process if necessary).

3. **EXECUTE**

   * Forwards request to the chosen engine's **local HTTP endpoint** (vLLM server, vLLM-Omni server, etc.).
   * Waits for response, handling timeouts / retries.

4. **DELIVER**

   * Normalizes the engine’s response to standard OpenAI outputs.
   * Returns JSON to client.
   * Logs basic metrics (latency, model used, success/failure).

### 2.3 Smallest Slice

**Smallest real slice for MVP:**

* **One source only:**
	* Client: a single internal backend service or CLI hitting the API.
* **One user only:**
	* You (or one internal product) using an API key.
* **One output type only (strict MVP slice):**

  * Either:
    * *Slice 1:* Chat completion with `Ministral-3-8B-Q8_0`
    * *Slice 2:* Image generation with `Z-Image-Turbo` (with prompt only)
  * Then immediately integrate both and exercise GPU switching.

## 3. ARCHITECT’S BLUEPRINT – FULL SPEC

### 3.1 Core Inputs (The "What")

**Inputs – Data Sources**

-  API
	- Incoming HTTP requests to FastAPI:
	    * `POST /v1/chat/completions`
	    * `POST /v1/images/generations`
	    * In future: `/v1/audio/transcriptions`, `/v1/audio/speech`, `/v1/ocr`, etc.
-  User input
	* Payloads from client apps (prompts, parameters, optional reference images, etc.).
-  Files (limited for MVP)
	* Reference images for image conditioning (optional).
	* In future: audio files, PDFs, images for OCR.

**Input Formats**

-  JSON
	* OpenAI-style schemas:
		* Chat:
		* ```json
      {
        "model": "ministral-3-8b",
        "messages": [{"role": "user", "content": "Hello"}],
        "temperature": 0.7,
        "max_tokens": 512,
        "stream": false,
        "preset": "default-chat"  // optional
      }
      ```
		- Image:
	      ```json
      {
        "model": "z-image-turbo",
        "prompt": "a cat in a spacesuit",
        "n": 1,
        "size": "1024x1024",
        "preset": "photo-realistic-v1",    // optional
        "extra_params": {
          "num_inference_steps": 30,
          "guidance_scale": 5.0,
          "reference_image_url": null
        }
      }
      ```
	- Internally modeled with Pydantic to unify style across engines.
-  Files / multipart (later increment)
	- `multipart/form-data` with:
	    * JSON part (prompt & params),
	    * Binary part (reference image or future audio file).

**Outputs – What this system produces**

* Format(s):
	* JSON responses in **OpenAI-compatible** shape.
	* For images: base64 image data or URLs (local file URL / pre-signed URL in future).

* Example payloads:
	* Chat:
		```json
    {
      "id": "chatcmpl-123",
      "object": "chat.completion",
      "created": 1733910000,
      "model": "ministral-3-8b",
      "choices": [
        {
          "index": 0,
          "message": {
            "role": "assistant",
            "content": "Hello! How can I help you today?"
          },
          "finish_reason": "stop"
        }
      ],
      "usage": {
        "prompt_tokens": 12,
        "completion_tokens": 18,
        "total_tokens": 30
      }
    }
    ```
	- Image:
    ```json
    {
      "created": 1733910000,
      "data": [
        {
          "b64_json": "<base64-encoded-image>",
          "preset_used": "photo-realistic-v1"
        }
      ]
    }
    ```

### 3.2 Processing Logic (The "Magic")

#### Main Transformations

-  Validation & normalization
	* Pydantic models convert incoming OpenAI-style JSON into internal request objects.
-  Parameter merging / template application
	* If a `preset` name is provided, load the preset (DB or config) and **overlay user-specified fields**.
-  Routing
	* Resolve request to a **Model Engine** (`Engine` subclass) and ask the **GPU Slot Manager** to ensure it is active.
-  Lightweight logging / metrics
	- Log each request with model name, latency, status, and basic usage data if available.

(We are *not* doing summarization/classification/ranking in the backend logic — that’s delegated to models.)

#### Engines

* **LLMs (chat)**
	* Models: `Ministral-3-8B-Instruct-2512` (FP8), `RnJ-1-Instruct-FP8`
	* Runtime: `vLLM` server (OpenAI-compatible HTTP server).
	* Input type: text chat (JSON messages).
	* Structured outputs:
		* For now, plain text responses; we keep the door open to structured outputs later (e.g. JSON mode) but not required in MVP.
	* Streaming: Supports Server-Sent Events (SSE) for real-time response streaming.

* **Image generation**
	* Model: `Tongyi-MAI/Z-Image-Turbo`
	* Runtime: `vLLM-Omni` diffusion/image server.
	* Input type: text prompt (+ optional reference image / control parameters).
	* Structured outputs:
		* Standard OpenAI-like `images/generations` response, with extra metadata field (e.g. `preset_used`, `engine_version`).

* **Non-LLM logic (algorithms, heuristics)**
	* GPU Slot Manager:
		* Ensures **at most one GPU-using engine** is running at a time.
		* Encapsulates strategy:
			* Stop active engine if different from requested.
			* Start requested engine process.
			* Optional idle timeout to shutdown engines after inactivity.
		* **Performance priority:** Engine switching optimized for minimal latency (fast stop/start, pre-validation).
	-  Parameter presets:
		- Simple system that resolves:
			* `preset = load_preset(model_name, preset_name)` → base params
			* `effective_params = preset.apply(user_overrides)`
	- Simple rate limiting (optional, but handy):
		- Basic in-process rate limit per API key or per endpoint (can be added via middleware later).

**Performance & Velocity Focus:**
* **Primary objective:** Serve model inference as fast as possible — minimize overhead, optimize hot paths.
* Engine architecture designed for **extensibility**: Adding new models (vLLM or custom engines) should require minimal code changes.
* Clear abstraction boundaries (`Engine` base classes) enable swapping implementations without touching routing logic.
* Engine-specific optimizations (model-specific batching, caching) can be added per-engine without affecting others.

#### Multi-stage plan

We adapt the 3-stage idea to a **request-driven API**.

* **Stage 1 – Request Ingestion & Validation (Fast)**
	* Occurs synchronously at the very start of each API call:
	    * Parse JSON / multipart request.
	    * Validate via Pydantic schemas.
	    * Resolve `model` to an internal `EngineSpec` (type: `chat`, `image`, etc.).
	    * Resolve `preset` and compute effective parameters (no heavy work).
	- Design rule:
	    * Everything here must be cheap CPU operations — **no GPU**, no external network calls beyond minimal.
- **Stage 2 – Engine Activation & Inference (Heavy)**
	- Triggered as soon as we know which engine we need:
		- Ask **GPU Slot Manager**: `ensure_active(engine_id)`.
		- Stop old engine process if different.
		- Start the correct one (vLLM or vLLM-Omni).
		- Optional small health-check loop until ready.
	* Forward request to engine’s **local HTTP endpoint**.
    * Wait for response.
	  * This stage is where:
		  * GPU is used. 
		  * Large model weights are loaded/unloaded.
		  * Long inference times occur.

* **Stage 3 – Post-processing & Logging (Optional)**

  * After engine response is received:

    * Normalize response to OpenAI shape (in case engines differ slightly).
    * Add metadata (`engine_version`, `preset_used`, `latency_ms`).
    * Log to stdout or simple log file.
    * (Future) Persist request/response metadata in DB for analytics/monitoring.

  * This stage is deliberately kept lightweight; heavy analytics/dashboards can be bolted on later.

#### Storage

* **Raw data to store?**

  * **PostgreSQL tables for MVP:**
    * `api_keys` — Admin-managed API keys for authentication (managed via CLI or admin interface).
    * `model_presets` — Parameter templates per model (name, model_name, parameters JSON).
    * Optional operational logs (not customer request logs):
      * `engine_events` — Engine lifecycle events (start, stop, errors) for debugging/monitoring.
      * `system_metrics` — Aggregated metrics (request counts, avg latency) for admin dashboard.

* **What we DON'T store:**
  * Customer request/response payloads (prompts, generated content, images) — kept in application logs only if needed for debugging.
  * Personal or sensitive user data — privacy-first design.

* **Retention policy?**

  * Application logs: Docker logs / stdout (configurable retention).
  * DB operational logs: 30–90 days of engine events/metrics (configurable, cleaned via scheduled job).

---

### 3.3 Technical Constraints

#### Language & Runtime

-  Python 3.11

  * Good performance and compatibility.
  * Async support for HTTP calls to engines.

#### Frameworks

* Web/API:

  -  **FastAPI**

    * Async, type-hinted, integrates well with Pydantic.
    * Easy OpenAPI docs for debugging.

* CLIs:

  -  **Typer** or simple `argparse`

    * For admin utilities (e.g. listing presets, testing health, etc.).
    * MVP can even live inside `app.cli` with Typer.

#### Database / Storage

-  **PostgreSQL (MVP)**

**Justification:**


* Schema designed with SQLAlchemy so switching to Postgres is straightforward.
* PostgreSQL from the start provides:
  * Better concurrency handling (no locking issues).
  * Production-ready foundation (no migration needed later).
  * Good tooling ecosystem (TablePlus GUI for monitoring/administration).
  * Support for advanced features (JSON columns for flexible preset storage, full-text search if needed).
* For MVP, we'll use Docker Compose with a `postgres` service — minimal infra overhead, easy local dev.
* Core routing logic remains independent of DB (engines work without DB), but presets and admin features benefit from PostgreSQL.

#### ORM / Data Modeling

-  SQLAlchemy (core + ORM)
-  Pydantic (v2)

**Strategy:**

* Pydantic models define **request/response schemas** and internal DTOs.
* SQLAlchemy defines **DB models** (e.g. `ModelPreset`, `RequestLog`).
* A thin mapping layer converts between Pydantic schemas and SQLAlchemy rows when needed.
* DB usage is optional; core routing logic doesn’t depend on DB being present.

#### Infra

* Local dev:

  -  Docker + docker-compose:
    * Service 1: `api` (FastAPI app, CUDA 13.0 base image).
    * Service 2: `postgres` (PostgreSQL database for presets, API keys, admin logging).
    * Service 3: `vllm` (vLLM server) — optional if launched via subprocess instead of separate container.
    * Service 4: `vllm-omni` (vLLM-Omni server) — optional, same note.
  * For **leanest MVP**, we can:
    * Have **API + Postgres containers**, and use **subprocess** to launch `vllm` and `vllm-omni` binaries from within the API container.
    * This matches the GPU Slot Manager design nicely and keeps GPU management simple.
* Scheduler:

  * Not needed in v1 (request-driven).
  * A simple `cron` job can be added later for:

    * Log cleanup,
    * Health checks / watchdog.

#### Package Manager

-  `uv add -r` + pinned `requirements.txt`

  * Simple and universal.
  * Docker image ensures reproducibility.

---

### 3.4 Delivery & Automation

**Run Triggers**

-  API-triggered

  * The system is always-on and responds to HTTP requests.
-  Manual (CLI)

  * CLI commands for:

    * `health-check` (ping engines),
    * `list-engines`,
    * `list-presets` / `create-preset`.

**Delivery Channels**

-  HTTP / JSON API (primary delivery channel)
    - OpenAI-style endpoints.

**Success Criteria for Each Run / Request**

For an individual API request:

* Request is validated and mapped to a known `model` and `task type`.
* GPU Slot Manager successfully ensures appropriate engine is active (no conflict).
* Engine responds within a configured timeout (e.g. 60–300 seconds for image).
* API returns:

  * HTTP 2xx with proper OpenAI-style JSON payload, or
  * 4xx/5xx with a **clear error message** and no process crash.
* Internally, we maintain:

  * No unhandled exceptions in logs.
  * Basic metrics:

    * Request count per model,
    * p95 latency per endpoint (can be simple log fields in v1).

For the service itself:

* Service can be started from a single `docker compose up -d` command.
* On restart, the system should *not* require manual intervention (engines are launched on demand).

---

### 3.5 Folder Philosophy

-  Domain-based monolith — small but clean:

Proposed layout:

```bash
app/
  __init__.py
  main.py               # FastAPI app entrypoint
  config.py             # settings (env vars, model registry)
  logging.py            # logging setup

  api/
    __init__.py
    routes_chat.py      # /v1/chat/completions
    routes_images.py    # /v1/images/generations
    deps.py             # dependencies (API key check, etc.)

  engines/
    __init__.py
    base.py             # Engine abstract base classes: Engine, ChatEngine, ImageEngine
    vllm.py             # VLLMEngine (generic vLLM implementation for chat models)
    vllm-omni.py        # for ZImageTurboEngine (future)
    manager.py          # EngineRegistry & GPU Slot Manager

  models/
    __init__.py
    schemas_chat.py     # Pydantic models for chat requests/responses
    schemas_image.py    # Pydantic models for image requests/responses
    presets.py          # Pydantic models for presets

  persistence/          # PostgreSQL DB layer (MVP)
    __init__.py
    db.py               # SQLAlchemy session setup, connection pooling
    models.py           # SQLAlchemy models (APIKeys, ModelPresets, EngineEvents, SystemMetrics)
    repositories.py     # DB access functions (preset CRUD, API key management, admin logging)

  cli/
    __init__.py
    main.py             # Typer app for health-checks, preset management, etc.

docker/
  Dockerfile
  docker-compose.yml
```

Rationale:

* **engines/** isolates the model-specific logic and GPU management.
* **api/** focuses on HTTP schemas and request handling.
* **models/** captures the "public contract" (Pydantic) — crucial for stability.
* **persistence/** handles PostgreSQL for presets, API keys, and admin logging (no customer data).
* **engines/** architecture prioritizes **extensibility** — easy to add new models via vLLM or custom implementations.
* Everything stays in **one git repo, one monolith**, easy to ship and reason about.

### 3.6 Core Modules & Responsibilities

| Module / Folder      | Responsibility                                                                                                     |
|----------------------|--------------------------------------------------------------------------------------------------------------------|
| `app/api/`           | HTTP request handling, routing to appropriate endpoints, API key validation, OpenAI-style response formatting      |
| `app/engines/`       | Model engine implementations (LLM, image), GPU Slot Manager, engine lifecycle (start/stop/health checks), registry. **Extensible architecture:** Easy to add new models via vLLM or custom engines by implementing `Engine` base classes. |
| `app/models/`        | Pydantic schemas for request/response validation (chat, image, presets), public API contracts                      |
| `app/persistence/`   | PostgreSQL via SQLAlchemy: presets storage, API key management, admin/operational logging (engine events, system metrics). No customer request logging — privacy and performance focused. |
| `app/cli/`           | Admin utilities (health checks, preset management, engine status, testing tools) via Typer                         |
| `app/config.py`      | Environment variable loading, model registry configuration, engine specs, API keys                                 |
| `app/logging.py`     | Centralized logging setup, structured logging configuration. Application logs (stdout/Docker logs) for debugging; operational events optionally persisted to DB. |
| `app/main.py`        | FastAPI application entrypoint, route registration, middleware setup, startup/shutdown lifecycle                   |

### 3.7 ARCHITECTURE & FOLDER STRUCTURE

```text
.
├── app/                    # core application
│   ├── __init__.py
│   ├── main.py             # FastAPI app entrypoint
│   ├── config.py           # settings, env vars, model registry
│   ├── logging.py          # logging configuration
│   │
│   ├── api/                # HTTP API layer
│   │   ├── __init__.py
│   │   ├── routes_chat.py  # /v1/chat/completions endpoint
│   │   ├── routes_images.py # /v1/images/generations endpoint
│   │   └── deps.py         # FastAPI dependencies (API key, DB session)
│   │
│   ├── engines/            # model engines & GPU management
│   │   ├── __init__.py
│   │   ├── base.py         # Engine, ChatEngine, ImageEngine base classes
│   │   ├── vllm.py         # VLLMEngine implementation (generic vLLM for chat models)
│   │   ├── zimage_turbo.py # ZImageTurboEngine implementation (future)
│   │   └── manager.py      # EngineRegistry & GPU Slot Manager
│   │
│   ├── models/             # Pydantic schemas (API contracts)
│   │   ├── __init__.py
│   │   ├── schemas_chat.py # Chat request/response schemas
│   │   ├── schemas_image.py # Image request/response schemas
│   │   └── presets.py      # Preset parameter schemas
│   │
│   ├── persistence/        # optional DB layer (MVP: SQLite)
│   │   ├── __init__.py
│   │   ├── db.py           # SQLAlchemy session setup, connection pooling
│   │   ├── models.py       # SQLAlchemy ORM models (APIKey, ModelPreset, EngineEvent, SystemMetric)
│   │   └── repositories.py # DB access functions (preset CRUD, API key mgmt, admin logging)
│   │
│   └── cli/                # admin CLI utilities
│       ├── __init__.py
│       └── main.py         # Typer app (health-check, list-engines, preset mgmt)
│
├── docker/                 # Docker configuration
│   ├── Dockerfile          # single-container build (API + subprocess engines), CUDA 13.0 base
│   └── docker-compose.yml  # service definitions (api, postgres), volumes, env, GPU passthrough
│
├── tests/                  # test suite
│   ├── test_api/
│   ├── test_engines/
│   └── test_models/
│
├── docs/                   # documentation (optional)
│   └── diagrams/           # architecture diagrams
│
├── .env.example            # example environment variables
├── pyproject.toml          # Python project config, dependencies (via uv)
├── uv.lock                 # pinned dependency versions
├── requirements.txt        # alternative: traditional requirements (optional)
└── README.md               # setup instructions, usage examples
```

**Key Design Decisions:**

* **Performance-first architecture:** Every layer optimized for minimal latency — fast validation, efficient routing, optimized engine switching. Hot paths avoid unnecessary DB queries.
* **Single container approach (MVP):** The `api` container launches engine subprocesses (vLLM, vLLM-Omni) internally, simplifying GPU resource management and orchestration.
* **Layered architecture:** Clear separation between HTTP (`api/`), business logic (`engines/`), data contracts (`models/`), and persistence (`persistence/`).
* **PostgreSQL from MVP:** Production-ready database for presets, API keys, and admin logging from day one. Core routing logic works without DB, but presets and admin features benefit immediately.
* **Extensible engine architecture:** `Engine` base classes designed for easy integration of new models (vLLM, custom). Adding a new engine requires only implementing base classes — routing logic remains unchanged.
* **Admin-only logging:** PostgreSQL stores operational data (API keys, engine events, system metrics). Customer request payloads remain in application logs only — privacy and performance focused.
* **CLI as first-class citizen:** Admin utilities help with debugging, preset management, API key management, and operational tasks without touching code.

### 3.8 TECH STACK & INFRA DETAILS

#### 3.8.1 Runtime & Dependencies

- **Python version:** `3.12`
- **`pyproject.toml`** Modern Python projects benefit from `pyproject.toml` for dependency management, build configuration, and tool settings. We'll use `uv` which supports it natively.

- **Important libs (planned):**

| Category        | Lib(s)                              | Purpose                                                           |
|-----------------|-------------------------------------|-------------------------------------------------------------------|
| HTTP/API        | `fastapi`, `uvicorn`                | Async HTTP framework, ASGI server                                 |
| HTTP client     | `httpx`                             | Async HTTP client for forwarding requests to engine endpoints     |
| Validation      | `pydantic` (v2)                     | Request/response schema validation, settings management           |
| ORM             | `sqlalchemy`                        | Database models and queries (PostgreSQL from MVP)                 |
| CLI             | `typer`                             | Type-safe CLI for admin utilities                                 |
| Logging         | `structlog` (optional)              | Structured logging (or use standard `logging` for MVP)            |
| LLM runtime     | `vllm`                              | vLLM server for LLM inference                                     |
| Image runtime   | `vllm-omni` (or custom)             | vLLM-Omni for diffusion models (may require custom integration)   |
| Async runtime   | `asyncio` (stdlib)                  | Async/await for concurrent request handling                       |
| Testing         | `pytest`, `pytest-asyncio`, `httpx` | Unit tests, async tests, API integration tests                    |
| Env management  | `pydantic-settings`                 | Environment variable validation and loading                       |
| Process mgmt    | `subprocess` (stdlib)               | Launching/managing engine subprocesses                            |

#### 3.8.2 Local Dev Environment

- **How to run locally (target):**
  1. **Option A (Docker, recommended):**
     ```bash
     docker compose up -d  # starts API + PostgreSQL containers (engines launched on-demand)
     # Connect to PostgreSQL with TablePlus using connection string from .env
     ```
  2. **Option B (native Python, for development):**
     ```bash
     # Start PostgreSQL separately: docker compose up -d postgres
     # Ensure vLLM and vLLM-Omni binaries are available in PATH
     uv sync                    # install dependencies
     uv run app.main            # start FastAPI server via uvicorn
     # Or: uvicorn app.main:app --reload
     ```
  3. **CLI access:**
     ```bash
     uv run app.cli.main health-check
     uv run app.cli.main list-engines
     uv run app.cli.main create-preset --model z-image-turbo --name test
     ```

- **Tools:**
  - **API client:** `curl`, `httpie`, or Postman/Insomnia for testing endpoints
  - **DB GUI:** **TablePlus** (primary) for PostgreSQL monitoring, administration, and querying
  - **Logs:** `docker compose logs -f api` or direct stdout/stderr

#### 3.8.3 Environments Overview

- **Environments:**
  - **Local** and **Production**

For each env:

| Env       | DB URL strategy                             | Model paths / config                  | GPU access                        | API key source        |
|-----------|---------------------------------------------|---------------------------------------|-----------------------------------|-----------------------|
| Local     | `.env.local` / `postgresql://localhost:5432/hermes` (via docker-compose) | Local file paths, `MODEL_DIR` env var | Direct GPU (CUDA_VISIBLE_DEVICES) | `.env.local` / DB table |
| Prod      | Platform secrets / env vars                 | S3/object storage or mounted volumes  | Container GPU passthrough (CUDA 13.0) | DB table (admin-managed) |

**Notes:**
- **Model storage:** For MVP, models can be downloaded locally or mounted as Docker volumes. Future: S3/object storage with lazy loading.
- **GPU access:** Docker containers require `--gpus all` or `nvidia-container-runtime` for GPU access.
- **No scheduler in v1:** Request-driven only; no cron/background jobs required initially.

---

### 3.9 Potential Pitfalls & Edge Cases

**GPU Resource Management:**
- **OOM during engine switch:** If old engine doesn't release GPU memory fast enough, new engine startup may fail. Mitigation: Add explicit GPU memory cleanup, increase startup timeout, log memory usage.
- **Zombie processes:** Subprocess engines may not terminate cleanly. Mitigation: Use process groups, signal handlers, and health checks to detect and kill stale processes.
- **Concurrent requests during switch:** If multiple requests arrive while switching engines, second request may wait indefinitely. Mitigation: Queue requests during transitions, return 503 with retry-after header.

**Engine Lifecycle:**
- **Engine startup timeout:** Large models (image) may take 30-60s to load. Clients may timeout. Mitigation: Set appropriate timeouts, return 202 Accepted for long-running tasks (future), or pre-warm engines.
- **Engine health check false positives:** Engine process alive but not responding to HTTP. Mitigation: Active health checks (ping `/health` endpoint), not just process existence.
- **Model file missing:** If model file path is invalid, engine fails to start. Mitigation: Validate model paths at startup, fail fast with clear error messages.

**API Contract & Routing:**
- **Unknown model names:** Client requests model not in registry. Mitigation: Validate against engine registry, return 400 with available models list.
- **Preset not found:** Request references non-existent preset. Mitigation: Return 404 with available presets, or fall back to default preset with warning.
- **Response format mismatch:** Engine returns non-OpenAI format. Mitigation: Normalization layer in each engine adapter, comprehensive integration tests.

**Data & Persistence:**
- **PostgreSQL connection pooling:** Use SQLAlchemy connection pool to avoid connection exhaustion under load. Mitigation: Configure appropriate pool size, use async DB operations where possible.
- **Preset overwrites:** Multiple admins editing presets simultaneously. Mitigation: Use DB transactions, optional versioning/locking in future.
- **Admin logging vs customer logging:** Only store operational/admin data (API keys, engine events, system metrics) in DB. Customer request payloads remain in application logs only — privacy and performance focused.

**Deployment & Operations:**
- **PostgreSQL data persistence:** Use Docker volumes for PostgreSQL data directory to persist across restarts. Mitigation: Configure volume mounts in docker-compose, document backup strategy.
- **GPU driver mismatch:** Host GPU driver incompatible with container CUDA version. Mitigation: Document required NVIDIA driver version, use appropriate base image with **CUDA 13.0** (e.g. `nvidia/cuda:13.0.0-runtime-ubuntu22.04` or compatible).
- **Port conflicts:** Default ports 4000 for API, 4080/4081 for engines) may conflict. Mitigation: Make ports configurable via env vars, document port requirements.

**Performance & Scalability:**
- **Performance is paramount:** Every layer (validation, routing, engine switching) optimized for minimal latency. Avoid unnecessary DB queries in hot path, use connection pooling, cache presets in memory.
- **Engine extensibility:** New models must integrate easily — clear `Engine` interfaces, plugin-style architecture. Adding vLLM engines should require only implementing base classes.
- **Synchronous blocking:** Long image generation (30-300s) blocks request thread. Mitigation: Acceptable for MVP (single-threaded GPU anyway), but log slow requests, consider async background tasks in future.
- **No request queuing:** High concurrent load may overwhelm single GPU. Mitigation: Simple in-memory queue or rate limiting middleware, reject with 429 if queue full.

**Security (MVP scope limited):**
- **API key in plaintext:** Simple API key auth sufficient for MVP, but keys in env/logs. Mitigation: Use secrets management in production, never log keys.
- **No input sanitization:** Malicious prompts/images could cause issues. Mitigation: Basic validation, length limits, but not comprehensive security audit (out of MVP scope).

---

## 4. MULTI-PHASED IMPLEMENTATION ROADMAP

### Phase 0: Foundation & Setup (Week 1)
**Goal:** Project scaffolding, basic infrastructure, minimal working API. **Performance focus:** Design hot paths to minimize latency from day one.

**Tasks:**
1. Initialize project structure (`app/` folders, `pyproject.toml`, Docker setup)
2. Set up FastAPI app with health endpoint (`GET /health`)
3. Configure logging and environment variables (`config.py`, `.env.example`)
4. **Set up PostgreSQL in docker-compose** (postgres service, volumes, connection config)
5. **Initialize SQLAlchemy** (`persistence/db.py`) with connection pooling
6. **Create DB models** (`persistence/models.py`): `APIKey`, `ModelPreset` tables (basic schema)
7. Implement API key middleware (read from DB or env fallback)
8. Create Pydantic schemas for chat requests (`models/schemas_chat.py`)
9. Docker build with CUDA 13.0 base image and `docker-compose.yml` (api + postgres services)

**Deliverable:** API server starts, PostgreSQL available (monitored via TablePlus), responds to `/health`, validates API key (from DB or env). Foundation ready for fast, extensible engine integration.

**Note:** Engine architecture (`engines/base.py`) is designed for easy extension — new models via vLLM or custom engines can be added by implementing base classes without touching routing logic.