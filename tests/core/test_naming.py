from pathlib import Path

from audioforge.core.models import AudioInfo, NamingSettings
from audioforge.core.naming import OutputNameResolver, sanitize_filename


def _audio(path: Path, tags: dict[str, str] | None = None) -> AudioInfo:
    return AudioInfo(
        path=path,
        codec="flac",
        container="flac",
        duration_s=1.0,
        bitrate_kbps=1000,
        sample_rate=44100,
        channels=2,
        bit_depth=16,
        lossless=True,
        has_cover=False,
        tags=tags or {},
    )


def test_placeholders_and_target_extension(tmp_path) -> None:
    source = tmp_path / "01 - Original.flac"
    info = _audio(source, {"artist": "An Artist", "album": "An Album", "title": "A Track"})
    naming = NamingSettings(pattern="{track} - {artist} - {title}")

    resolver = OutputNameResolver()
    resolution = resolver.resolve(info, tmp_path, naming, "mp3", track="01")

    assert resolution.path == tmp_path / "01 - An Artist - A Track.mp3"
    assert resolution.action == "create"


def test_original_name_default(tmp_path) -> None:
    source = tmp_path / "My Song.wav"

    resolution = OutputNameResolver().resolve(
        _audio(source), tmp_path, NamingSettings(), "flac"
    )

    assert resolution.path == tmp_path / "My Song.flac"


def test_fat32_sanitize_removes_illegal_characters_and_trims() -> None:
    name = sanitize_filename('bad<>:"\\/|?*name.' + "x" * 300, filename_safe=True)

    assert "<" not in name
    assert ":" not in name
    assert len(name) <= 255


def test_queue_collisions_auto_rename(tmp_path) -> None:
    first_source = tmp_path / "song.flac"
    second_source = tmp_path / "song.wav"
    resolver = OutputNameResolver()

    first = resolver.resolve(_audio(first_source), tmp_path, NamingSettings(), "mp3")
    second = resolver.resolve(_audio(second_source), tmp_path, NamingSettings(), "mp3")

    assert first.path == tmp_path / "song.mp3"
    assert second.path == tmp_path / "song (1).mp3"


def test_existing_file_rename_policy(tmp_path) -> None:
    source = tmp_path / "source.flac"
    existing = tmp_path / "source.mp3"
    existing.write_bytes(b"existing")

    resolution = OutputNameResolver().resolve(
        _audio(source), tmp_path, NamingSettings(if_exists="rename"), "mp3"
    )

    assert resolution.path == tmp_path / "source (1).mp3"
    assert resolution.action == "rename"


def test_existing_file_overwrite_policy(tmp_path) -> None:
    source = tmp_path / "source.flac"
    existing = tmp_path / "source.mp3"
    existing.write_bytes(b"existing")

    resolution = OutputNameResolver().resolve(
        _audio(source), tmp_path, NamingSettings(if_exists="overwrite"), "mp3"
    )

    assert resolution.path == existing
    assert resolution.action == "overwrite"


def test_existing_file_skip_policy(tmp_path) -> None:
    source = tmp_path / "source.flac"
    (tmp_path / "source.mp3").write_bytes(b"existing")

    resolution = OutputNameResolver().resolve(
        _audio(source), tmp_path, NamingSettings(if_exists="skip"), "mp3"
    )

    assert resolution.action == "skip"


def test_never_overwrites_source_file(tmp_path) -> None:
    source = tmp_path / "song.flac"
    source.write_bytes(b"source")

    resolution = OutputNameResolver().resolve(
        _audio(source), tmp_path, NamingSettings(if_exists="overwrite"), "flac"
    )

    assert resolution.path != source
    assert resolution.action == "rename"


def test_mirrors_source_folder(tmp_path) -> None:
    source_root = tmp_path / "source"
    album_folder = source_root / "Artist" / "Album"
    album_folder.mkdir(parents=True)
    source = album_folder / "song.flac"

    resolution = OutputNameResolver().resolve(
        _audio(source),
        tmp_path / "output",
        NamingSettings(),
        "mp3",
        source_root=source_root,
        mirror_structure=True,
    )

    assert resolution.path == tmp_path / "output" / "Artist" / "Album" / "song.mp3"


def test_repeated_queue_collisions_use_sequential_names(tmp_path) -> None:
    resolver = OutputNameResolver()

    first = resolver.resolve(_audio(tmp_path / "a.flac"), tmp_path, NamingSettings(), "mp3")
    second = resolver.resolve(_audio(tmp_path / "b.flac"), tmp_path, NamingSettings(pattern="{original_name}"), "mp3")

    assert first.path == tmp_path / "a.mp3"
    assert second.path == tmp_path / "b.mp3"

    third = resolver.resolve(_audio(tmp_path / "a.wav"), tmp_path, NamingSettings(pattern="a"), "mp3")
    fourth = resolver.resolve(_audio(tmp_path / "c.wav"), tmp_path, NamingSettings(pattern="a"), "mp3")

    assert third.path == tmp_path / "a (1).mp3"
    assert fourth.path == tmp_path / "a (2).mp3"
