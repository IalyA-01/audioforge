import shutil
import subprocess

import pytest

from pathlib import Path

from audioforge.core.scanner import scan_files, scan_folder


def _fake_probe(path: Path):
    if path.name.startswith("corrupt"):
        raise RuntimeError("not audio")
    return object()


def test_scan_folder_nonrecursive(tmp_path) -> None:
    (tmp_path / "one.mp3").write_bytes(b"x")
    (tmp_path / "two.flac").write_bytes(b"x")
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "three.wav").write_bytes(b"x")

    result = scan_folder(tmp_path, recursive=False, probe=_fake_probe)

    assert [item.path for item in result.accepted] == [
        tmp_path / "one.mp3",
        tmp_path / "two.flac",
    ]
    assert result.rejected == []


def test_scan_folder_recursive_and_rejects_unknown_extension(tmp_path) -> None:
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "three.opus").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("no")

    result = scan_folder(tmp_path, recursive=True, probe=_fake_probe)

    assert [item.path for item in result.accepted] == [nested / "three.opus"]
    assert result.rejected == [tmp_path / "notes.txt"]


def test_scan_files_deduplicates_paths(tmp_path) -> None:
    source = tmp_path / "song.mp3"
    source.write_bytes(b"x")

    result = scan_files([source, source], probe=_fake_probe)

    assert [item.path for item in result.accepted] == [source]


def test_corrupt_candidate_is_rejected(tmp_path) -> None:
    corrupt = tmp_path / "corrupt.mp3"
    corrupt.write_bytes(b"bad")

    result = scan_files([corrupt], probe=_fake_probe)

    assert result.accepted == []
    assert result.rejected == [corrupt]


@pytest.mark.ffmpeg
@pytest.mark.skipif(shutil.which("ffprobe") is None, reason="ffprobe is not installed")
def test_scan_folder_uses_real_ffprobe(tmp_path) -> None:
    source = tmp_path / "tone.wav"
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
            "-i", "sine=frequency=440:duration=1", "-y", str(source),
        ],
        check=True,
    )

    result = scan_folder(tmp_path)

    assert len(result.accepted) == 1
    assert result.accepted[0].path == source.resolve()
    assert result.accepted[0].info.codec == "pcm_s16le"
