#!/bin/bash
# Setup script for NVIDIA Container Toolkit on the host system
# This enables GPU passthrough for Docker containers

set -e

echo "Setting up NVIDIA Container Toolkit for Docker..."

# Detect OS distribution
if [ -f /etc/os-release ]; then
    . /etc/os-release
    OS=$ID
    VERSION=$VERSION_ID
else
    echo "Error: Cannot detect OS distribution"
    exit 1
fi

echo "Detected OS: $OS $VERSION"

# Add NVIDIA package repositories
echo "Adding NVIDIA Docker repository..."
distribution=$(. /etc/os-release;echo $ID$VERSION_ID)

curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg

curl -s -L "https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list" | \
    sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
    sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list

# Update package list
echo "Updating package list..."
sudo apt-get update

# Install NVIDIA Container Toolkit
echo "Installing nvidia-container-toolkit..."
sudo apt-get install -y nvidia-container-toolkit

# Configure Docker to use the NVIDIA runtime
echo "Configuring Docker runtime..."
sudo nvidia-ctk runtime configure --runtime=docker

# Restart Docker daemon
echo "Restarting Docker daemon..."
sudo systemctl restart docker

# Verify installation
echo ""
echo "Verifying NVIDIA Docker setup..."
if docker run --rm --gpus all nvidia/cuda:13.0.0-base-ubuntu24.04 nvidia-smi > /dev/null 2>&1; then
    echo "✓ NVIDIA Docker setup successful!"
    echo ""
    echo "GPU is now available in Docker containers."
    echo "You can now run: docker compose -f docker/docker-compose.yml up -d"
else
    echo "⚠ Warning: GPU test failed. Please check:"
    echo "  1. NVIDIA drivers are installed (run: nvidia-smi)"
    echo "  2. Docker has been restarted"
    echo "  3. Your user is in the docker group (run: sudo usermod -aG docker $USER)"
    exit 1
fi

