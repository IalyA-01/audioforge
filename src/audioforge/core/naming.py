"""Generate, reserve, and sanitize output paths."""

import re
from dataclasses import dataclass
from pathlib import Path

from audioforge.core.models import AudioInfo, NamingSettings


FORMAT_EXTENSIONS = {
    "mp3": ".mp3",
    "aac": ".m4a",
    "flac": ".flac",
    "wav": ".wav",
    "opus": ".opus",
    "ogg": ".ogg",
}

FAT32_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
FAT32_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{number}" for number in range(1, 10)),
    *(f"LPT{number}" for number in range(1, 10)),
}


@dataclass
class OutputResolution:
    path: Path
    action: str


def sanitize_filename(name: str, filename_safe: bool = False) -> str:
    """Sanitize a stem for safe cross-platform or FAT32-style filenames."""
    cleaned = name.strip()
    if filename_safe:
        cleaned = FAT32_ILLEGAL.sub("_", cleaned)
        cleaned = cleaned.rstrip(" .")

    cleaned = cleaned.replace("\n", " ").replace("\r", " ").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = cleaned or "output"

    if filename_safe:
        stem = cleaned.rstrip(".")
        if stem.upper() in FAT32_RESERVED:
            stem = f"{stem}_"
        if len(stem) > 255:
            stem = stem[:255].rstrip(" .") or "output"
        cleaned = stem

    return cleaned


def _tag_values(info: AudioInfo) -> dict[str, str]:
    values: dict[str, str] = {}
    for key, value in info.tags.items():
        values[str(key).lower()] = str(value).strip()
    return values


def format_output_name(
    info: AudioInfo,
    naming: NamingSettings,
    track: str | None = None,
    **extra_values: str,
) -> str:
    """Apply the configured filename pattern to one audio file."""
    tags = _tag_values(info)
    original_name = info.path.stem
    values = {
        "artist": tags.get("artist", ""),
        "album": tags.get("album", ""),
        "title": tags.get("title", "") or original_name,
        "track": track if track is not None else tags.get("track", ""),
        "original_name": original_name,
        "album_artist": tags.get("album artist", "") or tags.get("album_artist", ""),
    }
    values.update(extra_values)

    pattern = naming.pattern or "{original_name}"

    class MissingValues(dict[str, str]):
        def __missing__(self, key: str) -> str:
            return ""

    rendered = pattern.format_map(MissingValues(values))
    return sanitize_filename(rendered, naming.filename_safe)


def _next_available_path(
    path: Path,
    reserved: set[Path],
    consider_existing: bool,
) -> Path:
    base_name = re.sub(r" \(\d+\)$", "", path.stem)
    number = 1
    while True:
        candidate = path.with_name(f"{base_name} ({number}){path.suffix}")
        if candidate not in reserved and (not consider_existing or not candidate.exists()):
            return candidate
        number += 1


class OutputNameResolver:
    """Resolve output paths and reserve queue-wide unique destinations."""

    def __init__(self) -> None:
        self.reserved: set[Path] = set()

    def release(self, path: str | Path) -> None:
        self.reserved.discard(Path(path).expanduser().resolve())

    def resolve(
        self,
        info: AudioInfo,
        output_folder: str | Path,
        naming: NamingSettings,
        target_format: str,
        track: str | None = None,
        source_root: str | Path | None = None,
        mirror_structure: bool = False,
        **extra_values: str,
    ) -> OutputResolution:
        folder = Path(output_folder).expanduser()

        if mirror_structure and source_root is not None:
            try:
                relative = info.path.resolve().relative_to(Path(source_root).resolve())
                folder = folder / relative.parent
            except ValueError:
                pass

        stem = format_output_name(info, naming, track=track, **extra_values)
        suffix = FORMAT_EXTENSIONS.get(target_format.lower(), f".{target_format.lower()}")
        if naming.filename_safe:
            stem = stem[:255 - len(suffix)].rstrip(" .") or "output"
        candidate = (folder / f"{stem}{suffix}").resolve()

        def reserve(path: Path) -> OutputResolution:
            self.reserved.add(path)
            return OutputResolution(path=path, action="create")

        if candidate in self.reserved:
            candidate = _next_available_path(candidate, self.reserved, False)

        if candidate == info.path.resolve():
            candidate = _next_available_path(candidate, self.reserved, True)
            self.reserved.add(candidate)
            return OutputResolution(path=candidate, action="rename")

        if candidate.exists():
            if naming.if_exists == "skip":
                return OutputResolution(path=candidate, action="skip")
            if naming.if_exists == "ask":
                self.reserved.add(candidate)
                return OutputResolution(path=candidate, action="ask")
            if naming.if_exists == "overwrite":
                self.reserved.add(candidate)
                return OutputResolution(path=candidate, action="overwrite")

            candidate = _next_available_path(candidate, self.reserved, True)

            self.reserved.add(candidate)
            return OutputResolution(path=candidate, action="rename")

        return reserve(candidate)
