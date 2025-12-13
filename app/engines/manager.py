"""GPU Slot Manager and Engine Registry."""

import asyncio
import logging
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.engines.base import Engine
from app.persistence.db import get_db_session
from app.persistence.repositories import EngineEventRepository

logger = logging.getLogger(__name__)


class EngineRegistry:
    """Registry for managing engine instances."""

    def __init__(self):
        """Initialize the engine registry."""
        self._engines: dict[str, Engine] = {}

    def register(self, engine: Engine) -> None:
        """
        Register an engine instance.

        Args:
            engine: Engine instance to register
        """
        self._engines[engine.engine_id] = engine
        logger.info(f"Registered engine: {engine.engine_id}")

    def get(self, engine_id: str) -> Optional[Engine]:
        """
        Get an engine by ID.

        Args:
            engine_id: Engine identifier

        Returns:
            Engine instance or None if not found
        """
        return self._engines.get(engine_id)

    def list_engines(self) -> list[str]:
        """
        List all registered engine IDs.

        Returns:
            List of engine IDs
        """
        return list(self._engines.keys())

    async def stop_all(self) -> None:
        """Stop all registered engines."""
        logger.info("Stopping all engines...")
        for engine in self._engines.values():
            try:
                await engine.stop()
            except Exception as e:
                logger.error(f"Error stopping engine {engine.engine_id}: {e}")


class GPUSlotManager:
    """Manages GPU slot allocation to ensure only one engine runs at a time."""

    def __init__(self, registry: EngineRegistry):
        """
        Initialize the GPU Slot Manager.

        Args:
            registry: Engine registry instance
        """
        self._registry = registry
        self._active_engine: Optional[Engine] = None
        self._lock = asyncio.Lock()

    async def ensure_active(self, engine_id: str) -> Engine:
        """
        Ensure the specified engine is active, starting it if necessary.

        If a different engine is currently active, it will be stopped first.

        Args:
            engine_id: Engine identifier to activate

        Returns:
            Active engine instance

        Raises:
            ValueError: If engine_id is not registered
            RuntimeError: If engine fails to start
        """
        async with self._lock:
            # Get engine from registry
            engine = self._registry.get(engine_id)
            if not engine:
                raise ValueError(f"Engine {engine_id} not found in registry")

            # If already active, return it
            if self._active_engine is engine and engine.is_running:
                logger.debug(f"Engine {engine_id} is already active")
                return engine

            # Stop current engine if different
            if self._active_engine is not None and self._active_engine is not engine:
                logger.info(
                    f"Stopping current engine {self._active_engine.engine_id} "
                    f"to activate {engine_id}"
                )
                try:
                    await self._stop_engine(self._active_engine)
                except Exception as e:
                    logger.error(
                        f"Error stopping engine {self._active_engine.engine_id}: {e}"
                    )
                    # Continue anyway - try to start new engine

            # Start requested engine
            logger.info(f"Starting engine {engine_id}")
            try:
                await engine.start()
                await self._log_engine_event(engine_id, "start", "Engine started successfully")
                self._active_engine = engine
                logger.info(f"Engine {engine_id} is now active")
                return engine
            except Exception as e:
                logger.error(f"Failed to start engine {engine_id}: {e}")
                await self._log_engine_event(
                    engine_id, "error", f"Failed to start: {e}", {"error": str(e)}
                )
                raise RuntimeError(f"Failed to start engine {engine_id}: {e}") from e

    async def stop_active(self) -> None:
        """Stop the currently active engine if any."""
        async with self._lock:
            if self._active_engine is not None:
                await self._stop_engine(self._active_engine)
                self._active_engine = None

    async def _stop_engine(self, engine: Engine) -> None:
        """
        Stop an engine and log the event.

        Args:
            engine: Engine to stop
        """
        try:
            await engine.stop()
            await self._log_engine_event(
                engine.engine_id, "stop", "Engine stopped successfully"
            )
        except Exception as e:
            logger.error(f"Error stopping engine {engine.engine_id}: {e}")
            await self._log_engine_event(
                engine.engine_id,
                "error",
                f"Error during stop: {e}",
                {"error": str(e)},
            )
            raise

    async def _log_engine_event(
        self,
        engine_id: str,
        event_type: str,
        message: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> None:
        """
        Log an engine event to the database.

        Args:
            engine_id: Engine identifier
            event_type: Event type (start, stop, error, health_check)
            message: Optional event message
            metadata: Optional event metadata
        """
        try:
            async for session in get_db_session():
                try:
                    await EngineEventRepository.create(
                        session,
                        engine_id=engine_id,
                        event_type=event_type,
                        message=message,
                        event_metadata=metadata,
                    )
                    await session.commit()
                except Exception as e:
                    logger.warning(f"Failed to log engine event to database: {e}")
                    await session.rollback()
                break
        except Exception as e:
            # Database might not be available - log to application logs only
            logger.debug(f"Could not log engine event to database: {e}")

    @property
    def active_engine(self) -> Optional[Engine]:
        """Get the currently active engine."""
        return self._active_engine

