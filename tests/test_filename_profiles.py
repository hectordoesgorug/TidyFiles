from __future__ import annotations

import json
import threading
from copy import deepcopy

import pytest
from PIL import Image
from support import create_test_window
from test_app import _close_app, _run_gui_test_in_isolated_process, _wait_for

import tidyfiles.ui.app as app_module
from tidyfiles.collection.discovery import DiscoverySession
from tidyfiles.config import (
    ConfigError,
    FilenameProfile,
    default_config,
    encode_filename_profile,
    get_repacker_preferences,
    load_config,
    read_filename_profile,
    save_config,
    set_repacker_preferences,
)
from tidyfiles.filename.filename_format import FORMAT_PRESETS
from tidyfiles.media.repacker import RepackerOptions, RepackerPreferences
from tidyfiles.operations.destination_planning import plan_destinations
from tidyfiles.transactions.transaction_journal import JournalStore

_OPTIONS = RepackerPreferences(
    RepackerOptions(True, 2, "JPEG"),
    RepackerOptions(False, 7, "MKV"),
    RepackerOptions(True, 1, "WAV"),
)
_PROFILE = FilenameProfile("<Name>_profile.<Ext>", True, _OPTIONS)


def test_multiple_profiles_round_trip_independently(tmp_path):
    path = tmp_path / "config.json"
    config = default_config()
    config["global_settings"].update(post_verify=True, appearance_mode="Dark")
    another = FilenameProfile("<NumFiles> <Word:2>", False, _OPTIONS)
    config["profiles"] = {
        "Photos": encode_filename_profile(_PROFILE),
        "Numbers": encode_filename_profile(another),
    }
    save_config(path, config)
    saved = load_config(path)
    assert saved == config
    assert read_filename_profile(saved["profiles"]["Photos"]) == _PROFILE
    assert read_filename_profile(saved["profiles"]["Numbers"]) == another
    assert read_filename_profile({"format": "<Name>"}) == FilenameProfile(
        "<Name>", False, get_repacker_preferences(default_config()),
    )


@pytest.mark.parametrize(
    ("name", "changes", "message"),
    [
        (" ", {}, "Enter a profile name"),
        ("photos", {}, "already exists"),
        (" <nAmE> <iNcNr> ", {}, "reserved"),
        ("Broken", {"format": 3}, "format string"),
        ("Broken", {"format": "   "}, "Enter a filename expression"),
        ("Broken", {"format": "bad\ud800"}, "valid Unicode"),
        ("Bad\x00name", {}, "NUL character"),
        ("Broken", {"format": "<Unknown>"}, "Invalid filename expression"),
        ("Broken", {"single_folder": 1}, "Single Folder boolean"),
        ("Broken", {"repacker": {}}, "complete photo, video and audio"),
        ("Broken", {"verification": True}, "Single Folder boolean"),
    ],
)
def test_invalid_profile_is_reported_and_existing_file_is_preserved(
    tmp_path, name, changes, message
):
    path = tmp_path / "config.json"
    config = default_config()
    record = encode_filename_profile(_PROFILE)
    config["profiles"] = {"Photos": record, name: {**record, **changes}}
    content = json.dumps(config)
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_config(path)
    with pytest.raises(ConfigError, match=message):
        save_config(path, default_config())
    assert path.read_text(encoding="utf-8") == content


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("photo_enabled", "on", "must be a boolean"),
        ("video_parallel", 9, "integer from 1 to 8"),
        ("audio_format", "JPEG", "must be one of"),
    ],
)
def test_profile_repacker_options_use_existing_validation(tmp_path, field, value, message):
    config = default_config()
    record = encode_filename_profile(_PROFILE)
    record["repacker"][field] = value
    config["profiles"]["Broken"] = record
    path = tmp_path / "config.json"
    with pytest.raises(ConfigError, match=message):
        save_config(path, config)
    assert not path.exists()


def _launch(tmp_path, monkeypatch, *, seeded=False):
    path = tmp_path / "config.json"
    local = tmp_path / "local"
    local.mkdir()
    journals = JournalStore(app_dir=tmp_path / "app", local_app_data=local)
    monkeypatch.setattr(app_module, "JournalStore", lambda: journals)
    original = default_config()
    original["global_settings"].update(duplicate_checker=False, post_verify=True, auto_clean=True)
    if seeded:
        original["global_settings"]["video_enabled"] = True
        original["profiles"]["Seed"] = encode_filename_profile(_PROFILE)
    save_config(path, original)
    root = create_test_window(load_config(path), path)
    root.update()
    return root, root.application, path, original


def _open(app):
    app.profiles_button.invoke()
    dialog = app._profiles_dialog
    assert dialog is not None
    return dialog


def _enter_name(dialog, name):
    dialog.name.delete(0, "end")
    dialog.name.insert(0, name)


def _select(dialog, name):
    item = next(
        item for item in dialog.listing.get_children()
        if dialog.listing.item(item, "text") == name
    )
    dialog.listing.selection_set(item)
    dialog.update()
    assert dialog.selected_name == name
    assert dialog.actions["Apply"].cget("state") == "normal"


def test_profile_dialog_crud_and_cancellation_without_import(tmp_path, monkeypatch, request):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, app, path, original = _launch(tmp_path, monkeypatch)
    errors = []
    questions = []
    approve = False

    def confirm(title, detail, **_kwargs):
        questions.append((title, detail))
        return approve

    monkeypatch.setattr(app_module.messagebox, "askyesno", confirm)
    monkeypatch.setattr(app_module.messagebox, "showerror",
                        lambda _title, text, **_kwargs: errors.append(text))
    try:
        dialog = _open(app)
        assert "No profiles saved" in dialog.expression.get("1.0", "end")
        assert all(button.cget("state") == "disabled" for button in dialog.actions.values())
        assert _open(app) is dialog
        root.update()
        assert not dialog.winfo_viewable()

        _enter_name(dialog, " ")
        dialog.save_button.invoke()
        _enter_name(dialog, "Alpha")
        app.rename_format.set("<Unknown>")
        dialog.save_button.invoke()
        assert len(errors) == 2 and not load_config(path)["profiles"]
        app.rename_format.set("<NumFiles> <Word:2>")
        app.open_settings()
        settings = app.settings_window
        assert settings is not None
        for widgets, options in zip(
            settings._repacker_widgets, (_OPTIONS.photo, _OPTIONS.video, _OPTIONS.audio),
            strict=True,
        ):
            enabled, workers, output = widgets
            enabled.select() if options.enabled else enabled.deselect()
            workers.set(str(options.workers))
            output.set(options.output_format)
        app._save_repacker_settings()
        _enter_name(dialog, " zebra ")
        dialog.save_button.invoke()
        assert dialog.status.cget("text") == "Profile saved."
        zebra = load_config(path)["profiles"]["zebra"]
        assert read_filename_profile(zebra) == FilenameProfile(
            "<NumFiles> <Word:2>", False, _OPTIONS,
        )
        for name in ("ZEBRA", FORMAT_PRESETS[0].lower()):
            _enter_name(dialog, name)
            dialog.save_button.invoke()
        assert len(errors) == 4
        app.rename_format.set("<Name> first")
        _enter_name(dialog, "Alpha")
        dialog.save_button.invoke()
        assert tuple(app.format_field.cget("values")) == ("Alpha", "zebra", *FORMAT_PRESETS)
        assert [dialog.listing.item(item, "text") for item in dialog.listing.get_children()] == [
            "Alpha", "zebra",
        ]

        _select(dialog, "zebra")
        _enter_name(dialog, "Beta")
        dialog.actions["Rename"].invoke()
        assert load_config(path)["profiles"]["Beta"] == zebra
        assert app.rename_format.get() == "<Name> first"
        assert dialog.selected_name == "Beta"
        dialog.actions["Update"].invoke()
        dialog.actions["Delete"].invoke()
        assert load_config(path)["profiles"]["Beta"] == zebra
        assert [question[0].split()[0] for question in questions] == ["Update", "Delete"]

        approve = True
        app.single_folder_switch.select()
        app._on_destination_option_changed()
        dialog.actions["Update"].invoke()
        updated = load_config(path)["profiles"]["Beta"]
        assert updated["format"] == "<Name> first" and updated["single_folder"] is True
        app.rename_format.set("Other")
        dialog.actions["Apply"].invoke()
        assert app.rename_format.get() == "<Name> first" and app._single_folder
        dialog.actions["Delete"].invoke()
        assert app.rename_format.get() == "<Name> first" and app._single_folder
        saved = load_config(path)
        assert list(saved["profiles"]) == ["Alpha"]
        set_repacker_preferences(original, _OPTIONS)
        assert saved["global_settings"] == original["global_settings"]
        assert not app.collection.snapshot().entries
    finally:
        _close_app(app, root)


def test_profile_dropdown_applies_once_and_updates_combined_preview(tmp_path, monkeypatch, request):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, app, path, original = _launch(tmp_path, monkeypatch, seeded=True)
    try:
        assert app.active_mode == "Bulk Rename" and app.rename_format.get() == ""
        assert not app._single_folder and not app.collection.snapshot().entries
        assert tuple(app.format_field.cget("values")) == ("Seed", *FORMAT_PRESETS)
        folder = tmp_path / "imported"
        nested = folder / "nested"
        nested.mkdir(parents=True)
        source = nested / "photo.png"
        with Image.new("RGB", (8, 8)) as image:
            image.save(source)
        before_bytes = source.read_bytes()
        assert app.import_controller.start_folder(folder)
        _wait_for(root, lambda: not app.import_controller.busy)
        app.format_field._entry.insert(0, "Seed")
        _wait_for(root, app._process_ready)
        assert app.rename_format.get() == "Seed"
        assert not app._repacker_preferences.photo.enabled and not app._single_folder
        before = app.collection.snapshot()
        item = str(before.entries[0].entry_id)
        assert app.tree.set(item, "new_filename") == "Seed.png"
        app.open_settings()
        actual_save = app_module.save_config
        writes = []

        def save_once(path, config):
            writes.append(path)
            actual_save(path, config)

        monkeypatch.setattr(app_module, "save_config", save_once)
        generation = app._preview_generation
        app.format_field._dropdown_callback("Seed")
        assert app._preview_generation == generation + 1
        assert writes == [path]
        assert app._single_folder and app.single_folder_switch.get()
        settings = app.settings_window
        assert settings is not None
        assert settings._processing_switches["single_folder"].get()
        for widgets, options in zip(
            settings._repacker_widgets, (_OPTIONS.photo, _OPTIONS.video, _OPTIONS.audio),
            strict=True,
        ):
            enabled, workers, output = widgets
            assert (bool(enabled.get()), int(workers.get()), output.get()) == (
                options.enabled, options.workers, options.output_format,
            )
        _wait_for(root, app._process_ready)
        assert app.tree.set(item, "new_filename") == "photo_profile.jpg"
        assert app.collection.snapshot() == before and source.read_bytes() == before_bytes

        submitted = []
        monkeypatch.setattr(app, "_submit_destination_plan", submitted.append)
        app.start_rename_review()
        assert len(submitted) == 1 and app._processing_options.single_folder
        evaluation = submitted[0]
        plan = plan_destinations(
            before, evaluation, current_request_id=evaluation.request_id,
            options=app._processing_options,
        )
        assert plan.entries[0].destination_path == str(folder / "photo_profile.jpg")
        assert source.read_bytes() == before_bytes
        for preset in FORMAT_PRESETS:
            app.format_field._dropdown_callback(preset)
            assert app.rename_format.get() == preset and app._single_folder
            assert app._repacker_preferences == _OPTIONS
        assert writes == [path]
        expected = deepcopy(original)
        set_repacker_preferences(expected, _OPTIONS)
        assert load_config(path) == expected
    finally:
        _close_app(app, root)


def test_profile_write_failure_preserves_dialog_and_active_settings(tmp_path, monkeypatch, request):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, app, path, original = _launch(tmp_path, monkeypatch, seeded=True)
    errors = []
    try:
        dialog = _open(app)
        _select(dialog, "Seed")
        app.rename_format.set("<Name> unsaved")
        previous_expression = app.rename_format.get()
        active_repacker = app._repacker_preferences
        before = path.read_bytes()

        def fail(*_args):
            raise ConfigError("Simulated configuration write failure.")

        with monkeypatch.context() as failed:
            failed.setattr(app_module, "save_config", fail)
            failed.setattr(app_module.messagebox, "askyesno", lambda *_a, **_k: True)
            failed.setattr(app_module.messagebox, "showerror",
                           lambda title, text, **_kw: errors.append((title, text)))
            app.format_field._dropdown_callback("Seed")
            _enter_name(dialog, "Other")
            dialog.save_button.invoke()
            _select(dialog, "Seed")
            for action in ("Rename", "Update", "Delete"):
                dialog.actions[action].invoke()
        assert len(errors) == 5 and all("Simulated" in text for _, text in errors)
        assert dialog.status.cget("text") == ""
        assert app.rename_format.get() == previous_expression
        assert not app._single_folder and app._repacker_preferences == active_repacker
        assert path.read_bytes() == before and app.config == original
    finally:
        _close_app(app, root)


def test_profiles_obey_modes_and_active_import_locks(tmp_path, monkeypatch, request):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, app, path, original = _launch(tmp_path, monkeypatch, seeded=True)
    release = threading.Event()
    walked = threading.Event()
    try:
        app.rename_format.set("<Name> unsaved")
        dialog = _open(app)
        folder = tmp_path / "source"
        folder.mkdir()
        file = folder / "keep.txt"
        file.write_text("keep", encoding="utf-8")
        walk = DiscoverySession._walk_folder

        def block(session, selected_root):
            walked.set()
            assert release.wait(10)
            yield from walk(session, selected_root)

        monkeypatch.setattr(DiscoverySession, "_walk_folder", block)
        assert app.import_controller.start_folder(folder)
        _wait_for(root, walked.is_set)
        captured = app.import_controller.import_duplicate_preferences
        assert captured is not None and not captured.enabled
        assert app.profiles_button.cget("state") == dialog.save_button.cget("state") == "disabled"
        assert "Seed" not in app.format_field.cget("values")
        assert not app._apply_filename_profile("Seed")
        app.format_field._dropdown_callback("Seed")
        for mode in ("Duplicate Finder", "Repacker", "Bulk Rename"):
            app.tabs.set(mode)
            app._on_mode_change()
            assert app.active_mode == mode
            assert app.rename_format.get() == "<Name> unsaved"
            assert app.import_controller.import_duplicate_preferences == captured
            assert app.profiles_button.cget("state") == "disabled"
        assert not dialog.winfo_exists()
        release.set()
        _wait_for(root, lambda: not app.import_controller.busy)
        assert app.profiles_button.cget("state") == "normal"
        assert tuple(app.format_field.cget("values")) == ("Seed", *FORMAT_PRESETS)
        app._set_processing_phase("planning", "Planning")
        assert not app._apply_filename_profile("Seed")
        assert app.profiles_button.cget("state") == "disabled"
        app._set_processing_phase("idle", "Ready")
        assert file.read_text(encoding="utf-8") == "keep"
        assert load_config(path)["profiles"] == original["profiles"]
    finally:
        release.set()
        _close_app(app, root)
