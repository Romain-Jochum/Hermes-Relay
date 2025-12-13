# API Layer

This folder contains the HTTP API layer for Hermes Relay, handling request routing, authentication, and response formatting.

## Responsibilities

- **Request Handling**: FastAPI route handlers for all API endpoints
- **Authentication**: API key verification and validation
- **Dependencies**: FastAPI dependency injection for database sessions and authentication
- **Response Formatting**: OpenAI-compatible response structures

## Structure

- `routes.py` - System route handlers (health checks, `/v1/models` endpoint)
- `routes_chat.py` - Chat completion endpoint (`/v1/chat/completions`)
- `deps.py` - FastAPI dependencies (database sessions, API key verification)

## How It Works

1. **Request Flow**:
   - Incoming HTTP requests are handled by FastAPI route handlers
   - Authentication is verified via `verify_api_key` dependency
   - Database sessions are provided via `get_db` dependency
   - Business logic is delegated to engines and persistence layers

2. **Authentication**:
   - API keys are checked against the database first
   - Falls back to `HERMES_API_KEY` environment variable if not found in DB
   - Supports both `Bearer <token>` and direct API key formats

3. **Integration**:
   - Routes are registered in `app/main.py`
   - Uses Pydantic schemas from `app/models/` for request/response validation
   - Delegates to `app/persistence/` for database operations
   - Integrates with `app/engines/` for model inference via GPU Slot Manager

## Current Endpoints (Phase 1)

- `GET /health` - Health check endpoint
- `GET /v1/models` - List available models (OpenAI-compatible)
- `POST /v1/chat/completions` - Chat completion requests (OpenAI-compatible, supports streaming)

## Future Endpoints

- `POST /v1/images/generations` - Image generation requests (Phase 2)

