"""vLLM engine implementation for chat models."""

import asyncio
import json
import logging
import shutil
import subprocess
import time
from typing import AsyncIterator, Optional

import httpx

from app.config import settings
from app.engines.base import ChatEngine
from app.models.schemas_chat import ChatCompletionRequest, ChatCompletionResponse

logger = logging.getLogger(__name__)


class VLLMEngine(ChatEngine):
    """vLLM engine for chat models (supports Ministral, RnJ, and other vLLM-compatible models)."""

    def __init__(
        self,
        engine_id: str,
        model_path: str,
        port: int,
        host: str = "127.0.0.1",
        tokenizer_mode: str | None = None,
        config_format: str | None = None,
        load_format: str | None = None,
    ):
        """
        Initialize vLLM engine.

        Args:
            engine_id: Unique engine identifier
            model_path: HuggingFace model ID or local path
            port: Port for the vLLM server
            host: Host for the vLLM server
            tokenizer_mode: vLLM tokenizer mode (e.g., "mistral", "auto"). Defaults to "auto" if None.
            config_format: vLLM config format (e.g., "mistral", "auto"). Defaults to "auto" if None.
            load_format: vLLM load format (e.g., "mistral", "auto"). Defaults to "auto" if None.
        """
        self._engine_id = engine_id
        self._model_path = model_path
        self._port = port
        self._host = host
        self._tokenizer_mode = tokenizer_mode or "auto"
        self._config_format = config_format or "auto"
        self._load_format = load_format or "auto"
        self._process: Optional[subprocess.Popen] = None
        self._base_url = f"http://{host}:{port}"
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def engine_id(self) -> str:
        """Get the unique engine identifier."""
        return self._engine_id

    @property
    def is_running(self) -> bool:
        """Check if the engine process is currently running."""
        if self._process is None:
            return False
        return self._process.poll() is None

    async def start(self) -> None:
        """Start the vLLM server subprocess."""
        if self.is_running:
            logger.info(f"Engine {self.engine_id} is already running")
            return

        logger.info(f"Starting vLLM engine {self.engine_id} on {self._base_url}")

        # Check if vllm command is available
        # Try vllm command first, then python -m vllm
        vllm_cmd = shutil.which("vllm")
        if vllm_cmd:
            cmd = [vllm_cmd]
            logger.info(f"Found vllm command: {vllm_cmd}")
        else:
            # Use python -m vllm
            python_cmd = shutil.which("python3") or shutil.which("python")
            if not python_cmd:
                error_msg = "Neither 'vllm' command nor 'python' found in PATH"
                logger.error(error_msg)
                raise RuntimeError(error_msg)
            cmd = [python_cmd, "-m", "vllm"]
            logger.info(f"Using python -m vllm with: {python_cmd}")

        # Build vLLM serve command
        cmd.extend([
            "serve",
            self._model_path,
            "--tokenizer-mode",
            self._tokenizer_mode,
            "--config-format",
            self._config_format,
            "--load-format",
            self._load_format,
            "--port",
            str(self._port),
            "--host",
            self._host,
            "--max-model-len",
            str(settings.engine.vllm_max_model_len),
            "--gpu-memory-utilization",
            str(settings.engine.vllm_gpu_memory_utilization),
        ])

        logger.info(f"Executing vLLM command: {' '.join(cmd)}")
        logger.info(f"Model path: {self._model_path}")
        logger.info(f"Port: {self._port}, Host: {self._host}")

        # Start subprocess
        try:
            self._process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=None,  # Inherit environment (includes CUDA_VISIBLE_DEVICES)
            )
            logger.info(f"vLLM subprocess started with PID: {self._process.pid}")
        except Exception as e:
            logger.error(f"Failed to start vLLM subprocess: {e}", exc_info=True)
            raise

        # Wait for health check
        logger.info(f"Waiting for vLLM engine {self.engine_id} to be ready (timeout: {settings.engine.startup_timeout}s)...")
        start_time = time.time()
        timeout = settings.engine.startup_timeout
        check_interval = 5  # Log progress every 5 seconds
        last_log_time = start_time

        while time.time() - start_time < timeout:
            elapsed = time.time() - start_time
            
            # Log progress periodically
            if elapsed - (last_log_time - start_time) >= check_interval:
                logger.info(f"Still waiting for vLLM engine... ({elapsed:.1f}s elapsed)")
                last_log_time = time.time()
                
                # Log process status
                if self._process:
                    return_code = self._process.poll()
                    if return_code is not None:
                        logger.warning(f"vLLM process exited with code {return_code}")
                    else:
                        logger.debug(f"vLLM process still running (PID: {self._process.pid})")

            if not self.is_running:
                # Process died, check stderr
                if self._process:
                    try:
                        stdout, stderr = self._process.communicate(timeout=2)
                        if stdout:
                            logger.error(f"vLLM stdout: {stdout.decode(errors='ignore')}")
                        if stderr:
                            logger.error(f"vLLM stderr: {stderr.decode(errors='ignore')}")
                    except Exception as e:
                        logger.error(f"Error reading process output: {e}")
                raise RuntimeError(f"vLLM engine {self.engine_id} process terminated during startup")

            if await self.health_check():
                elapsed = time.time() - start_time
                logger.info(f"vLLM engine {self.engine_id} is ready after {elapsed:.1f} seconds")
                # Create HTTP client
                self._client = httpx.AsyncClient(
                    base_url=self._base_url,
                    timeout=httpx.Timeout(300.0),  # 5 minute timeout for inference
                )
                return

            await asyncio.sleep(2)

        # Timeout - get final output
        elapsed = time.time() - start_time
        logger.error(f"vLLM engine {self.engine_id} startup timeout after {elapsed:.1f} seconds")
        
        if self._process:
            # Check if process is still running - if so, it might just need more time
            return_code = self._process.poll()
            if return_code is None:
                logger.warning(
                    f"vLLM process still running after timeout (PID: {self._process.pid}). "
                    f"Model may still be initializing. Consider increasing ENGINE_STARTUP_TIMEOUT."
                )
            
            # Try to get output before killing
            try:
                stdout, stderr = self._process.communicate(timeout=2)
                if stdout:
                    # Show last 20 lines of stdout to see what vLLM was doing
                    stdout_lines = stdout.decode(errors='ignore').strip().split('\n')
                    logger.error(f"vLLM final stdout (last 20 lines):")
                    for line in stdout_lines[-20:]:
                        if line.strip():
                            logger.error(f"  {line}")
                if stderr:
                    # Show last 20 lines of stderr
                    stderr_lines = stderr.decode(errors='ignore').strip().split('\n')
                    logger.error(f"vLLM final stderr (last 20 lines):")
                    for line in stderr_lines[-20:]:
                        if line.strip():
                            logger.error(f"  {line}")
            except Exception as e:
                logger.debug(f"Error reading final output: {e}")
            
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
                logger.warning("Force killed vLLM process after timeout")
        
        raise TimeoutError(
            f"vLLM engine {self.engine_id} failed to start within {timeout} seconds. "
            f"Check logs above for vLLM startup errors."
        )

    async def stop(self) -> None:
        """Stop the vLLM server subprocess."""
        if not self.is_running:
            logger.info(f"Engine {self.engine_id} is not running")
            return

        logger.info(f"Stopping vLLM engine {self.engine_id}")

        # Close HTTP client
        if self._client:
            await self._client.aclose()
            self._client = None

        # Terminate process
        if self._process:
            try:
                self._process.terminate()
                # Wait for graceful shutdown
                try:
                    self._process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    logger.warning(f"Engine {self.engine_id} did not terminate gracefully, killing...")
                    self._process.kill()
                    self._process.wait()
            except Exception as e:
                logger.error(f"Error stopping engine {self.engine_id}: {e}")
            finally:
                self._process = None

        logger.info(f"vLLM engine {self.engine_id} stopped")

    async def health_check(self) -> bool:
        """Check if the vLLM server is healthy and ready."""
        if not self.is_running:
            return False

        try:
            # Try to connect to the health endpoint or models endpoint
            async with httpx.AsyncClient(timeout=settings.engine.health_check_timeout) as client:
                # Try /v1/models first (more reliable - vLLM OpenAI API endpoint)
                try:
                    response = await client.get(f"{self._base_url}/v1/models")
                    if response.status_code == 200:
                        logger.debug(f"Health check passed via /v1/models for {self.engine_id}")
                        return True
                except Exception as e:
                    logger.debug(f"Health check /v1/models failed: {e}")
                
                # Fallback to /health (vLLM might have this)
                try:
                    response = await client.get(f"{self._base_url}/health")
                    if response.status_code == 200:
                        logger.debug(f"Health check passed via /health for {self.engine_id}")
                        return True
                except Exception as e:
                    logger.debug(f"Health check /health failed: {e}")
                
                return False
        except Exception as e:
            logger.debug(f"Health check failed for {self.engine_id}: {e}")
            return False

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
        if not self.is_running:
            raise RuntimeError(f"Engine {self.engine_id} is not running")

        if not self._client:
            raise RuntimeError(f"Engine {self.engine_id} HTTP client not initialized")

        # Prepare request payload for vLLM
        payload = {
            "model": self._model_path,  # vLLM uses model path in request
            "messages": [{"role": msg.role, "content": msg.content} for msg in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }

        # Forward request to vLLM server
        try:
            response = await self._client.post(
                "/v1/chat/completions",
                json=payload,
            )
            response.raise_for_status()
            
            # Parse JSON response
            try:
                data = response.json()
            except Exception as e:
                logger.error(f"Failed to parse vLLM response as JSON: {e}")
                logger.error(f"Response status: {response.status_code}")
                logger.error(f"Response text (first 500 chars): {response.text[:500]}")
                raise RuntimeError(f"Invalid JSON response from vLLM: {e}")

            # Normalize response to our schema
            # vLLM returns OpenAI-compatible format, but we need to ensure it matches exactly
            from app.models.schemas_chat import ChatCompletionChoice, ChatMessage, TokenUsage

            choices = []
            for choice_data in data.get("choices", []):
                message_data = choice_data.get("message", {})
                choices.append(
                    ChatCompletionChoice(
                        index=choice_data.get("index", 0),
                        message=ChatMessage(
                            role=message_data.get("role", "assistant"),
                            content=message_data.get("content", ""),
                        ),
                        finish_reason=choice_data.get("finish_reason", "stop"),
                    )
                )

            usage_data = data.get("usage", {})
            usage = TokenUsage(
                prompt_tokens=usage_data.get("prompt_tokens", 0),
                completion_tokens=usage_data.get("completion_tokens", 0),
                total_tokens=usage_data.get("total_tokens", 0),
            )

            return ChatCompletionResponse(
                id=data.get("id", f"chatcmpl-{int(time.time())}"),
                object="chat.completion",
                created=data.get("created", int(time.time())),
                model=request.model,  # Use the requested model name
                choices=choices,
                usage=usage,
            )
        except httpx.HTTPStatusError as e:
            logger.error(f"vLLM server returned error: {e.response.status_code} - {e.response.text}")
            raise RuntimeError(f"vLLM server error: {e.response.status_code}")
        except httpx.RequestError as e:
            logger.error(f"Request to vLLM server failed: {e}")
            raise RuntimeError(f"Failed to communicate with vLLM server: {e}")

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
        if not self.is_running:
            raise RuntimeError(f"Engine {self.engine_id} is not running")

        if not self._client:
            raise RuntimeError(f"Engine {self.engine_id} HTTP client not initialized")

        # Prepare request payload for vLLM with streaming enabled
        payload = {
            "model": self._model_path,  # vLLM uses model path in request
            "messages": [{"role": msg.role, "content": msg.content} for msg in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "stream": True,  # Enable streaming
        }

        # Forward streaming request to vLLM server
        try:
            async with self._client.stream(
                "POST",
                "/v1/chat/completions",
                json=payload,
            ) as response:
                response.raise_for_status()
                
                # vLLM returns Server-Sent Events (SSE) format
                # Each line is either:
                # - Empty line (separator)
                # - "data: {json}" (data chunk)
                # - "data: [DONE]" (end of stream)
                
                buffer = ""
                async for chunk in response.aiter_text():
                    buffer += chunk
                    
                    # Process complete lines
                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        line = line.strip()
                        
                        if not line:
                            continue
                        
                        # Handle SSE format: "data: {json}" or "data: [DONE]"
                        if line.startswith("data: "):
                            data_content = line[6:]  # Remove "data: " prefix
                            
                            if data_content == "[DONE]":
                                # End of stream
                                yield f"data: [DONE]\n\n"
                                return
                            
                            try:
                                # Parse JSON chunk from vLLM
                                chunk_data = json.loads(data_content)
                                
                                # Transform vLLM chunk to OpenAI-compatible format
                                # vLLM format is already OpenAI-compatible, but we need to ensure
                                # the model field matches the requested model name
                                if "model" in chunk_data:
                                    chunk_data["model"] = request.model
                                
                                # Yield the transformed chunk
                                yield f"data: {json.dumps(chunk_data)}\n\n"
                                
                            except json.JSONDecodeError as e:
                                logger.warning(f"Failed to parse SSE chunk: {e}, content: {data_content[:100]}")
                                continue
                
                # Process any remaining buffer
                if buffer.strip():
                    if buffer.strip().startswith("data: "):
                        data_content = buffer.strip()[6:]
                        if data_content != "[DONE]":
                            try:
                                chunk_data = json.loads(data_content)
                                if "model" in chunk_data:
                                    chunk_data["model"] = request.model
                                yield f"data: {json.dumps(chunk_data)}\n\n"
                            except json.JSONDecodeError:
                                pass
                
                # End stream
                yield f"data: [DONE]\n\n"
                
        except httpx.HTTPStatusError as e:
            logger.error(f"vLLM server returned error: {e.response.status_code}")
            logger.error(f"Response text: {e.response.text[:500] if e.response.text else 'No response text'}")
            # Send error as SSE chunk
            error_chunk = {
                "error": {
                    "message": f"vLLM server error: {e.response.status_code}",
                    "type": "server_error",
                }
            }
            yield f"data: {json.dumps(error_chunk)}\n\n"
            raise RuntimeError(f"vLLM server error: {e.response.status_code}")
        except httpx.RequestError as e:
            logger.error(f"Request to vLLM server failed: {e}")
            error_chunk = {
                "error": {
                    "message": f"Failed to communicate with vLLM server: {e}",
                    "type": "connection_error",
                }
            }
            yield f"data: {json.dumps(error_chunk)}\n\n"
            raise RuntimeError(f"Failed to communicate with vLLM server: {e}")
        except Exception as e:
            logger.error(f"Unexpected error in generate_stream: {e}", exc_info=True)
            error_chunk = {
                "error": {
                    "message": str(e),
                    "type": "internal_error",
                }
            }
            yield f"data: {json.dumps(error_chunk)}\n\n"
            raise

