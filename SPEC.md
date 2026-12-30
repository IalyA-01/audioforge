# Music Format Converter — Specification

Working title: **AudioForge** (placeholder, rename freely)

## 1. Overview

A desktop application that converts audio files between formats, with presets for common targets (car stereos, phones, archiving). It does **not** implement codecs. It wraps **ffmpeg** and provides batch conversion, progress reporting, metadata preservation and sensible quality warnings.

### Goals
- Convert single files or whole folders in a few clicks.
- Make the right choice easy through presets (e.g. "Car / USB").
- Preserve tags and cover art.
- Never freeze the UI during conversion.
- Keep engine, core logic and GUI separate so each can be tested alone.

### Non-goals (v1)
- Audio editing (trimming, effects, mixing).
- Writing custom codecs.
- Downloading or ripping music.
- Cloud features.

## 2. Tech stack

| Concern | Choice | Notes |
|---|---|---|
| Language | Python 3.11+ | |
| Conversion engine | ffmpeg + ffprobe (external binaries) | Called through `subprocess` |
| GUI | PySide6 (Qt) | Alternative: Tkinter + ttkbootstrap. **Open decision**, see section 11 |
| Tags / cover art | `mutagen` | Reading and editing tags |
| Config / presets | JSON files | Stored in the user config directory |
| Tests | `pytest` | |
| Packaging | AppImage or `pyinstaller` (Linux first) | Arch package optional |

## 3. Architecture

Three strictly separated layers:

```
GUI  ──►  Core  ──►  Engine  ──►  ffmpeg / ffprobe
```

1. **Engine**: builds ffmpeg commands, runs them, parses progress, reports results. No knowledge of the GUI.
2. **Core**: file scanning, presets, job queue, validation, output naming, warnings. No knowledge of the GUI.
3. **GUI**: displays state, sends user actions to the core. No business logic.

Communication from core to GUI goes through signals or callbacks, never through direct widget access.

### Proposed project layout

```
audioforge/
├── pyproject.toml
├── README.md
├── SPEC.md
├── src/audioforge/
│   ├── __init__.py
│   ├── __main__.py            # entry point
│   ├── engine/
│   │   ├── ffmpeg_locator.py  # find ffmpeg/ffprobe, check version
│   │   ├── probe.py           # ffprobe wrapper -> AudioInfo
│   │   ├── command.py         # build ffmpeg commands from settings
│   │   └── runner.py          # run process, parse progress, cancel
│   ├── core/
│   │   ├── models.py          # dataclasses: AudioInfo, ConvertSettings, Job...
│   │   ├── presets.py         # load/save/validate presets
│   │   ├── scanner.py         # collect audio files from paths
│   │   ├── queue.py           # job queue and scheduling
│   │   ├── naming.py          # output path and filename patterns
│   │   ├── warnings.py        # quality and compatibility warnings
│   │   └── metadata.py        # tags and cover art (mutagen)
│   ├── gui/
│   │   ├── main_window.py
│   │   ├── widgets/
│   │   └── resources/
│   └── config.py              # paths, app settings
├── presets/                   # built-in presets (JSON)
└── tests/
    ├── engine/
    ├── core/
    └── fixtures/              # tiny sample audio files
```

## 4. Functional requirements

### 4.1 Engine

- **FR-E1** Locate `ffmpeg` and `ffprobe` (user-configured path, then system `PATH`). If missing, report a clear error.
- **FR-E2** Read file info with `ffprobe -print_format json`: codec, container, duration, bitrate, sample rate, bit depth, channels, tags, presence of cover art.
- **FR-E3** Build an ffmpeg command from `ConvertSettings` (target codec, bitrate or quality, sample rate, channels, tag options). The builder must:
  - map only the first audio stream (`-map 0:a:0`);
  - enforce codec limits: Opus output is always 48 kHz (libopus rejects 44.1 kHz); MP3 is at most 48 kHz and 2 channels;
  - for Ogg/Opus inputs, read tags from the audio stream (`-map_metadata 0:s:a:0`) instead of the container.
- **FR-E4** Run the command in a subprocess off the UI thread and parse progress via `-progress pipe:1` (use `duration` from probe to compute percent).
- **FR-E5** Support cancellation: terminate the process and delete the partial output file.
- **FR-E6** Capture stderr; on failure return a readable error plus the raw log.
- **FR-E7** Write output to a temporary name, then rename on success, so a crash never leaves a corrupt file under the final name.

### 4.2 Input and scanning

- **FR-I1** Add files via file dialog and drag and drop.
- **FR-I2** Add folders, with optional recursion.
- **FR-I3** Filter by extension, then confirm via ffprobe. Ignore or flag non-audio files.
- **FR-I4** Display for each file: name, format, duration, bitrate, size, status.
- **FR-I5** Detect and skip duplicates already in the queue.

### 4.3 Formats and settings

Supported **output** formats (v1):

| Format | Codec | Container | Quality control |
|---|---|---|---|
| MP3 | libmp3lame | .mp3 | CBR bitrate or VBR (V0 to V9) |
| AAC | aac | .m4a | bitrate (VBR optional) |
| FLAC | flac | .flac | compression level 0 to 8 |
| WAV | pcm_s16le / pcm_s24le | .wav | bit depth |
| Opus | libopus | .opus | bitrate |
| OGG Vorbis | libvorbis | .ogg | quality -1 to 10 |

Supported **input**: anything ffmpeg can decode (MP3, AAC, M4A, FLAC, WAV, OGG, Opus, WMA, ALAC, AIFF...).

Per-job settings:
- Target format
- Bitrate or quality mode (CBR / VBR / quality level)
- Sample rate: keep original, 44100, 48000
- Channels: keep original, stereo, mono
- Bit depth (lossless targets)
- Keep tags (default on)
- Keep cover art (default on), optional resize (max dimension in px)

### 4.4 Presets

- **FR-P1** Built-in presets:
  - **Car / USB**: MP3, 256 kbps CBR, 44.1 kHz, stereo, ID3v2.3, cover art max 500 px, FAT32-safe filenames.
  - **Phone / Streaming**: AAC, 192 kbps, 44.1 kHz.
  - **Small size**: Opus, 96 kbps.
  - **Archive**: FLAC, level 8, keep everything.
  - **Max compatibility**: MP3, 320 kbps CBR.
- **FR-P2** Users can create, edit, duplicate, delete and export/import custom presets.
- **FR-P3** Presets are stored as JSON and validated on load (unknown fields ignored, invalid values reported).

Presets combine conversion settings and naming settings: `filename_safe` belongs to `NamingSettings`, the other conversion fields to `ConvertSettings`.

Example preset:

```json
{
  "name": "Car / USB",
  "format": "mp3",
  "mode": "cbr",
  "bitrate_kbps": 256,
  "sample_rate": 44100,
  "channels": 2,
  "id3_version": 3,
  "cover_max_px": 500,
  "filename_safe": true
}
```

### 4.5 Job queue

- **FR-Q1** Jobs run sequentially by default; a setting allows N parallel jobs (default: min(CPU cores / 2, 4)).
- **FR-Q2** Job states: `pending`, `running`, `done`, `failed`, `cancelled`, `skipped`.
- **FR-Q3** Per-job progress bar and overall progress with estimated remaining time.
- **FR-Q4** Controls: start, cancel one job, cancel all, remove from queue, retry failed.
- **FR-Q5** A failed job never stops the rest of the queue.

### 4.6 Metadata

- **FR-M1** Preserve standard tags: title, artist, album, album artist, track, disc, year, genre.
- **FR-M2** Preserve embedded cover art when the target format supports it:
  - MP3, M4A, FLAC: map the picture stream with ffmpeg and mark it `attached_pic`.
  - Opus, OGG Vorbis: convert audio with ffmpeg, then write the picture with `mutagen` as `METADATA_BLOCK_PICTURE`.
  - WAV: treated as having no cover support; warn that the art will be dropped.
- **FR-M3** Optionally resize cover art before embedding, using an ffmpeg scale filter. A resized picture is re-encoded to JPEG (`-c:v mjpeg`), never stream-copied, and never upscaled.
- **FR-M4** Use ID3v2.3 for MP3 when the preset requires it.

### 4.7 Output management

- **FR-O1** Output folder: same as source, or a chosen folder.
- **FR-O2** Option to mirror the source folder structure.
- **FR-O3** Filename pattern with placeholders: `{artist}`, `{album}`, `{title}`, `{track}`, `{original_name}`. Default: `{original_name}`.
- **FR-O4** If the output file exists: ask, overwrite, skip, or auto-rename (`name (1).mp3`). Default: auto-rename.
  - The core reserves every output path when jobs are queued, so two sources (`song.flac`, `song.wav`) never write to the same `song.mp3`, including in parallel runs. Collisions inside the queue are always auto-renamed.
- **FR-O5** "FAT32-safe" option: strip characters illegal in FAT32 and trim names to a safe length.
- **FR-O6** Never overwrite the source file.

### 4.8 Warnings and smart behavior

- **FR-W1** Lossy to lossy: warn that quality will degrade.
- **FR-W2** Lossy to lossless: warn that quality will not be restored and file size will grow.
- **FR-W3** Target bitrate higher than the source bitrate: warn that it gains nothing.
- **FR-W4** Skip compatible files (optional, default on). A file is compatible when it has the same codec and container as the target, the requested sample rate and channel count (or "keep"), and, for lossy targets with a bitrate setting, a source bitrate no higher than the target. Quality or VBR modes and unknown bitrates are never skipped.
- **FR-W5** Show estimated total output size before starting.
- **FR-W6** Warnings are shown before the run and can be dismissed ("don't warn again" per warning type).

### 4.9 GUI

Main window:
- **Toolbar**: add files, add folder, clear, start, cancel.
- **File list** (table): name, source format, duration, source bitrate, status, progress.
- **Settings panel**: preset selector, format, quality, sample rate, channels, output folder, filename pattern, existing-file behavior.
- **Footer**: overall progress, estimated time, warnings summary.
- **Log view**: collapsible panel with ffmpeg output for the selected job.

Other:
- Settings dialog: ffmpeg path, parallel jobs, default output folder, theme (light / dark / system).
- Drag and drop onto the window.
- Window state and last-used settings persist between sessions.
- All long operations stay off the UI thread.

## 5. Non-functional requirements

- **Performance**: UI remains responsive with 1000+ files in the queue. Scanning large folders runs in the background.
- **Reliability**: no partial or corrupt files on cancel or crash (see FR-E7).
- **Portability**: Linux first. Windows and macOS must not be blocked by design (use `pathlib`, no hardcoded paths, no shell strings).
- **Security**: never build commands with shell string concatenation. Pass arguments as a list to `subprocess`. Treat filenames as untrusted (names beginning with `-`, spaces, unicode, newlines).
- **Logging**: rotating log file in the user state directory.
- **Testability**: engine and core fully testable without a display.
- **i18n**: strings centralized so translation (English / French) can be added later.

## 6. Data models (sketch)

```python
@dataclass
class AudioInfo:
    path: Path
    codec: str
    container: str
    duration_s: float
    bitrate_kbps: int | None
    sample_rate: int
    channels: int
    bit_depth: int | None
    lossless: bool
    has_cover: bool
    tags: dict[str, str]

@dataclass
class ConvertSettings:
    format: str                    # "mp3", "aac", "flac", ...
    mode: str                      # "cbr" | "vbr" | "quality" | "lossless"
    bitrate_kbps: int | None
    quality: int | None
    sample_rate: int | None        # None = keep
    channels: int | None           # None = keep
    bit_depth: int | None
    keep_tags: bool = True
    keep_cover: bool = True
    cover_max_px: int | None = None
    id3_version: int = 3
    compression_level: int | None = None   # FLAC, 0 to 8

@dataclass
class NamingSettings:
    pattern: str = "{original_name}"
    filename_safe: bool = False    # FAT32-safe names
    if_exists: str = "rename"      # "ask" | "overwrite" | "skip" | "rename"

@dataclass
class Job:
    id: str
    source: AudioInfo
    settings: ConvertSettings
    output_path: Path
    state: str
    progress: float                # 0.0 to 1.0
    error: str | None
```

## 7. Example ffmpeg commands

MP3 CBR 256k, ID3v2.3, 44.1 kHz stereo, cover kept as is:

```
ffmpeg -hide_banner -y -i INPUT -map 0:a:0 -map 0:v:0? -c:a libmp3lame -b:a 256k \
  -ar 44100 -ac 2 -c:v copy -disposition:v attached_pic -id3v2_version 3 \
  -map_metadata 0 -progress pipe:1 -nostats OUTPUT.tmp.mp3
```

Same, with the cover limited to 500 px: replace `-c:v copy` with

```
-c:v mjpeg -vf "scale='min(500,iw)':'min(500,ih)':force_original_aspect_ratio=decrease"
```

FLAC, compression level 8:

```
ffmpeg -hide_banner -y -i INPUT -map 0:a:0 -map 0:v:0? -c:a flac -compression_level 8 \
  -c:v copy -disposition:v attached_pic -map_metadata 0 \
  -progress pipe:1 -nostats OUTPUT.tmp.flac
```

Opus, 96 kbps (cover added afterwards with `mutagen`):

```
ffmpeg -hide_banner -y -i INPUT -map 0:a:0 -c:a libopus -b:a 96k -ar 48000 \
  -map_metadata 0 -progress pipe:1 -nostats OUTPUT.tmp.opus
```

For Ogg/Opus inputs, use `-map_metadata 0:s:a:0` in any of these commands.

Notes: verify cover art handling per format with integration tests.

## 8. Error handling

| Situation | Behavior |
|---|---|
| ffmpeg not found | Block conversion, show setup instructions |
| Corrupt / unreadable input | Mark job `failed` with reason, continue queue |
| Unsupported codec in ffmpeg build | Mark `failed`, name the missing encoder |
| Output disk full / permission denied | Mark `failed`, stop queue if the cause is global |
| Cancelled by user | Kill process, remove temp output, state `cancelled` |
| Existing output file | Apply the configured policy (FR-O4) |

## 9. Testing strategy

- **Unit tests**: command builder (settings → argument list, including codec limits, Ogg/Opus tag mapping and cover handling), output name reservation, compatible-file detection, naming and sanitizing, warnings logic, preset validation, progress parser (using recorded ffmpeg output).
- **Integration tests**: convert tiny fixture files (a few seconds of sine wave in several formats) and verify the output with ffprobe (codec, bitrate range, sample rate, tags, cover art).
- **GUI tests**: minimal smoke tests (window opens, adding a file populates the list). Logic stays in core so GUI tests stay few.
- Mark ffmpeg-dependent tests so they skip cleanly if ffmpeg is absent.

## 10. Milestones

1. **M1: CLI prototype.** Convert one file through ffmpeg from Python (probe + command builder + runner).
2. **M2: Presets and batch.** Folder scanning, preset loading, sequential queue, output naming.
3. **M3: Progress and errors.** Progress parsing, cancellation, temp-file handling, error reporting, logging.
4. **M4: Metadata.** Tags and cover art preservation, ID3v2.3, cover resizing.
5. **M5: Warnings and smart features.** Lossy/lossless warnings, skip logic, size estimation, FAT32-safe names.
6. **M6: GUI.** Main window, drag and drop, settings dialog, live progress.
7. **M7: Packaging.** AppImage or pyinstaller build, README, basic user docs.

## 11. Open decisions

- [ ] **GUI toolkit**: PySide6 (modern, good threading and drag and drop) vs Tkinter + ttkbootstrap (simpler start). Default proposal: PySide6.
- [ ] **ffmpeg distribution**: require system install (simple on Linux) vs bundle binaries (friendlier on Windows, heavier, licensing to review).
- [ ] **Target audience**: personal tool for Linux only vs distributed to others (affects packaging and platform support).
- [ ] **App name and license.**
- [ ] **Cover art resizing**: via ffmpeg filter or Pillow (extra dependency).

## 12. Possible future features (out of scope for v1)

- Audio normalization (ReplayGain / loudnorm).
- Splitting albums by CUE sheet.
- Online tag lookup (MusicBrainz).
- CLI mode for scripting alongside the GUI.
- Watch-folder auto-conversion.
- Device profiles (specific car models and players).
