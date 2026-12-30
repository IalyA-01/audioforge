import json

import pytest

from audioforge.core.models import ConvertSettings
from audioforge.core.presets import (
    delete_preset,
    duplicate_preset,
    export_preset,
    import_preset,
    Preset,
    PresetValidationError,
    load_preset_file,
    load_presets,
    save_preset,
)


def test_load_builtin_presets() -> None:
    result = load_presets()

    assert not result.errors
    names = {preset.name for preset in result.presets}
    assert {
        "Car / USB",
        "Phone / Streaming",
        "Small size",
        "Archive",
        "Max compatibility",
    } <= names


def test_unknown_fields_are_ignored(tmp_path) -> None:
    path = tmp_path / "preset.json"
    path.write_text(json.dumps({
        "name": "Custom",
        "format": "flac",
        "mode": "lossless",
        "compression_level": 5,
        "future_field": "ignored",
    }))

    preset = load_preset_file(path)

    assert preset.name == "Custom"
    assert preset.conversion.format == "flac"


def test_invalid_format_reports_error(tmp_path) -> None:
    path = tmp_path / "preset.json"
    path.write_text(json.dumps({
        "name": "Broken",
        "format": "wavpack",
        "mode": "lossless",
    }))

    with pytest.raises(PresetValidationError, match="Unsupported format"):
        load_preset_file(path)


def test_save_and_load_user_preset(tmp_path) -> None:
    preset = Preset(
        name="Custom MP3",
        conversion=ConvertSettings(
            format="mp3",
            mode="cbr",
            bitrate_kbps=192,
        ),
    )

    path = save_preset(preset, tmp_path)

    assert path.is_file()
    assert load_preset_file(path).name == "Custom MP3"


def test_malformed_json_reports_error(tmp_path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{ definitely not json")

    with pytest.raises(PresetValidationError, match="Invalid JSON"):
        load_preset_file(path)


def test_export_import_duplicate_and_delete(tmp_path) -> None:
    preset = Preset(
        name="Portable",
        conversion=ConvertSettings(format="opus", mode="cbr", bitrate_kbps=96),
    )
    export_path = tmp_path / "portable.json"
    export_preset(preset, export_path)

    imported = import_preset(export_path, tmp_path / "users")
    duplicate = duplicate_preset(imported)

    assert duplicate.name == "Portable (copy)"
    assert duplicate.conversion.bitrate_kbps == 96

    delete_preset(imported)
    assert not (tmp_path / "users" / "portable.json").exists()


def test_builtin_preset_cannot_be_deleted() -> None:
    preset = Preset(
        name="Built-in",
        conversion=ConvertSettings(format="flac", mode="lossless"),
        builtin=True,
    )

    with pytest.raises(ValueError, match="cannot be deleted"):
        delete_preset(preset)
