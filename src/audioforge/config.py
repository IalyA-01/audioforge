"""Application configuration and platform-specific user paths."""

from pathlib import Path


APP_NAME = "AudioForge"


def state_dir() -> Path:
    """Return the directory used for logs and persistent application state."""
    return Path.home() / ".local" / "state" / "audioforge"


def config_dir() -> Path:
    """Return the directory used for presets and user configuration."""
    return Path.home() / ".config" / "audioforge"
