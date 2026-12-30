# AudioForge

AudioForge is a desktop application for converting audio files between common formats. It uses `ffmpeg`/`ffprobe` for conversion and probing, and keeps the engine, core logic, and GUI separated.

## Development setup

Python 3.11 or newer is required.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
pytest
python -m audioforge
```

System `ffmpeg` and `ffprobe` are required for conversion and integration tests.
