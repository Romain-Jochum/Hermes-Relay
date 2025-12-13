"""Application configuration using pydantic-settings."""

import os
from dataclasses import dataclass
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """PostgreSQL database configuration."""

    model_config = SettingsConfigDict(env_prefix="DATABASE_")

    url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/hermes",
        description="PostgreSQL connection URL (asyncpg driver)",
    )
    pool_size: int = Field(default=10, description="Connection pool size")
    max_overflow: int = Field(default=20, description="Max overflow connections")
    pool_timeout: int = Field(default=30, description="Connection pool timeout (seconds)")
    echo: bool = Field(default=False, description="Echo SQL queries (for debugging)")


class APISettings(BaseSettings):
    """API server configuration."""

    model_config = SettingsConfigDict(env_prefix="API_")

    host: str = Field(default="0.0.0.0", description="API server host")
    port: int = Field(default=4000, description="API server port")
    api_key: Optional[str] = Field(
        default=None,
        alias="HERMES_API_KEY",
        description="Fallback API key if not in database",
    )
    cors_origins: list[str] = Field(
        default_factory=lambda: ["*"],
        description="CORS allowed origins",
    )


class EngineSettings(BaseSettings):
    """Engine and model configuration."""

    model_config = SettingsConfigDict(env_prefix="ENGINE_")

    model_dir: str = Field(
        default="./models",
        alias="MODEL_DIR",
        description="Base directory for model files",
    )
    startup_timeout: int = Field(
        default=300,
        description="Engine startup timeout (seconds) - increased for large models with torch.compile",
    )
    health_check_timeout: int = Field(
        default=5,
        description="Engine health check timeout (seconds)",
    )
    idle_timeout: Optional[int] = Field(
        default=None,
        description="Engine idle timeout before shutdown (seconds, None = disabled)",
    )

    @field_validator("idle_timeout", mode="before")
    @classmethod
    def parse_idle_timeout(cls, v):
        """Convert empty string to None for idle_timeout."""
        if v == "" or v is None:
            return None
        return int(v) if isinstance(v, str) else v
    vllm_base_port: int = Field(
        default=8000,
        description="Base port for vLLM servers",
    )
    vllm_host: str = Field(
        default="127.0.0.1",
        description="Host for vLLM servers",
    )
    vllm_max_model_len: int = Field(
        default=8192,
        description="Maximum model length for vLLM (reduces KV cache memory usage)",
    )
    vllm_gpu_memory_utilization: float = Field(
        default=0.9,
        description="GPU memory utilization ratio for vLLM (0.0-1.0)",
    )


class LoggingSettings(BaseSettings):
    """Logging configuration."""

    model_config = SettingsConfigDict(env_prefix="LOG_")

    level: str = Field(default="INFO", description="Log level (DEBUG, INFO, WARNING, ERROR)")
    format: str = Field(
        default="json",
        description="Log format (json or text)",
    )
    include_request_id: bool = Field(
        default=True,
        description="Include request ID in logs",
    )


class Settings(BaseSettings):
    """Main application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    api: APISettings = Field(default_factory=APISettings)
    engine: EngineSettings = Field(default_factory=EngineSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)

    # Model registry - maps model names to engine specifications
    model_registry: dict[str, "EngineSpec"] = Field(default_factory=dict)


@dataclass
class EngineSpec:
    """Engine specification for model registry."""

    engine_id: str
    engine_type: str  # "chat" or "image"
    model_path: str  # HuggingFace model ID or local path
    port_offset: int = 0  # Port offset from base port (used if port is None)
    port: Optional[int] = None  # Optional: explicit port (overrides base_port + offset)
    # vLLM-specific parameters (optional, uses defaults if not set)
    tokenizer_mode: Optional[str] = None  # e.g., "mistral", "auto"
    config_format: Optional[str] = None  # e.g., "mistral", "auto"
    load_format: Optional[str] = None  # e.g., "mistral", "auto"


# Global settings instance
settings = Settings()


def _get_model_port(model_name: str, default_port: Optional[int] = None) -> Optional[int]:
    """
    Get port for a model from environment variable.
    
    Looks for ENGINE_VLLM_PORT_<model_name> where dashes are replaced with underscores.
    Example: ENGINE_VLLM_PORT_ministral_3_8b=8000
    
    Args:
        model_name: Model name (e.g., "ministral-3-8b")
        default_port: Default port if env var not found
        
    Returns:
        Port number or None
    """
    env_key = f"ENGINE_VLLM_PORT_{model_name.replace('-', '_').upper()}"
    port_str = os.getenv(env_key)
    if port_str:
        try:
            return int(port_str)
        except ValueError:
            return default_port
    return default_port


# Initialize model registry
settings.model_registry = {
    "ministral-3-8b": EngineSpec(
        engine_id="vllm-ministral-3-8b",
        engine_type="chat",
        model_path="mistralai/Ministral-3-8B-Instruct-2512",
        port_offset=0,
        port=_get_model_port("ministral-3-8b"),  # Read from env var if set
        tokenizer_mode="mistral",
        config_format="mistral",
        load_format="mistral",
    ),
    "rnj-1-instruct": EngineSpec(
        engine_id="vllm-rnj-1-instruct",
        engine_type="chat",
        model_path="Doradus/RnJ-1-Instruct-FP8",
        port_offset=1,  # Use port 8001 (base 8000 + offset 1)
        port=_get_model_port("rnj-1-instruct"),  # Read from env var if set
        # Use auto for tokenizer/config/load format (vLLM will detect automatically)
        tokenizer_mode="auto",
        config_format="auto",
        load_format="auto",
    ),
}

