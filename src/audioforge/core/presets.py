"""Load, validate, and save conversion presets."""

import json
import re
from dataclasses import dataclass, replace
from pathlib import Path

from audioforge.config import config_dir
from audioforge.core.models import ConvertSettings, NamingSettings, Preset


SUPPORTED_FORMATS = {"mp3", "aac", "flac", "wav", "opus", "ogg"}
SUPPORTED_MODES = {"cbr", "vbr", "quality", "lossless"}
SUPPORTED_SAMPLE_RATES = {None, 44100, 48000}
SUPPORTED_CHANNELS = {None, 1, 2}
SUPPORTED_IF_EXISTS = {"ask", "overwrite", "skip", "rename"}


class PresetValidationError(ValueError):
    """Raised when a preset cannot be parsed or validated."""


@dataclass
class PresetLoadResult:
    presets: list[Preset]
    errors: list[str]


def _optional_int(data: dict[str, object], key: str) -> int | None:
    value = data.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise PresetValidationError(f"{key} must be an integer")
    return value


def _optional_bool(data: dict[str, object], key: str, default: bool) -> bool:
    value = data.get(key, default)
    if not isinstance(value, bool):
        raise PresetValidationError(f"{key} must be true or false")
    return value


def preset_to_dict(preset: Preset) -> dict[str, object]:
    """Serialize a preset to its flat JSON representation."""
    conversion = preset.conversion
    naming = preset.naming or NamingSettings()
    data: dict[str, object] = {
        "name": preset.name,
        "format": conversion.format,
        "mode": conversion.mode,
    }

    optional_fields = (
        "bitrate_kbps",
        "quality",
        "sample_rate",
        "channels",
        "bit_depth",
        "cover_max_px",
        "id3_version",
        "compression_level",
    )
    for field_name in optional_fields:
        value = getattr(conversion, field_name)
        if value is not None:
            data[field_name] = value

    data["keep_tags"] = conversion.keep_tags
    data["keep_cover"] = conversion.keep_cover
    data["pattern"] = naming.pattern
    data["filename_safe"] = naming.filename_safe
    data["if_exists"] = naming.if_exists
    return data


def parse_preset(data: object, source: Path | None = None, builtin: bool = False) -> Preset:
    """Parse and validate a preset object."""
    if not isinstance(data, dict):
        raise PresetValidationError("Preset root must be a JSON object")

    errors: list[str] = []

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        errors.append("name must be a non-empty string")

    format_name = data.get("format")
    if not isinstance(format_name, str) or format_name.lower() not in SUPPORTED_FORMATS:
        errors.append("Unsupported format")
        format_name = ""
    else:
        format_name = format_name.lower()

    mode = data.get("mode")
    if not isinstance(mode, str) or mode.lower() not in SUPPORTED_MODES:
        errors.append("Unsupported mode")
        mode = ""
    else:
        mode = mode.lower()

    try:
        bitrate_kbps = _optional_int(data, "bitrate_kbps")
        quality = _optional_int(data, "quality")
        sample_rate = _optional_int(data, "sample_rate")
        channels = _optional_int(data, "channels")
        bit_depth = _optional_int(data, "bit_depth")
        cover_max_px = _optional_int(data, "cover_max_px")
        id3_version = _optional_int(data, "id3_version")
        compression_level = _optional_int(data, "compression_level")
        keep_tags = _optional_bool(data, "keep_tags", True)
        keep_cover = _optional_bool(data, "keep_cover", True)
        filename_safe = _optional_bool(data, "filename_safe", False)
    except PresetValidationError as error:
        raise PresetValidationError(str(error)) from error

    if bitrate_kbps is not None and bitrate_kbps <= 0:
        errors.append("bitrate_kbps must be greater than zero")
    if sample_rate not in SUPPORTED_SAMPLE_RATES:
        errors.append("sample_rate must be null, 44100, or 48000")
    if channels not in SUPPORTED_CHANNELS:
        errors.append("channels must be null, 1, or 2")
    if cover_max_px is not None and cover_max_px <= 0:
        errors.append("cover_max_px must be greater than zero")
    if id3_version is not None and id3_version not in {2, 3, 4}:
        errors.append("id3_version must be 2, 3, or 4")
    if compression_level is not None and not 0 <= compression_level <= 8:
        errors.append("compression_level must be between 0 and 8")
    if bit_depth is not None and bit_depth not in {16, 24}:
        errors.append("bit_depth must be 16 or 24")

    if mode == "cbr" and bitrate_kbps is None:
        errors.append("CBR presets require bitrate_kbps")
    if mode == "vbr" and format_name == "mp3" and quality is not None:
        if not 0 <= quality <= 9:
            errors.append("MP3 VBR quality must be between 0 and 9")
    if mode == "quality" and format_name == "ogg" and quality is not None:
        if not -1 <= quality <= 10:
            errors.append("Ogg Vorbis quality must be between -1 and 10")
    if format_name == "flac" and compression_level is not None:
        if not 0 <= compression_level <= 8:
            errors.append("compression_level must be between 0 and 8")
    if format_name == "opus" and sample_rate not in {None, 48000}:
        errors.append("Opus sample_rate must be null or 48000")
    if format_name == "mp3" and channels == 1:
        pass

    pattern = data.get("pattern", "{original_name}")
    if not isinstance(pattern, str):
        errors.append("pattern must be a string")
        pattern = "{original_name}"

    if_exists = data.get("if_exists", "rename")
    if not isinstance(if_exists, str) or if_exists not in SUPPORTED_IF_EXISTS:
        errors.append("if_exists must be ask, overwrite, skip, or rename")
        if_exists = "rename"

    if errors:
        location = f" in {source}" if source else ""
        raise PresetValidationError("; ".join(errors) + location)

    conversion = ConvertSettings(
        format=format_name,
        mode=mode,
        bitrate_kbps=bitrate_kbps,
        quality=quality,
        sample_rate=sample_rate,
        channels=channels,
        bit_depth=bit_depth,
        keep_tags=keep_tags,
        keep_cover=keep_cover,
        cover_max_px=cover_max_px,
        id3_version=id3_version if id3_version is not None else 3,
        compression_level=compression_level,
    )
    naming = NamingSettings(
        pattern=pattern,
        filename_safe=filename_safe,
        if_exists=if_exists,
    )
    return Preset(
        name=name.strip(),
        conversion=conversion,
        naming=naming,
        builtin=builtin,
        source=source,
    )


def load_preset_file(path: str | Path, builtin: bool = False) -> Preset:
    """Load one preset JSON file."""
    preset_path = Path(path)
    try:
        data = json.loads(preset_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise PresetValidationError(f"Invalid JSON in {preset_path}: {error.msg}") from error
    except OSError as error:
        raise PresetValidationError(f"Cannot read preset {preset_path}: {error}") from error

    return parse_preset(data, preset_path, builtin=builtin)


def default_builtin_preset_dir() -> Path:
    """Return the repository/package built-in preset directory."""
    candidate = Path(__file__).resolve().parents[3] / "presets"
    if candidate.is_dir():
        return candidate
    return Path(__file__).resolve().parent / "presets"


def default_user_preset_dir() -> Path:
    return config_dir() / "presets"


def load_presets(
    builtin_dir: str | Path | None = None,
    user_dir: str | Path | None = None,
) -> PresetLoadResult:
    """Load built-in and user presets, retaining validation errors."""
    presets: list[Preset] = []
    errors: list[str] = []

    builtins = Path(builtin_dir) if builtin_dir is not None else default_builtin_preset_dir()
    if builtins.is_dir():
        for path in sorted(builtins.glob("*.json")):
            try:
                presets.append(load_preset_file(path, builtin=True))
            except PresetValidationError as error:
                errors.append(str(error))

    users = Path(user_dir) if user_dir is not None else default_user_preset_dir()
    if users.is_dir():
        for path in sorted(users.glob("*.json")):
            try:
                presets.append(load_preset_file(path, builtin=False))
            except PresetValidationError as error:
                errors.append(str(error))

    return PresetLoadResult(presets=presets, errors=errors)


def preset_filename(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", name.strip()).strip("-").lower()
    return f"{slug or 'preset'}.json"


def save_preset(preset: Preset, directory: str | Path) -> Path:
    """Save a preset as JSON in a user preset directory."""
    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / preset_filename(preset.name)
    path.write_text(json.dumps(preset_to_dict(preset), indent=2) + "\n", encoding="utf-8")
    return path


def export_preset(preset: Preset, path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(preset_to_dict(preset), indent=2) + "\n", encoding="utf-8")
    return target


def import_preset(path: str | Path, user_dir: str | Path | None = None) -> Preset:
    preset = load_preset_file(path, builtin=False)
    directory = Path(user_dir) if user_dir is not None else default_user_preset_dir()
    saved = save_preset(preset, directory)
    return load_preset_file(saved, builtin=False)


def duplicate_preset(preset: Preset) -> Preset:
    return Preset(
        name=f"{preset.name} (copy)",
        conversion=replace(preset.conversion),
        naming=replace(preset.naming or NamingSettings()),
        builtin=False,
    )


def delete_preset(preset: Preset) -> None:
    if preset.builtin:
        raise ValueError("Built-in presets cannot be deleted")
    if preset.source:
        preset.source.unlink(missing_ok=True)
