"""Chat completion API routes."""

import logging
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, verify_api_key
from app.config import settings
from app.engines import engine_registry
from app.engines.base import ChatEngine
from app.engines.manager import GPUSlotManager
from app.models.schemas_chat import ChatCompletionRequest, ChatCompletionResponse
from app.persistence.repositories import PresetRepository, SystemMetricRepository

logger = logging.getLogger(__name__)

router = APIRouter()


def get_gpu_slot_manager() -> GPUSlotManager:
    """Dependency to get GPU Slot Manager instance."""
    # Access the module directly to get the current value (not the imported reference)
    import app.engines
    if app.engines.gpu_slot_manager is None:
        raise RuntimeError("GPU Slot Manager not initialized")
    return app.engines.gpu_slot_manager


@router.post("/chat/completions")
async def chat_completions(
    request: ChatCompletionRequest,
    api_key: str = Depends(verify_api_key),
    db: AsyncSession = Depends(get_db),
    gpu_manager: GPUSlotManager = Depends(get_gpu_slot_manager),
):
    """
    Create a chat completion.

    OpenAI-compatible endpoint for chat completions.
    Supports both streaming (stream=True) and non-streaming responses.
    """
    request_start_time = time.time()

    try:
        # Resolve model to engine ID
        model_spec = settings.model_registry.get(request.model)
        if not model_spec:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Model '{request.model}' not found. Available models: {list(settings.model_registry.keys())}",
            )

        engine_id = model_spec.engine_id

        # Load preset if specified
        effective_params = {
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }

        if request.preset:
            preset = await PresetRepository.get_by_name_and_model(
                db, request.preset, request.model
            )
            if not preset:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Preset '{request.preset}' not found for model '{request.model}'",
                )
            # Merge preset parameters with request overrides
            preset_params = preset.parameters.copy()
            preset_params.update(effective_params)
            effective_params = preset_params
            logger.debug(f"Using preset '{request.preset}' with parameters: {effective_params}")

        # Get engine from registry (access module directly)
        import app.engines
        if app.engines.engine_registry is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Engine registry not initialized",
            )
        engine = app.engines.engine_registry.get(engine_id)
        if not engine:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Engine '{engine_id}' not available",
            )

        # Ensure engine is active (this may take time on first request)
        engine_ready_time = time.time()
        try:
            logger.info(f"Ensuring engine {engine_id} is active for model {request.model}...")
            active_engine = await gpu_manager.ensure_active(engine_id)
            engine_ready_duration = time.time() - engine_ready_time
            
            if engine_ready_duration > 5:
                logger.info(
                    f"Engine activation took {engine_ready_duration:.1f}s "
                    f"(model={request.model})"
                )
            
            # Verify engine is actually running before proceeding
            if not active_engine.is_running:
                raise RuntimeError(f"Engine {engine_id} reported as not running after activation")
                
            logger.debug(f"Engine {engine_id} is ready and running")
            
        except RuntimeError as e:
            error_msg = str(e)
            logger.error(
                f"Failed to start engine {engine_id}: {error_msg}",
                exc_info=True
            )
            # Provide helpful error message for timeout
            if "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
                detail = (
                    f"Engine startup timed out: {error_msg}. "
                    f"This is normal for the first request as the model needs to load. "
                    f"Please try again - subsequent requests will be much faster."
                )
            else:
                detail = f"Failed to start engine: {error_msg}"
            
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=detail,
            )
        except Exception as e:
            logger.error(
                f"Unexpected error activating engine {engine_id}: {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Unexpected error activating engine: {e}",
            )
        
        # Start timing inference separately (exclude engine startup)
        inference_start_time = time.time()

        if not isinstance(active_engine, ChatEngine):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Engine '{engine_id}' is not a chat engine",
            )

        # Create request with merged parameters
        merged_request = ChatCompletionRequest(
            model=request.model,
            messages=request.messages,
            temperature=effective_params.get("temperature", request.temperature),
            max_tokens=effective_params.get("max_tokens", request.max_tokens),
            stream=request.stream,
            preset=request.preset,
        )

        # Handle streaming vs non-streaming
        if request.stream:
            # Streaming response
            async def stream_generator():
                try:
                    async for chunk in active_engine.generate_stream(merged_request):
                        yield chunk
                except Exception as e:
                    logger.error(f"Error in streaming: {e}", exc_info=True)
                    # Send error chunk
                    import json
                    error_chunk = {
                        "error": {
                            "message": str(e),
                            "type": "stream_error",
                        }
                    }
                    yield f"data: {json.dumps(error_chunk)}\n\n"
                    yield "data: [DONE]\n\n"

            return StreamingResponse(
                stream_generator(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",  # Disable nginx buffering
                },
            )
        else:
            # Non-streaming response
            try:
                response = await active_engine.generate(merged_request)
            except Exception as e:
                logger.error(f"Error generating completion: {e}", exc_info=True)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Error generating completion: {e}",
                )

            # Log metrics (optional, non-blocking)
            inference_duration = time.time() - inference_start_time
            total_duration = time.time() - request_start_time
            latency_ms = total_duration * 1000
            try:
                await SystemMetricRepository.create(
                    db,
                    metric_name="request_latency_ms",
                    value=latency_ms,
                    model_name=request.model,
                )
                await SystemMetricRepository.create(
                    db,
                    metric_name="request_count",
                    value=1.0,
                    model_name=request.model,
                )
                if response.usage:
                    await SystemMetricRepository.create(
                        db,
                        metric_name="total_tokens",
                        value=float(response.usage.total_tokens),
                        model_name=request.model,
                    )
                await db.commit()
            except Exception as e:
                logger.debug(f"Failed to log metrics: {e}")
                await db.rollback()

            logger.info(
                f"Chat completion completed in {latency_ms:.2f}ms "
                f"(inference: {inference_duration*1000:.2f}ms, "
                f"model={request.model}, tokens={response.usage.total_tokens if response.usage else 'N/A'})"
            )

            return response

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in chat completion: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal server error: {e}",
        )

