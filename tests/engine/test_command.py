from audioforge.core.models import ConvertSettings
from audioforge.engine.command import build_ffmpeg_command


def test_builds_mp3_command_with_codec_limits() -> None:
    settings = ConvertSettings(
        format="mp3",
        mode="cbr",
        bitrate_kbps=256,
        sample_rate=96000,
        channels=6,
    )

    command = build_ffmpeg_command("input.wav", "output.tmp.mp3", settings)

    assert command[command.index("-map") + 1] == "0:a:0"
    assert command[command.index("-b:a") + 1] == "256k"
    assert command[command.index("-ar") + 1] == "48000"
    assert command[command.index("-ac") + 1] == "2"


def test_ogg_source_uses_audio_stream_metadata() -> None:
    settings = ConvertSettings(format="flac", mode="lossless")

    command = build_ffmpeg_command(
        "input.ogg",
        "output.tmp.flac",
        settings,
        source_container="ogg",
    )

    assert command[command.index("-map_metadata") + 1] == "0:s:a:0"
