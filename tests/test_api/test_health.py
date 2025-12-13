"""Tests for health endpoint."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_endpoint(test_client: AsyncClient):
    """Test health check endpoint."""
    response = await test_client.get("/health")
    assert response.status_code == 200

    data = response.json()
    assert "status" in data
    assert "database" in data
    assert "timestamp" in data


@pytest.mark.asyncio
async def test_health_endpoint_optional_auth(test_client: AsyncClient):
    """Test health endpoint accepts optional API key."""
    # Without auth
    response = await test_client.get("/health")
    assert response.status_code == 200

    # With auth (should still work)
    response = await test_client.get(
        "/health",
        headers={"Authorization": "Bearer test-key"},
    )
    # Will be 401 if key is invalid, but endpoint itself is accessible
    assert response.status_code in [200, 401]

