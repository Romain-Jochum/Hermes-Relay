"""Model listing schemas (OpenAI-compatible)."""

from pydantic import BaseModel, Field


class ModelInfo(BaseModel):
    """Information about a single model."""

    id: str = Field(..., description="Model identifier")
    object: str = Field(default="model", description="Object type")
    created: int = Field(..., description="Unix timestamp when model was created")
    owned_by: str = Field(..., description="Organization that owns the model")


class ModelsListResponse(BaseModel):
    """Response for listing models (OpenAI-compatible)."""

    object: str = Field(default="list", description="Object type")
    data: list[ModelInfo] = Field(..., description="List of available models")

