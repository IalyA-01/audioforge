"""Locate ffmpeg and ffprobe executables."""

from pathlib import Path
from shutil import which


class MediaToolError(RuntimeError):
    """Raised when a required external media tool is unavailable."""


def locate_tool(name: str, configured_path: str | Path | None = None) -> str:
    """Return a usable executable path for ffmpeg or ffprobe."""
    if name not in {"ffmpeg", "ffprobe"}:
        raise ValueError(f"Unsupported media tool: {name}")

    if configured_path:
        candidate = Path(configured_path).expanduser()
        if candidate.is_file():
            return str(candidate)

    found = which(name)
    if found:
        return found

    raise MediaToolError(
        f"Could not find {name}. Install ffmpeg or configure its executable path in settings."
    )
