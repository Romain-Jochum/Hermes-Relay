# Persistence Layer

This folder contains the database layer for PostgreSQL, including SQLAlchemy models and repository functions.

## Responsibilities

- **Database Connection**: SQLAlchemy async engine and session management
- **Data Models**: SQLAlchemy ORM models for database tables
- **Repository Pattern**: Data access functions for CRUD operations
- **Connection Pooling**: Efficient database connection management

## Structure

- `db.py` - Database engine, session factory, and connection management
- `models.py` - SQLAlchemy ORM models (APIKey, ModelPreset, EngineEvent, SystemMetric)
- `repositories.py` - Repository classes for database operations

## Database Models

### APIKey
- Stores API keys for authentication (hashed using SHA-256)
- Fields: `id`, `key_hash`, `name`, `is_active`, `created_at`, `updated_at`

### ModelPreset
- Parameter templates for model configurations
- Fields: `id`, `name`, `model_name`, `parameters` (JSON), `description`, timestamps

### EngineEvent
- Engine lifecycle events for monitoring and debugging
- Fields: `id`, `engine_id`, `event_type`, `message`, `event_metadata`, `created_at`

### SystemMetric
- Aggregated system metrics for admin dashboard
- Fields: `id`, `metric_name`, `model_name`, `value`, `timestamp`

## How It Works

1. **Connection Management**:
   - Async SQLAlchemy engine with connection pooling
   - Sessions are created per-request via FastAPI dependencies
   - Automatic commit/rollback on success/failure

2. **Repository Pattern**:
   - Each entity has a repository class with static methods
   - Methods handle database queries and return domain objects
   - Separation of concerns: repositories handle DB, business logic stays in services

3. **Session Lifecycle**:
   - Sessions are created at request start
   - Committed on success, rolled back on exception
   - Closed automatically after request completes

## Integration

- Used by `app/api/deps.py` for database session injection
- Called by `app/api/routes.py` for data operations
- Used by `app/cli/main.py` for admin operations
- Used by `app/engines/manager.py` for logging engine lifecycle events

## Design Principles

- **Async First**: All database operations are async for non-blocking I/O
- **Connection Pooling**: Efficient reuse of database connections
- **Error Handling**: Graceful degradation if database is unavailable
- **Privacy Focused**: Only operational/admin data stored — no customer request payloads

## Database Health

The database connection is checked on startup and via the `/health` endpoint. The application can run in degraded mode if the database is unavailable (core routing logic doesn't require DB).

