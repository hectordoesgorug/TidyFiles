"""The Settings window and its presentation controls."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import customtkinter as ctk

from tidyfiles.analysis.duplicate_analysis import HashAlgorithm
from tidyfiles.config import PERCEPTUAL_THRESHOLDS, DuplicatePreferences
from tidyfiles.media.repacker import (
    REPACKER_OUTPUT_EXTENSIONS,
    RepackerOptions,
    RepackerPreferences,
)
from tidyfiles.ui.desktop_utilities import add_tooltip

if TYPE_CHECKING:
    from tidyfiles.storage import StorageLocation


class SettingsDialog(ctk.CTkToplevel):
    def __init__(
        self, parent: ctk.CTk, *, on_close: Callable[[SettingsDialog], None],
    ) -> None:
        super().__init__(parent)
        self._closed = False
        self._processing_switches: dict[str, ctk.CTkSwitch] = {}
        self._duplicate_settings_widgets: tuple[
            ctk.CTkSwitch, ctk.CTkOptionMenu, ctk.CTkOptionMenu,
            ctk.CTkSwitch, ctk.CTkOptionMenu,
        ] | None = None
        self._repacker_widgets: list[
            tuple[ctk.CTkSwitch, ctk.CTkOptionMenu, ctk.CTkOptionMenu]
        ] = []
        self.auto_clear_trash_switch: ctk.CTkSwitch | None = None
        self.appearance_choice: tk.StringVar | None = None
        self._media_label: ctk.CTkLabel | None = None
        self._media_import_button: ctk.CTkButton | None = None
        self._on_close = on_close
        self.bind("<Destroy>", self._on_destroy, add="+")
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.title("Settings")
        self.geometry("710x650")
        self.minsize(590, 340)
        self.transient(parent)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._content: ctk.CTkScrollableFrame | None = ctk.CTkScrollableFrame(self)
        self._content.grid(row=0, column=0, sticky="nsew", padx=12, pady=(12, 5))
        ctk.CTkButton(self, text="Done", width=85, command=self.destroy).grid(
            row=1, column=0, sticky="e", padx=13, pady=(4, 11)
        )

    def _section(self, title: str) -> ctk.CTkFrame:
        assert self._content is not None
        frame = ctk.CTkFrame(self._content)
        frame.pack(fill="x", padx=4, pady=(2, 9), ipadx=6, ipady=5)
        ctk.CTkLabel(
            frame, text=title, anchor="w", font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(fill="x", padx=10, pady=(4, 5))
        return frame

    @staticmethod
    def _note(parent: ctk.CTkFrame, text: str) -> None:
        ctk.CTkLabel(parent, text=text, justify="left", anchor="w", wraplength=475).pack(
            fill="x", padx=10, pady=(0, 6)
        )

    def _while_open(self, action: Callable[[], None]) -> Callable[..., None]:
        def invoke(*_args: object) -> None:
            if not self._closed:
                action()
        return invoke

    def add_processing_options(
        self, *,
        auto_clean_description: str,
        mode: Callable[[], str],
        mode_tooltip: Callable[[str, str], str],
        on_duplicate_changed: Callable[[], None],
        on_processing_changed: Callable[[str, bool], None],
    ) -> None:
        processing = ctk.CTkFrame(self._section("Processing Options"), fg_color="transparent")
        processing.pack(fill="x", padx=10)
        processing.grid_columnconfigure(2, weight=1)

        def processing_row(
            row: int, widget: ctk.CTkBaseClass, description: str, label: str = ""
        ) -> None:
            if label:
                ctk.CTkLabel(processing, text=label).grid(row=row, column=0, sticky="w")
            widget.grid(
                row=row, column=1 if label else 0, columnspan=1 if label else 2,
                sticky="w", padx=(8 if label else 0, 0), pady=3,
            )
            ctk.CTkLabel(
                processing, text=description, anchor="w", justify="left", wraplength=250,
            ).grid(row=row, column=2, sticky="ew", padx=(14, 0), pady=3)

        duplicate_changed = self._while_open(on_duplicate_changed)
        enabled = ctk.CTkSwitch(
            processing, text="Duplicate Checker", command=duplicate_changed,
        )
        algorithm = ctk.CTkOptionMenu(
            processing, values=["xxHash128", "xxHash64"], width=105,
            command=duplicate_changed,
        )
        workers = ctk.CTkOptionMenu(
            processing, values=[str(number) for number in range(1, 11)], width=72,
            command=duplicate_changed,
        )
        perceptual = ctk.CTkSwitch(
            processing, text="Perceptual Hashing", command=duplicate_changed,
        )
        threshold = ctk.CTkOptionMenu(
            processing, values=[f"{value}%" for value in PERCEPTUAL_THRESHOLDS], width=72,
            command=duplicate_changed,
        )
        self._duplicate_settings_widgets = enabled, algorithm, workers, perceptual, threshold
        for row, (widget, label, description) in enumerate((
            (enabled, "", "Detect identical files during import."),
            (algorithm, "Hash Algorithm", "Select the exact duplicate hashing algorithm."),
            (workers, "Hash Workers", "Set the number of parallel hashing workers."),
            (perceptual, "", "Detect visually similar photos and videos."),
            (threshold, "Similarity Threshold", "Higher values require closer visual similarity."),
        )):
            processing_row(row, widget, description, label)
            if widget is not enabled:
                add_tooltip(widget, lambda text=description: mode_tooltip(text, "duplicates"))
        add_tooltip(enabled, lambda: {
            "Bulk Rename": "Detect identical files during import.",
            "Duplicate Finder": "Duplicate checking is always on in Duplicate Finder.",
            "Repacker": "Duplicate checking is off for imports started in Repacker.",
        }[mode()])

        for row, (key, label, description, feature) in enumerate((
            ("pre_verify", "Pre-verify", "Check file integrity during import.", "verify"),
            ("post_verify", "Post-verify", "Check file integrity after processing.", "verify"),
            ("single_folder", "Single Folder", "Flatten files within each import root.",
             "single_folder"),
            ("auto_clean", "Auto-clean", auto_clean_description, "auto_clean"),
            ("counter", "Counter", "Sequence validation is not yet implemented.", "counter"),
        ), 5):
            switch = ctk.CTkSwitch(processing, text=label)
            self._processing_switches[key] = switch
            if key == "counter":
                switch.configure(state="disabled")
            else:
                switch.configure(command=self._while_open(
                    lambda key=key, switch=switch: on_processing_changed(key, bool(switch.get()))
                ))
            processing_row(row, switch, description)
            if key == "counter":
                add_tooltip(switch, description)
            else:
                add_tooltip(switch, lambda text=description, feature=feature:
                            mode_tooltip(text, feature))

    def show_processing_switch(self, key: str, value: bool, state: str) -> None:
        if (switch := self._processing_switches.get(key)) is not None:
            if bool(switch.get()) != value:
                switch.select() if value else switch.deselect()
            if switch.cget("state") != state:
                switch.configure(state=state)

    def show_duplicate_settings(
        self, preferences: DuplicatePreferences, *, unlocked: bool, toggle_allowed: bool,
    ) -> None:
        if (widgets := self._duplicate_settings_widgets) is None:
            return
        enabled, algorithm, workers, perceptual, threshold = widgets
        enabled.set(preferences.enabled)
        enabled.configure(state="normal" if unlocked and toggle_allowed else "disabled")
        algorithm.set(
            "xxHash128" if preferences.algorithm is HashAlgorithm.XXHASH128 else "xxHash64"
        )
        workers.set(str(preferences.workers))
        perceptual.set(preferences.perceptual_enabled)
        for widget in (algorithm, workers, perceptual):
            widget.configure(state="normal" if unlocked and preferences.enabled else "disabled")
        threshold.set(f"{preferences.perceptual_threshold}%")
        threshold.configure(
            state="normal" if unlocked and preferences.perceptual_enabled else "disabled"
        )

    def read_duplicate_settings(self) -> DuplicatePreferences | None:
        if (widgets := self._duplicate_settings_widgets) is None:
            return None
        enabled, algorithm, workers, perceptual, threshold = widgets
        return DuplicatePreferences(
            bool(enabled.get()), HashAlgorithm(algorithm.get().lower()), int(workers.get()),
            bool(perceptual.get()), int(threshold.get().removesuffix("%")),
        )

    def add_repacker_options(
        self, *, mode_tooltip: Callable[[str, str], str], on_changed: Callable[[], None],
    ) -> None:
        repacker = self._section("Repacker")
        self._note(
            repacker, "Enabled categories convert eligible media to the selected output format.",
        )
        repack_options = ctk.CTkFrame(repacker, fg_color="transparent")
        repack_options.pack(fill="x", padx=10)
        ctk.CTkLabel(repack_options, text="Workers").grid(row=0, column=1, sticky="w")
        ctk.CTkLabel(repack_options, text="Output Format").grid(row=0, column=2, sticky="w")
        changed = self._while_open(on_changed)
        for row, (category, formats) in enumerate(REPACKER_OUTPUT_EXTENSIONS.items(), 1):
            enabled = ctk.CTkSwitch(
                repack_options, text=category.title(), command=changed,
            )
            enabled.grid(row=row, column=0, sticky="w", pady=3)
            workers = ctk.CTkOptionMenu(
                repack_options, values=[str(count) for count in range(1, 9)], width=72,
                command=changed,
            )
            workers.grid(row=row, column=1, sticky="w", padx=(0, 10))
            output = ctk.CTkOptionMenu(
                repack_options, values=list(formats), width=105,
                command=changed,
            )
            output.grid(row=row, column=2, sticky="w")
            self._repacker_widgets.append((enabled, workers, output))
            for widget, description in (
                (enabled, f"Convert eligible {category} files."),
                (workers, f"Set the number of parallel {category} conversion workers."),
                (output, f"Choose the {category} output format."),
            ):
                add_tooltip(widget, lambda text=description: mode_tooltip(text, "repack"))

    def show_repacker_settings(
        self, preferences: RepackerPreferences, *, eligible: bool, unlocked: bool,
    ) -> None:
        state = "normal" if eligible and unlocked else "disabled"
        for (enabled, workers, output), options in zip(
            self._repacker_widgets, (preferences.photo, preferences.video, preferences.audio),
        ):
            enabled.select() if eligible and options.enabled else enabled.deselect()
            workers.set(str(options.workers))
            output.set(options.output_format)
            for widget in (enabled, workers, output):
                widget.configure(state=state)

    def read_repacker_settings(self) -> RepackerPreferences | None:
        if len(self._repacker_widgets) != 3:
            return None
        photo, video, audio = [
            RepackerOptions(bool(enabled.get()), int(workers.get()), output.get())
            for enabled, workers, output in self._repacker_widgets
        ]
        return RepackerPreferences(photo, video, audio)

    def add_trash_and_appearance(
        self, appearance_mode: str, *,
        on_trash_changed: Callable[[bool], None],
        on_appearance_changed: Callable[[str], None],
    ) -> None:
        trash = self._section("Trash Options")
        def change_trash() -> None:
            if self.auto_clear_trash_switch is not None:
                on_trash_changed(bool(self.auto_clear_trash_switch.get()))

        self.auto_clear_trash_switch = ctk.CTkSwitch(
            trash, text="Auto-Clear Trash on normal exit", onvalue=True, offvalue=False,
            command=self._while_open(change_trash),
        )
        self.auto_clear_trash_switch.pack(anchor="w", padx=10, pady=(2, 4))
        trash_description = (
            "Permanently clear recognized managed Trash batches after a normal exit. "
            "Recovery-dependent files and unknown content are preserved."
        )
        self._note(trash, trash_description)
        add_tooltip(self.auto_clear_trash_switch, trash_description)

        appearance = self._section("Appearance")
        self._note(appearance, "Choose Light or Dark, or follow the Windows appearance setting.")
        self.appearance_choice = tk.StringVar(master=self, value=appearance_mode)
        choice = ctk.CTkOptionMenu(
            appearance, variable=self.appearance_choice, values=["System", "Light", "Dark"],
            command=lambda value: (
                on_appearance_changed(value) if not self._closed else None
            ),
        )
        choice.pack(anchor="w", padx=10, pady=(0, 4))
        add_tooltip(choice, "Apply and save the selected appearance immediately.")

    def show_auto_clear_trash(self, value: bool, state: str) -> None:
        if (switch := self.auto_clear_trash_switch) is not None:
            if bool(switch.get()) != value:
                switch.select() if value else switch.deselect()
            switch.configure(state=state)

    def show_appearance(self, value: str) -> None:
        if self.appearance_choice is not None:
            self.appearance_choice.set(value)

    def add_media_tools(
        self, directory: Path | None, *, on_locate: Callable[[], None],
    ) -> None:
        media = self._section("Media Tools")
        self._note(media, f"Portable tool location: {directory or 'Unavailable'}")
        self._media_label = ctk.CTkLabel(media, anchor="w", justify="left", wraplength=475)
        self._media_label.pack(fill="x", padx=10, pady=(0, 6))
        self._media_import_button = ctk.CTkButton(
            media, text="Locate and Import", command=self._while_open(on_locate)
        )
        self._media_import_button.pack(anchor="w", padx=10, pady=(0, 4))
        add_tooltip(
            self._media_import_button, "Import an existing portable FFmpeg and FFprobe pair."
        )

    def show_media_status(self, summary: str, state: str) -> None:
        if self._media_label is not None and self._media_import_button is not None:
            self._media_import_button.configure(state=state)
            self._media_label.configure(text=summary)

    def add_storage_and_logs(
        self, location: StorageLocation | None, config_path: Path | None, *,
        on_view_logs: Callable[[], None],
        on_clear_logs: Callable[[], None],
    ) -> None:
        storage = self._section("Application Storage and Logs")
        if location is None:
            self._note(storage, f"Configuration: {config_path or 'Unavailable'}\nLogs: Unavailable")
        else:
            kind = "Local AppData fallback" if location.used_fallback else "Portable"
            self._note(storage, f"{kind} storage\nConfiguration: {location.config_path}\n"
                          f"Logs: {location.log_path}")
        log_buttons = ctk.CTkFrame(storage, fg_color="transparent")
        log_buttons.pack(fill="x", padx=10)
        for label, action, description in (
            ("View Logs", on_view_logs, "View current and archived application logs."),
            ("Clear Logs", on_clear_logs, "Clear application logs after confirmation."),
        ):
            button = ctk.CTkButton(
                log_buttons, text=label, width=100, command=self._while_open(action),
                state="normal" if location is not None else "disabled",
            )
            button.pack(side="left", padx=(0, 8))
            add_tooltip(button, description)

    def activate(self) -> bool:
        if self._closed:
            return False
        try:
            if self.winfo_exists():
                self.deiconify()
                self.lift()
                self.focus_force()
                return True
        except tk.TclError:
            pass
        return False

    def restore_visibility(self) -> None:
        if self._closed:
            return
        try:
            if self.winfo_exists() and self.state() == "withdrawn":
                self.deiconify()
                self.lift()
        except tk.TclError:
            pass

    def _on_destroy(self, event: tk.Event[tk.Misc]) -> None:
        if event.widget is self and not self._closed:
            self._closed = True
            self._content = None
            self._processing_switches.clear()
            self._duplicate_settings_widgets = None
            self._repacker_widgets.clear()
            self.auto_clear_trash_switch = None
            self.appearance_choice = None
            self._media_label = None
            self._media_import_button = None
            self._on_close(self)
