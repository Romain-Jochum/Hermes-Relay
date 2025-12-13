"""API route handlers."""

import logging
import time
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, optional_api_key, verify_api_key
from app.config import settings
from app.models.schemas_models import ModelInfo, ModelsListResponse
from app.persistence.db import check_db_health

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/health")
async def health_check(
    api_key: str | None = Depends(optional_api_key),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Health check endpoint.

    Returns system status including database connectivity.
    No authentication required, but API key is optional.
    """
    db_healthy = await check_db_health()

    status_info = {
        "status": "healthy" if db_healthy else "degraded",
        "database": "connected" if db_healthy else "disconnected",
        "timestamp": datetime.utcnow().isoformat(),
    }

    if api_key:
        status_info["authenticated"] = True

    if not db_healthy:
        logger.warning("Health check failed: database disconnected")
        return status_info

    return status_info


# Separate router for /v1 endpoints (OpenAI-compatible)
v1_router = APIRouter()


@v1_router.get("/models", response_model=ModelsListResponse)
async def list_models(
    api_key: str = Depends(verify_api_key),
) -> ModelsListResponse:
    """
    List available models (OpenAI-compatible endpoint).

    Returns a list of all available models from the model registry.
    This endpoint is required for OpenWebUI and other OpenAI-compatible clients.
    
    Endpoint: GET /v1/models
    """
    # Get current timestamp for model creation time (using a fixed timestamp for consistency)
    # In a real scenario, you might want to track when each model was added
    current_timestamp = int(time.time())
    
    # Build list of models from registry
    models = []
    for model_name, spec in settings.model_registry.items():
        models.append(
            ModelInfo(
                id=model_name,
                object="model",
                created=current_timestamp,  # Could be made configurable per model in the future
                owned_by="hermes-relay",
            )
        )
    
    logger.debug(f"Listed {len(models)} models: {[m.id for m in models]}")
    
    return ModelsListResponse(
        object="list",
        data=models,
    )

