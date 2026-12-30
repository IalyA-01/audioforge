"""Build ffmpeg argument lists from conversion settings."""

from pathlib import Path

from audioforge.core.models import ConvertSettings
from audioforge.engine.ffmpeg_locator import locate_tool


FORMAT_CODECS = {
    "mp3": "libmp3lame",
    "aac": "aac",
    "flac": "flac",
    "wav": "pcm_s16le",
    "opus": "libopus",
    "ogg": "libvorbis",
}

FORMAT_EXTENSIONS = {
    "mp3": ".mp3",
    "aac": ".m4a",
    "flac": ".flac",
    "wav": ".wav",
    "opus": ".opus",
    "ogg": ".ogg",
}


def build_ffmpeg_command(
    source: str | Path,
    output: str | Path,
    settings: ConvertSettings,
    source_container: str = "",
    ffmpeg_path: str | Path | None = None,
) -> list[str]:
    """Build an argument list for one conversion."""
    target_format = settings.format.lower()
    if target_format not in FORMAT_CODECS:
        raise ValueError(f"Unsupported target format: {target_format}")

    executable = locate_tool("ffmpeg", ffmpeg_path)
    command = [
        executable,
        "-hide_banner",
        "-y",
        "-i",
        str(Path(source).expanduser()),
        "-map",
        "0:a:0",
        "-c:a",
        FORMAT_CODECS[target_format],
    ]

    if target_format == "wav":
        codec = "pcm_s24le" if settings.bit_depth == 24 else "pcm_s16le"
        command[-1] = codec
    elif settings.mode == "cbr" and settings.bitrate_kbps:
        command.extend(["-b:a", f"{settings.bitrate_kbps}k"])
    elif settings.mode == "vbr" and settings.quality is not None:
        if target_format == "mp3":
            command.extend(["-q:a", str(settings.quality)])
        elif target_format == "aac":
            command.extend(["-q:a", str(settings.quality)])
    elif settings.mode == "quality" and settings.quality is not None:
        command.extend(["-q:a", str(settings.quality)])

    if target_format == "flac" and settings.compression_level is not None:
        command.extend(["-compression_level", str(settings.compression_level)])

    if settings.sample_rate is not None:
        sample_rate = settings.sample_rate
        if target_format == "mp3":
            sample_rate = min(sample_rate, 48000)
        if target_format == "opus":
            sample_rate = 48000
        command.extend(["-ar", str(sample_rate)])
    elif target_format == "opus":
        command.extend(["-ar", "48000"])

    if target_format == "opus" and settings.channels is None:
        pass
    elif settings.channels is not None:
        channels = settings.channels
        if target_format == "mp3":
            channels = min(channels, 2)
        command.extend(["-ac", str(channels)])

    if settings.keep_cover:
        command.extend(["-map", "0:v:0?", "-c:v", "copy"])
        if target_format in {"mp3", "aac", "flac"}:
            command.extend(["-disposition:v", "attached_pic"])

    if target_format == "mp3":
        command.extend(["-id3v2_version", str(settings.id3_version)])

    lower_container = source_container.lower()
    if lower_container in {"ogg", "opus", "oga"}:
        command.extend(["-map_metadata", "0:s:a:0"])
    elif settings.keep_tags:
        command.extend(["-map_metadata", "0"])

    command.extend(["-progress", "pipe:1", "-nostats", str(output)])
    return command
