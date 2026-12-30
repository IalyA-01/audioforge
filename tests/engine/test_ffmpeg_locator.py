import pytest

from audioforge.engine.ffmpeg_locator import locate_tool


def test_locator_finds_installed_ffmpeg() -> None:
    assert locate_tool("ffmpeg").endswith("ffmpeg")


def test_locator_rejects_unknown_tool_name() -> None:
    with pytest.raises(ValueError, match="Unsupported media tool"):
        locate_tool("avconv")
