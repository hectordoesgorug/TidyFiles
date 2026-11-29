"""Encode one photo into an application-owned Windows staging directory."""

from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from PIL import Image, UnidentifiedImageError

from tidyfiles.destination_observation import PathOccupancy, WindowsPathObserver
from tidyfiles.image_support import ensure_heif_support
from tidyfiles.repacker import REPACKER_OUTPUT_EXTENSIONS, RepackerOptions, repack_target_extension
from tidyfiles.windows_cleanup import _set_disposition
from tidyfiles.windows_rename import _open_parent, _open_relative, _raise_status
from tidyfiles.windows_trash import _stream

_OUTPUT_ACCESS = 0x10003  # DELETE, FILE_WRITE_DATA, FILE_READ_DATA


class PhotoConversionStatus(StrEnum):
    CONVERTED = "converted"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class PhotoConversionResult:
    status: PhotoConversionStatus
    temporary_path: Path | None = None
    detail: str = ""
    cleanup_error: str | None = None


def _encode_photo(image: Image.Image, output: BinaryIO, target_format: str) -> None:
    if target_format == "PNG":
        image.save(output, "PNG", optimize=True)
    elif target_format == "TIFF":
        image.save(output, "TIFF", compression="tiff_lzw")
    elif image.mode in {"RGBA", "LA", "PA"} or "transparency" in image.info:
        with ExitStack() as stack:
            rgba = image if image.mode == "RGBA" else stack.enter_context(image.convert("RGBA"))
            background = stack.enter_context(Image.new("RGB", image.size, "white"))
            alpha = stack.enter_context(rgba.getchannel("A"))
            background.paste(rgba, mask=alpha)
            background.save(output, "JPEG", quality=95)
    elif image.mode in {"RGB", "L"}:
        image.save(output, "JPEG", quality=95)
    else:
        with image.convert("RGB") as rgb:
            rgb.save(output, "JPEG", quality=95)


def convert_photo(
    source: Path, options: RepackerOptions, staging_directory: Path,
) -> PhotoConversionResult:
    """Convert using validated options and a caller-owned, existing staging directory.

    Only a converted result identifies a completed temporary output. A failed
    result may identify an artifact whose cleanup could not be confirmed.
    """
    if not options.enabled:
        return PhotoConversionResult(PhotoConversionStatus.SKIPPED, detail="Photo Repacker is off")
    target_format = options.output_format
    supported_formats = REPACKER_OUTPUT_EXTENSIONS["photo"]
    if not isinstance(target_format, str) or target_format not in supported_formats:
        return PhotoConversionResult(
            PhotoConversionStatus.FAILED, detail=f"Unsupported photo output format: {target_format}"
        )
    extension = repack_target_extension(source.suffix, "photo", options)
    if extension is None:
        return PhotoConversionResult(
            PhotoConversionStatus.SKIPPED,
            detail="Source extension does not require photo conversion",
        )

    path = None
    phase = "Cannot open source photo"
    try:
        with ExitStack() as stack:
            original = stack.enter_context(source.open("rb"))
            phase = "Cannot decode source photo"
            if source.suffix.casefold() == ".heic" and not ensure_heif_support():
                return PhotoConversionResult(
                    PhotoConversionStatus.FAILED, detail="HEIF image decoder unavailable"
                )
            image = stack.enter_context(Image.open(original))
            image.load()

            phase = "Cannot create temporary photo output"
            target = staging_directory.absolute() / f"photo-{uuid4().hex}{extension}"
            observer = WindowsPathObserver(capture_identity=True)
            expected = observer(str(target))
            if expected.occupancy is not PathOccupancy.VACANT or expected.read_only_volume:
                raise OSError(expected.reason or f"Temporary output is unavailable: {target}")
            parent = _open_parent(observer, stack, str(target), expected)
            handle, status = _open_relative(parent, target.name, _OUTPUT_ACCESS, 0, create=True)
            if handle is None:
                _raise_status(status)
            path = target

            phase = "Cannot write temporary photo output"
            output = stack.enter_context(_stream(observer, handle, writable=True))
            try:
                _encode_photo(image, output, target_format)
                output.flush()
            except Exception as error:
                detail = f"{phase}: {error or type(error).__name__}"
                try:
                    _set_disposition(handle)
                except OSError as cleanup_error:
                    return PhotoConversionResult(
                        PhotoConversionStatus.FAILED, path, detail, str(cleanup_error)
                    )
                return PhotoConversionResult(PhotoConversionStatus.FAILED, detail=detail)
    except UnidentifiedImageError as error:
        return PhotoConversionResult(
            PhotoConversionStatus.FAILED, detail=f"Unsupported or invalid source image: {error}"
        )
    except Exception as error:
        return PhotoConversionResult(
            PhotoConversionStatus.FAILED,
            path,
            f"{phase}: {error or type(error).__name__}",
            "Temporary output cleanup could not be confirmed" if path is not None else None,
        )
    return PhotoConversionResult(PhotoConversionStatus.CONVERTED, path)
