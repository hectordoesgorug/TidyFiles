"""Bounded, read-only integrity checks with file-specific corruption evidence."""

from __future__ import annotations

import json
import struct
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass
from enum import StrEnum
from itertools import batched
from typing import BinaryIO
from uuid import UUID

from PIL import Image, UnidentifiedImageError

from tidyfiles.analysis.duplicate_analysis import (
    _FileFailure,
    _observe,
    _open_read_path,
    _read_source,
)
from tidyfiles.analysis.perceptual_analysis import _IMAGE_EXTENSIONS, _VIDEO_EXTENSIONS
from tidyfiles.collection.collection import CollectionEntry, ExcludedCorruption
from tidyfiles.collection.sorting import _AUDIO_EXTENSIONS
from tidyfiles.filesystem.windows_rename import _check_open_source
from tidyfiles.media.image_support import ensure_heif_support
from tidyfiles.media.media_tools import MediaCancelled, MediaTool, MediaToolError, run_media_command
from tidyfiles.operations.destination_observation import PathObservation, WindowsPathObserver

_IMAGE_FORMATS = {
    ".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".bmp": "BMP",
    ".tiff": "TIFF", ".webp": "WEBP", ".heic": "HEIF", ".heif": "HEIF",
}
_ISO_VIDEO = {".mp4", ".mov", ".m4v", ".3gp"}
_IMAGE_DATA_ERRORS = (
    "truncated file read", "image file is truncated", "broken data stream when reading image file",
    "broken png file", "bad header checksum", "broken jpeg",
)


class VerificationStatus(StrEnum):
    VERIFIED = "Verified"
    CORRUPTED = "Corrupted"
    UNSUPPORTED = "Unsupported"
    INACCESSIBLE = "Inaccessible"
    INCOMPLETE = "Incomplete"


@dataclass(frozen=True, slots=True)
class VerificationResult:
    entry: CollectionEntry
    status: VerificationStatus
    reason: str
    observation: PathObservation | None = None

    def corruption(self) -> ExcludedCorruption | None:
        if self.status is VerificationStatus.CORRUPTED and self.observation is not None:
            return ExcludedCorruption(self.entry, self.observation, self.reason)
        return None


def _matches_image(header: bytes, image_format: str) -> bool:
    return {
        "JPEG": header.startswith(b"\xff\xd8\xff"),
        "PNG": header.startswith(b"\x89PNG\r\n\x1a\n"),
        "BMP": header.startswith(b"BM"),
        "TIFF": header.startswith((b"II*\x00", b"MM\x00*")),
        "WEBP": header.startswith(b"RIFF") and header[8:12] == b"WEBP",
        "HEIF": header[4:8] == b"ftyp" and header[8:12] in {b"heic", b"heix", b"mif1"},
    }.get(image_format, False)


def _image_check(
    stream: BinaryIO, header: bytes, extension: str, *, target: str | None = None,
) -> tuple[VerificationStatus, str]:
    image_format = _IMAGE_FORMATS.get(extension, "")
    Image.init()
    if image_format and image_format not in Image.OPEN:
        return VerificationStatus.UNSUPPORTED, f"{image_format} image decoder unavailable"
    if not header and image_format:
        return VerificationStatus.CORRUPTED, f"Empty file lacks the required {image_format} header"
    recognized = _matches_image(header, image_format)
    try:
        stream.seek(0)
        with Image.open(stream) as image:
            if target is not None and image.format != target:
                return VerificationStatus.UNSUPPORTED, f"Expected {target}, found {image.format}"
            image.load()
    except UnidentifiedImageError as error:
        return (
            VerificationStatus.INCOMPLETE if recognized else VerificationStatus.UNSUPPORTED,
            str(error),
        )
    except (Image.DecompressionBombError, Image.DecompressionBombWarning, MemoryError) as error:
        return VerificationStatus.INCOMPLETE, str(error) or "Image resource limit reached"
    except ImportError as error:
        return VerificationStatus.UNSUPPORTED, str(error)
    except (TypeError, OverflowError, IndexError, struct.error) as error:
        return VerificationStatus.INCOMPLETE, str(error)
    except (EOFError, OSError, SyntaxError, ValueError, NotImplementedError) as error:
        reason = str(error)
        detail = reason.casefold()
        if recognized and any(marker in detail for marker in _IMAGE_DATA_ERRORS):
            return VerificationStatus.CORRUPTED, reason
        if isinstance(error, NotImplementedError) or any(
            marker in detail for marker in ("unsupported", "decoder not available", "not supported")
        ):
            return VerificationStatus.UNSUPPORTED, reason
        if isinstance(error, OSError):
            return VerificationStatus.INACCESSIBLE, reason
        return VerificationStatus.INCOMPLETE, reason
    return VerificationStatus.VERIFIED, "Pillow loaded the image"


def _matches_output_container(container: str, header: bytes, target: str) -> bool:
    aliases = set(container.split(","))
    if target == "MP4":
        brand = header[8:12]
        return "mp4" in aliases and header[4:8] == b"ftyp" and (
            brand in {b"isom", b"mp41", b"mp42", b"avc1", b"dash"}
            or len(brand) == 4 and brand.startswith(b"iso") and brand[3:4] in b"23456789"
        )
    if target == "MKV":
        return "matroska" in aliases and header.startswith(b"\x1a\x45\xdf\xa3") and (
            b"\x42\x82\x88matroska" in header
        )
    return target.casefold() in aliases


def _container_check(
    path: str, extension: str, header: bytes, size: int, kind: str,
    probe: MediaTool | None, cancelled: Callable[[], bool], *, target: str | None = None,
) -> tuple[VerificationStatus, str]:
    iso_header = extension in _ISO_VIDEO and header[4:8] == b"ftyp"
    if probe is None or not probe.is_current() or probe.path is None:
        detail = "recognized ISO media header" if iso_header else "header read only"
        return VerificationStatus.UNSUPPORTED, f"Portable FFprobe unavailable ({detail})"
    if not header and kind == "video":
        return VerificationStatus.CORRUPTED, "Empty file lacks the required video container data"
    wave = extension == ".wav"
    wave_signature = header[:4] in {b"RIFF", b"RIFX", b"RF64", b"BW64"}
    wave_signature = wave_signature and header[8:12] == b"WAVE"
    byte_order = "big" if header.startswith(b"RIFX") else "little"
    riff_size = (
        int.from_bytes(header[4:8], byte_order)
        if wave and wave_signature and header[:4] in {b"RIFF", b"RIFX"}
        else 0
    )
    truncated_wave = 0 < riff_size < 0xFFFFFFFF and riff_size + 8 > size
    try:
        output = run_media_command(
            probe.path,
            ("-v", "error", "-show_entries", "format=format_name:stream=codec_type,codec_name",
             "-of", "json", path),
            timeout=30, cancel_check=cancelled,
        )
        if not probe.is_current():
            return VerificationStatus.UNSUPPORTED, "Portable FFprobe changed during verification"
        data = json.loads(output)
        container = data.get("format", {}).get("format_name")
        streams = [row for row in data.get("streams", []) if row.get("codec_type") == kind]
        if not streams or any(row.get("codec_name") in (None, "", "unknown") for row in streams):
            return VerificationStatus.UNSUPPORTED, f"FFprobe found no supported {kind} stream"
        if not container:
            return VerificationStatus.INCOMPLETE, "FFprobe did not identify the container"
        if target is not None and not _matches_output_container(container, header, target):
            return VerificationStatus.UNSUPPORTED, f"Container does not match {target}: {container}"
        if container == "wav" and truncated_wave:
            return VerificationStatus.CORRUPTED, "WAV RIFF size exceeds the file size"
    except MediaToolError as error:
        reason = str(error)
        detail = reason.casefold()
        if not probe.is_current():
            return VerificationStatus.UNSUPPORTED, "Portable FFprobe changed during verification"
        if any(marker in detail for marker in ("permission denied", "input/output error",
                                                "no such file or directory")):
            return VerificationStatus.INACCESSIBLE, reason
        if any(marker in detail for marker in ("unknown decoder", "decoder not found",
                                                "unsupported")):
            return VerificationStatus.UNSUPPORTED, reason
        if iso_header and "moov atom not found" in detail:
            return VerificationStatus.CORRUPTED, "ISO media container lacks its required moov atom"
        if wave and detail.endswith("invalid data found when processing input"):
            if truncated_wave:
                return VerificationStatus.CORRUPTED, "WAV RIFF size exceeds the file size"
            payload = header.rstrip(b"\x00")
            if (
                not wave_signature and len(header) == size and payload
                and all(0x20 <= byte < 0x7f for byte in payload)
            ):
                return VerificationStatus.CORRUPTED, "Plain text payload lacks a WAV signature"
        return VerificationStatus.INCOMPLETE, reason
    except (ValueError, AttributeError, TypeError, MemoryError) as error:
        return VerificationStatus.INCOMPLETE, str(error) or "FFprobe result unavailable"
    return VerificationStatus.VERIFIED, f"FFprobe identified the container and {kind} streams"


class IntegrityVerifier:
    def __init__(self, managed_paths: tuple[str, ...] = ()) -> None:
        self._managed = managed_paths

    def check(
        self, entry: CollectionEntry, probe: MediaTool | None = None, *,
        cancelled: Callable[[], bool] = lambda: False,
        expected: PathObservation | None = None,
    ) -> VerificationResult:
        observation = None
        try:
            if cancelled():
                raise MediaCancelled
            observer = WindowsPathObserver(self._managed, capture_identity=True)
            source = _observe(observer, entry)
            observation = source.observation
            if expected is not None and observation != expected:
                raise OSError("Output changed after rename")
            with _read_source(observer, source) as stream:
                size = min(512, source.size)
                header = stream.read(size)
                extension = entry.source_extension.casefold()
                if len(header) != size:
                    status, reason = VerificationStatus.INCOMPLETE, "Initial read was short"
                elif extension in _IMAGE_EXTENSIONS or extension == ".heif":
                    status, reason = _image_check(stream, header, extension)
                elif extension in _VIDEO_EXTENSIONS:
                    status, reason = _container_check(
                        entry.source_path, extension, header, source.size, "video", probe, cancelled
                    )
                elif extension in _AUDIO_EXTENSIONS:
                    status, reason = _container_check(
                        entry.source_path, extension, header, source.size, "audio", probe, cancelled
                    )
                else:
                    status, reason = VerificationStatus.VERIFIED, f"Read the initial {size} byte(s)"
            if cancelled():
                raise MediaCancelled
        except (OSError, _FileFailure) as error:
            status, reason = VerificationStatus.INACCESSIBLE, str(error)
        except MediaCancelled:
            status, reason = VerificationStatus.INCOMPLETE, "Verification canceled"
        except MemoryError:
            status, reason = VerificationStatus.INCOMPLETE, "Verification resource limit reached"
        return VerificationResult(entry, status, reason, observation)

    def check_converted_output(
        self, path: str, extension: str, target: str, expected: PathObservation,
        probe: MediaTool | None = None, *, cancelled: Callable[[], bool] = lambda: False,
    ) -> tuple[VerificationStatus, str]:
        """Require a verified staging identity, actual target format and readable media."""
        observer = WindowsPathObserver(self._managed, capture_identity=True)
        metadata = expected.object_metadata
        if metadata is None or observer(path) != expected:
            return VerificationStatus.INACCESSIBLE, "Temporary output identity is unavailable"
        if not metadata.size_bytes:
            return VerificationStatus.CORRUPTED, "Temporary output is empty"
        try:
            with ExitStack() as stack:
                if cancelled():
                    raise MediaCancelled
                stream, handle = _open_read_path(observer, stack, path, expected, 0x01)
                count = min(512, metadata.size_bytes)
                header = stream.read(count)
                if len(header) != count:
                    return VerificationStatus.INCOMPLETE, "Initial output read was short"
                if target in {"JPEG", "PNG", "TIFF"}:
                    result = _image_check(stream, header, extension, target=target)
                else:
                    kind = "video" if target in {"MP4", "MKV"} else "audio"
                    result = _container_check(
                        path, extension, header, metadata.size_bytes, kind, probe, cancelled,
                        target=target,
                    )
                _check_open_source(observer, handle, expected)
                if cancelled():
                    raise MediaCancelled
                return result
        except (MediaCancelled, MemoryError) as error:
            return VerificationStatus.INCOMPLETE, str(error) or "Output verification interrupted"
        except OSError as error:
            return VerificationStatus.INACCESSIBLE, str(error)

    def verify(
        self, entries: tuple[CollectionEntry, ...], probe: MediaTool | None, *,
        cancelled: Callable[[], bool] = lambda: False,
        progress: Callable[[int, int, VerificationResult], None] | None = None,
        expected: Mapping[UUID, PathObservation] | None = None,
    ) -> tuple[VerificationResult, ...]:
        if any(entry.source_extension.casefold() in {".heic", ".heif"} for entry in entries):
            ensure_heif_support()
        Image.init()
        results = []
        observations = expected or {}
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="TidyFiles-verify") as pool:
            for batch in batched(entries, 4):
                if cancelled():
                    break
                checks = pool.map(
                    lambda entry: self.check(
                        entry, probe, cancelled=cancelled, expected=observations.get(entry.entry_id)
                    ),
                    batch,
                )
                for result in checks:
                    results.append(result)
                    if progress is not None:
                        progress(len(results), len(entries), result)
        return tuple(results)
