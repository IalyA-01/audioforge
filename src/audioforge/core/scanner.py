"""Scan files and folders for supported input audio."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path


AUDIO_EXTENSIONS = {
    ".aac", ".aif", ".aiff", ".aifc", ".alac", ".ape", ".ac3",
    ".dts", ".flac", ".m4a", ".mp2", ".mp3", ".oga", ".ogg",
    ".opus", ".wav", ".wma",
}


@dataclass
class ScanItem:
    path: Path
    info: object


@dataclass
class ScanResult:
    accepted: list[ScanItem]
    rejected: list[Path]
    errors: dict[Path, str]


def _canonical(path: str | Path) -> Path:
    return Path(path).expanduser().resolve()


def scan_files(
    paths: Iterable[str | Path],
    probe: Callable[[Path], object] | None = None,
) -> ScanResult:
    """Filter, probe, and deduplicate a collection of file paths."""
    if probe is None:
        from audioforge.engine.probe import probe_audio

        probe = probe_audio

    accepted: list[ScanItem] = []
    rejected: list[Path] = []
    errors: dict[Path, str] = {}
    seen: set[Path] = set()

    for raw_path in paths:
        path = _canonical(raw_path)
        if path in seen:
            continue
        seen.add(path)

        if not path.is_file():
            rejected.append(path)
            errors[path] = "File does not exist"
            continue

        if path.suffix.lower() not in AUDIO_EXTENSIONS:
            rejected.append(path)
            errors[path] = "Unsupported file extension"
            continue

        try:
            info = probe(path)
        except Exception as error:
            rejected.append(path)
            errors[path] = str(error)
            continue

        accepted.append(ScanItem(path=path, info=info))

    return ScanResult(accepted=accepted, rejected=rejected, errors=errors)


def scan_folder(
    folder: str | Path,
    recursive: bool = False,
    probe: Callable[[Path], object] | None = None,
) -> ScanResult:
    """Discover and probe audio files inside a folder."""
    root = _canonical(folder)
    if not root.is_dir():
        return ScanResult(
            accepted=[],
            rejected=[root],
            errors={root: "Folder does not exist"},
        )

    paths = root.rglob("*") if recursive else root.iterdir()
    candidates = sorted(
        (path for path in paths if path.is_file()),
        key=lambda path: str(path).lower(),
    )
    return scan_files(candidates, probe=probe)
