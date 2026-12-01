from __future__ import annotations

import gc
import threading

import customtkinter as ctk
from test_app import _close_app, _descendants, _run_gui_test_in_isolated_process, _wait_for
from test_desktop_controls import _desktop, _switch_mode

import tidyfiles.ui.app as app_module
import tidyfiles.ui.desktop_utilities as utilities
from tidyfiles import __version__
from tidyfiles.collection.discovery import DiscoverySession, DiscoveryState
from tidyfiles.transactions.transaction_record import OperationType

_CONTROL = 0x0004
_SHIFT = 0x0001


def _press(root, widget, key, state=0):
    widget.focus_force()
    root.update()
    assert root.focus_get() is widget
    widget.event_generate("<KeyPress>", keysym=key, state=state)
    root.update()


def test_keyboard_shortcuts_use_enabled_controls_and_preserve_text_input(
    tmp_path, monkeypatch, request,
):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, _storage = _desktop(tmp_path, monkeypatch, mapped=True)
    app = root.application
    calls = []
    monkeypatch.setattr(
        app_module.filedialog, "askopenfilenames",
        lambda **_options: calls.append("files") or (),
    )
    monkeypatch.setattr(
        app_module.filedialog, "askdirectory",
        lambda **_options: calls.append("folder") or "",
    )
    try:
        _press(root, app.tree, "o", _CONTROL)
        _press(root, app.tree, "O", _CONTROL | _SHIFT)
        assert calls == ["files", "folder"]
        _press(root, app.tree, "l", _CONTROL)
        settings = app.settings_window
        assert settings is not None
        storage = app.storage
        assert storage is not None
        storage.log_path.write_text("test log", encoding="utf-8")
        app._view_logs()
        viewer = app._log_viewer
        assert viewer is not None
        log_text = viewer.text._textbox
        _wait_for(root, log_text.winfo_viewable)
        _press(root, log_text, "a", _CONTROL)
        assert log_text.get("sel.first", "sel.last") == "test log\n"
        _press(root, log_text, "Delete")
        assert log_text.get("1.0", "end-1c") == "test log"
        _press(root, log_text, "o", _CONTROL)
        assert calls == ["files", "folder"]
        settings.destroy()
        del settings, viewer, log_text
        gc.collect()  # Finalize the closed dialogs on the Tk thread before importing.

        app.settings.update(
            duplicate_checker=True, pre_verify=False, post_verify=False, auto_clean=False,
        )
        keeper, duplicate, unrelated = (tmp_path / name for name in ("a.txt", "b.txt", "c.txt"))
        for path, text in ((keeper, "copy"), (duplicate, "copy"), (unrelated, "other")):
            path.write_text(text, encoding="utf-8")
        assert app.import_controller.start_files((keeper, duplicate, unrelated))
        _wait_for(root, lambda: not app.import_controller.busy)
        assert app._last_import_report.state is DiscoveryState.COMPLETE
        assert app._files_excluded_dialog is not None
        app._dismiss_files_excluded(continue_review=False)
        _switch_mode(app, "Duplicate Finder")
        _press(root, app.tree, "a", _CONTROL)
        assert app.tree.selection() == app.tree.get_children("") and app.tree.selection()
        before = app.collection.snapshot()
        assert app.controls["remove"].cget("state") == "disabled"
        _press(root, app.tree, "Delete")
        assert app.collection.snapshot() == before

        _switch_mode(app, "Bulk Rename")
        _press(root, app.tree, "a", _CONTROL)
        assert len(app.tree.selection()) == 2
        app.open_profiles()
        profiles = app._profiles_dialog
        assert profiles is not None
        entry = profiles.name._entry
        _wait_for(root, entry.winfo_viewable)
        profiles.grab_set()
        _press(root, app.tree, "o", _CONTROL)
        _press(root, app.tree, "l", _CONTROL)
        app.about_button.invoke()
        assert calls == ["files", "folder"]
        assert app.settings_window is None and app._about_dialog is None
        entry.insert(0, "Photo profile")
        _press(root, entry, "a", _CONTROL)
        assert entry.index("sel.first") == 0 and entry.index("sel.last") == len("Photo profile")
        _press(root, entry, "Delete")
        assert entry.get() == "" and len(app.tree.selection()) == 2
        profiles.destroy()

        unrelated_id = str(next(
            item.entry_id for item in before.entries if item.source_path == str(unrelated)
        ))
        app.tree.selection_set(unrelated_id)
        _press(root, app.tree, "Delete")
        _wait_for(root, lambda: not app._collection_operation_pending)
        assert len(app.collection.snapshot().entries) == 1 and unrelated.read_text() == "other"

        app._set_processing_phase("rename_modifying", "Renaming")
        _press(root, app.tree, "o", _CONTROL)
        _press(root, app.tree, "O", _CONTROL | _SHIFT)
        _press(root, app.tree, "l", _CONTROL)
        assert calls == ["files", "folder"] and app.settings_window is None
        app._set_processing_phase("idle", "Ready")
        app._close_pending = True
        app._update_control_states()
        _press(root, app.tree, "o", _CONTROL)
        assert calls == ["files", "folder"]
    finally:
        app._close_pending = False
        if app._processing_phase != "idle":
            app._set_processing_phase("idle", "Ready")
        _close_app(app, root)


def test_escape_cancels_only_the_active_scan_and_respects_modal_grabs(
    tmp_path, monkeypatch, request,
):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, _storage = _desktop(tmp_path, monkeypatch, mapped=True)
    app = root.application
    release = threading.Event()
    try:
        prior = tmp_path / "prior.txt"
        prior.write_text("prior", encoding="utf-8")
        assert app.import_controller.start_files((prior,))
        _wait_for(root, lambda: not app.import_controller.busy)
        before = app.collection.snapshot()
        folder = tmp_path / "source"
        folder.mkdir()
        for name in ("one.txt", "two.txt"):
            (folder / name).write_text(name, encoding="utf-8")
        walk = DiscoverySession._walk_folder

        def block(session, selected_root):
            for index, record in enumerate(walk(session, selected_root)):
                yield record
                if index == 0:
                    assert release.wait(10)

        monkeypatch.setattr(DiscoverySession, "_walk_folder", block)
        assert app.import_controller.start_folder(folder)
        _wait_for(root, lambda: len(app.tree.get_children("")) == 2)
        session = app.import_controller.session
        assert session is not None
        assert app.cancel_button.cget("state") == "normal"

        modal = ctk.CTkToplevel(root)
        modal.transient(root)
        modal.bind("<Escape>", lambda _event: modal.destroy())
        _wait_for(root, modal.winfo_viewable)
        modal.grab_set()
        _press(root, app.tree, "Escape")
        assert not session.cancellation_requested()
        _press(root, modal, "Escape")
        assert not modal.winfo_exists() and not session.cancellation_requested()

        _press(root, app.tree, "Escape")
        assert session.cancellation_requested()
        release.set()
        _wait_for(root, lambda: not app.import_controller.busy)
        assert app._last_import_report.state is DiscoveryState.CANCELLED
        after = app.collection.snapshot()
        assert after.entries == before.entries
        assert after.folder_roots == before.folder_roots
        assert app.tree.get_children("") == (str(before.entries[0].entry_id),)
        assert app.controls["add_files"].cget("state") == "normal"
        assert all((folder / name).read_text() == name for name in ("one.txt", "two.txt"))

        cancellations = []
        app.cancel_button.configure(command=lambda: cancellations.append(True))
        job = app.coordinator.reserve(OperationType.RENAME)
        try:
            app._set_processing_phase("rename_preparing", "Preparing", cancellable=True)
            _press(root, app.tree, "Escape")
            app._set_processing_phase("rename_modifying", "Renaming")
            _press(root, app.tree, "Escape")
            assert cancellations == [] and app._processing_phase == "rename_modifying"
        finally:
            app.coordinator.finish(job.job_id)
            app._set_processing_phase("idle", "Ready")
    finally:
        release.set()
        _close_app(app, root)


def test_about_is_single_instance_and_handles_the_repository_link(tmp_path, monkeypatch, request):
    if _run_gui_test_in_isolated_process(request.node.name, __file__):
        return
    root, _storage = _desktop(tmp_path, monkeypatch)
    app = root.application
    opened = []
    errors = []
    repo = "https://github.com/hectordoesgorug/TidyFiles"
    monkeypatch.setattr(utilities.webbrowser, "open", lambda url: opened.append(url) or True)
    monkeypatch.setattr(
        utilities.messagebox, "showerror", lambda title, text, **kwargs: errors.append(kwargs),
    )
    try:
        for mode in ("Bulk Rename", "Duplicate Finder", "Repacker"):
            _switch_mode(app, mode)
            assert app.about_button.cget("state") == "normal"
            app.about_button.invoke()
            dialog = app._about_dialog
            assert dialog is not None
            app.about_button.invoke()
            assert app._about_dialog is dialog
            assert sum(isinstance(child, utilities.AboutDialog)
                       for child in root.winfo_children()) == 1
        assert opened == []
        labels = {
            widget.cget("text") for widget in _descendants(dialog)
            if isinstance(widget, ctk.CTkLabel)
        }
        assert {
            "TidyFiles", f"Version {__version__} · In development",
            "Simple bulk file renamer and duplicate remover.",
            "Supported platform: Windows 11 x64",
        } <= labels
        assert any("convert photo, video, and audio formats" in label for label in labels)
        buttons = {
            widget.cget("text"): widget for widget in _descendants(dialog)
            if isinstance(widget, ctk.CTkButton)
        }
        buttons[repo].invoke()
        assert opened == [repo]
        monkeypatch.setattr(utilities.webbrowser, "open", lambda _url: False)
        buttons[repo].invoke()

        def fail(_url):
            raise OSError("browser unavailable")

        monkeypatch.setattr(utilities.webbrowser, "open", fail)
        buttons[repo].invoke()
        assert errors == [{"parent": dialog}, {"parent": dialog}]
        buttons["Close"].invoke()
        assert app._about_dialog is None and not dialog.winfo_exists()
        app.about_button.invoke()
        dialog = app._about_dialog
        assert dialog is not None
        dialog.tk.call(dialog.protocol("WM_DELETE_WINDOW"))
        assert app._about_dialog is None and not dialog.winfo_exists()
        app._set_processing_phase("rename_modifying", "Renaming")
        app.about_button.invoke()
        assert app._about_dialog is None
        app._set_processing_phase("idle", "Ready")
        app.about_button.invoke()
        assert app._about_dialog is not None
    finally:
        app._set_processing_phase("idle", "Ready")
        _close_app(app, root)
    assert app._about_dialog is None
