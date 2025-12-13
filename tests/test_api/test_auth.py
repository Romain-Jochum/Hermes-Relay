"""Tests for API key authentication."""

import pytest
from httpx import AsyncClient

from app.persistence.repositories import APIKeyRepository


@pytest.mark.asyncio
async def test_api_key_required_endpoints(test_client: AsyncClient, test_db_session):
    """Test that protected endpoints require API key."""
    # This test will be expanded when we have protected endpoints
    # For now, health endpoint is public
    response = await test_client.get("/health")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_api_key_repository(test_db_session):
    """Test API key repository operations."""
    # Create API key
    api_key = "test-key-12345"
    key_obj = await APIKeyRepository.create(test_db_session, api_key, "Test Key")
    await test_db_session.commit()

    assert key_obj.name == "Test Key"
    assert key_obj.is_active is True

    # Retrieve by key
    found = await APIKeyRepository.get_by_key(test_db_session, api_key)
    assert found is not None
    assert found.id == key_obj.id

    # Test invalid key
    not_found = await APIKeyRepository.get_by_key(test_db_session, "invalid-key")
    assert not_found is None

