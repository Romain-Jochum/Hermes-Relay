"""Abstract base classes for model engines."""

from abc import ABC, abstractmethod
from typing import AsyncIterator

from app.models.schemas_chat import ChatCompletionRequest, ChatCompletionResponse


class Engine(ABC):
    """Base interface for all model engines."""

    @abstractmethod
    async def start(self) -> None:
        """Start the engine subprocess."""
        pass

    @abstractmethod
    async def stop(self) -> None:
        """Stop the engine subprocess."""
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """Check if the engine is healthy and ready to serve requests."""
        pass

    @property
    @abstractmethod
    def is_running(self) -> bool:
        """Check if the engine process is currently running."""
        pass

    @property
    @abstractmethod
    def engine_id(self) -> str:
        """Get the unique engine identifier."""
        pass


class ChatEngine(Engine):
    """Specialized engine interface for chat models."""

    @abstractmethod
    async def generate(
        self, request: ChatCompletionRequest
    ) -> ChatCompletionResponse:
        """
        Generate a chat completion response.

        Args:
            request: The chat completion request

        Returns:
            Chat completion response in OpenAI-compatible format
        """
        pass

    async def generate_stream(
        self, request: ChatCompletionRequest
    ) -> AsyncIterator[str]:
        """
        Generate a streaming chat completion response.

        Args:
            request: The chat completion request

        Yields:
            Server-Sent Events (SSE) formatted strings (OpenAI-compatible)
        """
        # Default implementation: non-streaming engines can raise NotImplementedError
        raise NotImplementedError("Streaming not supported by this engine")

