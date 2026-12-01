"""Convert one video or audio file to an owned Windows staging file."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

from tidyfiles.filesystem.windows_cleanup import remove_file
from tidyfiles.filesystem.windows_rename import (
    _handle_metadata,
    _open_parent,
    _open_relative,
    _raise_status,
)
from tidyfiles.media.media_tools import (
    MediaCancelled,
    MediaTool,
    MediaToolError,
    check_media_tools,
    run_media_command,
)
from tidyfiles.media.repacker import (
    REPACKER_OUTPUT_EXTENSIONS,
    ConversionResult,
    ConversionStatus,
    RepackerOptions,
    conversion_output_path,
    repack_target_extension,
)
from tidyfiles.operations.destination_observation import PathOccupancy, WindowsPathObserver

_PROBE_TIMEOUT = 30
_CONVERSION_TIMEOUT = 6 * 60 * 60
_RESERVATION_ACCESS = 0x81  # FILE_READ_DATA | FILE_READ_ATTRIBUTES
_RESERVATION_SHARE = 0x03  # FILE_SHARE_READ | FILE_SHARE_WRITE
_VIDEO_CODECS = {
    "MP4": {"h264", "h265", "hevc", "mpeg4", "mpeg2video"},
    "MKV": {"h264", "h265", "hevc", "vp8", "vp9", "av1", "mpeg4", "mpeg2video", "theora"},
}
_AUDIO_CODECS = {
    "MP4": {"aac", "mp3", "ac3"},
    "MKV": {"aac", "mp3", "ac3", "dts", "flac", "vorbis", "opus", "pcm_s16le"},
}
_AUDIO_ARGUMENTS = {
    "MP3": ("-codec:a", "libmp3lame", "-q:a", "0", "-map_metadata", "0", "-id3v2_version", "3"),
    "WAV": ("-codec:a", "pcm_s16le", "-ar", "44100"),
}


def _require_tool(tool: MediaTool) -> Path:
    if tool.path is None or not tool.is_current():
        detail = tool.problem or "Executable missing, inaccessible, or changed after validation"
        raise MediaToolError(f"Portable {tool.name} unavailable: {detail}")
    return tool.path


def _video_arguments(target: str, source: Path, probe_data: bytes) -> tuple[str, ...]:
    streams = json.loads(probe_data)["streams"]
    codecs: dict[str, str] = {}
    for stream in streams:
        kind, name = stream.get("codec_type"), stream.get("codec_name")
        if kind in {"video", "audio"} and isinstance(name, str) and name:
            codecs.setdefault(kind, name.casefold())
    if not codecs:
        raise ValueError("FFprobe found no identifiable video or audio codec")
    encode_video = "video" in codecs and codecs["video"] not in _VIDEO_CODECS[target]
    encode_audio = "audio" in codecs and codecs["audio"] not in _AUDIO_CODECS[target]
    timestamps = ("-avoid_negative_ts", "make_zero")
    if not encode_video and not encode_audio:
        return ("-fflags", "+genpts+igndts", "-i", str(source), "-c", "copy", *timestamps)
    video = ("libx264", "-preset", "medium", "-crf", "23") if encode_video else ("copy",)
    audio = ("aac", "-b:a", "128k") if encode_audio else ("copy",)
    return ("-i", str(source), "-c:v", *video, "-c:a", *audio, *timestamps)


def _write_output(
    ffmpeg: Path, arguments: tuple[str, ...], path: Path, cancel_check: Callable[[], bool] | None,
    *, durable: bool,
) -> ConversionResult:
    observer = WindowsPathObserver(capture_identity=True)
    expected = observer(str(path))
    if expected.occupancy is not PathOccupancy.VACANT or expected.read_only_volume:
        raise OSError(expected.reason or f"Temporary output is unavailable: {path}")
    with ExitStack() as parents:
        parent = _open_parent(observer, parents, str(path), expected)
        # Attribute-only handles do not enforce the share mode against deletion.
        handle, status = _open_relative(
            parent, path.name, _RESERVATION_ACCESS, _RESERVATION_SHARE, create=True,
        )
        if handle is None:
            _raise_status(status)
        created = None
        try:
            try:
                created = _handle_metadata(observer, handle)
                run_media_command(
                    ffmpeg, ("-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                             *arguments, str(path)),
                    timeout=_CONVERSION_TIMEOUT, cancel_check=cancel_check,
                )
                if not _handle_metadata(observer, handle).size_bytes:
                    raise MediaToolError("FFmpeg produced an empty temporary output")
                if durable:
                    with path.open("r+b") as output:
                        os.fsync(output.fileno())
            finally:
                observer._close(handle)
        except (Exception, KeyboardInterrupt) as error:
            detail = _failure_detail("Cannot convert media", error)
            try:
                observed = observer(str(path))
                if (created is None or observed.object_metadata is None
                        or observed.object_metadata.identity != created.identity):
                    raise OSError("Temporary output identity could not be confirmed for cleanup")
                remove_file(observer, str(path), observed)
            except OSError as cleanup_error:
                return ConversionResult(
                    ConversionStatus.FAILED, path, detail, str(cleanup_error),
                    created.identity if created is not None else None,
                )
            return ConversionResult(ConversionStatus.FAILED, detail=detail)
    assert created is not None
    return ConversionResult(ConversionStatus.CONVERTED, path, temporary_identity=created.identity)


def _failure_detail(phase: str, error: BaseException) -> str:
    if isinstance(error, (MediaCancelled, KeyboardInterrupt)):
        return f"{phase}: interrupted"
    return f"{phase}: {str(error) or type(error).__name__}"


def _convert(
    category: str, source: Path, options: RepackerOptions, staging_directory: Path,
    cancel_check: Callable[[], bool] | None, temporary_name: str | None,
) -> ConversionResult:
    if not options.enabled:
        return ConversionResult(
            ConversionStatus.SKIPPED, detail=f"{category.title()} Repacker is off",
        )
    target = options.output_format
    if not isinstance(target, str) or target not in REPACKER_OUTPUT_EXTENSIONS[category]:
        return ConversionResult(
            ConversionStatus.FAILED, detail=f"Unsupported {category} format: {target}",
        )
    extension = repack_target_extension(source.suffix, category, options)
    if extension is None:
        return ConversionResult(
            ConversionStatus.SKIPPED,
            detail=f"Source extension does not require {category} conversion",
        )

    phase = "Cannot open source media"
    try:
        source = source.absolute()
        with source.open("rb"):
            phase = "Cannot validate media dependencies"
            tools = check_media_tools(cancel_check=cancel_check)
            ffmpeg = _require_tool(tools.ffmpeg)
            if category == "video":
                ffprobe = _require_tool(tools.ffprobe)
                phase = "Cannot inspect video codecs"
                probe_data = run_media_command(
                    ffprobe, ("-v", "error", "-print_format", "json", "-show_streams", str(source)),
                    timeout=_PROBE_TIMEOUT, cancel_check=cancel_check,
                )
                arguments = _video_arguments(target, source, probe_data)
                phase = "Cannot validate media dependencies"
                ffmpeg = _require_tool(tools.ffmpeg)
            else:
                arguments = ("-i", str(source), *_AUDIO_ARGUMENTS[target])
            phase = "Cannot create temporary media output"
            name = temporary_name or f"{category}-{uuid4().hex}{extension}"
            path = conversion_output_path(staging_directory, name, extension)
            return _write_output(
                ffmpeg, arguments, path, cancel_check, durable=temporary_name is not None,
            )
    except (Exception, KeyboardInterrupt) as error:
        return ConversionResult(ConversionStatus.FAILED, detail=_failure_detail(phase, error))


def convert_video(
    source: Path, options: RepackerOptions, staging_directory: Path, *,
    cancel_check: Callable[[], bool] | None = None,
    temporary_name: str | None = None,
) -> ConversionResult:
    """Probe and convert one video in an existing application-owned directory."""
    return _convert("video", source, options, staging_directory, cancel_check, temporary_name)


def convert_audio(
    source: Path, options: RepackerOptions, staging_directory: Path, *,
    cancel_check: Callable[[], bool] | None = None,
    temporary_name: str | None = None,
) -> ConversionResult:
    """Convert one audio file in an existing application-owned directory."""
    return _convert("audio", source, options, staging_directory, cancel_check, temporary_name)
