"""Read-only Repacker preferences and format eligibility."""

from __future__ import annotations

import ntpath
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from tidyfiles.collection.collection import FileSystemIdentitySnapshot

REPACKER_OUTPUT_EXTENSIONS = {
    "photo": {"JPEG": ".jpg", "PNG": ".png", "TIFF": ".tiff"},
    "video": {"MP4": ".mp4", "MKV": ".mkv"},
    "audio": {"MP3": ".mp3", "WAV": ".wav"},
}
_INPUT_EXTENSIONS = {
    "photo": {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp", ".raw", ".heic"},
    "video": {
        ".mp4", ".avi", ".mov", ".wmv", ".flv", ".webm", ".mkv", ".m4v", ".3gp",
        ".mpg", ".mpeg", ".ogv", ".ts",
    },
    "audio": {".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a", ".opus", ".ape", ".alac"},
}
_FORMAT_ALIASES = {".jpeg": ".jpg", ".tif": ".tiff"}


class ConversionStatus(StrEnum):
    CONVERTED = "converted"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ConversionResult:
    status: ConversionStatus
    temporary_path: Path | None = None
    detail: str = ""
    cleanup_error: str | None = None
    temporary_identity: FileSystemIdentitySnapshot | None = None


def conversion_output_path(directory: Path, name: str, extension: str) -> Path:
    """Accept a planned staging filename, never a path or a different suffix."""
    if ntpath.basename(name) != name or Path(name).suffix != extension:
        raise ValueError("Invalid planned conversion staging name")
    return directory.absolute() / name


@dataclass(frozen=True, slots=True)
class RepackerOptions:
    enabled: bool
    workers: int
    output_format: str


@dataclass(frozen=True, slots=True)
class RepackerPreferences:
    photo: RepackerOptions
    video: RepackerOptions
    audio: RepackerOptions


@dataclass(frozen=True, slots=True)
class RepackEligibility:
    original_stem: str
    source_extension: str
    intended_output_extension: str

    @property
    def requires_repacking(self) -> bool:
        return self.source_extension != self.intended_output_extension

    @property
    def output_filename(self) -> str:
        """Return the standalone candidate with its original stem."""
        return self.original_stem + self.intended_output_extension


def evaluate_repacking(filename: str, preferences: RepackerPreferences) -> RepackEligibility:
    """Evaluate a filename component with validated settings, without opening any files."""
    stem, source_extension = ntpath.splitext(filename)
    output_extension = source_extension
    for category, options in (
        ("photo", preferences.photo), ("video", preferences.video), ("audio", preferences.audio)
    ):
        if (target := repack_target_extension(source_extension, category, options)) is not None:
            output_extension = target
            break
    return RepackEligibility(stem, source_extension, output_extension)


def repack_target_extension(extension: str, category: str, options: RepackerOptions) -> str | None:
    """Return the canonical extension only if this category requires conversion."""
    extension = extension.casefold()
    if not options.enabled or extension not in _INPUT_EXTENSIONS[category]:
        return None
    target = REPACKER_OUTPUT_EXTENSIONS[category][options.output_format]
    return target if _FORMAT_ALIASES.get(extension, extension) != target else None
