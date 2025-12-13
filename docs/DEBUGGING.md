# Debugging & Development Guide

This guide provides quick-reference debugging techniques and development helpers for Hermes Relay. For comprehensive testing procedures, see the [README.md](../README.md#testing) testing section.

## Quick Reference

### Container & Process Inspection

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

### Log Analysis Patterns

```bash
# Filter for engine-related logs
docker compose -f docker/docker-compose.yml logs api | grep -i engine

# Filter for vLLM startup
docker compose -f docker/docker-compose.yml logs api | grep -i "vllm\|starting\|registered"

# Filter for errors only
docker compose -f docker/docker-compose.yml logs api | grep -i error

# Filter for specific request (use request ID)
docker compose -f docker/docker-compose.yml logs api | grep "request_id=<id>"

# Last 100 lines with errors
docker compose -f docker/docker-compose.yml logs api --tail 100 | grep -i error
```

### Database Debugging Queries

Connect to PostgreSQL:
```bash
psql postgresql://postgres:postgres@localhost:5432/hermes
```

**Engine Events** (recent activity):
```sql
SELECT engine_id, event_type, message, created_at 
FROM engine_events 
ORDER BY created_at DESC 
LIMIT 20;
```

**Engine Events** (error events only):
```sql
SELECT engine_id, event_type, message, event_metadata, created_at 
FROM engine_events 
WHERE event_type = 'error' 
ORDER BY created_at DESC;
```

**System Metrics** (recent requests):
```sql
SELECT metric_name, model_name, value, timestamp 
FROM system_metrics 
ORDER BY timestamp DESC 
LIMIT 50;
```

**System Metrics** (latency analysis):
```sql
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
```

**API Keys**:
```sql
SELECT id, name, is_active, created_at, updated_at 
FROM api_keys;
```

**Model Presets**:
```sql
SELECT name, model_name, parameters, description 
FROM model_presets;
```

**Preset for specific model**:
```sql
SELECT name, parameters, description 
FROM model_presets 
WHERE model_name = 'ministral-3-8b';
```

### API Endpoint Testing

**Health Check** (no auth required):
```bash
curl http://localhost:4000/health
```

**List Models**:
```bash
curl -H "Authorization: Bearer YOUR_API_KEY" \
  http://localhost:4000/v1/models
```

**Chat Completion** (with verbose output for debugging):
```bash
curl -v -X POST http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "ministral-3-8b",
    "messages": [{"role": "user", "content": "Test"}],
    "max_tokens": 50
  }'
```

**Streaming Response** (test SSE):
```bash
curl -N -X POST http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "ministral-3-8b",
    "messages": [{"role": "user", "content": "Count to 10"}],
    "stream": true,
    "max_tokens": 100
  }'
```

### Engine Lifecycle Debugging

**Check if engine is running**:
```bash
# Check vLLM process
docker exec hermes-api ps aux | grep vllm

# Check engine events in DB
psql postgresql://postgres:postgres@localhost:5432/hermes -c \
  "SELECT engine_id, event_type, created_at FROM engine_events ORDER BY created_at DESC LIMIT 5;"
```

**Force engine stop** (if stuck):
```bash
# Find vLLM process
docker exec hermes-api ps aux | grep vllm

# Kill specific process (replace PID)
docker exec hermes-api kill -9 <PID>

# Or restart the API container
docker compose -f docker/docker-compose.yml restart api
```

**Test engine startup**:
```bash
# Make a request and watch logs
curl -X POST http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "ministral-3-8b", "messages": [{"role": "user", "content": "Test"}], "max_tokens": 10}' &

# Watch logs in another terminal
docker compose -f docker/docker-compose.yml logs -f api | grep -i "engine\|vllm"
```

### Configuration Verification

**Verify environment variables are loaded**:
```bash
# Check API container environment
docker exec hermes-api env | grep -E "ENGINE_|API_|DATABASE_|LOG_"
```

**Verify model registry**:
```bash
# Check config.py for registered models
grep -A 10 "model_registry" app/config.py
```

**Verify port configuration**:
```bash
# Check if ports are in use
lsof -i :4000  # API port
lsof -i :8000  # vLLM base port
lsof -i :5432  # PostgreSQL port
```

### Network & Connectivity

**Test internal connectivity**:
```bash
# From inside API container
docker exec hermes-api curl http://127.0.0.1:8000/v1/models

# Check if vLLM server is responding
docker exec hermes-api curl http://127.0.0.1:8000/health
```

**Test database connectivity**:
```bash
# From API container
docker exec hermes-api python -c "
import asyncio
from app.persistence.db import check_db_health
print(asyncio.run(check_db_health()))
"
```

### Performance Debugging

**Monitor request latency**:
```bash
# Make requests and check metrics
time curl -X POST http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "ministral-3-8b", "messages": [{"role": "user", "content": "Test"}], "max_tokens": 50}'

# Check latency in DB
psql postgresql://postgres:postgres@localhost:5432/hermes -c \
  "SELECT AVG(value) as avg_latency_ms FROM system_metrics WHERE metric_name = 'request_latency_ms';"
```

**GPU Memory Usage**:
```bash
# Continuous monitoring
watch -n 1 nvidia-smi

# Single snapshot
nvidia-smi --query-gpu=memory.used,memory.total --format=csv
```

### Common Development Workflows

#### Testing Engine Changes

1. **Make code changes** to engine files
2. **Restart API container**:
   ```bash
   docker compose -f docker/docker-compose.yml restart api
   ```
3. **Watch startup logs**:
   ```bash
   docker compose -f docker/docker-compose.yml logs -f api
   ```
4. **Make test request**:
   ```bash
   curl -X POST http://localhost:4000/v1/chat/completions \
     -H "Authorization: Bearer YOUR_API_KEY" \
     -H "Content-Type: application/json" \
     -d '{"model": "ministral-3-8b", "messages": [{"role": "user", "content": "Test"}], "max_tokens": 10}'
   ```

#### Testing Database Schema Changes

1. **Update SQLAlchemy models** in `app/persistence/models.py`
2. **Drop and recreate database** (development only):
   ```bash
   docker compose -f docker/docker-compose.yml down -v
   docker compose -f docker/docker-compose.yml up -d postgres
   # Wait for postgres to be ready
   docker compose -f docker/docker-compose.yml up -d api
   ```
3. **Verify schema**:
   ```bash
   psql postgresql://postgres:postgres@localhost:5432/hermes -c "\d"
   ```

#### Testing API Route Changes

1. **Update route handlers** in `app/api/routes*.py`
2. **Restart API**:
   ```bash
   docker compose -f docker/docker-compose.yml restart api
   ```
3. **Test endpoint**:
   ```bash
   curl -v http://localhost:4000/v1/models \
     -H "Authorization: Bearer YOUR_API_KEY"
   ```
4. **Check OpenAPI docs**: http://localhost:4000/docs

### Error Pattern Recognition

#### Engine Startup Timeout

**Symptoms**: Logs show "startup timeout", process may still be running

**Check**:
```bash
# Check if process is actually running
docker exec hermes-api ps aux | grep vllm

# Check vLLM logs for actual error
docker compose -f docker/docker-compose.yml logs api | grep -A 20 "vLLM"
```

**Solutions**:
- Increase `ENGINE_STARTUP_TIMEOUT` in `.env`
- Check GPU memory: `nvidia-smi`
- Verify model path is correct

#### Port Already in Use

**Symptoms**: Error about port binding, "Address already in use"

**Check**:
```bash
# Find process using port
lsof -i :8000
netstat -tulpn | grep 8000
```

**Solutions**:
- Kill the process: `kill -9 <PID>`
- Change port in `.env`: `ENGINE_VLLM_BASE_PORT=8001`
- Use per-model port: `ENGINE_VLLM_PORT_MINISTRAL_3_8B=8001`

#### Database Connection Issues

**Symptoms**: Health check shows "degraded", errors in logs

**Check**:
```bash
# Verify PostgreSQL is running
docker compose -f docker/docker-compose.yml ps postgres

# Test connection
psql postgresql://postgres:postgres@localhost:5432/hermes -c "SELECT 1;"
```

**Solutions**:
- Restart PostgreSQL: `docker compose -f docker/docker-compose.yml restart postgres`
- Check `DATABASE_URL` in `.env`
- Verify credentials match docker-compose.yml

### Development Tips

#### Enable Debug Logging

Set in `.env`:
```bash
LOG_LEVEL=DEBUG
```

This will show more detailed logs including:
- Health check attempts
- Engine state changes
- Request/response details

#### Use Python Debugger

Add breakpoint in code:
```python
import pdb; pdb.set_trace()
```

Or use `breakpoint()` (Python 3.7+).

**Note**: In Docker, you'll need to run without `-d` flag to see interactive output:
```bash
docker compose -f docker/docker-compose.yml up api
```

#### Test Without Docker

For faster iteration during development:

1. **Start PostgreSQL only**:
   ```bash
   docker compose -f docker/docker-compose.yml up -d postgres
   ```

2. **Run API locally**:
   ```bash
   uv sync
   uv run uvicorn app.main:app --reload
   ```

3. **Ensure vLLM is in PATH** or use Python module:
   ```bash
   which vllm
   # or
   python -m vllm --version
   ```

### Code Inspection

#### Check Engine Implementation

```bash
# View engine class
cat app/engines/vllm.py | head -100

# Check base classes
cat app/engines/base.py

# Check manager
cat app/engines/manager.py
```

#### Verify Routes

```bash
# List all registered routes
curl http://localhost:4000/docs
# Or check OpenAPI JSON
curl http://localhost:4000/openapi.json | jq '.paths | keys'
```

#### Check Configuration

```bash
# View current settings structure
python -c "
from app.config import settings
print('API Host:', settings.api.host)
print('API Port:', settings.api.port)
print('Models:', list(settings.model_registry.keys()))
"
```

### Useful One-Liners

**Quick health check**:
```bash
curl -s http://localhost:4000/health | jq
```

**List all engine events**:
```bash
psql postgresql://postgres:postgres@localhost:5432/hermes -c \
  "SELECT engine_id, event_type, created_at FROM engine_events ORDER BY created_at DESC LIMIT 10;"
```

**Check latest request metrics**:
```bash
psql postgresql://postgres:postgres@localhost:5432/hermes -c \
  "SELECT metric_name, model_name, value, timestamp FROM system_metrics ORDER BY timestamp DESC LIMIT 5;"
```

**Find all error events**:
```bash
psql postgresql://postgres:postgres@localhost:5432/hermes -c \
  "SELECT engine_id, message, event_metadata, created_at FROM engine_events WHERE event_type = 'error' ORDER BY created_at DESC;"
```

**Restart everything**:
```bash
docker compose -f docker/docker-compose.yml down && docker compose -f docker/docker-compose.yml up -d
```

### Integration Testing

**Test full request flow**:
```bash
# 1. Health check
curl http://localhost:4000/health

# 2. List models
curl -H "Authorization: Bearer YOUR_API_KEY" http://localhost:4000/v1/models

# 3. Make chat request
curl -X POST http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model": "ministral-3-8b", "messages": [{"role": "user", "content": "Hello"}], "max_tokens": 50}'

# 4. Verify engine event was logged
psql postgresql://postgres:postgres@localhost:5432/hermes -c \
  "SELECT engine_id, event_type FROM engine_events ORDER BY created_at DESC LIMIT 1;"

# 5. Verify metrics were logged
psql postgresql://postgres:postgres@localhost:5432/hermes -c \
  "SELECT metric_name, value FROM system_metrics ORDER BY timestamp DESC LIMIT 3;"
```

### Getting Help

If you encounter issues not covered here:

1. **Check logs first**: `docker compose -f docker/docker-compose.yml logs api --tail 200`
2. **Review README troubleshooting**: See [README.md Troubleshooting](../README.md#troubleshooting)
3. **Check database state**: Verify tables exist and data is correct
4. **Verify configuration**: Ensure all environment variables are set correctly
5. **Check system resources**: GPU memory, disk space, network connectivity

### Contributing Debug Information

When reporting issues, include:

- **Logs**: Last 100-200 lines from API logs
- **Engine events**: `SELECT * FROM engine_events ORDER BY created_at DESC LIMIT 20;`
- **System metrics**: Recent latency and error metrics
- **Configuration**: Relevant environment variables (sanitized)
- **GPU status**: `nvidia-smi` output
- **Container status**: `docker compose -f docker/docker-compose.yml ps`

