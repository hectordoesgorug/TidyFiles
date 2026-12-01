from dataclasses import replace

import pytest

from tidyfiles.config import default_config, get_repacker_preferences
from tidyfiles.filename.filename_evaluator import FileEvaluationContext, evaluate_batch
from tidyfiles.filename.filename_format import parse_format
from tidyfiles.media.repacker import RepackerOptions, RepackerPreferences, evaluate_repacking

_DEFAULTS = get_repacker_preferences(default_config())
_ALL_ENABLED = RepackerPreferences(
    replace(_DEFAULTS.photo, enabled=True),
    replace(_DEFAULTS.video, enabled=True),
    replace(_DEFAULTS.audio, enabled=True),
)


@pytest.mark.parametrize(
    ("category", "sources", "targets"),
    [
        (
            "photo",
            "jpg jpeg png bmp tif tiff webp raw heic",
            [("JPEG", ".jpg", {"jpg", "jpeg"}), ("PNG", ".png", {"png"}),
             ("TIFF", ".tiff", {"tif", "tiff"})],
        ),
        (
            "video",
            "mp4 avi mov wmv flv webm mkv m4v 3gp mpg mpeg ogv ts",
            [("MP4", ".mp4", {"mp4"}), ("MKV", ".mkv", {"mkv"})],
        ),
        (
            "audio",
            "mp3 wav flac aac ogg wma m4a opus ape alac",
            [("MP3", ".mp3", {"mp3"}), ("WAV", ".wav", {"wav"})],
        ),
    ],
)
def test_repacker_format_matrix(category, sources, targets):
    for output_format, output_extension, equivalent in targets:
        preferences = replace(
            _DEFAULTS, **{category: RepackerOptions(True, 4, output_format)}
        )
        for source in sources.split():
            source_extension = "." + source.upper()
            filename = "File.backup" + source_extension
            result = evaluate_repacking(filename, preferences)

            assert result.source_extension == source_extension
            assert result.requires_repacking == (source not in equivalent), (source, output_format)
            intended = source_extension if source in equivalent else output_extension
            assert result.intended_output_extension == intended
            assert result.output_filename == "File.backup" + intended


@pytest.mark.parametrize(
    ("filename", "all_enabled_output", "audio_only_output"),
    [
        ("Photo.png", "Photo.jpg", "Photo.png"),
        ("Photo.jpeg", "Photo.jpeg", "Photo.jpeg"),
        ("Photo.JPG", "Photo.JPG", "Photo.JPG"),
        ("Clip.mpeg", "Clip.mp4", "Clip.mpeg"),
        ("Clip.mpg", "Clip.mp4", "Clip.mpg"),
        ("Clip.MP4", "Clip.MP4", "Clip.MP4"),
        ("Clip.mkv", "Clip.mp4", "Clip.mkv"),
        ("Song.flac", "Song.mp3", "Song.mp3"),
        ("Song.mp3", "Song.mp3", "Song.mp3"),
        ("Animation.gif", "Animation.gif", "Animation.gif"),
        ("Document.pdf", "Document.pdf", "Document.pdf"),
        ("Image.heif", "Image.heif", "Image.heif"),
        ("Track.aiff", "Track.aiff", "Track.aiff"),
        ("README", "README", "README"),
    ],
)
def test_repacker_categories_can_be_enabled_independently(
    filename, all_enabled_output, audio_only_output
):
    audio_only = replace(_DEFAULTS, audio=_ALL_ENABLED.audio)
    for preferences, expected in (
        (_DEFAULTS, filename), (_ALL_ENABLED, all_enabled_output), (audio_only, audio_only_output)
    ):
        result = evaluate_repacking(filename, preferences)
        assert result.output_filename == expected
        assert result.requires_repacking == (expected != filename)


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("<Name>.<Ext>", ["Photo.jpg", "Clip.mp4", "Song.MP3", "README"]),
        ("<Name>_<Ext>", ["Photo_PnG.jpg", "Clip_mpeg.mp4", "Song_MP3.MP3", "README_"]),
    ],
)
def test_repacker_results_supply_existing_per_file_ext_context(expression, expected):
    filenames = ("Photo.PnG", "Clip.mpeg", "Song.MP3", "README")
    contexts = []
    for filename in filenames:
        result = evaluate_repacking(filename, _ALL_ENABLED)
        contexts.append(
            FileEvaluationContext(
                result.original_stem,
                filename,
                source_extension=result.source_extension,
                intended_output_extension=result.intended_output_extension,
                is_conversion=result.requires_repacking,
            )
        )

    evaluated = evaluate_batch(parse_format(expression), tuple(contexts))
    assert evaluated.is_valid
    assert [file.candidate_filename for file in evaluated.files] == expected
