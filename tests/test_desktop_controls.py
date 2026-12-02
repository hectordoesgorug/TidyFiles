from __future__ import annotations

import tkinter as tk

import customtkinter as ctk
from PIL import Image
from support import create_test_window
from test_app import _close_app, _descendants, _run_gui_test_in_isolated_process, _wait_for

import tidyfiles.logging_setup as logging_setup
import tidyfiles.ui.app as app_module
from tidyfiles.config import default_config, get_duplicate_preferences, load_config
from tidyfiles.storage import StorageLocation
from tidyfiles.transactions.transaction_journal import JournalStore
from tidyfiles.ui.ui_preferences import default_column_preferences


def _switch_mode(app, mode):
    app.tabs.set(mode)
    app._on_mode_change()
    app.root.update_idletasks()


def _desktop(tmp_path, monkeypatch, *, fallback=False, mapped=False):
    portable = tmp_path / "app"
    local = tmp_path / "local"
    portable.mkdir()
    local.mkdir()
    journals = JournalStore(app_dir=portable, local_app_data=local)
    monkeypatch.setattr(app_module, "JournalStore", lambda: journals)
    storage = StorageLocation(local if fallback else portable, used_fallback=fallback)
    config = default_config()
    config["global_settings"].update(
        duplicate_checker=False, pre_verify=True, post_verify=True, auto_clean=True,
    )
    root = create_test_window(config, storage.config_path, storage=storage, mapped=mapped)
    if mapped:
        _wait_for(root, root.winfo_viewable)
    return root, storage


def test_modes_share_controls_and_restore_saved_settings(tmp_path, monkeypatch, request):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, storage = _desktop(tmp_path, monkeypatch, mapped=True)
    app = root.application
    try:
        app.open_settings()
        settings = app.settings_window
        assert settings is not None and tk.Wm.resizable(settings) == (1, 1)
        duplicate, algorithm, workers, perceptual, threshold = settings._duplicate_settings_widgets
        photo, photo_workers, photo_output = settings._repacker_widgets[0]
        single = settings._processing_switches["single_folder"]
        auto_clean = settings._processing_switches["auto_clean"]
        pre_verify = settings._processing_switches["pre_verify"]
        post_verify = settings._processing_switches["post_verify"]
        assert not duplicate.get()
        assert perceptual.cget("state") == threshold.cget("state") == "disabled"
        saved_algorithm = algorithm.get()
        algorithm.set("xxHash64" if saved_algorithm == "xxHash128" else "xxHash128")
        algorithm.cget("command")(algorithm.get())
        assert algorithm.get() == saved_algorithm
        photo.toggle()
        single.toggle()
        assert app.single_folder_switch.get()
        app.auto_clean_switch.toggle()
        assert not auto_clean.get()
        monkeypatch.setattr(app_module.messagebox, "askyesno", lambda *_a, **_k: True)
        auto_clean.toggle()
        assert app.auto_clean_switch.get()
        assert load_config(storage.config_path)["global_settings"]["auto_clean"]
        app.rename_format.set("unsaved_<Name>")
        rename_controls = (app.format_field, app.insert_token_button, app.format_reference_button)
        shared_controls = (
            *rename_controls, *app.controls.values(), app.columns_button, app.process_button,
            app.trash_clear_button, app.refresh_preview_button, *app.movement_buttons.values(),
        )
        root.geometry("760x520")
        root.update()
        saved = storage.config_path.read_bytes()
        writes = []
        monkeypatch.setattr(app, "_save_preferences", lambda: writes.append(True))

        for mode in ("Duplicate Finder", "Repacker", "Bulk Rename"):
            _switch_mode(app, mode)
            assert all(control.winfo_ismapped() for control in shared_controls)
            right = root.winfo_rootx() + root.winfo_width()
            assert all(control.winfo_rootx() + control.winfo_width() <= right
                       for control in shared_controls)
            assert app.settings_window is settings
            assert app.process_button.cget("text") == "Process"
            assert app.tree.cget("displaycolumns") == default_column_preferences(mode).visible
            assert app.controls["add_files"].cget("state") == "normal"
            assert settings.auto_clear_trash_switch.cget("state") == "normal"
            assert app.rename_format.get() == "unsaved_<Name>"
            assert app.counter_switch.cget("state") == "disabled"
            assert app.profiles_button.cget("state") == (
                "normal" if mode == "Bulk Rename" else "disabled"
            )
            if mode == "Duplicate Finder":
                assert duplicate.get() and duplicate.cget("state") == "disabled"
                assert all(widget.cget("state") == "normal"
                           for widget in (algorithm, workers, perceptual))
                assert all(not widget.get() and widget.cget("state") == "disabled"
                           for widget in (pre_verify, post_verify, single, auto_clean, photo))
                assert photo_workers.cget("state") == photo_output.cget("state") == "disabled"
                assert app._capture_pre_verifier() is None
                pre_verify.cget("command")()
                single.cget("command")()
                assert app.settings["pre_verify"] and app._single_folder
                app.process_button.invoke()
                app._process_active_mode()
            elif mode == "Repacker":
                assert not duplicate.get() and not app._effective_duplicate_preferences().enabled
                assert all(widget.cget("state") == "disabled"
                           for widget in (duplicate, algorithm, workers, perceptual, threshold))
                assert pre_verify.get() and post_verify.get() and photo.get() and auto_clean.get()
                assert app._capture_pre_verifier() is not None
                assert not single.get() and not app.start_deduplicate()
            else:
                assert not duplicate.get() and duplicate.cget("state") == "normal"
                assert single.get() and app.single_folder_switch.get() and photo.get()
            expected = "normal" if mode == "Bulk Rename" else "disabled"
            assert all(control.cget("state") == expected for control in rename_controls)
            if mode != "Bulk Rename":
                app.insert_token_button.invoke()
                app._insert_format_token("<Ext>")
                assert app.rename_format.get() == "unsaved_<Name>"
        assert writes == [] and storage.config_path.read_bytes() == saved
        assert not get_duplicate_preferences(app.config).enabled
        app._processing_phase = "reviewing"
        app._update_control_states()
        assert app.settings_button.cget("state") == "disabled"
        assert photo.cget("state") == auto_clean.cget("state") == "disabled"
        photo.deselect()
        photo.cget("command")()
        assert photo.get() and not writes
        _switch_mode(app, "Repacker")
        assert app.active_mode == "Bulk Rename"
        app._set_processing_phase("idle", "Ready")
        auto_clean.deselect()
        stale_change = auto_clean.cget("command")
        done = next(
            child for child in settings.winfo_children()
            if isinstance(child, ctk.CTkButton) and child.cget("text") == "Done"
        )
        assert int(done.grid_info()["row"]) == 1
        done.invoke()
        assert app.settings_window is None
        assert not settings._processing_switches and not settings._repacker_widgets
        app.open_settings()
        reopened = app.settings_window
        assert reopened is not None and reopened is not settings
        stale_change()
        assert reopened._processing_switches["auto_clean"].get()
        assert not writes and storage.config_path.read_bytes() == saved
    finally:
        app._processing_phase = "idle"
        _close_app(app, root)


def test_import_keeps_origin_mode_and_exclusions(tmp_path, monkeypatch, request):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, _storage = _desktop(tmp_path, monkeypatch)
    app = root.application
    try:
        first, second, third = (tmp_path / f"{n}.txt" for n in "abc")
        for path in (first, second, third):
            path.write_text("identical", encoding="utf-8")
        _switch_mode(app, "Duplicate Finder")
        assert app.import_controller.start_files((str(first), str(second)))
        assert app.import_controller.import_duplicate_preferences.enabled
        _switch_mode(app, "Repacker")
        _wait_for(root, lambda: app._files_excluded_dialog is not None)
        assert not root.winfo_viewable() and not app._files_excluded_dialog.winfo_viewable()
        assert app.import_controller.duplicate_result is not None
        assert not app.import_controller.verification_results
        assert any(
            widget.cget("text") == "Deduplicate" for widget in
            _descendants(app._files_excluded_dialog) if isinstance(widget, ctk.CTkButton)
        )
        assert not app.start_deduplicate()
        app._dismiss_files_excluded()
        corrupt = tmp_path / "corrupt.png"
        with Image.new("RGB", (16, 16)) as image:
            image.save(corrupt)
        corrupt.write_bytes(corrupt.read_bytes()[:25])
        assert app.import_controller.start_files((str(third), str(corrupt)))
        assert not app.import_controller.import_duplicate_preferences.enabled
        _switch_mode(app, "Bulk Rename")
        _wait_for(root, lambda: app._files_excluded_dialog is not None)
        assert app.import_controller.duplicate_result is None
        assert app.import_controller.verification_results
        snapshot = app.collection.snapshot()
        assert {entry.source_path for entry in snapshot.entries} == {str(first), str(third)}
        assert len(snapshot.excluded_duplicates) == 1
        assert len(snapshot.excluded_corruption) == 1
        actions = {
            widget.cget("text") for widget in _descendants(app._files_excluded_dialog)
            if isinstance(widget, ctk.CTkButton)
        }
        assert "Purge" in actions and "Deduplicate" not in actions
        assert not app.start_deduplicate(snapshot)
        app._dismiss_files_excluded()
        assert app.controls["deduplicate"].cget("state") == "normal"
        assert all(path.exists() for path in (first, second, third, corrupt))
    finally:
        _close_app(app, root)


def test_tooltip_cancels_and_log_viewer_handles_clear(tmp_path, monkeypatch, request):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, storage = _desktop(tmp_path, monkeypatch, fallback=True, mapped=True)
    app = root.application
    logger = logging_setup.configure_logging(
        storage.log_path, logger_name="tidyfiles.test.viewer",
    )
    monkeypatch.setattr(app_module, "clear_application_logs",
                        lambda _logger, path: logging_setup.clear_application_logs(logger, path))
    try:
        _switch_mode(app, "Duplicate Finder")
        widget = app.insert_token_button
        widget._canvas.event_generate("<Enter>")
        assert not any(isinstance(child, tk.Toplevel) for child in widget.winfo_children())
        _wait_for(root, lambda: any(
            isinstance(child, tk.Toplevel) and child.winfo_viewable()
            for child in widget.winfo_children()
        ))
        tooltip = next(child for child in widget.winfo_children()
                       if isinstance(child, tk.Toplevel))
        assert "Unavailable in Duplicate Finder" in next(
            child.cget("text") for child in tooltip.winfo_children()
            if isinstance(child, tk.Label)
        )
        widget._canvas.event_generate("<Leave>")
        assert not tooltip.winfo_exists()

        app.open_settings()
        assert app.settings_window is not None
        settings = app.settings_window
        assert any(
            "Local AppData fallback" in child.cget("text")
            and str(storage.log_path) in child.cget("text")
            for child in _descendants(settings) if isinstance(child, ctk.CTkLabel)
        )
        logger.info("current message")
        archive = storage.log_path.with_suffix(".log.1")
        archive.write_text("archive content", encoding="utf-8")
        buttons = {
            child.cget("text"): child for child in _descendants(settings)
            if isinstance(child, ctk.CTkButton)
        }
        buttons["View Logs"].invoke()
        viewer = app._log_viewer
        assert viewer is not None
        assert "current message" in viewer.text.get("1.0", "end")
        assert viewer.text.cget("state") == "disabled"
        assert viewer.selection.cget("values") == ["tidyfiles.log", "tidyfiles.log.1"]
        viewer.selection.set(archive.name)
        viewer.refresh()
        assert "archive content" in viewer.text.get("1.0", "end")
        monkeypatch.setattr(app_module.messagebox, "askyesno", lambda *_a, **_k: False)
        original = storage.log_path.read_bytes()
        buttons["Clear Logs"].invoke()
        assert archive.exists() and storage.log_path.read_bytes() == original
        reports = []
        monkeypatch.setattr(app_module.messagebox, "askyesno", lambda *_a, **_k: True)
        monkeypatch.setattr(app_module.messagebox, "showinfo",
                            lambda _title, message, **_kwargs: reports.append(message))
        buttons["Clear Logs"].invoke()
        assert not archive.exists() and storage.log_path.read_bytes() == b""
        assert reports == ["Log files cleared: 2."]
        assert viewer.selection.get() == storage.log_path.name
        assert viewer.status.cget("text") == "This log is empty."
        logger.info("after clear")
        viewer.refresh()
        assert "after clear" in viewer.text.get("1.0", "end")
        probe = ctk.CTkButton(viewer)
        probe.grid(row=3, column=0)
        app_module.add_tooltip(probe, "Pending tooltip")
        _wait_for(root, probe.winfo_viewable)
        before = set(root.tk.splitlist(root.tk.call("after", "info")))
        probe._canvas.event_generate("<Enter>")
        scheduled = set(root.tk.splitlist(root.tk.call("after", "info"))) - before
        assert scheduled
        stale_clear = buttons["Clear Logs"].cget("command")
        settings.destroy()
        assert not set(root.tk.splitlist(root.tk.call("after", "info"))) & scheduled
        assert app._log_viewer is None
        assert not viewer.winfo_exists()
        original = storage.log_path.read_bytes()
        app.open_settings()
        assert app.settings_window is not None and app.settings_window is not settings
        stale_clear()
        assert storage.log_path.read_bytes() == original
    finally:
        for handler in tuple(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
        _close_app(app, root)
