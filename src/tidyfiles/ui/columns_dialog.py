"""Mode-specific column checklist and dialog lifecycle."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

import customtkinter as ctk


class ColumnsDialog(ctk.CTkToplevel):
    def __init__(
        self,
        parent: ctk.CTk,
        mode: str,
        columns: tuple[tuple[str, str], ...],
        visible: tuple[str, ...],
        required: frozenset[str],
        *,
        on_toggle: Callable[[str, bool], None],
        on_restore_defaults: Callable[[], None],
        on_close: Callable[[ColumnsDialog], None],
    ) -> None:
        super().__init__(parent)
        self._closed = False
        self._on_close = on_close
        self.title(f"Columns — {mode}")
        self.geometry("420x540")
        self.minsize(360, 400)
        self.transient(parent)
        self.bind("<Destroy>", self._on_destroy, add="+")
        self.protocol("WM_DELETE_WINDOW", self.close)

        def toggle_column(identifier: str, variable: tk.BooleanVar) -> None:
            if not self._closed:
                on_toggle(identifier, variable.get())

        def restore_defaults() -> None:
            if not self._closed:
                on_restore_defaults()

        content = ctk.CTkFrame(self)
        content.pack(fill="both", expand=True, padx=12, pady=12)
        ctk.CTkLabel(
            content,
            text="Show columns",
            font=ctk.CTkFont(size=16, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=10, pady=(8, 5))
        checklist = ctk.CTkScrollableFrame(content, height=390)
        checklist.pack(fill="both", expand=True, padx=6, pady=(0, 8))

        for identifier, label in columns:
            variable = tk.BooleanVar(master=self, value=identifier in visible)
            checkbox = ctk.CTkCheckBox(
                checklist,
                text=label,
                variable=variable,
                state="disabled" if identifier in required else "normal",
                command=lambda col=identifier, var=variable: toggle_column(col, var),
            )
            checkbox.pack(fill="x", padx=8, pady=4)
            if identifier in required:
                checkbox.select()

        buttons = ctk.CTkFrame(content, fg_color="transparent")
        buttons.pack(fill="x", padx=6, pady=(0, 6))
        ctk.CTkButton(
            buttons,
            text="Restore Defaults",
            command=restore_defaults,
        ).pack(side="left")
        ctk.CTkButton(buttons, text="Done", command=self.close, width=85).pack(side="right")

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

    def close(self) -> None:
        if self._closed:
            return
        try:
            if self.winfo_exists():
                self.destroy()
        except tk.TclError:
            pass
        self._notify_closed()

    def _on_destroy(self, event: tk.Event[tk.Misc]) -> None:
        if event.widget is self:
            self._notify_closed()

    def _notify_closed(self) -> None:
        if not self._closed:
            self._closed = True
            self._on_close(self)
