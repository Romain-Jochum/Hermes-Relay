"""Model engines and GPU management."""

from app.engines.manager import EngineRegistry, GPUSlotManager

# Global engine registry and GPU slot manager (initialized in app.main)
engine_registry: EngineRegistry | None = None
gpu_slot_manager: GPUSlotManager | None = None

__all__ = ["EngineRegistry", "GPUSlotManager", "engine_registry", "gpu_slot_manager"]
