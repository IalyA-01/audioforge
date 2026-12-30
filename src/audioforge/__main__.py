"""Application entry point."""

import argparse
from pathlib import Path


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="audioforge")
    parser.add_argument("input", nargs="?", type=Path, help="Audio file to convert")
    parser.add_argument("-o", "--output", type=Path, help="Destination file")
    parser.add_argument("--format", choices=["mp3", "aac", "flac", "wav", "opus", "ogg"], default="mp3")
    parser.add_argument("--bitrate", type=int, default=192)
    parser.add_argument("--quality", type=int)
    parser.add_argument("--sample-rate", type=int)
    parser.add_argument("--channels", type=int)
    parser.add_argument("--gui", action="store_true", help="Start the desktop interface")
    return parser


def main() -> int:
    """Start the GUI or convert a file through the M1 CLI."""
    parser = _build_parser()
    args = parser.parse_args()

    if args.gui or args.input is None:
        from audioforge.gui.main_window import run_app

        return run_app()

    from audioforge.core.models import ConvertSettings
    from audioforge.engine.command import build_ffmpeg_command, FORMAT_EXTENSIONS
    from audioforge.engine.probe import probe_audio
    from audioforge.engine.runner import ConversionRunner

    source = args.input.expanduser()
    if not source.is_file():
        parser.error(f"Input file does not exist: {source}")

    output = args.output
    if output is None:
        output = source.with_suffix(FORMAT_EXTENSIONS[args.format])

    output = output.expanduser()
    temporary = output.with_name(output.stem + ".tmp" + output.suffix)

    try:
        info = probe_audio(source)
        mode = "quality" if args.quality is not None else "cbr"
        settings = ConvertSettings(
            format=args.format,
            mode=mode,
            bitrate_kbps=args.bitrate if args.quality is None else None,
            quality=args.quality,
            sample_rate=args.sample_rate,
            channels=args.channels,
        )
        command = build_ffmpeg_command(source, temporary, settings, info.container)

        result = ConversionRunner().run(
            command,
            temporary,
            output,
            info.duration_s,
        )
    except (RuntimeError, ValueError) as error:
        parser.exit(1, f"error: {error}\n")

    if not result.success:
        detail = result.stderr or "ffmpeg failed"
        parser.exit(1, f"error: {detail}\n")

    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
