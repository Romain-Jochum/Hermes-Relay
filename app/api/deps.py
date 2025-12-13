"""FastAPI dependencies."""

import logging
from typing import AsyncGenerator

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.persistence.db import get_db_session
from app.persistence.repositories import APIKeyRepository

logger = logging.getLogger(__name__)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency for database session."""
    async for session in get_db_session():
        yield session


def extract_api_key(authorization: str) -> str | None:
    """
    Extract API key from authorization header.

    Supports both:
    - Bearer token: "Bearer <key>"
    - Direct API key: "<key>"

    Returns the extracted key or None if invalid format.
    """
    if not authorization:
        return None

    if authorization.startswith("Bearer "):
        return authorization[7:].strip()
    return authorization.strip()


async def verify_api_key_internal(
    api_key: str,
    db: AsyncSession,
) -> bool:
    """
    Verify API key against database or environment variable.

    Returns True if key is valid, False otherwise.
    """
    if not api_key:
        return False

    # Check database first
    try:
        api_key_obj = await APIKeyRepository.get_by_key(db, api_key)
        if api_key_obj:
            logger.debug(f"API key authenticated from database: {api_key_obj.name}")
            return True
    except Exception as e:
        logger.warning(f"Error checking API key in database: {e}")

    # Fallback to environment variable
    if settings.api.api_key and api_key == settings.api.api_key:
        logger.debug("API key authenticated from environment variable")
        return True

    return False


async def verify_api_key(
    authorization: str = Header(..., description="Bearer token or API key"),
    db: AsyncSession = Depends(get_db),
) -> str:
    """
    Verify API key from header.

    Supports both:
    - Bearer token: "Bearer <key>"
    - Direct API key: "<key>"

    Checks database first, falls back to HERMES_API_KEY env var.
    """
    api_key = extract_api_key(authorization)

    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid API key",
        )

    is_valid = await verify_api_key_internal(api_key, db)
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return api_key


async def optional_api_key(
    authorization: str | None = Header(None, description="Optional Bearer token or API key"),
    db: AsyncSession = Depends(get_db),
) -> str | None:
    """Optional API key verification (for public endpoints like /health)."""
    if not authorization:
        return None

    try:
        api_key = extract_api_key(authorization)
        if not api_key:
            return None

        is_valid = await verify_api_key_internal(api_key, db)
        return api_key if is_valid else None
    except Exception as e:
        logger.warning(f"Error in optional API key check: {e}")
        return None

