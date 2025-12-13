"""Script to download models for Hermes Relay."""

import os
import sys
from pathlib import Path

import typer
from huggingface_hub import snapshot_download

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import settings

app = typer.Typer(help="Download models for Hermes Relay")


def ensure_model_dir() -> Path:
    """Ensure model directory exists with proper permissions."""
    model_dir = Path(settings.engine.model_dir).resolve()
    model_dir.mkdir(parents=True, exist_ok=True, mode=0o755)
    return model_dir


@app.command()
def ministral_3_8b(
    model_dir: str = typer.Option(
        None,
        help="Model directory (overrides MODEL_DIR env var)",
    ),
) -> None:
    """Download Ministral-3-8B-Instruct-2512 model (FP8 format, requires ~12GB VRAM)."""
    if model_dir:
        model_path = Path(model_dir)
    else:
        model_path = ensure_model_dir()

    typer.echo(f"Downloading Ministral-3-8B-Instruct-2512 (FP8) to {model_path}...")

    try:
        # Download from HuggingFace
        # Repository: https://huggingface.co/mistralai/Ministral-3-8B-Instruct-2512
        # Model is in FP8 format (safetensors) - requires ~12GB VRAM
        repo_id = "mistralai/Ministral-3-8B-Instruct-2512"

        typer.echo(f"Repository: {repo_id}")
        typer.echo("Format: FP8 (safetensors)")
        typer.echo("VRAM requirement: ~12GB")
        typer.echo("Downloading entire model repository...")

        # Ensure target directory exists
        target_dir = model_path / "ministral-3-8b-instruct-2512"
        target_dir.mkdir(parents=True, exist_ok=True, mode=0o755)
        
        # Download entire repository snapshot (includes all safetensors files)
        snapshot_download(
            repo_id=repo_id,
            local_dir=str(target_dir),
        )

        typer.echo(f"✓ Model downloaded to: {model_path / 'ministral-3-8b-instruct-2512'}")
        typer.echo("\nNote: This model is in FP8 format and works with vLLM or Transformers.")
        typer.echo("See: https://huggingface.co/mistralai/Ministral-3-8B-Instruct-2512#vllm")

    except Exception as e:
        typer.echo(f"✗ Failed to download model: {e}", err=True)
        typer.echo(
            "   Note: Make sure you have 'huggingface_hub' installed and sufficient disk space.",
            err=True,
        )
        raise typer.Exit(1)


@app.command()
def z_image_turbo(
    model_dir: str = typer.Option(
        None,
        help="Model directory (overrides MODEL_DIR env var)",
    ),
) -> None:
    """Download Tongyi-MAI/Z-Image-Turbo model."""
    if model_dir:
        model_path = Path(model_dir).resolve()
        model_path.mkdir(parents=True, exist_ok=True, mode=0o755)
    else:
        model_path = ensure_model_dir()

    typer.echo(f"Downloading Tongyi-MAI/Z-Image-Turbo model to {model_path}...")

    try:
        # Download from HuggingFace
        # Repository: https://huggingface.co/Tongyi-MAI/Z-Image-Turbo
        repo_id = "Tongyi-MAI/Z-Image-Turbo"

        typer.echo(f"Repository: {repo_id}")
        typer.echo("Downloading entire model repository...")

        # Ensure target directory exists
        target_dir = model_path / "z-image-turbo"
        target_dir.mkdir(parents=True, exist_ok=True, mode=0o755)
        
        # Download entire repository snapshot
        snapshot_download(
            repo_id=repo_id,
            local_dir=str(target_dir),
        )

        typer.echo(f"✓ Model downloaded to: {model_path / 'z-image-turbo'}")
        typer.echo("See: https://huggingface.co/Tongyi-MAI/Z-Image-Turbo")

    except Exception as e:
        typer.echo(f"✗ Failed to download model: {e}", err=True)
        typer.echo(
            "   Note: Make sure you have 'huggingface_hub' installed and sufficient disk space.",
            err=True,
        )
        typer.echo(
            "   This model may require authentication or may not be publicly available.",
            err=True,
        )
        raise typer.Exit(1)


@app.command()
def list_models(
    model_dir: str = typer.Option(
        None,
        help="Model directory (overrides MODEL_DIR env var)",
    ),
) -> None:
    """List downloaded models."""
    if model_dir:
        model_path = Path(model_dir)
    else:
        model_path = Path(settings.engine.model_dir)

    if not model_path.exists():
        typer.echo(f"Model directory does not exist: {model_path}")
        return

    typer.echo(f"Models in {model_path}:")
    for item in model_path.iterdir():
        if item.is_dir():
            typer.echo(f"  📁 {item.name}/")
        elif item.suffix in [".gguf", ".safetensors", ".bin"]:
            size_mb = item.stat().st_size / (1024 * 1024)
            typer.echo(f"  📄 {item.name} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    app()

