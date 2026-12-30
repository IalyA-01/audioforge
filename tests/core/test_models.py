"""Smoke tests for core data models."""

from audioforge.core.models import ConvertSettings, NamingSettings


def test_default_conversion_settings() -> None:
    settings = ConvertSettings(format="flac", mode="lossless")

    assert settings.keep_tags is True
    assert settings.keep_cover is True


def test_default_naming_settings() -> None:
    settings = NamingSettings()

    assert settings.pattern == "{original_name}"
    assert settings.if_exists == "rename"
