"""Data models shared by the engine, core, and GUI."""

from dataclasses import dataclass
from pathlib import Path


@dataclass
class AudioInfo:
    path: Path
    codec: str
    container: str
    duration_s: float
    bitrate_kbps: int | None
    sample_rate: int
    channels: int
    bit_depth: int | None
    lossless: bool
    has_cover: bool
    tags: dict[str, str]


@dataclass
class ConvertSettings:
    format: str
    mode: str
    bitrate_kbps: int | None = None
    quality: int | None = None
    sample_rate: int | None = None
    channels: int | None = None
    bit_depth: int | None = None
    keep_tags: bool = True
    keep_cover: bool = True
    cover_max_px: int | None = None
    id3_version: int = 3
    compression_level: int | None = None


@dataclass
class NamingSettings:
    pattern: str = "{original_name}"
    filename_safe: bool = False
    if_exists: str = "rename"


@dataclass
class Preset:
    name: str
    conversion: ConvertSettings
    naming: NamingSettings | None = None
    builtin: bool = False
    source: Path | None = None

    def __post_init__(self) -> None:
        if self.naming is None:
            self.naming = NamingSettings()


@dataclass
class Job:
    id: str
    source: AudioInfo
    settings: ConvertSettings
    output_path: Path
    state: str = "pending"
    progress: float = 0.0
    error: str | None = None
