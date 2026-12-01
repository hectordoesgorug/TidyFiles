import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID

import pytest

from tidyfiles.media import media_conversion, media_tools
from tidyfiles.media.media_conversion import convert_audio, convert_video
from tidyfiles.media.media_tools import MediaCancelled, MediaToolError
from tidyfiles.media.repacker import ConversionStatus, RepackerOptions

_MP4 = RepackerOptions(True, 4, "MP4")
_MP3 = RepackerOptions(True, 4, "MP3")


@pytest.fixture
def media_workspace(tmp_path, monkeypatch):
    root = tmp_path / "portable tools"
    root.mkdir()
    for name in ("ffmpeg.exe", "ffprobe.exe"):
        (root / name).write_bytes(b"test executable")
    staging = tmp_path / "Área temporal"
    staging.mkdir()
    monkeypatch.setattr(media_tools, "application_directory", lambda: root)

    def version(executable, arguments, **options):
        assert arguments == ("-version",)
        return f"{executable.stem} version test\n".encode()

    monkeypatch.setattr(media_tools, "run_media_command", version)
    return root, staging


@pytest.mark.parametrize(("suffix", "target", "video", "audio", "expected"), [
    ("mkv", "MP4", "HEVC", "AC3", ("-c", "copy")),
    ("mp4", "MKV", "vp9", "flac", ("-c", "copy")),
    ("wmv", "MP4", "mpeg2video", None, ("-c", "copy")),
    ("mpeg", "MP4", "mpeg2video", "mp3", ("-c", "copy")),
    ("mpg", "MP4", "mpeg2video", "mp3", ("-c", "copy")),
    ("mkv", "MP4", "vp9", "aac",
     ("-c:v", "libx264", "-preset", "medium", "-crf", "23", "-c:a", "copy")),
    ("mkv", "MP4", "h264", "flac", ("-c:v", "copy", "-c:a", "aac", "-b:a", "128k")),
    ("mkv", "MP4", "vp9", "flac",
     ("-c:v", "libx264", "-preset", "medium", "-crf", "23", "-c:a", "aac", "-b:a", "128k")),
    ("mov", "MKV", "ffv1", "pcm_s24le",
     ("-c:v", "libx264", "-preset", "medium", "-crf", "23", "-c:a", "aac", "-b:a", "128k")),
])
def test_video_command_uses_legacy_codecs_and_auto_selection(
    media_workspace, monkeypatch, suffix, target, video, audio, expected,
):
    root, staging = media_workspace
    source = root.parent / f"Vídeo de prueba.{suffix}"
    source.write_bytes(b"original")
    streams = [{"codec_type": "video", "codec_name": video}]
    if audio is not None:
        streams.append({"codec_type": "audio", "codec_name": audio})
    streams.extend([
        {"codec_type": "video", "codec_name": "second_video"},
        {"codec_type": "subtitle", "codec_name": "subrip"},
    ])
    if audio is not None:
        streams.append({"codec_type": "audio", "codec_name": "second_audio"})
    calls = []

    def run(executable, arguments, *, timeout, cancel_check):
        calls.append((executable, arguments, timeout))
        if executable.name == "ffprobe.exe":
            return json.dumps({"streams": streams}).encode()
        Path(arguments[-1]).write_bytes(b"output")
        return b""

    monkeypatch.setattr(media_conversion, "run_media_command", run)
    result = media_conversion.convert_video(source, RepackerOptions(True, 4, target), staging)

    assert result.status is ConversionStatus.CONVERTED, result
    path = result.temporary_path
    assert path is not None and path.parent == staging and path.suffix == f".{target.lower()}"
    assert calls[0][:2] == (
        root / "ffprobe.exe",
        ("-v", "error", "-print_format", "json", "-show_streams", str(source)),
    )
    flags = ("-fflags", "+genpts+igndts") if expected == ("-c", "copy") else ()
    assert calls[1][:2] == (
        root / "ffmpeg.exe",
        ("-nostdin", "-hide_banner", "-loglevel", "error", "-y", *flags,
         "-i", str(source), *expected, "-avoid_negative_ts", "make_zero", str(path)),
    )
    assert len(calls) == 2
    assert calls[1][2] > calls[0][2] > 0
    assert path.read_bytes() == b"output" and source.read_bytes() == b"original"


@pytest.mark.parametrize(("source_suffix", "target", "expected"), [
    ("flac", "MP3", ("-codec:a", "libmp3lame", "-q:a", "0", "-map_metadata", "0",
                     "-id3v2_version", "3")),
    ("mp3", "WAV", ("-codec:a", "pcm_s16le", "-ar", "44100")),
])
def test_audio_only_conversion_uses_legacy_parameters(
    media_workspace, monkeypatch, source_suffix, target, expected,
):
    root, staging = media_workspace
    (root / "ffprobe.exe").unlink()
    source = root.parent / f"Áudio de prueba.{source_suffix}"
    source.write_bytes(b"original")

    def run(executable, arguments, **options):
        output = Path(arguments[-1])
        assert executable == root / "ffmpeg.exe"
        assert output.parent == staging and output.suffix == f".{target.lower()}"
        assert arguments == (
            "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(source), *expected, str(output),
        )
        output.write_bytes(b"output")
        return b""

    monkeypatch.setattr(media_conversion, "run_media_command", run)
    result = media_conversion.convert_audio(source, RepackerOptions(True, 4, target), staging)

    assert result.status is ConversionStatus.CONVERTED, result
    assert source.read_bytes() == b"original"


@pytest.mark.parametrize(("category", "filename", "enabled", "target", "status"), [
    ("video", "clip.mkv", False, "MP4", ConversionStatus.SKIPPED),
    ("audio", "track.flac", False, "MP3", ConversionStatus.SKIPPED),
    ("video", "clip.MP4", True, "MP4", ConversionStatus.SKIPPED),
    ("audio", "track.MP3", True, "MP3", ConversionStatus.SKIPPED),
    ("video", "clip.mp4", True, "AVI", ConversionStatus.FAILED),
    ("audio", "track.flac", True, "OGG", ConversionStatus.FAILED),
    ("video", "clip.flac", True, "MP4", ConversionStatus.SKIPPED),
    ("audio", "track.aiff", True, "MP3", ConversionStatus.SKIPPED),
])
def test_ineligible_sources_do_not_touch_files(
    media_workspace, monkeypatch, category, filename, enabled, target, status,
):
    root, staging = media_workspace

    def unexpected(**options):
        pytest.fail("Ineligible conversion checked media tools")

    monkeypatch.setattr(media_conversion, "check_media_tools", unexpected)
    convert = convert_video if category == "video" else convert_audio
    result = convert(root.parent / filename, RepackerOptions(enabled, 4, target), staging)

    assert result.status is status
    assert result.temporary_path is None and not list(staging.iterdir())


@pytest.mark.parametrize(("missing", "detail"), [
    ("ffmpeg.exe", "Portable ffmpeg unavailable: Missing"),
    ("ffprobe.exe", "Portable ffprobe unavailable: Missing"),
])
def test_missing_portable_tools_are_dependency_errors(media_workspace, missing, detail):
    root, staging = media_workspace
    (root / missing).unlink()
    source = root.parent / "video.mkv"
    source.write_bytes(b"original")

    result = media_conversion.convert_video(source, _MP4, staging)

    assert result.status is ConversionStatus.FAILED and detail in result.detail
    assert source.read_bytes() == b"original" and not list(staging.iterdir())


@pytest.mark.parametrize("inaccessible", [False, True])
def test_missing_or_inaccessible_source(media_workspace, inaccessible):
    root, staging = media_workspace
    source = root.parent / "clip.mkv"
    if inaccessible:
        source.mkdir()

    result = media_conversion.convert_video(source, _MP4, staging)

    assert result.status is ConversionStatus.FAILED
    assert "Cannot open source media" in result.detail and not list(staging.iterdir())


@pytest.mark.parametrize("probe", [b"invalid JSON", b'{"streams": []}', None])
def test_failed_codec_inspection_leaves_no_output(media_workspace, monkeypatch, probe):
    root, staging = media_workspace
    source = root.parent / "clip.mkv"
    source.write_bytes(b"original")

    def run(executable, arguments, **options):
        assert executable == root / "ffprobe.exe"
        if probe is None:
            raise MediaToolError("ffprobe exited with code 1: invalid data")
        return probe

    monkeypatch.setattr(media_conversion, "run_media_command", run)
    result = media_conversion.convert_video(source, _MP4, staging)

    assert result.status is ConversionStatus.FAILED
    assert "Cannot inspect video codecs" in result.detail
    assert source.read_bytes() == b"original" and not list(staging.iterdir())


@pytest.mark.parametrize(("error", "detail", "partial", "fail_cleanup"), [
    (OSError("simulated process start failure"), "process start failure", False, False),
    (MediaToolError("FFmpeg exited with code 1: invalid media"), "invalid media", True, False),
    (MediaToolError("ffmpeg.exe timed out"), "timed out", True, False),
    (MediaCancelled(), "interrupted", True, False),
    (MediaToolError("No space left on device"), "No space left", True, True),
    (None, "empty temporary output", False, False),
])
def test_failed_process_cleans_only_reserved_output(
    media_workspace, monkeypatch, error, detail, partial, fail_cleanup,
):
    root, staging = media_workspace
    source = root.parent / "track.flac"
    source.write_bytes(b"original")
    unrelated = staging / "keep.mp3"
    unrelated.write_bytes(b"keep")

    def run(executable, arguments, **options):
        if partial:
            Path(arguments[-1]).write_bytes(b"partial")
        if error is not None:
            raise error
        return b""

    def deny_cleanup(*args):
        raise PermissionError("simulated cleanup denial")

    monkeypatch.setattr(media_conversion, "run_media_command", run)
    if fail_cleanup:
        monkeypatch.setattr(media_conversion, "remove_file", deny_cleanup)
    result = media_conversion.convert_audio(source, _MP3, staging)

    assert result.status is ConversionStatus.FAILED and detail in result.detail
    assert source.read_bytes() == b"original" and unrelated.read_bytes() == b"keep"
    if fail_cleanup:
        assert result.cleanup_error == "simulated cleanup denial"
        assert result.temporary_path is not None
        assert result.temporary_path.read_bytes() == b"partial"
    else:
        assert result.cleanup_error is None and result.temporary_path is None
        assert list(staging.iterdir()) == [unrelated]


@pytest.mark.parametrize("late_collision", [False, True])
def test_existing_unrelated_output_is_preserved(media_workspace, monkeypatch, late_collision):
    root, staging = media_workspace
    source = root.parent / "track.flac"
    source.write_bytes(b"original")
    identifier = UUID(int=1)
    unrelated = staging / f"audio-{identifier.hex}.mp3"
    monkeypatch.setattr(media_conversion, "uuid4", lambda: identifier)
    if late_collision:
        open_relative = media_conversion._open_relative

        def create_after_observation(parent, name, access, share, *, create):
            unrelated.write_bytes(b"unrelated")
            return open_relative(parent, name, access, share, create=create)

        monkeypatch.setattr(media_conversion, "_open_relative", create_after_observation)
    else:
        unrelated.write_bytes(b"unrelated")
    result = media_conversion.convert_audio(source, _MP3, staging)

    assert result.status is ConversionStatus.FAILED
    assert "Cannot create temporary media output" in result.detail
    assert result.temporary_path is None and unrelated.read_bytes() == b"unrelated"
    assert source.read_bytes() == b"original"


def test_staging_must_already_exist(media_workspace):
    root, staging = media_workspace
    source = root.parent / "track.flac"
    source.write_bytes(b"original")
    result = media_conversion.convert_audio(source, _MP3, staging / "missing")

    assert result.status is ConversionStatus.FAILED
    assert "Cannot create temporary media output" in result.detail
    assert source.read_bytes() == b"original" and not list(staging.iterdir())


def test_concurrent_outputs_stay_independently_pinned(media_workspace, monkeypatch):
    root, staging = media_workspace
    source = root.parent / "track.flac"
    source.write_bytes(b"original")

    def run(executable, arguments, **options):
        path = Path(arguments[-1])
        with pytest.raises(PermissionError):
            path.unlink()
        path.write_bytes(b"output")
        return b""

    monkeypatch.setattr(media_conversion, "run_media_command", run)
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(convert_audio, source, _MP3, staging) for _ in range(8)]
        results = [job.result() for job in jobs]

    assert all(result.status is ConversionStatus.CONVERTED for result in results), results
    assert len({result.temporary_path for result in results}) == 8
    assert source.read_bytes() == b"original"
