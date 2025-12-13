"""API route handlers."""

import logging
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, optional_api_key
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

