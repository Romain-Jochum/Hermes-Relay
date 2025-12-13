# CLI Layer

This folder contains command-line utilities for admin tasks and system management.

## Responsibilities

- **Admin Operations**: API key management, preset management, health checks
- **System Diagnostics**: Database health checks, engine status
- **Development Tools**: Utilities for testing and debugging

## Structure

- `main.py` - Typer-based CLI application with all commands

## Available Commands

### Health & Status
- `health-check` - Check API server health endpoint
- `db-health` - Check database connectivity

### API Key Management
- `create-api-key <name>` - Create a new API key
- `list-api-keys` - List all active API keys

### Preset Management
- `create-preset <name> --model-name <model> --parameters-json <json>` - Create a model preset
- `list-presets [--model-name <model>]` - List presets (optionally filtered by model)

### Engine Management (Future)
- `list-engines` - List registered engines (placeholder for Phase 1)

## How It Works

1. **Typer Integration**: Uses Typer for type-safe CLI with automatic help generation
2. **Async Operations**: All database operations are async and run via `asyncio.run()`
3. **Error Handling**: Commands exit with appropriate status codes on failure
4. **User-Friendly**: Clear success/failure messages with emoji indicators

## Usage Examples

```bash
# Check API health
uv run app/cli/main.py health-check

# Create an API key
uv run app/cli/main.py create-api-key "my-key-name"

# Create a preset
uv run app/cli/main.py create-preset "default-chat" \
  --model-name "ministral-3-8b" \
  --parameters-json '{"temperature": 0.7, "max_tokens": 512}'

# List presets
uv run app/cli/main.py list-presets
```

## Integration

- Uses `app/persistence/` for all database operations
- Reads configuration from `app/config.py`
- Can call `app/api/` endpoints for health checks
- Independent of the main API server (can run while server is down)

## Design Principles

- **Self-Contained**: CLI can run independently of the API server
- **Type-Safe**: Typer provides type checking and validation
- **Clear Output**: User-friendly messages with visual indicators
- **Error Handling**: Graceful failures with helpful error messages

