import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from support import NO_CONSOLE

from tidyfiles.analysis.duplicate_analysis import HashAlgorithm
from tidyfiles.collection.sorting import SortCriterion, SortDirection, SortPreferences
from tidyfiles.config import (
    ConfigError,
    DuplicatePreferences,
    default_config,
    get_auto_clean_enabled,
    get_auto_clear_trash_on_exit,
    get_duplicate_preferences,
    get_repacker_preferences,
    get_sorting_preferences,
    load_config,
    save_config,
    set_auto_clean_enabled,
    set_auto_clear_trash_on_exit,
    set_duplicate_preferences,
    set_repacker_preferences,
    set_sorting_preferences,
)
from tidyfiles.media.repacker import RepackerOptions, RepackerPreferences


def test_verification_settings_default_off_and_persist_independently(tmp_path):
    path = tmp_path / "config.json"
    config = default_config()
    settings = config["global_settings"]
    assert settings["pre_verify"] is False and settings["post_verify"] is False
    settings["pre_verify"] = True
    save_config(path, config)
    loaded = load_config(path)["global_settings"]
    assert loaded["pre_verify"] is True and loaded["post_verify"] is False

    settings["post_verify"] = 1
    with pytest.raises(ConfigError, match="Verification settings"):
        save_config(path, config)
    assert load_config(path)["global_settings"]["post_verify"] is False


def test_duplicate_preferences_default_for_existing_config_and_round_trip(tmp_path):
    path = tmp_path / "config.json"
    old = {"schema_version": 1, "global_settings": {}, "profiles": {}}
    prior = json.dumps(old)
    path.write_text(prior, encoding="utf-8")
    config = load_config(path)
    assert get_duplicate_preferences(config) == DuplicatePreferences()
    assert path.read_text(encoding="utf-8") == prior

    chosen = DuplicatePreferences(False, HashAlgorithm.XXHASH64, 2)
    set_duplicate_preferences(config, chosen)
    save_config(path, config)
    assert get_duplicate_preferences(load_config(path)) == chosen


@pytest.mark.parametrize("key,value", [
    ("duplicate_checker", 1),
    ("hash_algorithm", "sha256"),
    ("hash_workers", 0),
    ("hash_workers", 11),
])
def test_invalid_duplicate_settings_are_reported(key, value, tmp_path):
    config = default_config()
    config["global_settings"][key] = value
    with pytest.raises(ConfigError):
        save_config(tmp_path / "config.json", config)


def test_repacker_defaults_for_fresh_and_existing_config(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    expected = RepackerPreferences(
        RepackerOptions(False, 4, "JPEG"),
        RepackerOptions(False, 4, "MP4"),
        RepackerOptions(False, 4, "MP3"),
    )
    assert get_repacker_preferences(load_config(path)) == expected
    assert load_config(path)["global_settings"]["video_parallel"] == 4

    previous = json.dumps({"schema_version": 1, "global_settings": {}, "profiles": {}})
    path.write_text(previous, encoding="utf-8")
    assert get_repacker_preferences(load_config(path)) == expected
    assert path.read_text(encoding="utf-8") == previous


def test_repacker_preferences_round_trip_preserves_other_settings(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    config = default_config()
    config["global_settings"].update(pre_verify=True, appearance_mode="Dark")
    config["profiles"]["Photos"] = {"format": "<Name>"}
    chosen = RepackerPreferences(
        RepackerOptions(True, 1, "TIFF"),
        RepackerOptions(False, 8, "MKV"),
        RepackerOptions(True, 3, "WAV"),
    )
    set_repacker_preferences(config, chosen)
    save_config(path, config)

    loaded = load_config(path)
    assert get_repacker_preferences(loaded) == chosen
    assert loaded["global_settings"]["pre_verify"] is True
    assert loaded["global_settings"]["appearance_mode"] == "Dark"
    assert loaded["profiles"] == {"Photos": {"format": "<Name>"}}


@pytest.mark.parametrize("category", ["photo", "video", "audio"])
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("enabled", 1), ("parallel", True), ("parallel", 4.0), ("parallel", 0), ("parallel", 9),
        ("format", []), ("format", "mp4"), ("format", "GIF"),
    ],
)
def test_invalid_repacker_settings_preserve_config(category, field, value, tmp_path):
    path = tmp_path / "config.json"
    config = default_config()
    save_config(path, config)
    previous = path.read_bytes()
    key = f"{category}_{field}"
    config["global_settings"][key] = value
    with pytest.raises(ConfigError, match=key):
        save_config(path, config)
    assert path.read_bytes() == previous

    damaged = json.dumps(config)
    path.write_text(damaged, encoding="utf-8")
    with pytest.raises(ConfigError, match=key):
        load_config(path)
    with pytest.raises(ConfigError, match=key):
        save_config(path, default_config())
    assert path.read_text(encoding="utf-8") == damaged


def test_missing_file_returns_defaults_with_cleanup_disabled(tmp_path: Path) -> None:
    config = load_config(tmp_path / "config.json")

    assert config == default_config()
    assert config["global_settings"]["auto_clean"] is False
    assert config["global_settings"]["auto_clear_trash_on_exit"] is False
    assert config["global_settings"]["sort_criterion"] == "file_type_name"
    assert config["global_settings"]["sort_direction"] == "ascending"
    assert get_sorting_preferences(config) == SortPreferences()
    assert get_auto_clean_enabled(config) is False
    assert get_auto_clear_trash_on_exit(config) is False


def test_cleanup_settings_round_trip_independently(tmp_path: Path) -> None:
    config = default_config()
    set_auto_clean_enabled(config, True)
    set_auto_clear_trash_on_exit(config, False)

    path = tmp_path / "config.json"
    save_config(path, config)
    loaded = load_config(path)

    assert get_auto_clean_enabled(loaded) is True
    assert get_auto_clear_trash_on_exit(loaded) is False
    set_auto_clean_enabled(loaded, False)
    set_auto_clear_trash_on_exit(loaded, True)
    assert get_auto_clean_enabled(loaded) is False
    assert get_auto_clear_trash_on_exit(loaded) is True


@pytest.mark.parametrize("value", [None, 0, 1, "true", []])
def test_cleanup_settings_reject_non_booleans(value) -> None:
    config = default_config()
    config["global_settings"]["auto_clean"] = value
    with pytest.raises(ConfigError, match="Cleanup settings must be booleans"):
        save_config(Path("unused.json"), config)

    with pytest.raises(TypeError, match="enabled must be a boolean"):
        set_auto_clear_trash_on_exit(default_config(), value)


@pytest.mark.parametrize(
    ("criterion", "direction"),
    [(criterion, direction) for criterion in SortCriterion for direction in SortDirection],
)
def test_sort_preferences_round_trip(
    tmp_path: Path, criterion: SortCriterion, direction: SortDirection
) -> None:
    path = tmp_path / "config.json"
    config = default_config()
    config["global_settings"]["theme"] = "Dark"
    set_sorting_preferences(config, SortPreferences(criterion, direction))

    save_config(path, config)
    loaded = load_config(path)

    assert loaded["global_settings"]["sort_criterion"] == criterion.value
    assert loaded["global_settings"]["sort_direction"] == direction.value
    assert loaded["global_settings"]["theme"] == "Dark"
    assert get_sorting_preferences(loaded) == SortPreferences(criterion, direction)
    assert "ordering_mode" not in loaded["global_settings"]


def test_old_config_without_sort_preferences_gets_defaults_without_rewrite(
    tmp_path: Path,
) -> None:
    path = tmp_path / "old-config.json"
    content = '{"schema_version": 1, "global_settings": {"theme": "Dark"}, "profiles": {}}\n'
    path.write_text(content, encoding="utf-8")

    loaded = load_config(path)

    assert loaded["global_settings"]["sort_criterion"] == "file_type_name"
    assert loaded["global_settings"]["sort_direction"] == "ascending"
    assert loaded["global_settings"]["theme"] == "Dark"
    assert get_sorting_preferences(loaded) == SortPreferences()
    assert path.read_text(encoding="utf-8") == content


def test_invalid_sort_preferences_fall_back_without_discarding_other_settings(
    tmp_path: Path,
) -> None:
    path = tmp_path / "invalid-sort.json"
    content = json.dumps(
        {
            "schema_version": 1,
            "global_settings": {
                "sort_criterion": "unrecognized",
                "sort_direction": "sideways",
                "theme": "Dark",
            },
            "profiles": {},
        }
    )
    path.write_text(content, encoding="utf-8")

    loaded = load_config(path)

    assert loaded["global_settings"]["sort_criterion"] == "file_type_name"
    assert loaded["global_settings"]["sort_direction"] == "ascending"
    assert loaded["global_settings"]["theme"] == "Dark"
    assert get_sorting_preferences(loaded) == SortPreferences()
    assert path.read_text(encoding="utf-8") == content


def test_import_does_not_write_configuration(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-c", "import tidyfiles.config"],
        cwd=tmp_path,
        creationflags=NO_CONSOLE,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert list(tmp_path.iterdir()) == []


def test_save_load_round_trip_keeps_settings_and_profiles_separate(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    config = default_config()
    config["global_settings"]["theme"] = "Dark"
    config["profiles"]["photos"] = {"format": "<Name>"}

    save_config(path, config)

    loaded = load_config(path)
    assert loaded == config
    assert "photos" not in loaded["global_settings"]
    assert "theme" not in loaded["profiles"]


@pytest.mark.parametrize(
    "content, message",
    [
        ("{broken", "Malformed configuration"),
        (
            json.dumps({"schema_version": 2, "global_settings": {}, "profiles": {}}),
            "Unsupported configuration schema version",
        ),
        (
            json.dumps({"schema_version": 1, "global_settings": [], "profiles": {}}),
            "global_settings",
        ),
    ],
)
def test_invalid_configuration_is_reported_without_replacement(
    tmp_path: Path, content: str, message: str
) -> None:
    path = tmp_path / "config.json"
    path.write_text(content, encoding="utf-8")

    with pytest.raises(ConfigError, match=message):
        load_config(path)

    assert path.read_text(encoding="utf-8") == content


def test_atomic_replace_failure_preserves_existing_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "config.json"
    original = default_config()
    save_config(path, original)
    original_bytes = path.read_bytes()
    updated = default_config()
    updated["global_settings"]["theme"] = "Dark"

    def fail_replace(_source: str, _destination: Path) -> None:
        raise OSError("simulated replace failure")

    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(ConfigError, match="simulated replace failure"):
        save_config(path, updated)

    assert path.read_bytes() == original_bytes
    assert list(tmp_path.glob(".config.json.*.tmp")) == []


def test_invalid_profiles_are_rejected_on_save(tmp_path: Path) -> None:
    config = default_config()
    config["profiles"] = {"broken": "not an object"}

    with pytest.raises(ConfigError, match="Each named profile"):
        save_config(tmp_path / "config.json", config)

    assert not (tmp_path / "config.json").exists()


def test_save_does_not_replace_damaged_existing_config(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text("{broken", encoding="utf-8")

    with pytest.raises(ConfigError, match="Malformed configuration"):
        save_config(path, default_config())

    assert path.read_text(encoding="utf-8") == "{broken"
