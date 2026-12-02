from __future__ import annotations

import gc
import threading
from pathlib import Path

import customtkinter as ctk
import pytest
from PIL import Image
from support import create_test_window
from test_app import (
    _close_app,
    _descendants,
    _import_files,
    _run_gui_test_in_isolated_process,
    _wait_for,
)

import tidyfiles.media.media_tools as media_tools
import tidyfiles.operations.repack_executor as repack_module
import tidyfiles.ui.app as app_module
from tidyfiles.config import default_config, get_repacker_preferences, load_config
from tidyfiles.transactions.transaction_journal import JournalStore


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    portable = tmp_path / "portable"
    local = tmp_path / "local"
    portable.mkdir()
    local.mkdir()
    journals = JournalStore(app_dir=portable, local_app_data=local)
    monkeypatch.setattr(app_module, "JournalStore", lambda: journals)
    config = default_config()
    config["global_settings"]["duplicate_checker"] = False
    path = tmp_path / "config.json"
    messages = []
    for popup in ("showwarning", "showinfo", "showerror"):
        monkeypatch.setattr(
            app_module.messagebox,
            popup,
            lambda title, text, **kwargs: messages.append((title, text)),
        )
    monkeypatch.setattr(app_module.messagebox, "askyesno", lambda *args, **kwargs: True)
    root = create_test_window(config, path)
    app = root.application
    try:
        yield root, app, path, messages
    finally:
        _close_app(app, root)


def _mode(app, mode):
    app.tabs.set(mode)
    app._on_mode_change()


def _photo(path: Path):
    with Image.new("RGB", (32, 16), "green") as image:
        image.save(path)
    return path


def _switch(app, *categories):
    app.open_settings()
    settings = app.settings_window
    assert settings is not None
    for index, (switch, _, _) in enumerate(settings._repacker_widgets):
        switch.select() if index in categories else switch.deselect()
    app._save_repacker_settings()
    assert app.settings_window is settings
    settings.destroy()
    gc.collect()  # Finalize Settings variables on the Tk thread before workers start.


def _rows(app):
    return {app.tree.set(item, "filename"): item for item in app.tree.get_children("")}


def _await_photo_metadata(root, app, source):
    item = _rows(app)[source.name]
    _wait_for(root, lambda: app.tree.set(item, "resolution") in {"32 × 16", "32x16"})
    _wait_for(root, lambda: app._metadata_done is not None and app._metadata_done.is_set())


@pytest.mark.parametrize("auto_clean", [False, True])
def test_bulk_process_uses_repacker_preview_and_verifies_final_paths(
    request, tmp_path, monkeypatch, auto_clean,
):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, app, _, messages = request.getfixturevalue("runtime")
    source = _photo(tmp_path / "photo.png")
    ordinary = tmp_path / "notes.txt"
    ordinary.write_bytes(b"notes")
    final_photo = tmp_path / "Final_photo_png.jpg"
    final_text = tmp_path / "Final_notes_txt.txt"
    _import_files(app, root, monkeypatch, source, ordinary)
    _await_photo_metadata(root, app, source)
    before = {entry.original_filename: entry for entry in app.collection.snapshot().entries}
    app.rename_format.set("Final_<Name>_<Ext>.<Ext>")
    item = _rows(app)[source.name]
    _wait_for(root, lambda: app.tree.set(item, "new_filename") == "Final_photo_png.png")

    _switch(app, 0)
    _wait_for(root, lambda: app.tree.set(item, "new_filename") == final_photo.name)
    assert set(_rows(app)) == {source.name, ordinary.name}
    assert app.tree.set(_rows(app)[ordinary.name], "new_filename") == final_text.name
    assert app.process_button.cget("text") == "Process"
    app.settings["post_verify"] = True
    if auto_clean:
        app.auto_clean_switch.select()
        app._on_auto_clean_changed()

    observed = []
    verify, cleanup = app._integrity_verifier.verify, app.auto_clean_service.run
    convert = repack_module.convert_photo
    entered, release = threading.Event(), threading.Event()

    def hold_conversion(*args, **kwargs):
        assert threading.current_thread() is not threading.main_thread()
        entered.set()
        assert release.wait(10)
        return convert(*args, **kwargs)

    def post_verify(entries, *args, **kwargs):
        observed.append(("verify", {entry.source_path for entry in entries}))
        assert final_photo.exists() and final_text.exists()
        return verify(entries, *args, **kwargs)

    def auto_clean_run(cleanup_request):
        observed.append(("cleanup", set(cleanup_request.output_paths)))
        assert cleanup_request.primary_succeeded and not cleanup_request.partial
        return cleanup(cleanup_request)

    monkeypatch.setattr(repack_module, "convert_photo", hold_conversion)
    monkeypatch.setattr(app._integrity_verifier, "verify", post_verify)
    monkeypatch.setattr(app.auto_clean_service, "run", auto_clean_run)
    app.process_button.invoke()
    try:
        _wait_for(root, lambda: entered.is_set() and app._processing_phase == "repack_modifying")
        assert source.is_file() and ordinary.is_file()
        assert app.cancel_button.cget("state") == "disabled"
        assert app.process_button.cget("state") == "disabled"
        app.close()
        assert not app._closing and not app.coordinator.normal_close_permitted
    finally:
        release.set()
    _wait_for(root, lambda: app._processing_phase == "idle")
    final_paths = {str(final_photo), str(final_text)}
    assert observed == [("verify", final_paths)] + (
        [("cleanup", final_paths)] if auto_clean else []
    ), messages
    assert not source.exists() and not ordinary.exists()
    assert final_text.read_bytes() == b"notes"
    assert messages[-1][0] == "Rename + Repack results"
    assert "1 repacked" in messages[-1][1] and "1 renamed" in messages[-1][1]
    updated = app.collection.snapshot().entries
    if auto_clean:
        assert not updated and not _rows(app)
    else:
        by_name = {entry.original_filename: entry for entry in updated}
        converted = by_name[final_photo.name]
        assert converted.entry_id == before[source.name].entry_id
        assert converted.filesystem_identity != before[source.name].filesystem_identity
        assert converted.metadata.size_bytes == final_photo.stat().st_size
        assert by_name[final_text.name].entry_id == before[ordinary.name].entry_id
        _wait_for(root, lambda: app.process_button.cget("state") == "normal")
        assert "Repacked · Verified" in app.tree.set(_rows(app)[final_photo.name], "status")
        _mode(app, "Repacker")
        assert not _rows(app)
        _mode(app, "Bulk Rename")
        assert set(_rows(app)) == {final_photo.name, final_text.name}


def test_bulk_combined_partial_review_preserves_failed_entries(request, tmp_path, monkeypatch):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, app, _, messages = request.getfixturevalue("runtime")
    blocked = _photo(tmp_path / "blocked.png")
    invalid = tmp_path / "invalid.png"
    invalid.write_bytes(b"invalid PNG")
    rename = tmp_path / "notes.txt"
    rename.write_bytes(b"notes")
    unrelated = tmp_path / "Final_blocked.JPG"
    unrelated.write_bytes(b"unrelated")
    _switch(app, 0)
    _import_files(app, root, monkeypatch, blocked, invalid, rename)
    _await_photo_metadata(root, app, blocked)
    app.rename_format.set("Final_<Name>")
    _wait_for(root, lambda: app.process_button.cget("state") == "normal")
    app.auto_clean_switch.select()
    app._on_auto_clean_changed()
    cleanup_calls = []
    real_cleanup = app.auto_clean_service.run

    def observe_cleanup(cleanup_request):
        cleanup_calls.append(cleanup_request)
        return real_cleanup(cleanup_request)

    monkeypatch.setattr(app.auto_clean_service, "run", observe_cleanup)
    app.process_button.invoke()
    _wait_for(root, lambda: app._processing_phase == "review")
    dialog = app._plan_review_dialog
    assert dialog is not None
    (confirm,) = [
        button for button in _descendants(dialog)
        if isinstance(button, ctk.CTkButton) and button.cget("text") == "Process 2 unaffected files"
    ]
    confirm.invoke()
    _wait_for(root, lambda: app._processing_phase == "idle")
    assert blocked.exists() and invalid.read_bytes() == b"invalid PNG"
    assert unrelated.read_bytes() == b"unrelated"
    assert not rename.exists() and (tmp_path / "Final_notes.txt").read_bytes() == b"notes"
    assert set(_rows(app)) == {blocked.name, invalid.name}
    assert "1 conversion failed" in messages[-1][1]
    assert "1 destination conflict" in messages[-1][1]
    (cleanup_request,) = cleanup_calls
    assert cleanup_request.partial and not cleanup_request.primary_succeeded


def test_settings_persist_and_filter_the_shared_view(request, tmp_path, monkeypatch):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, app, config_path, _ = request.getfixturevalue("runtime")
    names = (
        "Summer Holiday.png",
        "Photo.jpeg",
        "Keep.JPG",
        "Scan.tif",
        "Keep.TIFF",
        "Episode 01.mpeg",
        "Clip.mpg",
        "Movie.mp4",
        "Track.flac",
        "Cartoon.gif",
        "Info.pdf",
    )
    paths = [tmp_path / name for name in names]
    for path in paths:
        path.write_bytes(path.name.encode())
    _mode(app, "Repacker")
    _import_files(app, root, monkeypatch, *paths)
    assert not _rows(app) and app.process_button.cget("state") == "disabled"
    app.open_settings()
    settings = app.settings_window
    assert settings is not None
    photo, video, audio = settings._repacker_widgets
    assert [(row[0].get(), row[1].get(), row[2].get()) for row in (photo, video, audio)] == [
        (0, "4", "JPEG"),
        (0, "4", "MP4"),
        (0, "4", "MP3"),
    ]
    assert settings._media_import_button is not None
    audio[0].select()
    audio[1].set("8")
    audio[2].set("WAV")
    app._save_repacker_settings()
    assert list(_rows(app)) == ["Track.flac"]
    assert app.tree.set(_rows(app)["Track.flac"], "new_filename") == "Track.wav"
    photo[0].select()
    video[0].select()
    app._save_repacker_settings()
    assert set(_rows(app)) == {
        "Scan.tif",
        "Keep.TIFF",
        "Summer Holiday.png",
        "Track.flac",
        "Episode 01.mpeg",
        "Clip.mpg",
    }
    ordered = [entry.original_filename for entry in app.collection.snapshot().entries]
    assert list(_rows(app)) == [name for name in ordered if name in _rows(app)]
    assert app.tree.set(_rows(app)["Episode 01.mpeg"], "new_filename") == "Episode 01.mp4"
    assert tuple(app.tree.cget("displaycolumns")) == (
        "row_number",
        "filename",
        "new_filename",
        "size",
        "resolution",
        "length",
        "status",
    )
    photo[2].set("TIFF")
    app._save_repacker_settings()
    assert "Scan.tif" not in _rows(app) and "Keep.TIFF" not in _rows(app)
    photo[2].set("PNG")
    app._save_repacker_settings()
    assert app.tree.set(_rows(app)["Scan.tif"], "new_filename") == "Scan.png"
    assert "Summer Holiday.png" not in _rows(app)
    assert app.settings_window is settings
    photo[2].set("JPEG")  # A widget-only change without a settings callback is discarded.
    settings.destroy()
    saved = get_repacker_preferences(load_config(config_path))
    assert (
        saved.audio.enabled and saved.audio.workers == 8 and saved.audio.output_format == "WAV"
    )
    assert saved.photo.output_format == "PNG"
    app.open_settings()
    settings = app.settings_window
    assert settings is not None
    output = settings._repacker_widgets[0][2]
    assert output.get() == "PNG"
    with monkeypatch.context() as patch:

        def deny_save(*args):
            raise app_module.ConfigError("simulated save failure")

        patch.setattr(app_module, "save_config", deny_save)
        output.set("JPEG")
        app._save_repacker_settings()
        assert output.get() == "PNG"
    _mode(app, "Bulk Rename")
    assert set(_rows(app)) == set(names)
    assert len(app.collection.snapshot().entries) == len(names)


@pytest.mark.parametrize("auto_clean", [False, True])
def test_background_repack_updates_collection_and_verifies_before_cleanup(
    request,
    tmp_path,
    monkeypatch,
    auto_clean,
):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, app, _, messages = request.getfixturevalue("runtime")
    folder = tmp_path / "inputs"
    folder.mkdir()
    source = _photo(folder / "Summer Holiday.png")
    output = source.with_suffix(".jpg")
    clutter = folder / "Thumbs.db"
    clutter.write_bytes(b"generated test clutter")
    _switch(app, 0)
    _mode(app, "Repacker")
    monkeypatch.setattr(app_module.filedialog, "askdirectory", lambda **kwargs: str(folder))
    app.add_folder()
    _wait_for(root, lambda: not app.import_controller.busy)
    _await_photo_metadata(root, app, source)
    (entry,) = app.collection.snapshot().entries
    app.settings["post_verify"] = True
    if auto_clean:
        app.auto_clean_switch.select()
        app._on_auto_clean_changed()
    calls = []
    verify = app._integrity_verifier.verify
    clean = app.auto_clean_service.run

    def verify_output(entries, *args, **kwargs):
        assert threading.current_thread() is not threading.main_thread()
        calls.append(("verify", tuple(row.source_path for row in entries)))
        return verify(entries, *args, **kwargs)

    def cleanup(request):
        calls.append(("cleanup", request.output_paths))
        return clean(request)

    monkeypatch.setattr(app._integrity_verifier, "verify", verify_output)
    monkeypatch.setattr(app.auto_clean_service, "run", cleanup)
    assert app.rename_format.get() == ""
    assert app.process_button.cget("state") == "normal"
    app.process_button.invoke()
    _wait_for(root, lambda: app._processing_phase == "idle")

    expected = [("verify", (str(output),))] + (
        [("cleanup", (str(output),))] if auto_clean else []
    )
    assert calls == expected, messages
    assert output.is_file() and not source.exists() and clutter.exists() != auto_clean
    assert not _rows(app)
    assert messages[-1][0] == "Repacker results" and "1 repacked" in messages[-1][1]
    snapshot = app.collection.snapshot()
    if auto_clean:
        assert not snapshot.entries
    else:
        (updated,) = snapshot.entries
        assert updated.entry_id == entry.entry_id and updated.source_path == str(output)
        assert updated.filesystem_identity != entry.filesystem_identity
        assert (
            updated.metadata is not None
            and updated.metadata.size_bytes == output.stat().st_size
        )
        _mode(app, "Bulk Rename")
        assert list(_rows(app)) == [output.name]
        _wait_for(
            root,
            lambda: app.tree.set(str(updated.entry_id), "resolution") in {"32 × 16", "32x16"},
        )


@pytest.mark.parametrize("changed", [False, True])
def test_existing_conflict_dialog_and_changed_plan(request, tmp_path, monkeypatch, changed):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, app, _, messages = request.getfixturevalue("runtime")
    first = _photo(tmp_path / "blocked.png")
    other = _photo(tmp_path / "other.png")
    unrelated = first.with_suffix(".jpg")
    if not changed:
        unrelated.write_bytes(b"unrelated")
    else:
        execute = app.repack_executor.execute

        def changed_execution(*args, **kwargs):
            unrelated.write_bytes(b"unrelated")
            return execute(*args, **kwargs)

        monkeypatch.setattr(app.repack_executor, "execute", changed_execution)
    _switch(app, 0)
    _mode(app, "Repacker")
    _import_files(app, root, monkeypatch, first, other)
    _await_photo_metadata(root, app, first)
    app.process_button.invoke()
    _wait_for(root, lambda: app._processing_phase == "review")
    dialog = app._plan_review_dialog
    assert dialog is not None
    (confirm,) = [
        button
        for button in _descendants(dialog)
        if isinstance(button, ctk.CTkButton)
        and button.cget("text") == "Process 1 unaffected files"
    ]
    assert first.exists() and other.exists() and unrelated.read_bytes() == b"unrelated"
    assert app.tree.set(_rows(app)[first.name], "status") == "Destination conflict"
    if changed:
        app.cancel_current_work()
        assert app._processing_phase == "idle" and other.exists()
    else:
        confirm.invoke()
        _wait_for(root, lambda: app._processing_phase == "idle")
        assert first.exists() and not other.exists() and other.with_suffix(".jpg").exists()
        assert unrelated.read_bytes() == b"unrelated"
        assert "1 destination conflict" in messages[-1][1]


def test_preparation_can_cancel_and_critical_processing_blocks_close(
    request, tmp_path, monkeypatch
):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, app, _, _ = request.getfixturevalue("runtime")
    source = _photo(tmp_path / "source.png")
    _switch(app, 0)
    _mode(app, "Repacker")
    _import_files(app, root, monkeypatch, source)
    _await_photo_metadata(root, app, source)
    review = app.repack_executor.review
    entered = threading.Event()
    release = threading.Event()

    def hold_review(*args, **kwargs):
        entered.set()
        assert release.wait(10)
        return review(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(app.repack_executor, "review", hold_review)
        app.process_button.invoke()
        try:
            _wait_for(root, entered.is_set)
            assert app.cancel_button.cget("state") == "normal"
            app.cancel_current_work()
        finally:
            release.set()
        _wait_for(root, lambda: app._processing_phase == "idle")
    assert source.exists() and not source.with_suffix(".jpg").exists()

    converter = repack_module.convert_photo
    entered.clear()
    release.clear()

    def hold_conversion(*args, **kwargs):
        entered.set()
        assert release.wait(10)
        return converter(*args, **kwargs)

    monkeypatch.setattr(repack_module, "convert_photo", hold_conversion)
    app.process_button.invoke()
    try:
        _wait_for(
            root, lambda: entered.is_set() and app._processing_phase == "repack_modifying"
        )
        assert app.cancel_button.cget("state") == "disabled"
        assert app.settings_button.cget("state") == "disabled"
        app.cancel_current_work()
        app.close()
        assert not app._closing and not app._close_pending
        assert app.coordinator.current is not None and app.coordinator.current.modifying
    finally:
        release.set()
    _wait_for(root, lambda: app._processing_phase == "idle")
    assert not source.exists() and source.with_suffix(".jpg").exists()


def test_visible_movement_and_import_review_barrier(request, tmp_path, monkeypatch):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, app, _, _ = request.getfixturevalue("runtime")
    first = _photo(tmp_path / "one.png")
    second = _photo(tmp_path / "two.png")
    hidden = _photo(tmp_path / "unchanged.jpg")
    _switch(app, 0)
    _import_files(app, root, monkeypatch, first, hidden, second)
    snapshot = app.collection.snapshot()
    identifiers = {entry.original_filename: entry.entry_id for entry in snapshot.entries}
    assert app.collection.set_order(
        tuple(identifiers[path.name] for path in (first, hidden, second))
    )
    _mode(app, "Repacker")
    app.tree.selection_set(_rows(app)[second.name])
    app._move_selected("move_up")
    _wait_for(root, lambda: not app._collection_operation_pending)
    assert list(_rows(app)) == [second.name, first.name]
    assert [entry.original_filename for entry in app.collection.snapshot().entries] == [
        second.name,
        hidden.name,
        first.name,
    ]
    app._show_files_excluded(app.collection.snapshot(), 1, 0, 0)
    assert app.process_button.cget("state") == "disabled"
    app.start_repack_review()
    assert app._processing_phase == "idle" and first.exists() and second.exists()
    app._dismiss_files_excluded(continue_review=False)


@pytest.mark.parametrize("combined", [False, True])
def test_repacker_recovery_retries_without_discarding_protected_original(
    request, tmp_path, monkeypatch, combined,
):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, app, _, messages = request.getfixturevalue("runtime")
    source = _photo(tmp_path / "source.png")
    before = source.read_bytes()
    _switch(app, 0)
    if not combined:
        _mode(app, "Repacker")
    _import_files(app, root, monkeypatch, source)
    _await_photo_metadata(root, app, source)
    if combined:
        app.rename_format.set("Final_<Name>")
        _wait_for(root, lambda: app.process_button.cget("state") == "normal")

    def deny(*args, **kwargs):
        raise PermissionError("simulated retirement denial")

    with monkeypatch.context() as patch:
        patch.setattr(repack_module, "remove_file", deny)
        app.process_button.invoke()
        _wait_for(root, lambda: app._recovery_dialog is not None)
    (stage,) = tmp_path.glob(".tidyfiles-*.tmp")
    assert stage.read_bytes() == before
    item = _rows(app)[source.name]
    status = app.tree.set(item, "status")
    if combined:
        assert "Recovery required" in status.split(" · ")
        detail = app._processing_diagnostics_by_id[app.collection.snapshot().entries[0].entry_id]
        assert str(stage) in detail and str(tmp_path / "Final_source.jpg") in detail
    else:
        assert status == "Recovery required"
    assert "recovery required" in messages[-1][1].lower()
    dialog = app._recovery_dialog
    assert dialog is not None
    assert dialog._transaction_list is not None
    dialog._transaction_list.selection_set(0)
    app._update_recovery_clear_button()
    assert dialog._clear_button.cget("state") == "disabled"
    assert dialog._retry_button is not None
    assert dialog._retry_button.cget("state") == "normal"
    dialog._retry_button.invoke()
    _wait_for(root, lambda: app._processing_phase == "idle")
    (updated,) = app.collection.snapshot().entries
    assert (
        updated.original_filename == ("Final_source.jpg" if combined else "source.jpg")
        and updated.filesystem_identity is not None
    )
    assert not stage.exists() and not app.journals.discover().transactions
    assert set(_rows(app)) == ({"Final_source.jpg"} if combined else set())


def test_missing_portable_tools_preserve_photo_processing(request, tmp_path, monkeypatch):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, app, _, messages = request.getfixturevalue("runtime")
    monkeypatch.setattr(media_tools, "application_directory", lambda: tmp_path)
    photo = _photo(tmp_path / "photo.png")
    audio = tmp_path / "track.flac"
    audio.write_bytes(b"generated input")
    _switch(app, 0, 2)
    _mode(app, "Repacker")
    _import_files(app, root, monkeypatch, photo, audio)
    _await_photo_metadata(root, app, photo)
    app.process_button.invoke()
    _wait_for(root, lambda: app._processing_phase == "idle")
    assert photo.with_suffix(".jpg").exists() and not photo.exists()
    assert audio.read_bytes() == b"generated input"
    assert app.tree.set(_rows(app)[audio.name], "status") == "Conversion failed"
    assert "Portable ffmpeg unavailable" in messages[-1][1]
