"""Tests for repository functions."""

import pytest

from app.persistence.repositories import PresetRepository


@pytest.mark.asyncio
async def test_preset_repository_create(test_db_session):
    """Test preset creation."""
    preset = await PresetRepository.create(
        test_db_session,
        name="test-preset",
        model_name="test-model",
        parameters={"temperature": 0.7, "max_tokens": 512},
        description="Test preset",
    )
    await test_db_session.commit()

    assert preset.name == "test-preset"
    assert preset.model_name == "test-model"
    assert preset.parameters == {"temperature": 0.7, "max_tokens": 512}


@pytest.mark.asyncio
async def test_preset_repository_get_by_name(test_db_session):
    """Test preset retrieval by name and model."""
    # Create preset
    await PresetRepository.create(
        test_db_session,
        name="test-preset",
        model_name="test-model",
        parameters={"temperature": 0.7},
    )
    await test_db_session.commit()

    # Retrieve
    preset = await PresetRepository.get_by_name_and_model(
        test_db_session, "test-preset", "test-model"
    )
    assert preset is not None
    assert preset.name == "test-preset"

    # Test not found
    not_found = await PresetRepository.get_by_name_and_model(
        test_db_session, "nonexistent", "test-model"
    )
    assert not_found is None

