"""Versioned configuration loading and atomic persistence."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterable
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tidyfiles.analysis.duplicate_analysis import HashAlgorithm
from tidyfiles.collection.sorting import SortCriterion, SortDirection, SortPreferences
from tidyfiles.filename.filename_format import (
    FORMAT_PRESETS,
    FilenameFormatParseError,
    parse_format,
)
from tidyfiles.media.repacker import (
    REPACKER_OUTPUT_EXTENSIONS,
    RepackerOptions,
    RepackerPreferences,
)

SCHEMA_VERSION = 1
PERCEPTUAL_THRESHOLDS = (70, 80, 90, 100)
_DEFAULT_CONFIG: dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "global_settings": {
        "auto_clean": False,
        "auto_clear_trash_on_exit": False,
        "sort_criterion": SortCriterion.FILE_TYPE_AND_NAME.value,
        "sort_direction": SortDirection.ASCENDING.value,
        "duplicate_checker": True,
        "hash_algorithm": HashAlgorithm.XXHASH128.value,
        "hash_workers": 4,
        "perceptual_hashing": False,
        "phash_threshold": 80,
        "pre_verify": False,
        "post_verify": False,
        "photo_enabled": False,
        "photo_parallel": 4,
        "photo_format": "JPEG",
        "video_enabled": False,
        "video_parallel": 4,
        "video_format": "MP4",
        "audio_enabled": False,
        "audio_parallel": 4,
        "audio_format": "MP3",
    },
    "profiles": {},
}


class ConfigError(ValueError):
    """Raised when configuration is invalid, unreadable, or cannot be saved."""


@dataclass(frozen=True, slots=True)
class DuplicatePreferences:
    enabled: bool = True
    algorithm: HashAlgorithm = HashAlgorithm.XXHASH128
    workers: int = 4
    perceptual_enabled: bool = False
    perceptual_threshold: int = 80


@dataclass(frozen=True, slots=True)
class FilenameProfile:
    expression: str
    single_folder: bool
    repacker: RepackerPreferences


_PROFILE_FIELDS = {"format", "single_folder", "repacker"}
_PROFILE_REPACKER_FIELDS = {
    f"{category}_{field}"
    for category in REPACKER_OUTPUT_EXTENSIONS
    for field in ("enabled", "parallel", "format")
}


def _validate_profile_text(text: str) -> None:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ConfigError("Profile text must be valid Unicode.") from error
    if "\x00" in text:
        raise ConfigError("Profile text cannot contain a NUL character.")


def validate_profile_name(
    name: str, existing: Iterable[str], *, replacing: str | None = None
) -> str:
    name = name.strip()
    if not name:
        raise ConfigError("Enter a profile name.")
    _validate_profile_text(name)
    key = name.casefold()
    if any(key == preset.casefold() for preset in FORMAT_PRESETS):
        raise ConfigError("That name is reserved for a built-in format.")
    if any(key == other.strip().casefold() for other in existing if other != replacing):
        raise ConfigError(f"A profile named {name!r} already exists.")
    return name


def read_filename_profile(record: Any) -> FilenameProfile:
    if not isinstance(record, dict) or not isinstance(expression := record.get("format"), str):
        raise ConfigError("A filename profile requires a format string.")
    if not expression.strip():
        raise ConfigError("Enter a filename expression before saving a profile.")
    _validate_profile_text(expression)
    try:
        parse_format(expression)
    except FilenameFormatParseError as error:
        raise ConfigError(f"Invalid filename expression. {error}") from error
    if record.keys() == {"format"}:
        # Earlier schema-1 files can contain format-only definitions.
        return FilenameProfile(expression, False, get_repacker_preferences(_DEFAULT_CONFIG))
    if record.keys() != _PROFILE_FIELDS or type(record["single_folder"]) is not bool:
        raise ConfigError(
            "A filename profile requires a Single Folder boolean and Repacker settings."
        )
    repacker = record["repacker"]
    if not isinstance(repacker, dict) or repacker.keys() != _PROFILE_REPACKER_FIELDS:
        raise ConfigError("A filename profile requires complete photo, video and audio settings.")
    return FilenameProfile(
        expression, record["single_folder"], get_repacker_preferences({"global_settings": repacker})
    )


def encode_filename_profile(profile: FilenameProfile) -> dict[str, Any]:
    repacker: dict[str, Any] = {}
    set_repacker_preferences({"global_settings": repacker}, profile.repacker)
    record = {
        "format": profile.expression, "single_folder": profile.single_folder, "repacker": repacker,
    }
    read_filename_profile(record)
    return record


def get_duplicate_preferences(config: dict[str, Any]) -> DuplicatePreferences:
    settings = config["global_settings"]
    defaults = _DEFAULT_CONFIG["global_settings"]
    enabled = settings.get("duplicate_checker", defaults["duplicate_checker"])
    workers = settings.get("hash_workers", defaults["hash_workers"])
    perceptual = settings.get("perceptual_hashing", defaults["perceptual_hashing"])
    threshold = settings.get("phash_threshold", defaults["phash_threshold"])
    try:
        algorithm = HashAlgorithm(settings.get("hash_algorithm", defaults["hash_algorithm"]))
    except (TypeError, ValueError) as error:
        raise ConfigError("Unknown exact duplicate hash algorithm.") from error
    if type(enabled) is not bool or type(workers) is not int or not 1 <= workers <= 10:
        raise ConfigError("Duplicate Checker requires a boolean and 1 to 10 hash workers.")
    if type(perceptual) is not bool or type(threshold) is not int:
        raise ConfigError("Perceptual Hashing requires a boolean and an integer threshold.")
    if threshold not in PERCEPTUAL_THRESHOLDS:
        raise ConfigError("Perceptual similarity threshold must be 70, 80, 90, or 100.")
    return DuplicatePreferences(enabled, algorithm, workers, perceptual, threshold)


def set_duplicate_preferences(
    config: dict[str, Any], preferences: DuplicatePreferences
) -> None:
    config["global_settings"].update(
        duplicate_checker=preferences.enabled,
        hash_algorithm=preferences.algorithm.value,
        hash_workers=preferences.workers,
        perceptual_hashing=preferences.perceptual_enabled,
        phash_threshold=preferences.perceptual_threshold,
    )


def get_repacker_preferences(config: dict[str, Any]) -> RepackerPreferences:
    """Return validated Repacker preferences, defaulting fields absent in older configs."""
    settings = config["global_settings"]
    defaults = _DEFAULT_CONFIG["global_settings"]

    def read_options(category: str) -> RepackerOptions:
        enabled_key = f"{category}_enabled"
        workers_key = f"{category}_parallel"
        format_key = f"{category}_format"
        enabled = settings.get(enabled_key, defaults[enabled_key])
        workers = settings.get(workers_key, defaults[workers_key])
        output_format = settings.get(format_key, defaults[format_key])
        if type(enabled) is not bool:
            raise ConfigError(f"Repacker {enabled_key} must be a boolean.")
        if type(workers) is not int or not 1 <= workers <= 8:
            raise ConfigError(f"Repacker {workers_key} must be an integer from 1 to 8.")
        formats = REPACKER_OUTPUT_EXTENSIONS[category]
        if not isinstance(output_format, str) or output_format not in formats:
            raise ConfigError(f"Repacker {format_key} must be one of {', '.join(formats)}.")
        return RepackerOptions(enabled, workers, output_format)

    return RepackerPreferences(read_options("photo"), read_options("video"), read_options("audio"))


def set_repacker_preferences(config: dict[str, Any], preferences: RepackerPreferences) -> None:
    """Set Repacker choices in a config before saving it."""
    settings = config["global_settings"]
    for category, options in (
        ("photo", preferences.photo), ("video", preferences.video), ("audio", preferences.audio)
    ):
        settings[f"{category}_enabled"] = options.enabled
        settings[f"{category}_parallel"] = options.workers
        settings[f"{category}_format"] = options.output_format


def default_config() -> dict[str, Any]:
    """Return a fresh default configuration."""
    return deepcopy(_DEFAULT_CONFIG)


def _validate_config(config: Any) -> dict[str, Any]:
    if not isinstance(config, dict):
        raise ConfigError("Configuration must be a JSON object.")
    version = config.get("schema_version")
    if type(version) is not int:
        raise ConfigError("Configuration schema_version must be an integer.")
    if version != SCHEMA_VERSION:
        raise ConfigError(f"Unsupported configuration schema version: {version}.")
    if not isinstance(config.get("global_settings"), dict):
        raise ConfigError("Configuration global_settings must be an object.")
    get_duplicate_preferences(config)
    get_repacker_preferences(config)
    if any(
        key in config["global_settings"] and type(config["global_settings"][key]) is not bool
        for key in ("auto_clean", "auto_clear_trash_on_exit")
    ):
        raise ConfigError("Cleanup settings must be booleans.")
    if any(
        type(config["global_settings"].get(key, False)) is not bool
        for key in ("pre_verify", "post_verify")
    ):
        raise ConfigError("Verification settings must be booleans.")
    profiles = config.get("profiles")
    if not isinstance(profiles, dict):
        raise ConfigError("Configuration profiles must be an object.")
    if any(
        not isinstance(name, str) or not isinstance(profile, dict)
        for name, profile in profiles.items()
    ):
        raise ConfigError("Each named profile must be an object with a string name.")
    names: list[str] = []
    for name, record in profiles.items():
        try:
            names.append(validate_profile_name(name, names))
            read_filename_profile(record)
        except ConfigError as error:
            raise ConfigError(f"Filename profile {name!r}. {error}") from error
    return config


def get_sorting_preferences(config: dict[str, Any]) -> SortPreferences:
    """Return validated preferences, using defaults for missing or invalid values."""
    settings = config.get("global_settings")
    if not isinstance(settings, dict):
        raise ConfigError("Configuration global_settings must be an object.")
    try:
        criterion = SortCriterion(settings.get("sort_criterion"))
    except (TypeError, ValueError):
        criterion = SortCriterion.FILE_TYPE_AND_NAME
    try:
        direction = SortDirection(settings.get("sort_direction"))
    except (TypeError, ValueError):
        direction = SortDirection.ASCENDING
    return SortPreferences(
        criterion,
        direction,
    )


def set_sorting_preferences(
    config: dict[str, Any], preferences: SortPreferences
) -> None:
    """Set validated persistent sorting choices in a config before saving it."""
    if not isinstance(preferences, SortPreferences):
        raise TypeError("preferences must be SortPreferences")
    settings = config.get("global_settings")
    if not isinstance(settings, dict):
        raise ConfigError("Configuration global_settings must be an object.")
    settings["sort_criterion"] = preferences.criterion.value
    settings["sort_direction"] = preferences.direction.value


def get_auto_clean_enabled(config: dict[str, Any]) -> bool:
    """Return the permanent post-processing cleanup setting, defaulting off."""
    return _get_cleanup_setting(config, "auto_clean")


def set_auto_clean_enabled(config: dict[str, Any], enabled: bool) -> None:
    _set_cleanup_setting(config, "auto_clean", enabled)


def get_auto_clear_trash_on_exit(config: dict[str, Any]) -> bool:
    """Return the independent normal-exit Trash cleanup setting, defaulting off."""
    return _get_cleanup_setting(config, "auto_clear_trash_on_exit")


def set_auto_clear_trash_on_exit(config: dict[str, Any], enabled: bool) -> None:
    _set_cleanup_setting(config, "auto_clear_trash_on_exit", enabled)


def _get_cleanup_setting(config: dict[str, Any], key: str) -> bool:
    settings = config.get("global_settings")
    if not isinstance(settings, dict):
        raise ConfigError("Configuration global_settings must be an object.")
    value = settings.get(key, False)
    if type(value) is not bool:
        raise ConfigError(f"Configuration {key} must be a boolean.")
    return value


def _set_cleanup_setting(config: dict[str, Any], key: str, enabled: bool) -> None:
    if type(enabled) is not bool:
        raise TypeError("enabled must be a boolean")
    settings = config.get("global_settings")
    if not isinstance(settings, dict):
        raise ConfigError("Configuration global_settings must be an object.")
    settings[key] = enabled


def load_config(path: Path | str) -> dict[str, Any]:
    """Load a valid config, or fresh defaults when the file does not exist."""
    config_path = Path(path)
    try:
        content = config_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return default_config()
    except (OSError, UnicodeError) as exc:
        raise ConfigError(f"Cannot read configuration at {config_path}: {exc}") from exc

    try:
        loaded = _validate_config(json.loads(content))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Malformed configuration at {config_path}: {exc}") from exc
    set_sorting_preferences(loaded, get_sorting_preferences(loaded))
    return loaded


def save_config(path: Path | str, config: dict[str, Any]) -> None:
    """Validate and atomically replace a config file, surfacing every failure."""
    config_path = Path(path)
    normalized = _validate_config(deepcopy(config))
    set_sorting_preferences(normalized, get_sorting_preferences(normalized))
    if config_path.exists():
        load_config(config_path)
    try:
        serialized = json.dumps(normalized, indent=2, ensure_ascii=False) + "\n"
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"Configuration cannot be serialized: {exc}") from exc

    temporary_path: str | None = None
    try:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_path = tempfile.mkstemp(
            prefix=f".{config_path.name}.", suffix=".tmp", dir=config_path.parent
        )
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as temporary_file:
            temporary_file.write(serialized)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, config_path)
    except OSError as exc:
        raise ConfigError(f"Cannot save configuration at {config_path}: {exc}") from exc
    finally:
        if temporary_path is not None:
            try:
                os.unlink(temporary_path)
            except FileNotFoundError:
                pass
            except OSError:
                pass
