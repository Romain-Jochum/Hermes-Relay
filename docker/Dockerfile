# Use CUDA 13.0 base image
FROM nvidia/cuda:13.0.0-runtime-ubuntu24.04

# Set environment variables
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Install Python 3.12 and system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3.12 \
    python3.12-dev \
    python3-pip \
    curl \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install uv package manager
RUN curl -LsSf https://astral.sh/uv/install.sh | sh && \
    export PATH="/root/.local/bin:${PATH}" && \
    mv /root/.local/bin/uv /usr/local/bin/uv && \
    chmod +x /usr/local/bin/uv && \
    /usr/local/bin/uv --version

# Ensure uv is in PATH for subsequent commands
ENV PATH="/usr/local/bin:/root/.local/bin:${PATH}"

# Set working directory
WORKDIR /app

# Copy dependency files and README (required by hatchling)
COPY pyproject.toml uv.lock README.md ./

# Install dependencies using uv
RUN uv sync --frozen

# Copy application code
COPY . .

# Expose port
EXPOSE 4000

# Run the application using uv (it will create venv and run uvicorn)
# Using shell form to ensure proper environment variable expansion
CMD ["/bin/sh", "-c", "uv run uvicorn app.main:app --host 0.0.0.0 --port 4000"]

