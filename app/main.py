"""FastAPI application entrypoint."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import deps
from app.api.routes import router
from app.config import settings
from app.logging import setup_logging
from app.persistence.db import close_db, init_db

# Setup logging first
setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown events."""

    # Startup
    logger.info("Starting Hermes Relay API...")
    
    # Retry database connection (PostgreSQL might not be ready immediately)
    max_retries = 5
    retry_delay = 5
    for attempt in range(max_retries):
        try:
            await init_db()
            logger.info("Database initialized successfully")
            break
        except Exception as e:
            if attempt < max_retries - 1:
                logger.warning(
                    f"Database initialization failed (attempt {attempt + 1}/{max_retries}): {e}. Retrying in {retry_delay}s..."
                )
                await asyncio.sleep(retry_delay)
            else:
                logger.error(f"Failed to initialize database after {max_retries} attempts: {e}")
                # Don't raise - allow app to start even if DB init fails
                # Health endpoint will show degraded status

    logger.info(f"API server starting on {settings.api.host}:{settings.api.port}")

    yield

    # Shutdown
    logger.info("Shutting down Hermes Relay API...")
    try:
        await close_db()
    except Exception as e:
        logger.error(f"Error closing database: {e}")
    logger.info("API server shutdown complete")


# Create FastAPI app
app = FastAPI(
    title="Hermes Relay",
    description="AI Engine Router - Unified OpenAI-style API for LLM and image generation models",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.api.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request logging middleware
@app.middleware("http")
async def request_logging_middleware(request, call_next):
    """Log HTTP requests with request ID."""
    import uuid

    request_id = str(uuid.uuid4())
    request.state.request_id = request_id

    # Add request ID to logging context
    extra = {"request_id": request_id}

    logger.info(
        f"{request.method} {request.url.path}",
        extra=extra,
    )

    response = await call_next(request)

    logger.info(
        f"{request.method} {request.url.path} - {response.status_code}",
        extra=extra,
    )

    # Add request ID to response header
    response.headers["X-Request-ID"] = request_id

    return response


# Register routes
app.include_router(router, tags=["system"])

# Future routes will be registered here:
# app.include_router(chat_router, prefix="/v1", tags=["chat"])
# app.include_router(image_router, prefix="/v1", tags=["images"])


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "Hermes Relay",
        "version": "0.1.0",
        "status": "running",
        "docs": "/docs",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.api.host,
        port=settings.api.port,
        reload=True,
    )

