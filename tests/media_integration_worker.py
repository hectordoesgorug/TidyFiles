"""Opt-in integration tests for user-provided portable media tools."""

from __future__ import annotations

import hashlib
import json
import shutil
import wave
from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image
from repacker_acceptance_fixtures import build_fixtures
from test_perceptual_analysis import _SETTINGS, _collection
from test_repack_executor import _combined_preflight, _execute_combined

import tidyfiles.media.media_tools as media
from tidyfiles.analysis.perceptual_analysis import (
    SAMPLE_PERCENTAGES,
    PerceptualAnalyzer,
    perceptual_similarity,
)
from tidyfiles.analysis.verification import IntegrityVerifier, VerificationStatus
from tidyfiles.config import default_config, get_repacker_preferences
from tidyfiles.media.media_conversion import convert_audio, convert_video
from tidyfiles.media.media_metadata import MediaCells, MediaMetadataProbe
from tidyfiles.media.media_tools import MediaCancelled, MediaToolError
from tidyfiles.media.repacker import ConversionStatus, RepackerOptions
from tidyfiles.operations.modifying_jobs import ModifyingJobCoordinator
from tidyfiles.operations.repack_executor import RepackExecutor, RepackOutcome
from tidyfiles.storage import application_directory
from tidyfiles.transactions.transaction_journal import JournalStore


def test_acceptance_fixtures_run_video_only_and_include_corruption_evidence(local_tools, tmp_path):
    _, tools = local_tools
    assert tools.ffmpeg.path is not None and tools.ffprobe.path is not None
    root = tmp_path / "fixtures"
    build_fixtures(root, tools.ffmpeg.path)
    media_root = root / "media"
    expected = {
        "Copy.mkv": ("mpeg4", "aac"), "VideoEncode.mkv": ("h264", "aac"),
        "AudioEncode.mkv": ("mpeg4", "aac"), "Silent.mkv": ("mpeg4",),
        "Legacy.mpg": ("mpeg2video",),
    }
    unchanged = (media_root / "photos" / "Holiday.png", media_root / "audio" / "Lossless.flac",
                 media_root / "video" / "KeepMp4.mp4")
    originals = tuple(path.read_bytes() for path in unchanged)
    snapshot = _collection(*unchanged, *(
        media_root / "video" / name for name in expected
    )).snapshot()
    portable, local = tmp_path / "portable", tmp_path / "local"
    portable.mkdir()
    local.mkdir()
    store = JournalStore(app_dir=portable, local_app_data=local)
    defaults = get_repacker_preferences(default_config())
    preferences = replace(defaults, video=replace(defaults.video, enabled=True))

    result = RepackExecutor(ModifyingJobCoordinator(), store).execute(snapshot, preferences)

    assert not result.recovery_required and not store.discover().transactions, result
    for row in result.entries:
        source = Path(row.source_path)
        if source.name in expected:
            assert row.outcome is RepackOutcome.INSTALLED and not source.exists(), result
            assert row.output_path == str(source.with_suffix(".mp4"))
            output = _inspect_output(tools.ffprobe.path, source.with_suffix(".mp4"))
            assert tuple(stream["codec_name"] for stream in output["streams"]) == (
                expected[source.name]
            )
        else:
            assert row.outcome is RepackOutcome.SKIPPED
    assert tuple(path.read_bytes() for path in unchanged) == originals
    corrupt = root / "duplicates" / "03_Corrupt.png"
    (result,) = IntegrityVerifier().verify(_collection(corrupt).snapshot().entries, tools.ffprobe)
    assert result.status is VerificationStatus.CORRUPTED, result


@pytest.mark.parametrize("audio_only", [False, True])
def test_real_repack_batch_and_verified_retirement(local_tools, tmp_path, audio_only):
    _, tools = local_tools
    assert tools.ffmpeg.path is not None and tools.ffprobe.path is not None
    portable = tmp_path / "portable"
    local = tmp_path / "local"
    portable.mkdir()
    local.mkdir()
    store = JournalStore(app_dir=portable, local_app_data=local)
    audio = tmp_path / "tone.flac"
    video = tmp_path / "clip.mkv"
    photo = tmp_path / "photo.png"
    invalid = tmp_path / "invalid.flac"
    invalid.write_bytes(b"invalid input")
    with Image.new("RGB", (24, 12), "green") as image:
        image.save(photo)
    _create_video(tools.ffmpeg.path, video, "testsrc2=s=64x48:r=5:d=1")
    media.run_media_command(
        tools.ffmpeg.path,
        ("-v", "error", "-f", "lavfi", "-i", "sine=sample_rate=48000:duration=1",
         "-c:a", "flac", str(audio)), timeout=15,
    )
    default = get_repacker_preferences(default_config())
    preferences = replace(
        default, audio=replace(default.audio, enabled=True),
        photo=replace(default.photo, enabled=not audio_only),
        video=replace(default.video, enabled=not audio_only),
    )
    progress = []

    result = RepackExecutor(ModifyingJobCoordinator(), store).execute(
        _collection(audio, invalid, video, photo).snapshot(), preferences, progress=progress.append,
    )

    assert not result.recovery_required, result
    by_name = {Path(row.source_path).name: row for row in result.entries}
    assert by_name[invalid.name].outcome is RepackOutcome.CONVERSION_FAILED
    assert invalid.read_bytes() == b"invalid input"
    assert by_name[audio.name].outcome is RepackOutcome.INSTALLED and not audio.exists()
    assert _inspect_output(tools.ffprobe.path, audio.with_suffix(".mp3"))["format"][
        "format_name"
    ] == "mp3"
    if audio_only:
        assert photo.exists() and video.exists()
        assert [item.category for item in progress] == ["audio", "audio"]
    else:
        assert not photo.exists() and not video.exists()
        assert [item.category for item in progress] == ["photo", "video", "audio", "audio"]
        assert _inspect_output(tools.ffprobe.path, video.with_suffix(".mp4"))["streams"][0][
            "codec_name"
        ] == "mpeg4"
        with Image.open(photo.with_suffix(".jpg")) as image:
            image.load()
            assert image.format == "JPEG" and image.size == (24, 12)
    assert not list(tmp_path.glob(".tidyfiles-*")) and not store.discover().transactions


@pytest.mark.parametrize("audio_only", [False, True])
def test_real_combined_batch_uses_final_names_and_retires_originals(local_tools, tmp_path,
                                                                    audio_only):
    _, tools = local_tools
    assert tools.ffmpeg.path is not None and tools.ffprobe.path is not None
    portable, local = tmp_path / "portable", tmp_path / "local"
    portable.mkdir()
    local.mkdir()
    store = JournalStore(app_dir=portable, local_app_data=local)
    audio, video, photo = (tmp_path / name for name in ("tone.flac", "clip.mkv", "photo.png"))
    with Image.new("RGB", (24, 12), "green") as image:
        image.save(photo)
    _create_video(tools.ffmpeg.path, video, "testsrc2=s=64x48:r=5:d=1")
    media.run_media_command(
        tools.ffmpeg.path, ("-v", "error", "-f", "lavfi", "-i", "sine=duration=1",
                            "-c:a", "flac", str(audio)), timeout=15,
    )
    default = get_repacker_preferences(default_config())
    preferences = replace(
        default, photo=replace(default.photo, enabled=not audio_only),
        video=replace(default.video, enabled=not audio_only),
        audio=replace(default.audio, enabled=True),
    )
    snapshot = _collection(audio, video, photo).snapshot()
    preflight = _combined_preflight(snapshot, preferences, "Final_<Name>_<Ext>.<Ext>")
    executor = RepackExecutor(ModifyingJobCoordinator(), store)

    result = _execute_combined(executor, snapshot, preferences, preflight)

    assert not result.recovery_required, result
    names = {Path(row.output_path).name: row.outcome for row in result.entries}
    other = RepackOutcome.RENAMED if audio_only else RepackOutcome.INSTALLED
    assert names == {
        "Final_tone_flac.mp3": RepackOutcome.INSTALLED,
        ("Final_clip_mkv.mkv" if audio_only else "Final_clip_mkv.mp4"): other,
        ("Final_photo_png.png" if audio_only else "Final_photo_png.jpg"): other,
    }
    assert not any(path.exists() for path in (audio, video, photo))
    assert _inspect_output(tools.ffprobe.path, tmp_path / "Final_tone_flac.mp3")[
        "streams"
    ][0]["codec_name"] == "mp3"
    if not audio_only:
        assert _inspect_output(tools.ffprobe.path, tmp_path / "Final_clip_mkv.mp4")[
            "streams"
        ][0]["codec_name"] == "mpeg4"
        with Image.open(tmp_path / "Final_photo_png.jpg") as image:
            image.load()
            assert image.format == "JPEG"
    assert not list(tmp_path.glob(".tidyfiles-*")) and not store.discover().transactions


@pytest.mark.parametrize(("muxer", "suffix", "target"), [
    ("mov", ".mp4", "MP4"), ("mp4", ".mp4", "MP4"), ("matroska", ".mkv", "MKV"),
    ("webm", ".mkv", "MKV"),
])
def test_strict_output_verifier_distinguishes_container_aliases(
    local_tools, tmp_path, muxer, suffix, target,
):
    from tidyfiles.operations.destination_observation import WindowsPathObserver

    _, tools = local_tools
    assert tools.ffmpeg.path is not None
    path = tmp_path / f"staged{suffix}"
    media.run_media_command(
        tools.ffmpeg.path,
        ("-v", "error", "-f", "lavfi", "-i", "testsrc2=s=64x48:r=5:d=1",
         "-c:v", "libvpx" if muxer == "webm" else "mpeg4", "-f", muxer, str(path)),
        timeout=15,
    )
    observed = WindowsPathObserver(capture_identity=True)(str(path))
    status, detail = IntegrityVerifier().check_converted_output(
        str(path), suffix, target, observed, tools.ffprobe,
    )
    expected = VerificationStatus.VERIFIED if muxer in {"mp4", "matroska"} else (
        VerificationStatus.UNSUPPORTED
    )
    assert status is expected, detail


@pytest.fixture
def local_tools():
    root = application_directory()
    if root is None or not all((root / name).is_file() for name in ("ffmpeg.exe", "ffprobe.exe")):
        pytest.skip("Supply the portable FFmpeg and FFprobe pair to run real-media integration")
    tools = media.check_media_tools()
    assert tools.video_ready and tools.is_current(), tools
    return root, tools


def _create_video(ffmpeg: Path, output: Path, *inputs: str) -> None:
    arguments = (
        "-v", "error", "-nostdin",
        *(argument for source in inputs for argument in ("-f", "lavfi", "-i", source)),
        *(("-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0") if len(inputs) == 2 else ()),
        "-c:v", "mpeg4", "-threads", "1", str(output),
    )
    media.run_media_command(ffmpeg, arguments, timeout=15)


def _inspect_output(ffprobe: Path, path: Path):
    return json.loads(media.run_media_command(
        ffprobe, ("-v", "error", "-of", "json", "-show_streams", "-show_format", str(path)),
        timeout=15,
    ))


@pytest.mark.parametrize(
    ("source_suffix", "target", "video", "audio", "expected"),
    [
        ("mkv", "MP4", "mpeg4", "aac", ("mpeg4", "aac")),
        ("mp4", "MKV", "mpeg4", "aac", ("mpeg4", "aac")),
        ("mkv", "MP4", "ffv1", "aac", ("h264", "aac")),
        ("mkv", "MP4", "mpeg4", "flac", ("mpeg4", "aac")),
        ("mkv", "MP4", "ffv1", "flac", ("h264", "aac")),
        ("mkv", "MP4", "mpeg4", None, ("mpeg4",)),
    ],
)
def test_real_video_conversion(
    local_tools, tmp_path, source_suffix, target, video, audio, expected,
):
    _, tools = local_tools
    assert tools.ffmpeg.path is not None and tools.ffprobe.path is not None
    source = tmp_path / f"Vídeo de prueba.{source_suffix}"
    staging = tmp_path / "Área temporal"
    staging.mkdir()
    audio_arguments = () if audio is None else (
        "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:a", audio,
    )
    media.run_media_command(
        tools.ffmpeg.path,
        ("-v", "error", "-f", "lavfi", "-i", "testsrc2=s=64x48:r=5:d=1",
         *audio_arguments, "-c:v", video, "-threads", "1", str(source)),
        timeout=15,
    )
    before = source.read_bytes()

    result = convert_video(source, RepackerOptions(True, 4, target), staging)

    assert result.status is ConversionStatus.CONVERTED, result
    assert result.temporary_path is not None
    assert result.temporary_path.suffix == f".{target.lower()}"
    output = _inspect_output(tools.ffprobe.path, result.temporary_path)
    assert ("mp4" if target == "MP4" else "matroska") in output["format"]["format_name"].split(",")
    assert tuple(stream["codec_name"] for stream in output["streams"]) == expected
    assert source.read_bytes() == before


@pytest.mark.parametrize(("source_format", "source_codec", "target", "target_codec"), [
    ("flac", "flac", "MP3", "mp3"), ("mp3", "libmp3lame", "WAV", "pcm_s16le"),
])
def test_real_audio_conversion(
    local_tools, tmp_path, source_format, source_codec, target, target_codec,
):
    _, tools = local_tools
    assert tools.ffmpeg.path is not None and tools.ffprobe.path is not None
    source = tmp_path / f"Áudio de prueba.{source_format}"
    staging = tmp_path / "Área temporal"
    staging.mkdir()
    media.run_media_command(
        tools.ffmpeg.path,
        ("-v", "error", "-f", "lavfi", "-i", "sine=sample_rate=48000:duration=1",
         "-c:a", source_codec, str(source)), timeout=15,
    )
    before = source.read_bytes()

    result = convert_audio(source, RepackerOptions(True, 4, target), staging)

    assert result.status is ConversionStatus.CONVERTED, result
    assert result.temporary_path is not None
    assert result.temporary_path.suffix == f".{target.lower()}"
    output = _inspect_output(tools.ffprobe.path, result.temporary_path)
    assert output["format"]["format_name"] == target.lower()
    stream = output["streams"][0]
    assert stream["codec_name"] == target_codec
    if target == "WAV":
        assert stream["sample_rate"] == "44100" and stream["sample_fmt"] == "s16"
    assert source.read_bytes() == before


@pytest.mark.parametrize(("convert", "suffix", "target", "phase"), [
    (convert_video, ".mkv", "MP4", "Cannot inspect video codecs"),
    (convert_audio, ".flac", "MP3", "Cannot convert media"),
])
def test_invalid_media_keeps_original_and_leaves_no_output(
    local_tools, tmp_path, convert, suffix, target, phase,
):
    source = tmp_path / f"invalid{suffix}"
    source.write_bytes(b"not a media file")
    staging = tmp_path / "stage"
    staging.mkdir()

    result = convert(source, RepackerOptions(True, 4, target), staging)

    assert result.status is ConversionStatus.FAILED and phase in result.detail
    assert source.read_bytes() == b"not a media file"
    assert result.temporary_path is None and not list(staging.iterdir())


def test_real_video_verification_and_missing_probe(local_tools, tmp_path):
    _, tools = local_tools
    assert tools.ffmpeg.path is not None
    good, truncated = tmp_path / "good.mp4", tmp_path / "truncated.mp4"
    _create_video(tools.ffmpeg.path, good, "testsrc2=s=64x48:r=5:d=1")
    contents = good.read_bytes()
    assert contents[4:8] == b"ftyp"
    truncated.write_bytes(contents[:int.from_bytes(contents[:4], "big")])
    entries = _collection(good, truncated).snapshot().entries
    verifier = IntegrityVerifier()
    verified, corrupt = verifier.verify(entries, tools.ffprobe)
    assert verified.status is VerificationStatus.VERIFIED, verified
    assert corrupt.status is VerificationStatus.CORRUPTED, corrupt
    assert "moov" in corrupt.reason
    assert all(
        result.status is VerificationStatus.UNSUPPORTED for result in verifier.verify(entries, None)
    )
    assert good.read_bytes() == contents and truncated.stat().st_size < len(contents)


def test_real_audio_container_verification(local_tools, tmp_path):
    _, tools = local_tools
    assert tools.ffmpeg.path is not None
    wav, empty, bad, truncated, mp3, flac, aac, mislabeled = (
        tmp_path / name for name in (
            "tone.wav", "empty.wav", "bad.wav", "truncated.wav", "tone.mp3", "tone.flac",
            "tone.aac", "mislabeled.wav",
        )
    )
    for path, frames in ((wav, bytes(1600)), (empty, b"")):
        with wave.open(str(path), "wb") as stream:
            stream.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            stream.writeframes(frames)
    bad.write_bytes(b"INVALID WAV HEADER\x00")
    truncated.write_bytes(wav.read_bytes()[:-16])
    for path in (mp3, flac, aac):
        media.run_media_command(
            tools.ffmpeg.path,
            ("-v", "error", "-i", str(wav), "-ar", "44100", str(path)),
            timeout=15,
        )
    shutil.copyfile(mp3, mislabeled)
    paths = (wav, empty, bad, truncated, mp3, flac, aac, mislabeled)
    contents = {path: path.read_bytes() for path in paths}
    entries = _collection(*paths).snapshot().entries
    checked = IntegrityVerifier().verify(entries, tools.ffprobe)
    results = {row.entry.original_filename: row for row in checked}
    for path in paths:
        expected = (
            VerificationStatus.CORRUPTED if path in {bad, truncated}
            else VerificationStatus.VERIFIED
        )
        assert results[path.name].status is expected, results[path.name]
        assert path.read_bytes() == contents[path]
    assert "signature" in results[bad.name].reason
    assert "size" in results[truncated.name].reason


@pytest.mark.parametrize("duration,rate", [(0.5, 2), (0.6, 5), (6, 10), (12, 10)])
def test_real_version_duration_and_frames_at_all_positions(
    local_tools, tmp_path, monkeypatch, duration, rate
):
    root, tools = local_tools
    monkeypatch.chdir(tmp_path)
    assert media.check_media_tools() == tools
    assert tools.ffmpeg.path is not None and tools.ffmpeg.path.parent == root
    print(f"Real versions: FFmpeg {tools.ffmpeg.version}, FFprobe {tools.ffprobe.version}")
    first, second = tmp_path / "a.mp4", tmp_path / "b.mp4"
    _create_video(tools.ffmpeg.path, first, f"testsrc2=s=64x48:r={rate}:d={duration}")
    shutil.copyfile(first, second)
    original = {path: hashlib.sha256(path.read_bytes()).digest() for path in (first, second)}
    snapshot = _collection(first, second).snapshot()
    result = PerceptualAnalyzer().analyze(snapshot, _SETTINGS, tools=tools)
    a, b = result.files
    assert all(file.problem is None for file in result.files), result.files
    assert tuple(sample.percent for sample in a.frames) == SAMPLE_PERCENTAGES
    assert [sample.seconds for sample in a.frames] == pytest.approx(
        [duration * percent / 100 for percent in SAMPLE_PERCENTAGES]
    )
    assert perceptual_similarity(a, b) == 100 and len(result.groups) == 1
    assert {path: hashlib.sha256(path.read_bytes()).digest() for path in original} == original
    assert set(tmp_path.iterdir()) == set(original)


def test_real_videos_with_same_intro_diverge_in_later_samples(local_tools, tmp_path):
    _, tools = local_tools
    ffmpeg = tools.ffmpeg.path
    assert ffmpeg is not None
    first, second = tmp_path / "a.mp4", tmp_path / "b.mp4"
    intro = "testsrc2=s=96x64:r=10:d=2"
    _create_video(ffmpeg, first, intro, "testsrc2=s=96x64:r=10:d=10")
    _create_video(ffmpeg, second, intro, "smptebars=s=96x64:r=10:d=10")

    snapshot = _collection(first, second).snapshot()
    result = PerceptualAnalyzer().analyze(snapshot, _SETTINGS, tools=tools)
    a, b = result.files
    assert not a.problem and not b.problem
    assert a.frames[0].hash_value == b.frames[0].hash_value
    assert all(x.hash_value != y.hash_value for x, y in zip(a.frames[1:], b.frames[1:]))
    similarity = perceptual_similarity(a, b)
    assert similarity is not None and similarity < 80 and not result.groups


@pytest.mark.parametrize("cancel", [False, True])
def test_real_ffmpeg_timeout_and_cancellation_reap_child(local_tools, monkeypatch, cancel):
    _, tools = local_tools
    ffmpeg = tools.ffmpeg.path
    assert ffmpeg is not None
    children = []
    checks = 0
    popen = media.subprocess.Popen

    def track(*args, **kwargs):
        child = popen(*args, **kwargs)
        children.append(child)
        return child

    def should_cancel():
        nonlocal checks
        checks += 1
        return checks == 3

    monkeypatch.setattr(media.subprocess, "Popen", track)
    with pytest.raises(MediaCancelled if cancel else MediaToolError):
        media.run_media_command(
            ffmpeg, ("-v", "error", "-re", "-f", "lavfi", "-i", "testsrc2=s=32x32",
                     "-t", "30", "-f", "null", "-"),
            timeout=5 if cancel else 0.2,
            cancel_check=should_cancel if cancel else None,
        )
    assert len(children) == 1 and children[0].poll() is not None


def test_real_import_into_disposable_portable_root_preserves_supplied_executables(
    local_tools, tmp_path, monkeypatch
):
    original_root, original = local_tools
    target = tmp_path / "app"
    target.mkdir()
    monkeypatch.setattr(media, "application_directory", lambda: target)
    imported = media.import_media_tools(original_root, media.plan_media_import())
    assert imported.video_ready and imported.is_current()
    assert imported.ffmpeg.version == original.ffmpeg.version
    assert imported.ffprobe.version == original.ffprobe.version
    assert original.is_current()
    assert sorted(path.name for path in target.iterdir()) == ["ffmpeg.exe", "ffprobe.exe"]


def test_real_video_resolution_and_audio_duration(local_tools, tmp_path):
    _, tools = local_tools
    ffmpeg = tools.ffmpeg.path
    assert ffmpeg is not None
    video, audio = tmp_path / "video.mp4", tmp_path / "audio.wav"
    _create_video(ffmpeg, video, "testsrc2=s=96x64:r=10:d=2")
    media.run_media_command(
        ffmpeg, ("-v", "error", "-f", "lavfi", "-i", "sine=duration=3", str(audio)), timeout=10,
    )
    rows = {}
    MediaMetadataProbe().read(
        _collection(video, audio).snapshot().entries, tools.ffprobe,
        cancelled=lambda: False,
        publish=lambda entry, cells: rows.__setitem__(entry.original_filename, cells),
    )
    assert rows == {video.name: MediaCells("96x64", "0:02"), audio.name: MediaCells("", "0:03")}
