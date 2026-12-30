import shutil
import subprocess

import pytest

from audioforge.core.models import ConvertSettings
from audioforge.engine.command import build_ffmpeg_command
from audioforge.engine.probe import probe_audio
from audioforge.engine.runner import ConversionRunner


pytestmark = pytest.mark.ffmpeg


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
def test_convert_tiny_wave_file(tmp_path) -> None:
    source = tmp_path / "tone.wav"
    final = tmp_path / "tone.mp3"
    temporary = tmp_path / "tone.tmp.mp3"

    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
            "-i", "sine=frequency=440:duration=1", "-y", str(source),
        ],
        check=True,
    )

    info = probe_audio(source)
    settings = ConvertSettings(format="mp3", mode="cbr", bitrate_kbps=128)
    command = build_ffmpeg_command(source, temporary, settings, info.container)

    result = ConversionRunner().run(command, temporary, final, info.duration_s)

    assert result.success, result.stderr
    assert final.is_file()
    assert not temporary.exists()

    output_info = probe_audio(final)
    assert output_info.codec == "mp3"
