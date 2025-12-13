"""SQLAlchemy database models."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base model with common fields."""

    pass


class TimestampMixin:
    """Mixin for timestamp fields."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=datetime.utcnow,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )


class APIKey(Base, TimestampMixin):
    """API key model for authentication."""

    __tablename__ = "api_keys"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    key_hash: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
        comment="SHA-256 hash of the API key",
    )
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Human-readable name for the API key",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
        comment="Whether the API key is active",
    )

    def __repr__(self) -> str:
        return f"<APIKey(id={self.id}, name={self.name}, is_active={self.is_active})>"


class ModelPreset(Base, TimestampMixin):
    """Model preset for parameter templates."""

    __tablename__ = "model_presets"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Preset name (e.g., 'default-chat', 'photo-realistic-v1')",
    )
    model_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
        comment="Model name this preset applies to",
    )
    parameters: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        comment="Preset parameters as JSON (model-specific)",
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Optional description of the preset",
    )

    def __repr__(self) -> str:
        return f"<ModelPreset(id={self.id}, name={self.name}, model_name={self.model_name})>"


class EngineEvent(Base):
    """Engine lifecycle events for monitoring."""

    __tablename__ = "engine_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    engine_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
        comment="Engine identifier",
    )
    event_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        comment="Event type (start, stop, error, health_check)",
    )
    message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Optional event message",
    )
    event_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
        comment="Additional event metadata",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=datetime.utcnow,
        nullable=False,
        index=True,
    )

    def __repr__(self) -> str:
        return f"<EngineEvent(id={self.id}, engine_id={self.engine_id}, event_type={self.event_type})>"


class SystemMetric(Base):
    """Aggregated system metrics for admin dashboard."""

    __tablename__ = "system_metrics"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    metric_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
        comment="Metric name (e.g., 'request_count', 'avg_latency_ms')",
    )
    model_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        index=True,
        comment="Model name (if model-specific metric)",
    )
    value: Mapped[float] = mapped_column(
        nullable=False,
        comment="Metric value",
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=datetime.utcnow,
        nullable=False,
        index=True,
    )

    def __repr__(self) -> str:
        return f"<SystemMetric(id={self.id}, metric_name={self.metric_name}, value={self.value})>"

