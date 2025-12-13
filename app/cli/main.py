"""CLI utilities using Typer."""

import asyncio
import secrets
from typing import Annotated

import httpx
import typer
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.persistence.db import AsyncSessionLocal, check_db_health
from app.persistence.repositories import APIKeyRepository, PresetRepository

app = typer.Typer(help="Hermes Relay CLI utilities")


@app.command()
def health_check(
    api_url: str = typer.Option(
        default="http://localhost:4000",
        help="API server URL",
    ),
) -> None:
    """Check API health endpoint."""
    try:
        response = httpx.get(f"{api_url}/health", timeout=5.0)
        response.raise_for_status()
        data = response.json()
        typer.echo(f"✓ API is healthy")
        typer.echo(f"  Status: {data.get('status')}")
        typer.echo(f"  Database: {data.get('database')}")
    except httpx.HTTPError as e:
        typer.echo(f"✗ Health check failed: {e}", err=True)
        raise typer.Exit(1)


@app.command()
def list_engines() -> None:
    """List registered engines (placeholder)."""
    typer.echo("Registered engines:")
    typer.echo("  (No engines registered yet)")
    typer.echo("\nThis will be implemented in Phase 1.")


async def _create_api_key_async(name: str) -> str:
    """Create API key asynchronously."""
    async with AsyncSessionLocal() as session:
        api_key = f"sk-{secrets.token_urlsafe(32)}"
        await APIKeyRepository.create(session, api_key, name)
        await session.commit()
        return api_key


@app.command()
def create_api_key(
    name: Annotated[str, typer.Argument(help="API key name")],
) -> None:
    """Create a new API key."""
    try:
        api_key = asyncio.run(_create_api_key_async(name))
        typer.echo(f"✓ API key created: {name}")
        typer.echo(f"\nAPI Key: {api_key}")
        typer.echo("\n⚠️  Store this key securely. It cannot be retrieved later.")
    except Exception as e:
        typer.echo(f"✗ Failed to create API key: {e}", err=True)
        raise typer.Exit(1)


async def _list_api_keys_async() -> list:
    """List API keys asynchronously."""
    async with AsyncSessionLocal() as session:
        keys = await APIKeyRepository.list_active(session)
        return [
            {
                "id": str(key.id),
                "name": key.name,
                "created_at": key.created_at.isoformat(),
            }
            for key in keys
        ]


@app.command()
def list_api_keys() -> None:
    """List all active API keys."""
    try:
        keys = asyncio.run(_list_api_keys_async())
        if not keys:
            typer.echo("No API keys found.")
            return

        typer.echo("Active API keys:")
        for key in keys:
            typer.echo(f"  {key['name']} (ID: {key['id'][:8]}...) - Created: {key['created_at']}")
    except Exception as e:
        typer.echo(f"✗ Failed to list API keys: {e}", err=True)
        raise typer.Exit(1)


async def _create_preset_async(
    name: str, model_name: str, parameters: dict, description: str | None
) -> str:
    """Create preset asynchronously."""
    async with AsyncSessionLocal() as session:
        preset = await PresetRepository.create(
            session, name, model_name, parameters, description
        )
        await session.commit()
        return str(preset.id)


@app.command()
def create_preset(
    name: Annotated[str, typer.Argument(help="Preset name")],
    model_name: Annotated[str, typer.Option(help="Model name")],
    parameters_json: Annotated[
        str, typer.Option(help="Parameters as JSON string")
    ] = "{}",
    description: Annotated[str | None, typer.Option(help="Description")] = None,
) -> None:
    """Create a model preset."""
    import json

    try:
        parameters = json.loads(parameters_json)
        preset_id = asyncio.run(
            _create_preset_async(name, model_name, parameters, description)
        )
        typer.echo(f"✓ Preset created: {name} (ID: {preset_id})")
    except json.JSONDecodeError as e:
        typer.echo(f"✗ Invalid JSON: {e}", err=True)
        raise typer.Exit(1)
    except Exception as e:
        typer.echo(f"✗ Failed to create preset: {e}", err=True)
        raise typer.Exit(1)


async def _list_presets_async(model_name: str | None) -> list:
    """List presets asynchronously."""
    async with AsyncSessionLocal() as session:
        if model_name:
            presets = await PresetRepository.list_by_model(session, model_name)
        else:
            # List all presets
            presets = await PresetRepository.list_all(session)
        return [
            {
                "id": str(preset.id),
                "name": preset.name,
                "model_name": preset.model_name,
                "description": preset.description,
            }
            for preset in presets
        ]


@app.command()
def list_presets(
    model_name: Annotated[str | None, typer.Option(help="Filter by model name")] = None,
) -> None:
    """List model presets."""
    try:
        presets = asyncio.run(_list_presets_async(model_name))
        if not presets:
            typer.echo("No presets found.")
            return

        typer.echo("Model presets:")
        for preset in presets:
            desc = f" - {preset['description']}" if preset["description"] else ""
            typer.echo(
                f"  {preset['name']} ({preset['model_name']}){desc} [ID: {preset['id'][:8]}...]"
            )
    except Exception as e:
        typer.echo(f"✗ Failed to list presets: {e}", err=True)
        raise typer.Exit(1)


@app.command()
def db_health() -> None:
    """Check database connectivity."""
    try:
        healthy = asyncio.run(check_db_health())
        if healthy:
            typer.echo("✓ Database is healthy")
        else:
            typer.echo("✗ Database connection failed", err=True)
            raise typer.Exit(1)
    except Exception as e:
        typer.echo(f"✗ Database check failed: {e}", err=True)
        raise typer.Exit(1)


if __name__ == "__main__":
    app()

