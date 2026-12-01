"""Generate fresh, disposable media for desktop Repacker acceptance."""

from __future__ import annotations

from pathlib import Path
from tempfile import mkdtemp

from PIL import Image, ImageDraw

from tidyfiles.media.image_support import ensure_heif_support
from tidyfiles.media.media_tools import check_media_tools, run_media_command

_SIZE = (128, 96)


def build_fixtures(root: Path, ffmpeg: Path) -> None:
    for folder in (
        "media/photos", "media/video", "media/audio", "media/ordinary",
        "conflicts", "failures", "duplicates", "single/RootA/nested", "single/RootB/nested",
    ):
        (root / folder).mkdir(parents=True)

    photos = root / "media" / "photos"
    for filename, color in (
        ("KeepJpeg.jpeg", "blue"), ("KeepJpg.jpg", "red"), ("Bitmap.bmp", "purple"),
        ("ShortTif.tif", "yellow"), ("LongTiff.tiff", "olive"), ("Web.webp", "teal"),
        ("Animation.gif", "brown"),
    ):
        with Image.new("RGB", _SIZE, color) as image:
            image.save(photos / filename)
    with Image.new("RGBA", _SIZE) as image:
        ImageDraw.Draw(image).rectangle((34, 26, 94, 70), fill="orange")
        image.save(photos / "Holiday.png")
    if ensure_heif_support() and "HEIF" in Image.SAVE:
        with Image.new("RGB", _SIZE, "magenta") as image:
            image.save(photos / "Phone.heic", format="HEIF")

    for relative_path, color in (
        ("conflicts/Blocked.png", "orange"), ("conflicts/BLOCKED.jpg", "maroon"),
        ("conflicts/Clear.png", "green"),
        ("single/RootA/nested/Holiday.png", "navy"), ("single/RootB/nested/Holiday.png", "lime"),
    ):
        with Image.new("RGB", _SIZE, color) as image:
            image.save(root / relative_path)
    same_photo = root / "duplicates" / "01_Keeper.png"
    with Image.new("RGB", _SIZE, "navy") as image:
        draw = ImageDraw.Draw(image)
        draw.ellipse((12, 10, 72, 80), fill="orange")
        draw.polygon([(74, 5), (119, 69), (54, 61)], fill="white")
        image.save(same_photo)
        image.save(root / "duplicates" / "04_Similar.jpg", quality=85)
    original = same_photo.read_bytes()
    (root / "duplicates" / "02_Exact.png").write_bytes(original)
    (root / "duplicates" / "03_Corrupt.png").write_bytes(original[:25])
    (root / "failures" / "DecodeFailure.png").write_bytes(original[:25])
    for relative_path in (
        "media/ordinary/Notes.txt", "failures/Notes.txt", "single/RootA/nested/Notes.txt",
        "single/RootA/nested/Thumbs.db",
    ):
        (root / relative_path).write_text("Disposable TidyFiles fixture\n", encoding="utf-8")

    for name, video, audio in (
        ("KeepMp4.mp4", "mpeg4", "aac"), ("Copy.mkv", "mpeg4", "aac"),
        ("VideoEncode.mkv", "ffv1", "aac"), ("AudioEncode.mkv", "mpeg4", "flac"),
        ("Silent.mkv", "mpeg4", None), ("Legacy.mpg", "mpeg2video", None),
    ):
        sound = ("-an",) if audio is None else (
            "-f", "lavfi", "-i", "sine=frequency=330:duration=1", "-c:a", audio,
        )
        run_media_command(
            ffmpeg,
            ("-v", "error", "-nostdin", "-n", "-f", "lavfi",
             "-i", "testsrc2=s=128x96:r=25:d=1", *sound, "-c:v", video, "-threads", "1",
             str(root / "media" / "video" / name)),
            timeout=30,
        )
    for name, codec, frequency in (
        ("KeepMp3.mp3", "libmp3lame", 330), ("CDSource.wav", "pcm_s16le", 440),
        ("Lossless.flac", "flac", 550),
    ):
        run_media_command(
            ffmpeg,
            ("-v", "error", "-nostdin", "-n", "-f", "lavfi", "-i",
             f"sine=frequency={frequency}:sample_rate=48000:duration=1", "-c:a", codec,
             "-metadata", "title=TidyFiles acceptance", str(root / "media" / "audio" / name)),
            timeout=30,
        )


def main() -> None:
    tools = check_media_tools()
    if not tools.video_ready or tools.ffmpeg.path is None:
        raise SystemExit(f"The portable FFmpeg and FFprobe pair is required: {tools}")
    root = Path(mkdtemp(prefix="tidyfiles-m5-"))
    build_fixtures(root, tools.ffmpeg.path)
    print(root)
    for path in sorted(root.rglob("*")):
        if path.is_file():
            print(path.relative_to(root).as_posix())


if __name__ == "__main__":
    main()
