"""Repository functions for database operations."""

import hashlib
import logging
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.persistence.models import APIKey, EngineEvent, ModelPreset, SystemMetric

logger = logging.getLogger(__name__)


def hash_api_key(key: str) -> str:
    """Hash an API key using SHA-256."""
    return hashlib.sha256(key.encode()).hexdigest()


class APIKeyRepository:
    """Repository for API key operations."""

    @staticmethod
    async def get_by_key(session: AsyncSession, key: str) -> Optional[APIKey]:
        """Get API key by hashed key."""
        key_hash = hash_api_key(key)
        result = await session.execute(
            select(APIKey).where(APIKey.key_hash == key_hash, APIKey.is_active == True)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def create(session: AsyncSession, key: str, name: str) -> APIKey:
        """Create a new API key."""
        key_hash = hash_api_key(key)
        api_key = APIKey(key_hash=key_hash, name=name, is_active=True)
        session.add(api_key)
        await session.flush()
        logger.info(f"Created API key: {name}")
        return api_key

    @staticmethod
    async def list_active(session: AsyncSession) -> list[APIKey]:
        """List all active API keys."""
        result = await session.execute(select(APIKey).where(APIKey.is_active == True))
        return list(result.scalars().all())

    @staticmethod
    async def deactivate(session: AsyncSession, key_id: str) -> bool:
        """Deactivate an API key."""
        result = await session.execute(
            select(APIKey).where(APIKey.id == key_id)
        )
        api_key = result.scalar_one_or_none()
        if api_key:
            api_key.is_active = False
            await session.flush()
            logger.info(f"Deactivated API key: {api_key.name}")
            return True
        return False


class PresetRepository:
    """Repository for model preset operations."""

    @staticmethod
    async def get_by_name_and_model(
        session: AsyncSession, name: str, model_name: str
    ) -> Optional[ModelPreset]:
        """Get preset by name and model."""
        result = await session.execute(
            select(ModelPreset).where(
                ModelPreset.name == name, ModelPreset.model_name == model_name
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def create(
        session: AsyncSession,
        name: str,
        model_name: str,
        parameters: dict,
        description: Optional[str] = None,
    ) -> ModelPreset:
        """Create a new preset."""
        preset = ModelPreset(
            name=name,
            model_name=model_name,
            parameters=parameters,
            description=description,
        )
        session.add(preset)
        await session.flush()
        logger.info(f"Created preset: {name} for model {model_name}")
        return preset

    @staticmethod
    async def list_by_model(
        session: AsyncSession, model_name: str
    ) -> list[ModelPreset]:
        """List all presets for a model."""
        result = await session.execute(
            select(ModelPreset).where(ModelPreset.model_name == model_name)
        )
        return list(result.scalars().all())

    @staticmethod
    async def list_all(session: AsyncSession) -> list[ModelPreset]:
        """List all presets."""
        result = await session.execute(select(ModelPreset))
        return list(result.scalars().all())

    @staticmethod
    async def update(
        session: AsyncSession,
        preset_id: str,
        parameters: Optional[dict] = None,
        description: Optional[str] = None,
    ) -> Optional[ModelPreset]:
        """Update a preset."""
        result = await session.execute(
            select(ModelPreset).where(ModelPreset.id == preset_id)
        )
        preset = result.scalar_one_or_none()
        if preset:
            if parameters is not None:
                preset.parameters = parameters
            if description is not None:
                preset.description = description
            await session.flush()
            logger.info(f"Updated preset: {preset.name}")
            return preset
        return None

    @staticmethod
    async def delete(session: AsyncSession, preset_id: str) -> bool:
        """Delete a preset."""
        result = await session.execute(
            select(ModelPreset).where(ModelPreset.id == preset_id)
        )
        preset = result.scalar_one_or_none()
        if preset:
            await session.delete(preset)
            await session.flush()
            logger.info(f"Deleted preset: {preset.name}")
            return True
        return False


class EngineEventRepository:
    """Repository for engine event logging."""

    @staticmethod
    async def create(
        session: AsyncSession,
        engine_id: str,
        event_type: str,
        message: Optional[str] = None,
        event_metadata: Optional[dict] = None,
    ) -> EngineEvent:
        """Create an engine event."""
        event = EngineEvent(
            engine_id=engine_id,
            event_type=event_type,
            message=message,
            event_metadata=event_metadata,
        )
        session.add(event)
        await session.flush()
        return event


class SystemMetricRepository:
    """Repository for system metrics."""

    @staticmethod
    async def create(
        session: AsyncSession,
        metric_name: str,
        value: float,
        model_name: Optional[str] = None,
    ) -> SystemMetric:
        """Create a system metric."""
        metric = SystemMetric(
            metric_name=metric_name,
            value=value,
            model_name=model_name,
        )
        session.add(metric)
        await session.flush()
        return metric

