"""Application configuration using pydantic-settings."""

from typing import Optional

from pydantic import Field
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
        default=120,
        description="Engine startup timeout (seconds)",
    )
    health_check_timeout: int = Field(
        default=5,
        description="Engine health check timeout (seconds)",
    )
    idle_timeout: Optional[int] = Field(
        default=None,
        description="Engine idle timeout before shutdown (seconds, None = disabled)",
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
        env_file=".env.local",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    api: APISettings = Field(default_factory=APISettings)
    engine: EngineSettings = Field(default_factory=EngineSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)

    # Model registry placeholder (will be populated in later phases)
    # Example structure:
    # model_registry: dict[str, EngineSpec] = Field(default_factory=dict)


# Global settings instance
settings = Settings()

