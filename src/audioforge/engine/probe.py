"""Probe audio files with ffprobe."""

import json
import subprocess
from pathlib import Path

from audioforge.core.models import AudioInfo
from audioforge.engine.ffmpeg_locator import locate_tool


LOSSLESS_CODECS = {
    "alac",
    "flac",
    "pcm_s16be",
    "pcm_s16le",
    "pcm_s24be",
    "pcm_s24le",
    "pcm_s32be",
    "pcm_s32le",
    "pcm_f32be",
    "pcm_f32le",
}


def probe_audio(path: str | Path, ffprobe_path: str | Path | None = None) -> AudioInfo:
    """Return normalized audio metadata for a file."""
    source = Path(path).expanduser()
    executable = locate_tool("ffprobe", ffprobe_path)
    command = [
        executable,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(source),
    ]

    try:
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
    except OSError as error:
        raise RuntimeError(f"Unable to run ffprobe: {error}") from error

    if completed.returncode != 0:
        detail = completed.stderr.strip() or "Unknown ffprobe error"
        raise RuntimeError(f"ffprobe could not read {source.name}: {detail}")

    try:
        data = json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"ffprobe returned invalid JSON for {source.name}") from error

    streams = data.get("streams", [])
    audio_stream = next(
        (stream for stream in streams if stream.get("codec_type") == "audio"),
        None,
    )
    if audio_stream is None:
        raise RuntimeError(f"No audio stream found in {source.name}")

    format_data = data.get("format", {})
    tags = {**format_data.get("tags", {}), **audio_stream.get("tags", {})}

    bitrate_value = format_data.get("bit_rate")
    try:
        bitrate_kbps = round(int(bitrate_value) / 1000) if bitrate_value else None
    except (TypeError, ValueError):
        bitrate_kbps = None

    try:
        duration_s = float(format_data.get("duration", 0.0))
    except (TypeError, ValueError):
        duration_s = 0.0

    codec = str(audio_stream.get("codec_name", "unknown"))
    container = str(format_data.get("format_name", "unknown")).split(",", 1)[0]

    try:
        sample_rate = int(audio_stream.get("sample_rate", 0))
    except (TypeError, ValueError):
        sample_rate = 0

    try:
        channels = int(audio_stream.get("channels", 0))
    except (TypeError, ValueError):
        channels = 0

    bit_depth: int | None = None
    raw_depth = audio_stream.get("bits_per_raw_sample")
    if raw_depth:
        try:
            bit_depth = int(raw_depth)
        except (TypeError, ValueError):
            bit_depth = None

    has_cover = any(
        stream.get("codec_type") == "video"
        and stream.get("disposition", {}).get("attached_pic") == 1
        for stream in streams
    )

    return AudioInfo(
        path=source,
        codec=codec,
        container=container,
        duration_s=duration_s,
        bitrate_kbps=bitrate_kbps,
        sample_rate=sample_rate,
        channels=channels,
        bit_depth=bit_depth,
        lossless=codec in LOSSLESS_CODECS,
        has_cover=has_cover,
        tags=tags,
    )
