import errno
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID

import pytest
from PIL import Image

from tidyfiles.media import photo_conversion
from tidyfiles.media.photo_conversion import PhotoConversionStatus, convert_photo
from tidyfiles.media.repacker import RepackerOptions

_JPEG = RepackerOptions(True, 4, "JPEG")
_SIZE = (32, 16)


@pytest.fixture
def staging(tmp_path: Path) -> Path:
    path = tmp_path / "staging"
    path.mkdir()
    return path


@pytest.mark.parametrize(
    ("source_format", "source_suffix", "target_format", "target_suffix"),
    [
        ("PNG", ".png", "JPEG", ".jpg"),
        ("BMP", ".bmp", "JPEG", ".jpg"),
        ("WEBP", ".webp", "JPEG", ".jpg"),
        ("JPEG", ".jpeg", "PNG", ".png"),
        ("JPEG", ".jpg", "TIFF", ".tiff"),
        ("TIFF", ".tiff", "PNG", ".png"),
        ("TIFF", ".tif", "JPEG", ".jpg"),
        ("HEIF", ".heic", "JPEG", ".jpg"),
        ("TIFF", ".raw", "PNG", ".png"),
    ],
)
def test_converts_photo_formats(
    staging, source_format, source_suffix, target_format, target_suffix,
):
    source = staging.parent / f"original{source_suffix}"
    with Image.new("RGB", _SIZE, (70, 120, 155)) as image:
        if source_format == "HEIF":
            heif = pytest.importorskip("pillow_heif")
            heif.from_pillow(image).save(source)
        else:
            image.save(source, source_format)
    before = source.read_bytes()

    result = convert_photo(source, RepackerOptions(True, 4, target_format), staging)

    assert result.status is PhotoConversionStatus.CONVERTED, result.detail
    assert result.temporary_path is not None
    assert result.temporary_path.parent == staging
    assert result.temporary_path.suffix == target_suffix
    assert source.read_bytes() == before
    with Image.open(result.temporary_path) as output:
        output.load()
        assert output.format == target_format
        assert output.size == _SIZE
        if target_format == "TIFF":
            assert output.info["compression"] == "tiff_lzw"


@pytest.mark.parametrize(
    ("source_mode", "source_format", "color", "transparency", "target_mode", "expected"),
    [
        ("RGB", "PNG", (10, 30, 50), None, "RGB", (10, 30, 50)),
        ("L", "PNG", 37, None, "L", (37, 37, 37)),
        ("RGBA", "PNG", (0, 0, 0, 0), None, "RGB", (255, 255, 255)),
        ("RGBA", "PNG", (0, 0, 0, 128), None, "RGB", (127, 127, 127)),
        ("LA", "PNG", (20, 0), None, "RGB", (255, 255, 255)),
        ("P", "PNG", 1, None, "RGB", (20, 60, 100)),
        ("P", "PNG", 1, 1, "RGB", (255, 255, 255)),
        ("RGB", "PNG", (10, 30, 50), (10, 30, 50), "RGB", (255, 255, 255)),
        ("L", "PNG", 37, 37, "RGB", (255, 255, 255)),
        ("CMYK", "TIFF", (0, 255, 255, 0), None, "RGB", (255, 0, 0)),
    ],
)
def test_jpeg_image_modes(
    staging, source_mode, source_format, color, transparency, target_mode, expected,
):
    suffix = ".png" if source_format == "PNG" else ".tiff"
    source = staging.parent / f"original{suffix}"
    with Image.new(source_mode, _SIZE, color) as image:
        if source_mode == "P":
            image.putpalette([0, 0, 0, 20, 60, 100])
        if transparency is not None:
            image.info["transparency"] = transparency
        image.save(source, source_format)

    result = convert_photo(source, _JPEG, staging)

    assert result.status is PhotoConversionStatus.CONVERTED, result.detail
    assert result.temporary_path is not None
    with Image.open(result.temporary_path) as output:
        assert output.mode == target_mode
        with output.convert("RGB") as rgb:
            assert rgb.getpixel((0, 0)) == pytest.approx(expected, abs=3)


@pytest.mark.parametrize(("source_format", "suffix", "target"), [
    ("PNG", ".png", "TIFF"), ("TIFF", ".tiff", "PNG"),
])
def test_lossless_targets_preserve_rgba(staging, source_format, suffix, target):
    source = staging.parent / f"original{suffix}"
    with Image.new("RGBA", _SIZE, (38, 62, 173, 45)) as image:
        image.save(source, source_format)

    result = convert_photo(source, RepackerOptions(True, 4, target), staging)

    assert result.status is PhotoConversionStatus.CONVERTED, result.detail
    assert result.temporary_path is not None
    with Image.open(result.temporary_path) as output:
        assert output.mode == "RGBA"
        assert output.getpixel((0, 0)) == (38, 62, 173, 45)


@pytest.mark.parametrize(("target", "parameters"), [
    ("JPEG", {"quality": 95}), ("PNG", {"optimize": True}),
    ("TIFF", {"compression": "tiff_lzw"}),
])
def test_fixed_encoder_parameters(staging, monkeypatch, target, parameters):
    source = staging.parent / "source.bmp"
    with Image.new("RGB", _SIZE) as image:
        image.save(source)
    save = Image.Image.save
    seen = []

    def record(image, fp, format=None, **options):
        seen.append((format, options))
        return save(image, fp, format, **options)

    monkeypatch.setattr(Image.Image, "save", record)
    result = convert_photo(source, RepackerOptions(True, 4, target), staging)

    assert result.status is PhotoConversionStatus.CONVERTED, result.detail
    assert seen == [(target, parameters)]


@pytest.mark.parametrize(("filename", "enabled", "target"), [
    ("photo.jpeg", True, "JPEG"), ("photo.JPG", True, "JPEG"),
    ("photo.TIF", True, "TIFF"), ("photo.tiff", True, "TIFF"),
    ("photo.png", False, "JPEG"), ("animation.gif", True, "JPEG"),
])
def test_skips_before_opening_source(staging, filename, enabled, target):
    result = convert_photo(
        staging.parent / filename, RepackerOptions(enabled, 4, target), staging,
    )

    assert result.status is PhotoConversionStatus.SKIPPED
    assert result.temporary_path is None
    assert not list(staging.iterdir())


@pytest.mark.parametrize(("filename", "content", "target", "detail"), [
    ("photo.png", None, "JPEG", "Cannot open source photo"),
    ("photo.png", b"invalid image", "JPEG", "Unsupported or invalid source image"),
    ("photo.raw", b"unsupported RAW", "JPEG", "Unsupported or invalid source image"),
    ("photo.heic", b"placeholder", "JPEG", "HEIF image decoder unavailable"),
    ("photo.png", b"unchanged", "GIF", "Unsupported photo output format"),
])
def test_source_or_format_failure(staging, monkeypatch, filename, content, target, detail):
    source = staging.parent / filename
    if content is not None:
        source.write_bytes(content)
    monkeypatch.setattr(photo_conversion, "ensure_heif_support", lambda: False)

    result = convert_photo(source, RepackerOptions(True, 4, target), staging)

    assert result.status is PhotoConversionStatus.FAILED
    assert detail in result.detail
    assert result.temporary_path is None
    assert not list(staging.iterdir())
    if content is not None:
        assert source.read_bytes() == content


@pytest.fixture
def source_png(tmp_path: Path) -> Path:
    source = tmp_path / "photo.png"
    with Image.new("RGB", _SIZE) as image:
        image.save(source)
    return source


@pytest.mark.parametrize("arrives_late", [False, True])
def test_existing_temporary_name_is_never_overwritten(
    staging, source_png, monkeypatch, arrives_late,
):
    identifier = UUID(int=1)
    existing = staging / f"photo-{identifier.hex}.jpg"
    if arrives_late:
        open_relative = photo_conversion._open_relative

        def create_after_observation(parent, name, access, share, *, create):
            existing.write_bytes(b"unrelated")
            return open_relative(parent, name, access, share, create=create)

        monkeypatch.setattr(photo_conversion, "_open_relative", create_after_observation)
    else:
        existing.write_bytes(b"unrelated")
    monkeypatch.setattr(photo_conversion, "uuid4", lambda: identifier)
    before = source_png.read_bytes()

    result = convert_photo(source_png, _JPEG, staging)

    assert result.status is PhotoConversionStatus.FAILED
    assert "Cannot create temporary photo output" in result.detail
    assert result.temporary_path is None
    assert existing.read_bytes() == b"unrelated"
    assert source_png.read_bytes() == before


def test_output_directory_must_exist(source_png):
    staging = source_png.parent / "absent"
    result = convert_photo(source_png, _JPEG, staging)

    assert result.status is PhotoConversionStatus.FAILED
    assert "Cannot create temporary photo output" in result.detail
    assert not staging.exists()


def test_inaccessible_source_reports_read_failure(staging, monkeypatch, source_png):
    def deny_open(*args, **kwargs):
        raise PermissionError("simulated denied read")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", deny_open)
        result = convert_photo(source_png, _JPEG, staging)

    assert result.status is PhotoConversionStatus.FAILED
    assert "Cannot open source photo" in result.detail
    assert "simulated denied read" in result.detail
    assert source_png.is_file()
    assert not list(staging.iterdir())


def test_unexpected_pillow_error_is_reported(staging, source_png, monkeypatch):
    def fail_load(image):
        raise RuntimeError("simulated decoder failure")

    before = source_png.read_bytes()
    monkeypatch.setattr(Image.Image, "load", fail_load)
    result = convert_photo(source_png, _JPEG, staging)

    assert result.status is PhotoConversionStatus.FAILED
    assert "Cannot decode source photo" in result.detail
    assert "simulated decoder failure" in result.detail
    assert source_png.read_bytes() == before
    assert not list(staging.iterdir())


@pytest.mark.parametrize("fail_cleanup", [False, True])
def test_write_failure_cleans_only_owned_output(staging, source_png, monkeypatch, fail_cleanup):
    existing = staging / "unrelated.jpg"
    existing.write_bytes(b"unrelated")
    before = source_png.read_bytes()

    def fail_write(image, fp, format=None, **options):
        fp.write(b"partial output")
        raise OSError(errno.ENOSPC, "simulated disk full")

    def reject_cleanup(handle):
        raise PermissionError("simulated cleanup denial")

    monkeypatch.setattr(Image.Image, "save", fail_write)
    if fail_cleanup:
        monkeypatch.setattr(photo_conversion, "_set_disposition", reject_cleanup)

    result = convert_photo(source_png, _JPEG, staging)

    assert result.status is PhotoConversionStatus.FAILED
    assert "simulated disk full" in result.detail
    assert source_png.read_bytes() == before
    assert existing.read_bytes() == b"unrelated"
    if fail_cleanup:
        assert result.cleanup_error == "simulated cleanup denial"
        assert result.temporary_path is not None
        assert result.temporary_path.read_bytes() == b"partial output"
    else:
        assert result.cleanup_error is None
        assert result.temporary_path is None
        assert list(staging.iterdir()) == [existing]


def test_parallel_conversions_have_independent_outputs(staging, source_png):
    before = source_png.read_bytes()
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(convert_photo, source_png, _JPEG, staging) for _ in range(8)]
        results = [future.result() for future in futures]

    outputs = set()
    for result in results:
        assert result.status is PhotoConversionStatus.CONVERTED, result.detail
        assert result.temporary_path is not None
        with Image.open(result.temporary_path) as output:
            output.load()
        outputs.add(result.temporary_path)
    assert len(outputs) == len(results)
    assert source_png.read_bytes() == before
